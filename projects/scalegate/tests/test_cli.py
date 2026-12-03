from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from scalegate.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CliTests(unittest.TestCase):
    def test_presets_lists_stations(self) -> None:
        self.assertEqual(main(["presets"]), 0)

    def test_weigh_json_round_trip(self) -> None:
        example = EXAMPLES / "in-tol.json"
        code = main(["weigh", str(example), "--json"])
        self.assertEqual(code, 0)

    def test_hold_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["weigh", str(EXAMPLES / "qa-hold.json")]), 2)

    def test_reject_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["weigh", str(EXAMPLES / "under-label.json")]), 2)

    def test_lot_short_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["weigh", str(EXAMPLES / "lot-short.json")]), 2)

    def test_bad_file_is_exit_one(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({}, handle)
            path = handle.name
        self.assertEqual(main(["weigh", path]), 1)
