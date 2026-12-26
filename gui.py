"""Cloud Management System - graphical interface.

Run with: python gui.py
It starts a small web server on this computer only and opens the browser.
Like main.py, it uses only the Python standard library.

The page (files in web/) sends a request -> a function in ROUTES runs the QEMU
or Docker command -> the page shows the result.
"""
import itertools
import json
import os
import re
import socket
import subprocess
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from modules import dockerfile_manager, image_builder, vm_control
from modules import vm_manager as vm
from utils.system_helper import (clean_path, confirm, find_tool, is_docker_installed,
                                 is_docker_running, is_qemu_installed, is_valid_image_name,
                                 is_valid_tag, run_command)

ROOT = Path(__file__).resolve().parent
PAGE_FILES = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
              "/app.js": ("app.js", "text/javascript")}
FIRST_PORT = 8765

running_vms = {}                # VM file name -> RunningVM (only VMs started here)
vm_lock = threading.Lock()      # two clicks must not start the same VM twice
jobs = {}                       # long commands (build, pull): id -> Job
job_numbers = itertools.count(1)
history = []                    # what the user did, newest last


class UserError(Exception):
    """A problem to show to the user, for example a wrong value in a form."""


# ----------------------------------------------------------------- helpers

def docker(*args, timeout=60):
    """Run a docker command. Returns (output, command text) or raises UserError."""
    command = ["docker", *args]
    result = run_command(command, timeout=timeout)
    if not result.success:
        if not is_docker_installed():
            raise UserError("Docker is not installed. Install Docker Desktop, then refresh.")
        if not is_docker_running():
            raise UserError("Docker is not running. Open Docker Desktop, wait until it starts, then refresh.")
        raise UserError(result.error or "The Docker command failed.")
    return result.output, " ".join(command)


def docker_rows(*args):
    """Run a docker command that lists things, and read one JSON object per line."""
    output, command = docker(args[0], "--format", "{{json .}}", *args[1:])
    return [json.loads(line) for line in output.splitlines() if line.strip()], command


def text(data, key):
    return clean_path(str(data.get(key) or ""))


def image_reference(value):
    """Check 'name' or 'name:tag' and return it."""
    name, colon, tag = value.rpartition(":")
    if not colon or "/" in tag:         # no tag, or the ':' belongs to a registry port
        name, tag = value, "latest"
    if not is_valid_image_name(name):
        raise UserError("Invalid image name. Use lowercase letters and numbers, for example nginx or user/my-app.")
    if not is_valid_tag(tag):
        raise UserError("Invalid tag. Use letters, numbers, dots or dashes, for example latest or v1.")
    return f"{name}:{tag}"


def container_id(data):
    value = text(data, "id")
    if not re.fullmatch(r"[0-9a-f]{12,64}", value):
        raise UserError("Unknown container.")
    return value


def port_number(value):
    if not (value.isdigit() and 1 <= int(value) <= 65535):
        raise UserError("A port must be a number from 1 to 65535.")
    return value


class Job:
    """A long command that runs in the background while the page shows its output."""

    def __init__(self, command, success_message):
        self.lines = []
        self.state = "running"
        self.message = success_message.rstrip(".") + ": still running"
        self.command = subprocess.list2cmdline(command)
        self.success_message = success_message
        program = find_tool(command[0])
        if program is None:
            raise UserError("Docker is not installed. Install Docker Desktop, then refresh.")
        self.process = subprocess.Popen([program, *command[1:]], stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, encoding="utf-8", errors="replace")
        self.id = str(next(job_numbers))
        jobs[self.id] = self
        threading.Thread(target=self.read_output, daemon=True).start()

    def read_output(self):
        with self.process.stdout:
            for line in self.process.stdout:
                self.lines.append(line.rstrip())
        if self.process.wait() == 0:
            self.message, self.state = self.success_message, "done"
        else:
            self.message, self.state = "The command failed. Read the output for the reason.", "failed"


# ---------------------------------------------------------------- overview

def get_status(data):
    installed = is_docker_installed()
    return {"docker": "ready" if installed and is_docker_running() else
                      "stopped" if installed else "missing",
            "qemu": "ready" if is_qemu_installed() else "missing"}


