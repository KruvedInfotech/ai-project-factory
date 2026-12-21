"""Human-readable short-pick exception reports."""

from __future__ import annotations

from .desk import LineBoard, PlanResult

STAMP = {
    "clear": "CLEAR",
    "fill": "FILL",
    "sub": "SUB",
    "wait": "WAIT",
    "split": "SPLIT",
    "count": "COUNT",
    "drop": "DROP",
    "escalate": "ESCALATE",
    "filled": "FILLED",
    "dropped": "DROPPED",
    "counted": "COUNTED",
}


def _line_row(line: LineBoard) -> str:
    eta = "—" if line.replen_eta_min is None else str(line.replen_eta_min)
    miss = ",".join(line.missing) if line.missing else "—"
    return (
        f"{line.line_id:<8} {line.sku:<16} {line.ordered_units:>6} {line.picked_units:>6} "
        f"{line.short_units:>5} {line.reserve_units:>5} {eta:>5} {line.remaining_min:>5}  "
        f"{line.status:<8} {line.action:<16} {miss}"
    )


def text_report(result: PlanResult) -> str:
    desk = result.desk
    stamp = STAMP[result.status]
    lines = [
        f"PickShort — {desk['id']}  [{stamp}]",
        f"Preset: {desk['preset'] or desk['name']}  |  as-of {desk['as_of']}  |  "
        f"walkers {result.slots_used}/{desk['replen_slots']}  |  "
        f"wait {desk['wait_min']} min  |  watch {desk['watch_min']} min  |  "
        f"sub {'yes' if desk['allow_sub'] else 'no'}  |  "
        f"split {'yes' if desk['allow_split'] else 'no'}  |  "
        f"drop {'yes' if desk['drop_ok'] else 'no'}",
        "",
        f"{'Line':<8} {'SKU':<16} {'Ord':>6} {'Pick':>6} {'Short':>5} {'Rsv':>5} "
        f"{'ETA':>5} {'Left':>5}  {'Status':<8} {'Action':<16} Missing",
        "-" * 122,
    ]
    for line in result.lines:
        lines.append(_line_row(line))
    lines.append(
        f"Open {result.open_lines}  |  clear {result.clear}  |  fill {result.fill}  |  "
        f"sub {result.sub}  |  wait {result.waiting}  |  split {result.split}  |  "
        f"count {result.count}  |  drop {result.drop}  |  escalate {result.escalate}  |  {stamp}"
    )
    if result.replen_order:
        lines.append("")
        lines.append("Replen first: " + " → ".join(result.replen_order))
    if result.queued:
        lines.append("Queued walkers: " + ", ".join(result.queued))
    if result.waits:
        lines.append("Wait replen: " + ", ".join(result.waits))
    if result.substitutes:
        lines.append("Substitute: " + ", ".join(result.substitutes))
    if result.splits:
        lines.append("Split / backorder: " + ", ".join(result.splits))
    if result.counts:
        lines.append("Freeze / count: " + ", ".join(result.counts))
    if result.drops:
        lines.append("Short-ship: " + ", ".join(result.drops))
    if result.escalations:
        lines.append("Escalate: " + ", ".join(result.escalations))
    flags = [
        line
        for line in result.lines
        if line.status in ("wait", "split", "count", "drop", "escalate", "sub")
    ]
    if flags:
        lines.append("")
        lines.append("Desk notes:")
        for line in flags:
            detail = "; ".join(line.notes)
            lines.append(f"  - {line.line_id} {line.status}: {detail}")
    return "\n".join(lines) + "\n"
