"""Port allocation helpers for parallel device workers."""

from __future__ import annotations

from core.models import PortBundle


def allocate_port_bundle(index: int, appium_start: int, system_start: int, chromedriver_start: int) -> PortBundle:
    """Return a deterministic port bundle for a worker index."""
    return PortBundle(
        appium_port=appium_start + index,
        system_port=system_start + index,
        chromedriver_port=chromedriver_start + index,
    )
