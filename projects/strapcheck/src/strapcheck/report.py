"""Human-readable pallet banding / strapping reports."""

from __future__ import annotations

from .desk import PalletBoard, PlanResult

STAMP = {
    "pass": "PASS",
    "hold": "HOLD",
    "restrap": "RESTRAP",
    "wait": "WAIT",
    "reject": "REJECT",
    "escalate": "ESCALATE",
    "strapped": "STRAPPED",
    "rejected": "REJECTED",
    "held": "HELD",
}


def _pallet_row(pallet: PalletBoard) -> str:
    miss = ",".join(pallet.missing) if pallet.missing else "—"
    return (
        f"{pallet.pallet_id:<10} {pallet.sku:<14} {pallet.material:<5} {pallet.width_mm:>3} "
        f"{pallet.vertical:>3} {pallet.horizontal:>3} {pallet.tension_n:>5} "
        f"{pallet.score:>5} {pallet.required:>5} {pallet.dest:<6} {pallet.method:<7} "
        f"{pallet.status:<8} {pallet.action:<12} {miss}"
    )


def text_report(result: PlanResult) -> str:
    desk = result.desk
    stamp = STAMP[result.status]
    crush = desk["crush_max_tension_n"]
    crush_label = "no crush cap" if crush is None else f"crush {crush} N"
    lines = [
        f"StrapCheck — {desk['id']}  [{stamp}]",
        f"Preset: {desk['preset'] or desk['name']}  |  as-of {desk['as_of']}  |  "
        f"stations {result.slots_used}/{desk['strap_stations']}  |  "
        f"{desk['min_width_mm']} mm  |  {desk['min_vertical']}+ vert  |  "
        f"{desk['min_horizontal']}+ girth  |  {desk['min_tension_n']} N  |  "
        f"{'hand-ok' if desk['allow_hand'] else 'machine-only'}  |  "
        f"{'edges' if desk['edge_protectors'] else 'no-edges'}  |  "
        f"{'steel-only' if desk['steel_only'] else 'any-band'}  |  {crush_label}",
        "",
        f"{'Pallet':<10} {'SKU':<14} {'Mat':<5} {'mm':>3} "
        f"{'V':>3} {'H':>3} {'N':>5} "
        f"{'Scr':>5} {'Need':>5} {'Dest':<6} {'Method':<7} "
        f"{'Status':<8} {'Action':<12} Missing",
        "-" * 118,
    ]
    for pallet in result.pallets:
        lines.append(_pallet_row(pallet))
    lines.append(
        f"Open {result.open_pallets}  |  pass {result.passed}  |  hold {result.hold}  |  "
        f"restrap {result.restrap}  |  wait {result.waiting}  |  reject {result.reject}  |  "
        f"escalate {result.escalate}  |  {stamp}"
    )
    if result.station_order:
        lines.append("")
        lines.append("Strap first: " + " → ".join(result.station_order))
    if result.queued:
        lines.append("Queued stations: " + ", ".join(result.queued))
    if result.holds:
        lines.append("Hold / kit: " + ", ".join(result.holds))
    if result.restraps:
        lines.append("Restrap: " + ", ".join(result.restraps))
    if result.rejects:
        lines.append("Quarantine: " + ", ".join(result.rejects))
    if result.escalations:
        lines.append("Escalate: " + ", ".join(result.escalations))
    flags = [
        pallet
        for pallet in result.pallets
        if pallet.status in ("hold", "restrap", "wait", "reject", "escalate")
    ]
    if flags:
        lines.append("")
        lines.append("Desk notes:")
        for pallet in flags:
            detail = "; ".join(pallet.notes)
            lines.append(f"  - {pallet.pallet_id} {pallet.status}: {detail}")
    return "\n".join(lines) + "\n"
