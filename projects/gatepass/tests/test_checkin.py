from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gatepass.catalog import format_hhmm, service_minutes
from gatepass.checkin import checkin
from gatepass.model import Book

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def load_example(name: str) -> Book:
    payload = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    return Book.from_dict(payload)


def book(**kwargs) -> Book:
    payload = {
        "yard": {
            "id": "DC-EAST",
            "preset": "dry_dc",
        },
        "docks": [{"id": "D1", "commodity": "dry", "kind": "live"}],
        "yard_slots": [{"id": "Y1", "commodity": "dry", "kind": "drop"}],
        "appointments": [
            {
                "id": "A-1",
                "carrier": "Swift",
                "scac": "SWFT",
                "expected": "08:00",
                "mode": "live",
                "commodity": "dry",
                "duration_min": 60,
                "expected_seal": "S-1",
            }
        ],
        "arrivals": [
            {
                "trailer": "TRL-1",
                "appointment_id": "A-1",
                "carrier": "Swift",
                "scac": "SWFT",
                "arrive": "08:00",
                "seal": "S-1",
                "bol": True,
            }
        ],
    }
    payload.update(kwargs)
    return Book.from_dict(payload)


class CatalogTests(unittest.TestCase):
    def test_service_minutes(self) -> None:
        self.assertEqual(service_minutes(12), 5)
        self.assertEqual(service_minutes(8), 7)
        self.assertEqual(service_minutes(20), 3)
        self.assertEqual(service_minutes(1), 60)

    def test_hhmm_round_trip(self) -> None:
        self.assertEqual(format_hhmm(8 * 60 + 5), "08:05")
        self.assertEqual(format_hhmm(0), "00:00")


class ExampleTests(unittest.TestCase):
    def test_on_time_live_checks_in(self) -> None:
        result = checkin(load_example("on-time-live.json"))
        self.assertEqual(result.status, "ok")
        self.assertTrue(result.all_in)
        self.assertEqual(result.checked_in, 2)
        self.assertEqual(result.held, 0)
        self.assertEqual(result.rejected, 0)
        self.assertEqual(result.docks_used, 2)
        first, second = result.decisions
        self.assertEqual(first.trailer, "TRL-09")
        self.assertEqual(first.status, "in")
        self.assertEqual(first.resource_id, "D1")
        self.assertEqual(first.start_min, 7 * 60 + 50)
        self.assertEqual(first.end_min, 7 * 60 + 50 + 90)
        self.assertEqual(second.trailer, "TRL-11")
        self.assertEqual(second.resource_id, "D2")
        self.assertEqual(second.start_min, 8 * 60 + 10)

    def test_early_hold(self) -> None:
        result = checkin(load_example("early-hold.json"))
        self.assertEqual(result.status, "hold")
        self.assertFalse(result.all_in)
        self.assertEqual(result.decisions[0].reason, "early")
        self.assertEqual(result.decisions[0].resource_id, "")
        self.assertTrue(any("early" in note for note in result.decisions[0].notes))

    def test_late_reject(self) -> None:
        result = checkin(load_example("late-reject.json"))
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.rejected, 1)
        self.assertEqual(result.decisions[0].reason, "late")

    def test_yard_drop_uses_stalls_not_docks(self) -> None:
        result = checkin(load_example("yard-drop.json"))
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.docks_used, 0)
        self.assertEqual(result.yard_used, 2)
        self.assertEqual(result.decisions[0].resource_id, "Y1")
        self.assertEqual(result.decisions[1].resource_id, "Y2")
        self.assertEqual(result.decisions[0].reason, "yard")

    def test_no_dock_holds_the_second_live(self) -> None:
        result = checkin(load_example("no-dock.json"))
        self.assertEqual(result.status, "hold")
        self.assertEqual(result.checked_in, 1)
        self.assertEqual(result.held, 1)
        self.assertEqual(result.decisions[0].resource_id, "D1")
        self.assertEqual(result.decisions[1].reason, "no_capacity")


