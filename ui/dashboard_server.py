"""HTTP server: static UI + JSON API for device discovery, run control, and logs."""

from __future__ import annotations

import sys
from pathlib import Path

# Running as ``python ui/dashboard_server.py`` puts ``ui/`` on sys.path; project root must come first.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import json
import re
import subprocess
import threading
import time
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from config.settings import Settings
from config.user_settings import load_settings, merge_update_user_settings, settings_to_api_dict
from core.device_manager import DeviceManager
from core.health import checks_to_jsonable, run_health_checks, safe_autofix
from core.insights import build_insights
from scripts.registry import list_available_scripts
from utils.ports import allocate_port_bundle


UI_DIR = Path(__file__).resolve().parent

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

_run_lock = threading.Lock()
_run_state: dict[str, Any] = {
    "running": False,
    "started_at": None,
    "finished_at": None,
    "exit_code": None,
    "results_by_serial": {},
    "target_serials": None,
    "last_run_target_serials": None,
    "error": None,
    "last_job_output_json": None,
    "subprocess": None,
}


def _safe_serial(serial: str) -> str:
    return serial.replace(":", "_").replace("/", "_").replace("\\", "_")


def _pause_flag_path(settings: Settings) -> Path:
    d = (PROJECT_ROOT / settings.framework.log_dir).resolve()
    d.mkdir(parents=True, exist_ok=True)
    return d / ".pause_run"


def _append_run_history(
    settings: Settings,
    *,
    script_name: str,
    exit_code: int | None,
    error: str | None,
    results_by_serial: dict[str, dict[str, Any]],
) -> None:
    path = (PROJECT_ROOT / settings.framework.log_dir / "run_history.jsonl").resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "ts": time.time(),
        "script_name": script_name,
        "exit_code": exit_code,
        "error": error,
        "results": list(results_by_serial.values()),
    }
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def _read_run_history(settings: Settings, *, limit: int) -> list[dict[str, Any]]:
    path = (PROJECT_ROOT / settings.framework.log_dir / "run_history.jsonl").resolve()
    if not path.exists():
        return []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    chunk = lines[-limit:] if len(lines) > limit else lines
    out: list[dict[str, Any]] = []
    for line in reversed(chunk):
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def _tail_text(path: Path, *, max_lines: int, max_chars: int = 512_000) -> str:
    if not path.exists():
        return ""
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    if len(raw) > max_chars:
        raw = raw[-max_chars:]
    lines = raw.splitlines()
    return "\n".join(lines[-max_lines:])


def _settings() -> Settings:
    return load_settings()


def _summary_from_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(rows)
    by_status: dict[str, int] = {"idle": 0, "running": 0, "success": 0, "failed": 0}
    for row in rows:
        st = row.get("ui_status", "idle")
        by_status[st] = by_status.get(st, 0) + 1
    emulators = sum(1 for r in rows if r.get("device_type") == "emulator")
    return {
        "total": total,
        "idle": by_status.get("idle", 0),
        "running": by_status.get("running", 0),
        "success": by_status.get("success", 0),
        "failed": by_status.get("failed", 0),
        "emulator": emulators,
        "real": total - emulators,
    }


