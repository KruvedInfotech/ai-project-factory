"""Human-readable allergen changeover reports."""

from __future__ import annotations

from .plan import PlanResult, Sequence

STAMP = {"ok": "OK", "clean": "CLEAN", "hold": "HOLD"}


def _sequence_table(seq: Sequence, title: str) -> list[str]:
    lines = [
        title,
        f"{'Job':<8} {'SKU':<14} {'From':<14} {'Grade':<16} {'Min':>4} "
        f"{'Start':<7} {'End':<7} {'Due':<7} {'Carryover'}",
        "-" * 108,
    ]
    for slot in seq.slots:
        change = slot.changeover
        carry = ",".join(change.carryover) if change.carryover else "—"
        due = slot.due or "—"
        late = " LATE" if slot.late else ""
        swab = " SWAB" if change.swab else ""
        lines.append(
            f"{slot.job_id:<8} {slot.sku:<14} {(change.from_sku or '—'):<14} "
            f"{change.grade:<16} {change.minutes:>4} {slot.start:<7} {slot.end:<7} "
            f"{due:<7} {carry}{swab}{late}"
        )
    lines.append(
        f"CIP {seq.cip_minutes} min  |  allergen cleans {seq.allergen_cleans}  |  "
        f"swab {seq.swab_holds}  |  late {seq.late_jobs}  |  finish {seq.finish}  |  "
        f"{STAMP[seq.status]}"
    )
    return lines


def text_report(result: PlanResult) -> str:
    desk = result.desk
    stamp = STAMP[result.status]
    as_of = desk["as_of"] or "—"
    last = desk["last_sku"] or "clean line"
    lines = [
        f"MixRule — {desk['id']}  [{stamp}]",
        f"Preset: {desk['preset'] or desk['name']}  |  as-of {as_of}  |  "
        f"last {last}  |  shift {desk['shift_start']}",
        "",
    ]
    lines.extend(_sequence_table(result.original, "Booked sequence"))
    if result.resequence:
        lines.append("")
        lines.extend(_sequence_table(result.proposed, "Proposed sequence"))
        lines.append(f"Saves {result.saved_minutes} min vs booked CIP")
    lines.append("")
    if result.notes:
        lines.append("Desk notes:")
        for note in result.notes:
            lines.append(f"  - {note}")
    extras = [
        slot
        for slot in result.original.slots
        if slot.changeover.grade not in ("continue", "like_to_like", "flush") or slot.late
    ]
    if extras:
        lines.append("")
        lines.append("Cleans / holds:")
        for slot in extras:
            detail = "; ".join(slot.changeover.notes)
            lines.append(f"  - {slot.job_id} {slot.changeover.grade}: {detail}")
    return "\n".join(lines) + "\n"
