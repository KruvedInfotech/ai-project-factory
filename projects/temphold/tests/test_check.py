from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from temphold.check import check, mean_kinetic_temp_c
from temphold.model import Ticket

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def _hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def ticket(
    preset: str,
    lots: list[dict],
    samples: list[dict],
    desk_id: str = "COLD-1",
    **desk_over,
) -> Ticket:
    desk = {"id": desk_id, "preset": preset, "as_of": "2026-12-09"}
    desk.update(desk_over)
    return Ticket.from_dict({"desk": desk, "lots": lots, "samples": samples})


def series(lot_id: str, start: str, temps: list[float], step: int = 15, probe: str = "product") -> list[dict]:
    hour, minute = (int(part) for part in start.split(":"))
    origin = hour * 60 + minute
    rows = []
    for index, temp in enumerate(temps):
        rows.append(
            {
                "lot_id": lot_id,
                "at": _hhmm(origin + index * step),
                "temp_c": temp,
                "probe": probe,
            }
        )
    return rows


class MktTests(unittest.TestCase):
    def test_constant_temperature_equals_input(self) -> None:
        value = mean_kinetic_temp_c([5.0] * 16)
        self.assertIsNotNone(value)
        self.assertAlmostEqual(value, 5.0, places=3)

    def test_warm_tail_pulls_mkt_above_mean(self) -> None:
        temps = [5.0] * 10 + [14.0] * 4
        mkt = mean_kinetic_temp_c(temps)
        mean = sum(temps) / len(temps)
        self.assertIsNotNone(mkt)
        self.assertGreater(mkt, mean)
        self.assertGreater(mkt, 5.0)


class ExampleTests(unittest.TestCase):
    def _load(self, name: str):
        payload = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
        return check(Ticket.from_dict(payload))

    def test_frozen_ok_is_in_spec(self) -> None:
        result = self._load("frozen-ok.json")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.accepted, 2)
        self.assertEqual(result.lots[0].reason, "in_spec")

    def test_chilled_spike_holds(self) -> None:
        result = self._load("chilled-spike.json")
        self.assertEqual(result.status, "hold")
        self.assertEqual(result.lots[0].reason, "spike")
        self.assertEqual(result.lots[0].minutes_out, 5)

    def test_frozen_excursion_rejects(self) -> None:
        result = self._load("frozen-excursion.json")
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.lots[0].reason, "excursion")
        self.assertGreaterEqual(result.lots[0].longest_run, 15)

    def test_pharma_mkt_rejects(self) -> None:
        result = self._load("pharma-mkt.json")
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.lots[0].reason, "mkt")
        self.assertGreater(result.lots[0].mkt_c, 8.0)

    def test_logger_gap_holds(self) -> None:
        result = self._load("logger-gap.json")
        self.assertEqual(result.status, "hold")
        self.assertEqual(result.lots[0].reason, "logger_gap")


