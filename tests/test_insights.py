"""Tests for run history insights."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from core.insights import build_insights


class InsightsTests(unittest.TestCase):
    def test_build_insights_empty(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "run_history.jsonl"
            out = build_insights(path, limit_runs=10)
            self.assertEqual(out["run_count"], 0)
            self.assertIsNone(out["device_success_rate"])

    def test_build_insights_aggregates(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "run_history.jsonl"
            line1 = json.dumps(
                {
                    "ts": 100.0,
                    "script_name": "google_search",
                    "exit_code": 0,
                    "results": [
                        {"device_serial": "A", "success": True, "phase": "success"},
                        {"device_serial": "B", "success": False, "phase": "script_run"},
                    ],
                },
                ensure_ascii=False,
            )
            path.write_text(line1 + "\n", encoding="utf-8")
            out = build_insights(path, limit_runs=10)
            self.assertEqual(out["run_count"], 1)
            self.assertEqual(out["device_success_rate"], 0.5)
            self.assertIn("success", out["phase_counts"])


if __name__ == "__main__":
    unittest.main()
