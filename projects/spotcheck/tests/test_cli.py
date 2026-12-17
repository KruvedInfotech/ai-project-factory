from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from spotcheck.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CliTests(unittest.TestCase):
    def test_presets_lists_pads(self) -> None:
        self.assertEqual(main(["presets"]), 0)

    def test_plan_json_round_trip(self) -> None:
        example = EXAMPLES / "grocery-clear.json"
        code = main(["plan", str(example), "--json"])
        self.assertEqual(code, 0)

    def test_grocery_clear_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "grocery-clear.json")]), 0)

    def test_chill_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "chill-ok.json")]), 0)

    def test_missing_coa_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "missing-coa.json")]), 2)

    def test_watch_coa_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "watch-coa.json")]), 2)

    def test_late_coa_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "late-coa.json")]), 2)

    def test_critical_fail_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "critical-fail.json")]), 2)

    def test_quarantine_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "defect-quarantine.json")]), 2)

    def test_temp_abuse_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "temp-abuse.json")]), 2)

    def test_perishable_dump_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "perishable-dump.json")]), 2)

    def test_mixed_pad_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "mixed-pad.json")]), 2)

    def test_bad_file_is_exit_one(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({}, handle)
            path = handle.name
        self.assertEqual(main(["plan", path]), 1)
