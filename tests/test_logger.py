"""Tests for framework and device logging."""

from __future__ import annotations

import logging
import shutil
import tempfile
import unittest
from pathlib import Path

from core.logger import LoggerManager, configure_logging, get_device_logger, get_framework_logger, shutdown_logging


class LoggerTests(unittest.TestCase):
    def _make_temp_dir(self) -> Path:
        return Path(tempfile.mkdtemp(dir="C:\\tmp"))

    def test_framework_logger_writes_file(self) -> None:
        tmp_dir = self._make_temp_dir()
        try:
            manager = LoggerManager(log_dir=tmp_dir)
            logger = manager.get_framework_logger()
            logger.info("framework message")

            log_path = tmp_dir / "framework.log"
            self.assertTrue(log_path.exists())
            self.assertIn("framework message", log_path.read_text(encoding="utf-8"))
            manager.shutdown()
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def test_device_logger_writes_device_specific_file(self) -> None:
        tmp_dir = self._make_temp_dir()
        try:
            manager = LoggerManager(log_dir=tmp_dir)
            logger = manager.get_device_logger("emulator-5554")
            logger.info("device message")

            log_path = tmp_dir / "device_emulator-5554.log"
            self.assertTrue(log_path.exists())
            content = log_path.read_text(encoding="utf-8")
            self.assertIn("device message", content)
            self.assertIn("device.emulator-5554", content)
            manager.shutdown()
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def test_device_logger_does_not_duplicate_handlers(self) -> None:
        tmp_dir = self._make_temp_dir()
        try:
            manager = LoggerManager(log_dir=tmp_dir)
            logger_one = manager.get_device_logger("emulator-5554")
            logger_two = manager.get_device_logger("emulator-5554")

            self.assertIs(logger_one, logger_two)
            file_handlers = [handler for handler in logger_one.handlers if isinstance(handler, logging.FileHandler)]
            self.assertEqual(len(file_handlers), 1)
            manager.shutdown()
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def test_configure_logging_sets_default_manager(self) -> None:
        tmp_dir = self._make_temp_dir()
        try:
            configure_logging(log_dir=tmp_dir)
            framework_logger = get_framework_logger()
            device_logger = get_device_logger("device:5555")
            framework_logger.info("framework")
            device_logger.info("device")

            self.assertTrue((tmp_dir / "framework.log").exists())
            self.assertTrue((tmp_dir / "device_device_5555.log").exists())
            shutdown_logging()
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
