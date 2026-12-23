"""Human-readable stretch-wrap integrity reports."""

from __future__ import annotations

from .desk import PalletBoard, PlanResult

STAMP = {
    "pass": "PASS",
    "hold": "HOLD",
    "rewrap": "REWRAP",
    "wait": "WAIT",
    "reject": "REJECT",
    "escalate": "ESCALATE",
    "wrapped": "WRAPPED",
    "rejected": "REJECTED",
    "held": "HELD",
}


def _pallet_row(pallet: PalletBoard) -> str:
    miss = ",".join(pallet.missing) if pallet.missing else "—"
    return (
        f"{pallet.pallet_id:<10} {pallet.sku:<14} {pallet.film_micron:>3} {pallet.wraps:>5} "
        f"{pallet.score:>5} {pallet.required:>5} {pallet.dest:<6} {pallet.method:<7} "
        f"{pallet.status:<8} {pallet.action:<12} {miss}"
    )


def text_report(result: PlanResult) -> str:
    desk = result.desk
    stamp = STAMP[result.status]
    lines = [
        f"WrapAudit — {desk['id']}  [{stamp}]",
        f"Preset: {desk['preset'] or desk['name']}  |  as-of {desk['as_of']}  |  "
        f"stations {result.slots_used}/{desk['wrap_stations']}  |  "
        f"{desk['min_micron']} µm  |  {desk['min_wraps']}+ wraps  |  "
        f"overlap {desk['min_overlap']}%  |  "
        f"{'hand-ok' if desk['allow_hand'] else 'machine-only'}  |  "
        f"{'sheet' if desk['top_sheet'] else 'no-sheet'}  |  "
        f"{'boards' if desk['corner_boards'] else 'no-boards'}",
        "",
        f"{'Pallet':<10} {'SKU':<14} {'µm':>3} {'Wrap':>5} "
        f"{'Scr':>5} {'Need':>5} {'Dest':<6} {'Method':<7} "
        f"{'Status':<8} {'Action':<12} Missing",
        "-" * 110,
    ]
    for pallet in result.pallets:
        lines.append(_pallet_row(pallet))
    lines.append(
        f"Open {result.open_pallets}  |  pass {result.passed}  |  hold {result.hold}  |  "
        f"rewrap {result.rewrap}  |  wait {result.waiting}  |  reject {result.reject}  |  "
        f"escalate {result.escalate}  |  {stamp}"
    )
    if result.station_order:
        lines.append("")
        lines.append("Wrap first: " + " → ".join(result.station_order))
    if result.queued:
        lines.append("Queued stations: " + ", ".join(result.queued))
    if result.holds:
        lines.append("Hold / kit: " + ", ".join(result.holds))
    if result.rewraps:
        lines.append("Rewrap: " + ", ".join(result.rewraps))
    if result.rejects:
        lines.append("Quarantine: " + ", ".join(result.rejects))
    if result.escalations:
        lines.append("Escalate: " + ", ".join(result.escalations))
    flags = [
        pallet
        for pallet in result.pallets
        if pallet.status in ("hold", "rewrap", "wait", "reject", "escalate")
    ]
    if flags:
        lines.append("")
        lines.append("Desk notes:")
        for pallet in flags:
            detail = "; ".join(pallet.notes)
            lines.append(f"  - {pallet.pallet_id} {pallet.status}: {detail}")
    return "\n".join(lines) + "\n"
