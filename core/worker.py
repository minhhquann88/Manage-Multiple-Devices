"""Single-device worker lifecycle executed inside a child process."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol

from config.settings import Settings
from core.appium_manager import AppiumManager
from core.logger import configure_logging, get_device_logger
from core.models import DeviceInfo, PortBundle, WorkerPhase, WorkerResult
from scripts.base_script import BaseScript, ScriptContext
from utils.ports import allocate_port_bundle
from utils.retry import retry_call


class DriverFactoryProtocol(Protocol):
    """Contract for creating and cleaning up drivers inside a worker."""

    def create_driver(self, *, device: DeviceInfo, appium_url: str, settings: Settings, ports: PortBundle) -> object:
        """Create a driver for one device."""

    def quit_driver(self, driver: object) -> None:
        """Quit a previously created driver."""


PortAllocator = Callable[[int, int, int, int], PortBundle]


@dataclass(slots=True)
class WorkerDependencies:
    """Injected dependencies for a single-device worker."""

    appium_manager: AppiumManager
    driver_factory: DriverFactoryProtocol
    script: BaseScript
    port_allocator: PortAllocator = allocate_port_bundle


class Worker:
    """Run one device lifecycle inside a child process."""

    def __init__(
        self,
        *,
        device: DeviceInfo,
        worker_index: int,
        settings: Settings,
        dependencies: WorkerDependencies,
    ) -> None:
        self.device = device
        self.worker_index = worker_index
        self.settings = settings
        self.dependencies = dependencies
        configure_logging(log_dir=settings.framework.log_dir)
        self.logger = get_device_logger(device.serial)

    def run(self) -> WorkerResult:
        """Execute the full lifecycle for a single device."""
        ports = self._allocate_ports()
        driver: object | None = None
        appium_started = False
        appium_url: str | None = None
        cleanup_errors: list[str] = []
        self.logger.info("Worker started for %s", self.device.serial)

        try:
            appium_url, appium_attempts = retry_call(
                lambda: self.dependencies.appium_manager.start(self.device, ports),
                retry_attempts=self.settings.framework.retry_attempts,
                delay_seconds=self.settings.framework.retry_delay_seconds,
                on_retry=lambda attempt, total, exc: self.logger.warning(
                    "Appium start retry for %s attempt=%s/%s error=%s",
                    self.device.serial,
                    attempt + 1,
                    total,
                    exc,
                ),
            )
            appium_started = True
            self.logger.info(
                "Appium started for %s at %s after %s attempt(s)",
                self.device.serial,
                appium_url,
                appium_attempts,
            )
        except Exception as exc:
            message = self._compose_failure_message(f"{type(exc).__name__}: {exc}", cleanup_errors)
            self.logger.exception("Worker failed during appium start for %s", self.device.serial)
            return WorkerResult(
                device_serial=self.device.serial,
                success=False,
                message=message,
                phase=WorkerPhase.APPIUM_START,
                attempts=self.settings.framework.retry_attempts + 1,
            )

        driver_attempts = 1
        driver_attempt_counter = {"count": 0}
        try:
            driver, driver_attempts = retry_call(
                lambda: self._create_driver_with_attempt_counter(
                    attempt_counter=driver_attempt_counter,
                    appium_url=appium_url,
                    ports=ports,
                ),
                retry_attempts=self.settings.framework.retry_attempts,
                delay_seconds=self.settings.framework.retry_delay_seconds,
                on_retry=lambda attempt, total, exc: self.logger.warning(
                    "Driver creation retry for %s attempt=%s/%s error=%s",
                    self.device.serial,
                    attempt + 1,
                    total,
                    exc,
                ),
            )
            self.logger.info("Driver created for %s", self.device.serial)
            script_context = ScriptContext(
                device=self.device,
                settings=self.settings,
                logger=self.logger,
            )
            self.dependencies.script.run(driver, script_context)
        except Exception as exc:
            cleanup_errors.extend(self._cleanup(driver, appium_started))
            message = self._compose_failure_message(f"{type(exc).__name__}: {exc}", cleanup_errors)
            phase = WorkerPhase.DRIVER_CREATE if driver is None else WorkerPhase.SCRIPT_RUN
            attempts = driver_attempt_counter["count"] if driver is None else 1
            self.logger.exception("Worker failed for %s", self.device.serial)
            return WorkerResult(
                device_serial=self.device.serial,
                success=False,
                message=message,
                phase=phase,
                attempts=attempts,
            )

        cleanup_errors.extend(self._cleanup(driver, appium_started))
        if cleanup_errors:
            message = self._compose_failure_message("Cleanup failed", cleanup_errors)
            self.logger.error("Worker cleanup failed for %s: %s", self.device.serial, message)
            return WorkerResult(
                device_serial=self.device.serial,
                success=False,
                message=message,
                phase=WorkerPhase.CLEANUP,
            )

        self.logger.info("Worker completed successfully for %s", self.device.serial)
        return WorkerResult(
            device_serial=self.device.serial,
            success=True,
            message=f"Worker completed successfully for {self.device.serial}",
            phase=WorkerPhase.SUCCESS,
        )

    def _allocate_ports(self) -> PortBundle:
        return self.dependencies.port_allocator(
            self.worker_index,
            self.settings.appium.appium_port_start,
            self.settings.appium.system_port_start,
            self.settings.appium.chromedriver_port_start,
        )

    def _create_driver_with_attempt_counter(
        self,
        *,
        attempt_counter: dict[str, int],
        appium_url: str,
        ports: PortBundle,
    ) -> object:
        attempt_counter["count"] += 1
        return self.dependencies.driver_factory.create_driver(
            device=self.device,
            appium_url=appium_url,
            settings=self.settings,
            ports=ports,
        )

    def _cleanup(self, driver: object | None, appium_started: bool) -> list[str]:
        errors: list[str] = []

        if driver is not None:
            try:
                self.dependencies.driver_factory.quit_driver(driver)
            except Exception as exc:
                errors.append(f"driver cleanup failed: {exc}")

        if appium_started:
            try:
                self.dependencies.appium_manager.stop(self.device)
            except Exception as exc:
                errors.append(f"appium cleanup failed: {exc}")

        return errors

    def _compose_failure_message(self, primary_message: str, cleanup_errors: list[str]) -> str:
        if not cleanup_errors:
            return primary_message
        return f"{primary_message}. Cleanup issues: {'; '.join(cleanup_errors)}"


def run_worker(
    *,
    device: DeviceInfo,
    worker_index: int,
    settings: Settings,
    dependencies: WorkerDependencies,
) -> WorkerResult:
    """Run the device lifecycle from Appium startup to cleanup."""
    worker = Worker(
        device=device,
        worker_index=worker_index,
        settings=settings,
        dependencies=dependencies,
    )
    return worker.run()
