"""Check trucks in at the gate: book, papers, clock, then a door or a stall."""

from __future__ import annotations

from dataclasses import dataclass, field

from .catalog import format_hhmm, service_minutes
from .model import Appointment, Arrival, Book, Resource

STATUS_RANK = {"in": 0, "hold": 1, "reject": 2}


def _worst(*statuses: str) -> str:
    return max(statuses, key=lambda item: STATUS_RANK.get(item, 0), default="in")


@dataclass
class Decision:
    trailer: str
    appointment_id: str
    carrier: str
    scac: str
    arrive_min: int
    expected_min: int | None
    mode: str
    commodity: str
    status: str
    reason: str
    resource_id: str = ""
    resource_kind: str = ""
    check_in_min: int | None = None
    start_min: int | None = None
    end_min: int | None = None
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "trailer": self.trailer,
            "appointment_id": self.appointment_id,
            "carrier": self.carrier,
            "scac": self.scac,
            "arrive": format_hhmm(self.arrive_min),
            "arrive_min": self.arrive_min,
            "expected": format_hhmm(self.expected_min) if self.expected_min is not None else "",
            "expected_min": self.expected_min,
            "mode": self.mode,
            "commodity": self.commodity,
            "status": self.status,
            "reason": self.reason,
            "resource_id": self.resource_id,
            "resource_kind": self.resource_kind,
            "check_in": format_hhmm(self.check_in_min) if self.check_in_min is not None else "",
            "check_in_min": self.check_in_min,
            "start": format_hhmm(self.start_min) if self.start_min is not None else "",
            "end": format_hhmm(self.end_min) if self.end_min is not None else "",
            "start_min": self.start_min,
            "end_min": self.end_min,
            "notes": list(self.notes),
        }


@dataclass
class CheckinResult:
    yard: dict[str, object]
    docks: list[dict[str, object]]
    yard_slots: list[dict[str, object]]
    service_min: int
    decisions: list[Decision]
    checked_in: int
    held: int
    rejected: int
    docks_used: int
    yard_used: int
    status: str
    notes: list[str] = field(default_factory=list)

    @property
    def all_in(self) -> bool:
        return self.status == "ok"

    def as_dict(self) -> dict[str, object]:
        return {
            "yard": self.yard,
            "docks": self.docks,
            "yard_slots": self.yard_slots,
            "service_min": self.service_min,
            "all_in": self.all_in,
            "status": self.status,
            "checked_in": self.checked_in,
            "held": self.held,
            "rejected": self.rejected,
            "docks_used": self.docks_used,
            "yard_used": self.yard_used,
            "decisions": [item.as_dict() for item in self.decisions],
            "notes": list(self.notes),
        }


def checkin(book: Book) -> CheckinResult:
    book.validate()
    service = service_minutes(book.yard.trucks_per_hour)
    busy: dict[str, list[tuple[int, int]]] = {item.id: [] for item in book.resources()}
    used_appointments: set[str] = set()
    gate_free = book.yard.open_min
    decisions: list[Decision] = []

    for arrival in sorted(book.arrivals, key=lambda item: (item.arrive_min, item.trailer)):
        decision, consumed = _decide(book, arrival, busy, used_appointments, gate_free, service)
        decisions.append(decision)
        if consumed and decision.check_in_min is not None:
            gate_free = decision.check_in_min + service
        if decision.status == "in" and decision.appointment_id:
            used_appointments.add(decision.appointment_id)
        if decision.status == "in" and decision.resource_id and decision.start_min is not None:
            busy[decision.resource_id].append((decision.start_min, decision.end_min or decision.start_min))

    checked_in = sum(1 for item in decisions if item.status == "in")
    held = sum(1 for item in decisions if item.status == "hold")
    rejected = sum(1 for item in decisions if item.status == "reject")
    dock_ids = {item.id for item in book.docks}
    docks_used = len({item.resource_id for item in decisions if item.resource_id in dock_ids})
    yard_used = len({item.resource_id for item in decisions if item.resource_id and item.resource_id not in dock_ids})
    status = _worst(*(item.status for item in decisions))
    if status == "in":
        status = "ok"
    notes: list[str] = []
    if rejected:
        notes.append(f"{rejected} trailer(s) turned away")
    if held:
        notes.append(f"{held} trailer(s) held at the gate")
    if checked_in:
        notes.append(f"{checked_in} trailer(s) checked in")
    return CheckinResult(
        yard=book.yard.as_dict(),
        docks=[item.as_dict() for item in book.docks],
        yard_slots=[item.as_dict() for item in book.yard_slots],
        service_min=service,
        decisions=decisions,
        checked_in=checked_in,
        held=held,
        rejected=rejected,
        docks_used=docks_used,
        yard_used=yard_used,
        status=status,
        notes=notes,
    )


