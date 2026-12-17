"""Human-readable inbound hold-and-release reports."""

from __future__ import annotations

from .desk import LotBoard, PlanResult

STAMP = {
    "release": "RELEASE",
    "watch": "WATCH",
    "hold": "HOLD",
    "wait": "WAIT",
    "quarantine": "QUARANTINE",
    "late": "LATE",
    "reject": "REJECT",
    "released": "RELEASED",
    "rejected": "REJECTED",
}


def _lot_row(lot: LotBoard) -> str:
    pct = "—" if lot.defect_pct is None else f"{lot.defect_pct:g}%"
    miss = ",".join(lot.missing) if lot.missing else "—"
    return (
        f"{lot.lot_id:<8} {lot.sku:<16} {lot.family:<12} {lot.hold_reason:<14} "
        f"{lot.remaining_min:>5}  {lot.status:<10} {lot.action:<13} {pct:<6} {miss}"
    )


def text_report(result: PlanResult) -> str:
    desk = result.desk
    stamp = STAMP[result.status]
    lines = [
        f"SpotCheck — {desk['id']}  [{stamp}]",
        f"Preset: {desk['preset'] or desk['name']}  |  as-of {desk['as_of']}  |  "
        f"slots {result.slots_used}/{desk['slots']}  |  "
        f"SLA {desk['hold_sla_min']} min  |  watch {desk['watch_min']} min  |  "
        f"accept {desk['accept_pct']:g}% / reject {desk['reject_pct']:g}%",
        "",
        f"{'Lot':<8} {'SKU':<16} {'Family':<12} {'Reason':<14} "
        f"{'Left':>5}  {'Status':<10} {'Action':<13} {'Def%':<6} Missing",
        "-" * 118,
    ]
    for lot in result.lots:
        lines.append(_lot_row(lot))
    lines.append(
        f"Open {result.open_lots}  |  release {result.release}  |  watch {result.watch}  |  "
        f"hold {result.holds}  |  late {result.late}  |  quarantine {result.quarantine}  |  "
        f"reject {result.reject}  |  wait {result.waiting}  |  {stamp}"
    )
    if result.release_order:
        lines.append("")
        lines.append("Putaway first: " + " → ".join(result.release_order))
    if result.chase:
        lines.append("Chase: " + ", ".join(result.chase))
    if result.sort:
        lines.append("Sort: " + ", ".join(result.sort))
    if result.returns:
        lines.append("Return / dump: " + ", ".join(result.returns))
    if result.queued:
        lines.append("Queued: " + ", ".join(result.queued))
    flags = [
        lot
        for lot in result.lots
        if lot.status in ("watch", "hold", "wait", "quarantine", "late", "reject")
    ]
    if flags:
        lines.append("")
        lines.append("Desk notes:")
        for lot in flags:
            detail = "; ".join(lot.notes)
            lines.append(f"  - {lot.lot_id} {lot.status}: {detail}")
    return "\n".join(lines) + "\n"
