"""
Virtual Machine Management Module (Person 2 — QEMU Engineer).

Implements Feature 1 of the Cloud Management System:
  - Create & launch Virtual Machines via QEMU (`qemu-img` + `qemu-system-x86_64`)
  - Mode 1: Interactive step-by-step user input
  - Mode 2: Configuration file input (JSON and simple YAML)
  - Extras: List existing virtual disks/VMs, launch an existing VM, and export
    reusable JSON configuration templates.

Designed to be 100% cross-platform (Windows, Linux/Ubuntu, macOS) using only
the Python standard library, and runnable either standalone
(`python -m modules.vm_manager`) or via `main.py` (`create_vm_flow()`).
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess
from typing import Any

# Project root & default directories
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_VMS_DIR = PROJECT_ROOT / "vms"
DEFAULT_CONFIG_DIR = PROJECT_ROOT / "config"

# Reasonable validation bounds
MIN_CPU_CORES = 1
MAX_CPU_CORES = 64
MIN_RAM_MB = 128
MAX_RAM_MB = 262_144  # 256 GB
MIN_DISK_GB = 1
MAX_DISK_GB = 2048    # 2 TB


class VMError(Exception):
    """Base exception for Virtual Machine management errors."""


class VMValidationError(VMError):
    """Raised when VM specifications or configuration files are invalid."""


class QEMUNotFoundError(VMError):
    """Raised when required QEMU binaries cannot be located on the host."""


class QEMUExecutionError(VMError):
    """Raised when `qemu-img` or `qemu-system-x86_64` fails during execution."""


@dataclass
class VMConfig:
    """Validated specification for creating and launching a QEMU Virtual Machine."""

    vm_name: str
    cpu: int
    memory: int
    disk: int
    iso: str | None = None
    disk_path: Path | None = None

    def resolved_disk_path(self, vms_dir: Path = DEFAULT_VMS_DIR) -> Path:
        """Return the target `.qcow2` virtual disk path for this VM."""
        if self.disk_path is not None:
            return Path(self.disk_path)
        safe_stem = sanitize_vm_filename(self.vm_name)
        return Path(vms_dir) / f"{safe_stem}.qcow2"

    def to_dict(self) -> dict[str, Any]:
        """Serialize VM configuration back to the standard JSON schema."""
        return {
            "vm_name": self.vm_name,
            "cpu": self.cpu,
            "memory": self.memory,
            "disk": self.disk,
            "iso": self.iso or "",
        }


# ---------------------------------------------------------------------------
# Binary & Accelerator Discovery (Cross-Platform: Windows / Linux / macOS)
# ---------------------------------------------------------------------------

def find_qemu_binary(binary_name: str) -> str:
    """
    Locate a QEMU executable (`qemu-img` or `qemu-system-x86_64`) across OSes.

    Checks `PATH` first, then standard Windows/macOS/Linux installation paths
    so QEMU works even if the installer did not update the current shell PATH.
    """
    found = shutil.which(binary_name)
    if found:
        return found

    system = platform.system().lower()
    candidates: list[Path] = []
    if system == "windows":
        exe = f"{binary_name}.exe"
        candidates.extend([
            Path(r"C:\Program Files\qemu") / exe,
            Path(r"C:\Program Files (x86)\qemu") / exe,
            Path(r"C:\qemu") / exe,
        ])
    elif system == "darwin":
        candidates.extend([
            Path("/opt/homebrew/bin") / binary_name,
            Path("/usr/local/bin") / binary_name,
        ])
    else:
        candidates.extend([
            Path("/usr/bin") / binary_name,
            Path("/usr/local/bin") / binary_name,
        ])
        if binary_name == "qemu-system-x86_64":
            kvm_wrapper = shutil.which("kvm")
            if kvm_wrapper:
                return kvm_wrapper

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)

    install_hint = (
        "Install QEMU from https://www.qemu.org/download/ and ensure it is in PATH "
        "(Ubuntu/Debian: 'sudo apt install qemu-system-x86 qemu-utils' | "
        "Windows: 'winget install SoftwareFreedomConservancy.QEMU')."
    )
    raise QEMUNotFoundError(f"Required QEMU binary '{binary_name}' was not found. {install_hint}")


def get_supported_accelerators(qemu_system_bin: str | None = None) -> list[str]:
    """Query `qemu-system-x86_64 -accel help` and return supported accelerators."""
    try:
        binary = qemu_system_bin or find_qemu_binary("qemu-system-x86_64")
        result = subprocess.run(
            [binary, "-accel", "help"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        known = {"kvm", "whpx", "hvf", "nvmm", "xen", "tcg"}
        supported: list[str] = []
        for line in (result.stdout + "\n" + result.stderr).splitlines():
            token = line.strip().lower()
            if token in known and token not in supported:
                supported.append(token)
        return supported or ["tcg"]
    except Exception:
        return ["tcg"]


def select_accelerator_args(qemu_system_bin: str | None = None) -> list[str]:
    """
    Build platform-appropriate `-accel` arguments with automatic fallback to `tcg`.

    QEMU evaluates multiple `-accel` flags in order and falls back gracefully if
    hardware virtualization (KVM / WHPX / HVF) is unavailable or disabled.
    """
    supported = get_supported_accelerators(qemu_system_bin)
    system = platform.system().lower()
    args: list[str] = []

    if system == "linux" and "kvm" in supported:
        kvm_dev = Path("/dev/kvm")
        if kvm_dev.exists() and os.access(kvm_dev, os.R_OK | os.W_OK):
            args.extend(["-accel", "kvm"])
    elif system == "darwin" and "hvf" in supported:
        args.extend(["-accel", "hvf"])
    elif system == "windows" and "whpx" in supported:
        # Only place whpx ahead of tcg if explicitly requested via env var,
        # because WHPX prints noisy errors or aborts on Windows hosts without
        # Windows Hypervisor Platform enabled. TCG works reliably everywhere.
        if os.environ.get("CMS_ENABLE_WHPX", "").strip() == "1":
            args.extend(["-accel", "whpx"])

    if "tcg" in supported or not args:
        args.extend(["-accel", "tcg"])
    return args


# ---------------------------------------------------------------------------
# Input Parsing & Validation
# ---------------------------------------------------------------------------

def sanitize_vm_filename(vm_name: str) -> str:
    """Convert a VM display name into a safe cross-platform filename stem."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", vm_name.strip())
    cleaned = cleaned.strip("._-")
    if not cleaned:
        raise VMValidationError("VM name must contain at least one letter or number.")
    return cleaned


