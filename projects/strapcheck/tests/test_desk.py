from __future__ import annotations

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from strapcheck.desk import (
    _clock_pallet,
    assign_slots,
    banding_score,
    classify_pallet,
    effective_straps,
    min_vertical_needed,
    need_edges,
    need_girth,
    required_containment,
    run_plan,
    seal_ok,
)
from strapcheck.model import Ticket

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def load(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def plan(name: str):
    return run_plan(Ticket.from_dict(load(name)))


class ExampleStampTests(unittest.TestCase):
    def test_dry_ok(self) -> None:
        result = plan("dry-ok.json")
        self.assertEqual(result.status, "pass")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.pallets[0].action, "ship")
        self.assertGreaterEqual(result.pallets[0].score, result.pallets[0].required)

    def test_export_ok(self) -> None:
        result = plan("export-ok.json")
        self.assertEqual(result.status, "pass")
        self.assertTrue(result.all_ok)
        self.assertTrue(result.pallets[0].edge_protectors)
        self.assertGreaterEqual(result.pallets[0].horizontal, 2)

    def test_lumber_ok(self) -> None:
        result = plan("lumber-ok.json")
        self.assertEqual(result.pallets[0].status, "pass")
        self.assertEqual(result.pallets[0].material, "steel")
        self.assertTrue(result.all_ok)

    def test_brick_ok(self) -> None:
        result = plan("brick-ok.json")
        self.assertEqual(result.pallets[0].status, "pass")
        self.assertTrue(result.all_ok)

    def test_coil_ok(self) -> None:
        result = plan("coil-ok.json")
        self.assertEqual(result.pallets[0].status, "pass")
        self.assertEqual(result.pallets[0].material, "steel")
        self.assertTrue(result.all_ok)

    def test_hand_ok_adds_extra_vertical(self) -> None:
        result = plan("hand-ok.json")
        self.assertEqual(result.pallets[0].status, "pass")
        self.assertEqual(result.pallets[0].method, "hand")
        self.assertTrue(result.all_ok)

    def test_narrow_strap_compensates_on_dry(self) -> None:
        result = plan("compensate-narrow.json")
        self.assertEqual(result.pallets[0].status, "pass")
        self.assertTrue(result.all_ok)
        self.assertTrue(any("under" in note for note in result.pallets[0].notes))

    def test_pp_ok_on_dry(self) -> None:
        result = plan("pp-ok.json")
        self.assertEqual(result.pallets[0].status, "pass")
        self.assertEqual(result.pallets[0].material, "pp")
        self.assertTrue(result.all_ok)

    def test_narrow_strap_rejects(self) -> None:
        result = plan("narrow-strap.json")
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.pallets[0].action, "quarantine")
        self.assertFalse(result.all_ok)

    def test_export_does_not_compensate_narrow(self) -> None:
        result = plan("export-narrow.json")
        self.assertEqual(result.pallets[0].status, "escalate")
        self.assertEqual(result.pallets[0].action, "supervisor")

    def test_pp_on_steel_rejects(self) -> None:
        result = plan("pp-on-steel.json")
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.pallets[0].action, "quarantine")
        self.assertIn("material", result.pallets[0].missing)

    def test_cut_straps_reject(self) -> None:
        result = plan("cut-straps.json")
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.pallets[0].action, "quarantine")

    def test_overheight_rejects(self) -> None:
        result = plan("overheight.json")
        self.assertEqual(result.pallets[0].status, "reject")
        self.assertEqual(result.pallets[0].height_mm, 2000)

    def test_broken_restrap(self) -> None:
        result = plan("broken-restrap.json")
        self.assertEqual(result.status, "restrap")
        self.assertEqual(result.pallets[0].action, "restrap")
        self.assertEqual(result.restraps, ["PAL-BRK"])

    def test_short_vertical_restrap(self) -> None:
        result = plan("short-vertical.json")
        self.assertEqual(result.pallets[0].status, "restrap")
        self.assertEqual(result.pallets[0].vertical, 1)

    def test_export_dest_forces_edges_on_dry_lane(self) -> None:
        result = plan("missing-edges.json")
        self.assertEqual(result.pallets[0].status, "hold")
        self.assertEqual(result.pallets[0].action, "add_edges")
        self.assertIn("edges", result.pallets[0].missing)

    def test_export_dest_forces_girth_on_dry_lane(self) -> None:
        result = plan("missing-girth.json")
        self.assertEqual(result.pallets[0].status, "hold")
        self.assertEqual(result.pallets[0].action, "add_girth")
        self.assertIn("girth", result.pallets[0].missing)

    def test_buckle_on_export_reseals(self) -> None:
        result = plan("buckle-export.json")
        self.assertEqual(result.pallets[0].status, "hold")
        self.assertEqual(result.pallets[0].action, "reseal")
        self.assertIn("seal", result.pallets[0].missing)

    def test_hand_export_goes_to_machine(self) -> None:
        result = plan("hand-export.json")
        self.assertEqual(result.pallets[0].status, "hold")
        self.assertEqual(result.pallets[0].action, "send_machine")

    def test_brick_crush_retensions(self) -> None:
        result = plan("brick-crush.json")
        self.assertEqual(result.pallets[0].status, "hold")
        self.assertEqual(result.pallets[0].action, "retension")

    def test_vip_escalates(self) -> None:
        result = plan("vip-escalate.json")
        self.assertEqual(result.status, "escalate")
        self.assertEqual(result.pallets[0].action, "supervisor")

    def test_hot_sku_escalates(self) -> None:
        result = plan("hot-sku.json")
        self.assertEqual(result.pallets[0].status, "escalate")
        self.assertTrue(result.pallets[0].hot_sku)

    def test_slot_block_does_not_skip(self) -> None:
        result = plan("slot-block.json")
        self.assertEqual(result.station_order, ["PAL-EARLY"])
        self.assertEqual(result.queued, ["PAL-LATE"])
        self.assertEqual(result.reason, "station_wait")
        self.assertEqual(result.slots_used, 2)
        late = next(pallet for pallet in result.pallets if pallet.pallet_id == "PAL-LATE")
        self.assertEqual(late.status, "wait")
        self.assertEqual(late.action, "queue")
        self.assertIn("station", late.missing)

    def test_mixed_lane_board(self) -> None:
        result = plan("mixed-lane.json")
        self.assertEqual(result.passed, 1)
        self.assertEqual(result.holds, ["P-HOLD"])
        self.assertEqual(result.restraps, ["P-RESTRAP"])
        self.assertEqual(result.queued, ["P-WAIT"])
        self.assertEqual(result.rejects, ["P-REJECT"])
        self.assertEqual(result.open_pallets, 5)
        self.assertFalse(result.all_ok)
        closed = next(pallet for pallet in result.pallets if pallet.pallet_id == "P-OUT")
        self.assertEqual(closed.status, "strapped")
        self.assertEqual(set(result.station_order), {"P-HOLD", "P-RESTRAP"})


