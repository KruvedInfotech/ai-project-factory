"""Human-readable seal desk reports."""

from __future__ import annotations

from .check import CheckResult

STAMP = {"ok": "OK", "hold": "HOLD", "reject": "REJECT"}
STATUS = {"accept": "ACCEPT", "hold": "HOLD", "reject": "REJECT"}


def text_report(result: CheckResult) -> str:
    desk = result.desk
    stamp = STAMP[result.status]
    as_of = desk["as_of"] or "—"
    required = " ".join(desk["required"]) or "—"
    broken = "broken rejects" if desk["broken_is_reject"] else "broken holds"
    lines = [
        f"SealLog — {desk['id']}  [{stamp}]",
        f"Preset: {desk['preset'] or desk['name']}  |  as-of {as_of}  |  "
        f"{desk['direction']}  |  need {required}  |  {broken}",
        "",
        f"{'Event':<10} {'Load':<10} {'At':<6} {'Action':<8} {'Pos':<9} "
        f"{'Seal':<12} {'Status':<7} {'Reason'}",
        "-" * 88,
    ]
    for item in result.decisions:
        lines.append(
            f"{item.event_id:<10} {item.load_id:<10} {item.at:<6} {item.action:<8} "
            f"{item.position:<9} {(item.seal or '—'):<12} {STATUS[item.status]:<7} {item.reason}"
        )
    if result.loads:
        lines.append("")
        lines.append("Loads:")
        for load in result.loads:
            pads = ", ".join(
                f"{pad['position']}={pad['seal'] or '—'} {pad['kind'] or ''} {pad['status']}".strip()
                for pad in load.positions
            )
            lines.append(
                f"  {load.load_id:<10} {load.trailer:<10} {STATUS[load.status]:<7} "
                f"{load.reason:<16}  {pads}"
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
            lines.append(f"  - {item.event_id}: {detail}")
    return "\n".join(lines) + "\n"
