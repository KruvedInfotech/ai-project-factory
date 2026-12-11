"""Allergen changeover planner."""

from __future__ import annotations

from dataclasses import dataclass, field

from .catalog import GRADE_RANK, GRADES
from .model import Desk, Job, Sku, Ticket, format_clock, parse_hhmm

RANK = {"ok": 0, "clean": 1, "hold": 2}
ALLERGEN_CLEANS = {"dry_clean", "wet_cip", "validated_cip"}


def _worse(left: str, right: str) -> str:
    return left if RANK.get(left, 0) >= RANK.get(right, 0) else right


def _round_run(cases: int, minutes_per_case: float) -> int:
    minutes = int(round(cases * minutes_per_case))
    return max(1, minutes)


@dataclass
class Changeover:
    from_sku: str | None
    to_sku: str
    job_id: str
    grade: str
    minutes: int
    operators: int
    swab: bool
    tool_swap: bool
    carryover: list[str]
    added: list[str]
    notes: list[str]
    start: str
    end: str

    def as_dict(self) -> dict[str, object]:
        return {
            "from_sku": self.from_sku,
            "to_sku": self.to_sku,
            "job_id": self.job_id,
            "grade": self.grade,
            "minutes": self.minutes,
            "operators": self.operators,
            "swab": self.swab,
            "tool_swap": self.tool_swap,
            "carryover": list(self.carryover),
            "added": list(self.added),
            "notes": list(self.notes),
            "start": self.start,
            "end": self.end,
        }


@dataclass
class Slot:
    job_id: str
    sku: str
    name: str
    cases: int
    contains: list[str]
    claims: list[str]
    start: str
    end: str
    due: str | None
    late: bool
    run_minutes: int
    pin: bool
    changeover: Changeover

    def as_dict(self) -> dict[str, object]:
        return {
            "job_id": self.job_id,
            "sku": self.sku,
            "name": self.name,
            "cases": self.cases,
            "contains": list(self.contains),
            "claims": list(self.claims),
            "start": self.start,
            "end": self.end,
            "due": self.due,
            "late": self.late,
            "run_minutes": self.run_minutes,
            "pin": self.pin,
            "changeover": self.changeover.as_dict(),
        }


@dataclass
class Sequence:
    slots: list[Slot]
    status: str
    reason: str
    cip_minutes: int
    allergen_cleans: int
    swab_holds: int
    late_jobs: int
    finish: str
    notes: list[str] = field(default_factory=list)

    @property
    def order(self) -> list[str]:
        return [slot.job_id for slot in self.slots]

    def as_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "reason": self.reason,
            "cip_minutes": self.cip_minutes,
            "allergen_cleans": self.allergen_cleans,
            "swab_holds": self.swab_holds,
            "late_jobs": self.late_jobs,
            "finish": self.finish,
            "order": self.order,
            "slots": [slot.as_dict() for slot in self.slots],
            "changeovers": [slot.changeover.as_dict() for slot in self.slots],
            "notes": list(self.notes),
        }


@dataclass
class PlanResult:
    desk: dict[str, object]
    original: Sequence
    proposed: Sequence
    saved_minutes: int
    resequence: bool
    status: str
    notes: list[str]

    @property
    def all_ok(self) -> bool:
        return self.status == "ok"

    def as_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "all_ok": self.all_ok,
            "saved_minutes": self.saved_minutes,
            "resequence": self.resequence,
            "cip_minutes": self.original.cip_minutes,
            "allergen_cleans": self.original.allergen_cleans,
            "swab_holds": self.original.swab_holds,
            "late_jobs": self.original.late_jobs,
            "desk": self.desk,
            "original": self.original.as_dict(),
            "proposed": self.proposed.as_dict(),
            "board": [slot.as_dict() for slot in self.original.slots],
            "notes": list(self.notes),
        }


