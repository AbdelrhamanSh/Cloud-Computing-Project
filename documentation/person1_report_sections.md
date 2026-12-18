# Introduction

Virtual machines and containers are two main building blocks of cloud computing. They are usually managed with command-line tools such as QEMU and Docker, which have many options that are easy to mistype.

The Cloud Management System puts these tools behind one numbered menu. The user can create a virtual machine, write a Dockerfile, build, list, search and download images, and list or stop containers. The program asks for each value, checks it, runs the real QEMU or Docker command, and shows the result in a readable form.

The program is written in Python 3.10+ and uses only the standard library. It was developed for Windows with Docker Desktop and QEMU.

# Architecture

The system has three layers:

| Layer | Files | Responsibility |
|---|---|---|
| Menu | `main.py` | Shows options 0 to 9 and calls the chosen feature |
| Features | `modules/` | One file per group of features: asks for input, checks it, and runs the command |
| Shared helper | `utils/system_helper.py` | Checks at startup that Docker and QEMU are ready, and offers common functions for running commands, validating input and printing tables |

The feature modules work with three external systems: QEMU, the local Docker engine, and DockerHub (through Docker).

**What happens when the user chooses an option**

1. `main.py` finds the module and function for the chosen number and calls the function.
2. The function asks for the input it needs and validates it.
3. It runs the real Docker or QEMU command with Python's `subprocess` module. Creating a Dockerfile is the exception: it only writes a file.
4. It shows the result or the error, and the user returns to the menu.

**Design decisions**

- **Separate files.** Each member owns separate files, which lowers the chance of Git conflicts.
- **Modules loaded by name.** The menu finds each feature by its file and function name. The modules could be developed and merged in any order without changing `main.py`.
- **Commands are lists, not text.** For example, `["docker", "stop", name]`. The commands do not go through a shell, so text typed by the user cannot add a second command.
- **Virtual machines run as a separate process.** QEMU is started with `subprocess.Popen`, which does not wait for the virtual machine to finish.
- **Errors do not close the program.** If a feature fails, the menu shows a message and continues.
