"""Preflight health checks and safe auto-repair for the runtime environment."""

from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from config import user_settings as user_settings_module
from config.settings import Settings
from core.device_manager import DeviceManager
from utils.adb import run_adb_command


@dataclass(slots=True)
class HealthCheck:
    id: str
    title: str
    ok: bool
    message: str
    severity: str  # "ok" | "warning" | "error"


def run_health_checks(settings: Settings, *, run_in_progress: bool = False) -> list[HealthCheck]:
    """Return ordered checks (ADB, thiết bị, Appium, thư mục, cờ tạm dừng, …)."""
    checks: list[HealthCheck] = []

    # ADB executable
    try:
        proc = run_adb_command(
            ["version"],
            adb_path=settings.framework.adb_path,
            timeout_seconds=8,
        )
        if proc.returncode == 0:
            line = (proc.stdout or "").strip().splitlines()[0] if proc.stdout else "adb OK"
            checks.append(HealthCheck("adb", "ADB (có thể gọi)", True, line[:200], "ok"))
        else:
            err = (proc.stderr or proc.stdout or "unknown").strip()[:300]
            checks.append(
                HealthCheck(
                    "adb",
                    "ADB (có thể gọi)",
                    False,
                    f"Lệnh adb version thất bại: {err}",
                    "error",
                )
            )
    except FileNotFoundError as exc:
        checks.append(HealthCheck("adb", "ADB (có thể gọi)", False, str(exc), "error"))
    except (TimeoutError, OSError) as exc:
        checks.append(HealthCheck("adb", "ADB (có thể gọi)", False, str(exc), "error"))

    # Devices breakdown
    dm = DeviceManager(adb_path=settings.framework.adb_path)
    try:
        list_proc = run_adb_command(
            ["devices", "-l"],
            adb_path=settings.framework.adb_path,
            timeout_seconds=settings.framework.worker_shutdown_timeout_seconds + 5,
        )
        if list_proc.returncode != 0:
            checks.append(
                HealthCheck(
                    "adb_list",
                    "Danh sách thiết bị (adb devices -l)",
                    False,
                    (list_proc.stderr or "adb devices failed").strip()[:400],
                    "error",
                )
            )
        else:
            parsed = dm.parse_devices_output(list_proc.stdout or "")
            online = [d for d in parsed if d.status == "device"]
            unauthorized = [d for d in parsed if d.status == "unauthorized"]
            offline = [d for d in parsed if d.status == "offline"]
            msg_parts = [f"Online (device): {len(online)}"]
            if unauthorized:
                msg_parts.append(f"Chưa cấp quyền USB debugging: {len(unauthorized)} — kiểm tra hộp thoại trên máy.")
            if offline:
                msg_parts.append(f"Offline: {len(offline)}")
            if unauthorized:
                sev = "error"
            elif offline:
                sev = "warning"
            else:
                sev = "ok"
            ok = len(unauthorized) == 0 and list_proc.returncode == 0
            checks.append(
                HealthCheck(
                    "devices",
                    "Thiết bị ADB",
                    ok,
                    " · ".join(msg_parts),
                    sev,
                )
            )
    except (FileNotFoundError, TimeoutError, OSError) as exc:
        checks.append(HealthCheck("devices", "Thiết bị ADB", False, str(exc), "error"))

    # Appium CLI
    appium_resolved = shutil.which(settings.framework.appium_path)
    if appium_resolved:
        checks.append(
            HealthCheck(
                "appium",
                "Appium (PATH)",
                True,
                f"Tìm thấy: {appium_resolved}",
                "ok",
            )
        )
    else:
        checks.append(
            HealthCheck(
                "appium",
                "Appium (PATH)",
                False,
                f'Không tìm thấy executable "{settings.framework.appium_path}". Cài Appium hoặc chỉnh appium_path.',
                "error",
            )
        )

    node_resolved = shutil.which("node")
    checks.append(
        HealthCheck(
            "node",
            "Node.js (khuyến nghị cho Appium 2)",
            node_resolved is not None,
            node_resolved or "Không thấy node trên PATH (Appium 2 thường cần).",
            "warning" if node_resolved else "warning",
        )
    )

    log_dir = Path(settings.framework.log_dir)
    if not log_dir.is_absolute():
        log_dir = Path(__file__).resolve().parents[1] / log_dir
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        probe = log_dir / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        checks.append(HealthCheck("log_dir", "Thư mục log (ghi được)", True, str(log_dir), "ok"))
    except OSError as exc:
        checks.append(
            HealthCheck(
                "log_dir",
                "Thư mục log (ghi được)",
                False,
                f"{log_dir}: {exc}",
                "error",
            )
        )

    pause_path = log_dir / ".pause_run"
    if pause_path.exists():
        if run_in_progress:
            msg = "Có file tạm dừng spawn — đang chạy job nên có thể là chủ ý."
            sev = "warning"
            ok = True
        else:
            msg = f"Tồn tại {pause_path.name} — orchestrator sẽ không spawn worker tiếp cho đến khi xóa file (hoặc bấm Tiếp tục trên UI)."
            sev = "warning"
            ok = False
        checks.append(HealthCheck("pause_flag", "Cờ tạm dừng spawn", ok, msg, sev))
    else:
        checks.append(HealthCheck("pause_flag", "Cờ tạm dừng spawn", True, "Không có .pause_run.", "ok"))

    # user_settings.json parse
    path = user_settings_module.USER_SETTINGS_PATH
    if path.exists():
        try:
            json.loads(path.read_text(encoding="utf-8"))
            checks.append(HealthCheck("user_settings", "File cấu hình user_settings.json", True, str(path), "ok"))
        except json.JSONDecodeError as exc:
            checks.append(
                HealthCheck(
                    "user_settings",
                    "File cấu hình user_settings.json",
                    False,
                    f"JSON không hợp lệ: {exc}",
                    "error",
                )
            )
    else:
        checks.append(
            HealthCheck(
                "user_settings",
                "File cấu hình user_settings.json",
                True,
                "Chưa có file — dùng mặc định trong code.",
                "ok",
            )
        )

    return checks