def _decide(
    book: Book,
    arrival: Arrival,
    busy: dict[str, list[tuple[int, int]]],
    used_appointments: set[str],
    gate_free: int,
    service: int,
) -> tuple[Decision, bool]:
    notes: list[str] = []
    appointment = book.appointment_map().get(arrival.appointment_id)
    base = Decision(
        trailer=arrival.trailer,
        appointment_id=arrival.appointment_id,
        carrier=arrival.carrier,
        scac=arrival.scac,
        arrive_min=arrival.arrive_min,
        expected_min=appointment.expected_min if appointment else None,
        mode=appointment.mode if appointment else "",
        commodity=appointment.commodity if appointment else "",
        status="reject",
        reason="no_appointment",
    )

    if appointment is None:
        notes.append(f"No appointment '{arrival.appointment_id}' on the book")
        base.notes = notes
        return base, False

    if arrival.appointment_id in used_appointments:
        notes.append(f"Appointment '{arrival.appointment_id}' already used")
        base.status = "reject"
        base.reason = "duplicate_appointment"
        base.notes = notes
        return base, False

    if book.yard.twic_required and not arrival.twic:
        notes.append("TWIC required at this yard")
        base.status = "reject"
        base.reason = "no_twic"
        base.notes = notes
        return base, False

    if arrival.scac != appointment.scac or arrival.carrier.casefold() != appointment.carrier.casefold():
        notes.append(
            f"Carrier {arrival.carrier}/{arrival.scac} does not match "
            f"{appointment.carrier}/{appointment.scac}"
        )
        base.status = "reject"
        base.reason = "carrier_mismatch"
        base.notes = notes
        return base, False

    if arrival.arrive_min >= book.yard.close_min:
        notes.append(f"Gate closed at {format_hhmm(book.yard.close_min)}")
        base.status = "reject"
        base.reason = "after_hours"
        base.notes = notes
        return base, False

    late_cut = appointment.expected_min + book.yard.late_grace_min
    if arrival.arrive_min > late_cut:
        notes.append(
            f"Arrived {arrival.arrive_min - appointment.expected_min} min late "
            f"(grace {book.yard.late_grace_min} min)"
        )
        base.status = "reject"
        base.reason = "late"
        base.notes = notes
        return base, False

    early_cut = appointment.expected_min - book.yard.early_grace_min
    if arrival.arrive_min < early_cut:
        notes.append(
            f"Arrived {appointment.expected_min - arrival.arrive_min} min early "
            f"(grace {book.yard.early_grace_min} min)"
        )
        if appointment.requires_bol and not arrival.bol:
            notes.append("BOL missing — still needed when the window opens")
        if appointment.expected_seal and arrival.seal.casefold() != appointment.expected_seal.casefold():
            notes.append("Seal does not match the book")
        base.status = "hold"
        base.reason = "early"
        base.notes = notes
        return base, False

    if appointment.requires_bol and not arrival.bol:
        notes.append("BOL missing")
        base.status = "hold"
        base.reason = "missing_bol"
        base.notes = notes
        return base, False

    if appointment.expected_seal and arrival.seal.casefold() != appointment.expected_seal.casefold():
        notes.append(
            f"Seal '{arrival.seal or '(none)'}' does not match '{appointment.expected_seal}'"
        )
        base.status = "hold"
        base.reason = "seal_mismatch"
        base.notes = notes
        return base, False

    check_in_min = max(arrival.arrive_min, book.yard.open_min, gate_free)
    if check_in_min >= book.yard.close_min:
        notes.append(
            f"Gate queue pushes check-in to {format_hhmm(check_in_min)}; "
            f"window ends {format_hhmm(book.yard.close_min)}"
        )
        base.status = "hold"
        base.reason = "queue_past_close"
        base.check_in_min = check_in_min
        base.notes = notes
        return base, False

    start = check_in_min
    end = start + appointment.duration_min
    resource = _first_free(book, appointment, busy, start, end)
    if resource is None:
        kind = "dock" if appointment.mode == "live" else "yard slot"
        notes.append(f"No free {kind} for {appointment.commodity} {appointment.mode}")
        base.status = "hold"
        base.reason = "no_capacity"
        base.check_in_min = check_in_min
        base.notes = notes
        return base, False

    notes.append(f"Assigned {resource.id} ({resource.commodity} {resource.kind})")
    base.status = "in"
    base.reason = "dock" if resource.kind == "live" else "yard"
    base.resource_id = resource.id
    base.resource_kind = resource.kind
    base.check_in_min = check_in_min
    base.start_min = start
    base.end_min = end
    base.notes = notes
    return base, True


def _overlaps(start: int, end: int, windows: list[tuple[int, int]]) -> bool:
    return any(start < other_end and end > other_start for other_start, other_end in windows)


def _first_free(
    book: Book,
    appointment: Appointment,
    busy: dict[str, list[tuple[int, int]]],
    start: int,
    end: int,
) -> Resource | None:
    pool = book.docks if appointment.mode == "live" else book.yard_slots
    for resource in pool:
        if resource.commodity != appointment.commodity:
            continue
        if resource.kind != appointment.mode:
            continue
        if _overlaps(start, end, busy[resource.id]):
            continue
        return resource
    return None
