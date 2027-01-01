"""Human-readable void-fill reports."""

from __future__ import annotations

from .desk import JobBoard, PlanResult

STAMP = {
    "pass": "PASS",
    "hold": "HOLD",
    "refill": "REFILL",
    "wait": "WAIT",
    "reject": "REJECT",
    "escalate": "ESCALATE",
    "filled": "FILLED",
    "rejected": "REJECTED",
    "held": "HELD",
}


def _job_row(job: JobBoard) -> str:
    miss = ",".join(job.missing) if job.missing else "—"
    return (
        f"{job.job_id:<10} {job.sku:<14} {job.family:<12} {job.material:<12} "
        f"{job.fill_units:>4} {job.needed:>4} {job.void_pct:>3}% "
        f"{job.score:>4} {job.required:>4} {job.dest:<8} {job.moisture:<3} "
        f"{job.status:<8} {job.action:<12} {miss}"
    )


def text_report(result: PlanResult) -> str:
    desk = result.desk
    stamp = STAMP[result.status]
    lines = [
        f"DunnageFill — {desk['id']}  [{stamp}]",
        f"Preset: {desk['preset'] or desk['name']}  |  as-of {desk['as_of']}  |  "
        f"stations {result.slots_used}/{desk['fill_stations']}  |  "
        f"default {desk['default_fill']}  |  "
        f"skip {desk['skip_void']*100:.0f}%  |  max {desk['max_void']*100:.0f}%  |  "
        f"cover {desk['cover']*100:.0f}%  |  "
        f"{'food-grade' if desk['food_grade'] else 'any-fill'}  |  "
        f"{'foam-ok' if desk['allow_foam'] else 'no-foam'}  |  "
        f"bag {desk['min_bag_gap_mm']}-{desk['max_bag_gap_mm']} mm",
        "",
        f"{'Job':<10} {'SKU':<14} {'Family':<12} {'Fill':<12} "
        f"{'Qty':>4} {'Need':>4} {'Vd':>4} "
        f"{'Scr':>4} {'Req':>4} {'Dest':<8} {'Mo':<3} "
        f"{'Status':<8} {'Action':<12} Missing",
        "-" * 126,
    ]
    for job in result.jobs:
        lines.append(_job_row(job))
    lines.append(
        f"Open {result.open_jobs}  |  pass {result.passed}  |  hold {result.hold}  |  "
        f"refill {result.refill}  |  wait {result.waiting}  |  reject {result.reject}  |  "
        f"escalate {result.escalate}  |  {stamp}"
    )
    if result.station_order:
        lines.append("")
        lines.append("Fill first: " + " → ".join(result.station_order))
    if result.queued:
        lines.append("Queued stations: " + ", ".join(result.queued))
    if result.holds:
        lines.append("Hold / kit: " + ", ".join(result.holds))
    if result.refills:
        lines.append("Refill: " + ", ".join(result.refills))
    if result.rejects:
        lines.append("Quarantine: " + ", ".join(result.rejects))
    if result.escalations:
        lines.append("Escalate: " + ", ".join(result.escalations))
    flags = [
        job
        for job in result.jobs
        if job.status in ("hold", "refill", "wait", "reject", "escalate")
    ]
    if flags:
        lines.append("")
        lines.append("Desk notes:")
        for job in flags:
            detail = "; ".join(job.notes)
            lines.append(f"  - {job.job_id} {job.status}: {detail}")
    return "\n".join(lines) + "\n"
