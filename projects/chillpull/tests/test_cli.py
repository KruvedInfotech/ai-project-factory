from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from chillpull.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CliTests(unittest.TestCase):
    def test_presets_lists_cells(self) -> None:
        self.assertEqual(main(["presets"]), 0)

    def test_plan_json_round_trip(self) -> None:
        example = EXAMPLES / "poultry-carton.json"
        code = main(["plan", str(example), "--json"])
        self.assertEqual(code, 0)

    def test_poultry_carton_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "poultry-carton.json")]), 0)

    def test_cook_chill_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "cook-chill-ok.json")]), 0)

    def test_watch_iqf_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "watch-iqf.json")]), 2)

    def test_qa_hold_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "qa-hold.json")]), 2)

    def test_overdue_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "overdue-pull.json")]), 2)

    def test_unsafe_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "cook-chill-unsafe.json")]), 2)

    def test_mixed_cell_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "mixed-cell.json")]), 2)

    def test_bad_file_is_exit_one(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({}, handle)
            path = handle.name
        self.assertEqual(main(["plan", path]), 1)
