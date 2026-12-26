"""
Cross-Module Integration Tests for the 5-Person Cloud Management System.

Covers Person 1 (`main.py`, `utils/system_helper.py`), Person 3
(`modules/dockerfile_manager.py`, `modules/image_builder.py`), and Person 4
(`modules/container_manager.py`), complementing `test_vm.py` (Person 2) and
`test_docker.py` (Person 5).

Run all tests from repository root:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import gui
import main as app_main
from modules import container_manager, dockerfile_manager, dockerhub_manager, image_builder
from utils import system_helper


class TestPerson1CoreAndHelpers(unittest.TestCase):
    """Tests for `utils/system_helper.py` and `main.py` menu routing."""

    def test_clean_path_strips_double_and_single_quotes(self) -> None:
        self.assertEqual(system_helper.clean_path('  "D:\\Cloud Project\\Dockerfile"  '), r"D:\Cloud Project\Dockerfile")
        self.assertEqual(system_helper.clean_path("  'D:\\Cloud Project\\Dockerfile'  "), r"D:\Cloud Project\Dockerfile")

    def test_validators_for_int_image_name_and_tag(self) -> None:
        self.assertTrue(system_helper.is_positive_int(2))
        self.assertTrue(system_helper.is_positive_int("4"))
        self.assertFalse(system_helper.is_positive_int(-1))
        self.assertFalse(system_helper.is_positive_int(True))

        self.assertTrue(system_helper.is_valid_image_name("demo"))
        self.assertTrue(system_helper.is_valid_image_name("myteam/demo-app"))
        self.assertFalse(system_helper.is_valid_image_name("UpperCase"))

        self.assertTrue(system_helper.is_valid_tag("v1.0"))
        self.assertFalse(system_helper.is_valid_tag("-bad"))

    def test_main_menu_accepts_padded_numbers_and_isolates_errors(self) -> None:
        buf = io.StringIO()
        # '99' -> invalid, '04' -> runs feature 4 (raises boom), '' -> Press Enter..., '0' -> Exit
        inputs = iter(["99", "04", "", "0"])
        with (
            patch("sys.stdout", buf),
            patch("builtins.input", side_effect=lambda *a: next(inputs)),
            patch.object(app_main, "check_tools"),
            patch.object(container_manager, "list_images_flow", side_effect=RuntimeError("boom")),
        ):
            app_main.main()

        out = buf.getvalue()
        self.assertIn("Invalid option", out)
        self.assertIn("Something went wrong: boom", out)
        self.assertIn("Goodbye!", out)

    def test_main_menu_launches_gui_via_option_10_and_cli_flag(self) -> None:
        buf = io.StringIO()
        inputs = iter(["10", "", "0", "0"])
        with (
            patch("sys.stdout", buf),
            patch("builtins.input", side_effect=lambda *a: next(inputs)),
            patch.object(app_main, "check_tools"),
            patch.object(gui, "launch_gui_flow") as mocked_bg_gui,
            patch.object(gui, "main") as mocked_standalone_gui,
        ):
            app_main.main([])
            app_main.main(["--with-gui"])
            app_main.main(["--gui"])

        self.assertEqual(mocked_bg_gui.call_count, 2)
        self.assertEqual(mocked_standalone_gui.call_count, 1)
        self.assertIn("Launch Graphical Interface (Web GUI)", buf.getvalue())


class TestPerson3DockerfileAndBuilder(unittest.TestCase):
    """Tests for Features 2 and 3 (`dockerfile_manager.py` & `image_builder.py`)."""

    def test_create_dockerfile_accepts_both_folder_and_file_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # 1) Folder path + lowercase 'end'
            folder = Path(tmp) / "app_one"
            inputs1 = iter([f'"{folder}"', "FROM alpine:latest", "WORKDIR /app", "end"])
            buf1 = io.StringIO()
            with patch("builtins.input", side_effect=lambda *a: next(inputs1)), patch("sys.stdout", buf1):
                dockerfile_manager.create_dockerfile_flow()
            self.assertTrue((folder / "Dockerfile").is_file())

            # 2) Direct '/Dockerfile' path (should NOT create Dockerfile/Dockerfile!)
            direct_file = Path(tmp) / "app_two" / "Dockerfile"
            inputs2 = iter([f"'{direct_file}'", "FROM python:3.11-slim", "END"])
            buf2 = io.StringIO()
            with patch("builtins.input", side_effect=lambda *a: next(inputs2)), patch("sys.stdout", buf2):
                dockerfile_manager.create_dockerfile_flow()
            self.assertTrue(direct_file.is_file())
            self.assertFalse((direct_file / "Dockerfile").exists())

    def test_create_dockerfile_rejects_missing_from_instruction(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "bad_app"
            inputs = iter([str(target), "RUN echo hello", "END"])
            buf = io.StringIO()
            with patch("builtins.input", side_effect=lambda *a: next(inputs)), patch("sys.stdout", buf):
                dockerfile_manager.create_dockerfile_flow()
            self.assertIn("must include a 'FROM", buf.getvalue())
            self.assertFalse((target / "Dockerfile").exists())

    def test_build_image_accepts_folder_default_tag_and_namespace(self) -> None:
        project_root = Path(__file__).resolve().parent.parent
        sample_dir = project_root / "examples" / "sample_app"

        inputs = iter([f'"{sample_dir}"', "myteam/demo", ""])
        buf = io.StringIO()
        with (
            patch("builtins.input", side_effect=lambda *a: next(inputs)),
            patch.object(image_builder, "require_docker", return_value=True),
            patch.object(image_builder, "find_tool", return_value="docker"),
            patch.object(image_builder.subprocess, "run") as mocked_run,
            patch("sys.stdout", buf),
        ):
            image_builder.build_image_flow()

        cmd = mocked_run.call_args.args[0]
        self.assertEqual(cmd[:4], ["docker", "build", "-t", "myteam/demo:latest"])
        self.assertIn("Docker Image built successfully!", buf.getvalue())

    def test_build_image_selects_discovered_dockerfile_by_number(self) -> None:
        inputs = iter(["1", "test-1", "v1"])
        buf = io.StringIO()
        with (
            patch("builtins.input", side_effect=lambda *a: next(inputs)),
            patch.object(image_builder, "require_docker", return_value=True),
            patch.object(image_builder, "find_tool", return_value="docker"),
            patch.object(image_builder.subprocess, "run") as mocked_run,
            patch("sys.stdout", buf),
        ):
            image_builder.build_image_flow()

        out = buf.getvalue()
        self.assertIn("Available Dockerfiles:", out)
        self.assertIn("Docker Image built successfully!", out)
        self.assertEqual(mocked_run.call_args.args[0][:4], ["docker", "build", "-t", "test-1:v1"])


class TestPerson4ContainerManager(unittest.TestCase):
    """Tests for Features 4, 5, and 6 (`container_manager.py`)."""

    def test_list_images_and_running_containers(self) -> None:
        images_out = "REPOSITORY   TAG      IMAGE ID       CREATED       SIZE\nalpine       latest   abc123456789   2 days ago    7.8MB"
        ps_out = "CONTAINER ID   NAMES     IMAGE           STATUS\n112233445566   ta-test   alpine:latest   Up 1 minute"

        buf = io.StringIO()
        with (
            patch.object(container_manager, "require_docker", return_value=True),
            patch.object(container_manager, "run_docker", side_effect=[images_out, ps_out]),
            patch("sys.stdout", buf),
        ):
            container_manager.list_images_flow()
            container_manager.list_running_containers_flow()

        out = buf.getvalue()
        self.assertIn("--- Local Docker Images ---", out)
        self.assertIn("alpine", out)
        self.assertIn("--- Running Containers ---", out)
        self.assertIn("ta-test", out)

    def test_stop_container_by_list_number(self) -> None:
        raw_ps = "11223344556677889900\tta-test\talpine:latest\tUp 2 minutes"
        inputs = iter(["1", "y"])
        buf = io.StringIO()
        with (
            patch("builtins.input", side_effect=lambda *a: next(inputs)),
            patch.object(container_manager, "require_docker", return_value=True),
            patch.object(container_manager, "run_docker", side_effect=[raw_ps, "112233445566"]) as mocked_docker,
            patch("sys.stdout", buf),
        ):
            container_manager.stop_container_flow()

        self.assertEqual(mocked_docker.call_args_list[-1].args, ("stop", "11223344556677889900"))
        self.assertIn("Container 'ta-test' stopped successfully.", buf.getvalue())


class TestPerson5InlineTagPolish(unittest.TestCase):
    """Ensure `alpine:latest` entered directly in Option 9 works seamlessly."""

    def test_pull_accepts_inline_repo_colon_tag(self) -> None:
        inputs = iter(["alpine:3.20", "", "y"])
        buf = io.StringIO()
        fake_proc = MagicMock(stdout="Pulled")
        with (
            patch("builtins.input", side_effect=lambda *a: next(inputs)),
            patch.object(dockerhub_manager.subprocess, "run", return_value=fake_proc) as mocked_run,
            patch("sys.stdout", buf),
        ):
            dockerhub_manager.pull_image_flow()

        self.assertEqual(mocked_run.call_args.args[0], ["docker", "pull", "alpine:3.20"])
        self.assertIn("Image available locally: alpine:3.20", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
