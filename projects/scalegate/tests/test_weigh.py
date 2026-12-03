from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from scalegate.catalog import minutes_per_weigh
from scalegate.model import Ticket
from scalegate.weigh import weigh

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def load_example(name: str) -> Ticket:
    payload = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    return Ticket.from_dict(payload)


def ticket(**kwargs) -> Ticket:
    payload = {
        "station": {"id": "MEAT-1", "preset": "meat_dock"},
        "skus": [
            {
                "sku": "CHK-10",
                "name": "Chicken 10 kg case",
                "expected_cases": 1,
                "labeled_net_kg": 10,
            }
        ],
        "weighings": [
            {"sku": "CHK-10", "case_id": "C-01", "gross_kg": 10.40},
        ],
    }
    payload.update(kwargs)
    return Ticket.from_dict(payload)


class CatalogTests(unittest.TestCase):
    def test_minutes_per_weigh(self) -> None:
        self.assertEqual(minutes_per_weigh(40), 1.5)
        self.assertEqual(minutes_per_weigh(24), 2.5)
        self.assertEqual(minutes_per_weigh(1), 60.0)


class ExampleTests(unittest.TestCase):
    def test_in_tol_accepts_all(self) -> None:
        result = weigh(load_example("in-tol.json"))
        self.assertEqual(result.status, "ok")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.accepted, 4)
        self.assertEqual(result.held, 0)
        self.assertEqual(result.rejected, 0)
        self.assertEqual(result.lots[0].reason, "in_tol")
        self.assertAlmostEqual(result.decisions[0].product_kg or 0, 10.05, places=3)
        self.assertAlmostEqual(result.decisions[1].delta_pct or 0, -0.50, places=2)

    def test_qa_hold(self) -> None:
        result = weigh(load_example("qa-hold.json"))
        self.assertEqual(result.status, "hold")
        self.assertFalse(result.all_ok)
        self.assertEqual(result.decisions[0].status, "accept")
        self.assertEqual(result.decisions[1].status, "hold")
        self.assertEqual(result.decisions[1].reason, "qa")
        self.assertAlmostEqual(result.decisions[1].delta_pct or 0, -1.80, places=2)

    def test_under_label_rejects(self) -> None:
        result = weigh(load_example("under-label.json"))
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.rejected, 1)
        self.assertEqual(result.decisions[1].reason, "under_label")
        self.assertAlmostEqual(result.decisions[1].product_kg or 0, 9.60, places=3)

    def test_lot_short_holds_even_when_cases_accept(self) -> None:
        result = weigh(load_example("lot-short.json"))
        self.assertEqual(result.status, "hold")
        self.assertEqual(result.accepted, 4)
        self.assertEqual(result.held, 0)
        self.assertEqual(result.lots[0].reason, "lot_short")
        self.assertEqual(result.lots[0].status, "hold")
        self.assertAlmostEqual(result.lots[0].mean_product_kg or 0, 9.92, places=3)
        self.assertTrue(any("lot_short" in note for note in result.notes))

    def test_glaze_ok(self) -> None:
        result = weigh(load_example("glaze-ok.json"))
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.accepted, 3)
        first = result.decisions[0]
        self.assertAlmostEqual(first.net_kg or 0, 10.80, places=3)
        self.assertAlmostEqual(first.product_kg or 0, 9.936, places=3)
        self.assertEqual(first.status, "accept")


