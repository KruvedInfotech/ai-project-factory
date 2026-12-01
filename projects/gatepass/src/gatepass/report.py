"""Human-readable gate reports."""

from __future__ import annotations

from .catalog import format_hhmm
from .checkin import CheckinResult

STAMP = {"ok": "OK", "hold": "HOLD", "reject": "REJECT"}
STATUS = {"in": "IN", "hold": "HOLD", "reject": "REJECT"}


def text_report(result: CheckinResult) -> str:
    yard = result.yard
    stamp = STAMP[result.status]
    twic = "yes" if yard["twic_required"] else "no"
    lines = [
        f"GatePass — {yard['id']}  [{stamp}]",
        f"Window: {yard['open']}–{yard['close']}  |  "
        f"grace -{yard['early_grace_min']}/+{yard['late_grace_min']} min  |  "
        f"{yard['trucks_per_hour']} trucks/h  |  TWIC {twic}",
        f"Docks: {len(result.docks)} live  |  Yard: {len(result.yard_slots)} drop  |  "
        f"clerk {result.service_min} min/truck",
        "",
        f"{'Trailer':<12} {'Appt':<8} {'Arrive':>6} {'Status':<7} {'Reason':<20} "
        f"{'Spot':<6} {'Occupy':<13}",
        "-" * 78,
    ]
    for item in result.decisions:
        occupy = "—"
        if item.start_min is not None and item.end_min is not None:
            occupy = f"{format_hhmm(item.start_min)}–{format_hhmm(item.end_min)}"
        spot = item.resource_id or "—"
        lines.append(
            f"{item.trailer:<12} {item.appointment_id:<8} {format_hhmm(item.arrive_min):>6} "
            f"{STATUS[item.status]:<7} {item.reason:<20} {spot:<6} {occupy:<13}"
        )
    lines.append("")
    lines.append(
        f"Checked in {result.checked_in}  |  hold {result.held}  |  reject {result.rejected}  |  "
        f"docks used {result.docks_used}  |  yard used {result.yard_used}"
    )
    if result.notes:
        lines.append("")
        lines.append("Gate notes:")
        for note in result.notes:
            lines.append(f"  - {note}")
    extras = [item for item in result.decisions if item.notes and item.status != "in"]
    if extras:
        lines.append("")
        lines.append("Holds / turnaways:")
        for item in extras:
            detail = "; ".join(item.notes)
            lines.append(f"  - {item.trailer}: {detail}")
    return "\n".join(lines) + "\n"