# --------------------------------------------------------------- 1. QEMU VMs

def is_running(name):
    return name in running_vms and running_vms[name].is_alive()


def get_running(data):
    name = text(data, "name")
    if not is_running(name):
        raise UserError(f"{name} is not running.")
    return running_vms[name]


def get_disk(data):
    """Find a VM disk by name. Only names from the vms folder are accepted."""
    for path in vm.DEFAULT_VMS_DIR.glob("*.qcow2"):
        if path.stem == data.get("name"):
            return path
    raise UserError("This VM no longer exists. Refresh the page.")


def get_free_disk(data):
    disk = get_disk(data)
    if is_running(disk.stem):
        raise UserError(f"Power off {disk.stem} first.")
    return disk


def disk_size_gb(path):
    """Read the size from the qcow2 file itself. qemu-img cannot open a disk in use."""
    with open(path, "rb") as file:
        header = file.read(32)
    return round(int.from_bytes(header[24:32], "big") / 1024 ** 3, 2)


def describe_vm(path):
    details = {"name": path.stem, "disk_gb": disk_size_gb(path), "running": is_running(path.stem),
               "used_mb": round(path.stat().st_size / 1024 ** 2, 1)}
    if details["running"]:
        machine = running_vms[path.stem]
        details.update(cpu=machine.cpu, memory=machine.memory, paused=machine.is_paused(),
                       seconds=int(time.time() - machine.started))
    return details


def list_vms(data):
    isos = [path.relative_to(ROOT).as_posix() for path in sorted((ROOT / "isos").glob("*.iso"))]
    configs = [path.relative_to(ROOT).as_posix() for path in sorted((ROOT / "config").glob("*"))
               if path.suffix.lower() in (".json", ".yaml", ".yml")]
    return {"vms": [describe_vm(path) for path in sorted(vm.DEFAULT_VMS_DIR.glob("*.qcow2"))],
            "isos": isos, "configs": configs}


def show_vm(data):
    disk = get_disk(data)
    details = describe_vm(disk)
    details["snapshots"] = None if details["running"] else vm_control.list_snapshots(disk)
    return details


def load_vm_config(data):
    raw_path = text(data, "path")
    candidate = Path(raw_path).expanduser()
    if not candidate.is_absolute() and not candidate.exists() and (ROOT / candidate).exists():
        candidate = ROOT / candidate
    config = vm.load_vm_config_file(candidate, require_existing_iso=False)
    values = config.to_dict()
    if config.iso and Path(config.iso).is_relative_to(ROOT):
        values["iso"] = Path(config.iso).relative_to(ROOT).as_posix()      # shorter to read
    return {"config": values}


def launch(config, window, overwrite=False):
    name = vm.sanitize_vm_filename(config.vm_name)
    with vm_lock:
        if is_running(name):
            raise UserError(f"{name} is already running.")
        running_vms[name] = vm_control.start_vm(config, overwrite, window)
    return {"message": f"{config.vm_name} is running.", "name": name,
            "command": running_vms[name].command}


def create_vm(data):
    config = vm.validate_vm_specs(data.get("vm_name"), data.get("cpu"), data.get("memory"),
                                  data.get("disk"), data.get("iso"))
    if is_running(vm.sanitize_vm_filename(config.vm_name)):
        raise UserError(f"{config.vm_name} is already running. Power it off first, or use another name.")
    # The terminal version asks "reuse or overwrite?". The page asks the same question.
    if config.resolved_disk_path().exists() and data.get("existing") not in ("reuse", "overwrite"):
        return {"question": "disk_exists", "name": config.resolved_disk_path().name}
    answer = launch(config, bool(data.get("window")), overwrite=data.get("existing") == "overwrite")
    if data.get("save"):
        saved = vm.save_vm_config_file(
            config, vm.DEFAULT_CONFIG_DIR / f"{vm.sanitize_vm_filename(config.vm_name)}.json")
        answer["message"] += f" Settings saved to config/{saved.name}."
    return answer


def boot_vm(data):
    disk = get_free_disk(data)
    config = vm.validate_vm_specs(disk.stem, data.get("cpu"), data.get("memory"),
                                  max(1, round(disk_size_gb(disk))), data.get("iso"))
    config.disk_path = disk
    return launch(config, bool(data.get("window")))


