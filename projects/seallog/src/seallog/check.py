"""Seal chain-of-custody checker."""

from __future__ import annotations

from dataclasses import dataclass, field

from .model import Event, Load, Ticket, normalize_serial, parse_hhmm, serial_ok

RANK = {"accept": 0, "ok": 0, "hold": 1, "reject": 2}


def _worse(left: str, right: str) -> str:
    return left if RANK.get(left, 0) >= RANK.get(right, 0) else right


@dataclass
class PosState:
    seal: str = ""
    kind: str = ""
    occupied: bool = False
    inspected: bool = False
    inspect_ok: bool = False
    broken: bool = False
    applied: bool = False
    source: str = ""
    last_seal: str = ""
    last_kind: str = ""

    def snapshot(self, position: str) -> dict[str, object]:
        if self.inspected and not self.inspect_ok:
            status = "reject"
        elif self.inspect_ok or (self.applied and self.occupied):
            status = "accept"
        elif self.occupied:
            status = "hold"
        elif self.broken:
            status = "hold"
        else:
            status = "empty"
        return {
            "position": position,
            "seal": self.seal or self.last_seal,
            "kind": self.kind or self.last_kind,
            "occupied": self.occupied,
            "inspected": self.inspected,
            "inspect_ok": self.inspect_ok,
            "broken": self.broken,
            "applied": self.applied,
            "source": self.source,
            "status": status,
        }


@dataclass
class Decision:
    event_id: str
    load_id: str
    at: str
    action: str
    position: str
    seal: str
    kind: str
    status: str
    reason: str
    clerk: str = ""
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "event_id": self.event_id,
            "load_id": self.load_id,
            "at": self.at,
            "action": self.action,
            "position": self.position,
            "seal": self.seal,
            "kind": self.kind,
            "status": self.status,
            "reason": self.reason,
            "clerk": self.clerk,
            "notes": list(self.notes),
        }


@dataclass
class LoadResult:
    load_id: str
    trailer: str
    direction: str
    container: str
    status: str
    reason: str
    positions: list[dict[str, object]]
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "load_id": self.load_id,
            "trailer": self.trailer,
            "direction": self.direction,
            "container": self.container,
            "status": self.status,
            "reason": self.reason,
            "positions": list(self.positions),
            "notes": list(self.notes),
        }


@dataclass
class CheckResult:
    desk: dict[str, object]
    status: str
    decisions: list[Decision]
    loads: list[LoadResult]
    notes: list[str]
    accepted: int
    held: int
    rejected: int

    @property
    def all_ok(self) -> bool:
        return self.status == "ok"

    def as_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "all_ok": self.all_ok,
            "accepted": self.accepted,
            "held": self.held,
            "rejected": self.rejected,
            "desk": self.desk,
            "decisions": [item.as_dict() for item in self.decisions],
            "loads": [item.as_dict() for item in self.loads],
            "board": [item.as_dict() for item in self.loads],
            "notes": list(self.notes),
        }


def check(ticket: Ticket) -> CheckResult:
    desk = ticket.desk
    by_id = {load.load_id: load for load in ticket.loads}
    states: dict[str, dict[str, PosState]] = {load.load_id: {} for load in ticket.loads}
    live: dict[str, str] = {}
    duplicate_loads: set[str] = set()

    for load in ticket.loads:
        for booked in load.booked:
            pos = _ensure(states, load.load_id, booked.position)
            pos.seal = booked.seal
            pos.kind = booked.kind
            pos.occupied = True
            pos.source = "booked"
            key = normalize_serial(booked.seal)
            if key in live and live[key] != load.load_id:
                duplicate_loads.add(load.load_id)
            else:
                live[key] = load.load_id

    decisions: list[Decision] = []
    last_at: dict[str, int] = {}
    for event in ticket.events:
        if event.load_id not in by_id:
            decisions.append(
                _decision(event, "reject", "unbooked", [f"{event.load_id} is not on the board"])
            )
            continue
        minutes = parse_hhmm(event.at)
        if event.load_id in last_at and minutes < last_at[event.load_id]:
            decisions.append(
                _decision(event, "reject", "time_order", ["Events on a load must stay in clock order"])
            )
            continue
        last_at[event.load_id] = minutes
        pos = _ensure(states, event.load_id, event.position)
        status, reason, notes = _apply_event(desk, event, pos, live, event.load_id)
        if reason == "duplicate_serial":
            duplicate_loads.add(event.load_id)
        decisions.append(_decision(event, status, reason, notes))

    load_results: list[LoadResult] = []
    ticket_status = "ok"
    notes: list[str] = []
    for load in ticket.loads:
        related = [item for item in decisions if item.load_id == load.load_id]
        result = _close_load(desk, load, states.get(load.load_id, {}), related, load.load_id in duplicate_loads)
        load_results.append(result)
        ticket_status = _worse(ticket_status, result.status if result.status != "accept" else "ok")
        if result.status != "accept":
            notes.append(f"{load.load_id}: {result.reason}")

    for item in decisions:
        if item.status == "reject":
            ticket_status = "reject"
        elif item.status == "hold":
            ticket_status = _worse(ticket_status, "hold")

    accepted = sum(1 for item in decisions if item.status == "accept")
    held = sum(1 for item in decisions if item.status == "hold")
    rejected = sum(1 for item in decisions if item.status == "reject")
    if not notes and ticket_status == "ok":
        notes.append(f"{len(load_results)} load(s) in spec")
    return CheckResult(
        desk=desk.as_dict(),
        status=ticket_status,
        decisions=decisions,
        loads=load_results,
        notes=notes,
        accepted=accepted,
        held=held,
        rejected=rejected,
    )


