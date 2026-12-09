"""Human-readable temperature desk reports."""

from __future__ import annotations

from .check import CheckResult

STAMP = {"ok": "OK", "hold": "HOLD", "reject": "REJECT"}
STATUS = {"accept": "ACCEPT", "hold": "HOLD", "reject": "REJECT"}


def text_report(result: CheckResult) -> str:
    desk = result.desk
    stamp = STAMP[result.status]
    as_of = desk["as_of"] or "—"
    lines = [
        f"TempHold — {desk['id']}  [{stamp}]",
        f"Preset: {desk['preset'] or desk['name']}  |  as-of {as_of}  |  "
        f"settle {desk['settle_minutes']}  grace {desk['grace_minutes']}  "
        f"reject {desk['reject_minutes']}  cap {desk['cumulative_cap']}",
        "",
        f"{'Lot':<12} {'SKU':<14} {'Band':<12} {'Min':>6} {'Max':>6} {'MKT':>6} "
        f"{'Out':>5} {'Status':<7} {'Reason'}",
        "-" * 96,
    ]
    for lot in result.lots:
        min_t = "—" if lot.min_temp is None else f"{lot.min_temp:g}"
        max_t = "—" if lot.max_temp is None else f"{lot.max_temp:g}"
        mkt = "—" if lot.mkt_c is None else f"{lot.mkt_c:.1f}"
        lines.append(
            f"{lot.lot_id:<12} {lot.sku:<14} {lot.band:<12} {min_t:>6} {max_t:>6} "
            f"{mkt:>6} {lot.minutes_out:>5} {STATUS[lot.status]:<7} {lot.reason}"
        )
    lines.append("")
    lines.append(
        f"Accepted {result.accepted}  |  hold {result.held}  |  reject {result.rejected}"
    )
    if result.notes:
        lines.append("")
        lines.append("Desk notes:")
        for note in result.notes:
            lines.append(f"  - {note}")
    extras = [lot for lot in result.lots if lot.status != "accept" and lot.notes]
    if extras:
        lines.append("")
        lines.append("Holds / rejects:")
        for lot in extras:
            detail = "; ".join(lot.notes)
            lines.append(f"  - {lot.lot_id}: {detail}")
    return "\n".join(lines) + "\n"
