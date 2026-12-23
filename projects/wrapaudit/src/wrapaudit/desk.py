"""Stamp wrap jobs and fill FIFO wrap-station slots."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .catalog import CLASS_RANK, DEST_RANK, STATUS_RANK, get_family
from .model import Desk, Pallet, Ticket, _fmt

STATION_ACTIONS = {"rewrap", "add_sheet", "add_boards", "send_machine", "unwind"}


def effective_wraps(pallet: Pallet) -> int:
    return max(0, pallet.wraps - pallet.tears - 2 * pallet.holes)


def method_factor(pallet: Pallet) -> float:
    return 1.0 if pallet.method == "machine" else 0.75


def containment_score(pallet: Pallet) -> float:
    overlap_f = pallet.overlap_pct / 50.0
    pretension_f = pallet.pretension_pct / 50.0
    return (
        pallet.film_micron
        * effective_wraps(pallet)
        * overlap_f
        * pretension_f
        * method_factor(pallet)
        * 10.0
    )


def required_containment(pallet: Pallet, desk: Desk) -> float:
    family = get_family(pallet.family)
    height_f = 1.0 + max(0, pallet.height_mm - 1200) / 2000.0
    weight_f = 1.0 + max(0.0, pallet.weight_kg - 400.0) / 2000.0
    return desk.base_containment * family.factor * height_f * weight_f


def min_wraps_needed(pallet: Pallet, desk: Desk) -> int:
    extra = desk.hand_extra if pallet.method == "hand" else 0
    return desk.min_wraps + extra


def need_top_sheet(pallet: Pallet, desk: Desk) -> bool:
    return desk.top_sheet or pallet.dest in ("export", "yard", "cold")


def need_corner_boards(pallet: Pallet, desk: Desk) -> bool:
    return desk.corner_boards or (pallet.dest == "export" and pallet.family == "bottles")


def is_hot(pallet: Pallet, desk: Desk) -> bool:
    return pallet.hot_sku or desk.watching(pallet.sku)


def is_sensitive(pallet: Pallet, desk: Desk) -> bool:
    if pallet.customer_class in ("priority", "sla"):
        return True
    if pallet.dest == "export" or desk.mode == "export":
        return True
    return is_hot(pallet, desk)


def recommend(status: str, action_hint: str = "", queued: bool = False) -> str:
    if status == "wait" and queued:
        return "queue"
    if status == "hold" and action_hint:
        return action_hint
    return {
        "pass": "ship",
        "hold": "add_sheet",
        "rewrap": "rewrap",
        "wait": "queue",
        "reject": "quarantine",
        "escalate": "supervisor",
        "wrapped": "done",
        "rejected": "done",
        "held": "done",
    }.get(status, "done")


def _worse(left: str, right: str) -> str:
    return left if STATUS_RANK.get(left, 0) >= STATUS_RANK.get(right, 0) else right


def _reject_or_escalate(pallet: Pallet, desk: Desk, notes: list[str], why: str) -> str:
    notes.append(why)
    if is_sensitive(pallet, desk):
        reasons = []
        if pallet.customer_class in ("priority", "sla"):
            reasons.append(f"{pallet.customer_class} customer")
        if pallet.dest == "export" or desk.mode == "export":
            reasons.append("export load")
        if is_hot(pallet, desk):
            reasons.append("hot SKU")
        notes.append("Escalate — " + ", ".join(reasons) if reasons else "Escalate")
        return "escalate"
    return "reject"


def classify_pallet(pallet: Pallet, desk: Desk) -> tuple[str, str, list[str], list[str]]:
    """Return status, action hint, missing tags, notes."""
    notes: list[str] = []
    missing: list[str] = []
    score = containment_score(pallet)
    required = required_containment(pallet, desk)
    wraps_need = min_wraps_needed(pallet, desk)

    if pallet.disposition == "wrapped":
        notes.append(f"Wrapped at {_fmt(pallet.closed_at)}" if pallet.closed_at else "Wrapped")
        return "wrapped", "done", missing, notes
    if pallet.disposition == "rejected":
        notes.append(f"Rejected at {_fmt(pallet.closed_at)}" if pallet.closed_at else "Rejected")
        return "rejected", "done", missing, notes
    if pallet.disposition == "held":
        notes.append(f"Held at {_fmt(pallet.closed_at)}" if pallet.closed_at else "Held")
        return "held", "done", missing, notes

    if pallet.holes > desk.max_holes:
        status = _reject_or_escalate(
            pallet,
            desk,
            notes,
            f"Puncture {pallet.holes} over max {desk.max_holes} — quarantine the load",
        )
        missing.append("film")
        return status, recommend(status), missing, notes

    if pallet.height_mm > desk.max_height_mm:
        status = _reject_or_escalate(
            pallet,
            desk,
            notes,
            f"Height {pallet.height_mm} mm over wrapper max {desk.max_height_mm} mm",
        )
        missing.append("height")
        return status, recommend(status), missing, notes

    thin_floor = 0.7 * desk.min_micron
    if pallet.film_micron < thin_floor or (
        pallet.film_micron < desk.min_micron and desk.mode == "export"
    ):
        status = _reject_or_escalate(
            pallet,
            desk,
            notes,
            f"Film {pallet.film_micron} µm under {desk.min_micron} µm "
            f"{'export spec' if desk.mode == 'export' else 'safety floor'} — extra wraps will not save it",
        )
        missing.append("film")
        return status, recommend(status), missing, notes

    if desk.crush_max_wraps is not None and pallet.wraps > desk.crush_max_wraps:
        notes.append(
            f"{pallet.wraps} wraps over display crush cap {desk.crush_max_wraps} — unwind"
        )
        missing.append("unwind")
        return "hold", "unwind", missing, notes

    if pallet.method == "hand" and not desk.allow_hand:
        notes.append(f"{desk.mode} lane does not accept hand wrap — send to the machine")
        missing.append("machine")
        return "hold", "send_machine", missing, notes

    if pallet.tears > desk.max_tears:
        notes.append(f"Tears {pallet.tears} over max {desk.max_tears} — rewrap")
        missing.append("film")
        return "rewrap", "rewrap", missing, notes

    if desk.lock_to_pallet and not pallet.lock_to_pallet:
        missing.append("lock")
        notes.append("Film does not lock the load to the pallet — rewrap the skirt")
    if need_top_sheet(pallet, desk) and not pallet.top_sheet:
        missing.append("sheet")
        notes.append(
            f"Top sheet required for {pallet.dest if pallet.dest in ('export', 'yard', 'cold') else desk.mode} dest"
        )
    if need_corner_boards(pallet, desk) and not pallet.corner_boards:
        missing.append("boards")
        notes.append("Corner boards required for this export / bottle load")

    if missing:
        if "boards" in missing:
            return "hold", "add_boards", missing, notes
        if "sheet" in missing:
            return "hold", "add_sheet", missing, notes
        return "hold", "rewrap", missing, notes

    short: list[str] = []
    if pallet.top_wraps < desk.min_top_wraps:
        short.append(f"top wraps {pallet.top_wraps}/{desk.min_top_wraps}")
    if pallet.bottom_wraps < desk.min_bottom_wraps:
        short.append(f"bottom wraps {pallet.bottom_wraps}/{desk.min_bottom_wraps}")
    if pallet.overlap_pct < desk.min_overlap:
        short.append(f"overlap {pallet.overlap_pct}/{desk.min_overlap}%")
    if pallet.pretension_pct < desk.min_pretension:
        short.append(f"pretension {pallet.pretension_pct}/{desk.min_pretension}%")
    if pallet.wraps < wraps_need:
        short.append(f"wraps {pallet.wraps}/{wraps_need}")
    if short:
        notes.append("Short of spec: " + ", ".join(short) + " — rewrap")
        missing.extend(part.split()[0] for part in short)
        return "rewrap", "rewrap", missing, notes

    if pallet.film_micron < desk.min_micron:
        if score >= required:
            notes.append(
                f"Film {pallet.film_micron} µm under {desk.min_micron} µm, "
                f"containment {round(score)} still covers required {round(required)}"
            )
            return "pass", "ship", missing, notes
        notes.append(
            f"Film {pallet.film_micron} µm under {desk.min_micron} µm "
            f"and containment {round(score)} < {round(required)} — rewrap"
        )
        missing.append("film")
        return "rewrap", "rewrap", missing, notes

    if score < required:
        notes.append(
            f"Containment {round(score)} under required {round(required)} — add wraps"
        )
        missing.append("containment")
        return "rewrap", "rewrap", missing, notes

    notes.append(
        f"Containment {round(score)} covers {round(required)} — ship"
    )
    return "pass", "ship", missing, notes


def assign_slots(
    pallets: list[Pallet], clocks: list[PalletBoard], slots: int
) -> tuple[set[str], set[str]]:
    """Export / VIP first, then earliest wrap, then id. A pallet that does not fit waits."""
    by_id = {pallet.pallet_id: pallet for pallet in pallets}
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
            -DEST_RANK.get(by_id[clock.pallet_id].dest, 0),
            -CLASS_RANK.get(by_id[clock.pallet_id].customer_class, 0),
            clock.wrapped_at,
            clock.pallet_id,
        ),
    )
    blocked = False
    for clock in queued:
        pallet = by_id[clock.pallet_id]
        if blocked or pallet.stations > remaining:
            waiting.add(pallet.pallet_id)
            blocked = True
            continue
        on_station.add(pallet.pallet_id)
        remaining -= pallet.stations
    return on_station, waiting


@dataclass
class PalletBoard:
    pallet_id: str
    sku: str
    family: str
    customer: str
    customer_class: str
    dest: str
    height_mm: int
    weight_kg: float
    film_micron: int
    wraps: int
    overlap_pct: int
    pretension_pct: int
    top_wraps: int
    bottom_wraps: int
    lock_to_pallet: bool
    top_sheet: bool
    corner_boards: bool
    tears: int
    holes: int
    method: str
    stations: int
    wrapped_at: datetime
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
    effective_wraps: int
    notes: list[str]

    def as_dict(self) -> dict[str, object]:
        return {
            "pallet_id": self.pallet_id,
            "sku": self.sku,
            "family": self.family,
            "customer": self.customer,
            "customer_class": self.customer_class,
            "dest": self.dest,
            "height_mm": self.height_mm,
            "weight_kg": self.weight_kg,
            "film_micron": self.film_micron,
            "wraps": self.wraps,
            "overlap_pct": self.overlap_pct,
            "pretension_pct": self.pretension_pct,
            "top_wraps": self.top_wraps,
            "bottom_wraps": self.bottom_wraps,
            "lock_to_pallet": self.lock_to_pallet,
            "top_sheet": self.top_sheet,
            "corner_boards": self.corner_boards,
            "tears": self.tears,
            "holes": self.holes,
            "method": self.method,
            "stations": self.stations,
            "wrapped_at": _fmt(self.wrapped_at),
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
            "effective_wraps": self.effective_wraps,
            "notes": list(self.notes),
        }


@dataclass
class PlanResult:
    desk: dict[str, object]
    pallets: list[PalletBoard]
    station_order: list[str]
    queued: list[str]
    holds: list[str]
    rewraps: list[str]
    rejects: list[str]
    escalations: list[str]
    status: str
    reason: str
    passed: int
    hold: int
    rewrap: int
    waiting: int
    reject: int
    escalate: int
    open_pallets: int
    slots_used: int
    notes: list[str] = field(default_factory=list)

    @property
    def all_ok(self) -> bool:
        return self.status in ("pass", "wrapped")

    @property
    def lines(self) -> list[PalletBoard]:
        return self.pallets

    def as_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "all_ok": self.all_ok,
            "reason": self.reason,
            "passed": self.passed,
            "hold": self.hold,
            "rewrap": self.rewrap,
            "waiting": self.waiting,
            "reject": self.reject,
            "escalate": self.escalate,
            "open_pallets": self.open_pallets,
            "slots_used": self.slots_used,
            "station_order": list(self.station_order),
            "queued": list(self.queued),
            "holds": list(self.holds),
            "rewraps": list(self.rewraps),
            "rejects": list(self.rejects),
            "escalations": list(self.escalations),
            "desk": self.desk,
            "pallets": [pallet.as_dict() for pallet in self.pallets],
            "board": [pallet.as_dict() for pallet in self.pallets],
            "lines": [pallet.as_dict() for pallet in self.pallets],
            "notes": list(self.notes),
        }


def _clock_pallet(pallet: Pallet, desk: Desk, waiting: bool = False) -> PalletBoard:
    remaining_min = int(round((desk.as_of - pallet.wrapped_at).total_seconds() / 60.0))
    status, hint, missing, notes = classify_pallet(pallet, desk)
    queued = False
    if waiting and pallet.disposition == "open" and hint in STATION_ACTIONS:
        status = "wait"
        queued = True
        missing = list(missing) + ["station"]
        notes.append(
            f"Waiting for a wrap station ({pallet.stations} head(s); desk holds {desk.wrap_stations})"
        )
        hint = "queue"
    action = recommend(status, action_hint=hint, queued=queued)
    return PalletBoard(
        pallet_id=pallet.pallet_id,
        sku=pallet.sku,
        family=pallet.family,
        customer=pallet.customer,
        customer_class=pallet.customer_class,
        dest=pallet.dest,
        height_mm=pallet.height_mm,
        weight_kg=pallet.weight_kg,
        film_micron=pallet.film_micron,
        wraps=pallet.wraps,
        overlap_pct=pallet.overlap_pct,
        pretension_pct=pallet.pretension_pct,
        top_wraps=pallet.top_wraps,
        bottom_wraps=pallet.bottom_wraps,
        lock_to_pallet=pallet.lock_to_pallet,
        top_sheet=pallet.top_sheet,
        corner_boards=pallet.corner_boards,
        tears=pallet.tears,
        holes=pallet.holes,
        method=pallet.method,
        stations=pallet.stations,
        wrapped_at=pallet.wrapped_at,
        remaining_min=remaining_min,
        missing=missing,
        status=status,
        action=action,
        disposition=pallet.disposition,
        on_station=False,
        hot_sku=is_hot(pallet, desk),
        closed_at=pallet.closed_at,
        score=int(round(containment_score(pallet))),
        required=int(round(required_containment(pallet, desk))),
        effective_wraps=effective_wraps(pallet),
        notes=notes,
    )


def run_plan(ticket: Ticket) -> PlanResult:
    draft = [_clock_pallet(pallet, ticket.desk) for pallet in ticket.pallets]
    on_station, waiting = assign_slots(ticket.pallets, draft, ticket.desk.wrap_stations)
    clocks = [
        _clock_pallet(pallet, ticket.desk, waiting=pallet.pallet_id in waiting)
        for pallet in ticket.pallets
    ]
    for clock in clocks:
        clock.on_station = clock.pallet_id in on_station
    open_pallets = [pallet for pallet in clocks if pallet.disposition == "open"]
    station_order = [
        pallet.pallet_id
        for pallet in sorted(
            [pallet for pallet in open_pallets if pallet.action in STATION_ACTIONS],
            key=lambda pallet: (pallet.wrapped_at, pallet.pallet_id),
        )
        if pallet.on_station
    ]
    queued = [pallet.pallet_id for pallet in open_pallets if pallet.action == "queue"]
    holds = [pallet.pallet_id for pallet in open_pallets if pallet.status == "hold"]
    rewraps = [pallet.pallet_id for pallet in open_pallets if pallet.status == "rewrap"]
    rejects = [pallet.pallet_id for pallet in open_pallets if pallet.status == "reject"]
    escalations = [pallet.pallet_id for pallet in open_pallets if pallet.status == "escalate"]

    if not open_pallets:
        board_status = "wrapped"
        reason = "lane_cleared"
    else:
        board_status = "pass"
        for pallet in open_pallets:
            board_status = _worse(board_status, pallet.status)
        reason = {
            "escalate": "supervisor",
            "reject": "quarantine",
            "wait": "station_wait",
            "rewrap": "rewrap",
            "hold": "hold_kit",
            "pass": "ship",
        }.get(board_status, board_status)
        if board_status == "wait" and queued:
            reason = "station_wait"

    notes = [note for pallet in clocks for note in pallet.notes]
    if station_order:
        notes.append("Wrap first: " + " → ".join(station_order))
    elif not open_pallets:
        notes.append("No open wrap jobs on the desk")
    elif not station_order and any(pallet.status in ("hold", "rewrap", "wait") for pallet in open_pallets):
        notes.append("Open pallets still waiting on a station or kit — nothing to ship")

    return PlanResult(
        desk=ticket.desk.as_dict(),
        pallets=clocks,
        station_order=station_order,
        queued=queued,
        holds=holds,
        rewraps=rewraps,
        rejects=rejects,
        escalations=escalations,
        status=board_status,
        reason=reason,
        passed=sum(1 for pallet in open_pallets if pallet.status == "pass"),
        hold=sum(1 for pallet in open_pallets if pallet.status == "hold"),
        rewrap=sum(1 for pallet in open_pallets if pallet.status == "rewrap"),
        waiting=sum(1 for pallet in open_pallets if pallet.status == "wait"),
        reject=sum(1 for pallet in open_pallets if pallet.status == "reject"),
        escalate=sum(1 for pallet in open_pallets if pallet.status == "escalate"),
        open_pallets=len(open_pallets),
        slots_used=sum(pallet.stations for pallet in clocks if pallet.on_station),
        notes=notes,
    )
