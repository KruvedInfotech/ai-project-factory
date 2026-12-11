from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mixrule.model import Ticket
from mixrule.plan import grade_changeover, plan

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def ticket(preset: str, skus: list[dict], jobs: list[dict], last_sku: str = "", **desk_over) -> Ticket:
    desk = {"id": "LINE-1", "preset": preset, "as_of": "2026-12-11", "last_sku": last_sku}
    desk.update(desk_over)
    return Ticket.from_dict({"desk": desk, "skus": skus, "jobs": jobs})


BAKERY_SKUS = [
    {"sku": "GF-ROLL", "name": "GF roll", "contains": [], "claims": ["allergen_free", "gluten_free"], "form": "wet"},
    {"sku": "WHITE-LOAF", "name": "White loaf", "contains": ["wheat"], "form": "wet"},
    {"sku": "CHEESE-TWIST", "name": "Cheese twist", "contains": ["wheat", "milk"], "form": "wet"},
    {"sku": "PEANUT-COOKIE", "name": "Peanut cookie", "contains": ["wheat", "peanut", "egg"], "form": "wet"},
    {"sku": "SESAME-BUN", "name": "Sesame bun", "contains": ["wheat", "sesame"], "form": "wet"},
    {"sku": "PLAIN-BUN", "name": "Plain bun", "contains": [], "claims": ["allergen_free"], "form": "wet"},
]


class ExampleTests(unittest.TestCase):
    def _load(self, name: str):
        payload = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
        return plan(Ticket.from_dict(payload))

    def test_plain_to_sesame_is_ok(self) -> None:
        result = self._load("plain-to-sesame.json")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.original.allergen_cleans, 0)
        self.assertEqual(result.original.slots[0].changeover.grade, "continue")
        self.assertIn(result.original.slots[1].changeover.grade, ("like_to_like", "flush"))
        self.assertIn("sesame", result.original.slots[1].changeover.added)

    def test_sesame_to_plain_holds_swab(self) -> None:
        result = self._load("sesame-to-plain.json")
        self.assertEqual(result.status, "hold")
        hop = result.original.slots[0].changeover
        self.assertEqual(hop.grade, "validated_cip")
        self.assertTrue(hop.swab)
        self.assertIn("sesame", hop.carryover)
        self.assertTrue(hop.tool_swap)

    def test_bakery_messy_resequences_peanut_last(self) -> None:
        result = self._load("bakery-messy.json")
        self.assertEqual(result.status, "hold")
        self.assertGreaterEqual(result.original.swab_holds, 1)
        self.assertTrue(result.resequence)
        self.assertGreater(result.saved_minutes, 0)
        self.assertEqual(result.proposed.order[-1], "J-310")
        self.assertEqual(result.proposed.swab_holds, 0)
        self.assertLess(result.proposed.cip_minutes, result.original.cip_minutes)
        last_hop = result.proposed.slots[-1].changeover
        self.assertEqual(last_hop.grade, "wet_cip")
        self.assertIn("milk", last_hop.carryover)

    def test_dairy_oat_is_validated_after_milk(self) -> None:
        result = self._load("dairy-oat.json")
        self.assertEqual(result.status, "hold")
        hop = result.original.slots[0].changeover
        self.assertEqual(hop.grade, "validated_cip")
        self.assertIn("milk", hop.carryover)

    def test_kit_pack_ok_is_like_to_like(self) -> None:
        result = self._load("kit-pack-ok.json")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.original.slots[0].changeover.grade, "continue")
        self.assertEqual(result.original.slots[1].changeover.grade, "like_to_like")
        self.assertEqual(result.original.allergen_cleans, 0)


