# Cloud Management System

A unified Python CLI application for managing **Virtual Machines (QEMU)** and **Images & Containers (Docker & DockerHub)** through an interactive menu—without memorizing raw terminal commands.

**Course:** Cloud Computing and Networking  
**Stack:** Python 3.10+ *(100% Standard Library — 0 external `pip` packages)* • QEMU • Docker • DockerHub  

---

## Features

| Option | Feature | Module |
|---|---|---|
| **`1`** | **Create Virtual Machine** *(Interactive prompts, JSON/YAML config file, list & boot existing VMs)* | `modules/vm_manager.py` |
| **`2`** | **Create Dockerfile** *(Validated file generation with overwrite protection)* | `modules/dockerfile_manager.py` |
| **`3`** | **Build Docker Image** *(Supports project folder or direct `Dockerfile` path)* | `modules/image_builder.py` |
| **`4`** | **List Docker Images** | `modules/container_manager.py` |
| **`5`** | **List Running Containers** | `modules/container_manager.py` |
| **`6`** | **Stop a Container** *(Select by list number, Container ID, or Name)* | `modules/container_manager.py` |
| **`7`** | **Search Local Image** *(Case-insensitive repository/tag matching)* | `modules/dockerhub_manager.py` |
| **`8`** | **Search DockerHub** *(Online registry search with star counts)* | `modules/dockerhub_manager.py` |
| **`9`** | **Pull / Download Image** *(Validated pull from DockerHub)* | `modules/dockerhub_manager.py` |
| **`10`** | **Launch Graphical Interface (Web GUI)** *(Local browser dashboard for QEMU VMs & Docker)* | `gui.py` |

---

## Quick Start

### Prerequisites
- **Python 3.10+**
- **Docker Desktop** (Windows/macOS) or **Docker Engine** (Linux) — *must be running for Options 3–9*
- **QEMU** (`qemu-img` and `qemu-system-x86_64`) — *required for Option 1*

Full setup steps for Windows and Linux are in **[`documentation/User_Manual.md`](documentation/User_Manual.md)**.

### Run the Application
```bash
python main.py
```

### Graphical Interface (Optional)
```bash
python gui.py
# or run CLI menu + Web GUI together at the same time (also available via Option 10):
python main.py --with-gui
# or Web GUI standalone via main.py:
python main.py --gui
```

On Windows you can also double-click `start_gui.bat`. The browser opens by itself. Keep the terminal window open while you work, and press `Ctrl+C` in it to close the program. The page is reachable from this computer only.

It covers the same nine options and adds the live screen and keyboard of a virtual machine, disk snapshots, CPU and memory charts, logs and a console for each container, ready programs that start with one click, and a history of every command.

### Run Automated Tests (52 Unit, Integration, GUI & Live QEMU Tests)
```bash
python -m unittest discover -s tests -v
```

---

## Project Structure

```text
Cloud-Computing-Project/
├── main.py                              # Main menu router & startup tool health checks
├── gui.py                               # Optional graphical interface (local web server)
├── web/                                 # Page of the graphical interface
├── utils/
│   └── system_helper.py                 # Shared command runner, validators, path & table helpers
├── modules/
│   ├── vm_manager.py                    # Feature 1: QEMU Virtual Machine management
│   ├── dockerfile_manager.py            # Feature 2: Dockerfile creation
│   ├── image_builder.py                 # Feature 3: Docker image builder
│   ├── container_manager.py             # Features 4-6: Local images & running containers
│   ├── dockerhub_manager.py             # Features 7-9: Local search, DockerHub search & pull
│   └── vm_control.py                    # Controls a running VM for the graphical interface (QMP)
├── config/                              # Sample JSON & YAML VM configuration files
├── isos/
│   └── alpine.iso                       # Bundled lightweight Alpine Linux x86_64 ISO (68 MB)
├── examples/
│   └── sample_app/                      # Sample Python app & Dockerfile for testing builds
├── tests/
│   ├── test_vm.py                       # QEMU VM unit & live execution tests
│   ├── test_docker.py                   # DockerHub & local search unit tests
│   ├── test_gui.py                      # Web GUI routes, validation & live QMP tests
│   └── test_integration.py              # Cross-module CLI, GUI & Docker integration tests
└── documentation/
    ├── User_Manual.md                   # Deliverable 2: Complete User Manual
    ├── Project_Testing_Report.md        # Deliverable 3: Project & Testing Report
    ├── evidence/                        # Verified CLI & unit test execution logs
    └── screenshots/                     # Verified live QEMU Alpine Linux boot screenshot
```
