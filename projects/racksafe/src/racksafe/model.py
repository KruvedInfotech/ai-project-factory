"""Bay input types."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .catalog import Beam, Frame, get_beam, get_frame


@dataclass(frozen=True)
class PalletSpec:
    sku: str
    face_mm: int
    depth_mm: int
    height_mm: int
    weight_kg: float
    quantity: int = 1

    def validate(self) -> None:
        if not self.sku.strip():
            raise ValueError("Each pallet needs a sku")
        if min(self.face_mm, self.depth_mm, self.height_mm) <= 0:
            raise ValueError(f"Pallet '{self.sku}' dimensions must be positive")
        if self.weight_kg < 0:
            raise ValueError(f"Pallet '{self.sku}' weight cannot be negative")
        if self.quantity < 1:
            raise ValueError(f"Pallet '{self.sku}' quantity must be at least 1")

    def expand(self) -> list[PalletSpec]:
        return [
            PalletSpec(
                sku=self.sku,
                face_mm=self.face_mm,
                depth_mm=self.depth_mm,
                height_mm=self.height_mm,
                weight_kg=self.weight_kg,
                quantity=1,
            )
            for _ in range(self.quantity)
        ]


@dataclass
class Level:
    id: str
    beam_height_mm: int
    pallets: list[PalletSpec] = field(default_factory=list)
    on_floor: bool = False

    def validate(self) -> None:
        if not self.id.strip():
            raise ValueError("Each level needs an id")
        if self.beam_height_mm < 0:
            raise ValueError(f"Level '{self.id}' beam height cannot be negative")
        if self.on_floor and self.beam_height_mm != 0:
            raise ValueError(f"Floor level '{self.id}' must sit at beam height 0")
        if not self.on_floor and self.beam_height_mm == 0:
            raise ValueError(f"Level '{self.id}' at 0 mm must be marked on_floor")
        seen: set[str] = set()
        for pallet in self.pallets:
            pallet.validate()
            if pallet.sku in seen:
                raise ValueError(f"Duplicate sku '{pallet.sku}' on level '{self.id}'")
            seen.add(pallet.sku)

    def expand(self) -> list[PalletSpec]:
        pieces: list[PalletSpec] = []
        for pallet in self.pallets:
            pieces.extend(pallet.expand())
        return pieces


@dataclass
class Bay:
    id: str
    beam: Beam
    frame: Frame
    levels: list[Level]
    pallets_per_level: int = 2
    sprinkler_clearance_mm: int = 457
    lift_clearance_mm: int = 150
    max_overhang_mm: int = 76
    allow_turn: bool = True

    def validate(self) -> None:
        if not self.id.strip():
            raise ValueError("Bay needs an id")
        if self.beam.length_mm <= 0 or self.beam.face_height_mm <= 0 or self.beam.capacity_kg <= 0:
            raise ValueError("Beam length, face height, and capacity must be positive")
        if self.frame.height_mm <= 0 or self.frame.depth_mm <= 0 or self.frame.capacity_kg <= 0:
            raise ValueError("Frame height, depth, and capacity must be positive")
        if self.pallets_per_level not in (1, 2, 3):
            raise ValueError("pallets_per_level must be 1, 2, or 3")
        if min(self.sprinkler_clearance_mm, self.lift_clearance_mm, self.max_overhang_mm) < 0:
            raise ValueError("Clearances and max overhang cannot be negative")
        if not self.levels:
            raise ValueError("Bay has no levels")
        seen: set[str] = set()
        heights: list[int] = []
        floor_count = 0
        for index, level in enumerate(self.levels):
            level.validate()
            if level.id in seen:
                raise ValueError(f"Duplicate level id '{level.id}'")
            seen.add(level.id)
            if level.on_floor:
                floor_count += 1
                if index != 0:
                    raise ValueError("Floor storage must be the first level")
            if heights and level.beam_height_mm <= heights[-1]:
                raise ValueError("Level beam heights must increase")
            heights.append(level.beam_height_mm)
            if not level.on_floor and level.beam_height_mm >= self.frame.height_mm:
                raise ValueError(f"Level '{level.id}' sits at or above the frame")
        if floor_count > 1:
            raise ValueError("Bay can have only one floor level")

    def beam_levels(self) -> list[Level]:
        return [level for level in self.levels if not level.on_floor]

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Bay:
        raw_bay = payload.get("bay")
        if not isinstance(raw_bay, dict):
            raise ValueError("Payload needs a bay object")
        levels = []
        for raw in payload.get("levels") or []:
            pallets = [
                PalletSpec(
                    sku=str(item.get("sku", "")).strip(),
                    face_mm=int(item["face_mm"]),
                    depth_mm=int(item["depth_mm"]),
                    height_mm=int(item["height_mm"]),
                    weight_kg=float(item["weight_kg"]),
                    quantity=int(item.get("quantity", 1)),
                )
                for item in raw.get("pallets") or []
            ]
            on_floor = bool(raw.get("on_floor", False))
            height = int(raw.get("beam_height_mm", 0 if on_floor else -1))
            levels.append(
                Level(
                    id=str(raw.get("id", "")).strip(),
                    beam_height_mm=height,
                    pallets=pallets,
                    on_floor=on_floor,
                )
            )
        bay = cls(
            id=str(raw_bay.get("id", "")).strip(),
            beam=get_beam(raw_bay),
            frame=get_frame(raw_bay),
            levels=levels,
            pallets_per_level=int(raw_bay.get("pallets_per_level", 2)),
            sprinkler_clearance_mm=int(raw_bay.get("sprinkler_clearance_mm", 457)),
            lift_clearance_mm=int(raw_bay.get("lift_clearance_mm", 150)),
            max_overhang_mm=int(raw_bay.get("max_overhang_mm", 76)),
            allow_turn=bool(raw_bay.get("allow_turn", True)),
        )
        bay.validate()
        return bay
