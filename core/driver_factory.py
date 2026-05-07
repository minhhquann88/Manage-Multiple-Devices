"""Creation and cleanup of Appium drivers."""

from __future__ import annotations

from appium import webdriver

from config.settings import Settings
from core.capabilities import build_android_options
from core.models import DeviceInfo, PortBundle


class AppiumDriverFactory:
    """Create and clean up Android Appium driver sessions."""

    def create_driver(self, *, device: DeviceInfo, appium_url: str, settings: Settings, ports: PortBundle) -> object:
        """Create a driver session for a single device."""
        options = build_android_options(device, settings, ports)
        normalized_url = appium_url.rstrip("/")
        return webdriver.Remote(command_executor=normalized_url, options=options)

    def quit_driver(self, driver: object) -> None:
        """Quit an existing driver session."""
        quit_method = getattr(driver, "quit", None)
        if quit_method is None:
            raise TypeError("Driver object does not expose a quit() method.")
        quit_method()
