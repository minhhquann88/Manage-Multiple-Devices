"""Google app automation script for searching a configured query."""

from __future__ import annotations

import time

from appium.webdriver.common.appiumby import AppiumBy

from scripts.base_script import BaseScript, ScriptContext


class GoogleSearchScript(BaseScript):
    """Open Google app, type a query, and submit the search."""

    _DIRECT_INPUT_LOCATORS: tuple[tuple[str, str], ...] = (
        (AppiumBy.ID, "com.google.android.googlequicksearchbox:id/query_text"),
        (AppiumBy.ID, "com.google.android.googlequicksearchbox:id/googleapp_search_box"),
        (AppiumBy.CLASS_NAME, "android.widget.EditText"),
    )
    _ENTRY_POINT_LOCATORS: tuple[tuple[str, str], ...] = (
        (AppiumBy.ID, "com.google.android.googlequicksearchbox:id/googleapp_search_box"),
        (AppiumBy.ID, "com.google.android.googlequicksearchbox:id/googleapp_search_box_text"),
        (
            AppiumBy.ANDROID_UIAUTOMATOR,
            'new UiSelector().resourceIdMatches(".*(googleapp_search_box|search_box|search_plate).*")',
        ),
    )

    def run(self, driver: object, context: ScriptContext) -> None:
        package = context.settings.android_app.app_package
        query = context.settings.framework.google_search_text.strip()
        if not query:
            raise RuntimeError("Framework setting google_search_text must not be empty.")

        context.logger.info("Starting Google search script for %s", context.device.serial)
        self._ensure_target_app(driver, package, context)
        input_element = self._locate_input(driver)
        self._replace_text(input_element, query)
        self._submit_query(driver, input_element)
        context.logger.info(
            "Google search script completed for %s query=%s",
            context.device.serial,
            query,
        )

    def _ensure_target_app(self, driver: object, package: str, context: ScriptContext) -> None:
        current_package = getattr(driver, "current_package", None)
        if current_package == package:
            return

        activate_app = getattr(driver, "activate_app", None)
        if activate_app is None:
            raise RuntimeError(
                f"Driver session for {context.device.serial} is focused on {current_package}, "
                f"and activate_app is unavailable."
            )

        context.logger.info("Activating %s on %s", package, context.device.serial)
        activate_app(package)

        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if getattr(driver, "current_package", None) == package:
                return
            time.sleep(0.5)

        raise RuntimeError(
            f"Driver session for {context.device.serial} did not switch to {package}. "
            f"Current package: {getattr(driver, 'current_package', None)}"
        )

    def _locate_input(self, driver: object) -> object:
        input_element = self._wait_for_first_visible(driver, self._DIRECT_INPUT_LOCATORS, timeout_seconds=5)
        if input_element is not None:
            return input_element

        entry_point = self._wait_for_first_visible(driver, self._ENTRY_POINT_LOCATORS, timeout_seconds=10)
        if entry_point is None:
            raise RuntimeError("Could not find Google search entry point.")

        click = getattr(entry_point, "click", None)
        if callable(click):
            click()

        input_element = self._wait_for_first_visible(driver, self._DIRECT_INPUT_LOCATORS, timeout_seconds=10)
        if input_element is None:
            raise RuntimeError("Could not find an editable Google search input.")

        return input_element

    def _replace_text(self, input_element: object, query: str) -> None:
        clear = getattr(input_element, "clear", None)
        if callable(clear):
            clear()

        send_keys = getattr(input_element, "send_keys", None)
        if send_keys is None:
            raise RuntimeError("Google search input does not support send_keys().")
        send_keys(query)

    def _submit_query(self, driver: object, input_element: object) -> None:
        press_keycode = getattr(driver, "press_keycode", None)
        if callable(press_keycode):
            press_keycode(66)
            return

        send_keys = getattr(input_element, "send_keys", None)
        if send_keys is None:
            raise RuntimeError("Unable to submit Google search query.")
        send_keys("\n")

    def _wait_for_first_visible(
        self,
        driver: object,
        locators: tuple[tuple[str, str], ...],
        timeout_seconds: int,
    ) -> object | None:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            for by, value in locators:
                find_elements = getattr(driver, "find_elements", None)
                if find_elements is None:
                    raise RuntimeError("Driver object does not support find_elements().")

                elements = find_elements(by, value)
                for element in elements:
                    is_displayed = getattr(element, "is_displayed", None)
                    if not callable(is_displayed) or is_displayed():
                        return element
            time.sleep(0.5)

        return None
