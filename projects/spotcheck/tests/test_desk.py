from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from spotcheck.desk import assign_slots, required_sample, run_plan
from spotcheck.model import Lot, Ticket, parse_datetime

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def ticket(preset: str, lots: list[dict], as_of: str = "2026-12-17T10:00", **desk_over) -> Ticket:
    desk = {"id": "PAD-1", "preset": preset, "as_of": as_of}
    desk.update(desk_over)
    return Ticket.from_dict({"desk": desk, "lots": lots})


def grocery(**over) -> dict:
    row = {
        "lot_id": "L-1",
        "sku": "RICE",
        "family": "dry_grocery",
        "vendor": "Northline Dry",
        "hold_reason": "spot_check",
        "lot_size": 200,
        "pallets": 2,
        "received_at": "2026-12-16T10:00",
        "disposition": "open",
        "inspected_n": 8,
        "defects": 0,
        "critical": 0,
    }
    row.update(over)
    return row


def dairy(**over) -> dict:
    row = {
        "lot_id": "L-D",
        "sku": "YOG",
        "family": "dairy",
        "vendor": "Hill Dairy",
        "hold_reason": "spot_check",
        "lot_size": 50,
        "pallets": 2,
        "received_at": "2026-12-17T04:00",
        "disposition": "open",
        "receipt_c": 3,
        "inspected_n": 13,
        "defects": 0,
        "critical": 0,
    }
    row.update(over)
    return row


class ExampleTests(unittest.TestCase):
    def _load(self, name: str):
        payload = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
        return run_plan(Ticket.from_dict(payload))

    def test_grocery_clear_is_release(self) -> None:
        result = self._load("grocery-clear.json")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.status, "release")
        lot = result.lots[0]
        self.assertEqual(lot.hold_min, 1440)
        self.assertEqual(lot.remaining_min, 1440)
        self.assertEqual(lot.defect_pct, 0.0)
        self.assertEqual(lot.action, "putaway")
        self.assertEqual(result.release_order, ["L-2201"])

    def test_chill_ok_is_release(self) -> None:
        result = self._load("chill-ok.json")
        self.assertTrue(result.all_ok)
        lot = result.lots[0]
        self.assertEqual(lot.status, "release")
        self.assertEqual(lot.hold_min, 360)
        self.assertEqual(lot.remaining_min, 360)
        self.assertEqual(lot.receipt_c, 3)

    def test_missing_coa_is_hold(self) -> None:
        result = self._load("missing-coa.json")
        self.assertEqual(result.status, "hold")
        lot = result.lots[0]
        self.assertEqual(lot.action, "wait_check")
        self.assertIn("coa", lot.missing)
        self.assertEqual(result.reason, "pending_check")

    def test_watch_coa_flags_sla_window(self) -> None:
        result = self._load("watch-coa.json")
        self.assertEqual(result.status, "watch")
        lot = result.lots[0]
        self.assertEqual(lot.remaining_min, 480)
        self.assertEqual(lot.action, "chase")
        self.assertEqual(result.reason, "sla_window")

    def test_late_coa_is_late(self) -> None:
        result = self._load("late-coa.json")
        self.assertEqual(result.status, "late")
        lot = result.lots[0]
        self.assertEqual(lot.remaining_min, -60)
        self.assertEqual(lot.action, "escalate")
        self.assertEqual(result.reason, "hold_overdue")

    def test_critical_fail_returns_to_vendor(self) -> None:
        result = self._load("critical-fail.json")
        self.assertEqual(result.status, "reject")
        lot = result.lots[0]
        self.assertEqual(lot.action, "return_vendor")
        self.assertFalse(lot.dump)
        self.assertEqual(result.returns, ["L-2210"])

    def test_defect_quarantine_is_five_percent(self) -> None:
        result = self._load("defect-quarantine.json")
        self.assertEqual(result.status, "quarantine")
        lot = result.lots[0]
        self.assertEqual(lot.defect_pct, 5.0)
        self.assertEqual(lot.action, "sort_100")
        self.assertEqual(result.reason, "sort_required")

    def test_temp_abuse_dumps(self) -> None:
        result = self._load("temp-abuse.json")
        self.assertEqual(result.status, "reject")
        lot = result.lots[0]
        self.assertEqual(lot.action, "dump")
        self.assertTrue(lot.dump)
        self.assertEqual(result.reason, "quality_fail")

    def test_perishable_max_hold_dumps(self) -> None:
        result = self._load("perishable-dump.json")
        self.assertEqual(result.status, "reject")
        lot = result.lots[0]
        self.assertEqual(lot.hold_min, 1140)
        self.assertGreater(lot.hold_min, 1080)
        self.assertEqual(lot.action, "dump")
        self.assertTrue(lot.dump)

    def test_mixed_pad_board(self) -> None:
        result = self._load("mixed-pad.json")
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.release_order, ["L-REL"])
        self.assertEqual(result.chase, ["L-LATE", "L-WATCH"])
        self.assertEqual(result.sort, ["L-Q"])
        self.assertEqual(result.returns, ["L-REJ"])
        self.assertEqual(result.queued, ["L-WAIT"])
        by_id = {lot.lot_id: lot for lot in result.lots}
        self.assertEqual(by_id["L-HOLD"].status, "hold")
        self.assertEqual(by_id["L-OUT"].status, "released")
        self.assertEqual(by_id["L-WAIT"].status, "wait")
        self.assertEqual(by_id["L-WAIT"].action, "queue")
        self.assertEqual(result.slots_used, 10)
        self.assertEqual(result.release, 1)
        self.assertEqual(result.holds, 1)
        self.assertEqual(result.watch, 1)
        self.assertEqual(result.late, 1)
        self.assertEqual(result.quarantine, 1)
        self.assertEqual(result.reject, 1)
        self.assertEqual(result.waiting, 1)


