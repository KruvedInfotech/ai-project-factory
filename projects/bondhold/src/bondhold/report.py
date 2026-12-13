"""Human-readable bonded-warehouse dwell reports."""

from __future__ import annotations

from .clock import ClockResult, LotClock

STAMP = {
    "ok": "OK",
    "watch": "WATCH",
    "hold": "HOLD",
    "expired": "EXPIRED",
    "closed": "CLOSED",
}


def _money(value: float) -> str:
    return f"${value:,.2f}"


def _lot_row(lot: LotClock) -> str:
    holds = ",".join(lot.holds) if lot.holds else "—"
    remain = f"{lot.days_remaining:>5}"
    return (
        f"{lot.lot_id:<8} {lot.sku:<16} {lot.admitted_on.isoformat()}  "
        f"{lot.lfd.isoformat()}  {remain}  {lot.status:<8} {lot.action:<10} "
        f"{_money(lot.duty_at_risk):>12}  {holds}"
    )


def text_report(result: ClockResult) -> str:
    desk = result.desk
    stamp = STAMP[result.status]
    lines = [
        f"BondHold — {desk['id']}  [{stamp}]",
        f"Preset: {desk['preset'] or desk['name']}  |  as-of {desk['as_of']}  |  "
        f"watch {desk['watch_days']}d  |  free storage {desk['free_storage_days']}d",
        "",
        f"{'Lot':<8} {'SKU':<16} {'Admitted':<10}  {'LFD':<10}  {'Days':>5}  "
        f"{'Status':<8} {'Action':<10} {'Duty at risk':>12}  Holds",
        "-" * 118,
    ]
    for lot in result.lots:
        lines.append(_lot_row(lot))
    lines.append(
        f"Open {result.open_lots}  |  watch {result.watch}  |  hold {result.holds}  |  "
        f"expired {result.expired}  |  duty at risk {_money(result.duty_at_risk)}  |  "
        f"storage {_money(result.storage_usd)}  |  {stamp}"
    )
    if result.pull_order:
        lines.append("")
        lines.append("Pull first: " + " → ".join(result.pull_order))
    if result.blocked:
        lines.append("Blocked: " + ", ".join(result.blocked))
    flags = [lot for lot in result.lots if lot.status in ("watch", "hold", "expired")]
    if flags:
        lines.append("")
        lines.append("Desk notes:")
        for lot in flags:
            detail = "; ".join(lot.notes)
            lines.append(f"  - {lot.lot_id} {lot.status}: {detail}")
    return "\n".join(lines) + "\n"
