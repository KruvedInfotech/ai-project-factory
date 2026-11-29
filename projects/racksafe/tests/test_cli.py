from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from racksafe.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CliTests(unittest.TestCase):
    def test_presets_lists_beams_and_frames(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["presets"])
        self.assertEqual(code, 0)
        text = buf.getvalue().lower()
        self.assertIn("beam_96_4p5", text)
        self.assertIn("frame_192_42", text)
        self.assertIn("uniformly distributed", text)

    def test_check_json_round_trip(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["check", str(EXAMPLES / "two-wide-ok.json"), "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(buf.getvalue())
        self.assertTrue(payload["all_ok"])
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["frame_used_kg"], 2400)

    def test_fail_uses_exit_code_two(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["check", str(EXAMPLES / "frame-overloaded.json")])
        self.assertEqual(code, 2)
        self.assertIn("FAIL", buf.getvalue())
        self.assertIn("B-04", buf.getvalue())

    def test_bad_json_uses_exit_code_one(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            handle.write("{")
            path = handle.name
        err = io.StringIO()
        with redirect_stderr(err):
            code = main(["check", path])
        self.assertEqual(code, 1)
        self.assertIn("racksafe:", err.getvalue())

    def test_floor_example_still_exits_zero(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["check", str(EXAMPLES / "floor-and-beams.json")])
        self.assertEqual(code, 0)
        self.assertIn("FLOOR", buf.getvalue())
        self.assertIn("slab", buf.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
