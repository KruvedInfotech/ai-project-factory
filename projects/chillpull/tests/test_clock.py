from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from chillpull.clock import (
    assign_slots,
    danger_zone,
    newton_minutes,
    pull_duration_min,
    run_plan,
    tau_minutes,
)
from chillpull.model import Lot, Ticket, parse_datetime

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def ticket(preset: str, lots: list[dict], as_of: str = "2026-12-15T08:00", **desk_over) -> Ticket:
    desk = {"id": "CELL-1", "preset": preset, "as_of": as_of}
    desk.update(desk_over)
    return Ticket.from_dict({"desk": desk, "lots": lots})


def poultry(**over) -> dict:
    row = {
        "lot_id": "L-1",
        "sku": "CHX",
        "family": "poultry",
        "form": "carton",
        "thickness_mm": 80,
        "start_c": 4,
        "pallets": 2,
        "admitted_at": "2026-12-15T06:30",
        "status": "in_cell",
    }
    row.update(over)
    return row


class ExampleTests(unittest.TestCase):
    def _load(self, name: str):
        payload = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
        return run_plan(Ticket.from_dict(payload))

    def test_poultry_carton_is_ok(self) -> None:
        result = self._load("poultry-carton.json")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.status, "ok")
        lot = result.lots[0]
        self.assertEqual(lot.duration_min, 118.7)
        self.assertEqual(lot.remaining_min, 29)
        self.assertEqual(lot.action, "wait")
        self.assertEqual(lot.target_c, -18.0)
        self.assertEqual(_fmt(lot.pull_at), "2026-12-15T08:28:42")

    def test_watch_iqf_flags_spiral(self) -> None:
        result = self._load("watch-iqf.json")
        self.assertEqual(result.status, "watch")
        lot = result.lots[0]
        self.assertEqual(lot.duration_min, 9.7)
        self.assertEqual(lot.remaining_min, 5)
        self.assertEqual(lot.action, "stage_pull")
        self.assertEqual(result.reason, "pull_window")

    def test_cook_chill_ok_clears_fda_windows(self) -> None:
        result = self._load("cook-chill-ok.json")
        self.assertTrue(result.all_ok)
        lot = result.lots[0]
        self.assertEqual(lot.duration_min, 156.7)
        self.assertEqual(lot.remaining_min, 117)
        self.assertEqual(lot.hot_min, 60.8)
        self.assertEqual(lot.cold_min, 66.9)
        self.assertEqual(lot.target_c, 3.0)
        self.assertLess(lot.hot_min, 120)
        self.assertLess(lot.cold_min, 240)

    def test_cook_chill_pallet_is_unsafe(self) -> None:
        result = self._load("cook-chill-unsafe.json")
        self.assertEqual(result.status, "unsafe")
        lot = result.lots[0]
        self.assertEqual(lot.action, "dump")
        self.assertGreater(lot.hot_min, 120)
        self.assertGreater(lot.cold_min, 240)
        self.assertEqual(result.reason, "food_safety")
        self.assertEqual(lot.form, "pallet")
        self.assertTrue(any("break down" in note.lower() for note in lot.notes))

    def test_metal_detect_blocks_ready_lot(self) -> None:
        result = self._load("qa-hold.json")
        self.assertEqual(result.status, "hold")
        lot = result.lots[0]
        self.assertEqual(lot.remaining_min, -1)
        self.assertEqual(lot.action, "blocked")
        self.assertIn("metal_detect", lot.holds)
        self.assertEqual(result.pull_order, [])
        self.assertEqual(result.blocked, ["L-4108"])

    def test_overdue_pull_is_late(self) -> None:
        result = self._load("overdue-pull.json")
        self.assertEqual(result.status, "late")
        lot = result.lots[0]
        self.assertEqual(lot.remaining_min, -91)
        self.assertEqual(lot.action, "pull_now")
        self.assertEqual(result.reason, "overdue")

    def test_mixed_cell_pulls_late_then_ready(self) -> None:
        result = self._load("mixed-cell.json")
        self.assertEqual(result.status, "late")
        self.assertEqual(result.pull_order, ["L-LATE", "L-READY", "L-WATCH", "L-OK"])
        self.assertEqual(result.blocked, ["L-HOLD", "L-RTE"])
        self.assertEqual(result.queued, ["L-WAIT"])
        rte = next(lot for lot in result.lots if lot.lot_id == "L-RTE")
        self.assertEqual(rte.status, "hold")
        self.assertIn("cross_contam", rte.holds)
        pulled = next(lot for lot in result.lots if lot.lot_id == "L-OUT")
        self.assertEqual(pulled.status, "pulled")
        self.assertEqual(pulled.duration_min, 0.0)
        self.assertEqual(result.slots_used, 11)
        self.assertEqual(result.late, 1)
        self.assertEqual(result.ready, 1)
        self.assertEqual(result.watch, 1)
        self.assertEqual(result.holds, 2)
        self.assertEqual(result.waiting, 1)


