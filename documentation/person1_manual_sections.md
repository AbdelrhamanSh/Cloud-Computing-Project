# Installation

These steps are for Windows 10 or 11 (64-bit).

1. **Python 3.10 or newer.** Download it from https://www.python.org/downloads/. In the installer, tick **Add python.exe to PATH**.
2. **Docker Desktop.** Download it from https://www.docker.com/products/docker-desktop/. Keep the WSL 2 option on, and restart if asked. Open Docker Desktop and wait until the engine is running.
3. **QEMU.** Download the 64-bit Windows installer from https://www.qemu.org/download/#windows and install it in the default folder, `C:\Program Files\qemu`. The program looks there, so adding it to PATH is optional.
4. **An ISO file for the virtual machine.** Alpine Linux is small and quick to start: https://alpinelinux.org/downloads/. Choose an **x86_64** ISO.

To check the tools, open a new Command Prompt and run:

```
python --version
docker version
"C:\Program Files\qemu\qemu-img.exe" --version
```

`docker version` must show a **Server** section. If it does not, Docker Desktop is not running.

# How to Run

1. Open Docker Desktop and wait until it is running.
2. Open a Command Prompt in the project folder `Cloud-Management-System`.
3. Run `python main.py`.
4. The program checks Docker and QEMU and shows a warning if one is missing. The menu still opens.
5. Type the number of a feature and press Enter. When it finishes, press Enter to return to the menu.
6. Type `0` to exit. Press `Ctrl+C` during a feature to cancel it and go back to the menu.

No extra Python packages are needed.
