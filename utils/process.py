"""Subprocess lifecycle helpers."""

from __future__ import annotations

import subprocess


def stop_process(process: subprocess.Popen[object] | subprocess.Popen[str], timeout_seconds: int = 5) -> None:
    """Terminate a subprocess and force kill it if it does not exit in time."""
    if process.poll() is not None:
        return

    process.terminate()
    try:
        process.wait(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=timeout_seconds)