def _parse_int_with_optional_unit(
    raw_value: Any,
    field_label: str,
    unit_multipliers: dict[str, int] | None = None,
) -> int:
    """Parse an integer value, optionally accepting unit suffixes like '2048MB' or '2GB'."""
    if isinstance(raw_value, bool):
        raise VMValidationError(f"{field_label} must be a positive integer, not a boolean.")
    if isinstance(raw_value, int):
        return raw_value
    if isinstance(raw_value, float):
        if raw_value.is_integer():
            return int(raw_value)
        raise VMValidationError(f"{field_label} must be a whole number (got {raw_value}).")

    text = str(raw_value).strip()
    if not text:
        raise VMValidationError(f"{field_label} cannot be empty.")

    match = re.fullmatch(r"([+-]?\d+)\s*([A-Za-z]*)", text)
    if not match:
        raise VMValidationError(f"{field_label} must be a valid integer (got '{raw_value}').")

    number = int(match.group(1))
    suffix = match.group(2).upper()
    if suffix:
        if not unit_multipliers or suffix not in unit_multipliers:
            allowed = ", ".join(sorted(unit_multipliers or {})) or "none"
            raise VMValidationError(
                f"Invalid unit '{suffix}' for {field_label} (supported units: {allowed})."
            )
        number *= unit_multipliers[suffix]
    return number


