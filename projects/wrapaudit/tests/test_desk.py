from __future__ import annotations

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from wrapaudit.desk import (
    _clock_pallet,
    assign_slots,
    classify_pallet,
    containment_score,
    effective_wraps,
    min_wraps_needed,
    need_corner_boards,
    need_top_sheet,
    required_containment,
    run_plan,
)
from wrapaudit.model import Ticket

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
        self.assertTrue(result.pallets[0].top_sheet)
        self.assertTrue(result.pallets[0].corner_boards)

    def test_cold_ok(self) -> None:
        result = plan("cold-ok.json")
        self.assertEqual(result.pallets[0].status, "pass")
        self.assertTrue(result.all_ok)

    def test_display_ok(self) -> None:
        result = plan("display-ok.json")
        self.assertEqual(result.pallets[0].status, "pass")
        self.assertTrue(result.all_ok)

    def test_bag_ok(self) -> None:
        result = plan("bag-ok.json")
        self.assertEqual(result.pallets[0].status, "pass")
        self.assertTrue(result.all_ok)

    def test_hand_ok_adds_extra_wraps(self) -> None:
        result = plan("hand-ok.json")
        self.assertEqual(result.pallets[0].status, "pass")
        self.assertEqual(result.pallets[0].method, "hand")
        self.assertTrue(result.all_ok)

    def test_thin_film_compensates_on_dry(self) -> None:
        result = plan("compensate-thin.json")
        self.assertEqual(result.pallets[0].status, "pass")
        self.assertTrue(result.all_ok)
        self.assertTrue(any("under" in note for note in result.pallets[0].notes))

    def test_thin_film_rejects(self) -> None:
        result = plan("thin-film.json")
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.pallets[0].action, "quarantine")
        self.assertFalse(result.all_ok)

    def test_export_does_not_compensate_thin_film(self) -> None:
        result = plan("export-thin.json")
        self.assertEqual(result.pallets[0].status, "escalate")
        self.assertEqual(result.pallets[0].action, "supervisor")

    def test_puncture_rejects(self) -> None:
        result = plan("puncture.json")
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.pallets[0].action, "quarantine")

    def test_overheight_rejects(self) -> None:
        result = plan("overheight.json")
        self.assertEqual(result.pallets[0].status, "reject")
        self.assertEqual(result.pallets[0].height_mm, 2000)

    def test_tears_rewrap(self) -> None:
        result = plan("tears-rewrap.json")
        self.assertEqual(result.status, "rewrap")
        self.assertEqual(result.pallets[0].action, "rewrap")
        self.assertEqual(result.rewraps, ["PAL-TEAR"])

    def test_short_wraps_rewrap(self) -> None:
        result = plan("short-wraps.json")
        self.assertEqual(result.pallets[0].status, "rewrap")
        self.assertEqual(result.pallets[0].wraps, 2)

    def test_missing_lock_holds(self) -> None:
        result = plan("missing-lock.json")
        self.assertEqual(result.status, "hold")
        self.assertEqual(result.pallets[0].action, "rewrap")
        self.assertIn("lock", result.pallets[0].missing)

    def test_export_dest_forces_sheet_on_dry_lane(self) -> None:
        result = plan("missing-sheet.json")
        self.assertEqual(result.pallets[0].status, "hold")
        self.assertEqual(result.pallets[0].action, "add_sheet")
        self.assertIn("sheet", result.pallets[0].missing)

    def test_export_bottles_need_boards(self) -> None:
        result = plan("missing-boards.json")
        self.assertEqual(result.pallets[0].status, "hold")
        self.assertEqual(result.pallets[0].action, "add_boards")
        self.assertIn("boards", result.pallets[0].missing)

    def test_hand_export_goes_to_machine(self) -> None:
        result = plan("hand-export.json")
        self.assertEqual(result.pallets[0].status, "hold")
        self.assertEqual(result.pallets[0].action, "send_machine")

    def test_display_crush_unwinds(self) -> None:
        result = plan("display-crush.json")
        self.assertEqual(result.pallets[0].status, "hold")
        self.assertEqual(result.pallets[0].action, "unwind")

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
        self.assertEqual(result.rewraps, ["P-REWRAP"])
        self.assertEqual(result.queued, ["P-WAIT"])
        self.assertEqual(result.rejects, ["P-REJECT"])
        self.assertEqual(result.open_pallets, 5)
        self.assertFalse(result.all_ok)
        closed = next(pallet for pallet in result.pallets if pallet.pallet_id == "P-OUT")
        self.assertEqual(closed.status, "wrapped")
        self.assertEqual(set(result.station_order), {"P-HOLD", "P-REWRAP"})


