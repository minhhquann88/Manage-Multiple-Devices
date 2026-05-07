"""Tests for TikTok like script behavior."""

from __future__ import annotations

import unittest
from logging import getLogger

from config.settings import Settings
from core.models import DeviceInfo
from scripts.base_script import ScriptContext
from user_scripts.tiktok_like import TikTokLikeScript


class FakeElement:
    def __init__(self) -> None:
        self.clicked = False

    def click(self) -> None:
        self.clicked = True

    def is_displayed(self) -> bool:
        return True


class FakeDriver:
    def __init__(self, current_package: str) -> None:
        self.current_package = current_package
        self.activate_app_calls: list[str] = []
        self.like_button = FakeElement()
        self.allow_activate = True

    def activate_app(self, package: str) -> None:
        self.activate_app_calls.append(package)
        if self.allow_activate:
            self.current_package = package
        else:
            raise RuntimeError("cannot activate")

    def find_elements(self, by: str, value: str) -> list[FakeElement]:
        if by == "accessibility id" and value in {"Like", "like"}:
            return [self.like_button]
        return []


class TikTokLikeScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = Settings()
        self.context = ScriptContext(
            device=DeviceInfo(serial="emulator-5554", status="device"),
            settings=self.settings,
            logger=getLogger("test.tiktok_like"),
        )
        self.script = TikTokLikeScript()

    def test_run_likes_when_already_in_tiktok(self) -> None:
        driver = FakeDriver(current_package="com.zhiliaoapp.musically")
        self.script.run(driver, self.context)
        self.assertTrue(driver.like_button.clicked)

    def test_run_activates_tiktok_when_not_foreground(self) -> None:
        driver = FakeDriver(current_package="com.sec.android.app.launcher")
        self.script.run(driver, self.context)
        self.assertTrue(driver.activate_app_calls)
        self.assertTrue(driver.like_button.clicked)

    def test_run_fails_when_tiktok_cannot_be_activated(self) -> None:
        driver = FakeDriver(current_package="com.sec.android.app.launcher")
        driver.allow_activate = False
        with self.assertRaisesRegex(RuntimeError, "Could not activate TikTok package"):
            self.script.run(driver, self.context)


if __name__ == "__main__":
    unittest.main()
