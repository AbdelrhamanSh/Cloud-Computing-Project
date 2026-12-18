
import subprocess

from utils.system_helper import find_tool, require_docker


def run_docker(*args):
    docker_bin = find_tool("docker") or "docker"
    try:
        result = subprocess.run(
            [docker_bin, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            timeout=60
        )
        return result.stdout.strip()

    except FileNotFoundError:
        print("Error: Docker is not installed.")

    except subprocess.CalledProcessError as e:
        print("Docker error:", e.stderr.strip())

    except subprocess.TimeoutExpired:
        print("Error: Docker command timed out.")

    return None


# Feature 4: List Docker Images
def list_images_flow():
    if not require_docker():
        return

    output = run_docker("images")

    if output is None:
        return

    if len(output.splitlines()) <= 1:
        print("No Docker images found.")
    else:
        print("\n--- Local Docker Images ---")
        print(output)


# Feature 5: List Running Containers
def list_running_containers_flow():
    if not require_docker():
        return

    output = run_docker(
        "ps",
        "--format",
        r"table {{.ID}}\t{{.Names}}\t{{.Image}}\t{{.Status}}"
    )

    if output is None:
        return

    if len(output.splitlines()) <= 1:
        print("No running containers.")
    else:
        print("\n--- Running Containers ---")
        print(output)


# Feature 6: Stop Container
def stop_container_flow():
    if not require_docker():
        return

    output = run_docker(
        "ps",
        "--no-trunc",
        "--format",
        r"{{.ID}}\t{{.Names}}\t{{.Image}}\t{{.Status}}"
    )

    if output is None:
        return

    if not output:
        print("No running containers.")
        return

    containers = [
        (line.split("\t") + ["", "", "", ""])[:4]
        for line in output.splitlines()
        if line.strip()
    ]

    print("\n--- Running Containers ---")

    for i, (cid, name, image, status) in enumerate(containers, 1):
        print(f"{i}. {name} | {cid[:12]} | {image} | {status}")

    print("0. Cancel")

    choice = input("\nEnter container number, ID or name: ").strip()

    if choice == "0":
        print("Operation cancelled.")
        return

    selected = None

    if choice in [str(i) for i in range(1, len(containers) + 1)]:
        selected = containers[int(choice) - 1]

    elif choice:
        matches = [
            c for c in containers
            if choice == c[1] or
            (len(choice) >= 4 and c[0].startswith(choice))
        ]

        if len(matches) == 1:
            selected = matches[0]

    if selected is None:
        print("Error: Invalid or ambiguous running container.")
        return

    cid, name, image, status = selected

    confirm = input(f"Stop '{name}'? (y/n): ").strip().lower()

    if confirm not in ("y", "yes"):
        print("Operation cancelled.")
        return

    result = run_docker("stop", cid)

    if result is not None:
        print(f"Container '{name}' stopped successfully.")
