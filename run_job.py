"""Subprocess entrypoint for orchestration runs (e.g. dashboard or CI).

Runs :class:`core.orchestrator.Orchestrator` in a fresh Python interpreter so
multiprocessing uses the correct main module on Windows.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
from collections.abc import Sequence
from pathlib import Path

from config.user_settings import load_settings
from core.orchestrator import Orchestrator


def _parse_cli_serials(raw: Sequence[str] | None) -> frozenset[str] | None:
    if raw is None:
        return None
    values = [part.strip() for part in raw if part.strip()]
    if not values:
        return frozenset()
    return frozenset(values)


def _serial_filter_from_request(device_serials: object | None) -> frozenset[str] | None:
    """``None`` = all devices; empty list = run nothing; non-empty list = subset."""
    if device_serials is None:
        return None
    if isinstance(device_serials, list):
        if len(device_serials) == 0:
            return frozenset()
        return frozenset(str(x).strip() for x in device_serials if str(x).strip())
    print("device_serials must be null or an array", file=sys.stderr)
    raise SystemExit(2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run multi-device orchestration once.")
    parser.add_argument(
        "--output-json",
        required=True,
        help="Path to write JSON results payload.",
    )
    parser.add_argument(
        "--request-json",
        default=None,
        help="Full run request (script_name, google_search_text, device_serials). Overrides other flags.",
    )
    parser.add_argument("--script", default=None, help="Override framework.script_name.")
    parser.add_argument(
        "--google-search-text",
        default=None,
        help="Override framework.google_search_text (may be empty string).",
    )
    parser.add_argument(
        "--device-serial",
        action="append",
        dest="device_serials",
        default=None,
        help="Restrict run to this serial (repeat flag for multiple).",
    )
    args = parser.parse_args()

    settings = load_settings()

    if args.request_json:
        req_path = Path(args.request_json)
        req = json.loads(req_path.read_text(encoding="utf-8"))
        sn = req.get("script_name")
        if sn is not None:
            settings.framework.script_name = str(sn)
        if "google_search_text" in req:
            settings.framework.google_search_text = str(req["google_search_text"])
        serials = _serial_filter_from_request(req.get("device_serials", None))
    else:
        if args.script:
            settings.framework.script_name = args.script
        if args.google_search_text is not None:
            settings.framework.google_search_text = args.google_search_text
        serials = _parse_cli_serials(args.device_serials)

    orchestrator = Orchestrator(settings=settings)
    results = orchestrator.run(device_serials=serials)

    payload = {
        "results": [
            {
                "device_serial": r.device_serial,
                "success": r.success,
                "message": r.message,
                "phase": r.phase.value,
                "attempts": r.attempts,
            }
            for r in results
        ]
    }
    out_path = Path(args.output_json)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


if __name__ == "__main__":
    mp.freeze_support()
    main()
