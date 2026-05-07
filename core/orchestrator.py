"""Top-level process orchestration for multi-device execution."""

from __future__ import annotations

import multiprocessing as mp
import time
from collections import Counter, deque
from collections.abc import Callable, Collection
from pathlib import Path
from queue import Empty

from config.settings import Settings
from core.appium_manager import AppiumManager
from core.device_manager import DeviceManager
from core.driver_factory import AppiumDriverFactory
from core.logger import configure_logging, get_device_logger, get_framework_logger, shutdown_logging
from core.models import DeviceInfo, WorkerPhase, WorkerResult
from core.worker import WorkerDependencies, run_worker
from scripts.registry import get_script


def run_worker_process(
    device: DeviceInfo,
    worker_index: int,
    settings: Settings,
    result_queue: mp.Queue,
) -> None:
    """Child-process entrypoint for a single device worker."""
    configure_logging(log_dir=settings.framework.log_dir)
    dev_log = get_device_logger(device.serial)
    dev_log.info(
        "Thiết bị trong worker: serial=%s model=%s loai=%s (log chi tiết quá trình chạy ở file này)",
        device.serial,
        device.model or "",
        device.device_type,
    )
    try:
        dependencies = WorkerDependencies(
            appium_manager=AppiumManager(
                appium_path=settings.framework.appium_path,
                host=settings.appium.host,
                base_path=settings.appium.base_path,
                log_dir=settings.framework.log_dir,
                startup_timeout_seconds=settings.appium.startup_timeout_seconds,
            ),
            driver_factory=AppiumDriverFactory(),
            script=get_script(settings.framework.script_name, settings.framework.script_directory),
        )
        result = run_worker(
            device=device,
            worker_index=worker_index,
            settings=settings,
            dependencies=dependencies,
        )
    except Exception as exc:  # noqa: BLE001
        result = WorkerResult(
            device_serial=device.serial,
            success=False,
            message=f"Process bootstrap failed: {type(exc).__name__}: {exc}",
            phase=WorkerPhase.PROCESS_BOOTSTRAP,
        )
    finally:
        result_queue.put(result)
        shutdown_logging()