class RuleTests(unittest.TestCase):
    def test_settle_window_ignores_early_warm_sample(self) -> None:
        lot = {
            "lot_id": "LOT-S",
            "sku": "PEAS-IQF",
            "band": "frozen",
            "pulp_c": -18.0,
            "dwell_minutes": 4,
        }
        samples = series("LOT-S", "06:00", [-8.0, -18.0, -17.8, -18.1, -17.9])
        result = check(ticket("frozen_dc", [lot], samples))
        self.assertTrue(result.all_ok)
        self.assertEqual(result.lots[0].reason, "in_spec")

    def test_no_logger_rejects(self) -> None:
        lot = {"lot_id": "LOT-X", "sku": "PEAS-IQF", "band": "frozen", "pulp_c": -18.0}
        result = check(ticket("frozen_dc", [lot], []))
        self.assertEqual(result.lots[0].status, "reject")
        self.assertEqual(result.lots[0].reason, "no_logger")

    def test_unbooked_sample_rejects_ticket(self) -> None:
        lot = {
            "lot_id": "LOT-A",
            "sku": "PEAS-IQF",
            "band": "frozen",
            "pulp_c": -18.0,
            "dwell_minutes": 4,
        }
        samples = series("LOT-A", "06:00", [-18.0, -17.8, -18.1])
        samples.append({"lot_id": "LOT-GHOST", "at": "06:10", "temp_c": -18.0, "probe": "product"})
        result = check(ticket("frozen_dc", [lot], samples))
        self.assertEqual(result.status, "reject")
        self.assertTrue(any(item.reason == "unbooked" for item in result.decisions))

    def test_samples_out_of_order_fail_parse(self) -> None:
        lot = {"lot_id": "LOT-A", "sku": "PEAS-IQF", "band": "frozen"}
        with self.assertRaises(ValueError):
            ticket(
                "chilled_dc",
                [lot],
                [
                    {"lot_id": "LOT-A", "at": "08:30", "temp_c": 2.0, "probe": "product"},
                    {"lot_id": "LOT-A", "at": "08:00", "temp_c": 2.1, "probe": "product"},
                ],
            )

    def test_pulp_hot_rejects(self) -> None:
        lot = {
            "lot_id": "LOT-P",
            "sku": "PEAS-IQF",
            "band": "frozen",
            "pulp_c": -8.0,
            "dwell_minutes": 4,
        }
        samples = series("LOT-P", "06:00", [-18.0, -17.8, -18.1, -17.9])
        result = check(ticket("frozen_dc", [lot], samples))
        self.assertEqual(result.lots[0].status, "reject")
        self.assertEqual(result.lots[0].reason, "pulp")

    def test_missing_pulp_holds_on_frozen_desk(self) -> None:
        lot = {"lot_id": "LOT-P", "sku": "PEAS-IQF", "band": "frozen", "dwell_minutes": 4}
        samples = series("LOT-P", "06:00", [-18.0, -17.8, -18.1, -17.9])
        result = check(ticket("frozen_dc", [lot], samples))
        self.assertEqual(result.lots[0].status, "hold")
        self.assertEqual(result.lots[0].reason, "no_pulp")

    def test_dwell_hold_and_reject(self) -> None:
        samples = series("LOT-D", "06:00", [-18.0, -17.8, -18.1, -17.9])
        hold_lot = {
            "lot_id": "LOT-D",
            "sku": "PEAS-IQF",
            "band": "frozen",
            "pulp_c": -18.0,
            "dwell_minutes": 12,
        }
        held = check(ticket("frozen_dc", [hold_lot], samples))
        self.assertEqual(held.lots[0].status, "hold")
        self.assertEqual(held.lots[0].reason, "dwell")

        reject_lot = dict(hold_lot, dwell_minutes=25)
        rejected = check(ticket("frozen_dc", [reject_lot], samples))
        self.assertEqual(rejected.lots[0].status, "reject")
        self.assertEqual(rejected.lots[0].reason, "dwell")

    def test_produce_freeze_rejects(self) -> None:
        lot = {"lot_id": "LOT-F", "sku": "BERR-CLAM", "band": "produce"}
        samples = series("LOT-F", "08:00", [4.0, 3.5, -1.2, 3.8], step=10)
        result = check(ticket("produce_dc", [lot], samples))
        self.assertEqual(result.lots[0].status, "reject")
        self.assertEqual(result.lots[0].reason, "freeze")

    def test_chilled_freeze_holds(self) -> None:
        lot = {"lot_id": "LOT-F", "sku": "YOG-500", "band": "chilled"}
        samples = series("LOT-F", "08:00", [2.0, 1.5, -0.4, 2.2], step=5)
        result = check(ticket("chilled_dc", [lot], samples))
        self.assertEqual(result.lots[0].status, "hold")
        self.assertEqual(result.lots[0].reason, "freeze")

    def test_air_only_holds_on_pharma_desk(self) -> None:
        lot = {"lot_id": "LOT-A", "sku": "VAX-2-8", "band": "pharma_cold", "dwell_minutes": 2}
        samples = series("LOT-A", "08:00", [5.0, 5.1, 4.9, 5.2], step=10, probe="air")
        result = check(ticket("pharma_cold", [lot], samples))
        self.assertEqual(result.lots[0].status, "hold")
        self.assertEqual(result.lots[0].reason, "air_only")
        self.assertEqual(result.lots[0].used_probe, "air")

    def test_cumulative_rejects_many_short_spikes(self) -> None:
        lot = {
            "lot_id": "LOT-C",
            "sku": "PEAS-IQF",
            "band": "frozen",
            "pulp_c": -18.0,
            "dwell_minutes": 4,
        }
        # 5-min cadence. After 15 min settle, four recovered 10-min warm spikes (cap 30).
        temps = [-18.0] * 4  # 06:00-06:15 settle + first in-range
        for _ in range(4):
            temps.extend([-8.0, -8.0, -18.0])  # 10 min out, then recover
        samples = series("LOT-C", "06:00", temps, step=5)
        result = check(ticket("frozen_dc", [lot], samples))
        self.assertEqual(result.lots[0].status, "reject")
        self.assertEqual(result.lots[0].reason, "cumulative")
        self.assertGreaterEqual(result.lots[0].minutes_out, 30)

    def test_unsettled_holds_when_log_is_too_short(self) -> None:
        lot = {
            "lot_id": "LOT-U",
            "sku": "PEAS-IQF",
            "band": "frozen",
            "pulp_c": -18.0,
        }
        samples = series("LOT-U", "06:00", [-18.0])
        result = check(ticket("frozen_dc", [lot], samples))
        self.assertEqual(result.lots[0].status, "hold")
        self.assertEqual(result.lots[0].reason, "unsettled")

    def test_open_excursion_holds_under_reject_minutes(self) -> None:
        lot = {"lot_id": "LOT-O", "sku": "YOG-500", "band": "chilled"}
        samples = series("LOT-O", "08:00", [2.5, 2.6, 9.0, 9.2], step=5)
        result = check(ticket("chilled_dc", [lot], samples))
        self.assertEqual(result.lots[0].status, "hold")
        self.assertEqual(result.lots[0].reason, "excursion")
        self.assertFalse(result.lots[0].runs[-1].recovered)

    def test_band_override_tightens_max(self) -> None:
        lot = {
            "lot_id": "LOT-B",
            "sku": "YOG-500",
            "band": "chilled",
            "max_c": 3.0,
        }
        samples = series("LOT-B", "08:00", [2.0, 2.1, 4.2, 2.2, 2.0], step=5)
        result = check(ticket("chilled_dc", [lot], samples))
        self.assertNotEqual(result.lots[0].reason, "in_spec")
        self.assertTrue(any(run.side == "high" for run in result.lots[0].runs))

    def test_product_probe_beats_air_for_scoring(self) -> None:
        lot = {
            "lot_id": "LOT-M",
            "sku": "PEAS-IQF",
            "band": "frozen",
            "pulp_c": -18.0,
            "dwell_minutes": 4,
        }
        air = series("LOT-M", "06:00", [5.0, 5.0, 5.0, 5.0, 5.0], probe="air")
        product = series("LOT-M", "06:00", [-18.0, -17.8, -18.1, -17.9, -18.0], probe="product")
        result = check(ticket("frozen_dc", [lot], air + product))
        self.assertTrue(result.all_ok)
        self.assertEqual(result.lots[0].used_probe, "product")

    def test_bad_clock_time_fails_parse(self) -> None:
        lot = {"lot_id": "LOT-A", "sku": "YOG-500", "band": "chilled"}
        with self.assertRaises(ValueError):
            ticket(
                "chilled_dc",
                [lot],
                [{"lot_id": "LOT-A", "at": "25:00", "temp_c": 2.0, "probe": "product"}],
            )


if __name__ == "__main__":
    unittest.main()