def safe_autofix(settings: Settings, *, remove_pause_if_idle: bool = False, run_in_progress: bool = False) -> list[str]:
    """Thực hiện các vá an toàn (tạo thư mục, sửa JSON hỏng, gỡ pause khi rảnh). Trả về danh sách hành động."""
    actions: list[str] = []
    root = Path(__file__).resolve().parents[1]
    log_dir = Path(settings.framework.log_dir)
    if not log_dir.is_absolute():
        log_dir = root / log_dir
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        actions.append(f"Đảm bảo thư mục log tồn tại: {log_dir}")
    except OSError as exc:
        actions.append(f"Không tạo được log_dir: {exc}")

    path = user_settings_module.USER_SETTINGS_PATH
    if path.exists():
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            bak = path.with_suffix(f".corrupt.{int(time.time())}.json")
            try:
                path.rename(bak)
                actions.append(f"Đổi tên user_settings.json hỏng thành {bak.name}")
            except OSError as exc:
                actions.append(f"Không đổi tên được file JSON hỏng: {exc}")
            else:
                user_settings_module.write_user_settings(user_settings_module.read_user_settings_raw())
                actions.append("Ghi user_settings.json rỗng {} sau khi backup.")

    if remove_pause_if_idle and not run_in_progress:
        pause = log_dir / ".pause_run"
        if pause.exists():
            try:
                pause.unlink()
                actions.append("Đã xóa .pause_run (hệ thống không đang chạy job).")
            except OSError as exc:
                actions.append(f"Không xóa được .pause_run: {exc}")

    return actions


def checks_to_jsonable(checks: list[HealthCheck]) -> list[dict[str, Any]]:
    return [
        {"id": c.id, "title": c.title, "ok": c.ok, "message": c.message, "severity": c.severity}
        for c in checks
    ]
