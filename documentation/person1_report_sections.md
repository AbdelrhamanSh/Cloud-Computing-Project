# Introduction

Virtual machines and containers are two main building blocks of cloud computing. They are usually managed with command-line tools such as QEMU and Docker, which have many options that are easy to mistype.

The Cloud Management System puts these tools behind one numbered menu. The user can create a virtual machine, write a Dockerfile, build, list, search and download images, and list or stop containers. The program asks for each value, checks it, runs the real QEMU or Docker command, and shows the result in a readable form.

The program is written in Python 3.10+ and uses only the standard library. It was developed for Windows with Docker Desktop and QEMU.

# Architecture

The system has three layers:

| Layer | Files | Responsibility |
|---|---|---|
| Menu | `main.py` | Shows options 0 to 9 and calls the chosen feature |
| Features | `modules/` | One file per group of features: asks for input and builds the command |
| Shared helper | `utils/system_helper.py` | Runs commands, checks tools, validates input, prints tables |

The feature modules use the shared helper to reach three external systems: QEMU, the local Docker engine, and DockerHub (through Docker).

**What happens when the user chooses an option**

1. `main.py` finds the module and function for the chosen number and calls the function.
2. The function checks that Docker or QEMU is ready.
3. It asks for the input and validates it.
4. It passes the command to the shared helper, which runs it with Python's `subprocess`.
5. It shows the result or the error, and the user returns to the menu.

**Design decisions**

- **Separate files.** Each member owns separate files, which lowers the chance of Git conflicts.
- **One command runner.** Every command goes through the same helper, so errors are handled in the same way everywhere.
- **Commands are lists, not text.** For example, `["docker", "stop", name]`. The input is passed as one argument and is not interpreted by a shell, so a user cannot add a second command to it.
- **Virtual machines start in the background.** The QEMU window stays open while the menu continues to work.
- **Errors do not close the program.** If a feature fails, the menu shows a message and continues.
