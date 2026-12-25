"""Stamp strap jobs and fill FIFO strap-station slots."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .catalog import CLASS_RANK, DEST_RANK, MATERIAL_FACTOR, STATUS_RANK, get_family, get_material
from .model import Desk, Pallet, Ticket, _fmt

STATION_ACTIONS = {
    "restrap",
    "add_edges",
    "add_girth",
    "send_machine",
    "retension",
    "reseal",
}


def effective_straps(pallet: Pallet) -> float:
    return max(0.0, pallet.vertical + 0.5 * pallet.horizontal - pallet.broken - 2 * pallet.cut)


def method_factor(pallet: Pallet) -> float:
    return 1.0 if pallet.method == "machine" else 0.75


def banding_score(pallet: Pallet) -> float:
    material = MATERIAL_FACTOR[pallet.material]
    return (
        pallet.width_mm
        * effective_straps(pallet)
        * (pallet.tension_n / 1000.0)
        * material
        * method_factor(pallet)
        * 10.0
    )


def required_containment(pallet: Pallet, desk: Desk) -> float:
    family = get_family(pallet.family)
    height_f = 1.0 + max(0, pallet.height_mm - 1200) / 2000.0
    weight_f = 1.0 + max(0.0, pallet.weight_kg - 400.0) / 2000.0
    return desk.base_containment * family.factor * height_f * weight_f


def min_vertical_needed(pallet: Pallet, desk: Desk) -> int:
    extra = desk.hand_extra_vertical if pallet.method == "hand" else 0
    return desk.min_vertical + extra


def need_edges(pallet: Pallet, desk: Desk) -> bool:
    return desk.edge_protectors or pallet.dest == "export" or pallet.family in ("lumber", "coil")


def need_girth(pallet: Pallet, desk: Desk) -> bool:
    return desk.min_horizontal > 0 or pallet.dest == "export" or pallet.family in ("lumber", "coil")


def seal_ok(pallet: Pallet, desk: Desk) -> bool:
    if pallet.material == "steel" and pallet.seal not in ("metal", "notch"):
        return False
    if (pallet.dest == "export" or desk.mode == "export") and pallet.seal == "buckle":
        return False
    return True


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
        "hold": "add_edges",
        "restrap": "restrap",
        "wait": "queue",
        "reject": "quarantine",
        "escalate": "supervisor",
        "strapped": "done",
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
    score = banding_score(pallet)
    required = required_containment(pallet, desk)
    vertical_need = min_vertical_needed(pallet, desk)

    if pallet.disposition == "strapped":
        notes.append(f"Strapped at {_fmt(pallet.closed_at)}" if pallet.closed_at else "Strapped")
        return "strapped", "done", missing, notes
    if pallet.disposition == "rejected":
        notes.append(f"Rejected at {_fmt(pallet.closed_at)}" if pallet.closed_at else "Rejected")
        return "rejected", "done", missing, notes
    if pallet.disposition == "held":
        notes.append(f"Held at {_fmt(pallet.closed_at)}" if pallet.closed_at else "Held")
        return "held", "done", missing, notes

    if pallet.cut > desk.max_cut:
        status = _reject_or_escalate(
            pallet,
            desk,
            notes,
            f"Cut straps {pallet.cut} over max {desk.max_cut} — quarantine the load",
        )
        missing.append("strap")
        return status, recommend(status), missing, notes

    if pallet.height_mm > desk.max_height_mm:
        status = _reject_or_escalate(
            pallet,
            desk,
            notes,
            f"Height {pallet.height_mm} mm over strap-head max {desk.max_height_mm} mm",
        )
        missing.append("height")
        return status, recommend(status), missing, notes

    if desk.steel_only and pallet.material != "steel":
        status = _reject_or_escalate(
            pallet,
            desk,
            notes,
            f"{get_material(pallet.material).name} on a steel-only {desk.mode} lane — "
            "plastic band will not hold this load",
        )
        missing.append("material")
        return status, recommend(status), missing, notes

    thin_floor = 0.7 * desk.min_width_mm
    if pallet.width_mm < thin_floor or (
        pallet.width_mm < desk.min_width_mm and desk.mode in ("export", "lumber", "coil")
    ):
        status = _reject_or_escalate(
            pallet,
            desk,
            notes,
            f"Strap {pallet.width_mm} mm under {desk.min_width_mm} mm "
            f"{desk.mode + ' spec' if desk.mode in ('export', 'lumber', 'coil') else 'safety floor'} "
            "— extra tension will not save it",
        )
        missing.append("width")
        return status, recommend(status), missing, notes

    if desk.crush_max_tension_n is not None and pallet.tension_n > desk.crush_max_tension_n:
        notes.append(
            f"{pallet.tension_n} N over brick crush cap {desk.crush_max_tension_n} N — retension"
        )
        missing.append("retension")
        return "hold", "retension", missing, notes

    if pallet.method == "hand" and not desk.allow_hand:
        notes.append(f"{desk.mode} lane does not accept hand strap — send to the machine")
        missing.append("machine")
        return "hold", "send_machine", missing, notes

    if pallet.broken > desk.max_broken:
        notes.append(f"Broken straps {pallet.broken} over max {desk.max_broken} — restrap")
        missing.append("strap")
        return "restrap", "restrap", missing, notes

    if need_edges(pallet, desk) and not pallet.edge_protectors:
        missing.append("edges")
        notes.append(
            f"Edge protectors required for "
            f"{pallet.dest if pallet.dest == 'export' else pallet.family if pallet.family in ('lumber', 'coil') else desk.mode} load"
        )
    if need_girth(pallet, desk) and pallet.horizontal < 1:
        missing.append("girth")
        notes.append("Girth / horizontal strap required for this export / lumber / coil load")
    if not seal_ok(pallet, desk):
        missing.append("seal")
        if pallet.material == "steel":
            notes.append("Steel band needs a metal or notch seal")
        else:
            notes.append("Export load cannot ship on a buckle — reseal")

    if missing:
        if "edges" in missing:
            return "hold", "add_edges", missing, notes
        if "girth" in missing:
            return "hold", "add_girth", missing, notes
        return "hold", "reseal", missing, notes

    short: list[str] = []
    if pallet.vertical < vertical_need:
        short.append(f"vertical {pallet.vertical}/{vertical_need}")
    if pallet.horizontal < desk.min_horizontal:
        short.append(f"girth {pallet.horizontal}/{desk.min_horizontal}")
    if pallet.tension_n < desk.min_tension_n:
        short.append(f"tension {pallet.tension_n}/{desk.min_tension_n} N")
    if short:
        notes.append("Short of spec: " + ", ".join(short) + " — restrap")
        missing.extend(part.split()[0] for part in short)
        return "restrap", "restrap", missing, notes

    if pallet.width_mm < desk.min_width_mm:
        if score >= required:
            notes.append(
                f"Strap {pallet.width_mm} mm under {desk.min_width_mm} mm, "
                f"banding {round(score)} still covers required {round(required)}"
            )
            return "pass", "ship", missing, notes
        notes.append(
            f"Strap {pallet.width_mm} mm under {desk.min_width_mm} mm "
            f"and banding {round(score)} < {round(required)} — restrap"
        )
        missing.append("width")
        return "restrap", "restrap", missing, notes

    if score < required:
        notes.append(
            f"Banding {round(score)} under required {round(required)} — add straps or tension"
        )
        missing.append("containment")
        return "restrap", "restrap", missing, notes

    notes.append(f"Banding {round(score)} covers {round(required)} — ship")
    return "pass", "ship", missing, notes


def assign_slots(
    pallets: list[Pallet], clocks: list[PalletBoard], slots: int
) -> tuple[set[str], set[str]]:
    """Export / VIP first, then earliest strap, then id. A pallet that does not fit waits."""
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
            clock.strapped_at,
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
    material: str
    width_mm: int
    vertical: int
    horizontal: int
    tension_n: int
    seal: str
    edge_protectors: bool
    broken: int
    cut: int
    method: str
    stations: int
    strapped_at: datetime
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
    effective_straps: float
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
            "material": self.material,
            "width_mm": self.width_mm,
            "vertical": self.vertical,
            "horizontal": self.horizontal,
            "tension_n": self.tension_n,
            "seal": self.seal,
            "edge_protectors": self.edge_protectors,
            "broken": self.broken,
            "cut": self.cut,
            "method": self.method,
            "stations": self.stations,
            "strapped_at": _fmt(self.strapped_at),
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
            "effective_straps": self.effective_straps,
            "notes": list(self.notes),
        }


@dataclass
class PlanResult:
    desk: dict[str, object]
    pallets: list[PalletBoard]
    station_order: list[str]
    queued: list[str]
    holds: list[str]
    restraps: list[str]
    rejects: list[str]
    escalations: list[str]
    status: str
    reason: str
    passed: int
    hold: int
    restrap: int
    waiting: int
    reject: int
    escalate: int
    open_pallets: int
    slots_used: int
    notes: list[str] = field(default_factory=list)

    @property
    def all_ok(self) -> bool:
        return self.status in ("pass", "strapped")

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
            "restrap": self.restrap,
            "waiting": self.waiting,
            "reject": self.reject,
            "escalate": self.escalate,
            "open_pallets": self.open_pallets,
            "slots_used": self.slots_used,
            "station_order": list(self.station_order),
            "queued": list(self.queued),
            "holds": list(self.holds),
            "restraps": list(self.restraps),
            "rejects": list(self.rejects),
            "escalations": list(self.escalations),
            "desk": self.desk,
            "pallets": [pallet.as_dict() for pallet in self.pallets],
            "board": [pallet.as_dict() for pallet in self.pallets],
            "lines": [pallet.as_dict() for pallet in self.pallets],
            "notes": list(self.notes),
        }


def _clock_pallet(pallet: Pallet, desk: Desk, waiting: bool = False) -> PalletBoard:
    remaining_min = int(round((desk.as_of - pallet.strapped_at).total_seconds() / 60.0))
    status, hint, missing, notes = classify_pallet(pallet, desk)
    queued = False
    if waiting and pallet.disposition == "open" and hint in STATION_ACTIONS:
        status = "wait"
        queued = True
        missing = list(missing) + ["station"]
        notes.append(
            f"Waiting for a strap station ({pallet.stations} head(s); desk holds {desk.strap_stations})"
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
        material=pallet.material,
        width_mm=pallet.width_mm,
        vertical=pallet.vertical,
        horizontal=pallet.horizontal,
        tension_n=pallet.tension_n,
        seal=pallet.seal,
        edge_protectors=pallet.edge_protectors,
        broken=pallet.broken,
        cut=pallet.cut,
        method=pallet.method,
        stations=pallet.stations,
        strapped_at=pallet.strapped_at,
        remaining_min=remaining_min,
        missing=missing,
        status=status,
        action=action,
        disposition=pallet.disposition,
        on_station=False,
        hot_sku=is_hot(pallet, desk),
        closed_at=pallet.closed_at,
        score=int(round(banding_score(pallet))),
        required=int(round(required_containment(pallet, desk))),
        effective_straps=effective_straps(pallet),
        notes=notes,
    )


def run_plan(ticket: Ticket) -> PlanResult:
    draft = [_clock_pallet(pallet, ticket.desk) for pallet in ticket.pallets]
    on_station, waiting = assign_slots(ticket.pallets, draft, ticket.desk.strap_stations)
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
            key=lambda pallet: (pallet.strapped_at, pallet.pallet_id),
        )
        if pallet.on_station
    ]
    queued = [pallet.pallet_id for pallet in open_pallets if pallet.action == "queue"]
    holds = [pallet.pallet_id for pallet in open_pallets if pallet.status == "hold"]
    restraps = [pallet.pallet_id for pallet in open_pallets if pallet.status == "restrap"]
    rejects = [pallet.pallet_id for pallet in open_pallets if pallet.status == "reject"]
    escalations = [pallet.pallet_id for pallet in open_pallets if pallet.status == "escalate"]

    if not open_pallets:
        board_status = "strapped"
        reason = "lane_cleared"
    else:
        board_status = "pass"
        for pallet in open_pallets:
            board_status = _worse(board_status, pallet.status)
        reason = {
            "escalate": "supervisor",
            "reject": "quarantine",
            "wait": "station_wait",
            "restrap": "restrap",
            "hold": "hold_kit",
            "pass": "ship",
        }.get(board_status, board_status)
        if board_status == "wait" and queued:
            reason = "station_wait"

    notes = [note for pallet in clocks for note in pallet.notes]
    if station_order:
        notes.append("Strap first: " + " → ".join(station_order))
    elif not open_pallets:
        notes.append("No open strap jobs on the desk")
    elif not station_order and any(pallet.status in ("hold", "restrap", "wait") for pallet in open_pallets):
        notes.append("Open pallets still waiting on a station or kit — nothing to ship")

    return PlanResult(
        desk=ticket.desk.as_dict(),
        pallets=clocks,
        station_order=station_order,
        queued=queued,
        holds=holds,
        restraps=restraps,
        rejects=rejects,
        escalations=escalations,
        status=board_status,
        reason=reason,
        passed=sum(1 for pallet in open_pallets if pallet.status == "pass"),
        hold=sum(1 for pallet in open_pallets if pallet.status == "hold"),
        restrap=sum(1 for pallet in open_pallets if pallet.status == "restrap"),
        waiting=sum(1 for pallet in open_pallets if pallet.status == "wait"),
        reject=sum(1 for pallet in open_pallets if pallet.status == "reject"),
        escalate=sum(1 for pallet in open_pallets if pallet.status == "escalate"),
        open_pallets=len(open_pallets),
        slots_used=sum(pallet.stations for pallet in clocks if pallet.on_station),
        notes=notes,
    )
