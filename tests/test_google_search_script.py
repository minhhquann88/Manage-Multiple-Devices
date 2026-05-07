"""Tests for Google search script behavior."""

from __future__ import annotations

import unittest
from logging import getLogger

from config.settings import Settings
from core.models import DeviceInfo
from scripts.base_script import ScriptContext
from user_scripts.google_search import GoogleSearchScript


class FakeElement:
    def __init__(self) -> None:
        self.clicked = False
        self.cleared = False
        self.keys: list[str] = []

    def click(self) -> None:
        self.clicked = True

    def clear(self) -> None:
        self.cleared = True

    def send_keys(self, value: str) -> None:
        self.keys.append(value)

    def is_displayed(self) -> bool:
        return True


class FakeDriver:
    def __init__(self, current_package: str, expected_package: str) -> None:
        self.current_package = current_package
        self.expected_package = expected_package
        self.input_element = FakeElement()
        self.press_keycode_calls: list[int] = []
        self.activate_app_calls: list[str] = []

    def activate_app(self, package: str) -> None:
        self.activate_app_calls.append(package)
        self.current_package = package

    def press_keycode(self, keycode: int) -> None:
        self.press_keycode_calls.append(keycode)

    def find_elements(self, by: str, value: str) -> list[FakeElement]:
        if by == "class name" and value == "android.widget.EditText":
            return [self.input_element]
        return []


class GoogleSearchScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = Settings()
        self.context = ScriptContext(
            device=DeviceInfo(serial="emulator-5554", status="device"),
            settings=self.settings,
            logger=getLogger("test.google_search"),
        )
        self.script = GoogleSearchScript()

    def test_run_searches_query_in_google_app(self) -> None:
        driver = FakeDriver(
            current_package=self.settings.android_app.app_package,
            expected_package=self.settings.android_app.app_package,
        )

        self.script.run(driver, self.context)

        self.assertTrue(driver.input_element.cleared)
        self.assertIn("kienthucmo.com", driver.input_element.keys)
        self.assertEqual(driver.press_keycode_calls, [66])

    def test_run_activates_google_app_when_not_foreground(self) -> None:
        driver = FakeDriver(
            current_package="com.sec.android.app.launcher",
            expected_package=self.settings.android_app.app_package,
        )

        self.script.run(driver, self.context)

        self.assertEqual(driver.activate_app_calls, [self.settings.android_app.app_package])

    def test_run_rejects_empty_query(self) -> None:
        self.settings.framework.google_search_text = "   "
        driver = FakeDriver(
            current_package=self.settings.android_app.app_package,
            expected_package=self.settings.android_app.app_package,
        )

        with self.assertRaisesRegex(RuntimeError, "must not be empty"):
            self.script.run(driver, self.context)


if __name__ == "__main__":
    unittest.main()