def validate_vm_specs(
    vm_name: Any,
    cpu: Any,
    memory: Any,
    disk: Any,
    iso: Any = None,
    *,
    base_dir: Path | None = None,
    require_existing_iso: bool = True,
) -> VMConfig:
    """
    Validate all VM parameters and return a normalized `VMConfig`.

    Parameters
    ----------
    vm_name : str
        Human-readable VM name (e.g., `"Ubuntu-VM"`).
    cpu : int | str
        Virtual CPU cores (`1`–`64`).
    memory : int | str
        RAM allocation in MB (`128`–`262144`), or with `MB`/`GB` suffix.
    disk : int | str
        Virtual disk size in GB (`1`–`2048`), or with `G`/`GB` suffix.
    iso : str | None
        Optional path to a bootable `.iso` / `.img` installer image. Empty string
        or `None` creates/boots the VM without attaching an optical disc.
    base_dir : Path | None
        Optional directory used to resolve relative ISO paths (e.g., config file folder).
    require_existing_iso : bool
        When `True` (default), raises `VMValidationError` if a non-empty `iso`
        path does not exist on disk.
    """
    if not isinstance(vm_name, str) or not vm_name.strip():
        raise VMValidationError("VM Name cannot be empty.")
    clean_name = vm_name.strip()
    if len(clean_name) > 64:
        raise VMValidationError("VM Name must be 64 characters or fewer.")
    if any(sep in clean_name for sep in ("/", "\\", "..")):
        raise VMValidationError("VM Name cannot contain path separators ('/', '\\', '..').")
    sanitize_vm_filename(clean_name)

    cpu_cores = _parse_int_with_optional_unit(cpu, "CPU Cores")
    if not (MIN_CPU_CORES <= cpu_cores <= MAX_CPU_CORES):
        raise VMValidationError(
            f"CPU Cores must be between {MIN_CPU_CORES} and {MAX_CPU_CORES} (got {cpu_cores})."
        )

    ram_mb = _parse_int_with_optional_unit(
        memory,
        "RAM (MB)",
        unit_multipliers={"M": 1, "MB": 1, "G": 1024, "GB": 1024},
    )
    if not (MIN_RAM_MB <= ram_mb <= MAX_RAM_MB):
        raise VMValidationError(
            f"RAM must be between {MIN_RAM_MB} MB and {MAX_RAM_MB} MB (got {ram_mb} MB)."
        )

    disk_gb = _parse_int_with_optional_unit(
        disk,
        "Disk Size (GB)",
        unit_multipliers={"G": 1, "GB": 1, "T": 1024, "TB": 1024},
    )
    if not (MIN_DISK_GB <= disk_gb <= MAX_DISK_GB):
        raise VMValidationError(
            f"Disk Size must be between {MIN_DISK_GB} GB and {MAX_DISK_GB} GB (got {disk_gb} GB)."
        )

    resolved_iso: str | None = None
    if iso is not None and str(iso).strip():
        raw_iso = str(iso).strip().strip('"').strip("'")
        iso_path = Path(raw_iso).expanduser()
        if not iso_path.is_absolute():
            # Check relative to CWD first, then base_dir, then PROJECT_ROOT
            cwd_candidate = Path.cwd() / iso_path
            if cwd_candidate.exists():
                iso_path = cwd_candidate
            elif base_dir is not None and (base_dir / iso_path).exists():
                iso_path = base_dir / iso_path
            elif (PROJECT_ROOT / iso_path).exists():
                iso_path = PROJECT_ROOT / iso_path
            elif base_dir is not None:
                iso_path = base_dir / iso_path
            else:
                iso_path = cwd_candidate

        iso_path = iso_path.resolve()
        if require_existing_iso:
            if not iso_path.exists():
                raise VMValidationError(f"ISO image file does not exist: '{iso_path}'")
            if not iso_path.is_file():
                raise VMValidationError(f"ISO path points to a directory, not a file: '{iso_path}'")
            if iso_path.suffix.lower() not in {".iso", ".img"}:
                raise VMValidationError(
                    f"ISO path must end with '.iso' or '.img' (got '{iso_path.name}')."
                )
        resolved_iso = str(iso_path)

    return VMConfig(
        vm_name=clean_name,
        cpu=cpu_cores,
        memory=ram_mb,
        disk=disk_gb,
        iso=resolved_iso,
    )


# ---------------------------------------------------------------------------
# Configuration File Parsing (JSON + Simple Key-Value YAML)
# ---------------------------------------------------------------------------

def _parse_simple_yaml(text: str) -> dict[str, Any]:
    """Minimal pure-Python parser for flat `key: value` YAML configuration files."""
    data: dict[str, Any] = {}
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if ":" not in stripped:
            raise VMValidationError(f"Invalid YAML syntax on line {line_no}: '{raw_line}'")
        key, val = stripped.split(":", 1)
        key = key.strip()
        val = val.strip()
        # Strip inline comment if unquoted
        if val and val[0] not in {'"', "'"} and " #" in val:
            val = val.split(" #", 1)[0].strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {'"', "'"}:
            val = val[1:-1]
        elif val.lower() in {"null", "none", "~", ""}:
            val = None
        elif re.fullmatch(r"[+-]?\d+", val):
            val = int(val)
        data[key] = val
    return data


def _extract_key(mapping: dict[str, Any], aliases: tuple[str, ...], required: bool = True) -> Any:
    """Fetch a value from a case-insensitive config dictionary supporting key aliases."""
    lowered = {str(k).strip().lower(): v for k, v in mapping.items()}
    for alias in aliases:
        if alias in lowered:
            return lowered[alias]
    if required:
        primary = aliases[0]
        raise VMValidationError(
            f"Missing required field '{primary}' in configuration file "
            f"(accepted keys: {', '.join(aliases)})."
        )
    return None