class ClockAndGateTests(unittest.TestCase):
    def test_prefer_hold_sheet_over_rewrap(self) -> None:
        payload = load("missing-sheet.json")
        payload["pallets"][0]["wraps"] = 2
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].status, "hold")
        self.assertEqual(result.pallets[0].action, "add_sheet")

    def test_overflow_does_not_hide_a_reject(self) -> None:
        payload = load("slot-block.json")
        payload["pallets"].append(
            {
                "pallet_id": "PAL-HOLE",
                "sku": "OIL-5L",
                "family": "cases",
                "customer": "Metro Grocers",
                "dest": "dc",
                "height_mm": 1440,
                "weight_kg": 500,
                "film_micron": 20,
                "wraps": 4,
                "overlap_pct": 40,
                "pretension_pct": 40,
                "top_wraps": 2,
                "bottom_wraps": 2,
                "holes": 2,
                "wrapped_at": "2026-12-23T09:00",
            }
        )
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.rejects, ["PAL-HOLE"])
        self.assertEqual(result.queued, ["PAL-LATE"])
        self.assertEqual(result.status, "reject")

    def test_export_takes_station_before_store(self) -> None:
        payload = load("slot-block.json")
        payload["pallets"][1]["dest"] = "export"
        payload["pallets"][1]["top_sheet"] = True
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.station_order, ["PAL-LATE"])
        self.assertEqual(result.queued, ["PAL-EARLY"])

    def test_closed_lane_is_wrapped(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["disposition"] = "wrapped"
        payload["pallets"][0]["closed_at"] = "2026-12-23T09:40"
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.status, "wrapped")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.open_pallets, 0)

    def test_hand_short_of_extra_wraps_rewraps(self) -> None:
        payload = load("hand-ok.json")
        payload["pallets"][0]["wraps"] = 4
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].status, "rewrap")

    def test_yard_dest_needs_sheet_on_dry(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["dest"] = "yard"
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].action, "add_sheet")

    def test_cold_dest_needs_sheet_on_dry(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["dest"] = "cold"
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].action, "add_sheet")

    def test_short_overlap_rewraps(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["overlap_pct"] = 20
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].status, "rewrap")

    def test_short_pretension_rewraps(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["pretension_pct"] = 10
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].status, "rewrap")

    def test_short_top_wraps_rewraps(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["top_wraps"] = 0
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].status, "rewrap")

    def test_priority_puncture_escalates(self) -> None:
        payload = load("puncture.json")
        payload["pallets"][0]["customer_class"] = "priority"
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].status, "escalate")

    def test_effective_wraps_subtracts_tears_and_holes(self) -> None:
        ticket = Ticket.from_dict(load("tears-rewrap.json"))
        self.assertEqual(effective_wraps(ticket.pallets[0]), 2)

    def test_hand_needs_extra_wraps(self) -> None:
        ticket = Ticket.from_dict(load("hand-ok.json"))
        self.assertEqual(min_wraps_needed(ticket.pallets[0], ticket.desk), 6)

    def test_need_sheet_helpers(self) -> None:
        ticket = Ticket.from_dict(load("dry-ok.json"))
        self.assertFalse(need_top_sheet(ticket.pallets[0], ticket.desk))
        ticket2 = Ticket.from_dict(load("missing-sheet.json"))
        self.assertTrue(need_top_sheet(ticket2.pallets[0], ticket2.desk))
        ticket3 = Ticket.from_dict(load("missing-boards.json"))
        self.assertTrue(need_corner_boards(ticket3.pallets[0], ticket3.desk))

    def test_containment_beats_required_on_dry_ok(self) -> None:
        ticket = Ticket.from_dict(load("dry-ok.json"))
        pallet = ticket.pallets[0]
        self.assertGreaterEqual(containment_score(pallet), required_containment(pallet, ticket.desk))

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
        payload["pallets"][0]["holes"] = 1
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.pallets[0].status, "escalate")
        self.assertTrue(result.pallets[0].hot_sku)


class ValidationTests(unittest.TestCase):
    def test_duplicate_pallet_id(self) -> None:
        payload = load("slot-block.json")
        payload["pallets"][1]["pallet_id"] = "PAL-EARLY"
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            Ticket.from_dict(payload)

    def test_overlap_out_of_range(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["overlap_pct"] = 140
        with self.assertRaisesRegex(ValueError, "overlap_pct"):
            Ticket.from_dict(payload)

    def test_missing_preset(self) -> None:
        payload = load("dry-ok.json")
        payload["desk"]["preset"] = ""
        with self.assertRaisesRegex(ValueError, "preset"):
            Ticket.from_dict(payload)

    def test_unknown_preset(self) -> None:
        payload = load("dry-ok.json")
        payload["desk"]["preset"] = "not_a_lane"
        with self.assertRaisesRegex(ValueError, "Unknown WrapAudit preset"):
            Ticket.from_dict(payload)

    def test_wrapped_at_after_as_of(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["wrapped_at"] = "2026-12-23T18:00"
        with self.assertRaisesRegex(ValueError, "wrapped_at"):
            Ticket.from_dict(payload)

    def test_open_pallet_cannot_have_closed_at(self) -> None:
        payload = load("dry-ok.json")
        payload["pallets"][0]["closed_at"] = "2026-12-23T09:40"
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

    def test_desk_override_stations(self) -> None:
        payload = deepcopy(load("dry-ok.json"))
        payload["desk"]["wrap_stations"] = 1
        ticket = Ticket.from_dict(payload)
        self.assertEqual(ticket.desk.wrap_stations, 1)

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
