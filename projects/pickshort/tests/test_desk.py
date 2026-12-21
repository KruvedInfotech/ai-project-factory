from __future__ import annotations

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pickshort.desk import (
    _clock_line,
    assign_slots,
    can_wait,
    classify_line,
    must_count,
    run_plan,
    short_units,
    to_units,
)
from pickshort.model import Ticket

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def load(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def plan(name: str):
    return run_plan(Ticket.from_dict(load(name)))


class ExampleStampTests(unittest.TestCase):
    def test_grocery_fill(self) -> None:
        result = plan("grocery-fill.json")
        self.assertEqual(result.status, "fill")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.lines[0].action, "replen_pick")
        self.assertEqual(result.lines[0].short_units, 14)
        self.assertEqual(result.replen_order, ["P-101"])

    def test_case_pack_uses_eaches(self) -> None:
        result = plan("case-pack.json")
        line = result.lines[0]
        self.assertEqual(line.ordered_units, 24)
        self.assertEqual(line.picked_units, 12)
        self.assertEqual(line.short_units, 12)
        self.assertEqual(line.reserve_units, 18)
        self.assertEqual(line.status, "fill")
        self.assertTrue(result.all_ok)

    def test_lot_expired_uses_reserve(self) -> None:
        result = plan("lot-expired.json")
        self.assertEqual(result.lines[0].status, "fill")
        self.assertTrue(result.all_ok)

    def test_threepl_skips_empty_count(self) -> None:
        result = plan("threepl-empty.json")
        self.assertEqual(result.lines[0].status, "fill")
        self.assertTrue(result.all_ok)

    def test_ecom_sub(self) -> None:
        result = plan("ecom-sub.json")
        self.assertEqual(result.status, "sub")
        self.assertFalse(result.all_ok)
        self.assertEqual(result.lines[0].action, "substitute")
        self.assertEqual(result.substitutes, ["P-201"])

    def test_grocery_split(self) -> None:
        result = plan("grocery-split.json")
        self.assertEqual(result.status, "split")
        self.assertEqual(result.lines[0].action, "split_backorder")

    def test_empty_count_freezes_even_with_reserve(self) -> None:
        result = plan("empty-count.json")
        self.assertEqual(result.status, "count")
        self.assertEqual(result.lines[0].action, "freeze_count")
        self.assertEqual(result.replen_order, [])

    def test_wrong_lot_always_counts(self) -> None:
        result = plan("wrong-lot.json")
        self.assertEqual(result.lines[0].status, "count")

    def test_wait_replen(self) -> None:
        result = plan("wait-replen.json")
        self.assertEqual(result.status, "wait")
        self.assertEqual(result.reason, "replen_wait")
        self.assertEqual(result.lines[0].action, "wait_replen")
        self.assertEqual(result.waits, ["P-104"])

    def test_wait_too_close_splits(self) -> None:
        result = plan("wait-too-close.json")
        self.assertEqual(result.lines[0].status, "split")
        self.assertEqual(result.lines[0].remaining_min, 15)

    def test_past_cutoff_drops_even_with_reserve(self) -> None:
        result = plan("past-cutoff.json")
        self.assertEqual(result.status, "drop")
        self.assertEqual(result.lines[0].action, "short_ship")
        self.assertEqual(result.lines[0].remaining_min, -60)

    def test_vip_escalates(self) -> None:
        result = plan("vip-escalate.json")
        self.assertEqual(result.status, "escalate")
        self.assertEqual(result.lines[0].action, "supervisor")

    def test_pharma_will_not_sub_or_drop(self) -> None:
        result = plan("pharma-no-sub.json")
        self.assertEqual(result.lines[0].status, "escalate")
        self.assertNotEqual(result.lines[0].status, "sub")
        self.assertNotEqual(result.lines[0].status, "split")
        self.assertNotEqual(result.lines[0].status, "drop")

    def test_hot_sku_escalates(self) -> None:
        result = plan("hot-sku.json")
        self.assertEqual(result.lines[0].status, "escalate")
        self.assertTrue(result.lines[0].hot_sku)

    def test_slot_block_does_not_skip(self) -> None:
        result = plan("slot-block.json")
        self.assertEqual(result.replen_order, ["L-EARLY"])
        self.assertEqual(result.queued, ["L-LATE"])
        self.assertEqual(result.reason, "walker_wait")
        self.assertEqual(result.slots_used, 2)
        late = next(line for line in result.lines if line.line_id == "L-LATE")
        self.assertEqual(late.status, "wait")
        self.assertEqual(late.action, "queue")
        self.assertIn("walker", late.missing)

    def test_mixed_wave_board(self) -> None:
        result = plan("mixed-wave.json")
        self.assertEqual(result.replen_order, ["L-FILL"])
        self.assertEqual(result.counts, ["L-COUNT"])
        self.assertEqual(result.splits, ["L-SPLIT"])
        self.assertEqual(result.queued, ["L-WAIT"])
        self.assertEqual(result.drops, ["L-DROP"])
        self.assertEqual(result.clear, 1)
        self.assertEqual(result.open_lines, 6)
        self.assertFalse(result.all_ok)
        closed = next(line for line in result.lines if line.line_id == "L-OUT")
        self.assertEqual(closed.status, "filled")