def load_vm_config_file(
    config_path: str | Path,
    *,
    require_existing_iso: bool = True,
) -> VMConfig:
    """
    Read and validate a VM configuration file (`.json`, `.yaml`, or `.yml`).

    Supports the standard JSON schema:
        {
          "vm_name": "Ubuntu-VM",
          "cpu": 2,
          "memory": 2048,
          "disk": 20,
          "iso": "ubuntu.iso"
        }
    """
    path = Path(str(config_path).strip().strip('"').strip("'")).expanduser()
    if not path.exists():
        raise VMValidationError(f"Configuration file not found: '{path}'")
    if not path.is_file():
        raise VMValidationError(f"Configuration path is not a file: '{path}'")

    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise VMValidationError(f"Could not read configuration file '{path}': {exc}") from exc

    if not raw_text.strip():
        raise VMValidationError(f"Configuration file is empty: '{path}'")

    suffix = path.suffix.lower()
    if suffix in {".yaml", ".yml"}:
        parsed = _parse_simple_yaml(raw_text)
    else:
        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise VMValidationError(
                f"Invalid JSON in '{path.name}' (line {exc.lineno}, column {exc.colno}): {exc.msg}"
            ) from exc

    if not isinstance(parsed, dict):
        raise VMValidationError("Configuration file root must be a JSON/YAML object (key-value map).")

    vm_name = _extract_key(parsed, ("vm_name", "name"))
    cpu = _extract_key(parsed, ("cpu", "cpus", "cores", "cpu_cores"))
    memory = _extract_key(parsed, ("memory", "ram", "ram_mb", "memory_mb"))
    disk = _extract_key(parsed, ("disk", "disk_gb", "disk_size"))
    iso = _extract_key(parsed, ("iso", "iso_path", "cdrom"), required=False)

    return validate_vm_specs(
        vm_name=vm_name,
        cpu=cpu,
        memory=memory,
        disk=disk,
        iso=iso,
        base_dir=path.resolve().parent,
        require_existing_iso=require_existing_iso,
    )


def save_vm_config_file(config: VMConfig, destination: str | Path) -> Path:
    """Save a `VMConfig` object to a formatted JSON configuration file."""
    dest_path = Path(destination).expanduser()
    if dest_path.suffix.lower() != ".json":
        dest_path = dest_path.with_suffix(".json")
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    dest_path.write_text(json.dumps(config.to_dict(), indent=2) + "\n", encoding="utf-8")
    return dest_path.resolve()


# ---------------------------------------------------------------------------
# QEMU Disk Creation, Inspection & VM Execution
# ---------------------------------------------------------------------------

def create_virtual_disk(
    disk_path: str | Path,
    size_gb: int,
    *,
    overwrite: bool = False,
) -> Path:
    """
    Create a QCOW2 virtual hard disk using `qemu-img create -f qcow2 <path> <size>G`.

    Returns the resolved path to the created `.qcow2` disk file.
    """
    if size_gb < MIN_DISK_GB or size_gb > MAX_DISK_GB:
        raise VMValidationError(f"Disk size must be between {MIN_DISK_GB} and {MAX_DISK_GB} GB.")

    qemu_img = find_qemu_binary("qemu-img")
    target = Path(disk_path).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.exists() and not overwrite:
        return target

    cmd = [qemu_img, "create", "-f", "qcow2", str(target), f"{size_gb}G"]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if result.returncode != 0:
        err_msg = (result.stderr or result.stdout).strip() or "Unknown qemu-img failure"
        raise QEMUExecutionError(f"Failed to create virtual disk: {err_msg}")
    return target


