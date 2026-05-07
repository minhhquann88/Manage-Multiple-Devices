"""Capability building for Android Appium sessions."""

from __future__ import annotations

from appium.options.android import UiAutomator2Options

from config.settings import Settings
from core.models import DeviceInfo, PortBundle


def build_android_options(device: DeviceInfo, settings: Settings, ports: PortBundle) -> UiAutomator2Options:
    """Build UiAutomator2 options for one Android device."""
    capabilities: dict[str, object] = {
        "platformName": settings.android_app.platform_name,
        "automationName": settings.android_app.automation_name,
        "udid": device.serial,
        "systemPort": ports.system_port,
        "newCommandTimeout": settings.android_app.new_command_timeout_seconds,
        "noReset": settings.android_app.no_reset,
    }

    if settings.android_app.app_package:
        capabilities["appPackage"] = settings.android_app.app_package

    if settings.android_app.app_activity:
        capabilities["appActivity"] = settings.android_app.app_activity

    if ports.chromedriver_port is not None:
        capabilities["chromedriverPort"] = ports.chromedriver_port

    return UiAutomator2Options().load_capabilities(capabilities)
