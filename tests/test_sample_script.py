"""Tests for the sample script."""

from __future__ import annotations

import unittest
from logging import getLogger

from config.settings import Settings
from core.models import DeviceInfo
from scripts.base_script import ScriptContext
from scripts.sample_test import SampleTestScript


class FakeDriver:
    def __init__(self, current_package: str | None, page_source: str, session_id: str | None = "session-123") -> None:
        self.current_package = current_package
        self.page_source = page_source
        self.session_id = session_id


class SampleScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.script = SampleTestScript()
        self.device = DeviceInfo(serial="emulator-5554", status="device")
        self.settings = Settings()
        self.context = ScriptContext(
            device=self.device,
            settings=self.settings,
            logger=getLogger("test.sample_script"),
        )

    def test_run_accepts_valid_driver(self) -> None:
        driver = FakeDriver(current_package="com.example", page_source="<hierarchy />")
        self.script.run(driver, self.context)

    def test_run_rejects_missing_current_package(self) -> None:
        driver = FakeDriver(current_package=None, page_source="<hierarchy />")

        with self.assertRaisesRegex(RuntimeError, "current_package"):
            self.script.run(driver, self.context)

    def test_run_rejects_empty_page_source(self) -> None:
        driver = FakeDriver(current_package="com.example", page_source="")

        with self.assertRaisesRegex(RuntimeError, "empty page source"):
            self.script.run(driver, self.context)

    def test_run_rejects_missing_session_id(self) -> None:
        driver = FakeDriver(current_package="com.example", page_source="<hierarchy />", session_id=None)

        with self.assertRaisesRegex(RuntimeError, "session_id"):
            self.script.run(driver, self.context)

    def test_run_rejects_wrong_package_when_expected_package_is_set(self) -> None:
        self.settings.android_app.app_package = "com.expected.app"
        driver = FakeDriver(current_package="com.actual.app", page_source="<hierarchy />")

        with self.assertRaisesRegex(RuntimeError, "expected"):
            self.script.run(driver, self.context)


if __name__ == "__main__":
    unittest.main()
