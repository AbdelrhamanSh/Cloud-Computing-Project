from pathlib import Path


def create_dockerfile_flow() -> None:
    print("\n===== Create Dockerfile =====")

    folder = input("Enter target directory: ").strip()

    if not folder:
        print("Error: Directory cannot be empty.")
        return

    dockerfile_path = Path(folder) / "Dockerfile"

    try:
        if dockerfile_path.exists():
            confirm = input("Dockerfile already exists. Overwrite? (y/n): ")

            if confirm.strip().lower() != "y":
                print("Operation cancelled.")
                return

        print("Enter Dockerfile content. Type END to finish:")

        lines = []

        while True:
            line = input()

            if line.strip() == "END":
                break

            lines.append(line)

        content = "\n".join(lines)

        if not content.strip():
            print("Error: Dockerfile cannot be empty.")
            return

        dockerfile_path.parent.mkdir(parents=True, exist_ok=True)

        dockerfile_path.write_text(
            content + "\n", encoding="utf-8"
        )

        print("\nDockerfile created successfully!")
        print(f"Location: {dockerfile_path}")

    except OSError as error:
        print(f"Error: {error}")


if __name__ == "__main__":
    create_dockerfile_flow()
