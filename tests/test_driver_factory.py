"""Tests for Appium driver factory."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from config.settings import Settings
from core.driver_factory import AppiumDriverFactory
from core.models import DeviceInfo, PortBundle


class AppiumDriverFactoryTests(unittest.TestCase):
    @patch("core.driver_factory.webdriver.Remote")
    def test_create_driver_passes_url_and_options(self, mocked_remote: MagicMock) -> None:
        settings = Settings()
        device = DeviceInfo(serial="emulator-5554", status="device")
        ports = PortBundle(appium_port=4723, system_port=8200, chromedriver_port=9515)
        factory = AppiumDriverFactory()

        driver = factory.create_driver(
            device=device,
            appium_url="http://127.0.0.1:4723/wd/hub",
            settings=settings,
            ports=ports,
        )

        self.assertIs(driver, mocked_remote.return_value)
        mocked_remote.assert_called_once()
        self.assertEqual(mocked_remote.call_args.kwargs["command_executor"], "http://127.0.0.1:4723/wd/hub")
        options = mocked_remote.call_args.kwargs["options"]
        capabilities = options.to_capabilities()
        self.assertEqual(capabilities["appium:udid"], "emulator-5554")
        self.assertEqual(capabilities["appium:systemPort"], 8200)

    def test_quit_driver_calls_quit(self) -> None:
        factory = AppiumDriverFactory()
        driver = MagicMock()

        factory.quit_driver(driver)

        driver.quit.assert_called_once()

    def test_quit_driver_rejects_objects_without_quit(self) -> None:
        factory = AppiumDriverFactory()

        with self.assertRaisesRegex(TypeError, "quit"):
            factory.quit_driver(object())


if __name__ == "__main__":
    unittest.main()
