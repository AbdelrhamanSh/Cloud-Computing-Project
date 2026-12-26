"""Control a running virtual machine from the graphical interface.

QEMU has a control channel called QMP: a socket that accepts JSON commands such
as "stop", "screendump" and "send-key". This file starts a VM with that channel
connected to us, and gives each command a simple function.

Creating disks and building the QEMU command is still done by vm_manager.py.
"""
import json
import platform
import socket
import struct
import subprocess
import tempfile
import threading
import time
import zlib
from pathlib import Path

from modules import vm_manager as vm

START_TIMEOUT = 20      # seconds; the first start on Windows can be slow


class RunningVM:
    """One VM that this program started."""

    def __init__(self, name, config, process, connection, command):
        self.name = name
        self.cpu, self.memory = config.cpu, config.memory
        self.process = process
        self.command = command
        self.started = time.time()
        self.lock = threading.Lock()            # one command at a time
        self.connection = connection
        self.reader = connection.makefile("r", encoding="utf-8")
        self.reader.readline()                  # QEMU says hello first
        self.send("qmp_capabilities")           # and waits for this answer

    def send(self, command, **arguments):
        """Send one QMP command and return its answer."""
        message = {"execute": command}
        if arguments:
            message["arguments"] = arguments
        try:
            with self.lock:
                self.connection.sendall(json.dumps(message).encode("utf-8") + b"\n")
                while True:
                    line = self.reader.readline()
                    if not line:
                        raise vm.QEMUExecutionError("The virtual machine has closed.")
                    answer = json.loads(line)
                    if "error" in answer:
                        raise vm.QEMUExecutionError(answer["error"]["desc"])
                    if "return" in answer:      # other lines are events, so skip them
                        return answer["return"]
        except (OSError, ValueError) as error:
            raise vm.QEMUExecutionError("The virtual machine does not answer.") from error

    def is_alive(self):
        return self.process.poll() is None

    def is_paused(self):
        return self.send("query-status")["status"] == "paused"

    def press(self, keys):
        """Press keys together, for example ["ctrl", "c"]."""
        self.send("send-key", keys=[{"type": "qcode", "data": key} for key in keys])

    def screenshot(self):
        """Return the screen of the VM as a PNG picture."""
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "screen.ppm"
            self.send("screendump", filename=str(file))
            return ppm_to_png(file.read_bytes())

    def power_off(self):
        try:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=10)
        finally:
            for handle in (self.reader, self.connection):
                try:
                    handle.close()
                except OSError:
                    pass


def ppm_to_png(data):
    """QEMU writes simple PPM pictures, but browsers need PNG."""
    kind, size, _, pixels = data.split(b"\n", 3)
    if kind != b"P6":
        raise vm.QEMUExecutionError("The screen is not ready yet.")
    width, height = map(int, size.split())
    step = width * 3
    rows = b"".join(b"\0" + pixels[start:start + step] for start in range(0, step * height, step))

    def chunk(name, body):
        return struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 1)) + chunk(b"IEND", b""))


def start_vm(config, overwrite_disk=False, window=True):
    """Create the disk if needed, start QEMU, and connect to its control channel."""
    disk = vm.create_virtual_disk(config.resolved_disk_path(), config.disk, overwrite=overwrite_disk)
    # QEMU calls us back on this port. It accepts one connection, then it is closed.
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
        command = vm.build_qemu_command(config, display=None if window else "none",
                                        extra_args=["-qmp", f"tcp:127.0.0.1:{port}"])
        log_file = disk.with_suffix(".qemu.log")
        with open(log_file, "w", encoding="utf-8") as log:
            try:
                process = subprocess.Popen(
                    command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                    # Ctrl+C in our terminal must not close the VMs
                    creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
                    start_new_session=platform.system() != "Windows")
            except OSError as error:
                raise vm.QEMUExecutionError(f"Could not start QEMU: {error}") from error

        try:
            connection = wait_for_qemu(listener, process)
            connection.settimeout(15)
            return RunningVM(disk.stem, config, process, connection, vm.VMLaunchResult(
                config, disk, command, process.pid).command_str)
        except (vm.VMError, OSError) as error:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=10)
            reason = log_file.read_text(encoding="utf-8", errors="replace").strip()
            raise vm.QEMUExecutionError(f"QEMU could not start. {reason or error}") from error


def wait_for_qemu(listener, process):
    listener.settimeout(0.3)
    deadline = time.time() + START_TIMEOUT
    while time.time() < deadline and process.poll() is None:
        try:
            return listener.accept()[0]
        except TimeoutError:
            continue
    raise vm.QEMUExecutionError("QEMU did not answer in time.")


# --------------------------------------------------------------- snapshots

def list_snapshots(disk):
    return [{"name": item["name"], "time": item["date-sec"]}
            for item in vm.get_disk_info(disk).get("snapshots", [])]


def change_snapshot(option, name, disk):
    """option: -c creates a snapshot, -a goes back to it, -d deletes it."""
    command = [vm.find_qemu_binary("qemu-img"), "snapshot", option, name, str(disk)]
    done = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
    if done.returncode != 0:
        raise vm.QEMUExecutionError(done.stderr.strip() or "The snapshot command failed.")
    return subprocess.list2cmdline(["qemu-img", *command[1:]])
