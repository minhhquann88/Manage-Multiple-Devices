"""Tests for single-device worker lifecycle."""

from __future__ import annotations

import unittest
from logging import Logger

from config.settings import Settings
from core.models import DeviceInfo, WorkerPhase
from core.worker import WorkerDependencies, run_worker
from scripts.base_script import BaseScript, ScriptContext


class FakeAppiumManager:
    def __init__(
        self,
        start_error: Exception | None = None,
        stop_error: Exception | None = None,
        fail_start_attempts: int = 0,
    ) -> None:
        self.start_error = start_error
        self.stop_error = stop_error
        self.start_calls: list[tuple[str, int]] = []
        self.stop_calls: list[str] = []
        self.fail_start_attempts = fail_start_attempts

    def start(self, device: DeviceInfo, ports: object) -> str:
        self.start_calls.append((device.serial, ports.appium_port))
        if len(self.start_calls) <= self.fail_start_attempts:
            raise RuntimeError("transient appium failure")
        if self.start_error is not None:
            raise self.start_error
        return f"http://127.0.0.1:{ports.appium_port}/wd/hub"

    def stop(self, device: DeviceInfo) -> None:
        self.stop_calls.append(device.serial)
        if self.stop_error is not None:
            raise self.stop_error


class FakeDriverFactory:
    def __init__(
        self,
        create_error: Exception | None = None,
        quit_error: Exception | None = None,
        fail_create_attempts: int = 0,
    ) -> None:
        self.create_error = create_error
        self.quit_error = quit_error
        self.created_with: list[tuple[str, str, int]] = []
        self.quit_calls: list[object] = []
        self.fail_create_attempts = fail_create_attempts

    def create_driver(self, *, device: DeviceInfo, appium_url: str, settings: Settings, ports: object) -> object:
        self.created_with.append((device.serial, appium_url, ports.system_port))
        if len(self.created_with) <= self.fail_create_attempts:
            raise RuntimeError("transient driver failure")
        if self.create_error is not None:
            raise self.create_error
        return {"session_for": device.serial, "appium_url": appium_url}

    def quit_driver(self, driver: object) -> None:
        self.quit_calls.append(driver)
        if self.quit_error is not None:
            raise self.quit_error


class FakeScript(BaseScript):
    def __init__(self, run_error: Exception | None = None) -> None:
        self.run_error = run_error
        self.run_calls: list[tuple[object, ScriptContext]] = []

    def run(self, driver: object, context: ScriptContext) -> None:
        self.run_calls.append((driver, context))
        if self.run_error is not None:
            raise self.run_error


class WorkerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = Settings()
        self.settings.framework.retry_attempts = 2
        self.settings.framework.retry_delay_seconds = 0
        self.device = DeviceInfo(serial="emulator-5554", status="device")

    def test_run_worker_success_flow(self) -> None:
        appium_manager = FakeAppiumManager()
        driver_factory = FakeDriverFactory()
        script = FakeScript()
        dependencies = WorkerDependencies(
            appium_manager=appium_manager,
            driver_factory=driver_factory,
            script=script,
        )

        result = run_worker(
            device=self.device,
            worker_index=0,
            settings=self.settings,
            dependencies=dependencies,
        )

        self.assertTrue(result.success)
        self.assertEqual(result.phase, WorkerPhase.SUCCESS)
        self.assertEqual(appium_manager.start_calls, [("emulator-5554", 4723)])
        self.assertEqual(appium_manager.stop_calls, ["emulator-5554"])
        self.assertEqual(len(driver_factory.quit_calls), 1)
        self.assertEqual(len(script.run_calls), 1)
        run_context = script.run_calls[0][1]
        self.assertEqual(run_context.device.serial, "emulator-5554")
        self.assertIsInstance(run_context.logger, Logger)

    def test_run_worker_returns_failure_when_script_fails(self) -> None:
        appium_manager = FakeAppiumManager()
        driver_factory = FakeDriverFactory()
        script = FakeScript(run_error=RuntimeError("script exploded"))
        dependencies = WorkerDependencies(
            appium_manager=appium_manager,
            driver_factory=driver_factory,
            script=script,
        )

        result = run_worker(
            device=self.device,
            worker_index=1,
            settings=self.settings,
            dependencies=dependencies,
        )

        self.assertFalse(result.success)
        self.assertEqual(result.phase, WorkerPhase.SCRIPT_RUN)
        self.assertIn("RuntimeError: script exploded", result.message)
        self.assertEqual(appium_manager.stop_calls, ["emulator-5554"])
        self.assertEqual(len(driver_factory.quit_calls), 1)

    def test_run_worker_returns_failure_when_appium_start_fails(self) -> None:
        appium_manager = FakeAppiumManager(start_error=RuntimeError("appium down"))
        driver_factory = FakeDriverFactory()
        script = FakeScript()
        dependencies = WorkerDependencies(
            appium_manager=appium_manager,
            driver_factory=driver_factory,
            script=script,
        )

        result = run_worker(
            device=self.device,
            worker_index=0,
            settings=self.settings,
            dependencies=dependencies,
        )

        self.assertFalse(result.success)
        self.assertEqual(result.phase, WorkerPhase.APPIUM_START)
        self.assertIn("RuntimeError: appium down", result.message)
        self.assertEqual(driver_factory.quit_calls, [])
        self.assertEqual(appium_manager.stop_calls, [])
        self.assertEqual(result.attempts, 3)

    def test_run_worker_reports_cleanup_failure(self) -> None:
        appium_manager = FakeAppiumManager()
        driver_factory = FakeDriverFactory(quit_error=RuntimeError("quit failed"))
        script = FakeScript()
        dependencies = WorkerDependencies(
            appium_manager=appium_manager,
            driver_factory=driver_factory,
            script=script,
        )

        result = run_worker(
            device=self.device,
            worker_index=0,
            settings=self.settings,
            dependencies=dependencies,
        )

        self.assertFalse(result.success)
        self.assertEqual(result.phase, WorkerPhase.CLEANUP)
        self.assertIn("Cleanup failed", result.message)
        self.assertIn("driver cleanup failed: quit failed", result.message)
        self.assertEqual(appium_manager.stop_calls, ["emulator-5554"])

    def test_run_worker_retries_appium_start_and_succeeds(self) -> None:
        appium_manager = FakeAppiumManager(fail_start_attempts=1)
        driver_factory = FakeDriverFactory()
        script = FakeScript()
        dependencies = WorkerDependencies(
            appium_manager=appium_manager,
            driver_factory=driver_factory,
            script=script,
        )

        result = run_worker(
            device=self.device,
            worker_index=0,
            settings=self.settings,
            dependencies=dependencies,
        )

        self.assertTrue(result.success)
        self.assertEqual(len(appium_manager.start_calls), 2)

    def test_run_worker_retries_driver_creation_and_succeeds(self) -> None:
        appium_manager = FakeAppiumManager()
        driver_factory = FakeDriverFactory(fail_create_attempts=1)
        script = FakeScript()
        dependencies = WorkerDependencies(
            appium_manager=appium_manager,
            driver_factory=driver_factory,
            script=script,
        )

        result = run_worker(
            device=self.device,
            worker_index=0,
            settings=self.settings,
            dependencies=dependencies,
        )

        self.assertTrue(result.success)
        self.assertEqual(len(driver_factory.created_with), 2)


if __name__ == "__main__":
    unittest.main()