def power_off_vm(data):
    machine = get_running(data)
    machine.power_off()
    return {"message": f"{machine.name} is powered off.", "command": "Close the QEMU process"}


def vm_command(command, done):
    """A button that sends one QMP command to the VM."""
    def handler(data):
        machine = get_running(data)
        machine.send(command)
        return {"message": f"{machine.name} {done}.", "command": f"QMP: {command}"}
    return handler


def press_keys(data):
    keys = data.get("keys")
    if not isinstance(keys, list) or not 1 <= len(keys) <= 4 or not all(
            isinstance(key, str) and re.fullmatch(r"[a-z0-9_]{1,20}", key) for key in keys):
        raise UserError("Unknown key.")
    get_running(data).press(keys)
    return {}


def delete_vm(data):
    disk = get_free_disk(data)
    disk.unlink()
    disk.with_suffix(".qemu.log").unlink(missing_ok=True)
    return {"message": f"Deleted {disk.stem} and its disk.", "command": f"Delete vms/{disk.name}"}


def snapshot_action(option, done):
    def handler(data):
        disk, name = get_free_disk(data), text(data, "snapshot")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,39}", name):
            raise UserError("Use letters, numbers, spaces or dashes for the snapshot name, up to 40.")
        exists = name in [item["name"] for item in vm_control.list_snapshots(disk)]
        if exists == (option == "-c"):
            raise UserError(f"The snapshot {name} {'already exists' if exists else 'does not exist'}.")
        command = vm_control.change_snapshot(option, name, disk)
        return {"message": f"Snapshot {name} {done}.", "command": command}
    return handler


# ------------------------------------------------- 2 and 3. Dockerfile, build

def list_dockerfiles(data):
    return {"files": [path.relative_to(ROOT).as_posix()
                      for path in image_builder._discover_dockerfiles(ROOT)]}


def dockerfile_path(value):
    """Accept the folder (examples/app) or the file itself (examples/app/Dockerfile)."""
    path = dockerfile_manager._resolve_dockerfile_path(str(value))
    raw = Path(clean_path(str(value))).expanduser()
    return raw / "Dockerfile" if raw.is_dir() else Path(str(path)).expanduser()


def save_dockerfile(data):
    folder = text(data, "folder")
    content = str(data.get("content") or "").replace("\r\n", "\n").rstrip()
    if not folder:
        raise UserError("Choose the folder that will hold the Dockerfile.")
    if not content.strip():
        raise UserError("The Dockerfile is empty. Write at least a FROM line.")
    has_from = any(
        ln.strip().upper().startswith("FROM ")
        for ln in content.splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    )
    if not has_from:
        raise UserError("Invalid Dockerfile: must include a 'FROM <image>' instruction.")
    path = dockerfile_path(folder)
    if path.exists() and not data.get("overwrite"):
        return {"question": "file_exists", "name": path.as_posix()}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content + "\n", encoding="utf-8")
    return {"message": f"Saved {path.as_posix()}.", "path": path.as_posix()}


def build_image(data):
    path = Path(text(data, "path")).expanduser()
    if not path.is_absolute() and not path.exists() and (ROOT / path).exists():
        path = ROOT / path
    if path.is_dir():
        path = dockerfile_path(path)
    if not path.is_file():
        raise UserError("Dockerfile not found. Check the path.")
    name = text(data, "name")
    if not is_valid_image_name(name):
        raise UserError("Invalid image name. Use lowercase letters and numbers, for example my-app.")
    tag = text(data, "tag") or "latest"
    if not is_valid_tag(tag):
        raise UserError("Invalid tag. Use letters, numbers, dots or dashes, for example v1.")
    image = f"{name}:{tag}"
    job = Job(["docker", "build", "-t", image, "-f", str(path), str(path.parent)],
              f"Built {image}.")
    return {"job": job.id, "command": job.command}


# --------------------------------------------------- 4 and 7. local images

def list_images(data):
    rows, command = docker_rows("images")
    return {"command": command, "images": [
        {"id": row["ID"], "name": row["Repository"], "tag": row["Tag"],
         "size": row["Size"], "created": row.get("CreatedSince", "")} for row in rows]}