class ClockAndGateTests(unittest.TestCase):
    def test_prefer_hold_edges_over_restrap(self) -> None:
        payload = load("missing-edges.json")
        payload["pallets"][0]["vertical"] = 1
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].status, "hold")
        self.assertEqual(result.pallets[0].action, "add_edges")

    def test_overflow_does_not_hide_a_reject(self) -> None:
        payload = load("slot-block.json")
        payload["pallets"].append(
            {
                "pallet_id": "PAL-CUT",
                "sku": "OIL-5L",
                "family": "cases",
                "customer": "Metro Grocers",
                "dest": "dc",
                "height_mm": 1440,
                "weight_kg": 500,
                "material": "pet",
                "width_mm": 16,
                "vertical": 2,
                "horizontal": 0,
                "tension_n": 2000,
                "cut": 2,
                "strapped_at": "2026-12-25T09:00",
            }
        )
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.rejects, ["PAL-CUT"])
        self.assertEqual(result.queued, ["PAL-LATE"])
        self.assertEqual(result.status, "reject")

    def test_export_takes_station_before_store(self) -> None:
        payload = load("slot-block.json")
        payload["pallets"][1]["dest"] = "export"
        payload["pallets"][1]["edge_protectors"] = True
        payload["pallets"][1]["horizontal"] = 2
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.station_order, ["PAL-LATE"])
        self.assertEqual(result.queued, ["PAL-EARLY"])

    def test_closed_lane_is_strapped(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["disposition"] = "strapped"
        payload["pallets"][0]["closed_at"] = "2026-12-25T09:40"
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.status, "strapped")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.open_pallets, 0)

    def test_hand_short_of_extra_vertical_restraps(self) -> None:
        payload = load("hand-ok.json")
        payload["pallets"][0]["vertical"] = 2
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].status, "restrap")

    def test_lumber_family_needs_edges_on_dry(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["family"] = "lumber"
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].action, "add_edges")

    def test_coil_family_needs_girth_on_dry(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["family"] = "coil"
        payload["pallets"][0]["edge_protectors"] = True
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].action, "add_girth")

    def test_short_tension_restraps(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["tension_n"] = 500
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].status, "restrap")

    def test_short_girth_on_brick_restraps(self) -> None:
        payload = load("brick-ok.json")
        payload["pallets"][0]["horizontal"] = 0
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].status, "hold")
        self.assertEqual(result.pallets[0].action, "add_girth")

    def test_steel_needs_metal_or_notch(self) -> None:
        payload = load("lumber-ok.json")
        payload["pallets"][0]["seal"] = "friction"
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].status, "hold")
        self.assertEqual(result.pallets[0].action, "reseal")

    def test_priority_cut_escalates(self) -> None:
        payload = load("cut-straps.json")
        payload["pallets"][0]["customer_class"] = "priority"
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].status, "escalate")

    def test_effective_straps_subtracts_broken_and_cut(self) -> None:
        ticket = Ticket.from_dict(load("broken-restrap.json"))
        self.assertEqual(effective_straps(ticket.pallets[0]), 0.0)
        ticket2 = Ticket.from_dict(load("cut-straps.json"))
        self.assertEqual(effective_straps(ticket2.pallets[0]), 0.0)

    def test_hand_needs_extra_vertical(self) -> None:
        ticket = Ticket.from_dict(load("hand-ok.json"))
        self.assertEqual(min_vertical_needed(ticket.pallets[0], ticket.desk), 3)

    def test_need_kit_helpers(self) -> None:
        ticket = Ticket.from_dict(load("dry-ok.json"))
        self.assertFalse(need_edges(ticket.pallets[0], ticket.desk))
        self.assertFalse(need_girth(ticket.pallets[0], ticket.desk))
        ticket2 = Ticket.from_dict(load("missing-edges.json"))
        self.assertTrue(need_edges(ticket2.pallets[0], ticket2.desk))
        ticket3 = Ticket.from_dict(load("missing-girth.json"))
        self.assertTrue(need_girth(ticket3.pallets[0], ticket3.desk))
        ticket4 = Ticket.from_dict(load("buckle-export.json"))
        self.assertFalse(seal_ok(ticket4.pallets[0], ticket4.desk))

    def test_banding_beats_required_on_dry_ok(self) -> None:
        ticket = Ticket.from_dict(load("dry-ok.json"))
        pallet = ticket.pallets[0]
        self.assertGreaterEqual(banding_score(pallet), required_containment(pallet, ticket.desk))

    def test_assign_slots_blocks_later_smaller_job(self) -> None:
        ticket = Ticket.from_dict(load("slot-block.json"))
        draft = [_clock_pallet(pallet, ticket.desk) for pallet in ticket.pallets]
        on_station, waiting = assign_slots(ticket.pallets, draft, 2)
        self.assertEqual(on_station, {"PAL-EARLY"})
        self.assertEqual(waiting, {"PAL-LATE"})

    def test_classify_pass_notes_cover(self) -> None:
        ticket = Ticket.from_dict(load("dry-ok.json"))
        status, hint, missing, notes = classify_pallet(ticket.pallets[0], ticket.desk)
        self.assertEqual(status, "pass")
        self.assertEqual(hint, "ship")
        self.assertEqual(missing, [])
        self.assertTrue(any("covers" in note for note in notes))

    def test_desk_hot_skus_watch_list(self) -> None:
        payload = load("dry-ok.json")
        payload["desk"]["hot_skus"] = ["RICE-10KG"]
        payload["pallets"][0]["cut"] = 1
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].status, "escalate")
        self.assertTrue(result.pallets[0].hot_sku)

    def test_pp_on_dry_without_extra_restraps(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["material"] = "pp"
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].status, "restrap")


