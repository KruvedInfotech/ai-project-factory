from __future__ import annotations

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dunnagefill.desk import (
    baggable_gaps,
    classify_job,
    cover_of,
    recommend_material,
    run_plan,
    units_needed,
    void_mm3,
    void_ratio,
)
from dunnagefill.model import Ticket

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def load(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def plan(name: str):
    return run_plan(Ticket.from_dict(load(name)))


class ExampleStampTests(unittest.TestCase):
    def test_parcel_ok(self) -> None:
        result = plan("parcel-ok.json")
        self.assertEqual(result.status, "pass")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.jobs[0].action, "fill")
        self.assertEqual(result.jobs[0].material, "air_pillow")
        self.assertGreaterEqual(result.jobs[0].score, result.jobs[0].required)
        self.assertGreater(result.jobs[0].fill_units, 0)

    def test_grocery_ok(self) -> None:
        result = plan("grocery-ok.json")
        self.assertEqual(result.jobs[0].status, "pass")
        self.assertEqual(result.jobs[0].material, "kraft")
        self.assertTrue(result.all_ok)

    def test_export_ok(self) -> None:
        result = plan("export-ok.json")
        self.assertEqual(result.jobs[0].status, "pass")
        self.assertEqual(result.jobs[0].material, "honeycomb")
        self.assertTrue(result.all_ok)

    def test_trailer_ok(self) -> None:
        result = plan("trailer-ok.json")
        self.assertEqual(result.jobs[0].status, "pass")
        self.assertEqual(result.jobs[0].material, "dunnage_bag")
        self.assertGreaterEqual(result.jobs[0].fill_units, 2)
        self.assertTrue(result.all_ok)

    def test_ocean_ok(self) -> None:
        result = plan("ocean-ok.json")
        self.assertEqual(result.jobs[0].status, "pass")
        self.assertEqual(result.jobs[0].material, "dunnage_bag")
        self.assertTrue(result.all_ok)

    def test_tight_skip(self) -> None:
        result = plan("tight-skip.json")
        self.assertEqual(result.jobs[0].status, "pass")
        self.assertEqual(result.jobs[0].action, "skip")
        self.assertEqual(result.jobs[0].fill_units, 0)
        self.assertTrue(result.all_ok)

    def test_restow_empty(self) -> None:
        result = plan("restow-empty.json")
        self.assertEqual(result.status, "hold")
        self.assertEqual(result.jobs[0].action, "restow")
        self.assertIn("void", result.jobs[0].missing)
        self.assertFalse(result.all_ok)

    def test_peanuts_reject(self) -> None:
        result = plan("peanuts-ban.json")
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.jobs[0].action, "quarantine")
        self.assertFalse(result.all_ok)

    def test_foam_on_food_switches(self) -> None:
        result = plan("foam-food.json")
        self.assertEqual(result.jobs[0].status, "hold")
        self.assertEqual(result.jobs[0].action, "switch_fill")
        self.assertIn("material", result.jobs[0].missing)

    def test_kraft_wet_wraps_first(self) -> None:
        result = plan("kraft-wet.json")
        self.assertEqual(result.jobs[0].status, "hold")
        self.assertEqual(result.jobs[0].action, "wrap_first")
        self.assertIn("moisture", result.jobs[0].missing)

    def test_bag_too_wide_rejects(self) -> None:
        result = plan("bag-too-wide.json")
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.jobs[0].action, "quarantine")
        self.assertIn("gap", result.jobs[0].missing)

    def test_bag_on_parcel_rejects(self) -> None:
        result = plan("bag-on-parcel.json")
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.jobs[0].action, "quarantine")
        self.assertIn("material", result.jobs[0].missing)

    def test_blocking_needs_ispm(self) -> None:
        result = plan("blocking-no-ispm.json")
        self.assertEqual(result.jobs[0].status, "hold")
        self.assertEqual(result.jobs[0].action, "add_ispm")
        self.assertIn("ispm15", result.jobs[0].missing)

    def test_steel_kraft_rejects(self) -> None:
        result = plan("steel-kraft.json")
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.jobs[0].action, "quarantine")
        self.assertIn("material", result.jobs[0].missing)

    def test_vip_peanuts_escalate(self) -> None:
        result = plan("vip-peanuts.json")
        self.assertEqual(result.jobs[0].status, "escalate")
        self.assertEqual(result.jobs[0].action, "supervisor")

    def test_hot_sku_escalates(self) -> None:
        result = plan("hot-sku.json")
        self.assertEqual(result.jobs[0].status, "escalate")
        self.assertEqual(result.jobs[0].action, "supervisor")
        self.assertTrue(result.jobs[0].hot_sku)

    def test_hazmat_pillow_escalates(self) -> None:
        result = plan("hazmat-void.json")
        self.assertEqual(result.jobs[0].status, "escalate")
        self.assertEqual(result.jobs[0].action, "supervisor")

    def test_glass_pillow_switches(self) -> None:
        result = plan("glass-pillow.json")
        self.assertEqual(result.jobs[0].status, "hold")
        self.assertEqual(result.jobs[0].action, "switch_fill")

    def test_electronics_foam_switches(self) -> None:
        result = plan("electronics-foam.json")
        self.assertEqual(result.jobs[0].status, "hold")
        self.assertEqual(result.jobs[0].action, "switch_fill")

    def test_liquid_pillow_switches(self) -> None:
        result = plan("liquid-pillow.json")
        self.assertEqual(result.jobs[0].status, "hold")
        self.assertEqual(result.jobs[0].action, "switch_fill")

    def test_short_fill_refills(self) -> None:
        result = plan("short-fill.json")
        self.assertEqual(result.status, "refill")
        self.assertEqual(result.jobs[0].action, "add_fill")
        self.assertLess(result.jobs[0].fill_units, result.jobs[0].needed)
        self.assertEqual(result.refills, ["CTN-10"])

    def test_filled_closed_lane(self) -> None:
        result = plan("filled-closed.json")
        self.assertEqual(result.status, "filled")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.jobs[0].action, "done")
        self.assertEqual(result.open_jobs, 0)

    def test_slot_block_does_not_skip(self) -> None:
        result = plan("slot-block.json")
        self.assertEqual(result.jobs[0].job_id, "CTN-EARLY")
        self.assertTrue(result.jobs[0].on_station)
        self.assertEqual(result.jobs[1].status, "wait")
        self.assertEqual(result.queued, ["CTN-LATE"])
        self.assertFalse(result.all_ok)

    def test_mixed_lane_board(self) -> None:
        result = plan("mixed-lane.json")
        by_id = {job.job_id: job for job in result.jobs}
        self.assertEqual(by_id["P-PASS"].status, "pass")
        self.assertEqual(by_id["P-PASS"].action, "skip")
        self.assertEqual(by_id["P-HOLD"].status, "hold")
        self.assertEqual(by_id["P-REFILL"].status, "refill")
        self.assertEqual(by_id["P-WAIT"].status, "wait")
        self.assertEqual(by_id["P-REJECT"].status, "reject")
        self.assertEqual(by_id["P-ESC"].status, "escalate")
        self.assertEqual(set(result.station_order), {"P-HOLD", "P-REFILL"})
        self.assertEqual(result.holds, ["P-HOLD"])
        self.assertEqual(result.refills, ["P-REFILL"])
        self.assertEqual(result.queued, ["P-WAIT"])
        self.assertEqual(result.rejects, ["P-REJECT"])
        self.assertEqual(result.escalations, ["P-ESC"])


