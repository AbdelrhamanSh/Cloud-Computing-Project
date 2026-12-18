import subprocess
import re
from pathlib import Path


def build_image_flow() -> None:
    print("\n===== Build Docker Image =====")

    dockerfile = input("Enter Dockerfile path: ").strip()
    image_name = input("Enter image name: ").strip()
    tag = input("Enter image tag: ").strip()

    dockerfile_path = Path(dockerfile)

    if not dockerfile_path.is_file():
        print("Error: Dockerfile not found.")
        return

    if not re.fullmatch(r"[a-z0-9]+(?:[._-][a-z0-9]+)*", image_name):
        print("Error: Invalid image name. Use lowercase letters and numbers.")
        return

    if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}", tag):
        print("Error: Invalid image tag.")
        return

    image = f"{image_name}:{tag}"

    try:
        print(f"\nBuilding Docker Image: {image}")

        subprocess.run(
            [
                "docker",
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
