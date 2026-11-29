from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from racksafe.check import check
from racksafe.catalog import beam_occupancy_factor, frame_spacing_factor
from racksafe.model import Bay

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def load_example(name: str) -> Bay:
    payload = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    return Bay.from_dict(payload)


class CatalogTests(unittest.TestCase):
    def test_occupancy_factors(self) -> None:
        self.assertEqual(beam_occupancy_factor(1), 0.90)
        self.assertEqual(beam_occupancy_factor(2), 1.0)
        self.assertEqual(beam_occupancy_factor(3), 0.95)

    def test_spacing_bands(self) -> None:
        self.assertEqual(frame_spacing_factor(1200), 1.0)
        self.assertEqual(frame_spacing_factor(1500), 1.0)
        self.assertEqual(frame_spacing_factor(1800), 0.85)
        self.assertEqual(frame_spacing_factor(2400), 0.70)
        self.assertEqual(frame_spacing_factor(3000), 0.55)


class ExampleTests(unittest.TestCase):
    def test_two_wide_ok_fits(self) -> None:
        result = check(load_example("two-wide-ok.json"))
        self.assertEqual(result.status, "ok")
        self.assertTrue(result.all_ok)
        self.assertEqual(result.frame_used_kg, 2400)
        self.assertEqual(len(result.levels), 3)
        self.assertAlmostEqual(result.worst_beam_util, 800 / 2359, places=4)
        self.assertEqual(result.frame_spacing_factor, 1.0)
        for level in result.levels:
            self.assertEqual(level.status, "ok")
            self.assertEqual(level.pallet_count, 2)
            self.assertEqual(level.opening_mm, 1106 if level.id != "L3" else 1800)
            self.assertEqual(level.needed_height_mm, 1050)
            self.assertEqual(level.placements[0].x_mm, 75)
            self.assertEqual(level.placements[1].x_mm, 1166)
            self.assertEqual(level.max_overhang_mm, 76)

    def test_frame_overloaded_while_beams_pass(self) -> None:
        result = check(load_example("frame-overloaded.json"))
        self.assertEqual(result.status, "fail")
        self.assertFalse(result.all_ok)
        self.assertEqual(result.frame_used_kg, 8000)
        self.assertEqual(result.frame_capacity_kg, 7711)
        for level in result.levels:
            self.assertEqual(level.status, "ok")
            self.assertLess(level.beam_util, 1.0)
        self.assertTrue(any("Frame" in note for note in result.notes))

    def test_shallow_beam_fails_pair_rating(self) -> None:
        result = check(load_example("shallow-beam.json"))
        self.assertEqual(result.status, "fail")
        self.assertGreater(result.levels[0].weight_kg, result.levels[0].beam_capacity_kg)
        self.assertTrue(any("Beam" in note for note in result.levels[0].notes))

    def test_too_tall_fails_opening(self) -> None:
        result = check(load_example("too-tall.json"))
        self.assertEqual(result.status, "fail")
        first = result.levels[0]
        self.assertGreater(first.needed_height_mm, first.opening_mm)
        self.assertTrue(any("opening" in note for note in first.notes))

    def test_floor_load_is_not_on_the_frame(self) -> None:
        result = check(load_example("floor-and-beams.json"))
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.frame_used_kg, 1600)
        self.assertEqual(result.levels[0].on_floor, True)
        self.assertEqual(result.levels[0].weight_kg, 1200)
        self.assertEqual(result.levels[0].beam_capacity_kg, 0)
        self.assertTrue(any("slab" in note for note in result.notes))


