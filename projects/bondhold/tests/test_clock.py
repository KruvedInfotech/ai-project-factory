from __future__ import annotations

import json
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bondhold.clock import add_years, last_free_day, run_clock, storage_charge_days
from bondhold.model import Ticket

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def ticket(preset: str, lots: list[dict], as_of: str = "2026-12-13", **desk_over) -> Ticket:
    desk = {"id": "CBW-1", "preset": preset, "as_of": as_of}
    desk.update(desk_over)
    return Ticket.from_dict({"desk": desk, "lots": lots})


def coffee(**over) -> dict:
    row = {
        "lot_id": "L-1",
        "entry_no": "21-2024-1",
        "sku": "COFFEE",
        "admitted_on": "2024-01-15",
        "pallets": 12,
        "pieces": 480,
        "value_usd": 84000,
        "duty_rate": 0.10,
        "status": "in_bond",
    }
    row.update(over)
    return row


class ExampleTests(unittest.TestCase):
    def _load(self, name: str):
        payload = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
        return run_clock(Ticket.from_dict(payload))

    def test_still_inside_is_ok(self) -> None:
        result = self._load("still-inside.json")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.status, "ok")
        lot = result.lots[0]
        self.assertEqual(lot.lfd.isoformat(), "2029-01-15")
        self.assertEqual(lot.days_remaining, 764)
        self.assertEqual(lot.action, "wait")
        self.assertEqual(lot.duty_at_risk, 8400.0)
        self.assertEqual(lot.storage_days, 1034)
        self.assertEqual(lot.storage_usd, 55836.0)

    def test_watch_window_flags_five_year_lot(self) -> None:
        result = self._load("watch-window.json")
        self.assertEqual(result.status, "watch")
        lot = result.lots[0]
        self.assertEqual(lot.lfd.isoformat(), "2027-01-27")
        self.assertEqual(lot.days_remaining, 45)
        self.assertEqual(lot.action, "export")
        self.assertEqual(lot.duty_at_risk, 2160.0)

    def test_exam_hold_blocks_pull(self) -> None:
        result = self._load("exam-hold.json")
        self.assertEqual(result.status, "hold")
        lot = result.lots[0]
        self.assertEqual(lot.action, "blocked")
        self.assertIn("customs_exam", lot.holds)
        self.assertEqual(result.pull_order, [])
        self.assertEqual(result.blocked, ["L-3310"])
        self.assertGreater(lot.days_remaining, 90)

    def test_tib_expired_uses_double_bond(self) -> None:
        result = self._load("tib-expired.json")
        self.assertEqual(result.status, "expired")
        lot = result.lots[0]
        self.assertEqual(lot.lfd.isoformat(), "2026-06-01")
        self.assertEqual(lot.days_remaining, -195)
        self.assertEqual(lot.action, "file_now")
        self.assertEqual(lot.duty_usd, 3000.0)
        self.assertEqual(lot.duty_at_risk, 6000.0)
        self.assertFalse(result.desk["allow_consumption"])

    def test_inbond_due_is_watch_in_five_days(self) -> None:
        result = self._load("inbond-due.json")
        self.assertEqual(result.status, "watch")
        lot = result.lots[0]
        self.assertEqual(lot.lfd.isoformat(), "2026-12-16")
        self.assertEqual(lot.days_remaining, 3)
        self.assertEqual(lot.action, "export")
        self.assertEqual(lot.storage_usd, 0.0)

    def test_mixed_floor_pulls_expired_then_watch(self) -> None:
        result = self._load("mixed-floor.json")
        self.assertEqual(result.status, "expired")
        self.assertEqual(result.pull_order, ["L-EXP", "L-WATCH", "L-OK"])
        self.assertEqual(result.blocked, ["L-HOLD"])
        closed = next(lot for lot in result.lots if lot.lot_id == "L-OUT")
        self.assertEqual(closed.status, "closed")
        self.assertEqual(closed.action, "export")
        self.assertEqual(closed.duty_at_risk, 0.0)
        self.assertEqual(result.expired, 1)
        self.assertEqual(result.watch, 1)
        self.assertEqual(result.holds, 1)


