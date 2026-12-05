"""Human-readable GS1 lint reports."""

from __future__ import annotations

from .lint import LintResult

STAMP = {"ok": "OK", "hold": "HOLD", "reject": "REJECT"}
STATUS = {"accept": "ACCEPT", "hold": "HOLD", "reject": "REJECT"}


def _ais(elements: list[dict[str, object]]) -> str:
    if not elements:
        return "—"
    return ",".join(f"({item['ai']})" for item in elements)


def text_report(result: LintResult) -> str:
    desk = result.desk
    stamp = STAMP[result.status]
    as_of = desk["as_of"] or "—"
    expire = "expire rejects" if desk["expire_is_reject"] else "expire holds"
    lines = [
        f"Gs1Lint — {desk['id']}  [{stamp}]",
        f"Preset: {desk['preset'] or desk['name']}  |  as-of {as_of}  |  "
        f"{expire}  |  {desk['scans_per_hour']} scans/h ({result.minutes_per_scan:g} min/scan)",
        "",
        f"{'Scan':<18} {'SKU':<12} {'Status':<7} {'Reason':<20} {'AIs'}",
        "-" * 88,
    ]
    for item in result.decisions:
        sku = item.sku or "—"
        lines.append(
            f"{item.scan_id:<18} {sku:<12} {STATUS[item.status]:<7} {item.reason:<20} {_ais(item.elements)}"
        )
    if result.lots:
        lines.append("")
        lines.append("Expected:")
        for lot in result.lots:
            lines.append(
                f"  {lot.sku:<12} {STATUS[lot.status]:<7} {lot.reason:<20}  "
                f"scanned {lot.scanned}/{lot.expected_scans}"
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
    extras = [item for item in result.decisions if item.notes and item.status != "accept"]
    if extras:
        lines.append("")
        lines.append("Holds / rejects:")
        for item in extras:
            detail = "; ".join(item.notes)
            lines.append(f"  - {item.scan_id}: {detail}")
    return "\n".join(lines) + "\n"