def get_disk_info(disk_path: str | Path) -> dict[str, Any]:
    """Inspect a virtual disk image using `qemu-img info --output=json`."""
    qemu_img = find_qemu_binary("qemu-img")
    target = Path(disk_path).expanduser().resolve()
    if not target.is_file():
        raise VMValidationError(f"Virtual disk not found: '{target}'")

    result = subprocess.run(
        [qemu_img, "info", "--output=json", str(target)],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if result.returncode != 0:
        err_msg = (result.stderr or result.stdout).strip() or "Could not inspect disk"
        raise QEMUExecutionError(f"qemu-img info failed: {err_msg}")
    return json.loads(result.stdout)


def build_qemu_command(
    config: VMConfig,
    *,
    vms_dir: Path = DEFAULT_VMS_DIR,
    display: str | None = None,
    extra_args: list[str] | None = None,
) -> list[str]:
    """
    Construct the cross-platform `qemu-system-x86_64` command list for a VM.

    Includes:
      - `-name <vm_name>`
      - `-smp <cpu>`
      - `-m <memory>`
      - `-drive file=<disk.qcow2>,format=qcow2,if=ide`
      - `-cdrom <iso> -boot order=dc` (when an ISO image is attached)
      - Platform-appropriate `-accel` (`kvm` on Linux when available, `tcg` fallback)
      - User-mode networking (`-netdev user,id=net0 -device e1000,netdev=net0`)
    """
    qemu_bin = find_qemu_binary("qemu-system-x86_64")
    disk_file = config.resolved_disk_path(vms_dir).resolve()

    cmd: list[str] = [
        qemu_bin,
        "-name",
        config.vm_name,
        *select_accelerator_args(qemu_bin),
        "-smp",
        str(config.cpu),
        "-m",
        str(config.memory),
        "-drive",
        f"file={disk_file},format=qcow2,if=ide",
        "-netdev",
        "user,id=net0",
        "-device",
        "e1000,netdev=net0",
    ]

    if config.iso:
        cmd.extend(["-cdrom", str(Path(config.iso).resolve()), "-boot", "order=dc"])
    else:
        cmd.extend(["-boot", "order=c"])

    if display:
        cmd.extend(["-display", display])

    if extra_args:
        cmd.extend(extra_args)

    return cmd


@dataclass
class VMLaunchResult:
    """Details returned after creating and starting a QEMU Virtual Machine."""

    config: VMConfig
    disk_path: Path
    command: list[str]
    pid: int | None
    process: subprocess.Popen[bytes] | None = None

    @property
    def command_str(self) -> str:
        """Human-readable shell representation of the QEMU command."""
        if platform.system().lower() == "windows":
            return subprocess.list2cmdline(self.command)
        return shlex.join(self.command)


def create_and_launch_vm(
    config: VMConfig,
    *,
    vms_dir: Path = DEFAULT_VMS_DIR,
    overwrite_disk: bool = False,
    display: str | None = None,
    startup_verify_seconds: float = 1.2,
    dry_run: bool = False,
) -> VMLaunchResult:
    """
    End-to-end VM creation & startup:
      1. Create (or reuse) the `.qcow2` virtual hard disk via `qemu-img`.
      2. Launch the VM process via `qemu-system-x86_64`.
      3. Verify the QEMU process stays alive past initial startup checks so any
         bad flag, missing BIOS, or excessive RAM allocation error is surfaced
         immediately instead of failing silently.
    """
    disk_path = create_virtual_disk(
        config.resolved_disk_path(vms_dir),
        config.disk,
        overwrite=overwrite_disk,
    )
    cmd = build_qemu_command(config, vms_dir=vms_dir, display=display)

    if dry_run:
        return VMLaunchResult(config=config, disk_path=disk_path, command=cmd, pid=None)

    creationflags = 0
    if platform.system().lower() == "windows" and display != "none":
        # Detach console control signals so Ctrl+C in CLI doesn't kill running VMs
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)

    log_path = disk_path.with_suffix(".qemu.log")
    try:
        with open(log_path, "w", encoding="utf-8") as log_file:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
            )
    except OSError as exc:
        raise QEMUExecutionError(f"Failed to start QEMU process: {exc}") from exc

    try:
        proc.wait(timeout=startup_verify_seconds)
        # If wait() returns within `startup_verify_seconds`, QEMU exited early.
        if proc.returncode != 0:
            log_output = ""
            if log_path.is_file():
                log_output = log_path.read_text(encoding="utf-8", errors="replace").strip()
            details = log_output or f"Exit code {proc.returncode}"
            raise QEMUExecutionError(f"QEMU terminated during startup: {details}")
    except subprocess.TimeoutExpired:
        # Expected path: QEMU booted cleanly and is actively running!
        pass

    return VMLaunchResult(
        config=config,
        disk_path=disk_path,
        command=cmd,
        pid=proc.pid,
        process=proc,
    )


def list_existing_vms(vms_dir: Path = DEFAULT_VMS_DIR) -> list[dict[str, Any]]:
    """Scan `vms_dir` for `.qcow2` virtual disks and return metadata for each."""
    if not vms_dir.exists():
        return []

    records: list[dict[str, Any]] = []
    for qcow2 in sorted(vms_dir.glob("*.qcow2")):
        entry: dict[str, Any] = {
            "name": qcow2.stem,
            "disk_path": qcow2.resolve(),
            "actual_mb": round(qcow2.stat().st_size / (1024 * 1024), 2),
            "virtual_gb": None,
            "format": "qcow2",
        }
        try:
            info = get_disk_info(qcow2)
            vbytes = info.get("virtual-size")
            if isinstance(vbytes, int):
                entry["virtual_gb"] = round(vbytes / (1024 ** 3), 2)
            if "actual-size" in info and isinstance(info["actual-size"], int):
                entry["actual_mb"] = round(info["actual-size"] / (1024 * 1024), 2)
            entry["format"] = info.get("format", "qcow2")
        except VMError:
            pass
        records.append(entry)
    return records


# ---------------------------------------------------------------------------
# Interactive Console UI Flows (Compatible with `main.py` & Standalone Run)
# ---------------------------------------------------------------------------

def _print_header(title: str) -> None:
    line = "=" * 66
    print(f"\n{line}\n  {title}\n{line}")


def _prompt_with_retry(prompt_text: str, default: str | None = None) -> str:
    """Read user input cleanly; raises KeyboardInterrupt if user types 'q' or EOF."""
    suffix = f" [{default}]" if default is not None else ""
    raw = input(f"  {prompt_text}{suffix}: ").strip()
    if raw.lower() in {"q", "quit", "cancel"}:
        raise KeyboardInterrupt("Cancelled by user.")
    if not raw and default is not None:
        return default
    return raw


