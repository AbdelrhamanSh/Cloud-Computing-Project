# Cloud Management System — Project & Testing Report

**Course:** Cloud Computing and Networking  
**Project:** Cloud Management System (QEMU & Docker)  

---

## 1. Introduction & Objectives

Virtual machines and containers are two foundational building blocks of modern cloud computing. In practice, managing both requires switching between separate command-line tools (`qemu-img`, `qemu-system-x86_64`, and `docker`) with numerous flags that are easy to mistype.

The **Cloud Management System** unifies hardware-level virtualization (**QEMU**) and container virtualization (**Docker & DockerHub**) behind a single interactive Python menu (`main.py`). Users can provision and boot virtual machines (interactively or from declarative JSON/YAML configuration files), generate Dockerfiles, build images, inspect local images and running containers, stop containers safely, search local and remote repositories, and pull images from DockerHub.

The application is written in **Python 3.10+** using **100% Python Standard Library** (`0` third-party `pip` packages) and runs across Windows 10/11 and Linux.

---

## 2. System Architecture & Design Decisions

The codebase is organized into three clean layers so all 5 team members owned separate modules with zero Git file collisions:

| Layer | Files | Responsibility |
|---|---|---|
| **Menu Router** | `main.py` | Startup tool checks, numbered menu (`1–9` + `0`), dynamic dispatch, and top-level error isolation |
| **Shared Helper** | `utils/system_helper.py` | Cross-platform tool discovery (`find_tool`), safe `subprocess` execution, path quote cleaning, input validators, and table printing |
| **Feature Modules** | `modules/vm_manager.py`<br>`modules/dockerfile_manager.py`<br>`modules/image_builder.py`<br>`modules/container_manager.py`<br>`modules/dockerhub_manager.py` | Feature 1: QEMU VM provisioning & management<br>Feature 2: Validated Dockerfile generation<br>Feature 3: Docker image building<br>Features 4–6: Image listing, running container listing & stopping<br>Features 7–9: Local image search, DockerHub search & image pull |

### Key Engineering Decisions & Challenges Solved

1. **Command-List Execution (Zero Shell Injection):** Every external call passes an explicit argument list (`["docker", "stop", cid]`) with `shell=False`, and user inputs are validated against strict regexes so flags like `--help` or shell metacharacters cannot alter command behavior.
2. **Non-Blocking QEMU Launch with Startup Health Verification:** Running QEMU via blocking `subprocess.run()` freezes the CLI until the VM window closes, whereas unmonitored `Popen(..., stdout=PIPE)` risks silent startup failures or pipe deadlocks. `vm_manager.py` redirects QEMU output to `vms/<name>.qemu.log` (closing parent descriptors immediately) and monitors `proc.wait(timeout=1.2)` so immediate boot errors surface cleanly while healthy VMs run independently.
3. **Cross-Platform Accelerator & Path Resilience:** Automatically selects hardware `kvm` on Linux when `/dev/kvm` is accessible while defaulting to universal `tcg` emulation on Windows hosts without WHPX enabled, and strips single/double quotes added by Windows *"Copy as path"* or PowerShell drag-and-drop.
4. **Flexible Folder & File Path Resolution:** Both `dockerfile_manager.py` and `image_builder.py` accept either a project directory (`examples/sample_app`) or an explicit file path (`examples/sample_app/Dockerfile`), eliminating path-format mismatches.

---

## 3. Testing Methodology

Verification combined **automated unit/integration tests** with **live QEMU and Docker Engine execution**:

- **Automated Test Suite (`37` tests across 3 test files — `37/37 PASS`, `0` warnings):**
  - `tests/test_vm.py` (`14` tests): VM spec validation, unit suffixes (`2GB`, `15G`), JSON/YAML config loading, negative boundary checks, live `qemu-img` `.qcow2` disk creation, and live headless `qemu-system-x86_64` VM startup/shutdown.
  - `tests/test_docker.py` (`14` tests): Local case-insensitive image/tag search, DockerHub search formatting, flag-injection rejection, `docker pull` tag handling, cancellation, offline errors, timeouts, and missing CLI handling.
  - `tests/test_integration.py` (`9` tests): Main menu routing & crash isolation, Windows path quote stripping, folder-vs-file Dockerfile creation & `FROM` validation, image building with default tags/namespaces, and container listing/stopping flows.

Run the complete automated suite from the repository root:

```bash
python -W error -m unittest discover -s tests -v
```

---

## 4. Master Test Cases & Verified Results

**Test Environment:** Windows 11 (AMD64) • Python 3.14.5 • QEMU 11.1.0 • Docker Desktop (Linux Engine v29.x)  