class VoidMathTests(unittest.TestCase):
    def test_parcel_void_and_pillows(self) -> None:
        ticket = Ticket.from_dict(load("parcel-ok.json"))
        job = ticket.jobs[0]
        void = void_mm3(job)
        self.assertEqual(void, 400 * 300 * 250 - 360 * 270 * 210)
        self.assertGreater(void_ratio(job), 0.08)
        self.assertLess(void_ratio(job), 0.45)
        needed = units_needed("air_pillow", job, ticket.desk)
        self.assertEqual(needed, 12)
        self.assertGreaterEqual(cover_of("air_pillow", needed, job, ticket.desk), 0.85)

    def test_trailer_bags_from_side_and_end(self) -> None:
        ticket = Ticket.from_dict(load("trailer-ok.json"))
        job = ticket.jobs[0]
        gaps = baggable_gaps(job, ticket.desk)
        self.assertEqual({gap.axis for gap in gaps}, {"end", "side"})
        self.assertEqual(units_needed("dunnage_bag", job, ticket.desk), 2)

    def test_recommend_kraft_on_food_lane(self) -> None:
        ticket = Ticket.from_dict(load("grocery-ok.json"))
        job = ticket.jobs[0]
        self.assertEqual(recommend_material(job, ticket.desk, void_ratio(job)), "kraft")

    def test_duplicate_job_id_is_error(self) -> None:
        payload = load("parcel-ok.json")
        payload["jobs"].append(deepcopy(payload["jobs"][0]))
        with self.assertRaises(ValueError):
            Ticket.from_dict(payload)

    def test_cargo_bigger_than_box_is_error(self) -> None:
        payload = load("parcel-ok.json")
        payload["jobs"][0]["cargo_l_mm"] = 9000
        with self.assertRaises(ValueError):
            Ticket.from_dict(payload)

    def test_classify_closed_rejected(self) -> None:
        payload = load("parcel-ok.json")
        payload["jobs"][0]["disposition"] = "rejected"
        payload["jobs"][0]["closed_at"] = "2027-01-01T09:40"
        ticket = Ticket.from_dict(payload)
        status, action, *_ = classify_job(ticket.jobs[0], ticket.desk)
        self.assertEqual(status, "rejected")
        self.assertEqual(action, "done")


if __name__ == "__main__":
    unittest.main()
