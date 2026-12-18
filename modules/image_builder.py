import os
import subprocess
from pathlib import Path

from utils.system_helper import (
    clean_path,
    find_tool,
    is_valid_image_name,
    is_valid_tag,
    require_docker,
)

_SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "vms", "isos"}


def _discover_dockerfiles(root: Path | None = None) -> list[Path]:
    base = root or Path.cwd()
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
        for fname in sorted(filenames):
            if fname.lower() == "dockerfile" or fname.lower().startswith("dockerfile."):
                found.append(Path(dirpath) / fname)
    return found


def build_image_flow() -> None:
    print("\n===== Build Docker Image =====")

    if not require_docker():
        return

    cwd = Path.cwd()
    available = _discover_dockerfiles(cwd)
    if available:
        print("Available Dockerfiles:")
        for idx, df in enumerate(available, start=1):
            try:
                rel = df.relative_to(cwd)
            except ValueError:
                rel = df
            print(f"  [{idx}] {rel}")

    default_hint = " [1]" if available else ""
    raw_choice = clean_path(
        input(f"Enter number, directory, or Dockerfile path{default_hint}: ")
    )
    if not raw_choice and available:
        dockerfile_path = available[0]
    elif raw_choice.isdigit() and available and 1 <= int(raw_choice) <= len(available):
        dockerfile_path = available[int(raw_choice) - 1]
    elif not raw_choice:
        print("Error: Dockerfile path cannot be empty.")
        return
    else:
        dockerfile_path = Path(raw_choice)
        if dockerfile_path.is_dir():
            dockerfile_path = dockerfile_path / "Dockerfile"

    if not dockerfile_path.is_file():
        print(f"Error: Dockerfile not found at '{dockerfile_path}'.")
        return

    image_name = input("Enter image name (lowercase, e.g. test-1): ").strip()
    raw_tag = input("Enter image tag [latest]: ").strip()

    if ":" in image_name and not raw_tag and image_name.rfind(":") > image_name.rfind("/"):
        image_name, raw_tag = image_name.rsplit(":", 1)

    tag = raw_tag or "latest"

    if not is_valid_image_name(image_name):
        if image_name and image_name.lower() != image_name and is_valid_image_name(image_name.lower()):
            print(f"Error: Docker image names must be lowercase (try '{image_name.lower()}').")
        else:
            print("Error: Invalid image name. Use lowercase letters, numbers, '-', '_', '.', or '/'.")
        return

    if not is_valid_tag(tag):
        print("Error: Invalid image tag.")
        return

    image = f"{image_name}:{tag}"
    docker_bin = find_tool("docker") or "docker"

    try:
        print(f"\nBuilding Docker Image: {image}")

        subprocess.run(
            [
                docker_bin,
                "build",
                "-t",
                image,
                "-f",
                str(dockerfile_path),
                str(dockerfile_path.parent)
            ],
            check=True
        )

        print("\nDocker Image built successfully!")
        print(f"Image Name: {image}")

    except FileNotFoundError:
        print("Error: Docker is not installed or not in PATH.")

    except subprocess.CalledProcessError:
        print("Error: Docker build failed.")
        print("Check Docker Desktop and your Dockerfile.")

    except OSError as error:
        print(f"Error: {error}")


if __name__ == "__main__":
    build_image_flow()
