from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from wrapaudit.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CliTests(unittest.TestCase):
    def test_presets_lists_lanes(self) -> None:
        self.assertEqual(main(["presets"]), 0)

    def test_plan_json_round_trip(self) -> None:
        example = EXAMPLES / "dry-ok.json"
        code = main(["plan", str(example), "--json"])
        self.assertEqual(code, 0)

    def test_dry_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "dry-ok.json")]), 0)

    def test_export_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "export-ok.json")]), 0)

    def test_cold_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "cold-ok.json")]), 0)

    def test_display_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "display-ok.json")]), 0)

    def test_bag_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "bag-ok.json")]), 0)

    def test_hand_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "hand-ok.json")]), 0)

    def test_compensate_thin_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "compensate-thin.json")]), 0)

    def test_thin_film_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "thin-film.json")]), 2)

    def test_export_thin_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "export-thin.json")]), 2)

    def test_puncture_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "puncture.json")]), 2)

    def test_overheight_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "overheight.json")]), 2)

    def test_tears_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "tears-rewrap.json")]), 2)

    def test_short_wraps_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "short-wraps.json")]), 2)

    def test_missing_lock_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "missing-lock.json")]), 2)

    def test_missing_sheet_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "missing-sheet.json")]), 2)

    def test_missing_boards_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "missing-boards.json")]), 2)

    def test_hand_export_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "hand-export.json")]), 2)

    def test_display_crush_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "display-crush.json")]), 2)

    def test_vip_escalate_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "vip-escalate.json")]), 2)

    def test_hot_sku_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "hot-sku.json")]), 2)

    def test_slot_block_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "slot-block.json")]), 2)

    def test_mixed_lane_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "mixed-lane.json")]), 2)

    def test_bad_file_is_exit_one(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({}, handle)
            path = handle.name
        self.assertEqual(main(["plan", path]), 1)

    def test_missing_file_is_exit_one(self) -> None:
        self.assertEqual(main(["plan", "/tmp/wrapaudit-missing-ticket.json"]), 1)
