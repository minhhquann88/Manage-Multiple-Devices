"""Load and persist optional ``user_settings.json`` overrides (dashboard + CLI)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config.settings import Settings

CONFIG_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = CONFIG_DIR.parent
USER_SETTINGS_PATH = CONFIG_DIR / "user_settings.json"


def user_settings_path() -> Path:
    return USER_SETTINGS_PATH


def load_settings() -> Settings:
    """Defaults merged with ``config/user_settings.json`` when present and valid."""
    settings = Settings()
    path = USER_SETTINGS_PATH
    if not path.exists():
        return settings
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw) if raw.strip() else {}
    except (OSError, json.JSONDecodeError):
        return settings
    if isinstance(data, dict):
        _apply_dict_to_settings(settings, data)
    return settings


def read_user_settings_raw() -> dict[str, Any]:
    """Return parsed JSON object or empty dict if missing/invalid."""
    path = USER_SETTINGS_PATH
    if not path.exists():
        return {}
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw) if raw.strip() else {}
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def write_user_settings(data: dict[str, Any]) -> None:
    """Atomically write user settings (caller supplies full merged dict)."""
    USER_SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    tmp = USER_SETTINGS_PATH.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(USER_SETTINGS_PATH)


def merge_update_user_settings(updates: dict[str, Any]) -> Settings:
    """Deep-merge ``updates`` into existing file, save, return merged :class:`Settings`."""
    current = read_user_settings_raw()
    merged = _deep_merge_dict(current, updates)
    write_user_settings(merged)
    return load_settings()


def _deep_merge_dict(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = dict(base)
    for key, val in extra.items():
        if isinstance(val, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge_dict(out[key], val)  # type: ignore[arg-type]
        else:
            out[key] = val
    return out


def _apply_dict_to_settings(settings: Settings, data: dict[str, Any]) -> None:
    fw = data.get("framework")
    if isinstance(fw, dict):
        if "script_name" in fw and fw["script_name"] is not None:
            settings.framework.script_name = str(fw["script_name"])
        if "google_search_text" in fw:
            settings.framework.google_search_text = str(fw["google_search_text"])
        if "adb_path" in fw and fw["adb_path"] is not None:
            settings.framework.adb_path = str(fw["adb_path"])
        if "appium_path" in fw and fw["appium_path"] is not None:
            settings.framework.appium_path = str(fw["appium_path"])
        if "log_dir" in fw and fw["log_dir"] is not None:
            settings.framework.log_dir = Path(str(fw["log_dir"]))
        if "script_directory" in fw and fw["script_directory"] is not None:
            settings.framework.script_directory = Path(str(fw["script_directory"]))
        if "worker_result_timeout_seconds" in fw and fw["worker_result_timeout_seconds"] is not None:
            settings.framework.worker_result_timeout_seconds = int(fw["worker_result_timeout_seconds"])
        if "worker_shutdown_timeout_seconds" in fw and fw["worker_shutdown_timeout_seconds"] is not None:
            settings.framework.worker_shutdown_timeout_seconds = int(fw["worker_shutdown_timeout_seconds"])
        if "retry_attempts" in fw and fw["retry_attempts"] is not None:
            settings.framework.retry_attempts = int(fw["retry_attempts"])
        if "retry_delay_seconds" in fw and fw["retry_delay_seconds"] is not None:
            settings.framework.retry_delay_seconds = float(fw["retry_delay_seconds"])
        if "max_parallel_workers" in fw and fw["max_parallel_workers"] is not None:
            settings.framework.max_parallel_workers = int(fw["max_parallel_workers"])

    ap = data.get("appium")
    if isinstance(ap, dict):
        if "host" in ap and ap["host"] is not None:
            settings.appium.host = str(ap["host"])
        if "base_path" in ap and ap["base_path"] is not None:
            settings.appium.base_path = str(ap["base_path"])
        if "startup_timeout_seconds" in ap and ap["startup_timeout_seconds"] is not None:
            settings.appium.startup_timeout_seconds = int(ap["startup_timeout_seconds"])
        if "appium_port_start" in ap and ap["appium_port_start"] is not None:
            settings.appium.appium_port_start = int(ap["appium_port_start"])
        if "system_port_start" in ap and ap["system_port_start"] is not None:
            settings.appium.system_port_start = int(ap["system_port_start"])
        if "chromedriver_port_start" in ap and ap["chromedriver_port_start"] is not None:
            settings.appium.chromedriver_port_start = int(ap["chromedriver_port_start"])

    aa = data.get("android_app")
    if isinstance(aa, dict):
        if "app_package" in aa and aa["app_package"] is not None:
            settings.android_app.app_package = str(aa["app_package"])
        if "app_activity" in aa and aa["app_activity"] is not None:
            settings.android_app.app_activity = str(aa["app_activity"])
        if "new_command_timeout_seconds" in aa and aa["new_command_timeout_seconds"] is not None:
            settings.android_app.new_command_timeout_seconds = int(aa["new_command_timeout_seconds"])
        if "no_reset" in aa and aa["no_reset"] is not None:
            settings.android_app.no_reset = bool(aa["no_reset"])


def settings_to_api_dict(settings: Settings) -> dict[str, Any]:
    """Serializable snapshot for GET /api/settings."""
    return {
        "framework": {
            "adb_path": settings.framework.adb_path,
            "appium_path": settings.framework.appium_path,
            "log_dir": str(settings.framework.log_dir),
            "script_directory": str(settings.framework.script_directory),
            "script_name": settings.framework.script_name,
            "google_search_text": settings.framework.google_search_text,
            "worker_result_timeout_seconds": settings.framework.worker_result_timeout_seconds,
            "worker_shutdown_timeout_seconds": settings.framework.worker_shutdown_timeout_seconds,
            "retry_attempts": settings.framework.retry_attempts,
            "retry_delay_seconds": settings.framework.retry_delay_seconds,
            "max_parallel_workers": settings.framework.max_parallel_workers,
        },
        "appium": {
            "host": settings.appium.host,
            "base_path": settings.appium.base_path,
            "startup_timeout_seconds": settings.appium.startup_timeout_seconds,
            "appium_port_start": settings.appium.appium_port_start,
            "system_port_start": settings.appium.system_port_start,
            "chromedriver_port_start": settings.appium.chromedriver_port_start,
        },
        "android_app": {
            "app_package": settings.android_app.app_package,
            "app_activity": settings.android_app.app_activity,
            "new_command_timeout_seconds": settings.android_app.new_command_timeout_seconds,
            "no_reset": settings.android_app.no_reset,
        },
    }
