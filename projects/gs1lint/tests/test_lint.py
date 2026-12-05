from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gs1lint.ais import gs1_check_digit, with_gs1_check
from gs1lint.catalog import minutes_per_scan
from gs1lint.lint import lint
from gs1lint.model import Ticket
from gs1lint.parse import parse_payload

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def load_example(name: str) -> Ticket:
    payload = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    return Ticket.from_dict(payload)


def ticket(**kwargs) -> Ticket:
    payload = {
        "desk": {"id": "RECV-1", "preset": "case_dated", "as_of": "2026-12-05"},
        "expected": [
            {
                "sku": "MILK-12",
                "name": "UHT milk 12-pack",
                "gtin": "00314141999995",
                "lot": "LOT42",
                "expected_scans": 1,
            }
        ],
        "scans": [
            {
                "scan_id": "S-01",
                "sku": "MILK-12",
                "payload": "(01)00314141999995(13)261101(17)270315(10)LOT42",
            }
        ],
    }
    payload.update(kwargs)
    return Ticket.from_dict(payload)


class CatalogTests(unittest.TestCase):
    def test_minutes_per_scan(self) -> None:
        self.assertEqual(minutes_per_scan(60), 1.0)
        self.assertEqual(minutes_per_scan(40), 1.5)
        self.assertEqual(minutes_per_scan(1), 60.0)

    def test_known_check_digits(self) -> None:
        self.assertEqual(gs1_check_digit("0001234567890"), "5")
        self.assertEqual(with_gs1_check("0031414199999"), "00314141999995")
        self.assertEqual(with_gs1_check("00314141123456789"), "003141411234567899")


class ExampleTests(unittest.TestCase):
    def test_case_ok_accepts_all(self) -> None:
        result = lint(load_example("case-ok.json"))
        self.assertEqual(result.status, "ok")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.accepted, 2)
        self.assertEqual(result.held, 0)
        self.assertEqual(result.rejected, 0)
        self.assertEqual(result.decisions[0].reason, "in_spec")
        self.assertEqual(result.decisions[0].gtin, "00314141999995")
        self.assertEqual(result.decisions[0].lot, "LOT42")
        self.assertEqual(result.decisions[0].expiry, "2027-03-15")

    def test_bad_check_rejects(self) -> None:
        result = lint(load_example("bad-check.json"))
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.decisions[0].reason, "bad_check")
        self.assertEqual(result.rejected, 1)

    def test_missing_lot_rejects(self) -> None:
        result = lint(load_example("missing-lot.json"))
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.decisions[0].reason, "missing_required")
        self.assertTrue(any("(10)" in note for note in result.decisions[0].notes))

    def test_expired_rejects_on_food_desk(self) -> None:
        result = lint(load_example("expired.json"))
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.decisions[0].reason, "expired")
        self.assertEqual(result.decisions[0].expiry, "2026-11-01")

    def test_sscc_pallet_ok(self) -> None:
        result = lint(load_example("sscc-pallet.json"))
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.accepted, 1)
        first = result.decisions[0]
        self.assertEqual(first.sscc, "003141411234567899")
        self.assertEqual(first.gtin, "00314141999995")
        self.assertEqual(first.symbology, "GS1-128")
        self.assertEqual(first.lot, "PALLET1")


class ParseTests(unittest.TestCase):
    def test_linear_with_gs_separator(self) -> None:
        payload = "01003141419999951727031510LOT42"
        parsed = parse_payload(payload)
        ais = [item.ai for item in parsed.elements]
        self.assertEqual(ais, ["01", "17", "10"])
        self.assertEqual(parsed.elements[2].value, "LOT42")
        self.assertFalse(parsed.errors)

    def test_implied_fnc1_splits_variable_field(self) -> None:
        payload = "010031414199999510ABC17270315"
        parsed = parse_payload(payload)
        ais = [item.ai for item in parsed.elements]
        self.assertEqual(ais, ["01", "10", "17"])
        self.assertEqual(parsed.elements[1].value, "ABC")
        self.assertTrue(parsed.elements[1].implied_separator)

    def test_day_zero_is_whole_month(self) -> None:
        parsed = parse_payload("(01)00314141999995(17)261200(10)LOT42")
        expiry = [item for item in parsed.elements if item.ai == "17"][0]
        self.assertEqual(expiry.date_iso, "2026-12")
        self.assertFalse(parsed.errors)

    def test_invalid_date_is_error(self) -> None:
        parsed = parse_payload("(01)00314141999995(17)260229(10)LOT42")
        self.assertTrue(any("not a real day" in err for err in parsed.errors))

    def test_decimal_weight(self) -> None:
        parsed = parse_payload("(01)00314141999995(3102)001250(10)LOT7")
        weight = [item for item in parsed.elements if item.ai == "3102"][0]
        self.assertAlmostEqual(weight.numeric_value or 0, 12.50, places=2)


