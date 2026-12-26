# Cloud Management System
## User Manual

**Course:** Cloud Computing and Networking  
**Project:** Cloud Management System  
**Document:** User Manual  
**Version:** 1.0  

---

## Table of Contents

1. Introduction
2. System Requirements
3. Installation
4. Running the Application
5. Main Menu
6. Create Virtual Machine (Option 1)
7. Create Dockerfile (Option 2)
8. Build Docker Image (Option 3)
9. List Docker Images (Option 4)
10. List Running Containers (Option 5)
11. Stop Container (Option 6)
12. Search Local Images (Option 7)
13. Search DockerHub (Option 8)
14. Pull Docker Image (Option 9)
15. Common Errors and Troubleshooting

---

## 1. Introduction

The **Cloud Management System** is a Python-based application designed to simplify the management of virtual machines, Docker images, and containers through an interactive command-line interface.

The application allows users to perform common cloud computing and virtualization tasks without memorizing complex terminal commands. It integrates **QEMU** for virtual machine management and **Docker** for image and container management.

### Main Features

- Create and launch virtual machines using QEMU (via interactive prompts or JSON/YAML configuration files).
- Generate validated Dockerfiles.
- Build local Docker images from Dockerfiles.
- Display all local Docker images.
- Monitor and stop running Docker containers.
- Search for local and remote (DockerHub) Docker images.
- Download (pull) images from DockerHub.

---

## 2. System Requirements

| Software | Purpose |
|----------|---------|
| **Python 3.10 or later** | Run the application (uses 100% Python standard library; no `pip` packages needed) |
| **Docker Desktop or Docker Engine** | Build, search, pull, and manage Docker images and containers |
| **QEMU (`qemu-img` & `qemu-system-x86_64`)** | Create `.qcow2` virtual hard disks and run virtual machines |
| **Git** | Clone and manage project source code |

An internet connection is required for online DockerHub searches, pulling images, and downloading missing base images during `docker build`.

---

## 3. Installation

### Windows 10 / 11 (64-bit)

1. **Python 3.10 or newer:** Download from https://www.python.org/downloads/. During installation, check **Add python.exe to PATH**.
2. **Docker Desktop:** Download from https://www.docker.com/products/docker-desktop/. Keep the WSL 2 option enabled, restart if prompted, then open **Docker Desktop** and wait until the bottom-left engine status shows **Engine running**.
3. **QEMU:** Install via `winget install SoftwareFreedomConservancy.QEMU` or download the 64-bit installer from https://www.qemu.org/download/#windows into `C:\Program Files\qemu` (automatically detected by the application even if not added to `PATH`).
4. **Bootable Guest ISO:** A lightweight **Alpine Linux (`x86_64`)** live ISO (`68 MB`) is already bundled in the repository at `isos/alpine.iso` for immediate VM testing.

### Ubuntu / Debian Linux

```bash
sudo apt update
sudo apt install -y python3 qemu-system-x86 qemu-utils docker.io
sudo systemctl enable --now docker
sudo usermod -aG docker $USER
```

### Verify Installed Tools

Open a terminal and check:

```powershell
python --version
docker version
qemu-system-x86_64 --version
```

`docker version` must include a **Server** section—if it does not, start Docker Desktop (or `sudo systemctl start docker`) first.

---

## 4. Running the Application

1. Open **Docker Desktop** and wait until the Docker Engine is running.
2. Open a terminal inside the `Cloud-Computing-Project` repository root folder.
3. Run:
   ```bash
   python main.py
   ```
   *(To open the browser-based Graphical Interface directly, run `python gui.py`, `python main.py --gui`, double-click `start_gui.bat` on Windows, or choose Option `10` from the Main Menu.)*
4. At startup, the application checks Docker and QEMU availability (`[OK] Docker is running.`, `[OK] QEMU is installed.`). If a tool is offline, a clear warning is printed and the menu still opens safely.
5. Type an option number (`1–10`) and press **Enter**. After an operation finishes, press **Enter** to return to the Main Menu.
6. Type `0` to exit, or press `Ctrl+C` during any operation to cancel cleanly back to the menu.

