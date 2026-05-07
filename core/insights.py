"""Aggregate statistics from ``run_history.jsonl`` for dashboards."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any


def load_run_history_lines(path: Path, *, limit_runs: int) -> list[dict[str, Any]]:
    """Return up to ``limit_runs`` most recent run records (newest first)."""
    if not path.exists():
        return []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    records: list[dict[str, Any]] = []
    for line in reversed(lines):
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
        if len(records) >= limit_runs:
            break
    return records


def build_insights(history_path: Path, *, limit_runs: int = 50) -> dict[str, Any]:
    runs = load_run_history_lines(history_path, limit_runs=limit_runs)
    if not runs:
        return {
            "run_count": 0,
            "device_success_rate": None,
            "phase_counts": {},
            "scripts_usage": {},
            "failed_exit_count": 0,
            "runs_sample": [],
        }

    total_devices = 0
    success_devices = 0
    phase_counter: Counter[str] = Counter()
    script_counter: Counter[str] = Counter()
    failed_exit = 0

    for run in runs:
        sn = str(run.get("script_name") or "")
        if sn:
            script_counter[sn] += 1
        if run.get("exit_code") not in (None, 0):
            failed_exit += 1
        for item in run.get("results") or []:
            if not isinstance(item, dict):
                continue
            total_devices += 1
            if item.get("success"):
                success_devices += 1
            ph = item.get("phase")
            if ph:
                phase_counter[str(ph)] += 1

    rate = (success_devices / total_devices) if total_devices else None

    sample = []
    for run in runs[:15]:
        results = run.get("results") or []
        ok = sum(1 for r in results if isinstance(r, dict) and r.get("success"))
        sample.append(
            {
                "ts": run.get("ts"),
                "script_name": run.get("script_name"),
                "exit_code": run.get("exit_code"),
                "devices": len(results),
                "success_devices": ok,
                "error": (run.get("error") or "")[:120] or None,
            }
        )

    return {
        "run_count": len(runs),
        "device_success_rate": round(rate, 4) if rate is not None else None,
        "phase_counts": dict(phase_counter),
        "scripts_usage": dict(script_counter),
        "failed_exit_count": failed_exit,
        "runs_sample": sample,
    }