class ClockAndGateTests(unittest.TestCase):
    def test_clear_when_picked_equals_ordered(self) -> None:
        payload = load("grocery-fill.json")
        payload["lines"][0]["picked"] = 24
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.lines[0].status, "clear")
        self.assertTrue(result.all_ok)

    def test_prefer_fill_over_substitute(self) -> None:
        payload = load("ecom-sub.json")
        payload["lines"][0]["reserve_qty"] = 5
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.lines[0].status, "fill")

    def test_grocery_ignores_substitute(self) -> None:
        payload = load("grocery-split.json")
        payload["lines"][0]["substitute_sku"] = "FLOUR-10"
        payload["lines"][0]["substitute_qty"] = 20
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.lines[0].status, "split")

    def test_eta_outside_wait_window_does_not_wait(self) -> None:
        payload = load("wait-replen.json")
        payload["lines"][0]["replen_eta_min"] = 90
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.lines[0].status, "split")

    def test_eta_that_misses_cutoff_does_not_wait(self) -> None:
        payload = load("wait-replen.json")
        payload["desk"]["as_of"] = "2026-12-21T15:50"
        payload["lines"][0]["replen_eta_min"] = 20
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.lines[0].remaining_min, 10)
        self.assertNotEqual(result.lines[0].status, "wait")

    def test_system_vs_physical_counts_on_threepl(self) -> None:
        payload = load("threepl-empty.json")
        payload["lines"][0]["reason"] = "system_vs_physical"
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.lines[0].status, "count")

    def test_damaged_with_reserve_fills(self) -> None:
        payload = load("grocery-fill.json")
        payload["lines"][0]["reason"] = "damaged"
        payload["lines"][0]["face_on_hand"] = 8
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.lines[0].status, "fill")

    def test_priority_past_cutoff_escalates(self) -> None:
        payload = load("past-cutoff.json")
        payload["lines"][0]["customer_class"] = "priority"
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.lines[0].status, "escalate")

    def test_past_cutoff_with_partial_pick_splits(self) -> None:
        payload = load("past-cutoff.json")
        payload["lines"][0]["picked"] = 4
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.lines[0].status, "split")

    def test_vip_near_cutoff_escalates_instead_of_split(self) -> None:
        payload = load("wait-too-close.json")
        payload["lines"][0]["customer_class"] = "sla"
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.lines[0].status, "escalate")

    def test_line_hot_sku_flag_escalates(self) -> None:
        payload = load("grocery-split.json")
        payload["lines"][0]["picked"] = 0
        payload["lines"][0]["hot_sku"] = True
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.lines[0].status, "escalate")

    def test_fill_watch_window_still_fills(self) -> None:
        payload = load("grocery-fill.json")
        payload["lines"][0]["cutoff_at"] = "2026-12-21T14:10"
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.lines[0].status, "fill")
        self.assertEqual(result.lines[0].remaining_min, 10)

    def test_overflow_does_not_hide_a_count(self) -> None:
        payload = load("slot-block.json")
        payload["lines"].append(
            {
                "line_id": "L-COUNT",
                "order_id": "SO-4503",
                "sku": "OIL-5L",
                "family": "dry_grocery",
                "customer": "Metro Grocers",
                "ordered": 6,
                "picked": 0,
                "face_on_hand": 6,
                "reserve_qty": 6,
                "reason": "empty_face",
                "cutoff_at": "2026-12-21T15:30",
                "picked_at": "2026-12-21T13:20",
            }
        )
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.counts, ["L-COUNT"])
        self.assertEqual(result.queued, ["L-LATE"])
        self.assertEqual(result.status, "count")

    def test_soonest_cutoff_takes_walkers_first(self) -> None:
        payload = load("slot-block.json")
        payload["lines"][0]["cutoff_at"] = "2026-12-21T16:30"
        payload["lines"][1]["cutoff_at"] = "2026-12-21T15:00"
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.replen_order, ["L-LATE"])
        self.assertEqual(result.queued, ["L-EARLY"])

    def test_closed_wave_is_filled(self) -> None:
        payload = load("grocery-fill.json")
        payload["lines"][0]["disposition"] = "filled"
        payload["lines"][0]["closed_at"] = "2026-12-21T13:55"
        result = run_plan(Ticket.from_dict(payload))
        self.assertEqual(result.status, "filled")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.open_lines, 0)

    def test_units_helper_multiplies_case_pack(self) -> None:
        ticket = Ticket.from_dict(load("case-pack.json"))
        line = ticket.lines[0]
        self.assertEqual(to_units(line, 4), 24)
        self.assertEqual(short_units(line), 12)

    def test_must_count_empty_face_with_system_qty(self) -> None:
        ticket = Ticket.from_dict(load("empty-count.json"))
        self.assertTrue(must_count(ticket.lines[0], ticket.desk))

    def test_must_count_false_when_face_is_really_empty(self) -> None:
        ticket = Ticket.from_dict(load("grocery-fill.json"))
        self.assertFalse(must_count(ticket.lines[0], ticket.desk))

    def test_can_wait_inside_window(self) -> None:
        ticket = Ticket.from_dict(load("wait-replen.json"))
        self.assertTrue(can_wait(ticket.lines[0], ticket.desk, 120))
        self.assertFalse(can_wait(ticket.lines[0], ticket.desk, 15))

    def test_assign_slots_blocks_later_smaller_line(self) -> None:
        ticket = Ticket.from_dict(load("slot-block.json"))
        draft = [_clock_line(line, ticket.desk) for line in ticket.lines]
        on_replen, waiting = assign_slots(ticket.lines, draft, 2)
        self.assertEqual(on_replen, {"L-EARLY"})
        self.assertEqual(waiting, {"L-LATE"})

    def test_classify_fill_notes_cover(self) -> None:
        ticket = Ticket.from_dict(load("grocery-fill.json"))
        status, notes = classify_line(ticket.lines[0], ticket.desk)
        self.assertEqual(status, "fill")
        self.assertTrue(any("Reserve" in note for note in notes))


