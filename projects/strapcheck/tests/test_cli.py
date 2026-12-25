from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from strapcheck.cli import main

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

    def test_lumber_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "lumber-ok.json")]), 0)

    def test_brick_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "brick-ok.json")]), 0)

    def test_coil_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "coil-ok.json")]), 0)

    def test_hand_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "hand-ok.json")]), 0)

    def test_compensate_narrow_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "compensate-narrow.json")]), 0)

    def test_pp_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "pp-ok.json")]), 0)

    def test_narrow_strap_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "narrow-strap.json")]), 2)

    def test_export_narrow_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "export-narrow.json")]), 2)

    def test_pp_on_steel_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "pp-on-steel.json")]), 2)

    def test_cut_straps_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "cut-straps.json")]), 2)

    def test_overheight_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "overheight.json")]), 2)

    def test_broken_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "broken-restrap.json")]), 2)

    def test_short_vertical_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "short-vertical.json")]), 2)

    def test_missing_edges_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "missing-edges.json")]), 2)

    def test_missing_girth_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "missing-girth.json")]), 2)

    def test_buckle_export_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "buckle-export.json")]), 2)

    def test_hand_export_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "hand-export.json")]), 2)

    def test_brick_crush_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "brick-crush.json")]), 2)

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
        self.assertEqual(main(["plan", "/tmp/strapcheck-missing-ticket.json"]), 1)
