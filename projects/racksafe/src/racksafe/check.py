"""Check a selective-rack bay: geometry, beam pair, and upright frame."""

from __future__ import annotations

from dataclasses import dataclass, field

from .catalog import (
    SIDE_CLEAR_MM,
    UNEVEN_SHARE,
    WARN_UTIL,
    beam_occupancy_factor,
    frame_spacing_factor,
)
from .model import Bay, Level, PalletSpec


def _worst(*statuses: str) -> str:
    if "fail" in statuses:
        return "fail"
    if "warn" in statuses:
        return "warn"
    return "ok"


@dataclass
class Placement:
    sku: str
    level_id: str
    x_mm: int
    beam_height_mm: int
    face_mm: int
    depth_mm: int
    height_mm: int
    weight_kg: float
    turned: bool
    overhang_mm: int
    on_floor: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "sku": self.sku,
            "level_id": self.level_id,
            "x_mm": self.x_mm,
            "beam_height_mm": self.beam_height_mm,
            "face_mm": self.face_mm,
            "depth_mm": self.depth_mm,
            "height_mm": self.height_mm,
            "weight_kg": self.weight_kg,
            "turned": self.turned,
            "overhang_mm": self.overhang_mm,
            "on_floor": self.on_floor,
        }


@dataclass
class LevelResult:
    id: str
    beam_height_mm: int
    on_floor: bool
    pallet_count: int
    weight_kg: float
    occupancy_factor: float
    beam_capacity_kg: float
    beam_util: float
    opening_mm: int
    needed_height_mm: int
    max_overhang_mm: int
    face_used_mm: int
    span_mm: int
    uneven: bool
    status: str
    notes: list[str] = field(default_factory=list)
    placements: list[Placement] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "beam_height_mm": self.beam_height_mm,
            "on_floor": self.on_floor,
            "pallet_count": self.pallet_count,
            "weight_kg": round(self.weight_kg, 3),
            "occupancy_factor": self.occupancy_factor,
            "beam_capacity_kg": round(self.beam_capacity_kg, 3),
            "beam_util": round(self.beam_util, 4),
            "opening_mm": self.opening_mm,
            "needed_height_mm": self.needed_height_mm,
            "max_overhang_mm": self.max_overhang_mm,
            "face_used_mm": self.face_used_mm,
            "span_mm": self.span_mm,
            "uneven": self.uneven,
            "status": self.status,
            "notes": list(self.notes),
            "placements": [item.as_dict() for item in self.placements],
        }


@dataclass
class CheckResult:
    bay_id: str
    beam: dict[str, object]
    frame: dict[str, object]
    pallets_per_level: int
    levels: list[LevelResult]
    frame_used_kg: float
    frame_capacity_kg: float
    frame_spacing_mm: int
    frame_spacing_factor: float
    frame_util: float
    worst_beam_util: float
    sprinkler_clearance_mm: int
    lift_clearance_mm: int
    max_overhang_mm: int
    status: str
    notes: list[str] = field(default_factory=list)

    @property
    def all_ok(self) -> bool:
        return self.status != "fail"

    def as_dict(self) -> dict[str, object]:
        return {
            "bay_id": self.bay_id,
            "beam": self.beam,
            "frame": self.frame,
            "pallets_per_level": self.pallets_per_level,
            "all_ok": self.all_ok,
            "status": self.status,
            "frame_used_kg": round(self.frame_used_kg, 3),
            "frame_capacity_kg": round(self.frame_capacity_kg, 3),
            "frame_spacing_mm": self.frame_spacing_mm,
            "frame_spacing_factor": self.frame_spacing_factor,
            "frame_util": round(self.frame_util, 4),
            "worst_beam_util": round(self.worst_beam_util, 4),
            "sprinkler_clearance_mm": self.sprinkler_clearance_mm,
            "lift_clearance_mm": self.lift_clearance_mm,
            "max_overhang_mm": self.max_overhang_mm,
            "levels": [level.as_dict() for level in self.levels],
            "notes": list(self.notes),
        }