class RuleTests(unittest.TestCase):
    def test_watch_at_threshold(self) -> None:
        result = run_plan(
            ticket("dry_pad", [grocery(hold_reason="pending_coa", inspected_n=0, coa=False, received_at="2026-12-15T18:00")])
        )
        self.assertEqual(result.lots[0].status, "watch")
        self.assertEqual(result.lots[0].remaining_min, 480)

    def test_late_boundary_just_past_sla(self) -> None:
        result = run_plan(
            ticket("dry_pad", [grocery(hold_reason="pending_coa", inspected_n=0, coa=False, received_at="2026-12-15T09:59")])
        )
        self.assertEqual(result.lots[0].status, "late")
        self.assertEqual(result.lots[0].remaining_min, -1)

    def test_dry_past_max_hold_stays_late_not_dump(self) -> None:
        result = run_plan(
            ticket("dry_pad", [grocery(hold_reason="pending_coa", inspected_n=0, coa=False, received_at="2026-12-14T09:00")])
        )
        lot = result.lots[0]
        self.assertGreater(lot.hold_min, 4320)
        self.assertEqual(lot.status, "late")
        self.assertEqual(lot.action, "escalate")
        self.assertFalse(lot.dump)

    def test_defect_at_accept_releases(self) -> None:
        result = run_plan(ticket("dry_pad", [grocery(inspected_n=80, defects=2)]))
        self.assertEqual(result.lots[0].defect_pct, 2.5)
        self.assertEqual(result.lots[0].status, "release")

    def test_defect_at_reject_rejects(self) -> None:
        result = run_plan(ticket("dry_pad", [grocery(inspected_n=80, defects=6, critical=0)]))
        self.assertEqual(result.lots[0].defect_pct, 7.5)
        self.assertEqual(result.lots[0].status, "reject")
        self.assertEqual(result.lots[0].action, "return_vendor")

    def test_insufficient_sample_holds(self) -> None:
        result = run_plan(ticket("dry_pad", [grocery(inspected_n=3, defects=0)]))
        self.assertEqual(result.lots[0].status, "hold")
        self.assertIn("sample", result.lots[0].missing)
        self.assertEqual(result.lots[0].required_sample, 8)

    def test_small_lot_caps_sample_at_lot_size(self) -> None:
        result = run_plan(ticket("dry_pad", [grocery(lot_size=5, inspected_n=5, defects=0)]))
        self.assertEqual(result.lots[0].required_sample, 5)
        self.assertEqual(result.lots[0].status, "release")

    def test_vendor_watch_doubles_sample(self) -> None:
        result = run_plan(ticket("dry_pad", [grocery(vendor_watch=True, inspected_n=8, defects=0)]))
        self.assertEqual(result.lots[0].required_sample, 16)
        self.assertEqual(result.lots[0].status, "hold")
        self.assertIn("sample", result.lots[0].missing)

    def test_desk_vendors_watch_matches_name(self) -> None:
        result = run_plan(
            ticket(
                "dry_pad",
                [grocery(vendor="Suspect Co", inspected_n=8)],
                vendors_watch=["Suspect Co"],
            )
        )
        self.assertEqual(result.lots[0].required_sample, 16)
        self.assertIn("sample", result.lots[0].missing)

    def test_label_mismatch_without_relabel_is_quarantine(self) -> None:
        result = run_plan(
            ticket("dry_pad", [grocery(hold_reason="label_mismatch", inspected_n=0, relabel=False)])
        )
        self.assertEqual(result.lots[0].status, "quarantine")
        self.assertEqual(result.lots[0].action, "sort_100")

    def test_label_mismatch_with_relabel_releases(self) -> None:
        result = run_plan(
            ticket("dry_pad", [grocery(hold_reason="label_mismatch", inspected_n=0, relabel=True)])
        )
        self.assertEqual(result.lots[0].status, "release")

    def test_lab_pending_holds(self) -> None:
        result = run_plan(ticket("dry_pad", [grocery(hold_reason="lab", inspected_n=0, lab_clear=False)]))
        self.assertEqual(result.lots[0].status, "hold")
        self.assertIn("lab_clear", result.lots[0].missing)

    def test_lab_clear_releases(self) -> None:
        result = run_plan(ticket("dry_pad", [grocery(hold_reason="lab", inspected_n=0, lab_clear=True)]))
        self.assertEqual(result.lots[0].status, "release")

    def test_damage_needs_photo_and_sample(self) -> None:
        result = run_plan(
            ticket("dry_pad", [grocery(hold_reason="damage_claim", inspected_n=8, photo=False)])
        )
        self.assertIn("photo", result.lots[0].missing)
        self.assertEqual(result.lots[0].status, "hold")

    def test_damage_with_photo_releases(self) -> None:
        result = run_plan(
            ticket("dry_pad", [grocery(hold_reason="damage_claim", inspected_n=8, photo=True)])
        )
        self.assertEqual(result.lots[0].status, "release")

    def test_chill_missing_temp_holds(self) -> None:
        result = run_plan(ticket("chill_pad", [dairy(receipt_c=None)]))
        self.assertIn("receipt_c", result.lots[0].missing)
        self.assertEqual(result.lots[0].status, "hold")

    def test_freeze_in_window_releases(self) -> None:
        result = run_plan(
            ticket(
                "freeze_pad",
                [
                    grocery(
                        family="frozen",
                        sku="PEA",
                        receipt_c=-18,
                        inspected_n=13,
                        received_at="2026-12-17T06:00",
                    )
                ],
            )
        )
        self.assertEqual(result.lots[0].status, "release")

    def test_freeze_warm_dumps(self) -> None:
        result = run_plan(
            ticket(
                "freeze_pad",
                [
                    grocery(
                        family="frozen",
                        sku="PEA",
                        receipt_c=-5,
                        inspected_n=13,
                        received_at="2026-12-17T06:00",
                    )
                ],
            )
        )
        self.assertEqual(result.lots[0].status, "reject")
        self.assertEqual(result.lots[0].action, "dump")

    def test_pharma_one_defect_rejects(self) -> None:
        result = run_plan(
            ticket(
                "pharma_pad",
                [
                    grocery(
                        family="pharma",
                        sku="TAB",
                        lot_size=200,
                        inspected_n=32,
                        defects=1,
                        receipt_c=20,
                        received_at="2026-12-17T08:00",
                    )
                ],
            )
        )
        self.assertEqual(result.lots[0].defect_pct, 3.12)
        self.assertEqual(result.lots[0].status, "reject")

    def test_fifo_slots_do_not_skip_a_wide_lot(self) -> None:
        result = run_plan(
            ticket(
                "dry_pad",
                [
                    grocery(lot_id="A", pallets=10, received_at="2026-12-16T06:00"),
                    grocery(lot_id="B", pallets=4, received_at="2026-12-16T06:10"),
                    grocery(lot_id="C", pallets=1, received_at="2026-12-16T06:20"),
                ],
                slots=12,
            )
        )
        by_id = {lot.lot_id: lot for lot in result.lots}
        self.assertTrue(by_id["A"].on_pad)
        self.assertEqual(by_id["B"].status, "wait")
        self.assertEqual(by_id["C"].status, "wait")
        self.assertEqual(result.queued, ["B", "C"])
        self.assertEqual(result.slots_used, 10)

    def test_assign_slots_helper_is_fifo(self) -> None:
        lots = [
            Lot(
                lot_id="wide",
                sku="X",
                family="dry_grocery",
                vendor="V",
                hold_reason="spot_check",
                lot_size=10,
                pallets=3,
                received_at=datetime(2026, 12, 16, 6, 0),
                disposition="open",
                inspected_n=8,
                defects=0,
                critical=0,
            ),
            Lot(
                lot_id="thin",
                sku="Y",
                family="dry_grocery",
                vendor="V",
                hold_reason="spot_check",
                lot_size=10,
                pallets=1,
                received_at=datetime(2026, 12, 16, 6, 10),
                disposition="open",
                inspected_n=8,
                defects=0,
                critical=0,
            ),
        ]
        on_pad, waiting = assign_slots(lots, slots=2)
        self.assertEqual(on_pad, set())
        self.assertEqual(waiting, {"wide", "thin"})

    def test_overflow_does_not_hide_a_reject(self) -> None:
        result = run_plan(
            ticket(
                "dry_pad",
                [
                    grocery(lot_id="A", pallets=10, received_at="2026-12-16T06:00"),
                    grocery(
                        lot_id="BAD",
                        pallets=1,
                        inspected_n=8,
                        defects=1,
                        critical=1,
                        received_at="2026-12-16T07:00",
                    ),
                ],
                slots=10,
            )
        )
        by_id = {lot.lot_id: lot for lot in result.lots}
        self.assertEqual(by_id["BAD"].status, "reject")
        self.assertEqual(result.queued, [])
        self.assertEqual(result.returns, ["BAD"])

    def test_required_sample_helper(self) -> None:
        lot = Lot(
            lot_id="L",
            sku="X",
            family="dry_grocery",
            vendor="V",
            hold_reason="spot_check",
            lot_size=200,
            pallets=1,
            received_at=datetime(2026, 12, 16, 10, 0),
            disposition="open",
            inspected_n=0,
            defects=0,
            critical=0,
            vendor_watch=True,
        )
        desk = ticket("dry_pad", [grocery()]).desk
        self.assertEqual(required_sample(lot, desk), 16)

    def test_closed_lot_skips_the_pad(self) -> None:
        result = run_plan(
            ticket(
                "dry_pad",
                [
                    grocery(
                        disposition="released",
                        closed_at="2026-12-16T18:00",
                        received_at="2026-12-16T08:00",
                    )
                ],
            )
        )
        self.assertTrue(result.all_ok)
        self.assertEqual(result.reason, "pad_cleared")
        self.assertEqual(result.lots[0].status, "released")
        self.assertEqual(result.slots_used, 0)

    def test_same_receipt_sorts_putaway_by_lot_id(self) -> None:
        result = run_plan(
            ticket(
                "dry_pad",
                [
                    grocery(lot_id="ZED", received_at="2026-12-16T10:00"),
                    grocery(lot_id="ACE", received_at="2026-12-16T10:00"),
                ],
            )
        )
        self.assertEqual(result.release_order, ["ACE", "ZED"])

    def test_coa_present_releases_without_sample(self) -> None:
        result = run_plan(
            ticket("dry_pad", [grocery(hold_reason="pending_coa", inspected_n=0, coa=True)])
        )
        self.assertEqual(result.lots[0].status, "release")
        self.assertEqual(result.lots[0].missing, [])

    def test_future_receipt_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("dry_pad", [grocery(received_at="2026-12-17T11:00")])

    def test_duplicate_lot_id_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("dry_pad", [grocery(), grocery(sku="OTHER")])

    def test_unknown_reason_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("dry_pad", [grocery(hold_reason="mystery")])

    def test_open_cannot_have_closed_at(self) -> None:
        with self.assertRaises(ValueError):
            ticket("dry_pad", [grocery(closed_at="2026-12-16T18:00")])

    def test_released_needs_closed_at(self) -> None:
        with self.assertRaises(ValueError):
            ticket("dry_pad", [grocery(disposition="released")])

    def test_unknown_preset_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("not_a_pad", [grocery()])

    def test_empty_lots_fail_parse(self) -> None:
        with self.assertRaises(ValueError):
            Ticket.from_dict(
                {"desk": {"id": "X", "preset": "dry_pad", "as_of": "2026-12-17T10:00"}, "lots": []}
            )

    def test_bad_datetime_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("dry_pad", [grocery()], as_of="17-12-2026")

    def test_critical_over_defects_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("dry_pad", [grocery(defects=0, critical=1)])

    def test_inspect_over_lot_size_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("dry_pad", [grocery(lot_size=5, inspected_n=8)])

    def test_parse_datetime_accepts_space_separator(self) -> None:
        self.assertEqual(parse_datetime("2026-12-17 10:00"), datetime(2026, 12, 17, 10, 0))

    def test_reject_pct_below_accept_fails(self) -> None:
        with self.assertRaises(ValueError):
            ticket("dry_pad", [grocery()], accept_pct=10, reject_pct=2)


if __name__ == "__main__":
    unittest.main()