def _ensure(states: dict[str, dict[str, PosState]], load_id: str, position: str) -> PosState:
    bucket = states.setdefault(load_id, {})
    if position not in bucket:
        bucket[position] = PosState()
    return bucket[position]


def _decision(event: Event, status: str, reason: str, notes: list[str]) -> Decision:
    return Decision(
        event_id=event.event_id,
        load_id=event.load_id,
        at=event.at,
        action=event.action,
        position=event.position,
        seal=event.seal,
        kind=event.kind,
        status=status,
        reason=reason,
        clerk=event.clerk,
        notes=notes,
    )


def _apply_event(
    desk,
    event: Event,
    pos: PosState,
    live: dict[str, str],
    load_id: str,
) -> tuple[str, str, list[str]]:
    if event.action == "inspect":
        return _inspect(desk, event, pos)
    if event.action == "apply":
        return _apply(desk, event, pos, live, load_id)
    if event.action == "break":
        return _break(desk, event, pos, live)
    if event.action == "replace":
        return _replace(desk, event, pos, live, load_id)
    return "reject", "unknown_action", [f"Cannot run '{event.action}'"]


def _inspect(desk, event: Event, pos: PosState) -> tuple[str, str, list[str]]:
    if event.condition == "missing":
        pos.inspected = True
        pos.inspect_ok = False
        return "reject", "missing_seal", [f"{event.position} seal is missing"]
    if event.kind not in desk.allowed(event.position):
        pos.inspected = True
        pos.inspect_ok = False
        return "reject", "forbidden_kind", [f"{event.kind} is not allowed on {event.position}"]
    if not serial_ok(event.kind, event.seal):
        pos.inspected = True
        pos.inspect_ok = False
        return "reject", "bad_serial", [f"{event.seal} is not a valid {event.kind} serial"]
    if event.condition == "broken":
        pos.inspected = True
        pos.inspect_ok = False
        pos.broken = True
        if desk.broken_is_reject:
            return "reject", "tamper", [f"{event.position} seal {event.seal} is broken"]
        return "hold", "broken_seal", [f"{event.position} seal {event.seal} is broken; hold for swap"]
    if not pos.occupied or not pos.seal:
        pos.inspected = True
        pos.inspect_ok = False
        return "hold", "unsealed_position", [f"{event.position} has no seal to inspect"]
    if event.condition == "mismatch" or normalize_serial(event.seal) != normalize_serial(pos.seal):
        pos.inspected = True
        pos.inspect_ok = False
        return "reject", "mismatch", [
            f"Booked {pos.seal} vs inspected {event.seal} on {event.position}"
        ]
    if event.kind and pos.kind and event.kind != pos.kind:
        pos.inspected = True
        pos.inspect_ok = False
        return "reject", "wrong_kind", [f"Booked {pos.kind} vs inspected {event.kind}"]
    pos.inspected = True
    pos.inspect_ok = True
    return "accept", "intact", [f"{event.position} {event.seal} intact"]


def _occupy(event: Event, pos: PosState, live: dict[str, str], load_id: str) -> tuple[str, str, list[str]]:
    key = normalize_serial(event.seal)
    duplicate = key in live and live[key] != load_id
    live[key] = load_id
    pos.seal = event.seal
    pos.kind = event.kind
    pos.occupied = True
    pos.applied = True
    pos.source = "applied"
    pos.broken = False
    if duplicate:
        return "hold", "duplicate_serial", [f"{event.seal} is already live on another load"]
    return "accept", "applied", [f"Applied {event.kind} {event.seal} on {event.position}"]


def _apply(
    desk, event: Event, pos: PosState, live: dict[str, str], load_id: str
) -> tuple[str, str, list[str]]:
    if pos.occupied:
        return "reject", "already_sealed", [f"{event.position} already has {pos.seal}"]
    if event.kind not in desk.allowed(event.position):
        return "reject", "forbidden_kind", [f"{event.kind} is not allowed on {event.position}"]
    if not serial_ok(event.kind, event.seal):
        return "reject", "bad_serial", [f"{event.seal} is not a valid {event.kind} serial"]
    return _occupy(event, pos, live, load_id)


