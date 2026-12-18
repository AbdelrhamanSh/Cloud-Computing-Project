# Person 2 Deliverable — Virtual Machine Management (QEMU Module)

This file contains **Person 2's** complete documentation contributions ready to be merged into:
1. **Part A — User Manual Section** (for Person 3's final `User_Manual.md`)
2. **Part B — Project & Testing Report Section** (for Person 5's final `Project_Testing_Report.md`)

---

## Part A: User Manual Section (Feature 1 — Virtual Machine Management)

### 1. Prerequisites (QEMU Installation)
Before creating Virtual Machines, ensure **QEMU** (`qemu-img` and `qemu-system-x86_64`) is installed:

* **Ubuntu / Debian Linux:**
  ```bash
  sudo apt update
  sudo apt install -y qemu-system-x86 qemu-utils
  ```
* **Windows:**
  ```powershell
  winget install SoftwareFreedomConservancy.QEMU
  ```
  *(Note: `modules/vm_manager.py` automatically detects QEMU in `PATH` as well as `C:\Program Files\qemu` on Windows and `/usr/bin` on Linux.)*

### 2. Launching the VM Management Menu
* **From the Main Application:** Launch `python main.py` and choose **Option `1` (Create Virtual Machine)**.
* **Standalone Mode (Testing Person 2 Directly):**
  ```bash
  python -m modules.vm_manager
  ```

You will see the **Virtual Machine Management (QEMU)** menu:
* `[1]` Create & Launch VM (Interactive User Input)
* `[2]` Create & Launch VM (From JSON/YAML Config File)
* `[3]` List Created VMs & Virtual Disks
* `[4]` Boot an Existing Virtual Machine
* `[5]` Generate Sample JSON Config Template
* `[0]` Back / Exit VM Menu

### 3. Mode 1 — Creating a VM via Interactive Input
1. Choose `[1]` from the VM menu.
2. Enter the requested specifications when prompted (press **Enter** to accept the default shown in brackets, or type `q` to cancel):
   * **VM Name:** Display and disk name (e.g., `Ubuntu-VM`, up to 64 characters, no path slashes).
   * **CPU Cores:** Integer between `1` and `64` (e.g., `2`).
   * **RAM in MB:** Integer between `128` and `262144`, or unit shorthand such as `2048` or `2GB`.
   * **Disk Size in GB:** Integer between `1` and `2048`, or unit shorthand such as `20` or `20GB`.
   * **Bootable ISO Path:** Path to a `.iso` or `.img` OS installer file (or leave blank to create and boot an empty virtual disk).
3. Choose whether to save your settings as a reusable `.json` configuration file in `config/`.
4. The system creates `vms/<VM_Name>.qcow2` via `qemu-img`, boots the QEMU VM window via `qemu-system-x86_64`, and displays the live QEMU Process ID (PID) and exact command executed.

### 4. Mode 2 — Creating a VM from a Configuration File
1. Prepare a `.json` (or `.yaml`) configuration file such as `config/vm_config.json`:
   ```json
   {
     "vm_name": "Ubuntu-VM",
     "cpu": 2,
     "memory": 2048,
     "disk": 20,
     "iso": ""
   }
   ```
2. Choose `[2]` from the VM menu.
3. Select one of the listed files from `config/` by number (e.g., `1`), or enter a custom path to any `.json` / `.yaml` file.
4. The system validates all fields, creates or reuses the `.qcow2` virtual disk, and launches the QEMU Virtual Machine.

### 5. Common VM Errors & Troubleshooting
| Symptom / Error Message | Cause | Solution |
|---|---|---|
| `Required QEMU binary 'qemu-system-x86_64' was not found` | QEMU is not installed or installed in a custom non-standard folder | Install QEMU via `apt` / `winget` or add the QEMU folder to `PATH` |
| `ISO image file does not exist` | The `.iso` path in interactive input or JSON config cannot be found | Verify the path points to an existing `.iso` / `.img` file, or choose `[B]` to boot without an ISO |
| `Invalid JSON in 'vm_config.json'` | Syntax error (missing comma or quote) in the JSON config file | Fix the line/column indicated in the error message or generate a fresh template with Option `[5]` |
| `CPU Cores / RAM / Disk Size must be between ...` | Negative, zero, non-numeric, or out-of-range hardware value | Enter a positive integer within the displayed limits |

---

## Part B: Project & Testing Report Section (Feature 1 — QEMU VM Implementation)

### 1. Implementation Design
Feature 1 is implemented in `modules/vm_manager.py` around four clean layers:
1. **Validation & Normalization (`validate_vm_specs`, `VMConfig`)**: Enforces safe VM naming (blocking path traversal), integer bounds for CPU (`1–64`), RAM (`128–262144 MB`), and Disk (`1–2048 GB`), unit-suffix parsing (`2GB`, `20G`), and ISO file verification.
2. **Configuration Loader (`load_vm_config_file`, `save_vm_config_file`)**: Parses both standard `.json` files and flat `.yaml` files using pure Python standard library modules, supporting key aliases (`memory`/`ram`, `cpu`/`cores`) and resolving relative ISO paths against the config file directory.
3. **Cross-Platform QEMU Discovery (`find_qemu_binary`, `select_accelerator_args`)**: Locates QEMU across Linux, Windows, and macOS, probing `-accel help` to automatically enable hardware KVM acceleration on Linux when `/dev/kvm` is accessible while cleanly falling back to `tcg` software emulation on hosts without hypervisor privileges.
4. **Two-Phase VM Provisioning (`create_virtual_disk`, `create_and_launch_vm`)**:
   * **Phase 1 (Storage):** Runs `qemu-img create -f qcow2 vms/<name>.qcow2 <disk>G` to allocate thin-provisioned QCOW2 virtual storage and inspects metadata via `qemu-img info --output=json`.
   * **Phase 2 (Compute & Boot):** Launches `qemu-system-x86_64` with `-name`, `-smp`, `-m`, `-drive format=qcow2`, user-mode networking (`e1000`), and conditional `-cdrom` / `-boot` order, verifying process health over an initial startup window while redirecting logs to `vms/<name>.qemu.log`.

### 2. Technical Challenges Faced & Solutions
* **Challenge 1 — Non-Blocking VM Launch Without Silent Startup Failures:** Using `subprocess.run()` freezes the CLI until the QEMU window is closed, whereas plain `subprocess.Popen()` with unread `PIPE` streams risks silent startup errors or OS pipe buffer deadlocks.  
  *Solution:* Redirected QEMU `stdout`/`stderr` to a dedicated per-VM log file (`vms/<name>.qemu.log` closed immediately in Python after child handle inheritance) and monitored `proc.wait(timeout=1.2)`. Immediate failures raise `QEMUExecutionError` with the exact QEMU log output, while healthy VMs continue running independently.
* **Challenge 2 — Cross-Platform Accelerator Differences (Linux KVM vs Windows WHPX/TCG):** On Windows machines where WHPX is compiled into QEMU but Windows Hypervisor Platform is disabled, forcing `-accel whpx` causes startup failure.  
  *Solution:* Implemented OS-aware accelerator selection that checks `/dev/kvm` permissions on Linux and defaults safely to universal `tcg` on Windows (with optional `CMS_ENABLE_WHPX=1` opt-in).

### 3. Automated & Live Execution Test Results (`python -W error -m unittest discover -s tests -v`)
**Test Environment:** Python 3.14.5 • QEMU 11.1.0 (`qemu-img` + `qemu-system-x86_64`)  
**Total Tests Executed:** 14 / 14 Passed (`0` errors, `0` warnings)

| Test ID | Feature / Scenario | Test Input | Expected Result | Actual Result | Status |
|---|---|---|---|---|---|
| **TC-VM-01** | Create VM Specs (Interactive / No ISO) | `Ubuntu-VM, 2 CPU, 2048 MB, 20 GB` | Valid `VMConfig` object created | `VMConfig` created with normalized fields | **PASS** |
| **TC-VM-02** | Unit Suffix & ISO Path Parsing | `4 CPU, "2GB" RAM, "15G" Disk, alpine.iso` | Converts to `2048 MB`, `15 GB`, resolves ISO path | Parsed accurately & sanitized filename | **PASS** |
| **TC-VM-03** | Load Default JSON & YAML Configs | `config/vm_config.json` & `vm_config_sample.yaml` | Loads VM parameters without error | Loaded `Ubuntu-VM` (20 GB) & `Dev-Test-VM` (15 GB) | **PASS** |
| **TC-VM-04** | Negative Validation (Bad CPU/RAM/Disk/Name) | `CPU = -2`, `RAM = 64`, `Disk = 0`, `../escape` | Rejects inputs with `VMValidationError` | Clear `VMValidationError` raised; no crash | **PASS** |
| **TC-VM-05** | Missing ISO & Malformed JSON Handling | Nonexistent `.iso` & broken JSON syntax | Reports exact missing path / JSON line & column | Exact validation error message returned | **PASS** |
| **TC-VM-06** | Live QCOW2 Virtual Disk Creation | `LiveDisk.qcow2`, `5 GB` via `qemu-img` | `.qcow2` file created with `5 GiB` virtual size | Verified `format="qcow2"`, `virtual-size=5368709120` via `qemu-img info` | **PASS** |
| **TC-VM-07** | Live QEMU VM Boot (`qemu-system-x86_64`) | `Alpine-Live: 2 CPU, 1024 MB RAM, 10 GB Disk, alpine.iso` | QEMU boots Linux OS with exact CPU/RAM/Disk | Verified inside Alpine Linux 3.25 (`nproc=2`, `970 MB` RAM, `10.0G /dev/sda`) — see `screenshots/tc01_qemu_alpine_live.jpg` | **PASS** |
| **TC-VM-08** | Interactive & Config CLI Menu Flows | Simulated user input (`-1` retry -> `2 CPU`, config `#1`) | Re-prompts on bad CPU, creates VM, lists disks | Menu handled invalid retry & completed both modes | **PASS** |
