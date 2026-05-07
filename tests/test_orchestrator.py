"""Tests for top-level runtime orchestration."""

from __future__ import annotations

import unittest
from queue import Queue

from config.settings import Settings
from core.models import DeviceInfo, WorkerPhase, WorkerResult
from core.orchestrator import Orchestrator


class FakeDeviceManager:
    def __init__(self, devices: list[DeviceInfo]) -> None:
        self.devices = devices

    def discover_devices(self) -> list[DeviceInfo]:
        return list(self.devices)


class FakeProcess:
    def __init__(self, target, args, name: str, auto_run: bool = True) -> None:
        self._target = target
        self._args = args
        self.name = name
        self.exitcode = 0
        self.started = False
        self.joined = False
        self.terminated = False
        self.killed = False
        self.auto_run = auto_run
        self.alive = False

    def start(self) -> None:
        self.started = True
        self.alive = True
        if self.auto_run:
            self._target(*self._args)
            self.alive = False

    def join(self, timeout: float | None = None) -> None:
        self.joined = True
        if self.terminated or self.killed:
            self.alive = False

    def is_alive(self) -> bool:
        return self.alive

    def terminate(self) -> None:
        self.terminated = True
        self.alive = False
        self.exitcode = -15

    def kill(self) -> None:
        self.killed = True
        self.alive = False
        self.exitcode = -9


def fake_process_factory(*, target, args, name):
    return FakeProcess(target=target, args=args, name=name)


def fake_hanging_process_factory(*, target, args, name):
    return FakeProcess(target=target, args=args, name=name, auto_run=False)


def success_worker_entry(device: DeviceInfo, worker_index: int, settings: Settings, result_queue: Queue) -> None:
    result_queue.put(
        WorkerResult(
            device_serial=device.serial,
            success=True,
            message=f"worker_index={worker_index} script={settings.framework.script_name}",
            phase=WorkerPhase.SUCCESS,
        )
    )


class OrchestratorTests(unittest.TestCase):
    def test_run_returns_empty_when_no_devices(self) -> None:
        orchestrator = Orchestrator(
            settings=Settings(),
            device_manager=FakeDeviceManager([]),
            process_factory=fake_process_factory,
            result_queue_factory=Queue,
            worker_entrypoint=success_worker_entry,
        )

        results = orchestrator.run()

        self.assertEqual(results, [])

    def test_run_spawns_process_per_device_and_collects_results(self) -> None:
        devices = [
            DeviceInfo(serial="emulator-5554", status="device"),
            DeviceInfo(serial="R58M35XXXXY", status="device"),
        ]
        orchestrator = Orchestrator(
            settings=Settings(),
            device_manager=FakeDeviceManager(devices),
            process_factory=fake_process_factory,
            result_queue_factory=Queue,
            worker_entrypoint=success_worker_entry,
        )

        results = orchestrator.run()

        self.assertEqual(len(results), 2)
        self.assertEqual({result.device_serial for result in results}, {"emulator-5554", "R58M35XXXXY"})
        self.assertTrue(all(result.success for result in results))

    def test_run_marks_timeout_when_worker_hangs(self) -> None:
        settings = Settings()
        settings.framework.worker_result_timeout_seconds = 1
        settings.framework.worker_shutdown_timeout_seconds = 0
        devices = [DeviceInfo(serial="emulator-5554", status="device")]
        orchestrator = Orchestrator(
            settings=settings,
            device_manager=FakeDeviceManager(devices),
            process_factory=fake_hanging_process_factory,
            result_queue_factory=Queue,
            worker_entrypoint=success_worker_entry,
        )

        results = orchestrator.run()

        self.assertEqual(len(results), 1)
        self.assertFalse(results[0].success)
        self.assertEqual(results[0].phase, WorkerPhase.TIMEOUT)

    def test_run_respects_max_parallel_workers(self) -> None:
        """Pool mode: spawn at most one worker at a time; all devices still get results."""
        settings = Settings()
        settings.framework.max_parallel_workers = 1
        devices = [
            DeviceInfo(serial="A", status="device"),
            DeviceInfo(serial="B", status="device"),
            DeviceInfo(serial="C", status="device"),
        ]
        orchestrator = Orchestrator(
            settings=settings,
            device_manager=FakeDeviceManager(devices),
            process_factory=fake_process_factory,
            result_queue_factory=Queue,
            worker_entrypoint=success_worker_entry,
        )

        results = orchestrator.run()

        self.assertEqual(len(results), 3)
        self.assertEqual({r.device_serial for r in results}, {"A", "B", "C"})
        self.assertTrue(all(r.success for r in results))


if __name__ == "__main__":
    unittest.main()