def _cut(pos: PosState, live: dict[str, str]) -> None:
    if pos.seal:
        live.pop(normalize_serial(pos.seal), None)
    pos.last_seal = pos.seal or pos.last_seal
    pos.last_kind = pos.kind or pos.last_kind
    pos.seal = ""
    pos.kind = ""
    pos.occupied = False
    pos.broken = True
    pos.source = "broken"


def _break(desk, event: Event, pos: PosState, live: dict[str, str]) -> tuple[str, str, list[str]]:
    if not pos.occupied:
        return "reject", "nothing_to_break", [f"{event.position} is not sealed"]
    if desk.require_inspect and not pos.inspect_ok:
        return "reject", "unauthorized_break", [
            f"{event.position} must inspect intact before it is cut"
        ]
    if event.seal and normalize_serial(event.seal) != normalize_serial(pos.seal):
        return "reject", "mismatch", [f"Cut {event.seal} does not match live {pos.seal}"]
    if not event.reason:
        return "hold", "missing_reason", ["Break needs a reason (unload, transload, damaged)"]
    serial = pos.seal
    _cut(pos, live)
    return "accept", "broken", [f"Cut {serial} on {event.position} ({event.reason})"]


def _replace(
    desk, event: Event, pos: PosState, live: dict[str, str], load_id: str
) -> tuple[str, str, list[str]]:
    if not pos.occupied:
        return "reject", "nothing_to_break", [f"{event.position} is not sealed"]
    if desk.require_inspect and not pos.inspect_ok:
        return "reject", "unauthorized_break", [
            f"{event.position} must inspect intact before it is replaced"
        ]
    if not event.old_seal:
        return "reject", "missing_old_seal", ["Replace needs old_seal"]
    if normalize_serial(event.old_seal) != normalize_serial(pos.seal):
        return "reject", "mismatch", [f"old_seal {event.old_seal} does not match live {pos.seal}"]
    if event.kind not in desk.allowed(event.position):
        return "reject", "forbidden_kind", [f"{event.kind} is not allowed on {event.position}"]
    if not serial_ok(event.kind, event.seal):
        return "reject", "bad_serial", [f"{event.seal} is not a valid {event.kind} serial"]
    if not event.reason:
        return "hold", "missing_reason", ["Replace needs a reason"]
    _cut(pos, live)
    status, reason, notes = _occupy(event, pos, live, load_id)
    if status == "accept":
        return "accept", "replaced", [f"Replaced {event.old_seal} with {event.seal} ({event.reason})"]
    notes = [f"Replaced {event.old_seal} with {event.seal}"] + notes
    return status, reason, notes


def _close_load(
    desk,
    load: Load,
    positions: dict[str, PosState],
    related: list[Decision],
    duplicate: bool,
) -> LoadResult:
    event_status = "accept"
    event_reason = "in_spec"
    for item in related:
        if RANK[item.status] > RANK[event_status]:
            event_status = item.status
            event_reason = item.reason

    reasons: list[str] = []
    notes: list[str] = []
    inspected_ok = 0
    for position in desk.required:
        st = positions.get(position) or PosState()
        if desk.require_inspect:
            if not st.inspected:
                reasons.append("uninspected")
                notes.append(f"{position} was not inspected")
            elif st.inspect_ok:
                inspected_ok += 1
            else:
                notes.append(f"{position} failed inspection")
        if desk.direction == "transload":
            if st.source == "booked" and st.occupied:
                reasons.append("still_inbound")
                notes.append(f"{position} still has the inbound seal")
            elif desk.require_apply and not st.occupied:
                reasons.append("unsealed")
                notes.append(f"{position} has no outbound seal")
        elif desk.require_apply and not st.occupied:
            reasons.append("unsealed")
            notes.append(f"{position} has no outbound seal")

    if desk.dual and desk.require_inspect:
        if 0 < inspected_ok < len(desk.required) and "uninspected" in reasons:
            reasons = ["missing_dual" if r == "uninspected" else r for r in reasons]
            notes.insert(0, "Dual-seal policy needs every required position intact")

    if duplicate:
        reasons.append("duplicate_serial")
        notes.append("Seal serial is already live on another load")

    if event_status == "reject":
        status, reason = "reject", event_reason
    elif reasons:
        status, reason = "hold", reasons[0]
    elif event_status == "hold":
        status, reason = "hold", event_reason
    else:
        status, reason = "accept", "sealed" if desk.require_apply else "in_spec"

    board = []
    seen = set()
    for position in list(desk.required) + list(positions):
        if position in seen:
            continue
        seen.add(position)
        st = positions.get(position) or PosState()
        snap = st.snapshot(position)
        if status == "reject" and position in desk.required and snap["status"] != "reject":
            snap["status"] = "reject"
        board.append(snap)

    return LoadResult(
        load_id=load.load_id,
        trailer=load.trailer,
        direction=load.direction,
        container=load.container,
        status=status,
        reason=reason,
        positions=board,
        notes=notes,
    )
