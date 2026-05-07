"""Project configuration models and defaults."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class AppiumSettings:
    host: str = "127.0.0.1"
    base_path: str = "/"
    startup_timeout_seconds: int = 30
    appium_port_start: int = 4723
    system_port_start: int = 8200
    chromedriver_port_start: int = 9515


@dataclass(slots=True)
class FrameworkSettings:
    adb_path: str = "adb"
    appium_path: str = "appium"
    log_dir: Path = Path("logs")
    script_directory: Path = Path("user_scripts")
    script_name: str = "google_search"
    google_search_text: str = "kienthucmo.com"
    worker_result_timeout_seconds: int = 120
    worker_shutdown_timeout_seconds: int = 10
    retry_attempts: int = 2
    retry_delay_seconds: float = 1.0
    #: 0 = không giới hạn (spawn tất cả worker cùng lúc như trước).
    max_parallel_workers: int = 0


@dataclass(slots=True)
class AndroidAppSettings:
    platform_name: str = "Android"
    automation_name: str = "UiAutomator2"
    app_package: str = "com.google.android.googlequicksearchbox"
    app_activity: str = "com.google.android.googlequicksearchbox.SearchActivity"
    new_command_timeout_seconds: int = 120
    no_reset: bool = True


@dataclass(slots=True)
class Settings:
    appium: AppiumSettings = field(default_factory=AppiumSettings)
    framework: FrameworkSettings = field(default_factory=FrameworkSettings)
    android_app: AndroidAppSettings = field(default_factory=AndroidAppSettings)