class RuleTests(unittest.TestCase):
    def test_withdrawal_on_lfd_is_still_ok(self) -> None:
        result = run_clock(
            ticket("inbond_it", [coffee(admitted_on="2026-11-13")], as_of="2026-12-13")
        )
        lot = result.lots[0]
        self.assertEqual(lot.lfd.isoformat(), "2026-12-13")
        self.assertEqual(lot.days_remaining, 0)
        self.assertEqual(lot.status, "watch")
        self.assertTrue(lot.days_remaining == 0)

    def test_day_after_lfd_is_expired(self) -> None:
        result = run_clock(
            ticket("inbond_it", [coffee(admitted_on="2026-11-12")], as_of="2026-12-13")
        )
        lot = result.lots[0]
        self.assertEqual(lot.lfd.isoformat(), "2026-12-12")
        self.assertEqual(lot.status, "expired")
        self.assertEqual(lot.action, "file_now")

    def test_leap_day_rolls_to_feb_28(self) -> None:
        self.assertEqual(add_years(date(2024, 2, 29), 5), date(2029, 2, 28))
        self.assertEqual(
            last_free_day(date(2024, 2, 29), days=0, years=5),
            date(2029, 2, 28),
        )

    def test_tib_extension_pushes_lfd(self) -> None:
        result = run_clock(
            ticket(
                "tib_1y",
                [coffee(admitted_on="2025-01-01", extensions=1, value_usd=10000, duty_rate=0.1)],
            )
        )
        lot = result.lots[0]
        self.assertEqual(lot.lfd.isoformat(), "2027-01-01")
        self.assertEqual(lot.days_remaining, 19)
        self.assertEqual(lot.status, "watch")
        self.assertEqual(lot.action, "export")

    def test_tib_never_recommends_consume(self) -> None:
        result = run_clock(
            ticket(
                "tib_1y",
                [coffee(admitted_on="2026-01-02", value_usd=1000, duty_rate=0.0)],
            )
        )
        lot = result.lots[0]
        self.assertEqual(lot.status, "watch")
        self.assertEqual(lot.duty_at_risk, 0.0)
        self.assertEqual(lot.action, "export")
        self.assertFalse(result.desk["allow_consumption"])

    def test_zero_duty_watch_on_cbw_recommends_consume(self) -> None:
        result = run_clock(
            ticket(
                "cbw_5y",
                [coffee(admitted_on="2022-01-27", value_usd=5000, duty_rate=0.0)],
            )
        )
        lot = result.lots[0]
        self.assertEqual(lot.status, "watch")
        self.assertEqual(lot.action, "consume")

    def test_te_inbond_is_export_only(self) -> None:
        result = run_clock(
            ticket("inbond_te", [coffee(admitted_on="2026-11-16", duty_rate=0.0)])
        )
        self.assertEqual(result.lots[0].action, "export")
        self.assertFalse(result.desk["allow_consumption"])

    def test_ftz_policy_year_is_365_days(self) -> None:
        result = run_clock(
            ticket("ftz_policy", [coffee(admitted_on="2026-01-02")])
        )
        lot = result.lots[0]
        self.assertEqual(lot.lfd.isoformat(), "2027-01-02")
        self.assertEqual(lot.days_remaining, 20)
        self.assertEqual(lot.status, "watch")

    def test_storage_free_then_charges(self) -> None:
        self.assertEqual(storage_charge_days(date(2026, 3, 1), 30, date(2026, 3, 30)), 0)
        self.assertEqual(storage_charge_days(date(2026, 3, 1), 30, date(2026, 3, 31)), 1)
        self.assertEqual(storage_charge_days(date(2026, 3, 1), 0, date(2026, 3, 1)), 1)

    def test_zero_free_storage_charges_admission_day(self) -> None:
        result = run_clock(
            ticket(
                "cbw_5y",
                [coffee(admitted_on="2026-12-10", pallets=2)],
                free_storage_days=0,
                daily_storage_usd=5,
            )
        )
        lot = result.lots[0]
        self.assertEqual(lot.storage_days, 4)
        self.assertEqual(lot.storage_usd, 40.0)

    def test_closed_lot_stops_storage_and_clears_duty(self) -> None:
        result = run_clock(
            ticket(
                "cbw_5y",
                [
                    coffee(
                        status="export",
                        closed_on="2024-02-20",
                        admitted_on="2024-01-15",
                    )
                ],
            )
        )
        lot = result.lots[0]
        self.assertEqual(lot.status, "closed")
        self.assertEqual(lot.duty_at_risk, 0.0)
        self.assertEqual(lot.storage_days, 7)
        self.assertTrue(result.all_ok)
        self.assertEqual(result.reason, "floor_cleared")

    def test_expired_hold_stays_blocked(self) -> None:
        result = run_clock(
            ticket(
                "inbond_it",
                [coffee(admitted_on="2026-10-01", holds=["cbp_trace"])],
            )
        )
        lot = result.lots[0]
        self.assertEqual(lot.status, "expired")
        self.assertEqual(lot.action, "blocked")
        self.assertEqual(result.pull_order, [])
        self.assertEqual(result.blocked, ["L-1"])

    def test_same_remaining_days_sorts_higher_duty_first(self) -> None:
        result = run_clock(
            ticket(
                "inbond_it",
                [
                    coffee(lot_id="LOW", entry_no="61-a", admitted_on="2026-11-16", value_usd=1000, duty_rate=0.1),
                    coffee(lot_id="HIGH", entry_no="61-b", admitted_on="2026-11-16", value_usd=9000, duty_rate=0.1),
                ],
            )
        )
        self.assertEqual(result.pull_order, ["HIGH", "LOW"])

    def test_too_many_extensions_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("tib_1y", [coffee(extensions=3)])

    def test_cbw_rejects_extensions(self) -> None:
        with self.assertRaises(ValueError):
            ticket("cbw_5y", [coffee(extensions=1)])

    def test_future_admission_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("cbw_5y", [coffee(admitted_on="2027-01-01")])

    def test_duplicate_lot_id_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket(
                "cbw_5y",
                [coffee(), coffee(entry_no="21-other")],
            )

    def test_unknown_hold_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("cbw_5y", [coffee(holds=["mystery"])])

    def test_closed_lot_cannot_keep_holds(self) -> None:
        with self.assertRaises(ValueError):
            ticket(
                "cbw_5y",
                [coffee(status="export", closed_on="2026-01-01", holds=["customs_exam"])],
            )

    def test_in_bond_cannot_have_closed_on(self) -> None:
        with self.assertRaises(ValueError):
            ticket("cbw_5y", [coffee(closed_on="2026-01-01")])

    def test_export_needs_closed_on(self) -> None:
        with self.assertRaises(ValueError):
            ticket("cbw_5y", [coffee(status="export")])

    def test_unknown_preset_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("not_a_clock", [coffee()])

    def test_empty_lots_fail_parse(self) -> None:
        with self.assertRaises(ValueError):
            Ticket.from_dict({"desk": {"id": "X", "preset": "cbw_5y", "as_of": "2026-12-13"}, "lots": []})

    def test_bad_date_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("cbw_5y", [coffee()], as_of="13-12-2026")

    def test_duty_rate_out_of_range_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("cbw_5y", [coffee(duty_rate=4)])


if __name__ == "__main__":
    unittest.main()