class RuleTests(unittest.TestCase):
    def test_same_shrimp_without_glaze_rejects_over(self) -> None:
        result = weigh(
            ticket(
                station={"id": "MEAT-1", "preset": "meat_dock"},
                skus=[
                    {
                        "sku": "SHR-10",
                        "expected_cases": 1,
                        "labeled_net_kg": 10,
                    }
                ],
                weighings=[{"sku": "SHR-10", "case_id": "S-01", "gross_kg": 11.20}],
            )
        )
        self.assertEqual(result.decisions[0].reason, "out_of_tol")
        self.assertEqual(result.decisions[0].status, "reject")
        self.assertAlmostEqual(result.decisions[0].delta_pct or 0, 8.5, places=1)

    def test_over_hold_is_qa(self) -> None:
        result = weigh(
            ticket(
                weighings=[{"sku": "CHK-10", "case_id": "C-01", "gross_kg": 10.80}],
            )
        )
        # net 10.45 → +4.5%, accept over 3, hold over 6
        self.assertEqual(result.decisions[0].status, "hold")
        self.assertEqual(result.decisions[0].reason, "qa")

    def test_short_ship_holds_missing_cases(self) -> None:
        result = weigh(
            ticket(
                skus=[
                    {
                        "sku": "CHK-10",
                        "expected_cases": 3,
                        "labeled_net_kg": 10,
                    }
                ],
                weighings=[{"sku": "CHK-10", "case_id": "C-01", "gross_kg": 10.40}],
            )
        )
        self.assertEqual(result.status, "hold")
        self.assertEqual(result.held, 2)
        reasons = [item.reason for item in result.decisions]
        self.assertEqual(reasons.count("short_ship"), 2)
        self.assertEqual(result.lots[0].missing_cases, 2)

    def test_extra_case_holds(self) -> None:
        result = weigh(
            ticket(
                weighings=[
                    {"sku": "CHK-10", "case_id": "C-01", "gross_kg": 10.40},
                    {"sku": "CHK-10", "case_id": "C-02", "gross_kg": 10.40},
                ]
            )
        )
        self.assertEqual(result.decisions[0].status, "accept")
        self.assertEqual(result.decisions[1].status, "hold")
        self.assertEqual(result.decisions[1].reason, "extra_case")
        self.assertTrue(result.decisions[1].extra)

    def test_unbooked_sku_rejects(self) -> None:
        result = weigh(
            ticket(
                weighings=[
                    {"sku": "CHK-10", "case_id": "C-01", "gross_kg": 10.40},
                    {"sku": "NOPE", "case_id": "X-01", "gross_kg": 10.40},
                ]
            )
        )
        self.assertEqual(result.decisions[1].reason, "unbooked")
        self.assertEqual(result.decisions[1].status, "reject")

    def test_bad_tare_rejects(self) -> None:
        result = weigh(
            ticket(
                weighings=[{"sku": "CHK-10", "case_id": "C-01", "gross_kg": 0.20}],
            )
        )
        self.assertEqual(result.decisions[0].reason, "bad_tare")
        self.assertEqual(result.decisions[0].status, "reject")

    def test_mill_dock_skips_lot_average(self) -> None:
        result = weigh(
            ticket(
                station={"id": "MILL-1", "preset": "mill_dock"},
                skus=[
                    {
                        "sku": "RESIN",
                        "expected_cases": 2,
                        "labeled_net_kg": 10,
                    }
                ],
                weighings=[
                    {"sku": "RESIN", "case_id": "R-01", "gross_kg": 10.12},
                    {"sku": "RESIN", "case_id": "R-02", "gross_kg": 10.12},
                ],
            )
        )
        # tare 0.2 → net 9.92, -0.80%, mill accept under 1% → accept, lot avg off
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.lots[0].reason, "in_tol")
        self.assertAlmostEqual(result.lots[0].mean_product_kg or 0, 9.92, places=3)

    def test_weighing_glaze_override(self) -> None:
        result = weigh(
            ticket(
                weighings=[
                    {
                        "sku": "CHK-10",
                        "case_id": "C-01",
                        "gross_kg": 11.20,
                        "glaze_pct": 8,
                        "tare_kg": 0.4,
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].status, "accept")
        self.assertAlmostEqual(result.decisions[0].product_kg or 0, 9.936, places=3)

    def test_billed_excludes_holds_and_rejects(self) -> None:
        result = weigh(load_example("qa-hold.json"))
        self.assertAlmostEqual(result.billed_kg, 10.18, places=3)
        self.assertGreater(result.shrink_kg, 0)

    def test_rejects_duplicate_case_ids(self) -> None:
        with self.assertRaises(ValueError):
            ticket(
                weighings=[
                    {"sku": "CHK-10", "case_id": "C-01", "gross_kg": 10.40},
                    {"sku": "CHK-10", "case_id": "C-01", "gross_kg": 10.30},
                ]
            )

    def test_rejects_empty_weighings(self) -> None:
        with self.assertRaises(ValueError):
            ticket(weighings=[])

    def test_hold_band_cannot_be_tighter_than_accept(self) -> None:
        with self.assertRaises(ValueError):
            ticket(
                station={
                    "id": "BAD",
                    "preset": "meat_dock",
                    "accept_under_pct": 3,
                    "hold_under_pct": 1,
                }
            )

    def test_unknown_preset(self) -> None:
        with self.assertRaises(ValueError):
            ticket(station={"id": "X", "preset": "nope"})


if __name__ == "__main__":
    unittest.main()
