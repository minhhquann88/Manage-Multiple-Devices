"""Tests for Appium server lifecycle management."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import URLError

from core.appium_manager import AppiumManager
from core.models import DeviceInfo, PortBundle


class AppiumManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory(dir="C:\\tmp")
        self.manager = AppiumManager(
            appium_path="appium",
            host="127.0.0.1",
            base_path="/wd/hub",
            log_dir=self.temp_dir.name,
            startup_timeout_seconds=1,
        )
        self.device = DeviceInfo(serial="emulator-5554", status="device", model="Pixel", device_type="emulator")
        self.ports = PortBundle(appium_port=4723, system_port=8200, chromedriver_port=9515)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_build_command_contains_device_and_ports(self) -> None:
        command = self.manager._build_command(self.device, self.ports)

        self.assertIn("--port", command)
        self.assertIn("4723", command)
        self.assertIn("--base-path", command)
        self.assertIn("/wd/hub", command)
        self.assertTrue(any("emulator-5554" in item for item in command))
        self.assertTrue(any("8200" in item for item in command))
        self.assertTrue(any("9515" in item for item in command))
        self.assertNotIn("--driver", command)

    @patch("core.appium_manager.which", return_value="C:\\appium.cmd")
    @patch("core.appium_manager.subprocess.Popen")
    @patch.object(AppiumManager, "_wait_until_ready")
    def test_start_returns_server_url_and_registers_process(
        self,
        mocked_wait: MagicMock,
        mocked_popen: MagicMock,
        _mocked_which: MagicMock,
    ) -> None:
        process = MagicMock()
        mocked_popen.return_value = process

        url = self.manager.start(self.device, self.ports)

        self.assertEqual(url, "http://127.0.0.1:4723/wd/hub")
        self.assertIn(self.device.serial, self.manager._processes)
        mocked_wait.assert_called_once_with(self.device, "http://127.0.0.1:4723/wd/hub")

    @patch("core.appium_manager.which", return_value="C:\\appium.cmd")
    @patch("core.appium_manager.subprocess.Popen")
    @patch.object(AppiumManager, "_wait_until_ready", side_effect=TimeoutError("not ready"))
    @patch("core.appium_manager.stop_process")
    def test_start_cleans_up_process_when_wait_fails(
        self,
        mocked_stop_process: MagicMock,
        _mocked_wait: MagicMock,
        mocked_popen: MagicMock,
        _mocked_which: MagicMock,
    ) -> None:
        process = MagicMock()
        process.poll.return_value = None
        mocked_popen.return_value = process

        with self.assertRaises(TimeoutError):
            self.manager.start(self.device, self.ports)

        self.assertNotIn(self.device.serial, self.manager._processes)
        mocked_stop_process.assert_called_once()

    @patch("core.appium_manager.stop_process")
    def test_stop_ignores_missing_process(self, mocked_stop_process: MagicMock) -> None:
        self.manager.stop(self.device)
        mocked_stop_process.assert_not_called()

    @patch("core.appium_manager.stop_process")
    def test_stop_terminates_registered_process(self, mocked_stop_process: MagicMock) -> None:
        process = MagicMock()
        self.manager._processes[self.device.serial] = process

        self.manager.stop(self.device)

        mocked_stop_process.assert_called_once_with(process, timeout_seconds=5)
        self.assertNotIn(self.device.serial, self.manager._processes)

    @patch("core.appium_manager.time.sleep")
    @patch("core.appium_manager.urlopen", side_effect=URLError("down"))
    def test_wait_until_ready_raises_timeout(self, _mocked_urlopen: MagicMock, _mocked_sleep: MagicMock) -> None:
        process = MagicMock()
        process.poll.return_value = None
        self.manager._processes[self.device.serial] = process
        with self.assertRaisesRegex(TimeoutError, "did not become ready"):
            self.manager._wait_until_ready(self.device, "http://127.0.0.1:4723/wd/hub")

    def test_read_log_excerpt_returns_recent_output(self) -> None:
        log_path = Path(self.temp_dir.name) / "appium_emulator-5554.log"
        log_path.write_text("a" * 600, encoding="utf-8")

        excerpt = self.manager._read_log_excerpt(self.device, max_chars=100)

        self.assertEqual(len(excerpt), 100)

    def test_wait_until_ready_raises_when_process_exits_early(self) -> None:
        process = MagicMock()
        process.poll.return_value = 1
        self.manager._processes[self.device.serial] = process
        log_path = Path(self.temp_dir.name) / "appium_emulator-5554.log"
        log_path.write_text("invalid flag", encoding="utf-8")

        with self.assertRaisesRegex(RuntimeError, "exited early"):
            self.manager._wait_until_ready(self.device, "http://127.0.0.1:4723/wd/hub")


if __name__ == "__main__":
    unittest.main()
