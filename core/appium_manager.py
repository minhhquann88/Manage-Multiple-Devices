"""Appium server lifecycle management for a single device."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from shutil import which
from urllib.error import URLError
from urllib.request import urlopen

from core.models import DeviceInfo, PortBundle
from utils.process import stop_process


DEFAULT_STARTUP_TIMEOUT_SECONDS = 30
DEFAULT_STOP_TIMEOUT_SECONDS = 5


class AppiumManager:
    """Start and stop Appium processes for device workers."""

    def __init__(
        self,
        appium_path: str = "appium",
        host: str = "127.0.0.1",
        base_path: str = "/",
        log_dir: str | Path = "logs",
        startup_timeout_seconds: int = DEFAULT_STARTUP_TIMEOUT_SECONDS,
        stop_timeout_seconds: int = DEFAULT_STOP_TIMEOUT_SECONDS,
    ) -> None:
        self.appium_path = appium_path
        self.host = host
        self.base_path = self._normalize_base_path(base_path)
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.startup_timeout_seconds = startup_timeout_seconds
        self.stop_timeout_seconds = stop_timeout_seconds
        self._processes: dict[str, subprocess.Popen[str]] = {}
        self._log_paths: dict[str, Path] = {}

    def start(self, device: DeviceInfo, ports: PortBundle) -> str:
        """Start Appium for a device and return the server URL."""
        if device.serial in self._processes:
            raise RuntimeError(f"Appium is already running for device {device.serial}")

        appium_url = self._build_server_url(ports.appium_port)
        process = self._spawn_process(device, ports)
        self._processes[device.serial] = process
        self._log_paths[device.serial] = self._build_log_path(device)

        try:
            self._wait_until_ready(device, appium_url)
        except Exception:
            self.stop(device)
            raise

        return appium_url

    def stop(self, device: DeviceInfo) -> None:
        """Stop Appium for a device."""
        process = self._processes.pop(device.serial, None)
        self._log_paths.pop(device.serial, None)
        if process is None:
            return
        stop_process(process, timeout_seconds=self.stop_timeout_seconds)

    def _spawn_process(self, device: DeviceInfo, ports: PortBundle) -> subprocess.Popen[str]:
        command = self._build_command(device, ports)
        executable = self._resolve_appium_path()
        command[0] = executable
        log_path = self._build_log_path(device)
        log_path.write_text("", encoding="utf-8")
        log_handle = log_path.open("a", encoding="utf-8")
        try:
            return subprocess.Popen(
                command,
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                text=True,
                shell=False,
            )
        finally:
            log_handle.close()

    def _build_command(self, device: DeviceInfo, ports: PortBundle) -> list[str]:
        default_capabilities: dict[str, object] = {
            "appium:udid": device.serial,
            "appium:systemPort": ports.system_port,
        }
        if ports.chromedriver_port is not None:
            default_capabilities["appium:chromedriverPort"] = ports.chromedriver_port

        command = [
            self.appium_path,
            "--address",
            self.host,
            "--port",
            str(ports.appium_port),
            "--base-path",
            self.base_path,
            "--session-override",
            "--log-level",
            "info",
            "--default-capabilities",
            json.dumps(default_capabilities),
        ]

        return command

    def _build_server_url(self, port: int) -> str:
        if self.base_path == "/":
            return f"http://{self.host}:{port}"
        return f"http://{self.host}:{port}{self.base_path}"

    def _wait_until_ready(self, device: DeviceInfo, appium_url: str) -> None:
        status_url = f"{appium_url.rstrip('/')}/status"
        deadline = time.monotonic() + self.startup_timeout_seconds
        process = self._processes[device.serial]

        while time.monotonic() < deadline:
            return_code = process.poll()
            if return_code is not None:
                appium_log = self._read_log_excerpt(device)
                raise RuntimeError(
                    f"Appium process exited early with code {return_code} for {device.serial}. "
                    f"See log: {self._build_log_path(device)}. Output: {appium_log}"
                )
            try:
                with urlopen(status_url, timeout=2) as response:
                    if response.status == 200:
                        return
            except URLError:
                time.sleep(0.5)

        appium_log = self._read_log_excerpt(device)
        raise TimeoutError(
            f"Appium server did not become ready before timeout: {status_url}. "
            f"See log: {self._build_log_path(device)}. Output: {appium_log}"
        )

    def _resolve_appium_path(self) -> str:
        resolved = which(self.appium_path)
        if resolved:
            return resolved

        raise FileNotFoundError(
            f'Cannot resolve Appium executable "{self.appium_path}". Install Appium or update the configured path.'
        )

    def _normalize_base_path(self, base_path: str) -> str:
        if not base_path or base_path == "/":
            return "/"
        if not base_path.startswith("/"):
            return f"/{base_path}"
        return base_path

    def _build_log_path(self, device: DeviceInfo) -> Path:
        safe_serial = device.serial.replace(":", "_").replace("/", "_").replace("\\", "_")
        return self.log_dir / f"appium_{safe_serial}.log"

    def _read_log_excerpt(self, device: DeviceInfo, max_chars: int = 500) -> str:
        log_path = self._build_log_path(device)
        if not log_path.exists():
            return "<no appium log output captured>"

        content = log_path.read_text(encoding="utf-8", errors="replace").strip()
        if not content:
            return "<appium log is empty>"
        if len(content) <= max_chars:
            return content
        return content[-max_chars:]
