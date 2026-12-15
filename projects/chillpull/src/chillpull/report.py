"""Human-readable blast-freezer pull reports."""

from __future__ import annotations

from .clock import LotClock, PlanResult

STAMP = {
    "ok": "OK",
    "watch": "WATCH",
    "ready": "READY",
    "wait": "WAIT",
    "hold": "HOLD",
    "late": "LATE",
    "unsafe": "UNSAFE",
    "pulled": "PULLED",
    "dumped": "DUMPED",
}


def _lot_row(lot: LotClock) -> str:
    holds = ",".join(lot.holds) if lot.holds else "—"
    remain = f"{lot.remaining_min:>5}"
    return (
        f"{lot.lot_id:<8} {lot.sku:<16} {lot.family:<11} {lot.form:<12} "
        f"{lot.duration_min:>6.1f}  {remain}  {lot.status:<7} {lot.action:<10} {holds}"
    )


def text_report(result: PlanResult) -> str:
    desk = result.desk
    stamp = STAMP[result.status]
    as_of = desk["as_of"]
    lines = [
        f"ChillPull — {desk['id']}  [{stamp}]",
        f"Preset: {desk['preset'] or desk['name']}  |  as-of {as_of}  |  "
        f"air {desk['air_c']:g}°C  |  slots {result.slots_used}/{desk['slots']}  |  "
        f"watch {desk['watch_min']} min",
        "",
        f"{'Lot':<8} {'SKU':<16} {'Family':<11} {'Form':<12} "
        f"{'Mins':>6}  {'Left':>5}  {'Status':<7} {'Action':<10} Holds",
        "-" * 112,
    ]
    for lot in result.lots:
        lines.append(_lot_row(lot))
    lines.append(
        f"Open {result.open_lots}  |  ready {result.ready}  |  watch {result.watch}  |  "
        f"hold {result.holds}  |  late {result.late}  |  unsafe {result.unsafe}  |  "
        f"wait {result.waiting}  |  {stamp}"
    )
    if result.pull_order:
        lines.append("")
        lines.append("Pull first: " + " → ".join(result.pull_order))
    if result.blocked:
        lines.append("Blocked: " + ", ".join(result.blocked))
    if result.queued:
        lines.append("Queued: " + ", ".join(result.queued))
    flags = [
        lot
        for lot in result.lots
        if lot.status in ("watch", "ready", "wait", "hold", "late", "unsafe")
    ]
    if flags:
        lines.append("")
        lines.append("Desk notes:")
        for lot in flags:
            detail = "; ".join(lot.notes)
            lines.append(f"  - {lot.lot_id} {lot.status}: {detail}")
    return "\n".join(lines) + "\n"
