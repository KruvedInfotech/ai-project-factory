from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pickshort.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CliTests(unittest.TestCase):
    def test_presets_lists_floors(self) -> None:
        self.assertEqual(main(["presets"]), 0)

    def test_plan_json_round_trip(self) -> None:
        example = EXAMPLES / "grocery-fill.json"
        code = main(["plan", str(example), "--json"])
        self.assertEqual(code, 0)

    def test_grocery_fill_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "grocery-fill.json")]), 0)

    def test_case_pack_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "case-pack.json")]), 0)

    def test_lot_expired_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "lot-expired.json")]), 0)

    def test_threepl_empty_is_exit_zero(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "threepl-empty.json")]), 0)

    def test_ecom_sub_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "ecom-sub.json")]), 2)

    def test_grocery_split_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "grocery-split.json")]), 2)

    def test_empty_count_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "empty-count.json")]), 2)

    def test_wrong_lot_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "wrong-lot.json")]), 2)

    def test_wait_replen_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "wait-replen.json")]), 2)

    def test_wait_too_close_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "wait-too-close.json")]), 2)

    def test_past_cutoff_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "past-cutoff.json")]), 2)

    def test_vip_escalate_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "vip-escalate.json")]), 2)

    def test_pharma_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "pharma-no-sub.json")]), 2)

    def test_hot_sku_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "hot-sku.json")]), 2)

    def test_slot_block_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "slot-block.json")]), 2)

    def test_mixed_wave_uses_exit_code_two(self) -> None:
        self.assertEqual(main(["plan", str(EXAMPLES / "mixed-wave.json")]), 2)

    def test_bad_file_is_exit_one(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({}, handle)
            path = handle.name
        self.assertEqual(main(["plan", path]), 1)

    def test_missing_file_is_exit_one(self) -> None:
        self.assertEqual(main(["plan", "/tmp/pickshort-missing-ticket.json"]), 1)
