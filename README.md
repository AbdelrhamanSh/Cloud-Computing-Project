# Cloud Management System

A menu program in Python that manages virtual machines (QEMU) and containers and images (Docker), so the user does not have to type the raw commands.

Course: Cloud Computing and Networking

## Features

| # | Feature | Module |
|---|---|---|
| 1 | Create Virtual Machine (prompts or a JSON/YAML file) | `modules/vm_manager.py` |
| 2 | Create Dockerfile | `modules/dockerfile_manager.py` |
| 3 | Build Docker Image | `modules/image_builder.py` |
| 4 | List Docker Images | `modules/container_manager.py` |
| 5 | List Running Containers | `modules/container_manager.py` |
| 6 | Stop a Container | `modules/container_manager.py` |
| 7 | Search Local Image | `modules/dockerhub_manager.py` |
| 8 | Search DockerHub | `modules/dockerhub_manager.py` |
| 9 | Pull / Download Image | `modules/dockerhub_manager.py` |

## Run

You need Windows 10 or 11, Python 3.10+, Docker Desktop and QEMU. Installation steps are in `documentation/person1_manual_sections.md`.

```
python main.py
```

Run it from the project folder. Type a number from 1 to 9, or 0 to exit.

## For teammates

`utils/system_helper.py` has shared functions that you can import instead of writing your own:

| Function | Use |
|---|---|
| `require_docker()` / `require_qemu()` | First line of your feature. Prints the problem and returns `False` if the tool is not ready |
| `run_command(["docker", "ps"])` | Returns `.success`, `.output` and `.error` |
| `run_command([...], live=True)` | Shows output while it runs (`docker build`, `docker pull`) |
| `start_in_background([...])` | Starts QEMU without blocking the menu |
| `get_text()`, `get_positive_int()`, `get_existing_file()`, `confirm()` | Ask the user until the answer is valid |
| `is_positive_int()`, `file_exists()`, `is_valid_image_name()`, `is_valid_tag()` | Check a value, for example from the JSON file |
| `print_table(headers, rows)` | Print a table |
| `print_success()`, `print_error()`, `print_warning()` | Print messages in one style |

Example:

```python
from utils.system_helper import print_error, print_table, require_docker, run_command


def show_volumes_flow() -> None:
    if not require_docker():
        return
    result = run_command(["docker", "volume", "ls", "--format", "{{.Driver}}\t{{.Name}}"])
    if not result.success:
        print_error(result.error)
        return
    rows = [line.split("\t") for line in result.output.splitlines()]
    print_table(["DRIVER", "NAME"], rows)
```

Create your file in `modules/` with the exact function names from the project guide. The menu finds it by itself, so you do not need to edit `main.py`.

## Git workflow

1. `git checkout -b feature/person2-qemu` (use your own number and feature)
2. Commit only the files you own.
3. `git push -u origin feature/person2-qemu`
4. Open a Pull Request into `main`. Person 1 reviews and merges it.