def _fmt(stamp: datetime) -> str:
    return stamp.strftime("%Y-%m-%dT%H:%M:%S") if stamp.second else stamp.strftime("%Y-%m-%dT%H:%M")


class RuleTests(unittest.TestCase):
    def test_ready_on_exact_pull(self) -> None:
        duration = pull_duration_min(
            form_id="carton",
            family_id="poultry",
            thickness_mm=80,
            start_c=4,
            target_c=-18,
            air_c=-35,
        )
        self.assertEqual(round(duration, 1), 118.7)
        result = run_plan(
            ticket("blast_std", [poultry(admitted_at="2026-12-15T06:01")], as_of="2026-12-15T08:00")
        )
        lot = result.lots[0]
        self.assertEqual(lot.status, "ready")
        self.assertLessEqual(lot.remaining_min, 0)
        self.assertGreaterEqual(lot.remaining_min, -90)

    def test_watch_at_threshold(self) -> None:
        result = run_plan(ticket("blast_std", [poultry(admitted_at="2026-12-15T06:10")]))
        self.assertEqual(result.lots[0].status, "watch")
        self.assertEqual(result.lots[0].remaining_min, 9)

    def test_overfreeze_boundary_stays_ready(self) -> None:
        result = run_plan(ticket("blast_std", [poultry(admitted_at="2026-12-15T04:32")]))
        lot = result.lots[0]
        self.assertGreaterEqual(lot.remaining_min, -90)
        self.assertEqual(lot.status, "ready")

    def test_overfreeze_past_window_is_late(self) -> None:
        result = run_plan(ticket("blast_std", [poultry(admitted_at="2026-12-15T04:30")]))
        self.assertEqual(result.lots[0].status, "late")
        self.assertEqual(result.lots[0].remaining_min, -91)

    def test_max_dwell_flags_late_even_if_still_chilling(self) -> None:
        result = run_plan(
            ticket(
                "blast_std",
                [
                    poultry(
                        form="pallet",
                        thickness_mm=400,
                        pallets=1,
                        admitted_at="2026-12-15T06:30",
                    )
                ],
                max_dwell_min=60,
            )
        )
        lot = result.lots[0]
        self.assertGreater(lot.remaining_min, 0)
        self.assertEqual(lot.status, "late")
        self.assertGreater(lot.dwell_min, 60)

    def test_chill_default_target_is_three(self) -> None:
        result = run_plan(
            ticket(
                "chill_cook",
                [poultry(family="cooked_rte", sku="STEW", start_c=70, admitted_at="2026-12-15T07:20")],
            )
        )
        self.assertEqual(result.lots[0].target_c, 3.0)

    def test_air_warmer_than_target_is_unsafe(self) -> None:
        result = run_plan(
            ticket("chill_cook", [poultry(target_c=-18, admitted_at="2026-12-15T07:50")])
        )
        self.assertEqual(result.lots[0].status, "unsafe")
        self.assertEqual(result.lots[0].action, "dump")

    def test_fifo_slots_do_not_skip_a_wide_lot(self) -> None:
        result = run_plan(
            ticket(
                "blast_std",
                [
                    poultry(lot_id="A", pallets=10, admitted_at="2026-12-15T06:00"),
                    poultry(lot_id="B", pallets=4, admitted_at="2026-12-15T06:10"),
                    poultry(lot_id="C", pallets=1, admitted_at="2026-12-15T06:20"),
                ],
            )
        )
        by_id = {lot.lot_id: lot for lot in result.lots}
        self.assertTrue(by_id["A"].in_cell)
        self.assertEqual(by_id["B"].status, "wait")
        self.assertEqual(by_id["C"].status, "wait")
        self.assertEqual(result.queued, ["B", "C"])
        self.assertEqual(result.slots_used, 10)

    def test_assign_slots_helper_is_fifo(self) -> None:
        lots = [
            Lot(
                lot_id="wide",
                sku="X",
                family="poultry",
                form="carton",
                thickness_mm=80,
                start_c=4,
                pallets=3,
                admitted_at=datetime(2026, 12, 15, 6, 0),
                status="in_cell",
                holds=(),
            ),
            Lot(
                lot_id="thin",
                sku="Y",
                family="poultry",
                form="carton",
                thickness_mm=80,
                start_c=4,
                pallets=1,
                admitted_at=datetime(2026, 12, 15, 6, 10),
                status="in_cell",
                holds=(),
            ),
        ]
        in_cell, waiting = assign_slots(lots, slots=2)
        self.assertEqual(in_cell, set())
        self.assertEqual(waiting, {"wide", "thin"})

    def test_same_remaining_sorts_by_lot_id(self) -> None:
        result = run_plan(
            ticket(
                "blast_std",
                [
                    poultry(lot_id="ZED", admitted_at="2026-12-15T06:30"),
                    poultry(lot_id="ACE", admitted_at="2026-12-15T06:30"),
                ],
            )
        )
        self.assertEqual(result.pull_order, ["ACE", "ZED"])

    def test_produce_can_share_with_raw(self) -> None:
        result = run_plan(
            ticket(
                "blast_std",
                [
                    poultry(lot_id="RAW", admitted_at="2026-12-15T06:30"),
                    poultry(
                        lot_id="PEA",
                        sku="PEA",
                        family="veg",
                        form="carton",
                        admitted_at="2026-12-15T06:30",
                    ),
                ],
            )
        )
        self.assertNotIn("cross_contam", result.lots[1].holds)
        self.assertEqual(result.lots[1].status, "ok")

    def test_raw_and_rte_blocks_only_rte(self) -> None:
        result = run_plan(
            ticket(
                "blast_std",
                [
                    poultry(lot_id="RAW", admitted_at="2026-12-15T06:30"),
                    poultry(
                        lot_id="PIE",
                        sku="PIE",
                        family="cooked_rte",
                        start_c=4,
                        admitted_at="2026-12-15T06:30",
                    ),
                ],
            )
        )
        by_id = {lot.lot_id: lot for lot in result.lots}
        self.assertEqual(by_id["RAW"].status, "ok")
        self.assertEqual(by_id["PIE"].status, "hold")
        self.assertEqual(by_id["PIE"].action, "blocked")
        self.assertEqual(result.blocked, ["PIE"])

    def test_danger_zone_hot_leg_starts_at_57(self) -> None:
        zone = danger_zone(form_id="carton", thickness_mm=80, start_c=70, air_c=-5)
        from_57 = newton_minutes(57, 21, -5, tau_minutes("carton", 80))
        self.assertAlmostEqual(zone["hot_min"], round(from_57, 1))
        self.assertFalse(zone["unsafe"])

    def test_tau_scales_with_thickness(self) -> None:
        self.assertEqual(tau_minutes("carton", 80), 70.0)
        self.assertGreater(tau_minutes("carton", 160), tau_minutes("carton", 80))

    def test_already_at_target_with_long_dwell_is_late(self) -> None:
        result = run_plan(
            ticket("chill_cook", [poultry(family="cooked_rte", sku="COLD", start_c=2, target_c=3)])
        )
        lot = result.lots[0]
        self.assertEqual(lot.duration_min, 0.0)
        self.assertEqual(lot.status, "late")
        self.assertLess(lot.remaining_min, -30)

    def test_pulled_lot_skips_the_clock(self) -> None:
        result = run_plan(
            ticket(
                "blast_std",
                [
                    poultry(
                        status="pulled",
                        pulled_at="2026-12-15T07:00",
                        admitted_at="2026-12-15T04:00",
                    )
                ],
            )
        )
        self.assertTrue(result.all_ok)
        self.assertEqual(result.reason, "cell_cleared")
        self.assertEqual(result.lots[0].status, "pulled")
        self.assertEqual(result.slots_used, 0)

    def test_future_admission_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("blast_std", [poultry(admitted_at="2026-12-15T09:00")])

    def test_duplicate_lot_id_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("blast_std", [poultry(), poultry(sku="OTHER")])

    def test_unknown_hold_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("blast_std", [poultry(holds=["mystery"])])

    def test_pulled_cannot_keep_holds(self) -> None:
        with self.assertRaises(ValueError):
            ticket(
                "blast_std",
                [poultry(status="pulled", pulled_at="2026-12-15T07:00", holds=["qa_hold"])],
            )

    def test_in_cell_cannot_have_pulled_at(self) -> None:
        with self.assertRaises(ValueError):
            ticket("blast_std", [poultry(pulled_at="2026-12-15T07:00")])

    def test_pulled_needs_pulled_at(self) -> None:
        with self.assertRaises(ValueError):
            ticket("blast_std", [poultry(status="pulled")])

    def test_unknown_preset_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("not_a_cell", [poultry()])

    def test_empty_lots_fail_parse(self) -> None:
        with self.assertRaises(ValueError):
            Ticket.from_dict(
                {"desk": {"id": "X", "preset": "blast_std", "as_of": "2026-12-15T08:00"}, "lots": []}
            )

    def test_bad_datetime_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("blast_std", [poultry()], as_of="15-12-2026")

    def test_thickness_out_of_range_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket("blast_std", [poultry(thickness_mm=1)])

    def test_parse_datetime_accepts_space_separator(self) -> None:
        self.assertEqual(parse_datetime("2026-12-15 08:00"), datetime(2026, 12, 15, 8, 0))


if __name__ == "__main__":
    unittest.main()