def run_image(data):
    image = image_reference(text(data, "image"))
    args = ["run", "-d"]
    host, inside = text(data, "host_port"), text(data, "container_port")
    if host or inside:
        # 127.0.0.1 keeps the container private to this computer
        args += ["-p", f"127.0.0.1:{port_number(host)}:{port_number(inside)}"]
    output, command = docker(*args, image)
    new_id = output.splitlines()[-1]
    time.sleep(1.5)             # short programs finish here, so we can show what they printed
    state, _ = docker("inspect", "--format", "{{.State.Status}} {{.State.ExitCode}}", new_id)
    status, exit_code = state.split()
    if status == "running":
        return {"message": f"{image} is running.", "command": command}
    logs = run_command(["docker", "logs", new_id])
    return {"message": f"{image} ran and finished with exit code {exit_code}.",
            "failed": exit_code != "0", "command": command,
            "output": "\n".join(part for part in (logs.output, logs.error) if part)}


def delete_image(data):
    image = text(data, "image")
    if not re.fullmatch(r"[0-9a-f]{12,64}", image):     # images without a name are deleted by ID
        image = image_reference(image)
    _, command = docker("rmi", image)
    return {"message": f"Deleted {image}.", "command": command}


# ------------------------------------------------------ 5 and 6. containers

def list_containers(data):
    rows, command = docker_rows("ps", "-a")
    return {"command": command, "containers": [
        {"id": row["ID"], "name": row["Names"], "image": row["Image"], "status": row["Status"],
         "ports": row.get("Ports", ""), "running": row["State"] == "running"} for row in rows]}


def container_action(action, done):
    def handler(data):
        target = container_id(data)
        _, command = docker(action, target)
        return {"message": f"{text(data, 'name') or target} {done}.", "command": command}
    return handler


class StatsSampler:
    """Reads CPU and memory of every container while a page is showing them."""
    KEEP = 60

    def __init__(self):
        self.samples = {}               # container ID -> list of measurements
        self.last_request = 0
        self.lock = threading.Lock()
        self.active = False

    def get(self):
        with self.lock:
            self.last_request = time.time()
            if not self.active:
                self.active = True
                threading.Thread(target=self.work, daemon=True).start()
            return {key: list(values) for key, values in self.samples.items()}

    def work(self):
        while True:
            started = time.time()
            try:
                rows, _ = docker_rows("stats", "--no-stream")
            except (UserError, ValueError):
                rows = []
            with self.lock:
                self.samples = {row["ID"]: (self.samples.get(row["ID"], []) + [{
                    "time": started, "cpu": percent(row["CPUPerc"]), "memory": percent(row["MemPerc"]),
                    "memory_text": row["MemUsage"], "network": row["NetIO"]}])[-self.KEEP:]
                    for row in rows}
                if time.time() - self.last_request > 15:    # nobody is looking
                    self.active, self.samples = False, {}
                    return
            time.sleep(max(0.5, 2 - (time.time() - started)))


def percent(value):
    try:
        return float(value.rstrip("%"))
    except ValueError:
        return 0.0


stats = StatsSampler()


