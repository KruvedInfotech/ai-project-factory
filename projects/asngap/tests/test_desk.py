from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from asngap.desk import assign_slots, run_plan, short_tolerance
from asngap.model import Line, Ticket, parse_datetime

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def ticket(preset: str, lines: list[dict], as_of: str = "2026-12-19T10:00", **desk_over) -> Ticket:
    desk = {"id": "DOCK-1", "preset": preset, "as_of": as_of}
    desk.update(desk_over)
    return Ticket.from_dict({"desk": desk, "lines": lines})


def grocery(**over) -> dict:
    row = {
        "line_id": "L-1",
        "sku": "RICE",
        "family": "dry_grocery",
        "vendor": "Northline Dry",
        "expected": 100,
        "counted": 100,
        "damaged": 0,
        "pallets": 2,
        "arrived_at": "2026-12-19T08:00",
        "disposition": "open",
    }
    row.update(over)
    return row


def produce(**over) -> dict:
    row = {
        "line_id": "P-1",
        "sku": "ROMAINE",
        "family": "produce",
        "vendor": "Green Cut",
        "expected": 100,
        "counted": 100,
        "damaged": 0,
        "pallets": 2,
        "arrived_at": "2026-12-19T09:00",
        "disposition": "open",
    }
    row.update(over)
    return row


class ExampleTests(unittest.TestCase):
    def _load(self, name: str):
        payload = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
        return run_plan(Ticket.from_dict(payload))

    def test_grocery_clear_is_match(self) -> None:
        result = self._load("grocery-clear.json")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.status, "match")
        self.assertEqual(result.receive_order, ["A-101", "A-102"])
        self.assertEqual(result.lines[0].dwell_min, 120)
        self.assertEqual(result.lines[0].remaining_min, 120)
        self.assertEqual(result.lines[0].action, "receive")
        self.assertEqual(result.lines[0].variance, 0)

    def test_produce_shrink_within_tol_matches(self) -> None:
        result = self._load("produce-shrink.json")
        self.assertTrue(result.all_ok)
        line = result.lines[0]
        self.assertEqual(line.status, "match")
        self.assertEqual(line.variance_pct, -3.0)
        self.assertEqual(line.action, "receive")

    def test_grocery_short_claims(self) -> None:
        result = self._load("grocery-short.json")
        self.assertEqual(result.status, "short")
        self.assertEqual(result.lines[0].action, "claim")
        self.assertEqual(result.reason, "short_claim")
        self.assertEqual(result.claims, ["A-201"])

    def test_grocery_over_holds_extra(self) -> None:
        result = self._load("grocery-over.json")
        self.assertEqual(result.status, "over")
        self.assertEqual(result.lines[0].action, "hold_over")
        self.assertEqual(result.overs, ["A-202"])

    def test_blind_sku_quarantines(self) -> None:
        result = self._load("blind-sku.json")
        self.assertEqual(result.status, "blind")
        self.assertEqual(result.lines[0].action, "quarantine")
        self.assertEqual(result.blinds, ["A-301"])
        self.assertEqual(result.reason, "unexpected_sku")

    def test_missing_sku_claims(self) -> None:
        result = self._load("missing-sku.json")
        self.assertEqual(result.status, "missing")
        self.assertEqual(result.lines[0].action, "claim")
        self.assertEqual(result.claims, ["A-302"])

    def test_damage_hold_is_osd(self) -> None:
        result = self._load("damage-hold.json")
        self.assertEqual(result.status, "damage")
        self.assertEqual(result.lines[0].action, "osd_damage")
        self.assertEqual(result.damages, ["A-401"])
        self.assertEqual(result.lines[0].damage_pct, 8.33)

    def test_late_count_escalates(self) -> None:
        result = self._load("late-count.json")
        self.assertEqual(result.status, "late")
        line = result.lines[0]
        self.assertEqual(line.remaining_min, -60)
        self.assertEqual(line.action, "escalate")
        self.assertIn("count", line.missing)
        self.assertEqual(result.reason, "receive_overdue")

    def test_seal_hold_waits_on_seal(self) -> None:
        result = self._load("seal-hold.json")
        self.assertEqual(result.status, "hold")
        line = result.lines[0]
        self.assertEqual(line.action, "wait_seal")
        self.assertIn("seal", line.missing)
        self.assertEqual(result.reason, "pending_seal")

    def test_case_pack_converts_to_eaches(self) -> None:
        result = self._load("case-pack.json")
        self.assertTrue(result.all_ok)
        line = result.lines[0]
        self.assertEqual(line.expected_units, 120)
        self.assertEqual(line.counted_units, 120)
        self.assertEqual(line.status, "match")

    def test_mixed_dock_board(self) -> None:
        result = self._load("mixed-dock.json")
        self.assertEqual(result.status, "blind")
        self.assertEqual(result.receive_order, ["L-MATCH"])
        self.assertEqual(result.claims, ["L-SHORT", "L-MISS"])
        self.assertEqual(result.overs, ["L-OVER"])
        self.assertEqual(result.damages, ["L-DMG"])
        self.assertEqual(result.blinds, ["L-BLIND"])
        self.assertEqual(result.queued, ["L-WAIT"])
        by_id = {line.line_id: line for line in result.lines}
        self.assertEqual(by_id["L-OUT"].status, "posted")
        self.assertEqual(by_id["L-WAIT"].status, "wait")
        self.assertEqual(by_id["L-WAIT"].action, "queue")
        self.assertEqual(result.slots_used, 8)
        self.assertEqual(result.match, 1)
        self.assertEqual(result.short, 1)
        self.assertEqual(result.over, 1)
        self.assertEqual(result.damage, 1)
        self.assertEqual(result.missing, 1)
        self.assertEqual(result.blind, 1)
        self.assertEqual(result.waiting, 1)