class RuleTests(unittest.TestCase):
    def test_missing_recommended_holds(self) -> None:
        result = lint(
            ticket(
                scans=[
                    {
                        "scan_id": "S-01",
                        "sku": "MILK-12",
                        "payload": "(01)00314141999995(17)270315(10)LOT42",
                    }
                ]
            )
        )
        self.assertEqual(result.status, "hold")
        self.assertEqual(result.decisions[0].reason, "missing_recommended")

    def test_catch_weight_reads_net_kg(self) -> None:
        result = lint(
            ticket(
                desk={"id": "CW-1", "preset": "catch_weight", "as_of": "2026-12-05"},
                expected=[
                    {
                        "sku": "SHR-12",
                        "gtin": "00314141999995",
                        "lot": "LOT7",
                        "expected_scans": 1,
                    }
                ],
                scans=[
                    {
                        "scan_id": "W-01",
                        "sku": "SHR-12",
                        "payload": "(01)00314141999995(3102)001250(17)270315(10)LOT7",
                    }
                ],
            )
        )
        self.assertEqual(result.status, "ok")
        self.assertAlmostEqual(result.decisions[0].net_kg or 0, 12.50, places=2)

    def test_01_and_02_together_reject(self) -> None:
        result = lint(
            ticket(
                scans=[
                    {
                        "scan_id": "S-01",
                        "sku": "MILK-12",
                        "payload": "(01)00314141999995(02)00012345678905(17)270315(10)LOT42(13)261101",
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].reason, "combo_01_02")
        self.assertEqual(result.decisions[0].status, "reject")

    def test_sscc_with_gtin_01_holds(self) -> None:
        result = lint(
            ticket(
                desk={"id": "YARD-1", "preset": "sscc_pallet", "as_of": "2026-12-05"},
                expected=[
                    {
                        "sku": "PLT-88",
                        "sscc": "003141411234567899",
                        "expected_scans": 1,
                    }
                ],
                scans=[
                    {
                        "scan_id": "P-01",
                        "sku": "PLT-88",
                        "payload": "(00)003141411234567899(01)00314141999995",
                    }
                ],
            )
        )
        self.assertEqual(result.decisions[0].status, "reject")
        self.assertEqual(result.decisions[0].reason, "forbidden_ai")

    def test_unscanned_holds(self) -> None:
        result = lint(
            ticket(
                expected=[
                    {
                        "sku": "MILK-12",
                        "gtin": "00314141999995",
                        "lot": "LOT42",
                        "expected_scans": 2,
                    }
                ]
            )
        )
        self.assertEqual(result.status, "hold")
        self.assertEqual(result.held, 1)
        self.assertEqual(result.decisions[1].reason, "unscanned")
        self.assertEqual(result.lots[0].missing, 1)

    def test_extra_scan_holds(self) -> None:
        result = lint(
            ticket(
                scans=[
                    {
                        "scan_id": "S-01",
                        "sku": "MILK-12",
                        "payload": "(01)00314141999995(13)261101(17)270315(10)LOT42",
                    },
                    {
                        "scan_id": "S-02",
                        "sku": "MILK-12",
                        "payload": "(01)00314141999995(13)261101(17)270315(10)LOT42",
                    },
                ]
            )
        )
        self.assertEqual(result.decisions[0].status, "accept")
        self.assertEqual(result.decisions[1].status, "hold")
        self.assertEqual(result.decisions[1].reason, "extra_scan")

    def test_unbooked_sku_rejects(self) -> None:
        result = lint(
            ticket(
                scans=[
                    {
                        "scan_id": "S-01",
                        "sku": "NOPE",
                        "payload": "(01)00314141999995(13)261101(17)270315(10)LOT42",
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].reason, "unbooked")
        self.assertEqual(result.decisions[0].status, "reject")

    def test_gtin_mismatch_holds(self) -> None:
        result = lint(
            ticket(
                scans=[
                    {
                        "scan_id": "S-01",
                        "sku": "MILK-12",
                        "payload": "(01)00012345678905(13)261101(17)270315(10)LOT42",
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].reason, "gtin_mismatch")
        self.assertEqual(result.decisions[0].status, "hold")

    def test_lot_mismatch_holds(self) -> None:
        result = lint(
            ticket(
                scans=[
                    {
                        "scan_id": "S-01",
                        "sku": "MILK-12",
                        "payload": "(01)00314141999995(13)261101(17)270315(10)OTHER",
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].reason, "lot_mismatch")

    def test_date_order_rejects(self) -> None:
        result = lint(
            ticket(
                scans=[
                    {
                        "scan_id": "S-01",
                        "sku": "MILK-12",
                        "payload": "(01)00314141999995(13)270101(17)261101(10)LOT42",
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].reason, "date_order")
        self.assertEqual(result.decisions[0].status, "reject")

    def test_month_precision_expiry_still_valid(self) -> None:
        result = lint(
            ticket(
                scans=[
                    {
                        "scan_id": "S-01",
                        "sku": "MILK-12",
                        "payload": "(01)00314141999995(13)261101(17)261200(10)LOT42",
                    }
                ]
            )
        )
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.decisions[0].expiry, "2026-12")

    def test_implied_fnc1_holds(self) -> None:
        result = lint(
            ticket(
                expected=[
                    {
                        "sku": "MILK-12",
                        "gtin": "00314141999995",
                        "lot": "ABC",
                        "expected_scans": 1,
                    }
                ],
                scans=[
                    {
                        "scan_id": "S-01",
                        "sku": "MILK-12",
                        "payload": "010031414199999510ABC1727031513261101",
                    }
                ],
            )
        )
        self.assertTrue(result.decisions[0].implied_separator)
        self.assertEqual(result.decisions[0].status, "hold")
        self.assertEqual(result.decisions[0].reason, "missing_fnc1")

    def test_gate_sscc_skips_content_ais(self) -> None:
        result = lint(
            ticket(
                desk={"id": "GATE-1", "preset": "gate_sscc", "as_of": "2026-12-05"},
                expected=[
                    {
                        "sku": "TRL-9",
                        "sscc": "003141411234567899",
                        "expected_scans": 1,
                    }
                ],
                scans=[
                    {
                        "scan_id": "G-01",
                        "sku": "TRL-9",
                        "payload": "(00)003141411234567899",
                    }
                ],
            )
        )
        self.assertEqual(result.status, "ok")

    def test_expired_holds_when_flag_off(self) -> None:
        result = lint(
            ticket(
                desk={
                    "id": "RECV-1",
                    "preset": "serialized",
                    "as_of": "2026-12-05",
                },
                expected=[
                    {
                        "sku": "MILK-12",
                        "gtin": "00314141999995",
                        "expected_scans": 1,
                    }
                ],
                scans=[
                    {
                        "scan_id": "S-01",
                        "sku": "MILK-12",
                        "payload": "(01)00314141999995(21)SN88(10)LOT42(17)261101",
                    }
                ],
            )
        )
        self.assertEqual(result.decisions[0].status, "hold")
        self.assertEqual(result.decisions[0].reason, "expired")

    def test_rejects_duplicate_scan_ids(self) -> None:
        with self.assertRaises(ValueError):
            ticket(
                scans=[
                    {
                        "scan_id": "S-01",
                        "sku": "MILK-12",
                        "payload": "(01)00314141999995(13)261101(17)270315(10)LOT42",
                    },
                    {
                        "scan_id": "S-01",
                        "sku": "MILK-12",
                        "payload": "(01)00314141999995(13)261101(17)270315(10)LOT42",
                    },
                ]
            )

    def test_rejects_empty_scans(self) -> None:
        with self.assertRaises(ValueError):
            ticket(scans=[])

    def test_unknown_preset(self) -> None:
        with self.assertRaises(ValueError):
            ticket(desk={"id": "X", "preset": "nope"})


if __name__ == "__main__":
    unittest.main()
