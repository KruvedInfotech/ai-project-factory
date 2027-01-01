"""Stamp void-fill jobs and fill FIFO pack-station slots."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime

from .catalog import CLASS_RANK, DEST_RANK, STATUS_RANK, get_material
from .model import Desk, Gap, Job, Ticket, _fmt

STATION_ACTIONS = {
    "fill",
    "restow",
    "switch_fill",
    "wrap_first",
    "add_ispm",
    "add_fill",
}

CARTON_MODES = ("parcel", "grocery", "export")
TRAILER_MODES = ("trailer", "ocean")
GLASS_PILLOW_VOID = 0.20


def box_volume_mm3(job: Job) -> int:
    return job.box_l_mm * job.box_w_mm * job.box_h_mm


def cargo_volume_mm3(job: Job) -> int:
    return job.cargo_l_mm * job.cargo_w_mm * job.cargo_h_mm


def derived_gaps(job: Job) -> tuple[Gap, ...]:
    if job.gaps:
        return job.gaps
    return (
        Gap("end", max(0, job.box_l_mm - job.cargo_l_mm), job.box_w_mm, job.box_h_mm),
        Gap("side", max(0, job.box_w_mm - job.cargo_w_mm), job.box_l_mm, job.box_h_mm),
        Gap("top", max(0, job.box_h_mm - job.cargo_h_mm), job.box_l_mm, job.box_w_mm),
    )


def void_mm3(job: Job) -> int:
    if job.gaps:
        return sum(gap.volume_mm3 for gap in job.gaps)
    return max(0, box_volume_mm3(job) - cargo_volume_mm3(job))


def void_ratio(job: Job) -> float:
    box = box_volume_mm3(job)
    if box <= 0:
        return 0.0
    return void_mm3(job) / box


def baggable_gaps(job: Job, desk: Desk) -> list[Gap]:
    gaps = []
    for gap in derived_gaps(job):
        if gap.axis == "top":
            continue
        if desk.min_bag_gap_mm <= gap.width_mm <= desk.max_bag_gap_mm:
            gaps.append(gap)
    return gaps


def wide_gaps(job: Job, desk: Desk) -> list[Gap]:
    gaps = []
    for gap in derived_gaps(job):
        if gap.axis == "top":
            continue
        if gap.width_mm > desk.max_bag_gap_mm:
            gaps.append(gap)
    return gaps


def is_hot(job: Job, desk: Desk) -> bool:
    return job.hot_sku or desk.watching(job.sku)


def is_sensitive(job: Job, desk: Desk) -> bool:
    if job.customer_class in ("priority", "sla"):
        return True
    if job.dest in ("export", "ocean") or desk.mode in ("export", "ocean"):
        return True
    if job.hazmat:
        return True
    return is_hot(job, desk)


def preference_order(job: Job, desk: Desk) -> list[str]:
    if desk.mode in TRAILER_MODES or job.dest in ("trailer", "ocean"):
        ordered = ["dunnage_bag", "blocking", "honeycomb"]
    elif desk.food_grade or job.family == "food":
        ordered = ["kraft", "honeycomb", "air_pillow"]
    elif job.family == "glass":
        ordered = ["honeycomb", "kraft", "air_pillow"]
    elif job.family == "electronics":
        ordered = ["kraft", "honeycomb", "air_pillow"]
    elif job.family == "liquid":
        ordered = ["dunnage_bag", "blocking"]
    elif job.family == "steel":
        ordered = ["dunnage_bag", "blocking"]
    elif desk.mode == "export" or job.dest == "export":
        ordered = ["honeycomb", "kraft", "air_pillow", "blocking"]
    else:
        ordered = ["air_pillow", "kraft", "honeycomb"]
        if desk.allow_foam:
            ordered.append("foam")
    return ordered


def material_issue(material: str, job: Job, desk: Desk, ratio: float) -> str | None:
    if material == "auto":
        return "auto is a request, not a fill"
    if material == "peanuts":
        return "Loose-fill peanuts are banned on this desk"
    if material == "foam" and not desk.allow_foam:
        return f"{desk.mode} lane does not run foam-in-place"
    if desk.food_grade and material != "kraft":
        return "Food-grade lane only takes kraft"
    if job.family == "food" and material in ("foam", "peanuts", "dunnage_bag", "blocking"):
        return "Food cannot take foam, bags, or lumber"
    if job.family == "glass" and material == "air_pillow" and ratio > GLASS_PILLOW_VOID:
        return (
            f"Glass void {ratio:.0%} over {GLASS_PILLOW_VOID:.0%} — "
            "pillows will shift, switch to honeycomb"
        )
    if job.family == "glass" and material in ("foam", "dunnage_bag", "blocking", "peanuts"):
        return "Glass wants honeycomb or kraft, not this fill"
    if job.family == "electronics" and material == "foam":
        return "Foam dust on electronics — switch to kraft"
    if job.family == "electronics" and material in ("dunnage_bag", "blocking", "peanuts"):
        return "Electronics cannot take bags, lumber, or peanuts"
    if job.family == "liquid" and material not in ("dunnage_bag", "blocking"):
        return "Drums / totes need dunnage bags or blocking"
    if job.family == "steel" and material not in ("dunnage_bag", "blocking"):
        return "Coil / machinery needs bags or blocking — kraft will not hold it"
    if material in ("dunnage_bag", "blocking") and job.dest in ("parcel", "store"):
        return f"{material.replace('_', ' ')} will not fit a {job.dest} carton"
    if material == "dunnage_bag" and desk.mode in CARTON_MODES and job.dest not in ("trailer", "ocean"):
        return "Inflatable bags are a trailer / ocean fill, not a carton void fill"
    if material == "air_pillow" and (desk.mode in TRAILER_MODES or job.dest in ("trailer", "ocean")):
        return "Air pillows will not brace a trailer or container"
    if material == "kraft" and (desk.mode in TRAILER_MODES or job.dest in ("trailer", "ocean")):
        return "Kraft will not brace a trailer or container"
    if job.hazmat and material in ("foam", "peanuts", "air_pillow") and (
        desk.mode in TRAILER_MODES or job.dest in ("trailer", "ocean")
    ):
        return "Hazmat in a trailer / container needs bags or blocking"
    return None


def recommend_material(job: Job, desk: Desk, ratio: float) -> str:
    requested = job.material if job.material != "auto" else desk.default_fill
    if material_issue(requested, job, desk, ratio) is None:
        return requested
    for candidate in preference_order(job, desk):
        if material_issue(candidate, job, desk, ratio) is None:
            return candidate
    return requested


def units_needed(material: str, job: Job, desk: Desk) -> int:
    void = void_mm3(job)
    if void <= 0:
        return 0
    if material in ("dunnage_bag",):
        return max(1, len(baggable_gaps(job, desk))) if baggable_gaps(job, desk) else 0
    if material == "blocking":
        n_gaps = len(baggable_gaps(job, desk)) + len(wide_gaps(job, desk))
        return max(2, 2 * n_gaps) if n_gaps else 2
    spec = get_material(material)
    if spec.effective_mm3 <= 0:
        return 0
    return max(1, math.ceil(void / spec.effective_mm3))


def cover_of(material: str, units: int, job: Job, desk: Desk) -> float:
    void = void_mm3(job)
    if void <= 0:
        return 1.0
    if material == "dunnage_bag":
        need = len(baggable_gaps(job, desk))
        if need == 0:
            return 0.0
        return min(1.0, units / need)
    if material == "blocking":
        n_gaps = len(baggable_gaps(job, desk)) + len(wide_gaps(job, desk))
        need = max(2, 2 * n_gaps) if n_gaps else 2
        return min(1.0, units / need)
    spec = get_material(material)
    if spec.effective_mm3 <= 0:
        return 0.0
    return min(2.0, (units * spec.effective_mm3) / void)


def recommend(status: str, action_hint: str = "", queued: bool = False) -> str:
    if status == "wait" and queued:
        return "queue"
    if status == "hold" and action_hint:
        return action_hint
    if status == "refill" and action_hint:
        return action_hint
    if status == "pass" and action_hint:
        return action_hint
    return {
        "pass": "ship",
        "hold": "restow",
        "refill": "add_fill",
        "wait": "queue",
        "reject": "quarantine",
        "escalate": "supervisor",
        "filled": "done",
        "rejected": "done",
        "held": "done",
    }.get(status, "done")


def _worse(left: str, right: str) -> str:
    return left if STATUS_RANK.get(left, 0) >= STATUS_RANK.get(right, 0) else right


def _reject_or_escalate(job: Job, desk: Desk, notes: list[str], why: str) -> str:
    notes.append(why)
    if is_sensitive(job, desk):
        reasons = []
        if job.customer_class in ("priority", "sla"):
            reasons.append(f"{job.customer_class} customer")
        if job.dest in ("export", "ocean") or desk.mode in ("export", "ocean"):
            reasons.append(f"{job.dest} load" if job.dest in ("export", "ocean") else f"{desk.mode} lane")
        if is_hot(job, desk):
            reasons.append("hot SKU")
        if job.hazmat:
            reasons.append("hazmat")
        notes.append("Escalate — " + ", ".join(reasons) if reasons else "Escalate")
        return "escalate"
    return "reject"


def classify_job(job: Job, desk: Desk) -> tuple[str, str, list[str], list[str], str, int, int, float]:
    """Return status, action hint, missing, notes, material, units, needed, cover."""
    notes: list[str] = []
    missing: list[str] = []
    ratio = void_ratio(job)
    void = void_mm3(job)
    chosen = "none"
    needed = 0
    units = 0
    cover = 1.0

    if job.disposition == "filled":
        notes.append(f"Filled at {_fmt(job.closed_at)}" if job.closed_at else "Filled")
        return "filled", "done", missing, notes, job.material, job.fill_units or 0, 0, 1.0
    if job.disposition == "rejected":
        notes.append(f"Rejected at {_fmt(job.closed_at)}" if job.closed_at else "Rejected")
        return "rejected", "done", missing, notes, job.material, job.fill_units or 0, 0, 0.0
    if job.disposition == "held":
        notes.append(f"Held at {_fmt(job.closed_at)}" if job.closed_at else "Held")
        return "held", "done", missing, notes, job.material, job.fill_units or 0, 0, 0.0

    if job.material == "peanuts":
        status = _reject_or_escalate(
            job, desk, notes, "Loose-fill peanuts are banned — quarantine the carton"
        )
        missing.append("material")
        return status, recommend(status), missing, notes, "peanuts", job.fill_units or 0, 0, 0.0

    too_empty = ratio > desk.max_void
    if too_empty and desk.mode in CARTON_MODES and job.dest not in ("trailer", "ocean"):
        notes.append(
            f"Void {ratio:.0%} over {desk.max_void:.0%} lane max — restow into a smaller carton"
        )
        missing.append("void")
        return "hold", "restow", missing, notes, job.material, 0, 0, 0.0

    wide = wide_gaps(job, desk)
    if wide and (desk.mode in TRAILER_MODES or job.dest in ("trailer", "ocean")):
        widest = max(gap.width_mm for gap in wide)
        status = _reject_or_escalate(
            job,
            desk,
            notes,
            f"End/side gap {widest} mm over bag window {desk.max_bag_gap_mm} mm — load is not blockable",
        )
        missing.append("gap")
        return status, recommend(status), missing, notes, job.material, 0, 0, 0.0

    if ratio <= desk.skip_void:
        notes.append(f"Void {ratio:.0%} under {desk.skip_void:.0%} skip — ship with no fill")
        return "pass", "skip", missing, notes, "none", 0, 0, 1.0

    chosen = recommend_material(job, desk, ratio)
    requested = desk.default_fill if job.material == "auto" else job.material
    issue = material_issue(requested, job, desk, ratio)

    hard_reject = requested in ("peanuts",) or (
        job.family == "steel" and requested not in ("dunnage_bag", "blocking", "auto")
    ) or (
        requested in ("dunnage_bag", "blocking") and job.dest in ("parcel", "store")
    ) or (
        requested == "dunnage_bag"
        and desk.mode in CARTON_MODES
        and job.dest not in ("trailer", "ocean")
    ) or (
        job.hazmat
        and requested in ("foam", "peanuts", "air_pillow")
        and (desk.mode in TRAILER_MODES or job.dest in ("trailer", "ocean"))
    )

    if issue and hard_reject:
        status = _reject_or_escalate(job, desk, notes, issue)
        missing.append("material")
        return status, recommend(status), missing, notes, requested, job.fill_units or 0, 0, 0.0

    if issue:
        notes.append(issue)
        missing.append("material")
        alt = chosen if chosen != requested and material_issue(chosen, job, desk, ratio) is None else None
        if alt:
            notes.append(f"Switch fill to {alt.replace('_', ' ')}")
        return "hold", "switch_fill", missing, notes, requested, job.fill_units or 0, 0, 0.0

    if requested in ("kraft", "honeycomb") and job.moisture == "wet":
        notes.append(f"Wet dock — {requested.replace('_', ' ')} will slump; wrap or sheet first")
        missing.append("moisture")
        return "hold", "wrap_first", missing, notes, requested, 0, 0, 0.0

    if requested == "blocking" and (job.dest in ("export", "ocean") or desk.mode in ("export", "ocean")):
        if not job.ispm15:
            notes.append("Export / ocean lumber blocking needs an ISPM-15 stamp")
            missing.append("ispm15")
            return "hold", "add_ispm", missing, notes, requested, 0, 0, 0.0

    if job.hazmat and requested not in ("dunnage_bag", "blocking") and (
        desk.mode in TRAILER_MODES or job.dest in ("trailer", "ocean")
    ):
        status = _reject_or_escalate(
            job, desk, notes, "Hazmat void in a trailer / container needs bags or blocking"
        )
        missing.append("hazmat")
        return status, recommend(status), missing, notes, requested, 0, 0, 0.0

    needed = units_needed(chosen, job, desk)
    units = needed if job.fill_units is None else job.fill_units
    cover = cover_of(chosen, units, job, desk)
    spec = None if chosen in ("none",) else get_material(chosen)
    unit_name = spec.unit if spec else "unit"
    if units < needed or cover + 1e-9 < desk.cover:
        notes.append(
            f"{units} {unit_name}(s) cover {cover:.0%} of {void / 1_000_000:.2f} L void; "
            f"need {needed} to reach {desk.cover:.0%}"
        )
        missing.append("fill")
        return "refill", "add_fill", missing, notes, chosen, units, needed, cover

    notes.append(
        f"{units}× {chosen.replace('_', ' ')} covers {cover:.0%} of {void / 1_000_000:.2f} L "
        f"void ({ratio:.0%}) — fill and ship"
    )
    return "pass", "fill", missing, notes, chosen, units, needed, cover


def assign_slots(
    jobs: list[Job], clocks: list[JobBoard], slots: int
) -> tuple[set[str], set[str]]:
    """Export / ocean / VIP first, then earliest arrival, then id. A job that does not fit waits."""
    by_id = {job.job_id: job for job in jobs}
    remaining = slots
    on_station: set[str] = set()
    waiting: set[str] = set()
    queued = sorted(
        [
            clock
            for clock in clocks
            if clock.disposition == "open" and clock.action in STATION_ACTIONS
        ],
        key=lambda clock: (
            -DEST_RANK.get(by_id[clock.job_id].dest, 0),
            -CLASS_RANK.get(by_id[clock.job_id].customer_class, 0),
            clock.arrived_at,
            clock.job_id,
        ),
    )
    blocked = False
    for clock in queued:
        job = by_id[clock.job_id]
        if blocked or job.stations > remaining:
            waiting.add(job.job_id)
            blocked = True
            continue
        on_station.add(job.job_id)
        remaining -= job.stations
    return on_station, waiting


@dataclass
class JobBoard:
    job_id: str
    sku: str
    family: str
    customer: str
    customer_class: str
    dest: str
    box_l_mm: int
    box_w_mm: int
    box_h_mm: int
    cargo_l_mm: int
    cargo_w_mm: int
    cargo_h_mm: int
    weight_kg: float
    material: str
    fill_units: int
    needed: int
    moisture: str
    ispm15: bool
    hazmat: bool
    stations: int
    arrived_at: datetime
    remaining_min: int
    missing: list[str]
    status: str
    action: str
    disposition: str
    on_station: bool
    hot_sku: bool
    closed_at: datetime | None
    score: int
    required: int
    void_mm3: int
    void_pct: int
    cover: float
    notes: list[str]
    gaps: list[dict[str, object]]

    def as_dict(self) -> dict[str, object]:
        return {
            "job_id": self.job_id,
            "sku": self.sku,
            "family": self.family,
            "customer": self.customer,
            "customer_class": self.customer_class,
            "dest": self.dest,
            "box_l_mm": self.box_l_mm,
            "box_w_mm": self.box_w_mm,
            "box_h_mm": self.box_h_mm,
            "cargo_l_mm": self.cargo_l_mm,
            "cargo_w_mm": self.cargo_w_mm,
            "cargo_h_mm": self.cargo_h_mm,
            "weight_kg": self.weight_kg,
            "material": self.material,
            "fill_units": self.fill_units,
            "needed": self.needed,
            "moisture": self.moisture,
            "ispm15": self.ispm15,
            "hazmat": self.hazmat,
            "stations": self.stations,
            "arrived_at": _fmt(self.arrived_at),
            "remaining_min": self.remaining_min,
            "missing": list(self.missing),
            "status": self.status,
            "action": self.action,
            "disposition": self.disposition,
            "on_station": self.on_station,
            "hot_sku": self.hot_sku,
            "closed_at": None if self.closed_at is None else _fmt(self.closed_at),
            "score": self.score,
            "required": self.required,
            "void_mm3": self.void_mm3,
            "void_pct": self.void_pct,
            "cover": self.cover,
            "notes": list(self.notes),
            "gaps": list(self.gaps),
        }


@dataclass
class PlanResult:
    desk: dict[str, object]
    jobs: list[JobBoard]
    station_order: list[str]
    queued: list[str]
    holds: list[str]
    refills: list[str]
    rejects: list[str]
    escalations: list[str]
    status: str
    reason: str
    passed: int
    hold: int
    refill: int
    waiting: int
    reject: int
    escalate: int
    open_jobs: int
    slots_used: int
    notes: list[str] = field(default_factory=list)

    @property
    def all_ok(self) -> bool:
        return self.status in ("pass", "filled")

    @property
    def pallets(self) -> list[JobBoard]:
        return self.jobs

    @property
    def lines(self) -> list[JobBoard]:
        return self.jobs

    def as_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "all_ok": self.all_ok,
            "reason": self.reason,
            "passed": self.passed,
            "hold": self.hold,
            "refill": self.refill,
            "waiting": self.waiting,
            "reject": self.reject,
            "escalate": self.escalate,
            "open_jobs": self.open_jobs,
            "open_pallets": self.open_jobs,
            "slots_used": self.slots_used,
            "station_order": list(self.station_order),
            "queued": list(self.queued),
            "holds": list(self.holds),
            "refills": list(self.refills),
            "restraps": list(self.refills),
            "rejects": list(self.rejects),
            "escalations": list(self.escalations),
            "desk": self.desk,
            "jobs": [job.as_dict() for job in self.jobs],
            "pallets": [job.as_dict() for job in self.jobs],
            "board": [job.as_dict() for job in self.jobs],
            "lines": [job.as_dict() for job in self.jobs],
            "notes": list(self.notes),
        }


def _clock_job(job: Job, desk: Desk, waiting: bool = False) -> JobBoard:
    remaining_min = int(round((desk.as_of - job.arrived_at).total_seconds() / 60.0))
    status, hint, missing, notes, material, units, needed, cover = classify_job(job, desk)
    queued = False
    if waiting and job.disposition == "open" and hint in STATION_ACTIONS:
        status = "wait"
        queued = True
        missing = list(missing) + ["station"]
        notes.append(
            f"Waiting for a fill station ({job.stations} head(s); desk holds {desk.fill_stations})"
        )
        hint = "queue"
    action = recommend(status, action_hint=hint, queued=queued)
    ratio = void_ratio(job)
    return JobBoard(
        job_id=job.job_id,
        sku=job.sku,
        family=job.family,
        customer=job.customer,
        customer_class=job.customer_class,
        dest=job.dest,
        box_l_mm=job.box_l_mm,
        box_w_mm=job.box_w_mm,
        box_h_mm=job.box_h_mm,
        cargo_l_mm=job.cargo_l_mm,
        cargo_w_mm=job.cargo_w_mm,
        cargo_h_mm=job.cargo_h_mm,
        weight_kg=job.weight_kg,
        material=material,
        fill_units=units,
        needed=needed,
        moisture=job.moisture,
        ispm15=job.ispm15,
        hazmat=job.hazmat,
        stations=job.stations,
        arrived_at=job.arrived_at,
        remaining_min=remaining_min,
        missing=missing,
        status=status,
        action=action,
        disposition=job.disposition,
        on_station=False,
        hot_sku=is_hot(job, desk),
        closed_at=job.closed_at,
        score=int(round(cover * 100)),
        required=0 if hint == "skip" else int(round(desk.cover * 100)),
        void_mm3=void_mm3(job),
        void_pct=int(round(ratio * 100)),
        cover=cover,
        notes=notes,
        gaps=[gap.as_dict() for gap in derived_gaps(job)],
    )


def run_plan(ticket: Ticket) -> PlanResult:
    draft = [_clock_job(job, ticket.desk) for job in ticket.jobs]
    on_station, waiting = assign_slots(ticket.jobs, draft, ticket.desk.fill_stations)
    clocks = [
        _clock_job(job, ticket.desk, waiting=job.job_id in waiting) for job in ticket.jobs
    ]
    for clock in clocks:
        clock.on_station = clock.job_id in on_station
    open_jobs = [job for job in clocks if job.disposition == "open"]
    station_order = [
        job.job_id
        for job in sorted(
            [job for job in open_jobs if job.action in STATION_ACTIONS],
            key=lambda job: (job.arrived_at, job.job_id),
        )
        if job.on_station
    ]
    queued = [job.job_id for job in open_jobs if job.action == "queue"]
    holds = [job.job_id for job in open_jobs if job.status == "hold"]
    refills = [job.job_id for job in open_jobs if job.status == "refill"]
    rejects = [job.job_id for job in open_jobs if job.status == "reject"]
    escalations = [job.job_id for job in open_jobs if job.status == "escalate"]

    if not open_jobs:
        board_status = "filled"
        reason = "lane_cleared"
    else:
        board_status = "pass"
        for job in open_jobs:
            board_status = _worse(board_status, job.status)
        reason = {
            "escalate": "supervisor",
            "reject": "quarantine",
            "wait": "station_wait",
            "refill": "add_fill",
            "hold": "hold_kit",
            "pass": "ship",
        }.get(board_status, board_status)
        if board_status == "wait" and queued:
            reason = "station_wait"

    notes = [note for job in clocks for note in job.notes]
    if station_order:
        notes.append("Fill first: " + " → ".join(station_order))
    elif not open_jobs:
        notes.append("No open fill jobs on the desk")
    elif not station_order and any(job.status in ("hold", "refill", "wait") for job in open_jobs):
        notes.append("Open jobs still waiting on a station or kit — nothing to ship")

    return PlanResult(
        desk=ticket.desk.as_dict(),
        jobs=clocks,
        station_order=station_order,
        queued=queued,
        holds=holds,
        refills=refills,
        rejects=rejects,
        escalations=escalations,
        status=board_status,
        reason=reason,
        passed=sum(1 for job in open_jobs if job.status == "pass"),
        hold=sum(1 for job in open_jobs if job.status == "hold"),
        refill=sum(1 for job in open_jobs if job.status == "refill"),
        waiting=sum(1 for job in open_jobs if job.status == "wait"),
        reject=sum(1 for job in open_jobs if job.status == "reject"),
        escalate=sum(1 for job in open_jobs if job.status == "escalate"),
        open_jobs=len(open_jobs),
        slots_used=sum(job.stations for job in clocks if job.on_station),
        notes=notes,
    )
