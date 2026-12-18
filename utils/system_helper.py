"""Shared helpers used by every module: run commands, check tools,
read and validate input, and print tables.

Owner: Person 1
"""
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass

# The QEMU installer for Windows does not always add itself to PATH,
# so we also look in its default folders.
QEMU_FOLDERS = [r"C:\Program Files\qemu", r"C:\Program Files (x86)\qemu", r"C:\msys64\ucrt64\bin"]
DOCKER_FOLDERS = [
    r"C:\Program Files\Docker\Docker\resources\bin",
    os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Programs\DockerDesktop\resources\bin"),
]


# ---------------------------------------------------------------- commands

@dataclass
class CommandResult:
    """What every command returns."""
    success: bool
    output: str = ""
    error: str = ""


def find_tool(name):
    """Return the full path of a program, or None if it is not installed."""
    path = shutil.which(name)
    if path is None and name.startswith("qemu"):
        path = shutil.which(name, path=os.pathsep.join(QEMU_FOLDERS))
    elif path is None and name == "docker":
        path = shutil.which(name, path=os.pathsep.join(DOCKER_FOLDERS))
    return path


def run_command(command, live=False, timeout=60):
    """Run a command and wait for it to finish.

    command: a list, for example ["docker", "images"]
    live:    True shows the output while the command runs. Use it for long
             commands (docker build, docker pull). There is no timeout, and
             output and error stay empty because they were already shown.
    """
    program = find_tool(command[0])
    if program is None:
        return CommandResult(False, error=f"'{command[0]}' is not installed or not in PATH.")

    full_command = [program] + [str(part) for part in command[1:]]
    try:
        if live:
            done = subprocess.run(full_command)
            return CommandResult(done.returncode == 0)

        done = subprocess.run(full_command, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
        return CommandResult(done.returncode == 0, done.stdout.strip(), done.stderr.strip())
    except subprocess.TimeoutExpired:
        return CommandResult(False, error=f"The command took more than {timeout} seconds.")
    except OSError as error:
        return CommandResult(False, error=f"Could not run the command: {error}")


def start_in_background(command, wait_seconds=2):
    """Start a program and return to the menu while it stays open (QEMU window).

    We wait a short time first: if the program stops with an error straight
    away (wrong option, bad ISO...), the error is returned.
    """
    program = find_tool(command[0])
    if program is None:
        return CommandResult(False, error=f"'{command[0]}' is not installed or not in PATH.")

    full_command = [program] + [str(part) for part in command[1:]]
    with tempfile.TemporaryFile() as error_file:
        try:
            process = subprocess.Popen(full_command, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=error_file)
        except OSError as error:
            return CommandResult(False, error=f"Could not start the program: {error}")

        try:
            exit_code = process.wait(timeout=wait_seconds)
        except subprocess.TimeoutExpired:
            return CommandResult(True)      # still running, so it started correctly

        error_file.seek(0)
        message = error_file.read().decode("utf-8", errors="replace").strip()
        return CommandResult(exit_code == 0, error=message)


# ------------------------------------------------------------- tool checks

def is_docker_installed():
    return find_tool("docker") is not None


def is_docker_running():
    """Asking for the server version only works when the Docker engine is on."""
    return run_command(["docker", "version", "--format", "{{.Server.Version}}"],
                       timeout=20).success


def is_qemu_installed():
    return find_tool("qemu-img") is not None and find_tool("qemu-system-x86_64") is not None


def require_docker():
    """Call this first in every Docker feature. Prints the reason if False."""
    if not is_docker_installed():
        print_error("Docker is not installed or not in PATH.")
        return False
    if not is_docker_running():
        print_error("Docker is not running. Open Docker Desktop, wait until it starts, then try again.")
        return False
    return True


def require_qemu():
    """Call this first in the VM feature. Prints the reason if False."""
    if not is_qemu_installed():
        print_error("QEMU is not installed or not in PATH.")
        return False
    return True


# -------------------------------------------------------------- validators

def is_positive_int(value):
    """True for 2 or "2". False for -2, 0, "abc", 2.5 and True."""
    if isinstance(value, (bool, float)):
        return False
    try:
        return int(value) > 0
    except (TypeError, ValueError):
        return False


def file_exists(path):
    return os.path.isfile(path)


def is_valid_image_name(name):
    """Docker image names are lowercase: nginx, my-app, user/my-app."""
    part = r"[a-z0-9]+(?:(?:\.|__?|-+)[a-z0-9]+)*"
    registry = r"(?:[a-z0-9.-]+:[0-9]+/)?"          # optional, like localhost:5000/
    return re.fullmatch(rf"{registry}{part}(?:/{part})*", name) is not None


def is_valid_tag(tag):
    """Tags: letters, digits, _ . - (up to 128), not starting with . or -"""
    return re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}", tag) is not None


# ------------------------------------------------------------------- input

def clean_path(text):
    """Remove quotes that Windows 'Copy as path' or PowerShell drag-and-drop adds."""
    return text.strip().strip('"').strip("'").strip()


def get_text(prompt, default=None):
    """Ask until the user types something. Enter alone gives the default."""
    while True:
        text = input(prompt).strip()
        if text:
            return text
        if default is not None:
            return default
        print_error("This field cannot be empty.")


def get_positive_int(prompt):
    """Ask until the user types a whole number above 0."""
    while True:
        text = input(prompt).strip()
        if is_positive_int(text):
            return int(text)
        print_error("Please enter a whole number greater than 0.")


def get_existing_file(prompt):
    """Ask until the user gives the path of a file that exists."""
    while True:
        path = clean_path(get_text(prompt))
        if file_exists(path):
            return path
        print_error(f"File not found: {path}")


def confirm(prompt):
    """Ask a yes/no question. Returns True for yes."""
    while True:
        answer = input(f"{prompt} (y/n): ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print_error("Please type y or n.")


# ------------------------------------------------------------------ output

def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_warning(message):
    print(f"[WARNING] {message}")


def print_table(headers, rows):
    """Print a table. Each column is as wide as its longest value."""
    rows = [[str(cell) for cell in row] for row in rows]
    widths = [max(len(line[i]) for line in [headers] + rows) for i in range(len(headers))]

    def format_line(cells):
        return "  ".join(cell.ljust(width) for cell, width in zip(cells, widths)).rstrip()

    print(format_line(headers))
    print("  ".join("-" * width for width in widths))
    for row in rows:
        print(format_line(row))
