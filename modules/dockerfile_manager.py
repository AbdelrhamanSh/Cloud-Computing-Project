from pathlib import Path

from utils.system_helper import clean_path


def _resolve_dockerfile_path(raw_input: str) -> Path:
    target = Path(clean_path(raw_input))
    name_lower = target.name.lower()
    if name_lower == "dockerfile" or name_lower.startswith("dockerfile."):
        return target
    return target / "Dockerfile"


def create_dockerfile_flow() -> None:
    print("\n===== Create Dockerfile =====")

    folder = clean_path(input("Enter target directory (or Dockerfile path): "))

    if not folder:
        print("Error: Directory cannot be empty.")
        return

    dockerfile_path = _resolve_dockerfile_path(folder)

    try:
        if dockerfile_path.is_file():
            confirm = input("Dockerfile already exists. Overwrite? (y/n): ")

            if confirm.strip().lower() not in ("y", "yes"):
                print("Operation cancelled.")
                return

        print("Enter Dockerfile content. Type END to finish:")

        lines = []

        while True:
            line = input()

            if line.strip().upper() == "END":
                break

            lines.append(line)

        content = "\n".join(lines)

        if not content.strip():
            print("Error: Dockerfile cannot be empty.")
            return

        has_from = any(
            ln.strip().upper().startswith("FROM ")
            for ln in lines
            if ln.strip() and not ln.strip().startswith("#")
        )
        if not has_from:
            print("Error: Invalid Dockerfile (must include a 'FROM <image>' instruction).")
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
