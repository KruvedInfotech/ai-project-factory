"""Human-readable scale-ticket reports."""

from __future__ import annotations

from .weigh import WeighResult

STAMP = {"ok": "OK", "hold": "HOLD", "reject": "REJECT"}
STATUS = {"accept": "ACCEPT", "hold": "HOLD", "reject": "REJECT"}


def _kg(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.3f}"


def _pct(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:+.2f}%"


def text_report(result: WeighResult) -> str:
    station = result.station
    stamp = STAMP[result.status]
    lot_flag = "yes" if station["lot_average_must_meet_label"] else "no"
    lines = [
        f"ScaleGate — {station['id']}  [{stamp}]",
        f"Preset: {station['preset'] or station['name']}  |  "
        f"accept -{station['accept_under_pct']:g}/+{station['accept_over_pct']:g}%  |  "
        f"hold -{station['hold_under_pct']:g}/+{station['hold_over_pct']:g}%  |  "
        f"MAV -{station['mav_under_pct']:g}%",
        f"Tare {station['default_tare_kg']:g} kg  |  glaze {station['default_glaze_pct']:g}%  |  "
        f"lot avg vs label {lot_flag}  |  {station['weighs_per_hour']} cases/h "
        f"({result.minutes_per_weigh:g} min/case)",
        "",
        f"{'Case':<16} {'SKU':<12} {'Gross':>7} {'Net':>7} {'Prod':>7} {'vs lbl':>8} "
        f"{'Status':<7} {'Reason':<12}",
        "-" * 86,
    ]
    for item in result.decisions:
        lines.append(
            f"{item.case_id:<16} {item.sku:<12} {_kg(item.gross_kg):>7} {_kg(item.net_kg):>7} "
            f"{_kg(item.product_kg):>7} {_pct(item.delta_pct):>8} "
            f"{STATUS[item.status]:<7} {item.reason:<12}"
        )
    lines.append("")
    lines.append("Lots:")
    for lot in result.lots:
        mean = _kg(lot.mean_product_kg)
        lines.append(
            f"  {lot.sku:<12} {STATUS[lot.status]:<7} {lot.reason:<12}  "
            f"weighed {lot.weighed_cases}/{lot.expected_cases}  "
            f"mean {mean} kg ({_pct(lot.mean_delta_pct)})  "
            f"billed {_kg(lot.billed_kg)} / expected {_kg(lot.expected_kg)} kg"
        )
    lines.append("")
    lines.append(
        f"Accepted {result.accepted}  |  hold {result.held}  |  reject {result.rejected}  |  "
        f"billed {_kg(result.billed_kg)} kg  |  expected {_kg(result.expected_kg)} kg  |  "
        f"shrink {_kg(result.shrink_kg)} kg"
    )
    if result.notes:
        lines.append("")
        lines.append("Scale notes:")
        for note in result.notes:
            lines.append(f"  - {note}")
    extras = [item for item in result.decisions if item.notes and item.status != "accept"]
    if extras:
        lines.append("")
        lines.append("Holds / rejects:")
        for item in extras:
            detail = "; ".join(item.notes)
            lines.append(f"  - {item.case_id}: {detail}")
    return "\n".join(lines) + "\n"
