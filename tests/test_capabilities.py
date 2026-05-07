"""Tests for Android capability building."""

from __future__ import annotations

import unittest

from config.settings import Settings
from core.capabilities import build_android_options
from core.models import DeviceInfo, PortBundle


class CapabilityBuilderTests(unittest.TestCase):
    def test_build_android_options_includes_expected_capabilities(self) -> None:
        settings = Settings()
        settings.android_app.app_package = "com.example.app"
        settings.android_app.app_activity = ".MainActivity"
        device = DeviceInfo(serial="emulator-5554", status="device")
        ports = PortBundle(appium_port=4723, system_port=8200, chromedriver_port=9515)

        options = build_android_options(device, settings, ports)
        capabilities = options.to_capabilities()

        self.assertEqual(capabilities["platformName"], "Android")
        self.assertEqual(capabilities["appium:automationName"], "UiAutomator2")
        self.assertEqual(capabilities["appium:udid"], "emulator-5554")
        self.assertEqual(capabilities["appium:systemPort"], 8200)
        self.assertEqual(capabilities["appium:chromedriverPort"], 9515)
        self.assertEqual(capabilities["appium:appPackage"], "com.example.app")
        self.assertEqual(capabilities["appium:appActivity"], ".MainActivity")
        self.assertEqual(capabilities["appium:noReset"], True)


if __name__ == "__main__":
    unittest.main()
