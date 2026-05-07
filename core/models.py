"""Core data models shared across the runtime."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class DeviceStatus(str, Enum):
    DISCOVERED = "discovered"
    READY = "ready"
    RUNNING = "running"
    FAILED = "failed"
    STOPPED = "stopped"


class WorkerPhase(str, Enum):
    PROCESS_BOOTSTRAP = "process_bootstrap"
    APPIUM_START = "appium_start"
    DRIVER_CREATE = "driver_create"
    SCRIPT_RUN = "script_run"
    CLEANUP = "cleanup"
    ORCHESTRATION = "orchestration"
    TIMEOUT = "timeout"
    SUCCESS = "success"


@dataclass(slots=True)
class DeviceInfo:
    serial: str
    status: str
    model: str | None = None
    device_type: str = "real"
    #: Raw ``adb devices -l`` key:value pairs (product, device, transport_id, usb, …)
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class PortBundle:
    appium_port: int
    system_port: int
    chromedriver_port: int | None = None


@dataclass(slots=True)
class WorkerResult:
    device_serial: str
    success: bool
    message: str
    phase: WorkerPhase
    attempts: int = 1