def _print_vm_summary(result: VMLaunchResult) -> None:
    print("\n  +--------------------------------------------------------------+")
    print("  |           VIRTUAL MACHINE CREATED & LAUNCHED                 |")
    print("  +--------------------------------------------------------------+")
    print(f"  | VM Name      : {result.config.vm_name}")
    print(f"  | CPU Cores    : {result.config.cpu} vCPU(s)")
    print(f"  | Memory (RAM) : {result.config.memory} MB")
    print(f"  | Virtual Disk : {result.disk_path} ({result.config.disk} GB, qcow2)")
    print(f"  | Boot ISO     : {result.config.iso or 'None (Empty Disk / Existing OS Boot)'}")
    if result.pid is not None:
        print(f"  | QEMU PID     : {result.pid} (Running)")
    print("  +--------------------------------------------------------------+")
    print(f"  Executed Command:\n    {result.command_str}\n")


def _check_existing_disk_choice(disk_path: Path) -> bool:
    """Ask whether to reuse or overwrite if the target `.qcow2` disk already exists."""
    if not disk_path.exists():
        return False
    print(f"\n  [!] Virtual disk already exists: {disk_path.name}")
    choice = _prompt_with_retry(
        "Choose [R]euse existing disk or [O]verwrite with a fresh blank disk",
        default="R",
    ).upper()
    return choice.startswith("O")


def create_vm_interactive_flow(vms_dir: Path = DEFAULT_VMS_DIR) -> None:
    """Feature 1 (Mode 1): Interactive step-by-step VM creation and launch."""
    _print_header("INTERACTIVE VM SETUP — ENTER SPECS MANUALLY (QEMU)")
    print("  (Tip: Type 'q' at any prompt to cancel and return to the menu.)\n")

    try:
        find_qemu_binary("qemu-img")
        find_qemu_binary("qemu-system-x86_64")
    except QEMUNotFoundError as exc:
        print(f"\n  [ERROR] {exc}")
        return

    try:
        while True:
            vm_name = _prompt_with_retry("Enter VM Name", default="Ubuntu-VM")
            try:
                sanitize_vm_filename(vm_name)
                if any(sep in vm_name for sep in ("/", "\\", "..")) or len(vm_name) > 64:
                    raise VMValidationError("VM Name must be <= 64 chars with no path slashes.")
                break
            except VMValidationError as exc:
                print(f"    [Invalid] {exc}")

        host_cpus = os.cpu_count() or 4
        while True:
            cpu_raw = _prompt_with_retry(f"Enter CPU Cores (1-{MAX_CPU_CORES}, host has {host_cpus})", default="2")
            try:
                cpu_val = _parse_int_with_optional_unit(cpu_raw, "CPU Cores")
                if not (MIN_CPU_CORES <= cpu_val <= MAX_CPU_CORES):
                    raise VMValidationError(f"Must be between {MIN_CPU_CORES} and {MAX_CPU_CORES}.")
                break
            except VMValidationError as exc:
                print(f"    [Invalid] {exc}")

        while True:
            ram_raw = _prompt_with_retry("Enter RAM in MB (e.g. 2048 or 2GB)", default="2048")
            try:
                ram_val = _parse_int_with_optional_unit(
                    ram_raw,
                    "RAM (MB)",
                    unit_multipliers={"M": 1, "MB": 1, "G": 1024, "GB": 1024},
                )
                if not (MIN_RAM_MB <= ram_val <= MAX_RAM_MB):
                    raise VMValidationError(f"Must be between {MIN_RAM_MB} MB and {MAX_RAM_MB} MB.")
                break
            except VMValidationError as exc:
                print(f"    [Invalid] {exc}")

        while True:
            disk_raw = _prompt_with_retry("Enter Disk Size in GB (e.g. 20)", default="20")
            try:
                disk_val = _parse_int_with_optional_unit(
                    disk_raw,
                    "Disk Size (GB)",
                    unit_multipliers={"G": 1, "GB": 1, "T": 1024, "TB": 1024},
                )
                if not (MIN_DISK_GB <= disk_val <= MAX_DISK_GB):
                    raise VMValidationError(f"Must be between {MIN_DISK_GB} GB and {MAX_DISK_GB} GB.")
                break
            except VMValidationError as exc:
                print(f"    [Invalid] {exc}")

        while True:
            iso_raw = _prompt_with_retry("Enter Bootable ISO Path (leave blank for none)", default="")
            try:
                config = validate_vm_specs(
                    vm_name=vm_name,
                    cpu=cpu_val,
                    memory=ram_val,
                    disk=disk_val,
                    iso=iso_raw or None,
                )
                break
            except VMValidationError as exc:
                print(f"    [Invalid] {exc}")

        save_choice = _prompt_with_retry("Save these specs to a reusable JSON config file? (y/N)", default="n")
        if save_choice.lower().startswith("y"):
            cfg_file = DEFAULT_CONFIG_DIR / f"{sanitize_vm_filename(config.vm_name)}.json"
            saved_to = save_vm_config_file(config, cfg_file)
            print(f"  [+] Saved configuration to: {saved_to}")

        overwrite = _check_existing_disk_choice(config.resolved_disk_path(vms_dir))
        print("\n  [*] Creating virtual disk and starting QEMU Virtual Machine...")
        result = create_and_launch_vm(config, vms_dir=vms_dir, overwrite_disk=overwrite)
        _print_vm_summary(result)

    except KeyboardInterrupt:
        print("\n  [Cancelled] Returned to VM menu.")
    except VMError as exc:
        print(f"\n  [ERROR] {exc}")