class RuleTests(unittest.TestCase):
    def test_addition_is_not_an_allergen_clean(self) -> None:
        skus = [row for row in BAKERY_SKUS if row["sku"] in ("WHITE-LOAF", "PEANUT-COOKIE")]
        result = plan(
            ticket(
                "bakery_shared",
                skus,
                [{"job_id": "J-1", "sku": "PEANUT-COOKIE", "cases": 10, "due": "18:00"}],
                last_sku="WHITE-LOAF",
            )
        )
        hop = result.original.slots[0].changeover
        self.assertEqual(hop.grade, "like_to_like")
        self.assertIn("peanut", hop.added)
        self.assertFalse(hop.carryover)

    def test_peanut_carryover_is_validated(self) -> None:
        skus = [row for row in BAKERY_SKUS if row["sku"] in ("WHITE-LOAF", "PEANUT-COOKIE")]
        result = plan(
            ticket(
                "bakery_shared",
                skus,
                [{"job_id": "J-1", "sku": "WHITE-LOAF", "cases": 10, "due": "18:00"}],
                last_sku="PEANUT-COOKIE",
            )
        )
        hop = result.original.slots[0].changeover
        self.assertEqual(hop.grade, "validated_cip")
        self.assertIn("peanut", hop.carryover)
        self.assertTrue(hop.swab)
        self.assertTrue(hop.tool_swap)

    def test_gluten_free_after_wheat_is_validated(self) -> None:
        skus = [row for row in BAKERY_SKUS if row["sku"] in ("WHITE-LOAF", "GF-ROLL")]
        result = plan(
            ticket(
                "bakery_shared",
                skus,
                [{"job_id": "J-1", "sku": "GF-ROLL", "cases": 8, "due": "18:00"}],
                last_sku="WHITE-LOAF",
            )
        )
        hop = result.original.slots[0].changeover
        self.assertEqual(hop.grade, "validated_cip")
        self.assertIn("wheat", hop.carryover)

    def test_wheat_carryover_without_claim_is_wet_cip(self) -> None:
        loaf = {"sku": "WHITE-LOAF", "contains": ["wheat"], "form": "wet"}
        corn = {"sku": "CORN-CHIP", "contains": [], "form": "dry"}
        result = plan(
            ticket(
                "bakery_shared",
                [loaf, corn],
                [{"job_id": "J-1", "sku": "CORN-CHIP", "cases": 20, "due": "18:00"}],
                last_sku="WHITE-LOAF",
            )
        )
        hop = result.original.slots[0].changeover
        self.assertEqual(hop.grade, "wet_cip")
        self.assertFalse(hop.swab)
        self.assertEqual(result.status, "clean")

    def test_snack_desk_uses_dry_clean(self) -> None:
        cheese = {"sku": "CHEESE-PUFF", "contains": ["milk"], "form": "dry"}
        corn = {"sku": "CORN-CHIP", "contains": [], "form": "dry"}
        result = plan(
            ticket(
                "snack_dry",
                [cheese, corn],
                [{"job_id": "J-1", "sku": "CORN-CHIP", "cases": 40, "due": "18:00"}],
                last_sku="CHEESE-PUFF",
            )
        )
        hop = result.original.slots[0].changeover
        self.assertEqual(hop.grade, "dry_clean")
        self.assertEqual(result.status, "clean")

    def test_dairy_like_to_like_is_flush(self) -> None:
        skim = {"sku": "SKIM-MILK", "contains": ["milk"], "form": "wet"}
        whole = {"sku": "WHOLE-MILK", "contains": ["milk"], "form": "wet"}
        result = plan(
            ticket(
                "dairy_fill",
                [skim, whole],
                [{"job_id": "J-1", "sku": "WHOLE-MILK", "cases": 50, "due": "18:00"}],
                last_sku="SKIM-MILK",
            )
        )
        self.assertEqual(result.original.slots[0].changeover.grade, "flush")
        self.assertTrue(result.all_ok)

    def test_shift_start_without_last_sku_is_continue(self) -> None:
        result = plan(
            ticket(
                "bakery_shared",
                [BAKERY_SKUS[1]],
                [{"job_id": "J-1", "sku": "WHITE-LOAF", "cases": 10, "due": "18:00"}],
            )
        )
        hop = result.original.slots[0].changeover
        self.assertEqual(hop.grade, "continue")
        self.assertEqual(hop.minutes, 0)
        self.assertIsNone(hop.from_sku)

    def test_same_sku_continues_zero_minutes(self) -> None:
        result = plan(
            ticket(
                "bakery_shared",
                [BAKERY_SKUS[1]],
                [
                    {"job_id": "J-1", "sku": "WHITE-LOAF", "cases": 10, "due": "12:00"},
                    {"job_id": "J-2", "sku": "WHITE-LOAF", "cases": 10, "due": "18:00"},
                ],
                last_sku="WHITE-LOAF",
            )
        )
        self.assertEqual(result.original.slots[0].changeover.grade, "continue")
        self.assertEqual(result.original.slots[1].changeover.grade, "continue")
        self.assertEqual(result.original.cip_minutes, 0)

    def test_late_job_holds(self) -> None:
        result = plan(
            ticket(
                "bakery_shared",
                [BAKERY_SKUS[1]],
                [{"job_id": "J-1", "sku": "WHITE-LOAF", "cases": 200, "due": "07:00"}],
                last_sku="WHITE-LOAF",
            )
        )
        self.assertEqual(result.status, "hold")
        self.assertTrue(result.original.slots[0].late)
        self.assertEqual(result.original.reason, "late")

    def test_pin_keeps_job_in_place(self) -> None:
        jobs = [
            {"job_id": "J-A", "sku": "PEANUT-COOKIE", "cases": 10, "due": "18:00", "pin": True},
            {"job_id": "J-B", "sku": "WHITE-LOAF", "cases": 10, "due": "18:00"},
            {"job_id": "J-C", "sku": "CHEESE-TWIST", "cases": 10, "due": "18:00"},
        ]
        result = plan(ticket("bakery_shared", BAKERY_SKUS, jobs, last_sku="GF-ROLL"))
        if result.resequence:
            self.assertEqual(result.proposed.order[0], "J-A")

    def test_resequence_does_not_increase_lates(self) -> None:
        jobs = [
            {"job_id": "J-A", "sku": "PEANUT-COOKIE", "cases": 20, "due": "09:30"},
            {"job_id": "J-B", "sku": "WHITE-LOAF", "cases": 10, "due": "18:00"},
            {"job_id": "J-C", "sku": "GF-ROLL", "cases": 10, "due": "18:00"},
        ]
        result = plan(ticket("bakery_shared", BAKERY_SKUS, jobs, last_sku="WHITE-LOAF"))
        self.assertLessEqual(result.proposed.late_jobs, result.original.late_jobs)

    def test_packed_to_packed_stays_dry_clean(self) -> None:
        trail = {"sku": "KIT-TRAIL", "contains": ["tree_nut"], "form": "packed"}
        cheese = {"sku": "KIT-CHEESE", "contains": ["milk"], "form": "packed"}
        result = plan(
            ticket(
                "kit_pack",
                [trail, cheese],
                [{"job_id": "J-1", "sku": "KIT-CHEESE", "cases": 12, "due": "18:00"}],
                last_sku="KIT-TRAIL",
            )
        )
        hop = result.original.slots[0].changeover
        self.assertEqual(hop.grade, "dry_clean")
        self.assertIn("tree_nut", hop.carryover)

    def test_kit_peanut_carryover_is_validated(self) -> None:
        trail = {"sku": "KIT-PB", "contains": ["peanut"], "form": "packed"}
        cheese = {"sku": "KIT-CHEESE", "contains": ["milk"], "form": "packed"}
        result = plan(
            ticket(
                "kit_pack",
                [trail, cheese],
                [{"job_id": "J-1", "sku": "KIT-CHEESE", "cases": 12, "due": "18:00"}],
                last_sku="KIT-PB",
            )
        )
        self.assertEqual(result.original.slots[0].changeover.grade, "validated_cip")

    def test_inconsistent_allergen_free_claim_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket(
                "bakery_shared",
                [{"sku": "BAD", "contains": ["milk"], "claims": ["allergen_free"], "form": "wet"}],
                [{"job_id": "J-1", "sku": "BAD", "cases": 1, "due": "18:00"}],
            )

    def test_gluten_free_cannot_contain_wheat(self) -> None:
        with self.assertRaises(ValueError):
            ticket(
                "bakery_shared",
                [{"sku": "BAD", "contains": ["wheat"], "claims": ["gluten_free"], "form": "wet"}],
                [{"job_id": "J-1", "sku": "BAD", "cases": 1, "due": "18:00"}],
            )

    def test_vegan_cannot_contain_milk(self) -> None:
        with self.assertRaises(ValueError):
            ticket(
                "dairy_fill",
                [{"sku": "BAD", "contains": ["milk"], "claims": ["vegan"], "form": "wet"}],
                [{"job_id": "J-1", "sku": "BAD", "cases": 1, "due": "18:00"}],
            )

    def test_unknown_sku_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket(
                "bakery_shared",
                [BAKERY_SKUS[1]],
                [{"job_id": "J-1", "sku": "NOPE", "cases": 1, "due": "18:00"}],
            )

    def test_unknown_last_sku_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket(
                "bakery_shared",
                [BAKERY_SKUS[1]],
                [{"job_id": "J-1", "sku": "WHITE-LOAF", "cases": 1, "due": "18:00"}],
                last_sku="GHOST",
            )

    def test_duplicate_job_id_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket(
                "bakery_shared",
                [BAKERY_SKUS[1]],
                [
                    {"job_id": "J-1", "sku": "WHITE-LOAF", "cases": 1, "due": "12:00"},
                    {"job_id": "J-1", "sku": "WHITE-LOAF", "cases": 1, "due": "18:00"},
                ],
            )

    def test_empty_jobs_fail_parse(self) -> None:
        with self.assertRaises(ValueError):
            Ticket.from_dict(
                {
                    "desk": {"id": "LINE-1", "preset": "bakery_shared"},
                    "skus": [BAKERY_SKUS[1]],
                    "jobs": [],
                }
            )

    def test_bad_clock_fails_parse(self) -> None:
        with self.assertRaises(ValueError):
            ticket(
                "bakery_shared",
                [BAKERY_SKUS[1]],
                [{"job_id": "J-1", "sku": "WHITE-LOAF", "cases": 1, "due": "25:00"}],
            )

    def test_grade_helper_continue_on_none(self) -> None:
        sku = Ticket.from_dict(
            {
                "desk": {"id": "LINE-1", "preset": "bakery_shared"},
                "skus": [BAKERY_SKUS[1]],
                "jobs": [{"job_id": "J-1", "sku": "WHITE-LOAF", "cases": 1, "due": "18:00"}],
            }
        ).skus[0]
        desk = ticket("bakery_shared", [BAKERY_SKUS[1]], [{"job_id": "J-1", "sku": "WHITE-LOAF", "cases": 1, "due": "18:00"}]).desk
        grade, carryover, added, tool_swap, notes = grade_changeover(None, sku, desk)
        self.assertEqual(grade, "continue")
        self.assertEqual(carryover, [])
        self.assertIn("wheat", added)
        self.assertFalse(tool_swap)
        self.assertTrue(notes)


if __name__ == "__main__":
    unittest.main()
