"""Base contract for reusable automation scripts."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

from config.settings import Settings
from core.models import DeviceInfo


@dataclass(slots=True)
class ScriptContext:
    """Runtime context injected into every automation script."""

    device: DeviceInfo
    settings: Settings
    logger: logging.Logger


class BaseScript(ABC):
    """Define the contract every automation script must follow."""

    @abstractmethod
    def run(self, driver: object, context: ScriptContext) -> None:
        """Execute the automation flow for one device."""
