from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from seallog.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CliTests(unittest.TestCase):
    def test_presets_lists_desks(self) -> None:
        self.assertEqual(main(["presets"]), 0)

    def test_check_json_round_trip(self) -> None:
        example = EXAMPLES / "inbound-ok.json"
        code = main(["check", str(example), "--json"])
        self.assertEqual(code, 0)

    def test_mismatch_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["check", str(EXAMPLES / "mismatch.json")]), 2)

    def test_tamper_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["check", str(EXAMPLES / "tamper.json")]), 2)

    def test_ctpat_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["check", str(EXAMPLES / "ctpat-ok.json")]), 0)

    def test_outbound_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["check", str(EXAMPLES / "outbound-ok.json")]), 0)

    def test_bad_file_is_exit_one(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({}, handle)
            path = handle.name
        self.assertEqual(main(["check", path]), 1)