def create_vm_from_config_flow(
    vms_dir: Path = DEFAULT_VMS_DIR,
    config_dir: Path = DEFAULT_CONFIG_DIR,
) -> None:
    """Feature 1 (Mode 2): Create and launch a VM from a JSON/YAML configuration file."""
    _print_header("LOAD & LAUNCH VM FROM CONFIG FILE (JSON / YAML)")

    try:
        find_qemu_binary("qemu-img")
        find_qemu_binary("qemu-system-x86_64")
    except QEMUNotFoundError as exc:
        print(f"\n  [ERROR] {exc}")
        return

    available_configs: list[Path] = []
    if config_dir.exists():
        available_configs = sorted(
            [p for p in config_dir.iterdir() if p.is_file() and p.suffix.lower() in {".json", ".yaml", ".yml"}]
        )

    if available_configs:
        print("  Available configuration files in 'config/':")
        for idx, cfg_path in enumerate(available_configs, start=1):
            print(f"    [{idx}] {cfg_path.name}  ({cfg_path})")
        print()

    default_hint = "1" if available_configs else str(config_dir / "vm_config.json")
    try:
        selection = _prompt_with_retry(
            "Select a config number or enter full path to a .json/.yaml file",
            default=default_hint,
        )
        if selection.isdigit() and available_configs:
            choice_idx = int(selection)
            if 1 <= choice_idx <= len(available_configs):
                chosen_path = available_configs[choice_idx - 1]
            else:
                print(f"\n  [ERROR] Invalid selection '{selection}'. Choose 1-{len(available_configs)}.")
                return
        else:
            chosen_path = Path(selection)

        try:
            config = load_vm_config_file(chosen_path, require_existing_iso=True)
        except VMValidationError as exc:
            # If the only issue is a sample ISO placeholder that doesn't exist yet on disk,
            # show the validation error clearly AND offer to proceed without ISO or pick another ISO.
            if "ISO image file does not exist" in str(exc):
                print(f"\n  [Validation Warning] {exc}")
                fallback = _prompt_with_retry(
                    "Boot this VM without the missing ISO [B], enter another ISO path [P], or [C]ancel?",
                    default="B",
                ).upper()
                if fallback.startswith("B"):
                    config = load_vm_config_file(chosen_path, require_existing_iso=False)
                    config.iso = None
                elif fallback.startswith("P"):
                    new_iso = _prompt_with_retry("Enter valid ISO path")
                    temp_cfg = load_vm_config_file(chosen_path, require_existing_iso=False)
                    config = validate_vm_specs(
                        vm_name=temp_cfg.vm_name,
                        cpu=temp_cfg.cpu,
                        memory=temp_cfg.memory,
                        disk=temp_cfg.disk,
                        iso=new_iso,
                        require_existing_iso=True,
                    )
                else:
                    print("  [Cancelled] Operation aborted.")
                    return
            else:
                print(f"\n  [Validation Error] {exc}")
                return

        print(
            f"\n  Loaded Config -> Name: {config.vm_name} | CPU: {config.cpu} | "
            f"RAM: {config.memory} MB | Disk: {config.disk} GB | ISO: {config.iso or 'None'}"
        )
        overwrite = _check_existing_disk_choice(config.resolved_disk_path(vms_dir))
        print("\n  [*] Creating virtual disk and starting QEMU Virtual Machine...")
        result = create_and_launch_vm(config, vms_dir=vms_dir, overwrite_disk=overwrite)
        _print_vm_summary(result)

    except KeyboardInterrupt:
        print("\n  [Cancelled] Returned to VM menu.")
    except VMError as exc:
        print(f"\n  [ERROR] {exc}")


