from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from asngap.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CliTests(unittest.TestCase):
    def test_presets_lists_docks(self) -> None:
        self.assertEqual(main(["presets"]), 0)

    def test_plan_json_round_trip(self) -> None:
        example = EXAMPLES / "grocery-clear.json"
        code = main(["plan", str(example), "--json"])
        self.assertEqual(code, 0)

    def test_grocery_clear_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "grocery-clear.json")]), 0)

    def test_produce_shrink_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "produce-shrink.json")]), 0)

    def test_case_pack_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "case-pack.json")]), 0)

    def test_grocery_short_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "grocery-short.json")]), 2)

    def test_grocery_over_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "grocery-over.json")]), 2)

    def test_blind_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "blind-sku.json")]), 2)

    def test_missing_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "missing-sku.json")]), 2)

    def test_damage_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "damage-hold.json")]), 2)

    def test_late_count_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "late-count.json")]), 2)

    def test_seal_hold_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "seal-hold.json")]), 2)

    def test_mixed_dock_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "mixed-dock.json")]), 2)

    def test_bad_file_is_exit_one(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({}, handle)
            path = handle.name
        self.assertEqual(main(["plan", path]), 1)