def check(bay: Bay) -> CheckResult:
    bay.validate()
    level_results = [_check_level(bay, level) for level in bay.levels]
    beam_weights = [item.weight_kg for item in level_results if not item.on_floor]
    frame_used = sum(beam_weights)
    spacing = _max_beam_gap(bay)
    spacing_factor = frame_spacing_factor(spacing)
    frame_cap = bay.frame.capacity_kg * spacing_factor
    frame_util = frame_used / frame_cap if frame_cap else 0.0
    notes: list[str] = []
    status = _worst(*(item.status for item in level_results))

    if frame_used > frame_cap + 1e-9:
        notes.append(
            f"Frame {frame_used:.0f} kg exceeds rating {frame_cap:.0f} kg "
            f"(spacing {spacing} mm, factor {spacing_factor:.2f})"
        )
        status = "fail"
    elif frame_util >= WARN_UTIL:
        notes.append(f"Frame at {frame_util:.0%} of rating")
        status = _worst(status, "warn")

    if spacing_factor < 1.0:
        notes.append(
            f"Largest beam spacing {spacing} mm derates the frame to {spacing_factor:.0%}"
        )
        status = _worst(status, "warn")

    floor_kg = sum(item.weight_kg for item in level_results if item.on_floor)
    if floor_kg:
        notes.append(f"Floor load {floor_kg:.0f} kg sits on the slab, not the frame")

    beam_utils = [item.beam_util for item in level_results if not item.on_floor]
    return CheckResult(
        bay_id=bay.id,
        beam=bay.beam.as_dict(),
        frame=bay.frame.as_dict(),
        pallets_per_level=bay.pallets_per_level,
        levels=level_results,
        frame_used_kg=frame_used,
        frame_capacity_kg=frame_cap,
        frame_spacing_mm=spacing,
        frame_spacing_factor=spacing_factor,
        frame_util=frame_util,
        worst_beam_util=max(beam_utils) if beam_utils else 0.0,
        sprinkler_clearance_mm=bay.sprinkler_clearance_mm,
        lift_clearance_mm=bay.lift_clearance_mm,
        max_overhang_mm=bay.max_overhang_mm,
        status=status,
        notes=notes,
    )


def _max_beam_gap(bay: Bay) -> int:
    heights = [0, *[level.beam_height_mm for level in bay.beam_levels()]]
    return max(heights[i] - heights[i - 1] for i in range(1, len(heights))) if len(heights) > 1 else 0