def container_logs(data):
    # Errors and normal output are joined, in the order the program printed them
    program = find_tool("docker")
    if program is None:
        raise UserError("Docker is not installed. Install Docker Desktop, then refresh.")
    done = subprocess.run([program, "logs", "--tail", "300", container_id(data)], timeout=30,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return {"text": done.stdout.decode("utf-8", errors="replace")}


def container_console(data):
    """Run one command inside a container. The page remembers the folder between commands."""
    line = str(data.get("line") or "")
    if not line.strip():
        raise UserError("Type a command, for example ls.")
    script = 'cd "$1" 2>/dev/null; eval "$2" 2>&1; printf "\\n@@%s" "$PWD"'
    output, _ = docker("exec", container_id(data), "sh", "-c", script, "sh",
                       str(data.get("folder") or "."), line, timeout=30)
    shown, _, folder = output.rpartition("@@")
    return {"output": shown.rstrip(), "folder": folder,
            "command": subprocess.list2cmdline(["docker", "exec", text(data, "id")[:12], "sh", "-c", line]),
            "message": f"Ran a command in {text(data, 'name') or 'a container'}."}


# Ready programs: image, and the port of its web page inside the container (or None)
READY_APPS = {"nginx": ("nginx:alpine", 80), "apache": ("httpd:alpine", 80),
              "adminer": ("adminer:latest", 8080), "redis": ("redis:alpine", None)}


def free_port():
    for port in range(8080, 8180):
        with socket.socket() as test:
            if test.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise UserError("No free port between 8080 and 8179. Stop a container first.")


def start_ready_app(data):
    if data.get("app") not in READY_APPS:
        raise UserError("Unknown program.")
    image, inside = READY_APPS[data["app"]]
    # A readable name, with the time so that two copies can run together
    command, where = ["docker", "run", "-d", "--name", f"{data['app']}-{time.strftime('%H%M%S')}"], ""
    if inside:
        port = free_port()
        command += ["-p", f"127.0.0.1:{port}:{inside}"]
        where = f" Open http://localhost:{port}"
    job = Job([*command, image], f"{data['app']} is running.{where}")
    return {"job": job.id, "command": job.command}


# ------------------------------------------------------ 8 and 9. Docker Hub

def search_hub(data):
    term = text(data, "term")
    if not term:
        raise UserError("Type what you want to search for, for example nginx.")
    rows, command = docker_rows("search", "--limit", "25", "--no-trunc", "--", term)
    return {"command": command, "results": [
        {"name": row["Name"], "description": row["Description"], "stars": int(row["StarCount"]),
         "official": str(row["IsOfficial"]).lower() in ("true", "[ok]")} for row in rows]}


def pull_image(data):
    image = image_reference(text(data, "image"))
    job = Job(["docker", "pull", image], f"Downloaded {image}.")
    return {"job": job.id, "command": job.command}


def get_job(data):
    job = jobs.get(text(data, "id"))
    if job is None:
        raise UserError("This task no longer exists.")
    state = job.state               # read first, so "done" never arrives before the last lines
    return {"state": state, "message": job.message, "lines": job.lines[-400:]}


NOT_IN_HISTORY = ("vms/show", "vms/keys", "containers/stats", "containers/logs")


def remember(answer, error=None):
    """Add a finished action to the History page."""
    job = jobs.get(answer.get("job"))
    history.append({"time": time.time(), "job": job, "command": answer.get("command", ""),
                    "message": error or answer.get("message", ""),
                    "ok": error is None and not answer.get("failed")})
    del history[:-300]


def get_history(data):
    rows = []
    for item in reversed(history):
        job = item["job"]
        rows.append({"time": item["time"], "command": item["command"],
                     "message": job.message if job else item["message"],
                     "ok": job.state != "failed" if job else item["ok"]})
    return {"rows": rows}


ROUTES = {
    "status": get_status,
    "vms": list_vms, "vms/show": show_vm, "vms/load": load_vm_config,
    "vms/create": create_vm, "vms/boot": boot_vm, "vms/off": power_off_vm, "vms/delete": delete_vm,
    "vms/shutdown": vm_command("system_powerdown", "was asked to shut down"),
    "vms/restart": vm_command("system_reset", "restarted"),
    "vms/pause": vm_command("stop", "is paused"), "vms/resume": vm_command("cont", "continues"),
    "vms/keys": press_keys,
    "snapshots/create": snapshot_action("-c", "saved"),
    "snapshots/restore": snapshot_action("-a", "restored"),
    "snapshots/delete": snapshot_action("-d", "deleted"),
    "dockerfiles": list_dockerfiles, "dockerfiles/save": save_dockerfile,
    "images": list_images, "images/build": build_image, "images/run": run_image,
    "images/delete": delete_image,
    "containers": list_containers,
    "containers/stop": container_action("stop", "stopped"),
    "containers/start": container_action("start", "started"),
    "containers/delete": container_action("rm", "deleted"),
    "containers/stats": lambda data: stats.get(), "containers/logs": container_logs,
    "containers/console": container_console, "apps/start": start_ready_app,
    "hub/search": search_hub, "hub/pull": pull_image,
    "job": get_job, "history": get_history,
}


# ------------------------------------------------------------------ server

class Handler(BaseHTTPRequestHandler):
    def is_local(self):
        """Refuse requests that another website tries to send through the browser."""
        port = self.server.server_address[1]
        hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (
            origin is None or origin in [f"http://{host}" for host in hosts])

    def reply(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def reply_json(self, status, data):
        self.reply(status, json.dumps(data).encode("utf-8"), "application/json")

    def do_GET(self):
        if not self.is_local():
            self.reply_json(403, {"error": "Not allowed."})
        elif self.path in PAGE_FILES:
            name, content_type = PAGE_FILES[self.path]
            self.reply(200, (ROOT / "web" / name).read_bytes(), content_type)
        elif self.path.startswith("/screen/"):
            name = unquote(self.path.removeprefix("/screen/").split("?")[0])
            try:
                self.reply(200, get_running({"name": name}).screenshot(), "image/png")
            except (UserError, vm.VMError, OSError, ValueError) as error:
                self.reply_json(404, {"error": str(error)})
        else:
            self.reply_json(404, {"error": "Not found."})

    def do_POST(self):
        if not self.is_local() or self.headers.get("Content-Type") != "application/json":
            return self.reply_json(403, {"error": "Not allowed."})
        name = self.path.removeprefix("/api/")
        action = ROUTES.get(name)
        if action is None:
            return self.reply_json(404, {"error": "Not found."})
        try:
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or "{}")
            if not isinstance(data, dict):
                raise UserError("Invalid request.")
            answer = action(data)
        except (UserError, vm.VMError, OSError, ValueError, subprocess.SubprocessError) as error:
            if "/" in name and name not in NOT_IN_HISTORY:
                remember({}, error=str(error))
            return self.reply_json(400, {"error": str(error)})
        if "command" in answer and name not in ("images", "containers"):
            remember(answer)
        self.reply_json(200, answer)

    def log_message(self, *args):
        pass                        # keep the terminal quiet


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this option would let two programs share one port
    allow_reuse_address = os.name != "nt"


def start_server():
    """Use the first free port, so an old window does not block a new one."""
    for port in range(FIRST_PORT, FIRST_PORT + 20):
        try:
            return Server(("127.0.0.1", port), Handler)
        except OSError:
            continue
    raise SystemExit("Could not find a free port. Close other copies of the program and try again.")


_bg_server = None
_bg_lock = threading.Lock()


def _cleanup_running_vms():
    still_open = [name for name in running_vms if is_running(name)]
    if still_open:
        print(f"\nStill running: {', '.join(still_open)}")
        if confirm("Power them off?"):
            for name in still_open:
                running_vms[name].power_off()


def launch_gui_flow():
    """Start (or re-open) the Web GUI in the background alongside the CLI menu."""
    global _bg_server
    os.chdir(ROOT)
    with _bg_lock:
        if _bg_server is None:
            _bg_server = start_server()
            threading.Thread(target=_bg_server.serve_forever, daemon=True).start()
        address = f"http://127.0.0.1:{_bg_server.server_address[1]}"
    print(f"[OK] Cloud Management System Web GUI is open at {address}")
    print("It keeps running in the background while you use the CLI menu.")
    if os.environ.get("CMS_NO_BROWSER") != "1":
        webbrowser.open(address)
    return address


def shutdown_background_gui(interactive=True):
    """Stop the background Web GUI server (if started from main.py) on CLI exit."""
    global _bg_server
    with _bg_lock:
        server = _bg_server
        _bg_server = None
    if server is None:
        return
    try:
        if interactive:
            _cleanup_running_vms()
        server.shutdown()
    finally:
        server.server_close()


def main():
    os.chdir(ROOT)                  # paths like isos/alpine.iso start from the project folder
    server = start_server()
    address = f"http://127.0.0.1:{server.server_address[1]}"
    print(f"Cloud Management System is open at {address}")
    print("Keep this window open. Press Ctrl+C to close the program.")
    if os.environ.get("CMS_NO_BROWSER") != "1":
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        _cleanup_running_vms()
        print("\nGoodbye!")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
