"""Typical teardrop selective-rack beam and frame ratings.

Capacities are planning figures converted from common US charts (pounds per
beam pair, pounds per upright frame). They are not a manufacturer spec sheet
and are not a substitute for RMI / engineer sign-off.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


SIDE_CLEAR_MM = 75
WARN_UTIL = 0.90
UNEVEN_SHARE = 0.65


@dataclass(frozen=True)
class Beam:
    id: str
    name: str
    length_mm: int
    face_height_mm: int
    capacity_kg: float
    typical_pallets: int

    def as_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["kind"] = "beam"
        return data


@dataclass(frozen=True)
class Frame:
    id: str
    name: str
    height_mm: int
    depth_mm: int
    capacity_kg: float

    def as_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["kind"] = "frame"
        return data


BEAMS: dict[str, Beam] = {
    "beam_48_3": Beam("beam_48_3", "48 in × 3 in teardrop", 1219, 76, 2722, 1),
    "beam_96_3": Beam("beam_96_3", "96 in × 3 in teardrop", 2438, 76, 907, 2),
    "beam_96_4p5": Beam("beam_96_4p5", "96 in × 4.5 in teardrop", 2438, 114, 2359, 2),
    "beam_108_4": Beam("beam_108_4", "108 in × 4 in teardrop", 2743, 102, 1406, 2),
    "beam_108_5": Beam("beam_108_5", "108 in × 5 in teardrop", 2743, 127, 2449, 2),
    "beam_120_5p5": Beam("beam_120_5p5", "120 in × 5.5 in teardrop", 3048, 140, 2631, 2),
    "beam_144_5": Beam("beam_144_5", "144 in × 5 in teardrop", 3658, 127, 1361, 3),
    "beam_144_6": Beam("beam_144_6", "144 in × 6 in teardrop", 3658, 152, 2812, 3),
}

FRAMES: dict[str, Frame] = {
    "frame_96_42": Frame("frame_96_42", "96 in / 42 in upright", 2438, 1067, 7711),
    "frame_120_42": Frame("frame_120_42", "120 in / 42 in upright", 3048, 1067, 7711),
    "frame_144_42": Frame("frame_144_42", "144 in / 42 in upright", 3658, 1067, 9525),
    "frame_192_42": Frame("frame_192_42", "192 in / 42 in upright", 4877, 1067, 9525),
    "frame_144_48": Frame("frame_144_48", "144 in / 48 in upright", 3658, 1219, 9525),
    "frame_192_48": Frame("frame_192_48", "192 in / 48 in upright", 4877, 1219, 9525),
}


def beam_occupancy_factor(pallet_count: int) -> float:
    """Chart includes 12.5% impact for two pallets side by side.

    One pallet on a shelf is a point load (×0.90). Three-wide is ×0.95.
    """
    if pallet_count <= 0:
        return 1.0
    if pallet_count == 1:
        return 0.90
    if pallet_count == 3:
        return 0.95
    return 1.0


def frame_spacing_factor(max_gap_mm: int) -> float:
    """Upright capacity falls as the largest clear beam spacing grows.

    Planning bands, not a particular column chart. ≤1500 mm is full rating.
    """
    if max_gap_mm <= 1500:
        return 1.0
    if max_gap_mm <= 2100:
        return 0.85
    if max_gap_mm <= 2700:
        return 0.70
    return 0.55


def get_beam(payload: dict) -> Beam:
    if payload.get("beam_preset"):
        key = str(payload["beam_preset"])
        if key not in BEAMS:
            known = ", ".join(sorted(BEAMS))
            raise ValueError(f"Unknown beam preset '{key}'. Known: {known}")
        preset = BEAMS[key]
        overrides = {
            field: payload[field]
            for field in ("beam_length_mm", "beam_face_height_mm", "beam_capacity_kg")
            if field in payload and payload[field] is not None
        }
        if not overrides:
            return preset
        return Beam(
            id=preset.id,
            name=str(payload.get("beam_name") or preset.name),
            length_mm=int(overrides.get("beam_length_mm", preset.length_mm)),
            face_height_mm=int(overrides.get("beam_face_height_mm", preset.face_height_mm)),
            capacity_kg=float(overrides.get("beam_capacity_kg", preset.capacity_kg)),
            typical_pallets=preset.typical_pallets,
        )
    required = ("beam_length_mm", "beam_face_height_mm", "beam_capacity_kg")
    missing = [key for key in required if key not in payload]
    if missing:
        raise ValueError(f"Custom beam missing: {', '.join(missing)}")
    return Beam(
        id="custom",
        name=str(payload.get("beam_name") or "Custom beam pair"),
        length_mm=int(payload["beam_length_mm"]),
        face_height_mm=int(payload["beam_face_height_mm"]),
        capacity_kg=float(payload["beam_capacity_kg"]),
        typical_pallets=int(payload.get("pallets_per_level") or 2),
    )


def get_frame(payload: dict) -> Frame:
    if payload.get("frame_preset"):
        key = str(payload["frame_preset"])
        if key not in FRAMES:
            known = ", ".join(sorted(FRAMES))
            raise ValueError(f"Unknown frame preset '{key}'. Known: {known}")
        preset = FRAMES[key]
        overrides = {
            field: payload[field]
            for field in ("frame_height_mm", "frame_depth_mm", "frame_capacity_kg")
            if field in payload and payload[field] is not None
        }
        if not overrides:
            return preset
        return Frame(
            id=preset.id,
            name=str(payload.get("frame_name") or preset.name),
            height_mm=int(overrides.get("frame_height_mm", preset.height_mm)),
            depth_mm=int(overrides.get("frame_depth_mm", preset.depth_mm)),
            capacity_kg=float(overrides.get("frame_capacity_kg", preset.capacity_kg)),
        )
    required = ("frame_height_mm", "frame_depth_mm", "frame_capacity_kg")
    missing = [key for key in required if key not in payload]
    if missing:
        raise ValueError(f"Custom frame missing: {', '.join(missing)}")
    return Frame(
        id="custom",
        name=str(payload.get("frame_name") or "Custom upright frame"),
        height_mm=int(payload["frame_height_mm"]),
        depth_mm=int(payload["frame_depth_mm"]),
        capacity_kg=float(payload["frame_capacity_kg"]),
    )


def presets_payload() -> dict[str, object]:
    return {
        "beams": [BEAMS[key].as_dict() for key in sorted(BEAMS)],
        "frames": [FRAMES[key].as_dict() for key in sorted(FRAMES)],
        "rule": (
            "Beam rating is per pair, per level, uniformly distributed. "
            "Frame rating is the sum of beam levels (floor pallets sit on the slab). "
            "One pallet on a shelf ×0.90; three-wide ×0.95. "
            "Largest beam spacing ≤1500 mm keeps the full frame rating."
        ),
    }
