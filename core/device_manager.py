"""Device discovery and parsing logic for Android devices."""

from __future__ import annotations

from core.models import DeviceInfo
from utils.adb import run_adb_command


ADB_LIST_DEVICES_ARGS = ["devices", "-l"]
ONLINE_DEVICE_STATUSES = {"device"}
KNOWN_DEVICE_STATUSES = {"device", "offline", "unauthorized"}


class DeviceManager:
    """Discover and normalize Android devices from ADB output."""

    def __init__(self, adb_path: str = "adb", adb_timeout_seconds: int = 15) -> None:
        self.adb_path = adb_path
        self.adb_timeout_seconds = adb_timeout_seconds

    def discover_devices(self) -> list[DeviceInfo]:
        """Return online devices discovered from adb."""
        result = run_adb_command(
            ADB_LIST_DEVICES_ARGS,
            adb_path=self.adb_path,
            timeout_seconds=self.adb_timeout_seconds,
        )
        if result.returncode != 0:
            stderr = result.stderr.strip() or "unknown adb error"
            raise RuntimeError(f"ADB device discovery failed: {stderr}")

        devices = self.parse_devices_output(result.stdout)
        return [device for device in devices if device.status in ONLINE_DEVICE_STATUSES]

    def parse_devices_output(self, output: str) -> list[DeviceInfo]:
        """Parse `adb devices -l` output into normalized device models."""
        devices: list[DeviceInfo] = []

        for raw_line in output.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("List of devices attached"):
                continue

            device = self._parse_device_line(line)
            if device is not None:
                devices.append(device)

        return devices

    def _parse_device_line(self, line: str) -> DeviceInfo | None:
        tokens = line.split()
        if len(tokens) < 2:
            return None

        serial = tokens[0]
        status = self._extract_status(tokens[1:])
        if status is None:
            return None

        metadata = self._parse_metadata(tokens[2:])
        model = metadata.get("model")
        return DeviceInfo(
            serial=serial,
            status=status,
            model=model,
            device_type=self._infer_device_type(serial),
            metadata=dict(metadata),
        )

    def _extract_status(self, tokens: list[str]) -> str | None:
        for token in tokens:
            if token in KNOWN_DEVICE_STATUSES:
                return token
        return None

    def _parse_metadata(self, tokens: list[str]) -> dict[str, str]:
        metadata: dict[str, str] = {}
        for token in tokens:
            if ":" not in token:
                continue
            key, value = token.split(":", 1)
            if key and value:
                metadata[key] = value
        return metadata

    def _infer_device_type(self, serial: str) -> str:
        if serial.startswith("emulator-"):
            return "emulator"
        return "real"
