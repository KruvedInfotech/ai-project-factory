"""Count pull time, cook-chill danger zone, cell slots, and the pull-first board."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .catalog import (
    COLD_END_C,
    COLD_WINDOW_MIN,
    HOT_END_C,
    HOT_START_C,
    HOT_WINDOW_MIN,
    STATUS_RANK,
    TOTAL_WINDOW_MIN,
    get_family,
    get_form,
)
from .model import Desk, Lot, Ticket, _fmt


def tau_minutes(form_id: str, thickness_mm: float) -> float:
    spec = get_form(form_id)
    return spec.tau0_min * (thickness_mm / spec.ref_mm) ** spec.exponent


def newton_minutes(t0: float, t1: float, tair: float, tau: float) -> float:
    """Minutes to drop from t0 to t1 in air at tair. Zero if already at or below t1."""
    if t0 <= t1:
        return 0.0
    if tair >= t1:
        raise ValueError("air cannot reach the target temperature")
    if t0 <= tair:
        return 0.0
    return tau * math.log((t0 - tair) / (t1 - tair))


def latent_minutes(form_id: str, thickness_mm: float, water: float, freeze_c: float, tair: float) -> float:
    spec = get_form(form_id)
    drive = max(freeze_c - tair, 1.0)
    return spec.latent_min_per_mm * thickness_mm * water * (20.0 / drive)


def pull_duration_min(
    *,
    form_id: str,
    family_id: str,
    thickness_mm: float,
    start_c: float,
    target_c: float,
    air_c: float,
    water: float | None = None,
) -> float:
    """Minutes from door-close until core hits target (Newton + Plank latent)."""
    family = get_family(family_id)
    water_frac = family.water if water is None else water
    freeze_c = family.freeze_c
    tau = tau_minutes(form_id, thickness_mm)
    if target_c >= freeze_c:
        return newton_minutes(start_c, target_c, air_c, tau)
    cool = newton_minutes(start_c, freeze_c, air_c, tau)
    freeze = latent_minutes(form_id, thickness_mm, water_frac, freeze_c, air_c)
    temper = newton_minutes(freeze_c, target_c, air_c, tau)
    return cool + freeze + temper


def danger_zone(
    *,
    form_id: str,
    thickness_mm: float,
    start_c: float,
    air_c: float,
) -> dict[str, float | bool]:
    """FDA cook-chill windows from 57°C→21°C and 21°C→5°C."""
    tau = tau_minutes(form_id, thickness_mm)
    if start_c > HOT_START_C:
        hot_from = HOT_START_C
    elif start_c > HOT_END_C:
        hot_from = start_c
    else:
        hot_from = None
    try:
        hot_min = 0.0 if hot_from is None else newton_minutes(hot_from, HOT_END_C, air_c, tau)
        if start_c > HOT_END_C:
            cold_min = newton_minutes(HOT_END_C, COLD_END_C, air_c, tau)
        elif start_c > COLD_END_C:
            cold_min = newton_minutes(start_c, COLD_END_C, air_c, tau)
        else:
            cold_min = 0.0
    except ValueError:
        return {
            "hot_min": math.inf,
            "cold_min": math.inf,
            "total_min": math.inf,
            "unsafe": True,
        }
    total = hot_min + cold_min
    unsafe = hot_min > HOT_WINDOW_MIN or cold_min > COLD_WINDOW_MIN or total > TOTAL_WINDOW_MIN
    return {
        "hot_min": round(hot_min, 1),
        "cold_min": round(cold_min, 1),
        "total_min": round(total, 1),
        "unsafe": unsafe,
    }


def assign_slots(lots: list[Lot], slots: int) -> tuple[set[str], set[str]]:
    """FIFO fill. A lot that does not fit waits; later smaller lots do not jump it."""
    remaining = slots
    in_cell: set[str] = set()
    waiting: set[str] = set()
    queued = sorted(
        [lot for lot in lots if lot.status == "in_cell"],
        key=lambda lot: (lot.admitted_at, lot.lot_id),
    )
    blocked = False
    for lot in queued:
        if blocked or lot.pallets > remaining:
            waiting.add(lot.lot_id)
            blocked = True
            continue
        in_cell.add(lot.lot_id)
        remaining -= lot.pallets
    return in_cell, waiting


def cross_contam_ids(lots: list[Lot], in_cell: set[str]) -> set[str]:
    present = [lot for lot in lots if lot.lot_id in in_cell]
    classes = {lot.family_spec().hygiene for lot in present}
    if "raw" in classes and "rte" in classes:
        return {lot.lot_id for lot in present if lot.family_spec().hygiene == "rte"}
    return set()


def lot_status(
    *,
    disposition: str,
    waiting: bool,
    unsafe: bool,
    holds: tuple[str, ...],
    remaining_min: int,
    dwell_min: int,
    watch_min: int,
    overfreeze_min: int,
    max_dwell_min: int,
) -> str:
    if disposition == "pulled":
        return "pulled"
    if disposition == "dumped":
        return "dumped"
    if waiting:
        return "wait"
    if unsafe:
        return "unsafe"
    if holds:
        return "hold"
    if dwell_min > max_dwell_min or remaining_min < -overfreeze_min:
        return "late"
    if remaining_min <= 0:
        return "ready"
    if remaining_min <= watch_min:
        return "watch"
    return "ok"


def recommend(status: str) -> str:
    return {
        "ok": "wait",
        "watch": "stage_pull",
        "ready": "pull_now",
        "wait": "queue",
        "hold": "blocked",
        "late": "pull_now",
        "unsafe": "dump",
        "pulled": "pulled",
        "dumped": "dumped",
    }[status]


def _worse(left: str, right: str) -> str:
    return left if STATUS_RANK.get(left, 0) >= STATUS_RANK.get(right, 0) else right


@dataclass
class LotClock:
    lot_id: str
    sku: str
    family: str
    form: str
    hygiene: str
    thickness_mm: float
    start_c: float
    target_c: float
    freeze_c: float
    water: float
    pallets: int
    admitted_at: datetime
    pull_at: datetime
    duration_min: float
    remaining_min: int
    dwell_min: int
    status: str
    action: str
    holds: list[str]
    disposition: str
    in_cell: bool
    hot_min: float | None
    cold_min: float | None
    pulled_at: datetime | None
    notes: list[str]

    def as_dict(self) -> dict[str, object]:
        return {
            "lot_id": self.lot_id,
            "sku": self.sku,
            "family": self.family,
            "form": self.form,
            "hygiene": self.hygiene,
            "thickness_mm": self.thickness_mm,
            "start_c": self.start_c,
            "target_c": self.target_c,
            "freeze_c": self.freeze_c,
            "water": self.water,
            "pallets": self.pallets,
            "admitted_at": _fmt(self.admitted_at),
            "pull_at": _fmt(self.pull_at),
            "duration_min": self.duration_min,
            "remaining_min": self.remaining_min,
            "dwell_min": self.dwell_min,
            "status": self.status,
            "action": self.action,
            "holds": list(self.holds),
            "disposition": self.disposition,
            "in_cell": self.in_cell,
            "hot_min": self.hot_min,
            "cold_min": self.cold_min,
            "pulled_at": None if self.pulled_at is None else _fmt(self.pulled_at),
            "notes": list(self.notes),
        }


@dataclass
class PlanResult:
    desk: dict[str, object]
    lots: list[LotClock]
    pull_order: list[str]
    blocked: list[str]
    queued: list[str]
    status: str
    reason: str
    ready: int
    watch: int
    holds: int
    late: int
    unsafe: int
    waiting: int
    open_lots: int
    slots_used: int
    notes: list[str] = field(default_factory=list)

    @property
    def all_ok(self) -> bool:
        return self.status == "ok"

    def as_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "all_ok": self.all_ok,
            "reason": self.reason,
            "ready": self.ready,
            "watch": self.watch,
            "holds": self.holds,
            "late": self.late,
            "unsafe": self.unsafe,
            "waiting": self.waiting,
            "open_lots": self.open_lots,
            "slots_used": self.slots_used,
            "pull_order": list(self.pull_order),
            "blocked": list(self.blocked),
            "queued": list(self.queued),
            "desk": self.desk,
            "lots": [lot.as_dict() for lot in self.lots],
            "board": [lot.as_dict() for lot in self.lots],
            "notes": list(self.notes),
        }


def _needs_danger_zone(lot: Lot, desk: Desk) -> bool:
    return desk.mode == "chill" or lot.family == "cooked_rte"


def _air_cannot_reach(air_c: float, target_c: float) -> bool:
    return air_c >= target_c


def _clock_lot(
    lot: Lot,
    desk: Desk,
    waiting: bool,
    extra_holds: tuple[str, ...],
) -> LotClock:
    family = lot.family_spec()
    target = lot.resolved_target(desk)
    water = lot.resolved_water()
    holds = tuple(dict.fromkeys(lot.holds + extra_holds))
    dwell_min = int(round((desk.as_of - lot.admitted_at).total_seconds() / 60.0))
    impossible = _air_cannot_reach(desk.air_c, target)
    duration = 0.0
    zone: dict[str, float | bool] | None = None
    unsafe = False
    if lot.status != "in_cell":
        duration = 0.0
    elif impossible:
        unsafe = True
    else:
        try:
            duration = pull_duration_min(
                form_id=lot.form,
                family_id=lot.family,
                thickness_mm=lot.thickness_mm,
                start_c=lot.start_c,
                target_c=target,
                air_c=desk.air_c,
                water=water,
            )
        except ValueError:
            unsafe = True
            duration = 0.0
        if _needs_danger_zone(lot, desk) and lot.start_c > COLD_END_C:
            zone = danger_zone(
                form_id=lot.form,
                thickness_mm=lot.thickness_mm,
                start_c=lot.start_c,
                air_c=desk.air_c,
            )
            unsafe = unsafe or bool(zone["unsafe"])
    duration_min = round(duration, 1)
    pull_at = lot.admitted_at + timedelta(minutes=duration_min)
    remaining_min = int(round((pull_at - desk.as_of).total_seconds() / 60.0))
    if lot.status != "in_cell":
        remaining_min = 0
        pull_at = lot.pulled_at or lot.admitted_at
    open_status = lot_status(
        disposition=lot.status,
        waiting=waiting,
        unsafe=unsafe,
        holds=holds,
        remaining_min=remaining_min,
        dwell_min=dwell_min,
        watch_min=desk.watch_min,
        overfreeze_min=desk.overfreeze_min,
        max_dwell_min=desk.max_dwell_min,
    )
    action = recommend(open_status)
    notes = _lot_notes(
        lot,
        desk,
        family.hygiene,
        target,
        duration_min,
        remaining_min,
        open_status,
        holds,
        zone,
        impossible,
    )
    return LotClock(
        lot_id=lot.lot_id,
        sku=lot.sku,
        family=lot.family,
        form=lot.form,
        hygiene=family.hygiene,
        thickness_mm=lot.thickness_mm,
        start_c=lot.start_c,
        target_c=target,
        freeze_c=family.freeze_c,
        water=water,
        pallets=lot.pallets,
        admitted_at=lot.admitted_at,
        pull_at=pull_at,
        duration_min=duration_min,
        remaining_min=remaining_min,
        dwell_min=dwell_min,
        status=open_status,
        action=action,
        holds=list(holds),
        disposition=lot.status,
        in_cell=not waiting and lot.status == "in_cell",
        hot_min=None if zone is None else float(zone["hot_min"]),
        cold_min=None if zone is None else float(zone["cold_min"]),
        pulled_at=lot.pulled_at,
        notes=notes,
    )


def _lot_notes(
    lot: Lot,
    desk: Desk,
    hygiene: str,
    target: float,
    duration_min: float,
    remaining_min: int,
    status: str,
    holds: tuple[str, ...],
    zone: dict[str, float | bool] | None,
    impossible: bool,
) -> list[str]:
    notes: list[str] = []
    if lot.form == "pallet" and lot.status == "in_cell":
        notes.append("Whole-pallet cores freeze slowly — break down to cartons when you can")
    if impossible:
        notes.append(f"Cell air {desk.air_c:g}°C is not colder than target {target:g}°C")
    if status == "pulled":
        closed = lot.pulled_at.strftime("%Y-%m-%dT%H:%M") if lot.pulled_at else "—"
        notes.append(f"Pulled at {closed}")
    elif status == "dumped":
        notes.append("Lot was dumped")
    elif status == "wait":
        notes.append(f"Waiting for a slot ({lot.pallets} pallet(s); cell holds {desk.slots})")
    elif status == "unsafe":
        if zone and zone["unsafe"]:
            notes.append(
                f"Cook-chill window missed: {zone['hot_min']} min through 57→21 "
                f"(max {HOT_WINDOW_MIN}), {zone['cold_min']} min through 21→5 "
                f"(max {COLD_WINDOW_MIN})"
            )
        elif not impossible:
            notes.append("Core cannot reach target in this cell")
    elif status == "hold":
        if remaining_min <= 0:
            notes.append(f"Pull was due {-remaining_min} min ago; hold still blocks the door")
        else:
            notes.append(f"{remaining_min} min to pull; hold still blocks the door")
    elif status == "late":
        notes.append(
            f"Pull was { -remaining_min} min ago (duration {duration_min:g} min); "
            f"over-freeze or max dwell"
        )
    elif status == "ready":
        notes.append(f"Core at {target:g}°C — pull now ({duration_min:g} min cycle)")
    elif status == "watch":
        notes.append(f"{remaining_min} min to pull at {_fmt(lot.admitted_at + timedelta(minutes=duration_min))}")
    else:
        notes.append(f"{remaining_min} min remain; pull after {duration_min:g} min in cell")
    if holds:
        notes.append("Hold " + ", ".join(holds) + " blocks the pull board")
    if desk.door == "shared" and status in ("watch", "ready", "late"):
        notes.append("Shared door — stage neighbours and pull together when you can")
    if hygiene == "rte" and "cross_contam" not in holds and lot.status == "in_cell":
        pass
    return notes


def run_plan(ticket: Ticket) -> PlanResult:
    in_cell, waiting = assign_slots(ticket.lots, ticket.desk.slots)
    extra = cross_contam_ids(ticket.lots, in_cell)
    clocks = [
        _clock_lot(
            lot,
            ticket.desk,
            waiting=lot.lot_id in waiting,
            extra_holds=("cross_contam",) if lot.lot_id in extra else (),
        )
        for lot in ticket.lots
    ]
    if extra:
        for clock in clocks:
            if clock.lot_id in extra and "Raw and RTE share this cell — RTE is blocked" not in clock.notes:
                clock.notes.append("Raw and RTE share this cell — RTE is blocked")

    open_lots = [lot for lot in clocks if lot.status not in ("pulled", "dumped")]
    blocked = [lot.lot_id for lot in open_lots if lot.action == "blocked"]
    queued = [lot.lot_id for lot in open_lots if lot.status == "wait"]
    pullable = [lot for lot in open_lots if lot.action in ("stage_pull", "pull_now", "wait")]
    pullable.sort(key=lambda lot: (lot.remaining_min, lot.lot_id))
    pull_order = [lot.lot_id for lot in pullable if lot.status in ("watch", "ready", "late", "ok")]

    board_status = "ok"
    reason = "on_track"
    for lot in open_lots:
        board_status = _worse(board_status, lot.status)
    if board_status == "unsafe":
        reason = "food_safety"
    elif board_status == "late":
        reason = "overdue"
    elif board_status == "hold":
        reason = "qa_hold"
    elif board_status == "wait":
        reason = "slot_wait"
    elif board_status == "ready":
        reason = "pull_now"
    elif board_status == "watch":
        reason = "pull_window"
    elif not open_lots:
        reason = "cell_cleared"

    notes = [note for lot in clocks for note in lot.notes]
    if pull_order:
        notes.append("Pull first: " + " → ".join(pull_order))
    elif blocked and not pull_order and not queued:
        notes.append("Every open lot is on hold — nothing to pull")
    elif not open_lots:
        notes.append("No lots in the cell")

    ready = sum(1 for lot in open_lots if lot.status == "ready")
    watch = sum(1 for lot in open_lots if lot.status == "watch")
    holds = sum(1 for lot in open_lots if lot.status == "hold")
    late = sum(1 for lot in open_lots if lot.status == "late")
    unsafe = sum(1 for lot in open_lots if lot.status == "unsafe")
    waiting_n = sum(1 for lot in open_lots if lot.status == "wait")
    slots_used = sum(lot.pallets for lot in clocks if lot.in_cell)
    return PlanResult(
        desk=ticket.desk.as_dict(),
        lots=clocks,
        pull_order=pull_order,
        blocked=blocked,
        queued=queued,
        status=board_status,
        reason=reason,
        ready=ready,
        watch=watch,
        holds=holds,
        late=late,
        unsafe=unsafe,
        waiting=waiting_n,
        open_lots=len(open_lots),
        slots_used=slots_used,
        notes=notes,
    )