class GeometryTests(unittest.TestCase):
    def test_single_pallet_derates_beam(self) -> None:
        bay = Bay.from_dict(
            {
                "bay": {
                    "id": "P1",
                    "beam_preset": "beam_96_4p5",
                    "frame_preset": "frame_192_42",
                    "pallets_per_level": 2,
                },
                "levels": [
                    {
                        "id": "L1",
                        "beam_height_mm": 200,
                        "pallets": [
                            {
                                "sku": "ONE",
                                "face_mm": 1016,
                                "depth_mm": 1219,
                                "height_mm": 800,
                                "weight_kg": 2200,
                                "quantity": 1,
                            }
                        ],
                    }
                ],
            }
        )
        result = check(bay)
        self.assertAlmostEqual(result.levels[0].occupancy_factor, 0.90)
        self.assertAlmostEqual(result.levels[0].beam_capacity_kg, 2359 * 0.90)
        self.assertEqual(result.status, "fail")

    def test_three_wide_uses_ninety_five(self) -> None:
        bay = Bay.from_dict(
            {
                "bay": {
                    "id": "P3",
                    "beam_preset": "beam_144_6",
                    "frame_preset": "frame_192_48",
                    "pallets_per_level": 3,
                },
                "levels": [
                    {
                        "id": "L1",
                        "beam_height_mm": 200,
                        "pallets": [
                            {
                                "sku": "EUR",
                                "face_mm": 800,
                                "depth_mm": 1200,
                                "height_mm": 800,
                                "weight_kg": 400,
                                "quantity": 3,
                            }
                        ],
                    }
                ],
            }
        )
        result = check(bay)
        self.assertEqual(result.status, "ok")
        self.assertAlmostEqual(result.levels[0].occupancy_factor, 0.95)
        self.assertEqual(result.levels[0].pallet_count, 3)

    def test_turn_lets_48_face_fit_depth_first(self) -> None:
        payload = {
            "bay": {
                "id": "TURN",
                "beam_preset": "beam_96_4p5",
                "frame_preset": "frame_192_42",
                "pallets_per_level": 2,
                "allow_turn": True,
            },
            "levels": [
                {
                    "id": "L1",
                    "beam_height_mm": 200,
                    "pallets": [
                        {
                            "sku": "GMA",
                            "face_mm": 1219,
                            "depth_mm": 1016,
                            "height_mm": 800,
                            "weight_kg": 300,
                            "quantity": 2,
                        }
                    ],
                }
            ],
        }
        turned = check(Bay.from_dict(payload))
        stuck = check(Bay.from_dict({**payload, "bay": {**payload["bay"], "allow_turn": False}}))
        self.assertTrue(turned.all_ok)
        self.assertTrue(turned.levels[0].placements[0].turned)
        self.assertFalse(stuck.all_ok)

    def test_wide_gap_derates_frame(self) -> None:
        bay = Bay.from_dict(
            {
                "bay": {
                    "id": "GAP",
                    "beam_preset": "beam_96_4p5",
                    "frame_preset": "frame_192_42",
                    "pallets_per_level": 2,
                },
                "levels": [
                    {
                        "id": "L1",
                        "beam_height_mm": 200,
                        "pallets": [
                            {
                                "sku": "A",
                                "face_mm": 1016,
                                "depth_mm": 1219,
                                "height_mm": 800,
                                "weight_kg": 400,
                                "quantity": 2,
                            }
                        ],
                    },
                    {
                        "id": "L2",
                        "beam_height_mm": 2600,
                        "pallets": [
                            {
                                "sku": "B",
                                "face_mm": 1016,
                                "depth_mm": 1219,
                                "height_mm": 800,
                                "weight_kg": 400,
                                "quantity": 2,
                            }
                        ],
                    },
                ],
            }
        )
        result = check(bay)
        self.assertEqual(result.frame_spacing_mm, 2400)
        self.assertEqual(result.frame_spacing_factor, 0.70)
        self.assertAlmostEqual(result.frame_capacity_kg, 9525 * 0.70)
        self.assertEqual(result.status, "warn")

    def test_uneven_shelf_warns(self) -> None:
        bay = Bay.from_dict(
            {
                "bay": {
                    "id": "UNEVEN",
                    "beam_preset": "beam_96_4p5",
                    "frame_preset": "frame_192_42",
                    "pallets_per_level": 2,
                },
                "levels": [
                    {
                        "id": "L1",
                        "beam_height_mm": 200,
                        "pallets": [
                            {
                                "sku": "HEAVY",
                                "face_mm": 1016,
                                "depth_mm": 1219,
                                "height_mm": 800,
                                "weight_kg": 900,
                                "quantity": 1,
                            },
                            {
                                "sku": "LIGHT",
                                "face_mm": 1016,
                                "depth_mm": 1219,
                                "height_mm": 800,
                                "weight_kg": 100,
                                "quantity": 1,
                            },
                        ],
                    }
                ],
            }
        )
        result = check(bay)
        self.assertTrue(result.levels[0].uneven)
        self.assertEqual(result.status, "warn")

    def test_too_many_pallets_fail(self) -> None:
        bay = Bay.from_dict(
            {
                "bay": {
                    "id": "FULL",
                    "beam_preset": "beam_96_4p5",
                    "frame_preset": "frame_192_42",
                    "pallets_per_level": 2,
                },
                "levels": [
                    {
                        "id": "L1",
                        "beam_height_mm": 200,
                        "pallets": [
                            {
                                "sku": "A",
                                "face_mm": 600,
                                "depth_mm": 1000,
                                "height_mm": 400,
                                "weight_kg": 100,
                                "quantity": 3,
                            }
                        ],
                    }
                ],
            }
        )
        result = check(bay)
        self.assertEqual(result.status, "fail")
        self.assertTrue(any("3 pallets" in note for note in result.levels[0].notes))

    def test_rejects_duplicate_level_ids(self) -> None:
        with self.assertRaises(ValueError):
            Bay.from_dict(
                {
                    "bay": {
                        "id": "X",
                        "beam_preset": "beam_96_4p5",
                        "frame_preset": "frame_192_42",
                    },
                    "levels": [
                        {"id": "L1", "beam_height_mm": 200, "pallets": []},
                        {"id": "L1", "beam_height_mm": 800, "pallets": []},
                    ],
                }
            )

    def test_rejects_empty_bay(self) -> None:
        with self.assertRaises(ValueError):
            Bay.from_dict(
                {
                    "bay": {
                        "id": "X",
                        "beam_preset": "beam_96_4p5",
                        "frame_preset": "frame_192_42",
                    },
                    "levels": [],
                }
            )


if __name__ == "__main__":
    unittest.main()