def _device_payloads(settings: Settings) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Return UI device rows and a serial-index map for port hints."""
    dm = DeviceManager(adb_path=settings.framework.adb_path)
    try:
        discovered = dm.discover_devices()
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"ADB discovery failed: {exc}") from exc

    rows: list[dict[str, Any]] = []
    index_by_serial: dict[str, dict[str, Any]] = {}

    with _run_lock:
        running = _run_state["running"]
        targets = _run_state["target_serials"]
        results_map = dict(_run_state["results_by_serial"])

    if running and targets is not None:
        filtered = [d for d in discovered if d.serial in targets]
        index_map = {d.serial: idx for idx, d in enumerate(filtered)}
    else:
        index_map = {d.serial: idx for idx, d in enumerate(discovered)}

    for device in discovered:
        meta = device.metadata
        display = device.model.strip() if device.model and device.model.strip() else "Thiết bị Android"
        idx = index_map.get(device.serial)
        if idx is not None:
            bundle = allocate_port_bundle(
                idx,
                settings.appium.appium_port_start,
                settings.appium.system_port_start,
                settings.appium.chromedriver_port_start,
            )
            ports = {
                "appium": bundle.appium_port,
                "system": bundle.system_port,
                "chromedriver": bundle.chromedriver_port,
            }
            worker_index = idx
        else:
            ports = None
            worker_index = None

        res = results_map.get(device.serial)
        last_msg = (res or {}).get("message") or ""
        last_phase = (res or {}).get("phase")

        base = {
            "serial": device.serial,
            "uid": device.serial,
            "model": device.model,
            "display_name": display,
            "device_type": device.device_type,
            "adb_status": device.status,
            "worker_index": worker_index,
            "ports": ports,
            "metadata": meta,
            "product": meta.get("product"),
            "device_codename": meta.get("device"),
            "transport_id": meta.get("transport_id"),
            "usb_path": meta.get("usb"),
            "last_result_message": last_msg[:400] if last_msg else None,
            "last_result_phase": last_phase,
        }
        index_by_serial[device.serial] = base

        if running and (targets is None or device.serial in targets):
            ui_status = "running"
        else:
            r = res
            if r is None:
                ui_status = "idle"
            else:
                ui_status = "success" if r.get("success") else "failed"

        row = {**base, "ui_status": ui_status}
        rows.append(row)

    return rows, index_by_serial


def _merge_run_state_with_discovery(
    settings: Settings,
    index_by_serial: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Attach ports for devices targeted in the current/last run order."""
    with _run_lock:
        if _run_state["running"]:
            targets = _run_state["target_serials"]
        else:
            targets = _run_state["last_run_target_serials"]

    dm = DeviceManager(adb_path=settings.framework.adb_path)
    try:
        discovered = dm.discover_devices()
    except Exception:
        discovered = []

    serial_order = [d.serial for d in discovered]
    if targets is not None:
        serial_order = [s for s in serial_order if s in frozenset(targets)]

    allocation: list[dict[str, Any]] = []
    for index, serial in enumerate(serial_order):
        bundle = allocate_port_bundle(
            index,
            settings.appium.appium_port_start,
            settings.appium.system_port_start,
            settings.appium.chromedriver_port_start,
        )
        meta = index_by_serial.get(serial, {})
        label = meta.get("display_name") or serial
        allocation.append(
            {
                "serial": serial,
                "display_name": label,
                "worker_index": index,
                "ports": {
                    "appium": bundle.appium_port,
                    "system": bundle.system_port,
                    "chromedriver": bundle.chromedriver_port,
                },
            }
        )
    return allocation


