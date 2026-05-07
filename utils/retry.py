"""Retry utilities for transient automation failures."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def retry_call(
    operation: Callable[[], T],
    *,
    retry_attempts: int,
    delay_seconds: float,
    on_retry: Callable[[int, int, Exception], None] | None = None,
) -> tuple[T, int]:
    """Run an operation with retry support and return `(result, attempts_used)`."""
    total_attempts = retry_attempts + 1

    for attempt in range(1, total_attempts + 1):
        try:
            return operation(), attempt
        except Exception as exc:  # noqa: BLE001
            if attempt == total_attempts:
                raise
            if on_retry is not None:
                on_retry(attempt, total_attempts, exc)
            time.sleep(delay_seconds)

    raise RuntimeError("retry_call exhausted unexpectedly.")
