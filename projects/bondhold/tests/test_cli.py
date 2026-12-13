from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bondhold.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CliTests(unittest.TestCase):
    def test_presets_lists_desks(self) -> None:
        self.assertEqual(main(["presets"]), 0)

    def test_clock_json_round_trip(self) -> None:
        example = EXAMPLES / "still-inside.json"
        code = main(["clock", str(example), "--json"])
        self.assertEqual(code, 0)

    def test_still_inside_is_exit_zero(self) -> None:
        self.assertEqual(main(["clock", str(EXAMPLES / "still-inside.json")]), 0)

    def test_watch_window_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["clock", str(EXAMPLES / "watch-window.json")]), 2)

    def test_exam_hold_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["clock", str(EXAMPLES / "exam-hold.json")]), 2)

    def test_tib_expired_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["clock", str(EXAMPLES / "tib-expired.json")]), 2)

    def test_inbond_due_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["clock", str(EXAMPLES / "inbond-due.json")]), 2)

    def test_mixed_floor_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["clock", str(EXAMPLES / "mixed-floor.json")]), 2)

    def test_bad_file_is_exit_one(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({}, handle)
            path = handle.name
        self.assertEqual(main(["clock", path]), 1)
