"""Cloud Management System - main menu.

Owner: Person 1
Run with: python main.py
"""
import importlib
import sys

from utils.system_helper import (is_docker_installed, is_docker_running, is_qemu_installed,
                                 print_error, print_success, print_warning)

# choice: (text in the menu, module file, function to call)
MENU = {
    "1": ("Create Virtual Machine", "modules.vm_manager", "create_vm_flow"),
    "2": ("Create Dockerfile", "modules.dockerfile_manager", "create_dockerfile_flow"),
    "3": ("Build Docker Image", "modules.image_builder", "build_image_flow"),
    "4": ("List Docker Images", "modules.container_manager", "list_images_flow"),
    "5": ("List Running Containers", "modules.container_manager", "list_running_containers_flow"),
    "6": ("Stop a Container", "modules.container_manager", "stop_container_flow"),
    "7": ("Search Local Image", "modules.dockerhub_manager", "search_local_image_flow"),
    "8": ("Search DockerHub", "modules.dockerhub_manager", "search_dockerhub_flow"),
    "9": ("Pull / Download Image", "modules.dockerhub_manager", "pull_image_flow"),
    "10": ("Launch Graphical Interface (Web GUI)", "gui", "launch_gui_flow"),
}


def check_tools():
    """Show which tools are ready. A missing tool is a warning, not a stop."""
    print("Checking tools...")
    if not is_docker_installed():
        print_warning("Docker is not installed. Options 3 to 9 will not work.")
    elif not is_docker_running():
        print_warning("Docker is not running. Open Docker Desktop to use options 3 to 9.")
    else:
        print_success("Docker is running.")

    if is_qemu_installed():
        print_success("QEMU is installed.")
    else:
        print_warning("QEMU was not found. Option 1 will not work.")


def show_menu():
    print("\n" + "=" * 40)
    print("        CLOUD MANAGEMENT SYSTEM")
    print("=" * 40)
    for number, (title, _, _) in MENU.items():
        print(f"  {number}. {title}")
    print("  0. Exit")
    print("=" * 40)


def run_feature(choice):
    """Load the feature's module and run it. Errors never close the program."""
    title, module_name, function_name = MENU[choice]
    print(f"\n--- {title} ---")
    try:
        feature = getattr(importlib.import_module(module_name), function_name, None)
        if feature is None:
            print_warning("This feature is not ready yet.")
        else:
            feature()
    except ModuleNotFoundError as error:
        if error.name == module_name:       # the teammate's file is not merged yet
            print_warning("This feature is not ready yet.")
        else:
            print_error(f"Missing Python package: {error.name}")
    except KeyboardInterrupt:
        print("\nCancelled.")
    except EOFError:
        raise                               # no more input: let main() close
    except Exception as error:
        print_error(f"Something went wrong: {error}")


def _stop_background_gui_if_running():
    gui_mod = sys.modules.get("gui")
    shutdown = getattr(gui_mod, "shutdown_background_gui", None)
    if callable(shutdown):
        shutdown(interactive=True)


def main(argv=None):
    # Docker output can contain symbols that some Windows code pages cannot show
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    args = sys.argv[1:] if argv is None else list(argv)
    if "--gui" in args or "-g" in args:
        importlib.import_module("gui").main()
        return

    check_tools()
    if "--with-gui" in args or "--together" in args:
        run_feature("10")

    try:
        while True:
            show_menu()
            choice = input("Choose an option (0-10): ").strip()
            if choice and choice.strip("0") == "":
                print("Goodbye!")
                return
            choice = choice.lstrip("0")
            if choice not in MENU:
                print_error("Invalid option. Please type a number from 0 to 10.")
                continue
            run_feature(choice)
            input("\nPress Enter to return to the menu...")
    finally:
        _stop_background_gui_if_running()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye!")
