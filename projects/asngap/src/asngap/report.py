"""Human-readable inbound ASN vs count reports."""

from __future__ import annotations

from .desk import LineBoard, PlanResult

STAMP = {
    "match": "MATCH",
    "watch": "WATCH",
    "hold": "HOLD",
    "wait": "WAIT",
    "short": "SHORT",
    "over": "OVER",
    "damage": "DAMAGE",
    "missing": "MISSING",
    "blind": "BLIND",
    "late": "LATE",
    "posted": "POSTED",
    "claimed": "CLAIMED",
}


def _line_row(line: LineBoard) -> str:
    counted = "—" if line.counted is None else str(line.counted_units)
    var = "—" if line.variance_pct is None else f"{line.variance_pct:g}%"
    miss = ",".join(line.missing) if line.missing else "—"
    return (
        f"{line.line_id:<8} {line.sku:<16} {line.expected_units:>6} {counted:>6} "
        f"{line.damaged_units:>4} {var:>7} {line.remaining_min:>5}  "
        f"{line.status:<8} {line.action:<12} {miss}"
    )


def text_report(result: PlanResult) -> str:
    desk = result.desk
    stamp = STAMP[result.status]
    lines = [
        f"AsnGap — {desk['id']}  [{stamp}]",
        f"Preset: {desk['preset'] or desk['name']}  |  as-of {desk['as_of']}  |  "
        f"slots {result.slots_used}/{desk['slots']}  |  "
        f"SLA {desk['receive_sla_min']} min  |  watch {desk['watch_min']} min  |  "
        f"short {desk['short_tol_pct']:g}% / over {desk['over_tol_pct']:g}% / "
        f"damage {desk['damage_tol_pct']:g}%",
        "",
        f"{'Line':<8} {'SKU':<16} {'ASN':>6} {'Count':>6} {'Dmg':>4} {'Var%':>7} "
        f"{'Left':>5}  {'Status':<8} {'Action':<12} Missing",
        "-" * 118,
    ]
    for line in result.lines:
        lines.append(_line_row(line))
    lines.append(
        f"Open {result.open_lines}  |  match {result.match}  |  watch {result.watch}  |  "
        f"hold {result.holds}  |  late {result.late}  |  short {result.short}  |  "
        f"over {result.over}  |  damage {result.damage}  |  missing {result.missing}  |  "
        f"blind {result.blind}  |  wait {result.waiting}  |  {stamp}"
    )
    if result.receive_order:
        lines.append("")
        lines.append("Receive first: " + " → ".join(result.receive_order))
    if result.chase:
        lines.append("Chase: " + ", ".join(result.chase))
    if result.claims:
        lines.append("Claim: " + ", ".join(result.claims))
    if result.overs:
        lines.append("Hold extra: " + ", ".join(result.overs))
    if result.damages:
        lines.append("OS&D damage: " + ", ".join(result.damages))
    if result.blinds:
        lines.append("Blind / quarantine: " + ", ".join(result.blinds))
    if result.queued:
        lines.append("Queued: " + ", ".join(result.queued))
    flags = [
        line
        for line in result.lines
        if line.status
        in ("watch", "hold", "wait", "short", "over", "damage", "missing", "blind", "late")
    ]
    if flags:
        lines.append("")
        lines.append("Desk notes:")
        for line in flags:
            detail = "; ".join(line.notes)
            lines.append(f"  - {line.line_id} {line.status}: {detail}")
    return "\n".join(lines) + "\n"
