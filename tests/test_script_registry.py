"""Tests for script registry resolution."""

from __future__ import annotations

import unittest
from pathlib import Path

from scripts.registry import get_script, list_available_scripts


class ScriptRegistryTests(unittest.TestCase):
    def test_get_script_returns_google_search_script(self) -> None:
        script = get_script("google_search", Path("user_scripts"))
        self.assertEqual(type(script).__name__, "GoogleSearchScript")

    def test_get_script_returns_sample_script(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unknown script"):
            get_script("sample_test", Path("user_scripts"))

    def test_get_script_rejects_unknown_script(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unknown script"):
            get_script("missing", Path("user_scripts"))

    def test_list_available_scripts_returns_runtime_scripts(self) -> None:
        scripts = list_available_scripts(Path("user_scripts"))
        self.assertIn("google_search", scripts)
        self.assertIn("tiktok_like", scripts)


if __name__ == "__main__":
    unittest.main()
