"""Tests for Android device discovery and parsing."""

from __future__ import annotations

import subprocess
import unittest
from unittest.mock import patch

from core.device_manager import DeviceManager


ADB_OUTPUT = """List of devices attached
emulator-5554          device product:sdk_gphone64_x86_64 model:sdk_gphone64_x86_64 device:emu64xa transport_id:1
R58M35XXXXY            device usb:1-1 product:a54x model:SM_A546E device:a54x transport_id:3
192.168.1.10:5555      offline transport_id:4
ZX1G22BBBB             unauthorized usb:2-1 transport_id:5

"""


class DeviceManagerParserTests(unittest.TestCase):
    def setUp(self) -> None:
        self.manager = DeviceManager()

    def test_parse_devices_output_keeps_known_statuses(self) -> None:
        devices = self.manager.parse_devices_output(ADB_OUTPUT)

        self.assertEqual(len(devices), 4)
        self.assertEqual(devices[0].serial, "emulator-5554")
        self.assertEqual(devices[0].status, "device")
        self.assertEqual(devices[0].device_type, "emulator")
        self.assertEqual(devices[0].metadata.get("transport_id"), "1")
        self.assertEqual(devices[1].model, "SM_A546E")
        self.assertEqual(devices[1].metadata.get("product"), "a54x")
        self.assertEqual(devices[2].status, "offline")
        self.assertEqual(devices[3].status, "unauthorized")

    def test_discover_devices_returns_only_online_devices(self) -> None:
        completed = subprocess.CompletedProcess(
            args=["adb", "devices", "-l"],
            returncode=0,
            stdout=ADB_OUTPUT,
            stderr="",
        )

        with patch("core.device_manager.run_adb_command", return_value=completed) as mocked_run:
            devices = self.manager.discover_devices()

        self.assertEqual([device.serial for device in devices], ["emulator-5554", "R58M35XXXXY"])
        mocked_run.assert_called_once()

    def test_discover_devices_raises_runtime_error_on_adb_failure(self) -> None:
        completed = subprocess.CompletedProcess(
            args=["adb", "devices", "-l"],
            returncode=1,
            stdout="",
            stderr="adb server is out of date",
        )

        with patch("core.device_manager.run_adb_command", return_value=completed):
            with self.assertRaisesRegex(RuntimeError, "ADB device discovery failed"):
                self.manager.discover_devices()

    def test_parse_devices_output_skips_invalid_lines(self) -> None:
        output = """List of devices attached
garbage-line-without-status
SERIAL123 no-permission usb:1-1
"""

        devices = self.manager.parse_devices_output(output)

        self.assertEqual(devices, [])


if __name__ == "__main__":
    unittest.main()
