"""Typical blast cells, product families, and pack forms."""

from __future__ import annotations

from dataclasses import dataclass

HOLDS = ("qa_hold", "metal_detect", "allergen_flush", "cross_contam")
DISPOSITIONS = ("in_cell", "pulled", "dumped")
FAMILIES = ("poultry", "beef", "seafood", "veg", "bakery", "dairy", "cooked_rte")
FORMS = ("iqf_piece", "carton", "tote", "plate_block", "pallet")
STATUSES = ("ok", "watch", "ready", "wait", "hold", "late", "unsafe", "pulled", "dumped")
ACTIONS = ("wait", "stage_pull", "pull_now", "blocked", "queue", "dump") + DISPOSITIONS
STATUS_RANK = {
    "pulled": -1,
    "dumped": -1,
    "ok": 0,
    "watch": 1,
    "ready": 2,
    "wait": 3,
    "hold": 4,
    "late": 5,
    "unsafe": 6,
}

# FDA Food Code cook-chill windows (minutes).
HOT_WINDOW_MIN = 120  # 57°C → 21°C
COLD_WINDOW_MIN = 240  # 21°C → 5°C
TOTAL_WINDOW_MIN = 360
HOT_START_C = 57.0
HOT_END_C = 21.0
COLD_END_C = 5.0


@dataclass(frozen=True)
class Family:
    id: str
    name: str
    freeze_c: float
    water: float
    hygiene: str  # raw | produce | rte
    freeze_target_c: float
    chill_target_c: float

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "freeze_c": self.freeze_c,
            "water": self.water,
            "hygiene": self.hygiene,
            "freeze_target_c": self.freeze_target_c,
            "chill_target_c": self.chill_target_c,
        }


FAMILIES_SPEC: dict[str, Family] = {
    "poultry": Family("poultry", "Poultry (raw)", -1.7, 0.70, "raw", -18.0, 3.0),
    "beef": Family("beef", "Beef / pork (raw)", -1.5, 0.65, "raw", -18.0, 3.0),
    "seafood": Family("seafood", "Seafood (raw)", -2.2, 0.75, "raw", -18.0, 3.0),
    "veg": Family("veg", "Vegetables / fruit", -0.8, 0.90, "produce", -18.0, 3.0),
    "bakery": Family("bakery", "Bakery / dough", -4.0, 0.35, "rte", -18.0, 3.0),
    "dairy": Family("dairy", "Dairy", -0.6, 0.80, "rte", -18.0, 3.0),
    "cooked_rte": Family("cooked_rte", "Cooked ready-to-eat", -1.0, 0.70, "rte", -18.0, 3.0),
}


@dataclass(frozen=True)
class Form:
    id: str
    name: str
    tau0_min: float
    ref_mm: float
    exponent: float
    latent_min_per_mm: float

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "tau0_min": self.tau0_min,
            "ref_mm": self.ref_mm,
            "exponent": self.exponent,
            "latent_min_per_mm": self.latent_min_per_mm,
        }


FORMS_SPEC: dict[str, Form] = {
    "iqf_piece": Form("iqf_piece", "IQF pieces", 10.0, 15.0, 1.0, 0.4),
    "carton": Form("carton", "Carton / case", 70.0, 80.0, 1.5, 1.8),
    "tote": Form("tote", "Tote / crate", 140.0, 140.0, 1.6, 2.2),
    "plate_block": Form("plate_block", "Plate-freezer block", 180.0, 75.0, 2.0, 2.8),
    "pallet": Form("pallet", "Whole pallet core", 480.0, 400.0, 2.0, 3.5),
}


@dataclass(frozen=True)
class Cell:
    id: str
    name: str
    air_c: float
    slots: int
    watch_min: int
    overfreeze_min: int
    max_dwell_min: int
    door: str  # shared | racked | continuous
    mode: str  # freeze | chill

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "air_c": self.air_c,
            "slots": self.slots,
            "watch_min": self.watch_min,
            "overfreeze_min": self.overfreeze_min,
            "max_dwell_min": self.max_dwell_min,
            "door": self.door,
            "mode": self.mode,
        }


PRESETS: dict[str, Cell] = {
    "blast_std": Cell(
        id="blast_std",
        name="Standard blast cell",
        air_c=-35.0,
        slots=12,
        watch_min=20,
        overfreeze_min=90,
        max_dwell_min=24 * 60,
        door="shared",
        mode="freeze",
    ),
    "blast_deep": Cell(
        id="blast_deep",
        name="Deep blast cell",
        air_c=-40.0,
        slots=8,
        watch_min=15,
        overfreeze_min=60,
        max_dwell_min=18 * 60,
        door="shared",
        mode="freeze",
    ),
    "chill_cook": Cell(
        id="chill_cook",
        name="Blast chiller (cook-chill)",
        air_c=-5.0,
        slots=10,
        watch_min=15,
        overfreeze_min=30,
        max_dwell_min=6 * 60,
        door="racked",
        mode="chill",
    ),
    "spiral_iqf": Cell(
        id="spiral_iqf",
        name="Spiral IQF freezer",
        air_c=-40.0,
        slots=4,
        watch_min=5,
        overfreeze_min=20,
        max_dwell_min=2 * 60,
        door="continuous",
        mode="freeze",
    ),
    "plate_block": Cell(
        id="plate_block",
        name="Plate freezer",
        air_c=-35.0,
        slots=6,
        watch_min=20,
        overfreeze_min=60,
        max_dwell_min=12 * 60,
        door="racked",
        mode="freeze",
    ),
}


def get_preset(key: str) -> Cell:
    if key not in PRESETS:
        known = ", ".join(sorted(PRESETS))
        raise ValueError(f"Unknown ChillPull preset '{key}'. Known: {known}")
    return PRESETS[key]


def get_family(key: str) -> Family:
    if key not in FAMILIES_SPEC:
        known = ", ".join(FAMILIES)
        raise ValueError(f"Unknown family '{key}'. Known: {known}")
    return FAMILIES_SPEC[key]


def get_form(key: str) -> Form:
    if key not in FORMS_SPEC:
        known = ", ".join(FORMS)
        raise ValueError(f"Unknown form '{key}'. Known: {known}")
    return FORMS_SPEC[key]


def presets_payload() -> dict[str, object]:
    return {
        "cells": [PRESETS[key].as_dict() for key in sorted(PRESETS)],
        "families": [FAMILIES_SPEC[key].as_dict() for key in FAMILIES],
        "forms": [FORMS_SPEC[key].as_dict() for key in FORMS],
        "holds": list(HOLDS),
        "dispositions": list(DISPOSITIONS),
        "statuses": list(STATUSES),
        "actions": list(ACTIONS),
        "rule": (
            "Pull time is Newton's cooling to the freeze point, a Plank-style latent "
            "hold scaled by thickness and water fraction, then Newton's cooling to target. "
            "Cook-chill lots must pass 57°C→21°C in 120 min and 21°C→5°C in 240 min "
            "(FDA Food Code). Raw and RTE cannot share a cell. FIFO pallet slots fill "
            "the cell; overflow waits. A shared door does not add a time tax — pull "
            "ready lots together when you can. Overdue past the over-freeze window, or "
            "past max dwell, is LATE. Whole-pallet cores are slow; break down when you can."
        ),
    }