class Orchestrator:
    """Coordinate device discovery and worker process creation."""

    def __init__(
        self,
        settings: Settings | None = None,
        device_manager: DeviceManager | None = None,
        process_factory: Callable[..., mp.Process] | None = None,
        result_queue_factory: Callable[[], mp.Queue] | None = None,
        worker_entrypoint: Callable[[DeviceInfo, int, Settings, mp.Queue], None] | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self.device_manager = device_manager or DeviceManager(adb_path=self.settings.framework.adb_path)
        self.process_factory = process_factory or mp.Process
        self.result_queue_factory = result_queue_factory or mp.Queue
        self.worker_entrypoint = worker_entrypoint or run_worker_process
        configure_logging(log_dir=self.settings.framework.log_dir)
        self.logger = get_framework_logger()

    def run(self, device_serials: Collection[str] | None = None) -> list[WorkerResult]:
        """Run the orchestration flow.

        If ``device_serials`` is provided, only those serials (among currently
        online devices) are run. An empty collection runs nothing.
        """
        try:
            devices = self.device_manager.discover_devices()
            if not devices:
                self.logger.warning("No online devices discovered. Nothing to run.")
                return []

            if device_serials is not None:
                if len(device_serials) == 0:
                    self.logger.warning("No devices selected. Nothing to run.")
                    return []
                allowed = frozenset(device_serials)
                discovered_serials = {d.serial for d in devices}
                devices = [d for d in devices if d.serial in allowed]
                skipped = allowed - discovered_serials
                if skipped:
                    self.logger.warning("Selected serials not online (skipped): %s", sorted(skipped))
                if not devices:
                    self.logger.warning("No matching online devices for selection. Nothing to run.")
                    return []

            n_devices = len(devices)
            max_par_setting = self.settings.framework.max_parallel_workers
            if max_par_setting and max_par_setting > 0:
                effective_max = min(max_par_setting, n_devices)
            else:
                effective_max = n_devices

            base_timeout = float(self.settings.framework.worker_result_timeout_seconds)
            if effective_max < n_devices:
                rounds = (n_devices + effective_max - 1) // effective_max
                deadline_seconds = base_timeout * max(1, rounds)
            else:
                deadline_seconds = base_timeout

            self.logger.info(
                "Tom tat orchestrator: script=%s so_thiet_bi=%s serials=%s max_parallel=%s timeout_s=%.1f",
                self.settings.framework.script_name,
                n_devices,
                [d.serial for d in devices],
                effective_max if effective_max < n_devices else "full",
                deadline_seconds,
            )
            result_queue = self.result_queue_factory()
            processes: dict[str, mp.Process] = {}

            log_dir = Path(self.settings.framework.log_dir)
            log_dir.mkdir(parents=True, exist_ok=True)
            pause_file = log_dir / ".pause_run"

            pending_spawn: deque[tuple[int, DeviceInfo]] = deque(enumerate(devices))

            def spawn_workers() -> None:
                while len(processes) < effective_max and pending_spawn:
                    self._wait_while_paused(pause_file)
                    worker_index, device = pending_spawn.popleft()
                    process = self.process_factory(
                        target=self.worker_entrypoint,
                        args=(device, worker_index, self.settings, result_queue),
                        name=f"worker-{device.serial}",
                    )
                    process.start()
                    processes[device.serial] = process
                    self.logger.info(
                        "Da spawn worker: serial=%s process=%s index=%s",
                        device.serial,
                        process.name,
                        worker_index,
                    )

            spawn_workers()

            results_by_serial: dict[str, WorkerResult] = {}
            pending_serials = {device.serial for device in devices}
            deadline = time.monotonic() + deadline_seconds

            while pending_serials:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self.logger.error("Timed out waiting for worker results.")
                    break

                try:
                    result = result_queue.get(timeout=min(1.0, max(0.01, remaining)))
                except Empty:
                    continue

                results_by_serial[result.device_serial] = result
                pending_serials.discard(result.device_serial)
                msg_short = (result.message or "").replace("\n", " ")[:160]
                self.logger.info(
                    "Ket qua worker: serial=%s success=%s phase=%s attempts=%s msg=%s",
                    result.device_serial,
                    result.success,
                    result.phase.value,
                    result.attempts,
                    msg_short,
                )

                proc = processes.pop(result.device_serial, None)
                if proc is not None:
                    proc.join(timeout=self.settings.framework.worker_shutdown_timeout_seconds)
                    if proc.is_alive():
                        self._terminate_process(proc)

                spawn_workers()

            results: list[WorkerResult] = list(results_by_serial.values())

            for serial in pending_serials:
                process = processes.get(serial)
                if process is None:
                    timeout_result = WorkerResult(
                        device_serial=serial,
                        success=False,
                        message="Orchestrator timed out before this device's worker was started (queue backlog / limit).",
                        phase=WorkerPhase.ORCHESTRATION,
                    )
                    results.append(timeout_result)
                    self.logger.error(
                        "No worker process was spawned for %s before timeout.",
                        serial,
                    )
                    continue
                if process.is_alive():
                    self._terminate_process(process)
                    timeout_result = WorkerResult(
                        device_serial=serial,
                        success=False,
                        message="Worker timed out and was terminated by orchestrator.",
                        phase=WorkerPhase.TIMEOUT,
                    )
                else:
                    timeout_result = WorkerResult(
                        device_serial=serial,
                        success=False,
                        message="Worker process exited without returning a result.",
                        phase=WorkerPhase.ORCHESTRATION,
                    )
                results.append(timeout_result)
                self.logger.error(
                    "No successful worker result received for %s phase=%s message=%s",
                    serial,
                    timeout_result.phase,
                    timeout_result.message,
                )

            for process in processes.values():
                process.join(timeout=self.settings.framework.worker_shutdown_timeout_seconds)
                if process.is_alive():
                    self._terminate_process(process)
                self.logger.info("Worker process ket thuc: %s exitcode=%s", process.name, process.exitcode)

            success_count = sum(1 for result in results if result.success)
            failure_count = len(results) - success_count
            phase_counts = Counter(result.phase for result in results)
            self.logger.info(
                "Tom tat lan chay: tong=%s thanh_cong=%s loi=%s phase_counts=%s",
                len(results),
                success_count,
                failure_count,
                dict(phase_counts),
            )
            return results
        finally:
            shutdown_logging()

    def _wait_while_paused(self, pause_path: Path) -> None:
        """Block until pause file is removed (nhảy spawn worker tiếp theo)."""
        while pause_path.exists():
            self.logger.info(
                "Tam dung spawn: xoa file %s de tiep tuc (resume).",
                pause_path.name,
            )
            time.sleep(0.4)

    def _terminate_process(self, process: mp.Process) -> None:
        process.terminate()
        process.join(timeout=self.settings.framework.worker_shutdown_timeout_seconds)
        if process.is_alive() and hasattr(process, "kill"):
            process.kill()
            process.join(timeout=self.settings.framework.worker_shutdown_timeout_seconds)