def _check_level(bay: Bay, level: Level) -> LevelResult:
    pieces = level.expand()
    notes: list[str] = []
    status = "ok"
    poses: list[tuple[PalletSpec, int, int, bool, int]] = []
    for piece in pieces:
        pose = _pick_pose(piece, bay)
        if pose is None:
            notes.append(f"{piece.sku} is deeper than the frame even with {bay.max_overhang_mm} mm overhang")
            status = "fail"
            poses.append((piece, piece.face_mm, piece.depth_mm, False, max(0, (piece.depth_mm - bay.frame.depth_mm) // 2)))
        else:
            poses.append((piece, *pose))

    count = len(pieces)
    if count > bay.pallets_per_level:
        notes.append(f"{count} pallets on a {bay.pallets_per_level}-wide shelf")
        status = "fail"

    face_used = sum(face for _, face, _, _, _ in poses)
    gaps = (count + 1) * SIDE_CLEAR_MM if count else 0
    span_needed = face_used + gaps
    if count and span_needed > bay.beam.length_mm:
        notes.append(f"Faces need {span_needed} mm; beam span is {bay.beam.length_mm} mm")
        status = "fail"

    opening = _opening_mm(bay, level)
    tallest = max((piece.height_mm for piece in pieces), default=0)
    needed = tallest + bay.lift_clearance_mm if pieces else 0
    if needed > opening:
        notes.append(f"Load needs {needed} mm opening; {opening} mm is clear")
        status = "fail"

    weight = sum(piece.weight_kg for piece in pieces)
    max_share = 0.0
    if weight > 0 and count:
        max_share = max(piece.weight_kg for piece in pieces) / weight
    uneven = count >= 2 and max_share > UNEVEN_SHARE
    if uneven:
        notes.append(f"Uneven shelf: heaviest pallet is {max_share:.0%} of the level")
        status = _worst(status, "warn")

    factor = 1.0 if level.on_floor or count == 0 else beam_occupancy_factor(count)
    beam_cap = 0.0 if level.on_floor else bay.beam.capacity_kg * factor
    beam_util = 0.0 if level.on_floor or beam_cap <= 0 else weight / beam_cap
    if not level.on_floor and weight > beam_cap + 1e-9:
        notes.append(f"Beam {weight:.0f} kg exceeds rating {beam_cap:.0f} kg (occupancy ×{factor:.2f})")
        status = "fail"
    elif not level.on_floor and beam_util >= WARN_UTIL:
        notes.append(f"Beam at {beam_util:.0%} of rating")
        status = _worst(status, "warn")

    overhangs = [overhang for _, _, _, _, overhang in poses]
    max_overhang = max(overhangs) if overhangs else 0

    placements = _place(level, poses)
    return LevelResult(
        id=level.id,
        beam_height_mm=level.beam_height_mm,
        on_floor=level.on_floor,
        pallet_count=count,
        weight_kg=weight,
        occupancy_factor=factor,
        beam_capacity_kg=beam_cap,
        beam_util=beam_util,
        opening_mm=opening,
        needed_height_mm=needed,
        max_overhang_mm=max_overhang,
        face_used_mm=face_used,
        span_mm=span_needed,
        uneven=uneven,
        status=status,
        notes=notes,
        placements=placements,
    )


def _pick_pose(piece: PalletSpec, bay: Bay) -> tuple[int, int, bool, int] | None:
    options = [(piece.face_mm, piece.depth_mm, False)]
    if bay.allow_turn and piece.face_mm != piece.depth_mm:
        options.append((piece.depth_mm, piece.face_mm, True))
    legal: list[tuple[int, int, bool, int]] = []
    for face, depth, turned in options:
        overhang = max(0, (depth - bay.frame.depth_mm) // 2)
        if overhang <= bay.max_overhang_mm:
            legal.append((face, depth, turned, overhang))
    if not legal:
        return None
    # Narrower face first so two-wide and three-wide shelves still fit the span.
    legal.sort(key=lambda item: (item[0], item[2], item[3]))
    return legal[0]


def _opening_mm(bay: Bay, level: Level) -> int:
    next_height: int | None = None
    found = False
    for other in bay.levels:
        if other.id == level.id:
            found = True
            continue
        if found:
            next_height = other.beam_height_mm
            break
    if next_height is None:
        return max(0, bay.frame.height_mm - bay.sprinkler_clearance_mm - level.beam_height_mm)
    return max(0, next_height - bay.beam.face_height_mm - level.beam_height_mm)


def _place(level: Level, poses: list[tuple[PalletSpec, int, int, bool, int]]) -> list[Placement]:
    x = SIDE_CLEAR_MM
    placed: list[Placement] = []
    for piece, face, depth, turned, overhang in poses:
        placed.append(
            Placement(
                sku=piece.sku,
                level_id=level.id,
                x_mm=x,
                beam_height_mm=level.beam_height_mm,
                face_mm=face,
                depth_mm=depth,
                height_mm=piece.height_mm,
                weight_kg=piece.weight_kg,
                turned=turned,
                overhang_mm=overhang,
                on_floor=level.on_floor,
            )
        )
        x += face + SIDE_CLEAR_MM
    return placed