def list_vms_flow(vms_dir: Path = DEFAULT_VMS_DIR) -> None:
    """Display a formatted table of all created QCOW2 virtual disks in `vms/`."""
    _print_header("EXISTING VIRTUAL MACHINES & VIRTUAL DISKS")
    vms = list_existing_vms(vms_dir)
    if not vms:
        print(f"  No virtual disks found in '{vms_dir}'. Create a VM first!\n")
        return

    print(f"  {'#':<4} {'VM / Disk Name':<24} {'Format':<8} {'Virtual Size':<14} {'Host Disk Used':<15}")
    print("  " + "-" * 67)
    for idx, vm in enumerate(vms, start=1):
        vsize = f"{vm['virtual_gb']} GB" if vm["virtual_gb"] is not None else "N/A"
        asize = f"{vm['actual_mb']} MB"
        print(f"  {idx:<4} {vm['name']:<24} {vm['format']:<8} {vsize:<14} {asize:<15}")
    print()


def boot_existing_vm_flow(vms_dir: Path = DEFAULT_VMS_DIR) -> None:
    """Start an already-created `.qcow2` virtual disk with user-chosen CPU/RAM."""
    _print_header("BOOT AN EXISTING VIRTUAL MACHINE")
    vms = list_existing_vms(vms_dir)
    if not vms:
        print(f"  No existing virtual disks found in '{vms_dir}'.\n")
        return

    for idx, vm in enumerate(vms, start=1):
        vsize = f"{vm['virtual_gb']} GB" if vm["virtual_gb"] is not None else "?"
        print(f"    [{idx}] {vm['name']}  ({vsize}, {vm['disk_path'].name})")
    print()

    try:
        choice = _prompt_with_retry(f"Select VM number (1-{len(vms)})", default="1")
        if not choice.isdigit() or not (1 <= int(choice) <= len(vms)):
            print("  [ERROR] Invalid VM selection.")
            return
        selected = vms[int(choice) - 1]
        cpu_raw = _prompt_with_retry("CPU Cores", default="2")
        ram_raw = _prompt_with_retry("RAM (MB)", default="2048")
        iso_raw = _prompt_with_retry("Optional Boot ISO Path (leave blank to boot from virtual disk)", default="")

        disk_gb = max(1, int(round(selected["virtual_gb"] or 20)))
        config = validate_vm_specs(
            vm_name=selected["name"],
            cpu=cpu_raw,
            memory=ram_raw,
            disk=disk_gb,
            iso=iso_raw or None,
        )
        config.disk_path = selected["disk_path"]
        print("\n  [*] Launching QEMU Virtual Machine...")
        result = create_and_launch_vm(config, vms_dir=vms_dir, overwrite_disk=False)
        _print_vm_summary(result)
    except KeyboardInterrupt:
        print("\n  [Cancelled] Returned to VM menu.")
    except VMError as exc:
        print(f"\n  [ERROR] {exc}")


def generate_sample_config_flow(config_dir: Path = DEFAULT_CONFIG_DIR) -> None:
    """Generate a ready-to-edit JSON VM configuration template."""
    _print_header("GENERATE SAMPLE VM CONFIGURATION FILE")
    try:
        filename = _prompt_with_retry("Output JSON filename", default="custom_vm_config.json")
        sample = VMConfig(vm_name="Ubuntu-VM", cpu=2, memory=2048, disk=20, iso="")
        saved = save_vm_config_file(sample, config_dir / filename)
        print(f"\n  [+] Sample configuration written to: {saved}\n")
    except KeyboardInterrupt:
        print("\n  [Cancelled] Returned to VM menu.")
    except OSError as exc:
        print(f"\n  [ERROR] Could not write configuration file: {exc}")


def create_vm_flow() -> None:
    """
    Main public entry point for Feature 1 (called by `main.py` Option 1).

    Provides direct access to both required VM creation modes (Interactive Input
    and Configuration File Input) plus listing/booting existing VMs.
    """
    while True:
        _print_header("VIRTUAL MACHINE MANAGEMENT (QEMU)")
        print("  [1] Interactive VM Setup (Enter Specs Manually)")
        print("  [2] Load VM from Config File (JSON / YAML)")
        print("  [3] List Created VMs & Virtual Disks")
        print("  [4] Boot an Existing Virtual Machine")
        print("  [5] Generate Sample JSON Config Template")
        print("  [0] Back / Exit VM Menu")
        print("-" * 66)

        try:
            choice = input("  Select an option (0-5): ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if choice == "1":
            create_vm_interactive_flow()
        elif choice == "2":
            create_vm_from_config_flow()
        elif choice == "3":
            list_vms_flow()
        elif choice == "4":
            boot_existing_vm_flow()
        elif choice == "5":
            generate_sample_config_flow()
        elif choice == "0":
            break
        else:
            print("  [!] Invalid choice. Please enter a number between 0 and 5.")


if __name__ == "__main__":
    create_vm_flow()