---

## 5. Main Menu

| Option | Operation |
|--------|-----------|
| `1` | Create Virtual Machine |
| `2` | Create Dockerfile |
| `3` | Build Docker Image |
| `4` | List Docker Images |
| `5` | List Running Containers |
| `6` | Stop a Container |
| `7` | Search Local Image |
| `8` | Search DockerHub |
| `9` | Pull / Download Image |
| `10` | Launch Graphical Interface (Web GUI) |
| `0` | Exit |

---

## 6. Create Virtual Machine (Option 1)

### Description
Selecting **Option `1`** opens the **Virtual Machine Management (QEMU)** submenu, supporting both required input modes plus virtual disk management:

- `[1]` Interactive VM Setup (Enter Specs Manually)
- `[2]` Load VM from Config File (JSON / YAML)
- `[3]` List Created VMs & Virtual Disks
- `[4]` Boot an Existing Virtual Machine
- `[5]` Generate Sample JSON Config Template
- `[0]` Back / Exit VM Menu

### Mode 1 — Interactive VM Setup (`[1]`)
Prompts step-by-step for:
- **VM Name:** Display and disk filename (e.g., `Alpine-Live`, max 64 characters, no path slashes).
- **CPU Cores:** Integer `1–64` (default `2`).
- **RAM in MB:** Integer `128–262144`, or shorthand like `1024` / `2GB`.
- **Disk Size in GB:** Integer `1–2048`, or shorthand like `10` / `20GB`.
- **Bootable ISO Path:** Path to a `.iso` / `.img` file (e.g., `isos/alpine.iso`), or leave blank to boot an empty virtual disk.
- Optionally save the configuration to `config/<vm_name>.json` for reuse.

### Mode 2 — Load VM from Config File (`[2]`)
Automatically lists available configuration files inside `config/` (such as `vm_config.json`, `vm_config_sample.yaml`, and `vm_config_with_iso_example.json`):

```json
{
  "vm_name": "Alpine-ISO-VM",
  "cpu": 2,
  "memory": 1024,
  "disk": 10,
  "iso": "isos/alpine.iso"
}
```

Select a numbered config file (or enter a custom `.json`/`.yaml` file path). The system creates `vms/<vm_name>.qcow2` via `qemu-img` and launches `qemu-system-x86_64` in its own window without freezing the CLI.

> **Tip:** If you click inside the QEMU VM window and want to release your mouse cursor back to Windows, press **`Ctrl + Alt + G`**.

---

## 7. Create Dockerfile (Option 2)

### Description
Creates and saves a validated `Dockerfile` to a user-specified directory or file path. Automatically creates missing parent folders, validates that a `FROM` base-image instruction is present, and asks for confirmation before overwriting an existing file.

### How to Use
1. Select **Option `2`** from the Main Menu.
2. Enter either a **target directory** (e.g., `examples/sample_app` or `my_demo`) or a **full Dockerfile path** (e.g., `my_demo/Dockerfile`). Quotes from Windows *"Copy as path"* are stripped automatically.
3. Confirm overwriting (`y`/`n`) if a `Dockerfile` already exists there.
4. Type Dockerfile instructions line by line.
5. Type `END` (or `end`) on its own line to save.

### Example Dockerfile Input
```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY app.py .
CMD ["python", "app.py"]
END
```

---

## 8. Build Docker Image (Option 3)

### Description
Builds a local Docker image from a `Dockerfile` via `docker build -t <name>:<tag> -f <dockerfile> <context>`.

### How to Use
1. Select **Option `3`** from the Main Menu.
2. Enter either the **project directory** (e.g., `examples/sample_app`) or the **Dockerfile path** (e.g., `examples/sample_app/Dockerfile`).
3. Enter a valid **lowercase image name** (e.g., `demo` or `myteam/demo`).
4. Enter an **image tag** (e.g., `v1`, or press **Enter** to use `latest`).