def grade_changeover(outgoing: Sku | None, incoming: Sku, desk: Desk) -> tuple[str, list[str], list[str], bool, list[str]]:
    """Return grade, carryover, added, tool_swap, notes."""
    notes: list[str] = []
    if outgoing is None:
        notes.append("Shift start — line assumed clean")
        return "continue", [], list(incoming.contains), False, notes
    if outgoing.sku == incoming.sku:
        notes.append(f"Continue {incoming.sku}")
        return "continue", [], [], False, notes

    out_set = set(outgoing.contains)
    in_set = set(incoming.contains)
    carryover = _sorted_allergens(out_set - in_set)
    added = _sorted_allergens(in_set - out_set)
    tool_swap = bool(set(carryover) & set(desk.tool_allergens))

    claim_hit = False
    if "allergen_free" in incoming.claims and out_set:
        claim_hit = True
        notes.append(
            f"{incoming.sku} claims allergen_free; {outgoing.sku} still carries {', '.join(sorted(out_set))}"
        )
    if "gluten_free" in incoming.claims and "wheat" in out_set:
        claim_hit = True
        notes.append(f"{incoming.sku} claims gluten_free after wheat on {outgoing.sku}")
    if "vegan" in incoming.claims and out_set & {"milk", "egg"}:
        notes.append(
            f"{incoming.sku} claims vegan after {', '.join(sorted(out_set & {'milk', 'egg'}))} on {outgoing.sku}"
        )

    priority_hit = [item for item in carryover if item in desk.priority]
    if not carryover and not claim_hit:
        grade = desk.like_grade if desk.like_grade in GRADE_RANK else "like_to_like"
        if added:
            notes.append(f"Adding {', '.join(added)} — no allergen CIP")
        else:
            notes.append("Same allergen profile")
        return grade, carryover, added, tool_swap, notes

    if claim_hit or priority_hit:
        if priority_hit:
            notes.append(f"Priority carryover {', '.join(priority_hit)}")
        if carryover and "Priority carryover" not in " ".join(notes):
            notes.append(f"Carryover {', '.join(carryover)}")
        return "validated_cip", carryover, added, tool_swap, notes

    if carryover:
        notes.append(f"Carryover {', '.join(carryover)}")
    packed = outgoing.form == "packed" and incoming.form == "packed"
    if packed or desk.default_clean == "dry_clean":
        grade = "dry_clean"
    else:
        grade = desk.default_clean if desk.default_clean in GRADE_RANK else "wet_cip"
    if grade not in ALLERGEN_CLEANS and grade not in {"flush", "like_to_like"}:
        grade = "wet_cip"
    return grade, carryover, added, tool_swap, notes


def _sorted_allergens(values: set[str]) -> list[str]:
    from .catalog import ALLERGENS

    order = {name: index for index, name in enumerate(ALLERGENS)}
    return sorted(values, key=lambda item: (order.get(item, 99), item))


def _changeover(outgoing: Sku | None, incoming: Sku, job: Job, desk: Desk, clock: int) -> Changeover:
    grade, carryover, added, tool_swap, notes = grade_changeover(outgoing, incoming, desk)
    minutes = int(desk.minutes.get(grade, 0))
    operators = int(desk.operators.get(grade, 0))
    swab = grade in set(desk.swab_grades)
    if swab:
        notes.append("HOLD swab before start")
    if tool_swap:
        notes.append("Swap color-coded utensils")
    return Changeover(
        from_sku=None if outgoing is None else outgoing.sku,
        to_sku=incoming.sku,
        job_id=job.job_id,
        grade=grade,
        minutes=minutes,
        operators=operators,
        swab=swab,
        tool_swap=tool_swap,
        carryover=carryover,
        added=added,
        notes=notes,
        start=format_clock(clock),
        end=format_clock(clock + minutes),
    )


def _sequence(ticket: Ticket, jobs: list[Job]) -> Sequence:
    desk = ticket.desk
    catalog = ticket.sku_map()
    clock = parse_hhmm(desk.shift_start)
    prev: Sku | None = catalog.get(desk.last_sku) if desk.last_sku else None
    slots: list[Slot] = []
    notes: list[str] = []
    status = "ok"
    reason = "like_to_like"

    for job in jobs:
        incoming = catalog[job.sku]
        change = _changeover(prev, incoming, job, desk, clock)
        clock += change.minutes
        run_minutes = _round_run(job.cases, desk.minutes_per_case)
        start = clock
        end = start + run_minutes
        due = job.due_minutes()
        late = due is not None and end > due
        slot = Slot(
            job_id=job.job_id,
            sku=incoming.sku,
            name=incoming.name,
            cases=job.cases,
            contains=list(incoming.contains),
            claims=list(incoming.claims),
            start=format_clock(start),
            end=format_clock(end),
            due=job.due or None,
            late=late,
            run_minutes=run_minutes,
            pin=job.pin,
            changeover=change,
        )
        slots.append(slot)
        mapped = _slot_status(change, late)
        status = _worse(status, mapped)
        if mapped != "ok":
            tag = change.grade if not late else "late"
            notes.append(f"{job.job_id}: {tag}")
        if GRADE_RANK[change.grade] > GRADE_RANK.get(reason, 0) and not late:
            reason = change.grade
        if late:
            reason = "late"
            notes.append(
                f"{job.job_id} finishes {format_clock(end)} after due {job.due}"
            )
        clock = end
        prev = incoming

    cip_minutes = sum(slot.changeover.minutes for slot in slots)
    allergen_cleans = sum(1 for slot in slots if slot.changeover.grade in ALLERGEN_CLEANS)
    swab_holds = sum(1 for slot in slots if slot.changeover.swab)
    late_jobs = sum(1 for slot in slots if slot.late)
    if status == "ok":
        reason = "like_to_like"
        notes.append(f"{len(slots)} job(s) with no allergen CIP")
    elif status == "clean" and reason == "like_to_like":
        reason = "dry_clean" if allergen_cleans else "flush"
    return Sequence(
        slots=slots,
        status=status,
        reason=reason,
        cip_minutes=cip_minutes,
        allergen_cleans=allergen_cleans,
        swab_holds=swab_holds,
        late_jobs=late_jobs,
        finish=format_clock(clock),
        notes=notes,
    )


