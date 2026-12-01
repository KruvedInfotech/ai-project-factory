from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gatepass.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CliTests(unittest.TestCase):
    def test_presets_lists_yards(self) -> None:
        self.assertEqual(main(["presets"]), 0)

    def test_checkin_json_round_trip(self) -> None:
        example = EXAMPLES / "on-time-live.json"
        code = main(["checkin", str(example), "--json"])
        self.assertEqual(code, 0)

    def test_hold_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["checkin", str(EXAMPLES / "early-hold.json")]), 2)

    def test_reject_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["checkin", str(EXAMPLES / "late-reject.json")]), 2)

    def test_bad_file_is_exit_one(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({}, handle)
            path = handle.name
        self.assertEqual(main(["checkin", path]), 1)
