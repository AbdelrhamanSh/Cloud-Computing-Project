import subprocess
from pathlib import Path

from utils.system_helper import (
    clean_path,
    find_tool,
    is_valid_image_name,
    is_valid_tag,
    require_docker,
)


def build_image_flow() -> None:
    print("\n===== Build Docker Image =====")

    if not require_docker():
        return

    dockerfile = clean_path(input("Enter Dockerfile or project directory path: "))
    image_name = input("Enter image name: ").strip()
    raw_tag = input("Enter image tag [latest]: ").strip()

    if ":" in image_name and not raw_tag and image_name.rfind(":") > image_name.rfind("/"):
        image_name, raw_tag = image_name.rsplit(":", 1)

    tag = raw_tag or "latest"

    if not dockerfile:
        print("Error: Dockerfile path cannot be empty.")
        return

    dockerfile_path = Path(dockerfile)
    if dockerfile_path.is_dir():
        dockerfile_path = dockerfile_path / "Dockerfile"

    if not dockerfile_path.is_file():
        print(f"Error: Dockerfile not found at '{dockerfile_path}'.")
        return

    if not is_valid_image_name(image_name):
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
