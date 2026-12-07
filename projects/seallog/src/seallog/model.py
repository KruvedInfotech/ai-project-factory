"""Ticket input types for the seal desk."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .catalog import (
    ACTIONS,
    CONDITIONS,
    DIRECTIONS,
    KINDS,
    POSITIONS,
    SealPolicy,
    get_preset,
)


def parse_hhmm(value: str) -> int:
    text = str(value).strip()
    parts = text.split(":")
    if len(parts) not in (2, 3) or not parts[0].isdigit() or not parts[1].isdigit():
        raise ValueError(f"Time '{value}' must be HH:MM")
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59 and len(parts[1]) == 2):
        raise ValueError(f"Time '{value}' is out of range")
    return hour * 60 + minute


def parse_date(value: str) -> str:
    text = str(value).strip()
    if not text:
        return ""
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError(f"as_of '{value}' must be YYYY-MM-DD") from exc
    return text


def normalize_serial(seal: str) -> str:
    return str(seal).replace("-", "").replace(" ", "").upper()


def serial_ok(kind: str, seal: str) -> bool:
    body = normalize_serial(seal)
    if not body or not body.isalnum():
        return False
    length = len(body)
    if kind == "bolt":
        return 6 <= length <= 12
    if kind == "cable":
        return 8 <= length <= 16
    if kind == "indicative":
        return 4 <= length <= 10
    if kind == "recorder":
        return 6 <= length <= 14
    return False


def _enum(value: str, allowed: tuple[str, ...], label: str) -> str:
    text = str(value).strip().lower()
    if text not in allowed:
        known = ", ".join(allowed)
        raise ValueError(f"Unknown {label} '{value}'. Known: {known}")
    return text


@dataclass(frozen=True)
class BookedSeal:
    position: str
    seal: str
    kind: str

    def validate(self) -> None:
        _enum(self.position, POSITIONS, "position")
        _enum(self.kind, KINDS, "kind")
        if not str(self.seal).strip():
            raise ValueError(f"Booked {self.position} seal is empty")


@dataclass(frozen=True)
class Load:
    load_id: str
    trailer: str
    direction: str
    booked: tuple[BookedSeal, ...] = ()
    container: str = ""

    def validate(self) -> None:
        if not self.load_id.strip():
            raise ValueError("Each load needs a load_id")
        if not self.trailer.strip():
            raise ValueError(f"Load '{self.load_id}' needs a trailer")
        _enum(self.direction, DIRECTIONS, "direction")
        seen: set[str] = set()
        for item in self.booked:
            item.validate()
            if item.position in seen:
                raise ValueError(f"Load '{self.load_id}' has two booked {item.position} seals")
            seen.add(item.position)


@dataclass(frozen=True)
class Event:
    event_id: str
    load_id: str
    at: str
    action: str
    position: str
    seal: str = ""
    kind: str = ""
    condition: str = "intact"
    clerk: str = ""
    reason: str = ""
    old_seal: str = ""

    def validate(self) -> None:
        if not self.event_id.strip():
            raise ValueError("Each event needs an event_id")
        if not self.load_id.strip():
            raise ValueError(f"Event '{self.event_id}' needs a load_id")
        parse_hhmm(self.at)
        _enum(self.action, ACTIONS, "action")
        _enum(self.position, POSITIONS, "position")
        _enum(self.condition, CONDITIONS, "condition")
        if self.kind:
            _enum(self.kind, KINDS, "kind")
        if not self.clerk.strip():
            raise ValueError(f"Event '{self.event_id}' needs a clerk")
        if self.action in ("inspect", "apply", "replace") and not self.kind:
            raise ValueError(f"Event '{self.event_id}' {self.action} needs a kind")
        if self.action in ("inspect", "apply", "replace") and self.condition != "missing" and not self.seal.strip():
            raise ValueError(f"Event '{self.event_id}' {self.action} needs a seal")


@dataclass(frozen=True)
class Desk:
    id: str
    preset: str
    name: str
    direction: str
    as_of: str
    required: tuple[str, ...]
    allowed_kinds: dict[str, tuple[str, ...]]
    broken_is_reject: bool
    require_inspect: bool
    require_apply: bool
    dual: bool

    def allowed(self, position: str) -> tuple[str, ...]:
        return self.allowed_kinds.get(position, ())

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "preset": self.preset,
            "name": self.name,
            "direction": self.direction,
            "as_of": self.as_of or None,
            "required": list(self.required),
            "allowed_kinds": {key: list(value) for key, value in self.allowed_kinds.items()},
            "broken_is_reject": self.broken_is_reject,
            "require_inspect": self.require_inspect,
            "require_apply": self.require_apply,
            "dual": self.dual,
        }


def desk_from_dict(raw: dict[str, Any]) -> Desk:
    if not isinstance(raw, dict):
        raise ValueError("desk must be an object")
    desk_id = str(raw.get("id") or "").strip()
    if not desk_id:
        raise ValueError("Desk needs an id")
    preset_key = str(raw.get("preset") or "").strip()
    policy: SealPolicy | None = get_preset(preset_key) if preset_key else None

    required_raw = raw.get("required")
    if required_raw is None:
        if policy is None:
            raise ValueError("Desk needs a preset or required positions")
        required = policy.required
    else:
        if not isinstance(required_raw, list) or not required_raw:
            raise ValueError("required must be a non-empty list of positions")
        required = tuple(_enum(item, POSITIONS, "position") for item in required_raw)

    allowed_raw = raw.get("allowed_kinds")
    if allowed_raw is None:
        if policy is None:
            allowed = {position: KINDS for position in POSITIONS}
        else:
            allowed = policy.allowed_kinds
    else:
        if not isinstance(allowed_raw, dict):
            raise ValueError("allowed_kinds must be an object")
        allowed = {}
        for key, value in allowed_raw.items():
            position = _enum(key, POSITIONS, "position")
            if not isinstance(value, list) or not value:
                raise ValueError(f"allowed_kinds.{position} must be a non-empty list")
            allowed[position] = tuple(_enum(item, KINDS, "kind") for item in value)

    direction = str(raw.get("direction") or (policy.direction if policy else "")).strip()
    direction = _enum(direction, DIRECTIONS, "direction")

    broken = raw.get("broken_is_reject")
    if broken is None:
        broken_is_reject = policy.broken_is_reject if policy else True
    else:
        broken_is_reject = bool(broken)

    require_inspect = raw.get("require_inspect")
    if require_inspect is None:
        require_inspect = policy.require_inspect if policy else True
    else:
        require_inspect = bool(require_inspect)

    require_apply = raw.get("require_apply")
    if require_apply is None:
        require_apply = policy.require_apply if policy else False
    else:
        require_apply = bool(require_apply)

    dual = raw.get("dual")
    if dual is None:
        dual = policy.dual if policy else len(required) > 1
    else:
        dual = bool(dual)

    return Desk(
        id=desk_id,
        preset=preset_key or (policy.id if policy else ""),
        name=str(raw.get("name") or (policy.name if policy else "Custom desk")).strip(),
        direction=direction,
        as_of=parse_date(str(raw.get("as_of") or "")),
        required=required,
        allowed_kinds=allowed,
        broken_is_reject=broken_is_reject,
        require_inspect=require_inspect,
        require_apply=require_apply,
        dual=dual,
    )


@dataclass
class Ticket:
    desk: Desk
    loads: list[Load]
    events: list[Event] = field(default_factory=list)

    def validate(self) -> None:
        if not self.loads:
            raise ValueError("Ticket has no loads")
        seen_loads: set[str] = set()
        for load in self.loads:
            load.validate()
            if load.load_id in seen_loads:
                raise ValueError(f"Duplicate load_id '{load.load_id}'")
            seen_loads.add(load.load_id)
            if load.direction != self.desk.direction:
                raise ValueError(
                    f"Load '{load.load_id}' direction '{load.direction}' "
                    f"does not match desk '{self.desk.direction}'"
                )
        seen_events: set[str] = set()
        for event in self.events:
            event.validate()
            if event.event_id in seen_events:
                raise ValueError(f"Duplicate event_id '{event.event_id}'")
            seen_events.add(event.event_id)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Ticket:
        if not isinstance(payload, dict):
            raise ValueError("Ticket must be an object")
        desk = desk_from_dict(payload.get("desk") or {})
        loads: list[Load] = []
        for raw in payload.get("loads") or []:
            if not isinstance(raw, dict):
                raise ValueError("Each load must be an object")
            booked: list[BookedSeal] = []
            for item in raw.get("booked") or []:
                if not isinstance(item, dict):
                    raise ValueError("Each booked seal must be an object")
                booked.append(
                    BookedSeal(
                        position=_enum(item.get("position", ""), POSITIONS, "position"),
                        seal=str(item.get("seal") or "").strip(),
                        kind=_enum(item.get("kind", ""), KINDS, "kind"),
                    )
                )
            direction = str(raw.get("direction") or desk.direction).strip()
            loads.append(
                Load(
                    load_id=str(raw.get("load_id") or "").strip(),
                    trailer=str(raw.get("trailer") or "").strip(),
                    direction=_enum(direction, DIRECTIONS, "direction"),
                    booked=tuple(booked),
                    container=str(raw.get("container") or "").strip(),
                )
            )
        events: list[Event] = []
        for raw in payload.get("events") or []:
            if not isinstance(raw, dict):
                raise ValueError("Each event must be an object")
            kind = str(raw.get("kind") or "").strip()
            events.append(
                Event(
                    event_id=str(raw.get("event_id") or "").strip(),
                    load_id=str(raw.get("load_id") or "").strip(),
                    at=str(raw.get("at") or "").strip(),
                    action=str(raw.get("action") or "").strip(),
                    position=str(raw.get("position") or "").strip(),
                    seal=str(raw.get("seal") or "").strip(),
                    kind=kind.lower() if kind else "",
                    condition=str(raw.get("condition") or "intact").strip() or "intact",
                    clerk=str(raw.get("clerk") or "").strip(),
                    reason=str(raw.get("reason") or "").strip(),
                    old_seal=str(raw.get("old_seal") or "").strip(),
                )
            )
        ticket = cls(desk=desk, loads=loads, events=events)
        ticket.validate()
        return ticket
