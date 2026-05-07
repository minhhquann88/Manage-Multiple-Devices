"""Tests for preflight health checks."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import config.user_settings as user_settings_mod

from config.settings import Settings
from core.health import run_health_checks, safe_autofix


class HealthTests(unittest.TestCase):
    def test_safe_autofix_creates_log_dir(self) -> None:
        with TemporaryDirectory() as tmp:
            settings = Settings()
            settings.framework.log_dir = Path(tmp) / "nested" / "logs"
            actions = safe_autofix(settings, remove_pause_if_idle=False, run_in_progress=False)
            self.assertTrue(any("log" in a.lower() for a in actions))
            self.assertTrue(settings.framework.log_dir.exists())

    def test_run_health_checks_pause_flag_idle(self) -> None:
        with TemporaryDirectory() as tmp:
            settings = Settings()
            settings.framework.log_dir = Path(tmp)
            pause = Path(tmp) / ".pause_run"
            pause.write_text("1", encoding="utf-8")
            checks = run_health_checks(settings, run_in_progress=False)
            ids = [c.id for c in checks]
            self.assertIn("pause_flag", ids)
            pause_check = next(c for c in checks if c.id == "pause_flag")
            self.assertFalse(pause_check.ok)

    def test_safe_autofix_removes_pause_when_requested(self) -> None:
        with TemporaryDirectory() as tmp:
            settings = Settings()
            settings.framework.log_dir = Path(tmp)
            pause = Path(tmp) / ".pause_run"
            pause.write_text("1", encoding="utf-8")
            actions = safe_autofix(settings, remove_pause_if_idle=True, run_in_progress=False)
            self.assertFalse(pause.exists())
            self.assertTrue(any("pause" in a.lower() or ".pause" in a for a in actions))

    def test_safe_autofix_repairs_corrupt_user_settings(self) -> None:
        with TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "user_settings.json"
            cfg.write_text("{not json", encoding="utf-8")
            settings = Settings()
            settings.framework.log_dir = Path(tmp)
            with patch.object(user_settings_mod, "USER_SETTINGS_PATH", cfg):
                actions = safe_autofix(settings, remove_pause_if_idle=False, run_in_progress=False)
                self.assertTrue(any("user_settings" in a or "backup" in a.lower() or "hỏng" in a for a in actions))
                self.assertTrue(cfg.exists())
                data = json.loads(cfg.read_text(encoding="utf-8"))
                self.assertEqual(data, {})


if __name__ == "__main__":
    unittest.main()