### Example Input & Verification
| Parameter | Example Value |
|-----------|---------------|
| Dockerfile / Directory Path | `examples/sample_app` |
| Image Name | `demo` |
| Image Tag | `v1` |

You can test the built sample image with `docker run --rm demo:v1` or view it directly via **Option `4`**.

---

## 9. List Docker Images (Option 4)

Select **Option `4`** to list all Docker images currently stored on the local machine (`docker images`). Requires no extra input. If no images exist locally, displays `No Docker images found.`.

---

## 10. List Running Containers (Option 5)

Select **Option `5`** to view all currently active Docker containers (`CONTAINER ID`, `NAMES`, `IMAGE`, `STATUS`) via `docker ps`. If no containers are running, displays `No running containers.`.

*(Tip: To spin up a background container for testing Options `5` and `6`, run `docker run -d --name ta-test alpine:latest sleep 300` in a second terminal.)*

---

## 11. Stop Container (Option 6)

1. Select **Option `6`** to display a numbered list of all active containers:
   ```text
   --- Running Containers ---
   1. ta-test | cbe039edbe51 | alpine:latest | Up 18 seconds
   0. Cancel
   ```
2. Enter the **list number** (`1`), the **Container ID prefix** (`cbe0`), or the **Container Name** (`ta-test`), or `0` to cancel.
3. Confirm with `y` when asked `Stop 'ta-test'? (y/n):`.
4. The container stops gracefully via `docker stop` while preserving the underlying Docker image.

---

## 12. Search Local Images (Option 7)

Choose **Option `7`** and enter part of a repository name or tag, such as `ubuntu`, `alpine`, or `v1`. Matching local images appear as sorted `repository:tag` pairs (case-insensitive). An empty result prints `No matching local images.` without downloading anything from the internet.

---

## 13. Search DockerHub (Option 8)

Choose **Option `8`** and enter a search keyword such as `nginx`. Up to 10 online matches from DockerHub are displayed in an aligned table showing `REPOSITORY`, `STARS`, and `DESCRIPTION`. Requires an active internet connection and running Docker daemon.

---

## 14. Pull Docker Image (Option 9)

Choose **Option `9`**:
1. Enter a lowercase DockerHub repository name such as `alpine` or `busybox` (or `namespace/name`).
2. Press **Enter** to accept `latest`, or enter a specific tag.
3. Type `y` at `Pull <name>:<tag>? [y/N]` to download (or `n` / Enter to cancel).
4. Once downloaded, confirm `Image available locally: <name>:<tag>` and verify it in **Option `4`** or **Option `7`**.

---

## 15. Common Errors and Troubleshooting

| Error / Message | Cause | Solution |
|-----------------|-------|----------|
| `[ERROR] Docker is not running. Open Docker Desktop...` | Docker Desktop is closed or Linux `docker` daemon is stopped | Start **Docker Desktop** (Windows) or `sudo systemctl start docker` (Linux) and wait until ready |
| `Required QEMU binary 'qemu-system-x86_64' was not found` | QEMU is not installed or in a custom non-default folder | Install QEMU (`winget install SoftwareFreedomConservancy.QEMU`) or add it to `PATH` |
| `ISO image file does not exist` | Missing `.iso` path in interactive input or JSON config | Use `isos/alpine.iso`, enter an existing `.iso` file path, or choose `[B]` to boot without an ISO |
| `Error: Invalid Dockerfile (must include a 'FROM <image>' instruction)` | Manual Dockerfile text omitted the `FROM` base image line | Begin the Dockerfile with `FROM <base_image>` (e.g., `FROM alpine:latest`) |
| `Error: Invalid image name` | Uppercase characters or spaces in Docker image name | Use lowercase letters, digits, `-`, `_`, `.`, or `/` (e.g., `my-demo-app`) |
| `Docker timed out` / `Check Docker Desktop, internet access...` | Host is offline or DockerHub is unreachable | Check internet connectivity and retry Options `8` or `9` |
| Mouse pointer captured inside QEMU window | Clicking inside QEMU's display grabs mouse input | Press **`Ctrl + Alt + G`** to release the mouse back to the host OS |