class ValidationTests(unittest.TestCase):
    def test_duplicate_pallet_id(self) -> None:
        payload = load("slot-block.json")
        payload["pallets"][1]["pallet_id"] = "PAL-EARLY"
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            Ticket.from_dict(payload)

    def test_missing_preset(self) -> None:
        payload = load("dry-ok.json")
        payload["desk"]["preset"] = ""
        with self.assertRaisesRegex(ValueError, "preset"):
            Ticket.from_dict(payload)

    def test_unknown_preset(self) -> None:
        payload = load("dry-ok.json")
        payload["desk"]["preset"] = "not_a_lane"
        with self.assertRaisesRegex(ValueError, "Unknown StrapCheck preset"):
            Ticket.from_dict(payload)

    def test_strapped_at_after_as_of(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["strapped_at"] = "2026-12-25T18:00"
        with self.assertRaisesRegex(ValueError, "strapped_at"):
            Ticket.from_dict(payload)

    def test_open_pallet_cannot_have_closed_at(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["closed_at"] = "2026-12-25T09:40"
        with self.assertRaisesRegex(ValueError, "closed_at"):
            Ticket.from_dict(payload)

    def test_closed_pallet_needs_closed_at(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["disposition"] = "rejected"
        with self.assertRaisesRegex(ValueError, "needs closed_at"):
            Ticket.from_dict(payload)

    def test_empty_ticket(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"] = []
        with self.assertRaisesRegex(ValueError, "no pallets"):
            Ticket.from_dict(payload)

    def test_unknown_family(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["family"] = "live_animals"
        with self.assertRaisesRegex(ValueError, "Unknown family"):
            Ticket.from_dict(payload)

    def test_unknown_material(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["material"] = "rope"
        with self.assertRaisesRegex(ValueError, "Unknown material"):
            Ticket.from_dict(payload)

    def test_desk_override_stations(self) -> None:
        payload = deepcopy(load("dry-ok.json"))
        payload["desk"]["strap_stations"] = 1
        ticket = Ticket.from_dict(payload)
        self.assertEqual(ticket.desk.strap_stations, 1)

    def test_bad_datetime(self) -> None:
        payload = load("dry-ok.json")
        payload["desk"]["as_of"] = "tomorrow"
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
            Ticket.from_dict(payload)

    def test_missing_sku(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["sku"] = ""
        with self.assertRaisesRegex(ValueError, "sku"):
            Ticket.from_dict(payload)

    def test_negative_vertical(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["vertical"] = -1
        with self.assertRaisesRegex(ValueError, "vertical"):
            Ticket.from_dict(payload)
