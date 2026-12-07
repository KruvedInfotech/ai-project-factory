from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from seallog.check import check
from seallog.model import Ticket

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def load_example(name: str) -> Ticket:
    payload = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    return Ticket.from_dict(payload)


def inbound(**kwargs):
    payload = {
        "desk": {"id": "DOCK-3", "preset": "inbound_dry", "as_of": "2026-12-07"},
        "loads": [
            {
                "load_id": "IN-1",
                "trailer": "TRL-01",
                "direction": "inbound",
                "booked": [{"position": "rear", "seal": "B-441188", "kind": "bolt"}],
            }
        ],
        "events": [
            {
                "event_id": "E-01",
                "load_id": "IN-1",
                "at": "08:12",
                "action": "inspect",
                "position": "rear",
                "seal": "B-441188",
                "kind": "bolt",
                "condition": "intact",
                "clerk": "J. Rao",
            }
        ],
    }
    payload.update(kwargs)
    return Ticket.from_dict(payload)


class CheckTests(unittest.TestCase):
    def test_inbound_ok_example(self) -> None:
        result = check(load_example("inbound-ok.json"))
        self.assertTrue(result.all_ok)
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.accepted, 2)
        self.assertEqual(result.loads[0].reason, "in_spec")

    def test_mismatch_example(self) -> None:
        result = check(load_example("mismatch.json"))
        self.assertFalse(result.all_ok)
        self.assertEqual(result.status, "reject")
        self.assertEqual(result.decisions[0].reason, "mismatch")

    def test_tamper_example(self) -> None:
        result = check(load_example("tamper.json"))
        self.assertEqual(result.decisions[0].status, "reject")
        self.assertEqual(result.decisions[0].reason, "tamper")
        self.assertEqual(result.loads[0].status, "reject")

    def test_ctpat_ok_example(self) -> None:
        result = check(load_example("ctpat-ok.json"))
        self.assertTrue(result.all_ok)
        pads = {item["position"] for item in result.loads[0].positions}
        self.assertIn("rear", pads)
        self.assertIn("kingpin", pads)

    def test_outbound_ok_example(self) -> None:
        result = check(load_example("outbound-ok.json"))
        self.assertTrue(result.all_ok)
        self.assertEqual(result.decisions[0].reason, "applied")
        self.assertEqual(result.loads[0].reason, "sealed")
        self.assertEqual(result.loads[0].positions[0]["status"], "accept")

    def test_hyphen_serial_matches(self) -> None:
        result = check(
            inbound(
                events=[
                    {
                        "event_id": "E-01",
                        "load_id": "IN-1",
                        "at": "08:12",
                        "action": "inspect",
                        "position": "rear",
                        "seal": "B441188",
                        "kind": "bolt",
                        "condition": "intact",
                        "clerk": "J. Rao",
                    }
                ]
            )
        )
        self.assertTrue(result.all_ok)
        self.assertEqual(result.decisions[0].reason, "intact")

    def test_ctpat_missing_kingpin_holds(self) -> None:
        payload = json.loads((EXAMPLES / "ctpat-ok.json").read_text(encoding="utf-8"))
        payload["events"] = [payload["events"][0]]
        result = check(Ticket.from_dict(payload))
        self.assertEqual(result.status, "hold")
        self.assertEqual(result.loads[0].reason, "missing_dual")

    def test_outbound_unsealed_holds(self) -> None:
        result = check(
            Ticket.from_dict(
                {
                    "desk": {"id": "SHIP-2", "preset": "outbound_ship", "as_of": "2026-12-07"},
                    "loads": [
                        {
                            "load_id": "OUT-1",
                            "trailer": "TRL-30",
                            "direction": "outbound",
                            "booked": [],
                        }
                    ],
                    "events": [],
                }
            )
        )
        self.assertEqual(result.status, "hold")
        self.assertEqual(result.loads[0].reason, "unsealed")

    def test_uninspected_inbound_holds(self) -> None:
        result = check(
            inbound(
                events=[],
            )
        )
        self.assertEqual(result.status, "hold")
        self.assertEqual(result.loads[0].reason, "uninspected")

    def test_transload_inspect_break_apply(self) -> None:
        result = check(
            Ticket.from_dict(
                {
                    "desk": {"id": "XDOCK", "preset": "transload", "as_of": "2026-12-07"},
                    "loads": [
                        {
                            "load_id": "X-1",
                            "trailer": "TRL-08",
                            "direction": "transload",
                            "booked": [{"position": "rear", "seal": "B-100001", "kind": "bolt"}],
                        }
                    ],
                    "events": [
                        {
                            "event_id": "E-01",
                            "load_id": "X-1",
                            "at": "10:00",
                            "action": "inspect",
                            "position": "rear",
                            "seal": "B-100001",
                            "kind": "bolt",
                            "condition": "intact",
                            "clerk": "K. Lee",
                        },
                        {
                            "event_id": "E-02",
                            "load_id": "X-1",
                            "at": "10:10",
                            "action": "break",
                            "position": "rear",
                            "seal": "B-100001",
                            "clerk": "K. Lee",
                            "reason": "transload",
                        },
                        {
                            "event_id": "E-03",
                            "load_id": "X-1",
                            "at": "10:20",
                            "action": "apply",
                            "position": "rear",
                            "seal": "B-200002",
                            "kind": "bolt",
                            "clerk": "K. Lee",
                            "reason": "outbound",
                        },
                    ],
                }
            )
        )
        self.assertTrue(result.all_ok)
        self.assertEqual([d.reason for d in result.decisions], ["intact", "broken", "applied"])
        self.assertEqual(result.loads[0].reason, "sealed")

    def test_transload_without_break_still_inbound(self) -> None:
        result = check(
            Ticket.from_dict(
                {
                    "desk": {"id": "XDOCK", "preset": "transload", "as_of": "2026-12-07"},
                    "loads": [
                        {
                            "load_id": "X-1",
                            "trailer": "TRL-08",
                            "direction": "transload",
                            "booked": [{"position": "rear", "seal": "B-100001", "kind": "bolt"}],
                        }
                    ],
                    "events": [
                        {
                            "event_id": "E-01",
                            "load_id": "X-1",
                            "at": "10:00",
                            "action": "inspect",
                            "position": "rear",
                            "seal": "B-100001",
                            "kind": "bolt",
                            "condition": "intact",
                            "clerk": "K. Lee",
                        }
                    ],
                }
            )
        )
        self.assertEqual(result.loads[0].reason, "still_inbound")
        self.assertEqual(result.status, "hold")

    def test_apply_on_booked_is_already_sealed(self) -> None:
        result = check(
            inbound(
                events=[
                    {
                        "event_id": "E-01",
                        "load_id": "IN-1",
                        "at": "08:12",
                        "action": "apply",
                        "position": "rear",
                        "seal": "B-999911",
                        "kind": "bolt",
                        "clerk": "J. Rao",
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].reason, "already_sealed")
        self.assertEqual(result.status, "reject")

    def test_break_before_inspect_is_unauthorized(self) -> None:
        result = check(
            inbound(
                events=[
                    {
                        "event_id": "E-01",
                        "load_id": "IN-1",
                        "at": "08:12",
                        "action": "break",
                        "position": "rear",
                        "seal": "B-441188",
                        "clerk": "J. Rao",
                        "reason": "unload",
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].reason, "unauthorized_break")

    def test_break_after_inspect_unloads(self) -> None:
        result = check(
            inbound(
                events=[
                    {
                        "event_id": "E-01",
                        "load_id": "IN-1",
                        "at": "08:12",
                        "action": "inspect",
                        "position": "rear",
                        "seal": "B-441188",
                        "kind": "bolt",
                        "condition": "intact",
                        "clerk": "J. Rao",
                    },
                    {
                        "event_id": "E-02",
                        "load_id": "IN-1",
                        "at": "08:40",
                        "action": "break",
                        "position": "rear",
                        "seal": "B-441188",
                        "clerk": "J. Rao",
                        "reason": "unload",
                    },
                ]
            )
        )
        self.assertTrue(result.all_ok)
        self.assertEqual(result.decisions[1].reason, "broken")

    def test_break_needs_reason(self) -> None:
        result = check(
            inbound(
                events=[
                    {
                        "event_id": "E-01",
                        "load_id": "IN-1",
                        "at": "08:12",
                        "action": "inspect",
                        "position": "rear",
                        "seal": "B-441188",
                        "kind": "bolt",
                        "condition": "intact",
                        "clerk": "J. Rao",
                    },
                    {
                        "event_id": "E-02",
                        "load_id": "IN-1",
                        "at": "08:40",
                        "action": "break",
                        "position": "rear",
                        "clerk": "J. Rao",
                    },
                ]
            )
        )
        self.assertEqual(result.decisions[1].reason, "missing_reason")
        self.assertEqual(result.status, "hold")

    def test_duplicate_serial_holds(self) -> None:
        result = check(
            Ticket.from_dict(
                {
                    "desk": {"id": "DOCK-3", "preset": "inbound_dry", "as_of": "2026-12-07"},
                    "loads": [
                        {
                            "load_id": "IN-1",
                            "trailer": "TRL-01",
                            "booked": [{"position": "rear", "seal": "B-441188", "kind": "bolt"}],
                        },
                        {
                            "load_id": "IN-2",
                            "trailer": "TRL-02",
                            "booked": [{"position": "rear", "seal": "B441188", "kind": "bolt"}],
                        },
                    ],
                    "events": [
                        {
                            "event_id": "E-01",
                            "load_id": "IN-1",
                            "at": "08:12",
                            "action": "inspect",
                            "position": "rear",
                            "seal": "B-441188",
                            "kind": "bolt",
                            "clerk": "J. Rao",
                        },
                        {
                            "event_id": "E-02",
                            "load_id": "IN-2",
                            "at": "08:14",
                            "action": "inspect",
                            "position": "rear",
                            "seal": "B441188",
                            "kind": "bolt",
                            "clerk": "J. Rao",
                        },
                    ],
                }
            )
        )
        self.assertEqual(result.status, "hold")
        held = [item for item in result.loads if item.reason == "duplicate_serial"]
        self.assertEqual(len(held), 1)
        self.assertEqual(held[0].load_id, "IN-2")

    def test_forbidden_kind_on_ctpat(self) -> None:
        payload = json.loads((EXAMPLES / "ctpat-ok.json").read_text(encoding="utf-8"))
        payload["events"][0]["kind"] = "cable"
        payload["events"][0]["seal"] = "CABLE441188"
        result = check(Ticket.from_dict(payload))
        self.assertEqual(result.decisions[0].reason, "forbidden_kind")

    def test_bad_serial_rejects(self) -> None:
        result = check(
            inbound(
                events=[
                    {
                        "event_id": "E-01",
                        "load_id": "IN-1",
                        "at": "08:12",
                        "action": "inspect",
                        "position": "rear",
                        "seal": "B-1",
                        "kind": "bolt",
                        "clerk": "J. Rao",
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].reason, "bad_serial")

    def test_unbooked_event_rejects(self) -> None:
        result = check(
            inbound(
                events=[
                    {
                        "event_id": "E-99",
                        "load_id": "NOPE",
                        "at": "08:12",
                        "action": "inspect",
                        "position": "rear",
                        "seal": "B-441188",
                        "kind": "bolt",
                        "clerk": "J. Rao",
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].reason, "unbooked")
        self.assertEqual(result.status, "reject")

    def test_time_order_rejects(self) -> None:
        result = check(
            inbound(
                events=[
                    {
                        "event_id": "E-01",
                        "load_id": "IN-1",
                        "at": "08:40",
                        "action": "inspect",
                        "position": "rear",
                        "seal": "B-441188",
                        "kind": "bolt",
                        "clerk": "J. Rao",
                    },
                    {
                        "event_id": "E-02",
                        "load_id": "IN-1",
                        "at": "08:10",
                        "action": "break",
                        "position": "rear",
                        "clerk": "J. Rao",
                        "reason": "unload",
                    },
                ]
            )
        )
        self.assertEqual(result.decisions[1].reason, "time_order")

    def test_replace_after_inspect(self) -> None:
        result = check(
            Ticket.from_dict(
                {
                    "desk": {"id": "XDOCK", "preset": "transload", "as_of": "2026-12-07"},
                    "loads": [
                        {
                            "load_id": "X-1",
                            "trailer": "TRL-08",
                            "booked": [{"position": "rear", "seal": "B-100001", "kind": "bolt"}],
                        }
                    ],
                    "events": [
                        {
                            "event_id": "E-01",
                            "load_id": "X-1",
                            "at": "10:00",
                            "action": "inspect",
                            "position": "rear",
                            "seal": "B-100001",
                            "kind": "bolt",
                            "clerk": "K. Lee",
                        },
                        {
                            "event_id": "E-02",
                            "load_id": "X-1",
                            "at": "10:15",
                            "action": "replace",
                            "position": "rear",
                            "old_seal": "B-100001",
                            "seal": "B-200002",
                            "kind": "bolt",
                            "clerk": "K. Lee",
                            "reason": "transload",
                        },
                    ],
                }
            )
        )
        self.assertTrue(result.all_ok)
        self.assertEqual(result.decisions[1].reason, "replaced")

    def test_reefer_needs_recorder(self) -> None:
        result = check(
            Ticket.from_dict(
                {
                    "desk": {"id": "COLD-1", "preset": "reefer_door", "as_of": "2026-12-07"},
                    "loads": [
                        {
                            "load_id": "RF-1",
                            "trailer": "REEF-01",
                            "booked": [
                                {"position": "rear", "seal": "CABLE441188", "kind": "cable"},
                                {"position": "recorder", "seal": "REC44112", "kind": "recorder"},
                            ],
                        }
                    ],
                    "events": [
                        {
                            "event_id": "E-01",
                            "load_id": "RF-1",
                            "at": "05:10",
                            "action": "inspect",
                            "position": "rear",
                            "seal": "CABLE441188",
                            "kind": "cable",
                            "clerk": "N. Park",
                        }
                    ],
                }
            )
        )
        self.assertEqual(result.loads[0].reason, "missing_dual")

    def test_reefer_both_positions_ok(self) -> None:
        result = check(
            Ticket.from_dict(
                {
                    "desk": {"id": "COLD-1", "preset": "reefer_door", "as_of": "2026-12-07"},
                    "loads": [
                        {
                            "load_id": "RF-1",
                            "trailer": "REEF-01",
                            "booked": [
                                {"position": "rear", "seal": "CABLE441188", "kind": "cable"},
                                {"position": "recorder", "seal": "REC44112", "kind": "recorder"},
                            ],
                        }
                    ],
                    "events": [
                        {
                            "event_id": "E-01",
                            "load_id": "RF-1",
                            "at": "05:10",
                            "action": "inspect",
                            "position": "rear",
                            "seal": "CABLE441188",
                            "kind": "cable",
                            "clerk": "N. Park",
                        },
                        {
                            "event_id": "E-02",
                            "load_id": "RF-1",
                            "at": "05:12",
                            "action": "inspect",
                            "position": "recorder",
                            "seal": "REC44112",
                            "kind": "recorder",
                            "clerk": "N. Park",
                        },
                    ],
                }
            )
        )
        self.assertTrue(result.all_ok)

    def test_missing_seal_condition_rejects(self) -> None:
        result = check(
            inbound(
                events=[
                    {
                        "event_id": "E-01",
                        "load_id": "IN-1",
                        "at": "08:12",
                        "action": "inspect",
                        "position": "rear",
                        "kind": "bolt",
                        "condition": "missing",
                        "clerk": "J. Rao",
                    }
                ]
            )
        )
        self.assertEqual(result.decisions[0].reason, "missing_seal")

    def test_wrong_kind_rejects(self) -> None:
        result = check(
            inbound(
                loads=[
                    {
                        "load_id": "IN-1",
                        "trailer": "TRL-01",
                        "booked": [{"position": "rear", "seal": "B-44118811", "kind": "bolt"}],
                    }
                ],
                events=[
                    {
                        "event_id": "E-01",
                        "load_id": "IN-1",
                        "at": "08:12",
                        "action": "inspect",
                        "position": "rear",
                        "seal": "B-44118811",
                        "kind": "cable",
                        "clerk": "J. Rao",
                    }
                ],
            )
        )
        self.assertEqual(result.decisions[0].reason, "wrong_kind")

    def test_duplicate_load_id_is_parse_error(self) -> None:
        with self.assertRaises(ValueError):
            Ticket.from_dict(
                {
                    "desk": {"id": "DOCK-3", "preset": "inbound_dry"},
                    "loads": [
                        {
                            "load_id": "IN-1",
                            "trailer": "A",
                            "booked": [{"position": "rear", "seal": "B-441188", "kind": "bolt"}],
                        },
                        {
                            "load_id": "IN-1",
                            "trailer": "B",
                            "booked": [{"position": "rear", "seal": "B-441199", "kind": "bolt"}],
                        },
                    ],
                }
            )

    def test_transload_broken_inbound_holds(self) -> None:
        result = check(
            Ticket.from_dict(
                {
                    "desk": {"id": "XDOCK", "preset": "transload", "as_of": "2026-12-07"},
                    "loads": [
                        {
                            "load_id": "X-1",
                            "trailer": "TRL-08",
                            "booked": [{"position": "rear", "seal": "B-100001", "kind": "bolt"}],
                        }
                    ],
                    "events": [
                        {
                            "event_id": "E-01",
                            "load_id": "X-1",
                            "at": "10:00",
                            "action": "inspect",
                            "position": "rear",
                            "seal": "B-100001",
                            "kind": "bolt",
                            "condition": "broken",
                            "clerk": "K. Lee",
                        }
                    ],
                }
            )
        )
        self.assertEqual(result.decisions[0].reason, "broken_seal")
        self.assertEqual(result.status, "hold")