class ValidationTests(unittest.TestCase):
    def test_duplicate_line_id(self) -> None:
        payload = load("slot-block.json")
        payload["lines"][1]["line_id"] = "L-EARLY"
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            Ticket.from_dict(payload)

    def test_picked_cannot_exceed_ordered(self) -> None:
        payload = load("grocery-fill.json")
        payload["lines"][0]["picked"] = 99
        with self.assertRaisesRegex(ValueError, "picked cannot exceed"):
            Ticket.from_dict(payload)

    def test_missing_preset(self) -> None:
        payload = load("grocery-fill.json")
        payload["desk"]["preset"] = ""
        with self.assertRaisesRegex(ValueError, "preset"):
            Ticket.from_dict(payload)

    def test_unknown_preset(self) -> None:
        payload = load("grocery-fill.json")
        payload["desk"]["preset"] = "not_a_floor"
        with self.assertRaisesRegex(ValueError, "Unknown PickShort preset"):
            Ticket.from_dict(payload)

    def test_picked_at_after_as_of(self) -> None:
        payload = load("grocery-fill.json")
        payload["lines"][0]["picked_at"] = "2026-12-21T18:00"
        with self.assertRaisesRegex(ValueError, "picked_at"):
            Ticket.from_dict(payload)

    def test_open_line_cannot_have_closed_at(self) -> None:
        payload = load("grocery-fill.json")
        payload["lines"][0]["closed_at"] = "2026-12-21T13:55"
        with self.assertRaisesRegex(ValueError, "closed_at"):
            Ticket.from_dict(payload)

    def test_closed_line_needs_closed_at(self) -> None:
        payload = load("grocery-fill.json")
        payload["lines"][0]["disposition"] = "dropped"
        with self.assertRaisesRegex(ValueError, "needs closed_at"):
            Ticket.from_dict(payload)

    def test_empty_ticket(self) -> None:
        payload = load("grocery-fill.json")
        payload["lines"] = []
        with self.assertRaisesRegex(ValueError, "no lines"):
            Ticket.from_dict(payload)

    def test_substitute_qty_needs_sku(self) -> None:
        payload = load("ecom-sub.json")
        payload["lines"][0]["substitute_sku"] = ""
        with self.assertRaisesRegex(ValueError, "substitute_sku"):
            Ticket.from_dict(payload)

    def test_unknown_reason(self) -> None:
        payload = load("grocery-fill.json")
        payload["lines"][0]["reason"] = "lost_in_aisle"
        with self.assertRaisesRegex(ValueError, "Unknown reason"):
            Ticket.from_dict(payload)

    def test_desk_override_slots(self) -> None:
        payload = deepcopy(load("grocery-fill.json"))
        payload["desk"]["replen_slots"] = 1
        ticket = Ticket.from_dict(payload)
        self.assertEqual(ticket.desk.replen_slots, 1)

    def test_bad_datetime(self) -> None:
        payload = load("grocery-fill.json")
        payload["desk"]["as_of"] = "tomorrow"
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
            Ticket.from_dict(payload)