class RuleTests(unittest.TestCase):
    def test_watch_at_threshold_when_uncounted(self) -> None:
        result = run_plan(
            ticket("grocery_dc", [grocery(counted=None, arrived_at="2026-12-19T06:45")])
        )
        self.assertEqual(result.lines[0].status, "watch")
        self.assertEqual(result.lines[0].remaining_min, 45)
        self.assertEqual(result.lines[0].action, "chase")
        self.assertEqual(result.reason, "sla_window")

    def test_hold_when_uncounted_with_time_left(self) -> None:
        result = run_plan(
            ticket("grocery_dc", [grocery(counted=None, arrived_at="2026-12-19T08:00")])
        )
        self.assertEqual(result.lines[0].status, "hold")
        self.assertEqual(result.lines[0].remaining_min, 120)
        self.assertEqual(result.lines[0].action, "wait_count")
        self.assertIn("count", result.lines[0].missing)

    def test_late_boundary_just_past_sla(self) -> None:
        result = run_plan(
            ticket("grocery_dc", [grocery(counted=None, arrived_at="2026-12-19T05:59")])
        )
        self.assertEqual(result.lines[0].status, "late")
        self.assertEqual(result.lines[0].remaining_min, -1)

    def test_short_at_zero_tol_is_short(self) -> None:
        result = run_plan(ticket("grocery_dc", [grocery(counted=99)]))
        self.assertEqual(result.lines[0].status, "short")
        self.assertEqual(result.lines[0].variance_pct, -1.0)

    def test_produce_short_at_tol_matches(self) -> None:
        result = run_plan(ticket("produce_dc", [produce(counted=97)]))
        self.assertEqual(result.lines[0].variance_pct, -3.0)
        self.assertEqual(result.lines[0].status, "match")

    def test_produce_short_past_tol_claims(self) -> None:
        result = run_plan(ticket("produce_dc", [produce(counted=96)]))
        self.assertEqual(result.lines[0].variance_pct, -4.0)
        self.assertEqual(result.lines[0].status, "short")

    def test_produce_over_at_tol_matches(self) -> None:
        result = run_plan(ticket("produce_dc", [produce(counted=102)]))
        self.assertEqual(result.lines[0].status, "match")

    def test_produce_over_past_tol_holds(self) -> None:
        result = run_plan(ticket("produce_dc", [produce(counted=103)]))
        self.assertEqual(result.lines[0].status, "over")
        self.assertEqual(result.lines[0].variance_pct, 3.0)

    def test_produce_damage_inside_tol_can_still_short(self) -> None:
        result = run_plan(ticket("produce_dc", [produce(counted=100, damaged=4)]))
        line = result.lines[0]
        self.assertEqual(line.good_units, 96)
        self.assertEqual(line.damage_pct, 4.0)
        self.assertEqual(line.status, "short")

    def test_produce_damage_inside_tol_and_qty_matches(self) -> None:
        result = run_plan(ticket("produce_dc", [produce(counted=100, damaged=2)]))
        line = result.lines[0]
        self.assertEqual(line.good_units, 98)
        self.assertEqual(line.damage_pct, 2.0)
        self.assertEqual(line.status, "match")

    def test_produce_damage_over_tol_is_damage(self) -> None:
        result = run_plan(ticket("produce_dc", [produce(counted=100, damaged=6)]))
        self.assertEqual(result.lines[0].damage_pct, 6.0)
        self.assertEqual(result.lines[0].status, "damage")

    def test_grocery_any_damage_is_osd(self) -> None:
        result = run_plan(ticket("grocery_dc", [grocery(counted=100, damaged=1)]))
        self.assertEqual(result.lines[0].status, "damage")

    def test_parcel_one_percent_short_matches(self) -> None:
        result = run_plan(
            ticket("parcel_hub", [grocery(family="parcel", sku="BOX", counted=99)])
        )
        self.assertEqual(result.lines[0].status, "match")

    def test_parcel_blind_still_quarantines(self) -> None:
        result = run_plan(
            ticket("parcel_hub", [grocery(family="parcel", sku="BOX", expected=0, counted=4)])
        )
        self.assertEqual(result.lines[0].status, "blind")

    def test_pharma_zero_tol(self) -> None:
        result = run_plan(
            ticket(
                "pharma_dc",
                [grocery(family="pharma", sku="TAB", counted=99, arrived_at="2026-12-19T09:40")],
            )
        )
        self.assertEqual(result.lines[0].status, "short")

    def test_vendor_watch_halves_short_tol(self) -> None:
        result = run_plan(
            ticket("produce_dc", [produce(counted=98, vendor_watch=True)])
        )
        line = result.lines[0]
        self.assertEqual(line.short_tol_pct, 1.5)
        self.assertEqual(line.variance_pct, -2.0)
        self.assertEqual(line.status, "short")

    def test_desk_vendors_watch_matches_name(self) -> None:
        result = run_plan(
            ticket("produce_dc", [produce(vendor="Suspect Co", counted=98)], vendors_watch=["Suspect Co"])
        )
        self.assertEqual(result.lines[0].short_tol_pct, 1.5)
        self.assertEqual(result.lines[0].status, "short")

    def test_vendor_watch_zero_tol_stays_zero(self) -> None:
        result = run_plan(ticket("grocery_dc", [grocery(counted=100, vendor_watch=True)]))
        self.assertEqual(result.lines[0].short_tol_pct, 0.0)
        self.assertEqual(result.lines[0].status, "match")

    def test_short_tolerance_helper(self) -> None:
        desk = ticket("produce_dc", [produce()]).desk
        line = ticket("produce_dc", [produce(vendor_watch=True)]).lines[0]
        self.assertEqual(short_tolerance(line, desk), 1.5)

    def test_case_short_uses_eaches(self) -> None:
        result = run_plan(
            ticket("grocery_dc", [grocery(expected=10, counted=9, uom="case", pack=12)])
        )
        line = result.lines[0]
        self.assertEqual(line.expected_units, 120)
        self.assertEqual(line.counted_units, 108)
        self.assertEqual(line.status, "short")

    def test_fifo_slots_do_not_skip_a_wide_line(self) -> None:
        result = run_plan(
            ticket(
                "grocery_dc",
                [
                    grocery(line_id="A", pallets=10, arrived_at="2026-12-19T06:00"),
                    grocery(line_id="B", sku="B", pallets=4, arrived_at="2026-12-19T06:10"),
                    grocery(line_id="C", sku="C", pallets=1, arrived_at="2026-12-19T06:20"),
                ],
                slots=12,
            )
        )
        by_id = {line.line_id: line for line in result.lines}
        self.assertTrue(by_id["A"].on_dock)
        self.assertEqual(by_id["B"].status, "wait")
        self.assertEqual(by_id["C"].status, "wait")
        self.assertEqual(result.queued, ["B", "C"])
        self.assertEqual(result.slots_used, 10)

    def test_assign_slots_helper_is_fifo(self) -> None:
        rows = [
            Line(
                line_id="wide",
                sku="X",
                family="dry_grocery",
                vendor="V",
                expected=10,
                counted=10,
                pallets=3,
                arrived_at=datetime(2026, 12, 19, 6, 0),
                disposition="open",
            ),
            Line(
                line_id="thin",
                sku="Y",
                family="dry_grocery",
                vendor="V",
                expected=10,
                counted=10,
                pallets=1,
                arrived_at=datetime(2026, 12, 19, 6, 10),
                disposition="open",
            ),
        ]
        on_dock, waiting = assign_slots(rows, slots=2)
        self.assertEqual(on_dock, set())
        self.assertEqual(waiting, {"wide", "thin"})

    def test_overflow_does_not_hide_a_short(self) -> None:
        result = run_plan(
            ticket(
                "grocery_dc",
                [
                    grocery(line_id="A", pallets=10, arrived_at="2026-12-19T06:00"),
                    grocery(
                        line_id="SHORT",
                        sku="Y",
                        pallets=1,
                        counted=80,
                        arrived_at="2026-12-19T07:00",
                    ),
                ],
                slots=10,
            )
        )
        by_id = {line.line_id: line for line in result.lines}
        self.assertEqual(by_id["SHORT"].status, "short")
        self.assertEqual(result.queued, [])
        self.assertEqual(result.claims, ["SHORT"])

    def test_closed_line_skips_the_dock(self) -> None:
        result = run_plan(
            ticket(
                "grocery_dc",
                [
                    grocery(
                        disposition="posted",
                        closed_at="2026-12-19T09:00",
                        arrived_at="2026-12-19T08:00",
                    )
                ],
            )
        )
        self.assertTrue(result.all_ok)
        self.assertEqual(result.reason, "dock_cleared")
        self.assertEqual(result.lines[0].status, "posted")
        self.assertEqual(result.slots_used, 0)

    def test_claimed_line_is_done(self) -> None:
        result = run_plan(
            ticket(
                "grocery_dc",
                [
                    grocery(
                        counted=80,
                        disposition="claimed",
                        closed_at="2026-12-19T09:00",
                    )
                ],
            )
        )
        self.assertEqual(result.lines[0].status, "claimed")
        self.assertEqual(result.lines[0].action, "done")
        self.assertTrue(result.all_ok)

    def test_same_arrival_sorts_receive_by_line_id(self) -> None:
        result = run_plan(
            ticket(
                "grocery_dc",
                [
                    grocery(line_id="ZED", arrived_at="2026-12-19T08:00"),
                    grocery(line_id="ACE", sku="B", arrived_at="2026-12-19T08:00"),
                ],
            )
        )
        self.assertEqual(result.receive_order, ["ACE", "ZED"])

    def test_seal_does_not_hide_a_short(self) -> None:
        result = run_plan(ticket("grocery_dc", [grocery(counted=80, seal_ok=False)]))
        self.assertEqual(result.lines[0].status, "short")
        self.assertEqual(result.lines[0].action, "claim")

    def test_uncounted_broken_seal_still_late_when_overdue(self) -> None:
        result = run_plan(
            ticket(
                "grocery_dc",
                [grocery(counted=None, seal_ok=False, arrived_at="2026-12-19T05:00")],
            )
        )
        self.assertEqual(result.lines[0].status, "late")
        self.assertIn("seal", result.lines[0].missing)
        self.assertIn("count", result.lines[0].missing)

    def test_crossdock_sla_is_one_hour(self) -> None:
        result = run_plan(
            ticket("crossdock", [grocery(counted=None, arrived_at="2026-12-19T09:00")])
        )
        self.assertEqual(result.lines[0].remaining_min, 0)
        self.assertEqual(result.lines[0].status, "watch")

    def test_future_arrival_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("grocery_dc", [grocery(arrived_at="2026-12-19T11:00")])

    def test_duplicate_line_id_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("grocery_dc", [grocery(), grocery(sku="OTHER")])

    def test_unknown_family_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("grocery_dc", [grocery(family="widgets")])

    def test_open_cannot_have_closed_at(self) -> None:
        with self.assertRaises(ValueError):
            ticket("grocery_dc", [grocery(closed_at="2026-12-19T09:00")])

    def test_posted_needs_closed_at(self) -> None:
        with self.assertRaises(ValueError):
            ticket("grocery_dc", [grocery(disposition="posted")])

    def test_unknown_preset_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("not_a_dock", [grocery()])

    def test_empty_lines_fail_parse(self) -> None:
        with self.assertRaises(ValueError):
            Ticket.from_dict(
                {"desk": {"id": "X", "preset": "grocery_dc", "as_of": "2026-12-19T10:00"}, "lines": []}
            )

    def test_bad_datetime_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("grocery_dc", [grocery()], as_of="19-12-2026")

    def test_damaged_over_counted_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("grocery_dc", [grocery(counted=10, damaged=11)])

    def test_damaged_before_count_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("grocery_dc", [grocery(counted=None, damaged=1)])

    def test_zero_expected_and_uncounted_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("grocery_dc", [grocery(expected=0, counted=None)])

    def test_parse_datetime_accepts_space_separator(self) -> None:
        self.assertEqual(parse_datetime("2026-12-19 10:00"), datetime(2026, 12, 19, 10, 0))

    def test_negative_expected_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("grocery_dc", [grocery(expected=-1)])


if __name__ == "__main__":
    unittest.main()