def _execute_run(
    *,
    request_payload: dict[str, Any],
    output_json: Path,
) -> None:
    settings = _settings()
    script_name = str(request_payload.get("script_name", ""))
    request_path = output_json.parent / "last_run_request.json"
    request_path.write_text(
        json.dumps(request_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "run_job.py"),
        "--output-json",
        str(output_json),
        "--request-json",
        str(request_path),
    ]

    proc: subprocess.Popen[str] | None = None
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(PROJECT_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        with _run_lock:
            _run_state["subprocess"] = proc
        stdout, stderr = proc.communicate()
        exit_code = proc.returncode
    except OSError as exc:
        with _run_lock:
            _run_state["running"] = False
            _run_state["finished_at"] = time.time()
            _run_state["exit_code"] = -1
            _run_state["error"] = str(exc)
            _run_state["results_by_serial"] = {}
            _run_state["last_run_target_serials"] = _run_state["target_serials"]
            _run_state["subprocess"] = None
        return
    finally:
        with _run_lock:
            _run_state["subprocess"] = None

    results_by_serial: dict[str, dict[str, Any]] = {}
    err_text: str | None = None
    if exit_code != 0:
        err_text = (stderr or stdout or "").strip() or f"exit {exit_code}"
    try:
        data = json.loads(output_json.read_text(encoding="utf-8"))
        for item in data.get("results", []):
            serial = item["device_serial"]
            results_by_serial[serial] = item
    except (OSError, json.JSONDecodeError, KeyError):
        if err_text is None:
            err_text = "Không đọc được kết quả JSON sau khi chạy."

    try:
        _append_run_history(
            settings,
            script_name=script_name,
            exit_code=exit_code,
            error=err_text,
            results_by_serial=results_by_serial,
        )
    except OSError:
        pass

    with _run_lock:
        _run_state["running"] = False
        _run_state["finished_at"] = time.time()
        _run_state["exit_code"] = exit_code
        _run_state["results_by_serial"] = results_by_serial
        _run_state["error"] = err_text
        _run_state["last_run_target_serials"] = _run_state["target_serials"]


class DashboardRequestHandler(SimpleHTTPRequestHandler):
    """Serve static files from ``UI_DIR`` and handle ``/api/*`` routes."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(UI_DIR), **kwargs)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        # Quieter default logging
        if self.path.startswith("/api/"):
            super().log_message(format, *args)

    def _send_json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status.value)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Any:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return None
        raw = self.rfile.read(length)
        if not raw:
            return None
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/devices":
            self._handle_api_devices()
            return
        if parsed.path == "/api/scripts":
            self._handle_api_scripts()
            return
        if parsed.path == "/api/settings":
            self._handle_api_settings()
            return
        if parsed.path == "/api/run/status":
            self._handle_api_run_status()
            return
        if parsed.path == "/api/ports":
            self._handle_api_ports()
            return
        if parsed.path == "/api/logs/framework":
            self._handle_api_log_framework(parsed)
            return
        if parsed.path == "/api/history":
            self._handle_api_history(parsed)
            return
        if parsed.path == "/api/health":
            self._handle_api_health()
            return
        if parsed.path == "/api/insights":
            self._handle_api_insights(parsed)
            return
        m = re.match(r"^/api/logs/device/(.+)$", parsed.path)
        if m:
            self._handle_api_log_device(m.group(1), parsed)
            return
        if parsed.path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/run":
            self._handle_api_run_post()
            return
        if parsed.path == "/api/run/stop":
            self._handle_api_run_stop()
            return
        if parsed.path == "/api/run/pause":
            self._handle_api_run_pause()
            return
        if parsed.path == "/api/run/resume":
            self._handle_api_run_resume()
            return
        if parsed.path == "/api/health/autofix":
            self._handle_api_health_autofix()
            return
        if parsed.path == "/api/settings/update":
            self._handle_api_settings_update()
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def _handle_api_devices(self) -> None:
        try:
            settings = _settings()
            rows, _ = _device_payloads(settings)
        except RuntimeError as exc:
            self._send_json({"error": str(exc), "devices": [], "summary": _summary_from_rows([])}, status=HTTPStatus.OK)
            return
        with _run_lock:
            run_in_progress = _run_state["running"]
        payload = {
            "devices": rows,
            "summary": _summary_from_rows(rows),
            "run_in_progress": run_in_progress,
        }
        self._send_json(payload)

    def _handle_api_scripts(self) -> None:
        settings = _settings()
        try:
            names = list_available_scripts(settings.framework.script_directory)
        except FileNotFoundError as exc:
            self._send_json({"error": str(exc), "scripts": []}, status=HTTPStatus.OK)
            return
        self._send_json({"scripts": names})

    def _handle_api_settings(self) -> None:
        s = _settings()
        payload = settings_to_api_dict(s)
        payload["script_name"] = s.framework.script_name
        payload["google_search_text"] = s.framework.google_search_text
        payload["script_directory"] = str(s.framework.script_directory)
        self._send_json(payload)

    def _handle_api_settings_update(self) -> None:
        try:
            body = self._read_json_body() or {}
        except json.JSONDecodeError:
            self._send_json({"error": "Invalid JSON"}, status=HTTPStatus.BAD_REQUEST)
            return
        if not isinstance(body, dict):
            self._send_json({"error": "Body must be a JSON object"}, status=HTTPStatus.BAD_REQUEST)
            return
        try:
            merged = merge_update_user_settings(body)
        except (OSError, TypeError, ValueError) as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return
        out = settings_to_api_dict(merged)
        out["script_name"] = merged.framework.script_name
        out["google_search_text"] = merged.framework.google_search_text
        out["script_directory"] = str(merged.framework.script_directory)
        self._send_json({"ok": True, "settings": out})

    def _handle_api_health(self) -> None:
        settings = _settings()
        with _run_lock:
            run_in_progress = _run_state["running"]
        checks = run_health_checks(settings, run_in_progress=run_in_progress)
        overall_ok = all(c.ok for c in checks if c.severity == "error")
        self._send_json(
            {
                "ok": overall_ok,
                "checks": checks_to_jsonable(checks),
                "run_in_progress": run_in_progress,
            }
        )

    def _handle_api_health_autofix(self) -> None:
        try:
            body = self._read_json_body() or {}
        except json.JSONDecodeError:
            self._send_json({"error": "Invalid JSON"}, status=HTTPStatus.BAD_REQUEST)
            return
        remove_pause = bool(body.get("remove_pause_if_idle"))
        settings = _settings()
        with _run_lock:
            run_in_progress = _run_state["running"]
        actions = safe_autofix(
            settings,
            remove_pause_if_idle=remove_pause,
            run_in_progress=run_in_progress,
        )
        checks = run_health_checks(load_settings(), run_in_progress=run_in_progress)
        overall_ok = all(c.ok for c in checks if c.severity == "error")
        self._send_json(
            {
                "ok": overall_ok,
                "actions": actions,
                "checks": checks_to_jsonable(checks),
            }
        )

    def _handle_api_insights(self, parsed) -> None:
        qs = parse_qs(parsed.query or "")
        limit = min(int(qs.get("limit", ["50"])[0] or 50), 200)
        settings = _settings()
        path = (PROJECT_ROOT / settings.framework.log_dir / "run_history.jsonl").resolve()
        payload = build_insights(path, limit_runs=limit)
        self._send_json(payload)

    def _handle_api_run_status(self) -> None:
        settings = _settings()
        pause_path = _pause_flag_path(settings)
        with _run_lock:
            snap = {
                "running": _run_state["running"],
                "started_at": _run_state["started_at"],
                "finished_at": _run_state["finished_at"],
                "exit_code": _run_state["exit_code"],
                "error": _run_state["error"],
                "results": list(_run_state["results_by_serial"].values()),
                "paused": pause_path.exists(),
            }
        self._send_json(snap)

    def _handle_api_ports(self) -> None:
        try:
            settings = _settings()
            _, index_by_serial = _device_payloads(settings)
            allocation = _merge_run_state_with_discovery(settings, index_by_serial)
        except RuntimeError as exc:
            self._send_json({"error": str(exc), "allocation": []}, status=HTTPStatus.OK)
            return
        with _run_lock:
            run_in_progress = _run_state["running"]
        self._send_json({"allocation": allocation, "run_in_progress": run_in_progress})

    def _handle_api_log_framework(self, parsed) -> None:
        qs = parse_qs(parsed.query or "")
        tail = int(qs.get("tail", ["800"])[0] or 800)
        path = PROJECT_ROOT / _settings().framework.log_dir / "framework.log"
        text = _tail_text(path.resolve(), max_lines=max(tail, 1))
        self._send_json({"path": str(path), "content": text})

    def _handle_api_history(self, parsed) -> None:
        qs = parse_qs(parsed.query or "")
        limit = min(int(qs.get("limit", ["80"])[0] or 80), 500)
        rows = _read_run_history(_settings(), limit=limit)
        self._send_json({"runs": rows})

    def _handle_api_run_stop(self) -> None:
        with _run_lock:
            proc = _run_state.get("subprocess")
        if proc is None:
            self._send_json({"ok": False, "message": "Không có tiến trình run_job để dừng."})
            return
        try:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        except OSError as exc:
            self._send_json({"ok": False, "message": str(exc)})
            return
        self._send_json({"ok": True})

    def _handle_api_run_pause(self) -> None:
        p = _pause_flag_path(_settings())
        p.write_text("1", encoding="utf-8")
        self._send_json({"ok": True, "paused": True})

    def _handle_api_run_resume(self) -> None:
        p = _pause_flag_path(_settings())
        if p.exists():
            p.unlink()
        self._send_json({"ok": True, "paused": False})

    def _handle_api_log_device(self, serial_quoted: str, parsed) -> None:
        serial = unquote(serial_quoted)
        qs = parse_qs(parsed.query or "")
        tail = int(qs.get("tail", ["800"])[0] or 800)
        safe = _safe_serial(serial)
        path = PROJECT_ROOT / _settings().framework.log_dir / f"device_{safe}.log"
        text = _tail_text(path.resolve(), max_lines=max(tail, 1))
        self._send_json({"serial": serial, "path": str(path), "content": text})

    def _handle_api_run_post(self) -> None:
        try:
            body = self._read_json_body() or {}
        except json.JSONDecodeError:
            self._send_json({"error": "Invalid JSON"}, status=HTTPStatus.BAD_REQUEST)
            return

        script_name = str(body.get("script_name", "")).strip()
        if not script_name:
            self._send_json({"error": "script_name is required"}, status=HTTPStatus.BAD_REQUEST)
            return

        if "device_serials" in body:
            ds = body["device_serials"]
            if ds is None:
                filter_serials: list[str] | None = None
            elif isinstance(ds, list):
                filter_serials = [str(s).strip() for s in ds if str(s).strip()]
            else:
                self._send_json({"error": "device_serials must be null or an array"}, status=HTTPStatus.BAD_REQUEST)
                return
        else:
            filter_serials = None

        with _run_lock:
            if _run_state["running"]:
                self._send_json({"error": "A run is already in progress."}, status=HTTPStatus.CONFLICT)
                return
            _run_state["running"] = True
            _run_state["started_at"] = time.time()
            _run_state["finished_at"] = None
            _run_state["exit_code"] = None
            _run_state["results_by_serial"] = {}
            _run_state["error"] = None
            if filter_serials is None:
                _run_state["target_serials"] = None
            else:
                _run_state["target_serials"] = frozenset(filter_serials)

        log_dir = PROJECT_ROOT / _settings().framework.log_dir
        log_dir.mkdir(parents=True, exist_ok=True)
        output_json = log_dir / "last_run_results.json"
        with _run_lock:
            _run_state["last_job_output_json"] = str(output_json)

        request_payload: dict[str, Any] = {
            "script_name": script_name,
            "device_serials": filter_serials,
        }

        thread = threading.Thread(
            target=_execute_run,
            kwargs={
                "request_payload": request_payload,
                "output_json": output_json,
            },
            daemon=True,
            name="run-job",
        )
        thread.start()
        self._send_json({"started": True, "output_json": str(output_json)})


def main(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
    server = ThreadingHTTPServer((host, port), DashboardRequestHandler)
    print(f"Dashboard: http://{host}:{port}/  (API under /api/)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