def _slot_status(change: Changeover, late: bool) -> str:
    if late or change.swab:
        return "hold"
    if change.grade in ALLERGEN_CLEANS:
        return "clean"
    return "ok"


def _sku_sort_key(sku: Sku, desk: Desk) -> tuple[int, int, int, int, str]:
    has = set(sku.contains)
    priority = len(has & set(desk.priority))
    peanut = 1 if "peanut" in has else 0
    sesame = 1 if "sesame" in has else 0
    return (len(has), priority, peanut, sesame, sku.sku)


def _grade_minutes(outgoing: Sku | None, incoming: Sku, desk: Desk) -> tuple[int, int]:
    grade, *_rest = grade_changeover(outgoing, incoming, desk)
    return int(desk.minutes.get(grade, 0)), GRADE_RANK[grade]


def _fill_pins(original: list[Job], movable_order: list[Job]) -> list[Job]:
    result: list[Job | None] = [job if job.pin else None for job in original]
    iterator = iter(movable_order)
    for index, slot in enumerate(result):
        if slot is None:
            result[index] = next(iterator)
    return [job for job in result if job is not None]


def _greedy_order(ticket: Ticket, movable: list[Job], last: Sku | None) -> list[Job]:
    remaining = list(movable)
    ordered: list[Job] = []
    prev = last
    catalog = ticket.sku_map()
    desk = ticket.desk
    while remaining:
        def key(job: Job) -> tuple:
            sku = catalog[job.sku]
            minutes, rank = _grade_minutes(prev, sku, desk)
            return (minutes, rank) + _sku_sort_key(sku, desk) + (job.job_id,)

        remaining.sort(key=key)
        pick = remaining.pop(0)
        ordered.append(pick)
        prev = catalog[pick.sku]
    return ordered


def _resequence(ticket: Ticket) -> list[Job]:
    jobs = list(ticket.jobs)
    catalog = ticket.sku_map()
    desk = ticket.desk
    last = catalog.get(desk.last_sku) if desk.last_sku else None
    movable = [job for job in jobs if not job.pin]
    if not movable:
        return jobs

    by_profile = sorted(movable, key=lambda job: _sku_sort_key(catalog[job.sku], desk) + (job.job_id,))
    greedy = _greedy_order(ticket, movable, last)
    candidates = [
        jobs,
        _fill_pins(jobs, by_profile),
        _fill_pins(jobs, greedy),
    ]

    original = _sequence(ticket, jobs)
    best_jobs = jobs
    best = original
    seen: set[tuple[str, ...]] = set()
    for candidate in candidates:
        signature = tuple(job.job_id for job in candidate)
        if signature in seen:
            continue
        seen.add(signature)
        scored = _sequence(ticket, candidate)
        better_cip = scored.cip_minutes < best.cip_minutes
        not_later = scored.late_jobs <= original.late_jobs
        fewer_swabs = scored.swab_holds < best.swab_holds and scored.cip_minutes <= best.cip_minutes
        if not_later and (better_cip or (scored.cip_minutes == best.cip_minutes and fewer_swabs)):
            best = scored
            best_jobs = candidate
        elif not_later and scored.cip_minutes == best.cip_minutes and scored.late_jobs < best.late_jobs:
            best = scored
            best_jobs = candidate
    return best_jobs


def plan(ticket: Ticket) -> PlanResult:
    original = _sequence(ticket, ticket.jobs)
    proposed_jobs = _resequence(ticket)
    proposed = _sequence(ticket, proposed_jobs)
    saved = original.cip_minutes - proposed.cip_minutes
    resequence = proposed.order != original.order
    notes = list(original.notes)
    if resequence and saved > 0:
        notes.append(
            f"Resequence {' → '.join(proposed.order)} saves {saved} min "
            f"({original.cip_minutes} → {proposed.cip_minutes})"
        )
    elif resequence:
        notes.append(f"Resequence {' → '.join(proposed.order)}")
    else:
        notes.append("Booked order is already the cheapest CIP sequence")
    return PlanResult(
        desk=ticket.desk.as_dict(),
        original=original,
        proposed=proposed,
        saved_minutes=max(0, saved),
        resequence=resequence,
        status=original.status,
        notes=notes,
    )


def grades_payload() -> list[str]:
    return list(GRADES)
