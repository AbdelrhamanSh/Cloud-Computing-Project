"""
Unit & Live QEMU Integration Tests for Person 2 (`modules/vm_manager.py`).

Run from project root:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from modules import vm_manager
from modules.vm_manager import (
    QEMUNotFoundError,
    VMConfig,
    VMValidationError,
    build_qemu_command,
    create_and_launch_vm,
    create_virtual_disk,
    create_vm_flow,
    find_qemu_binary,
    get_disk_info,
    list_existing_vms,
    load_vm_config_file,
    sanitize_vm_filename,
    save_vm_config_file,
    validate_vm_specs,
)


def _qemu_available() -> bool:
    try:
        find_qemu_binary("qemu-img")
        find_qemu_binary("qemu-system-x86_64")
        return True
    except QEMUNotFoundError:
        return False


class TestVMValidation(unittest.TestCase):
    """Tests for input parsing, unit conversion, and boundary validation."""

    def test_valid_specs_without_iso(self) -> None:
        cfg = validate_vm_specs("Ubuntu-VM", 2, 2048, 20, iso=None)
        self.assertEqual(cfg.vm_name, "Ubuntu-VM")
        self.assertEqual(cfg.cpu, 2)
        self.assertEqual(cfg.memory, 2048)
        self.assertEqual(cfg.disk, 20)
        self.assertIsNone(cfg.iso)

    def test_valid_specs_with_unit_suffixes_and_iso(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_iso = Path(tmp) / "alpine.iso"
            fake_iso.write_bytes(b"\x00" * 2048)

            cfg = validate_vm_specs("Alpine Test 01", "4", "2GB", "15G", iso=str(fake_iso))
            self.assertEqual(cfg.cpu, 4)
            self.assertEqual(cfg.memory, 2048)
            self.assertEqual(cfg.disk, 15)
            self.assertEqual(Path(cfg.iso), fake_iso.resolve())
            self.assertEqual(sanitize_vm_filename(cfg.vm_name), "Alpine_Test_01")

    def test_rejects_invalid_vm_names(self) -> None:
        for bad_name in ("", "   ", "../escape", "sub/folder", "back\\slash", "a" * 65):
            with self.subTest(bad_name=bad_name):
                with self.assertRaises(VMValidationError):
                    validate_vm_specs(bad_name, 2, 1024, 10)

    def test_rejects_invalid_cpu_ram_and_disk(self) -> None:
        # Negative or zero CPU
        with self.assertRaises(VMValidationError):
            validate_vm_specs("TestVM", -2, 2048, 20)
        with self.assertRaises(VMValidationError):
            validate_vm_specs("TestVM", 0, 2048, 20)
        # Excessive CPU
        with self.assertRaises(VMValidationError):
            validate_vm_specs("TestVM", 128, 2048, 20)
        # Boolean disguised as int
        with self.assertRaises(VMValidationError):
            validate_vm_specs("TestVM", True, 2048, 20)
        # Too little RAM
        with self.assertRaises(VMValidationError):
            validate_vm_specs("TestVM", 2, 64, 20)
        # Zero disk
        with self.assertRaises(VMValidationError):
            validate_vm_specs("TestVM", 2, 1024, 0)

    def test_rejects_missing_or_non_iso_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "does_not_exist.iso"
            with self.assertRaises(VMValidationError):
                validate_vm_specs("TestVM", 2, 1024, 10, iso=str(missing))

            bad_ext = Path(tmp) / "notes.txt"
            bad_ext.write_text("not an iso", encoding="utf-8")
            with self.assertRaises(VMValidationError):
                validate_vm_specs("TestVM", 2, 1024, 10, iso=str(bad_ext))


class TestConfigFiles(unittest.TestCase):
    """Tests for JSON and YAML configuration loading and saving."""

    def test_loads_project_default_json_and_yaml_configs(self) -> None:
        project_root = Path(__file__).resolve().parent.parent
        json_cfg = load_vm_config_file(project_root / "config" / "vm_config.json")
        self.assertEqual(json_cfg.vm_name, "Ubuntu-VM")
        self.assertEqual(json_cfg.cpu, 2)
        self.assertEqual(json_cfg.memory, 2048)
        self.assertEqual(json_cfg.disk, 20)

        yaml_cfg = load_vm_config_file(project_root / "config" / "vm_config_sample.yaml")
        self.assertEqual(yaml_cfg.vm_name, "Dev-Test-VM")
        self.assertEqual(yaml_cfg.disk, 15)

    def test_save_and_reload_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            original = VMConfig(vm_name="RoundTrip-VM", cpu=4, memory=4096, disk=30, iso=None)
            saved_path = save_vm_config_file(original, Path(tmp) / "roundtrip")
            self.assertEqual(saved_path.suffix, ".json")

            reloaded = load_vm_config_file(saved_path)
            self.assertEqual(reloaded.vm_name, "RoundTrip-VM")
            self.assertEqual(reloaded.cpu, 4)
            self.assertEqual(reloaded.memory, 4096)
            self.assertEqual(reloaded.disk, 30)
            self.assertIsNone(reloaded.iso)

    def test_supports_alternative_key_aliases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_file = Path(tmp) / "alias.json"
            cfg_file.write_text(
                json.dumps({"name": "AliasVM", "cores": 2, "ram": "1GB", "disk_size": 12}),
                encoding="utf-8",
            )
            loaded = load_vm_config_file(cfg_file)
            self.assertEqual(loaded.vm_name, "AliasVM")
            self.assertEqual(loaded.memory, 1024)
            self.assertEqual(loaded.disk, 12)

    def test_malformed_json_and_missing_fields_raise_clear_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_json = Path(tmp) / "broken.json"
            bad_json.write_text("{bad json", encoding="utf-8")
            with self.assertRaises(VMValidationError):
                load_vm_config_file(bad_json)

            incomplete = Path(tmp) / "incomplete.json"
            incomplete.write_text(json.dumps({"vm_name": "OnlyName"}), encoding="utf-8")
            with self.assertRaises(VMValidationError):
                load_vm_config_file(incomplete)


@unittest.skipUnless(_qemu_available(), "QEMU binaries not installed on host")
class TestLiveQEMUExecution(unittest.TestCase):
    """End-to-end integration tests running real `qemu-img` and `qemu-system-x86_64`."""

    def test_qemu_command_construction_with_and_without_iso(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg_no_iso = VMConfig(vm_name="NoIsoVM", cpu=2, memory=1024, disk=10, iso=None)
            cmd1 = build_qemu_command(cfg_no_iso, vms_dir=tmp_path, display="none")
            self.assertIn("-smp", cmd1)
            self.assertIn("2", cmd1)
            self.assertIn("-m", cmd1)
            self.assertIn("1024", cmd1)
            self.assertNotIn("-cdrom", cmd1)
            self.assertIn("order=c", cmd1)

            iso_file = tmp_path / "boot.iso"
            iso_file.write_bytes(b"\x00" * 32768)
            cfg_iso = VMConfig(vm_name="IsoVM", cpu=2, memory=1024, disk=10, iso=str(iso_file))
            cmd2 = build_qemu_command(cfg_iso, vms_dir=tmp_path)
            self.assertIn("-cdrom", cmd2)
            self.assertIn("order=dc", cmd2)

    def test_live_qcow2_disk_creation_and_listing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vms_dir = Path(tmp)
            disk_file = create_virtual_disk(vms_dir / "LiveDisk.qcow2", size_gb=5)
            self.assertTrue(disk_file.is_file())

            info = get_disk_info(disk_file)
            self.assertEqual(info["format"], "qcow2")
            self.assertEqual(info["virtual-size"], 5 * 1024 ** 3)

            listed = list_existing_vms(vms_dir)
            self.assertEqual(len(listed), 1)
            self.assertEqual(listed[0]["name"], "LiveDisk")
            self.assertEqual(listed[0]["virtual_gb"], 5.0)

    def test_live_headless_vm_boot_and_clean_shutdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vms_dir = Path(tmp)
            iso_file = vms_dir / "mini_boot.iso"
            iso_file.write_bytes(b"\x00" * 65536)

            cfg = VMConfig(
                vm_name="LiveBoot-VM",
                cpu=1,
                memory=256,
                disk=2,
                iso=str(iso_file),
            )
            result = create_and_launch_vm(
                cfg,
                vms_dir=vms_dir,
                display="none",
                startup_verify_seconds=1.0,
            )
            try:
                self.assertTrue(result.disk_path.is_file())
                self.assertIsNotNone(result.pid)
                self.assertIsNotNone(result.process)
                self.assertIsNone(result.process.poll(), "QEMU VM should be actively running")
            finally:
                if result.process and result.process.poll() is None:
                    result.process.terminate()
                    result.process.wait(timeout=5)

    def test_interactive_cli_menu_flow_with_mocked_launch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vms_dir = Path(tmp)
            # Simulate: Option 1 (Interactive), invalid CPU '-1' then valid '2',
            # RAM '512', Disk '4', blank ISO '', don't save JSON 'n', then Option 3 (List), then 0 (Exit)
            user_inputs = iter(["1", "MenuTest-VM", "-1", "2", "512", "4", "", "n", "3", "0"])

            def fake_launch(config: VMConfig, **kwargs):
                return create_and_launch_vm(config, vms_dir=vms_dir, dry_run=True)

            buf = io.StringIO()
            with (
                patch("builtins.input", side_effect=lambda *args: next(user_inputs)),
                patch.object(vm_manager, "DEFAULT_VMS_DIR", vms_dir),
                patch.object(vm_manager, "create_and_launch_vm", side_effect=fake_launch),
                patch("sys.stdout", buf),
            ):
                create_vm_flow()

            output = buf.getvalue()
            self.assertIn("[Invalid]", output)
            self.assertIn("VIRTUAL MACHINE CREATED & LAUNCHED", output)
            self.assertIn("MenuTest-VM", output)

    def test_config_file_cli_menu_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vms_dir = Path(tmp) / "vms"
            cfg_dir = Path(tmp) / "config"
            save_vm_config_file(
                VMConfig(vm_name="Ubuntu-VM", cpu=2, memory=2048, disk=20, iso=None),
                cfg_dir / "vm_config.json",
            )
            # Simulate: Option 2 (From Config File), pick config '1' (vm_config.json), then Option 0 (Exit)
            user_inputs = iter(["2", "1", "0"])

            def fake_launch(config: VMConfig, **kwargs):
                return create_and_launch_vm(config, vms_dir=vms_dir, dry_run=True)

            orig_cfg_flow = vm_manager.create_vm_from_config_flow

            def run_cfg_flow():
                return orig_cfg_flow(vms_dir=vms_dir, config_dir=cfg_dir)

            buf = io.StringIO()
            with (
                patch("builtins.input", side_effect=lambda *args: next(user_inputs)),
                patch.object(vm_manager, "create_vm_from_config_flow", side_effect=run_cfg_flow),
                patch.object(vm_manager, "create_and_launch_vm", side_effect=fake_launch),
                patch("sys.stdout", buf),
            ):
                create_vm_flow()

            output = buf.getvalue()
            self.assertIn("Loaded Config -> Name: Ubuntu-VM", output)
            self.assertIn("VIRTUAL MACHINE CREATED & LAUNCHED", output)

    def test_vm_menu_options_1_and_2_are_clearly_distinguishable(self) -> None:
        buf = io.StringIO()
        with patch("builtins.input", return_value="0"), patch("sys.stdout", buf):
            create_vm_flow()

        menu_text = buf.getvalue()
        self.assertIn("[1] Interactive VM Setup (Enter Specs Manually)", menu_text)
        self.assertIn("[2] Load VM from Config File (JSON / YAML)", menu_text)
        lines = [ln.strip() for ln in menu_text.splitlines() if ln.strip().startswith(("[1]", "[2]"))]
        self.assertEqual(len(lines), 2)
        # Ensure Option 1 and Option 2 do not share the same leading action label
        self.assertNotEqual(lines[0].split("(")[0].strip(), lines[1].split("(")[0].strip())



if __name__ == "__main__":
    unittest.main()
