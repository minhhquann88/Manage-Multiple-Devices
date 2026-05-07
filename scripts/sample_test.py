"""Sample script placeholder used to validate the runtime design."""

from __future__ import annotations

from scripts.base_script import BaseScript, ScriptContext


class SampleTestScript(BaseScript):
    """Minimal script used as a runtime integration example."""

    def run(self, driver: object, context: ScriptContext) -> None:
        context.logger.info("Starting sample script for %s", context.device.serial)
        current_package = getattr(driver, "current_package", None)
        page_source = getattr(driver, "page_source", "")
        session_id = getattr(driver, "session_id", None)

        if not current_package:
            raise RuntimeError(f"Driver session for {context.device.serial} did not expose current_package.")

        if not page_source:
            raise RuntimeError(f"Driver session for {context.device.serial} returned an empty page source.")

        if not session_id:
            raise RuntimeError(f"Driver session for {context.device.serial} did not expose session_id.")

        expected_package = context.settings.android_app.app_package
        if expected_package and current_package != expected_package:
            raise RuntimeError(
                f"Driver session for {context.device.serial} is focused on {current_package}, "
                f"expected {expected_package}."
            )

        context.logger.info(
            "Sample script completed for %s session=%s package=%s",
            context.device.serial,
            session_id,
            current_package,
        )
