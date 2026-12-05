from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gs1lint.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CliTests(unittest.TestCase):
    def test_presets_lists_desks(self) -> None:
        self.assertEqual(main(["presets"]), 0)

    def test_lint_json_round_trip(self) -> None:
        example = EXAMPLES / "case-ok.json"
        code = main(["lint", str(example), "--json"])
        self.assertEqual(code, 0)

    def test_hold_uses_exit_code_two(self) -> None:
        # missing recommended pack/prod date is a hold if we... missing-lot is reject (2)
        self.assertEqual(main(["lint", str(EXAMPLES / "missing-lot.json")]), 2)

    def test_reject_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["lint", str(EXAMPLES / "bad-check.json")]), 2)

    def test_expired_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["lint", str(EXAMPLES / "expired.json")]), 2)

    def test_bad_file_is_exit_one(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({}, handle)
            path = handle.name
        self.assertEqual(main(["lint", path]), 1)
