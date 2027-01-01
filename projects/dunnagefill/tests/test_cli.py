from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dunnagefill.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CliTests(unittest.TestCase):
    def test_presets_lists_lanes(self) -> None:
        self.assertEqual(main(["presets"]), 0)

    def test_plan_json_round_trip(self) -> None:
        example = EXAMPLES / "parcel-ok.json"
        code = main(["plan", str(example), "--json"])
        self.assertEqual(code, 0)

    def test_parcel_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "parcel-ok.json")]), 0)

    def test_grocery_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "grocery-ok.json")]), 0)

    def test_export_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "export-ok.json")]), 0)

    def test_trailer_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "trailer-ok.json")]), 0)

    def test_ocean_ok_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "ocean-ok.json")]), 0)

    def test_tight_skip_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "tight-skip.json")]), 0)

    def test_filled_closed_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "filled-closed.json")]), 0)

    def test_restow_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "restow-empty.json")]), 2)

    def test_peanuts_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "peanuts-ban.json")]), 2)

    def test_foam_food_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "foam-food.json")]), 2)

    def test_kraft_wet_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "kraft-wet.json")]), 2)

    def test_bag_too_wide_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "bag-too-wide.json")]), 2)

    def test_bag_on_parcel_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "bag-on-parcel.json")]), 2)

    def test_blocking_ispm_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "blocking-no-ispm.json")]), 2)

    def test_steel_kraft_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "steel-kraft.json")]), 2)

    def test_vip_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "vip-peanuts.json")]), 2)

    def test_hot_sku_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "hot-sku.json")]), 2)

    def test_hazmat_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "hazmat-void.json")]), 2)

    def test_glass_pillow_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "glass-pillow.json")]), 2)

    def test_electronics_foam_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "electronics-foam.json")]), 2)

    def test_liquid_pillow_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "liquid-pillow.json")]), 2)

    def test_short_fill_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "short-fill.json")]), 2)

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
        self.assertEqual(main(["plan", "/tmp/dunnagefill-missing-ticket.json"]), 1)
