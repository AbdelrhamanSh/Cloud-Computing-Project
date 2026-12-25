"""Tests for the graphical interface. They do not need Docker or QEMU.

Run with: python -m unittest discover -s tests -v
"""
import http.client
import json
import tempfile
import threading
import unittest
import zlib
from pathlib import Path

import gui
from modules import vm_control


class TestChecks(unittest.TestCase):
    def test_image_reference(self):
        self.assertEqual(gui.image_reference("nginx"), "nginx:latest")
        self.assertEqual(gui.image_reference("user/app:v1"), "user/app:v1")
        self.assertEqual(gui.image_reference("localhost:5000/app"), "localhost:5000/app:latest")
        for bad in ("", "--help", "Nginx", "nginx:bad tag", "a b"):
            with self.subTest(bad), self.assertRaises(gui.UserError):
                gui.image_reference(bad)

    def test_port_and_container_id(self):
        self.assertEqual(gui.port_number("8080"), "8080")
        for bad in ("", "0", "70000", "-1", "abc"):
            with self.subTest(bad), self.assertRaises(gui.UserError):
                gui.port_number(bad)
        with self.assertRaises(gui.UserError):
            gui.container_id({"id": "--all"})

    def test_dockerfile_is_not_replaced_without_asking(self):
        with tempfile.TemporaryDirectory() as folder:
            data = {"folder": folder, "content": "FROM alpine"}
            self.assertIn("message", gui.save_dockerfile(data))
            data["content"] = "FROM nginx"
            self.assertEqual(gui.save_dockerfile(data)["question"], "file_exists")
            file = Path(folder) / "Dockerfile"
            self.assertEqual(file.read_text(), "FROM alpine\n")
            gui.save_dockerfile({**data, "overwrite": True})
            self.assertEqual(file.read_text(), "FROM nginx\n")


    def test_dockerfile_path_accepts_folder_or_file(self):
        with tempfile.TemporaryDirectory() as folder:
            expected = Path(folder) / "app" / "Dockerfile"
            self.assertEqual(gui.dockerfile_path(f"{folder}/app"), expected)
            self.assertEqual(gui.dockerfile_path(f"{folder}/app/Dockerfile"), expected)

    def test_screenshot_becomes_png(self):
        picture = vm_control.ppm_to_png(b"P6\n2 1\n255\n" + bytes([255, 0, 0, 0, 0, 255]))
        self.assertTrue(picture.startswith(b"\x89PNG"))
        start = picture.index(b"IDAT") + 4
        size = int.from_bytes(picture[start - 8:start - 4], "big")
        self.assertEqual(zlib.decompress(picture[start:start + size]), bytes([0, 255, 0, 0, 0, 0, 255]))

    def test_vm_names_cannot_leave_the_folder(self):
        for name in ("../secret", "missing", None):
            with self.subTest(name), self.assertRaises(gui.UserError):
                gui.get_disk({"name": name})


class TestServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = gui.start_server()
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def send(self, method, path, body=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        answer = response.status, response.read()
        connection.close()
        return answer

    def test_page_opens(self):
        status, body = self.send("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"Cloud Management System", body)

        for file in ("/style.css", "/app.js"):
            self.assertEqual(self.send("GET", file)[0], 200)
        self.assertEqual(self.send("GET", "/../gui.py")[0], 404)

    def test_other_websites_are_refused(self):
        headers = {"Content-Type": "application/json", "Origin": "http://example.com"}
        self.assertEqual(self.send("POST", "/api/vms", "{}", **headers)[0], 403)
        self.assertEqual(self.send("GET", "/", Host="example.com")[0], 403)

    def test_bad_vm_values_give_a_clear_error(self):
        body = json.dumps({"vm_name": "Test", "cpu": -2, "memory": 1024, "disk": 5})
        status, answer = self.send("POST", "/api/vms/create", body, **{"Content-Type": "application/json"})
        self.assertEqual(status, 400)
        self.assertIn("CPU Cores must be between", json.loads(answer)["error"])


if __name__ == "__main__":
    unittest.main()
