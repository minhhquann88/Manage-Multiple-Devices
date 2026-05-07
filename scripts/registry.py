"""Dynamic script discovery and loading for runtime scripts."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from scripts.base_script import BaseScript


def list_available_scripts(script_directory: str | Path) -> list[str]:
    """Return all available runtime script names from the configured directory."""
    script_dir = _resolve_script_directory(script_directory)
    names: list[str] = []
    for path in sorted(script_dir.glob("*.py")):
        if path.name.startswith("_"):
            continue
        names.append(path.stem)
    return names


def get_script(script_name: str, script_directory: str | Path) -> BaseScript:
    """Load and instantiate a runtime script by filename."""
    script_dir = _resolve_script_directory(script_directory)
    script_path = script_dir / f"{script_name}.py"
    if not script_path.exists():
        available = ", ".join(list_available_scripts(script_dir))
        raise ValueError(f"Unknown script '{script_name}'. Available scripts: {available}")

    module_name = f"user_script_{script_name}"
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load script module from {script_path}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    script_classes = [
        value
        for value in vars(module).values()
        if isinstance(value, type) and issubclass(value, BaseScript) and value is not BaseScript
    ]
    if not script_classes:
        raise TypeError(f"Script file {script_path.name} does not expose a BaseScript implementation.")
    if len(script_classes) > 1:
        raise TypeError(f"Script file {script_path.name} exposes multiple BaseScript implementations.")

    return script_classes[0]()


def _resolve_script_directory(script_directory: str | Path) -> Path:
    script_dir = Path(script_directory)
    if not script_dir.is_absolute():
        script_dir = Path(__file__).resolve().parents[1] / script_dir
    if not script_dir.exists():
        raise FileNotFoundError(f"Script directory not found: {script_dir}")
    return script_dir
