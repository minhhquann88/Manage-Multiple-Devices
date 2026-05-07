"""TikTok automation script: open app and like one feed video."""

from __future__ import annotations

import time

from appium.webdriver.common.appiumby import AppiumBy

from scripts.base_script import BaseScript, ScriptContext


class TikTokLikeScript(BaseScript):
    """Activate TikTok and tap the Like action on current video."""

    _PACKAGE_CANDIDATES: tuple[str, ...] = (
        "com.zhiliaoapp.musically",  # TikTok global
        "com.ss.android.ugc.trill",  # legacy / regional builds
    )
    _LIKE_LOCATORS: tuple[tuple[str, str], ...] = (
        (AppiumBy.ACCESSIBILITY_ID, "Like"),
        (AppiumBy.ACCESSIBILITY_ID, "like"),
        (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().descriptionContains("Like")'),
        (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().descriptionContains("like")'),
        (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().descriptionContains("Thích")'),
        (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().textContains("Like")'),
        (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().textContains("Thích")'),
    )
    _DISMISS_LOCATORS: tuple[tuple[str, str], ...] = (
        (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().textMatches("(?i)(not now|skip|cancel|later)")'),
        (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().textMatches("(?i)(để sau|bỏ qua|hủy)")'),
    )

    def run(self, driver: object, context: ScriptContext) -> None:
        context.logger.info("Starting TikTok like script for %s", context.device.serial)
        package = self._ensure_tiktok_foreground(driver, context)
        time.sleep(2.0)
        self._dismiss_transient_dialogs(driver)
        button = self._wait_for_first_visible(driver, self._LIKE_LOCATORS, timeout_seconds=15)
        if button is None:
            raise RuntimeError(
                "Could not find TikTok Like button. Open a video in feed and verify account/session state."
            )

        click = getattr(button, "click", None)
        if not callable(click):
            raise RuntimeError("Located Like element but click() is unavailable.")
        click()
        context.logger.info("TikTok like action clicked on %s package=%s", context.device.serial, package)

    def _ensure_tiktok_foreground(self, driver: object, context: ScriptContext) -> str:
        current_package = str(getattr(driver, "current_package", "") or "")
        for candidate in self._PACKAGE_CANDIDATES:
            if current_package == candidate:
                return candidate

        activate_app = getattr(driver, "activate_app", None)
        if not callable(activate_app):
            raise RuntimeError(
                f"Driver session for {context.device.serial} is focused on {current_package}, "
                "and activate_app is unavailable."
            )

        for package in self._PACKAGE_CANDIDATES:
            try:
                context.logger.info("Trying activate_app(%s) for %s", package, context.device.serial)
                activate_app(package)
            except Exception:  # noqa: BLE001
                continue
            if self._wait_for_package(driver, package, timeout_seconds=8):
                return package

        raise RuntimeError(
            f"Could not activate TikTok package on {context.device.serial}. "
            f"Tried: {', '.join(self._PACKAGE_CANDIDATES)}"
        )

    def _wait_for_package(self, driver: object, package: str, timeout_seconds: int) -> bool:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            if str(getattr(driver, "current_package", "") or "") == package:
                return True
            time.sleep(0.5)
        return False

    def _dismiss_transient_dialogs(self, driver: object) -> None:
        for _ in range(2):
            element = self._wait_for_first_visible(driver, self._DISMISS_LOCATORS, timeout_seconds=1)
            if element is None:
                return
            click = getattr(element, "click", None)
            if callable(click):
                click()
            time.sleep(0.4)

    def _wait_for_first_visible(
        self,
        driver: object,
        locators: tuple[tuple[str, str], ...],
        timeout_seconds: int,
    ) -> object | None:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            find_elements = getattr(driver, "find_elements", None)
            if not callable(find_elements):
                raise RuntimeError("Driver object does not support find_elements().")
            for by, value in locators:
                elements = find_elements(by, value)
                for element in elements:
                    is_displayed = getattr(element, "is_displayed", None)
                    if not callable(is_displayed) or is_displayed():
                        return element
            time.sleep(0.5)
        return None
