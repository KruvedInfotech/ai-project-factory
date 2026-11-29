"""Human-readable bay reports."""

from __future__ import annotations

from .check import CheckResult


def text_report(result: CheckResult) -> str:
    beam = result.beam
    frame = result.frame
    stamp = {"ok": "OK", "warn": "WARN", "fail": "FAIL"}[result.status]
    lines = [
        f"RackSafe — bay {result.bay_id}  [{stamp}]",
        f"Beams: {beam['name']}  |  {beam['length_mm']} mm span  |  "
        f"{beam['face_height_mm']} mm face  |  {beam['capacity_kg']:g} kg/pair",
        f"Frame: {frame['name']}  |  {frame['height_mm']} x {frame['depth_mm']} mm  |  "
        f"{frame['capacity_kg']:g} kg",
        f"Pallets/level: {result.pallets_per_level}  |  "
        f"lift {result.lift_clearance_mm} mm  |  sprinkler {result.sprinkler_clearance_mm} mm",
        "",
        f"{'Level':<10} {'z':>5} {'n':>3} {'kg':>8} {'beam%':>7} {'open':>6} {'need':>6}  notes",
        "-" * 88,
    ]
    for level in result.levels:
        kind = "floor" if level.on_floor else "beam"
        beam_pct = "  slab" if level.on_floor else f"{level.beam_util:6.1%}"
        note = "; ".join(level.notes) if level.notes else kind
        lines.append(
            f"{level.id:<10} {level.beam_height_mm:>5} {level.pallet_count:>3} "
            f"{level.weight_kg:>8.1f} {beam_pct:>7} {level.opening_mm:>6} "
            f"{level.needed_height_mm:>6}  {note}"
        )
    lines.append("")
    lines.append(
        f"Frame: {result.frame_used_kg:.1f} kg / {result.frame_capacity_kg:.1f} kg  "
        f"({result.frame_util:.1%})  unbraced {result.frame_spacing_mm} mm  "
        f"factor {result.frame_spacing_factor:.2f}"
    )
    lines.append(f"Worst beam: {result.worst_beam_util:.1%}")
    if result.notes:
        lines.append("")
        lines.append("Bay notes:")
        for note in result.notes:
            lines.append(f"  - {note}")
    return "\n".join(lines) + "\n"
