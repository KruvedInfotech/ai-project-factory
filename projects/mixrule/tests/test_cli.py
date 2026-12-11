from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mixrule.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CliTests(unittest.TestCase):
    def test_presets_lists_desks(self) -> None:
        self.assertEqual(main(["presets"]), 0)

    def test_plan_json_round_trip(self) -> None:
        example = EXAMPLES / "plain-to-sesame.json"
        code = main(["plan", str(example), "--json"])
        self.assertEqual(code, 0)

    def test_plain_to_sesame_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "plain-to-sesame.json")]), 0)

    def test_kit_pack_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "kit-pack-ok.json")]), 0)

    def test_sesame_to_plain_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "sesame-to-plain.json")]), 2)

    def test_bakery_messy_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "bakery-messy.json")]), 2)

    def test_dairy_oat_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "dairy-oat.json")]), 2)

    def test_bad_file_is_exit_one(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({}, handle)
            path = handle.name
        self.assertEqual(main(["plan", path]), 1)