| ID | Feature & Scenario | Input / Action | Expected Result | Observed Verified Result | Status |
|---|---|---|---|---|---|
| **TC-01** | **F1:** Create VM (Interactive + Live Linux ISO) | `Alpine-Live`, `2 CPU`, `1024 MB RAM`, `10 GB Disk`, `isos/alpine.iso` | `.qcow2` created & Linux guest boots with exact specs | Booted Alpine Linux 3.25 in QEMU; verified inside guest via `nproc=2`, `free -m=970 MB`, `fdisk -l /dev/sda=10.0G` ([screenshot](screenshots/tc01_qemu_alpine_live.jpg)) | **PASS** |
| **TC-02** | **F1:** Create VM (JSON & YAML Config Files) | `config/vm_config.json` & `config/vm_config_with_iso_example.json` | Config parsed, `.qcow2` disk created, QEMU VM launches | Created `20 GB` (`Ubuntu-VM`) & `10 GB` (`Alpine-ISO-VM`) `.qcow2` disks and launched active QEMU PIDs cleanly | **PASS** |
| **TC-03** | **F1:** VM Negative Validation | `CPU=-2`, `RAM=32`, `Disk=0`, `../hack`, `missing.iso` | Clear validation error shown; menu stays active | All 5 invalid inputs caught cleanly by `VMValidationError` with zero crashes | **PASS** |
| **TC-04** | **F2:** Create Dockerfile | `examples/sample_app` & temp dir + multi-line `FROM ... END` | Writes valid `Dockerfile`; rejects missing `FROM` | Verified both folder & direct file paths, overwrite prompt, and missing-`FROM` rejection ([live log](evidence/docker-integration-live.txt)) | **PASS** |
| **TC-05** | **F3:** Build Docker Image | `examples/sample_app` (`demo:v1`) & `cms-team-verify:v1` | Executes `docker build` and stores image locally | Built `demo:v1` (`986b350842cb`) and `cms-team-verify:v1` (`00c831391721`) cleanly ([live log](evidence/docker-integration-live.txt)) | **PASS** |
| **TC-06** | **F4:** List Docker Images | Menu Option `4` | Displays local Docker images table | Listed `alpine:latest`, `busybox:latest`, and `cms-team-verify:v1` (`00c831391721`) cleanly ([live log](evidence/docker-integration-live.txt)) | **PASS** |
| **TC-07** | **F5:** List Running Containers | Menu Option `5` with active container `cms-ta-verify` | Displays active containers (`ID`, `NAMES`, `IMAGE`, `STATUS`) | Listed `cbe039edbe51 | cms-ta-verify | cms-team-verify:v1 | Up ...` ([live log](evidence/docker-integration-live.txt)) | **PASS** |
| **TC-08** | **F6:** Stop Running Container | Menu Option `6` -> select `cms-ta-verify` -> confirm `y` | Container stops gracefully; underlying image remains | Printed `Container 'cms-ta-verify' stopped successfully.`; Option `5` confirmed `No running containers.` ([live log](evidence/docker-integration-live.txt)) | **PASS** |
| **TC-09** | **F7:** Search Local Image | Option `7`, keywords `ubuntu` & `cms-team-verify` | Lists matching local `repository:tag` entries | Matched `ubuntu:latest` and `cms-team-verify:v1` case-insensitively ([live log](evidence/docker-live.txt)) | **PASS** |
| **TC-10** | **F8:** Search DockerHub | Option `8`, keyword `nginx` | Displays top 10 DockerHub matches with stars | Returned 10 matches including official `nginx` ([live log](evidence/docker-live.txt)) | **PASS** |
| **TC-11** | **F9:** Pull Image from DockerHub | Option `9`, `alpine` (`latest`) & `busybox` (`latest`), confirm `y` | Downloads image via `docker pull` and lists locally | Pulled `alpine:latest` (`deacde40308b`) & `busybox:latest` (`850f8d5ddea5`); verified in Option `4` ([live log](evidence/docker-live.txt)) | **PASS** |

### Supporting Evidence Files
- **Live QEMU Alpine Linux Guest Verification Screenshot:** [`screenshots/tc01_qemu_alpine_live.jpg`](screenshots/tc01_qemu_alpine_live.jpg)
- **Live End-to-End Docker Integration Log (TC-04 to TC-09):** [`evidence/docker-integration-live.txt`](evidence/docker-integration-live.txt)
- **Live DockerHub Search & Pull Session Log (TC-09 to TC-11):** [`evidence/docker-live.txt`](evidence/docker-live.txt)
- **Docker Unit Test Run Log:** [`evidence/docker-unit.txt`](evidence/docker-unit.txt)
- **Detailed QEMU VM Module Notes:** [`person2_vm_section.md`](person2_vm_section.md)

---

## 5. Performance & Stability Evaluation

- **Storage Efficiency:** Thin-provisioned `.qcow2` virtual hard disks consume only **`0.19 MB`** on the host drive initially for a `10–20 GB` virtual disk.
- **Responsiveness & Fault Isolation:** Menu navigation responds immediately, long operations (`docker build`, `docker pull`) stream progress in real time, and top-level exception guards in `main.py` guarantee that invalid inputs, stopped daemons, or network drops never crash the session.