class RuleTests(unittest.TestCase):
    def test_missing_bol_holds(self) -> None:
        result = checkin(
            book(
                arrivals=[
                    {
                        "trailer": "TRL-1",
                        "appointment_id": "A-1",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "arrive": "08:00",
                        "seal": "S-1",
                        "bol": False,
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].status, "hold")
        self.assertEqual(result.decisions[0].reason, "missing_bol")

    def test_seal_mismatch_holds(self) -> None:
        result = checkin(
            book(
                arrivals=[
                    {
                        "trailer": "TRL-1",
                        "appointment_id": "A-1",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "arrive": "08:00",
                        "seal": "WRONG",
                        "bol": True,
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].reason, "seal_mismatch")
        self.assertEqual(result.decisions[0].status, "hold")

    def test_unknown_appointment_rejects(self) -> None:
        result = checkin(
            book(
                arrivals=[
                    {
                        "trailer": "TRL-1",
                        "appointment_id": "NOPE",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "arrive": "08:00",
                        "seal": "S-1",
                        "bol": True,
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].reason, "no_appointment")
        self.assertEqual(result.decisions[0].status, "reject")

    def test_carrier_mismatch_rejects(self) -> None:
        result = checkin(
            book(
                arrivals=[
                    {
                        "trailer": "TRL-1",
                        "appointment_id": "A-1",
                        "carrier": "Other",
                        "scac": "OTHR",
                        "arrive": "08:00",
                        "seal": "S-1",
                        "bol": True,
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].reason, "carrier_mismatch")

    def test_twic_required_rejects_without_card(self) -> None:
        result = checkin(
            book(
                yard={"id": "HAZ-1", "preset": "haz_terminal"},
                docks=[{"id": "H1", "commodity": "haz", "kind": "live"}],
                yard_slots=[],
                appointments=[
                    {
                        "id": "A-1",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "expected": "08:00",
                        "mode": "live",
                        "commodity": "haz",
                        "duration_min": 60,
                    }
                ],
                arrivals=[
                    {
                        "trailer": "TRL-1",
                        "appointment_id": "A-1",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "arrive": "08:00",
                        "bol": True,
                        "twic": False,
                    }
                ],
            )
        )
        self.assertEqual(result.decisions[0].reason, "no_twic")
        self.assertEqual(result.decisions[0].status, "reject")

    def test_twic_lets_haz_in(self) -> None:
        result = checkin(
            book(
                yard={"id": "HAZ-1", "preset": "haz_terminal"},
                docks=[{"id": "H1", "commodity": "haz", "kind": "live"}],
                yard_slots=[],
                appointments=[
                    {
                        "id": "A-1",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "expected": "08:00",
                        "mode": "live",
                        "commodity": "haz",
                        "duration_min": 60,
                    }
                ],
                arrivals=[
                    {
                        "trailer": "TRL-1",
                        "appointment_id": "A-1",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "arrive": "08:00",
                        "bol": True,
                        "twic": True,
                    }
                ],
            )
        )
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.decisions[0].resource_id, "H1")

    def test_reefer_does_not_take_a_dry_dock(self) -> None:
        result = checkin(
            book(
                docks=[{"id": "D1", "commodity": "dry", "kind": "live"}],
                yard_slots=[],
                appointments=[
                    {
                        "id": "A-1",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "expected": "08:00",
                        "mode": "live",
                        "commodity": "reefer",
                        "duration_min": 60,
                    }
                ],
                arrivals=[
                    {
                        "trailer": "TRL-1",
                        "appointment_id": "A-1",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "arrive": "08:00",
                        "bol": True,
                    }
                ],
            )
        )
        self.assertEqual(result.decisions[0].reason, "no_capacity")

    def test_after_hours_rejects(self) -> None:
        result = checkin(
            book(
                arrivals=[
                    {
                        "trailer": "TRL-1",
                        "appointment_id": "A-1",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "arrive": "18:00",
                        "seal": "S-1",
                        "bol": True,
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].reason, "after_hours")

    def test_gate_queue_past_close_holds(self) -> None:
        result = checkin(
            book(
                yard={
                    "id": "DC-EAST",
                    "preset": "dry_dc",
                    "trucks_per_hour": 12,
                },
                docks=[
                    {"id": "D1", "commodity": "dry", "kind": "live"},
                    {"id": "D2", "commodity": "dry", "kind": "live"},
                    {"id": "D3", "commodity": "dry", "kind": "live"},
                ],
                yard_slots=[],
                appointments=[
                    {
                        "id": f"A-{i}",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "expected": "17:45",
                        "mode": "live",
                        "commodity": "dry",
                        "duration_min": 30,
                    }
                    for i in range(3)
                ],
                arrivals=[
                    {
                        "trailer": f"TRL-{i}",
                        "appointment_id": f"A-{i}",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "arrive": "17:50",
                        "bol": True,
                    }
                    for i in range(3)
                ],
            )
        )
        self.assertEqual(result.checked_in, 2)
        self.assertEqual(result.held, 1)
        self.assertEqual(result.decisions[2].reason, "queue_past_close")

    def test_duplicate_appointment_rejects_second(self) -> None:
        result = checkin(
            book(
                docks=[
                    {"id": "D1", "commodity": "dry", "kind": "live"},
                    {"id": "D2", "commodity": "dry", "kind": "live"},
                ],
                arrivals=[
                    {
                        "trailer": "TRL-1",
                        "appointment_id": "A-1",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "arrive": "08:00",
                        "seal": "S-1",
                        "bol": True,
                    },
                    {
                        "trailer": "TRL-2",
                        "appointment_id": "A-1",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "arrive": "08:05",
                        "seal": "S-1",
                        "bol": True,
                    },
                ],
            )
        )
        self.assertEqual(result.decisions[0].status, "in")
        self.assertEqual(result.decisions[1].reason, "duplicate_appointment")

    def test_early_notes_missing_papers(self) -> None:
        result = checkin(
            book(
                arrivals=[
                    {
                        "trailer": "TRL-1",
                        "appointment_id": "A-1",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "arrive": "06:00",
                        "seal": "",
                        "bol": False,
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].reason, "early")
        joined = " ".join(result.decisions[0].notes)
        self.assertIn("BOL", joined)
        self.assertIn("Seal", joined)

    def test_rejects_duplicate_trailers(self) -> None:
        with self.assertRaises(ValueError):
            book(
                arrivals=[
                    {
                        "trailer": "TRL-1",
                        "appointment_id": "A-1",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "arrive": "08:00",
                        "seal": "S-1",
                        "bol": True,
                    },
                    {
                        "trailer": "TRL-1",
                        "appointment_id": "A-1",
                        "carrier": "Swift",
                        "scac": "SWFT",
                        "arrive": "08:10",
                        "seal": "S-1",
                        "bol": True,
                    },
                ]
            )

    def test_rejects_empty_arrivals(self) -> None:
        with self.assertRaises(ValueError):
            book(arrivals=[])

    def test_scac_is_case_insensitive(self) -> None:
        result = checkin(
            book(
                arrivals=[
                    {
                        "trailer": "TRL-1",
                        "appointment_id": "A-1",
                        "carrier": "swift",
                        "scac": "swft",
                        "arrive": "08:00",
                        "seal": "s-1",
                        "bol": True,
                    }
                ]
            )
        )
        self.assertEqual(result.status, "ok")


if __name__ == "__main__":
    unittest.main()
