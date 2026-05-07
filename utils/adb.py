"""ADB helper functions."""

from __future__ import annotations

import subprocess
from shutil import which


DEFAULT_ADB_TIMEOUT_SECONDS = 15


def resolve_adb_path(adb_path: str = "adb") -> str:
    """Resolve the adb executable path or raise a clear error."""
    resolved = which(adb_path)
    if resolved:
        return resolved

    raise FileNotFoundError(
        f'Cannot resolve ADB executable "{adb_path}". Install ADB or update the configured adb path.'
    )


def run_adb_command(
    args: list[str],
    adb_path: str = "adb",
    timeout_seconds: int = DEFAULT_ADB_TIMEOUT_SECONDS,
) -> subprocess.CompletedProcess[str]:
    """Run an ADB command and return the completed process."""
    executable = resolve_adb_path(adb_path)

    try:
        return subprocess.run(
            [executable, *args],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        joined_args = " ".join(args)
        raise TimeoutError(f"ADB command timed out after {timeout_seconds}s: {joined_args}") from exc
