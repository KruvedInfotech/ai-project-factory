"""Ticket input types for the bonded-warehouse dwell desk."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from .catalog import DISPOSITIONS, HOLDS, Regime, get_preset


def parse_date(value: str, label: str = "date") -> date:
    text = str(value).strip()
    if not text:
        raise ValueError(f"{label} is required")
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"{label} '{value}' must be YYYY-MM-DD") from exc


def parse_optional_date(value: Any, label: str) -> date | None:
    if value is None or value == "":
        return None
    return parse_date(str(value), label)


def _enum(value: str, allowed: tuple[str, ...], label: str) -> str:
    text = str(value).strip().lower()
    if text not in allowed:
        known = ", ".join(allowed)
        raise ValueError(f"Unknown {label} '{value}'. Known: {known}")
    return text


def _opt_int(raw: Any, label: str, minimum: int = 0) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be an integer") from exc
    if value < minimum:
        raise ValueError(f"{label} cannot be negative")
    return value


def _opt_float(raw: Any, label: str, minimum: float = 0.0) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a number") from exc
    if value < minimum:
        raise ValueError(f"{label} cannot be negative")
    return value


def parse_tags(raw: Any, allowed: tuple[str, ...], label: str) -> tuple[str, ...]:
    if raw is None or raw == "":
        return ()
    if isinstance(raw, str):
        items = [part.strip() for part in raw.split(",")]
    elif isinstance(raw, (list, tuple)):
        items = [str(part).strip() for part in raw]
    else:
        raise ValueError(f"{label} must be a list or comma-separated string")
    seen: list[str] = []
    for item in items:
        if not item:
            continue
        tag = _enum(item, allowed, label[:-1] if label.endswith("s") else label)
        if tag not in seen:
            seen.append(tag)
    return tuple(seen)


@dataclass(frozen=True)
class Desk:
    id: str
    preset: str
    name: str
    as_of: date
    watch_days: int
    free_storage_days: int
    daily_storage_usd: float
    dwell_years: int
    dwell_days: int
    bond_factor: float
    allow_consumption: bool
    max_extensions: int

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "preset": self.preset,
            "name": self.name,
            "as_of": self.as_of.isoformat(),
            "watch_days": self.watch_days,
            "free_storage_days": self.free_storage_days,
            "daily_storage_usd": self.daily_storage_usd,
            "dwell_years": self.dwell_years,
            "dwell_days": self.dwell_days,
            "bond_factor": self.bond_factor,
            "allow_consumption": self.allow_consumption,
            "max_extensions": self.max_extensions,
        }


def desk_from_dict(raw: dict[str, Any]) -> Desk:
    if not isinstance(raw, dict):
        raise ValueError("desk must be an object")
    desk_id = str(raw.get("id") or "").strip()
    if not desk_id:
        raise ValueError("Desk needs an id")
    preset_key = str(raw.get("preset") or "").strip()
    regime: Regime | None = get_preset(preset_key) if preset_key else None
    if regime is None:
        raise ValueError("Desk needs a preset")
    as_of = parse_date(str(raw.get("as_of") or ""), "as_of")
    watch = _opt_int(raw.get("watch_days"), "watch_days")
    free_days = _opt_int(raw.get("free_storage_days"), "free_storage_days")
    daily = _opt_float(raw.get("daily_storage_usd"), "daily_storage_usd")
    years = _opt_int(raw.get("dwell_years"), "dwell_years")
    days = _opt_int(raw.get("dwell_days"), "dwell_days")
    factor = _opt_float(raw.get("bond_factor"), "bond_factor")
    allow = raw.get("allow_consumption")
    if allow is None or allow == "":
        allow_consumption = regime.allow_consumption
    elif isinstance(allow, str):
        allow_consumption = allow.strip().lower() in ("1", "true", "yes", "on")
    else:
        allow_consumption = bool(allow)
    extensions = _opt_int(raw.get("max_extensions"), "max_extensions")
    return Desk(
        id=desk_id,
        preset=preset_key,
        name=str(raw.get("name") or regime.name).strip(),
        as_of=as_of,
        watch_days=regime.watch_days if watch is None else watch,
        free_storage_days=regime.free_storage_days if free_days is None else free_days,
        daily_storage_usd=regime.daily_storage_usd if daily is None else daily,
        dwell_years=regime.dwell_years if years is None else years,
        dwell_days=regime.dwell_days if days is None else days,
        bond_factor=regime.bond_factor if factor is None else factor,
        allow_consumption=allow_consumption,
        max_extensions=regime.max_extensions if extensions is None else extensions,
    )


@dataclass(frozen=True)
class Lot:
    lot_id: str
    entry_no: str
    sku: str
    admitted_on: date
    pallets: int
    pieces: int
    value_usd: float
    duty_rate: float
    status: str
    holds: tuple[str, ...]
    extensions: int = 0
    closed_on: date | None = None
    origin: str = ""

    def validate(self, desk: Desk) -> None:
        if not self.lot_id.strip():
            raise ValueError("Each lot needs a lot_id")
        if not self.entry_no.strip():
            raise ValueError(f"Lot '{self.lot_id}' needs an entry_no")
        if not self.sku.strip():
            raise ValueError(f"Lot '{self.lot_id}' needs a sku")
        if self.pallets < 1:
            raise ValueError(f"Lot '{self.lot_id}' pallets must be at least 1")
        if self.pieces < 1:
            raise ValueError(f"Lot '{self.lot_id}' pieces must be at least 1")
        if self.value_usd < 0:
            raise ValueError(f"Lot '{self.lot_id}' value_usd cannot be negative")
        if not 0 <= self.duty_rate <= 3:
            raise ValueError(f"Lot '{self.lot_id}' duty_rate must be between 0 and 3")
        _enum(self.status, DISPOSITIONS, "status")
        for hold in self.holds:
            _enum(hold, HOLDS, "hold")
        if self.extensions < 0:
            raise ValueError(f"Lot '{self.lot_id}' extensions cannot be negative")
        if self.extensions > desk.max_extensions:
            raise ValueError(
                f"Lot '{self.lot_id}' has {self.extensions} extension(s); "
                f"{desk.preset} allows at most {desk.max_extensions}"
            )
        if self.admitted_on > desk.as_of:
            raise ValueError(f"Lot '{self.lot_id}' admitted_on cannot be after as_of")
        if self.closed_on is not None and self.closed_on < self.admitted_on:
            raise ValueError(f"Lot '{self.lot_id}' closed_on cannot be before admitted_on")
        if self.status != "in_bond" and self.holds:
            raise ValueError(f"Lot '{self.lot_id}' is {self.status} and cannot carry holds")
        if self.status == "in_bond" and self.closed_on is not None:
            raise ValueError(f"Lot '{self.lot_id}' is still in bond and cannot have closed_on")
        if self.status != "in_bond" and self.closed_on is None:
            raise ValueError(f"Lot '{self.lot_id}' is {self.status} and needs closed_on")

    def as_dict(self) -> dict[str, object]:
        return {
            "lot_id": self.lot_id,
            "entry_no": self.entry_no,
            "sku": self.sku,
            "admitted_on": self.admitted_on.isoformat(),
            "pallets": self.pallets,
            "pieces": self.pieces,
            "value_usd": self.value_usd,
            "duty_rate": self.duty_rate,
            "status": self.status,
            "holds": list(self.holds),
            "extensions": self.extensions,
            "closed_on": None if self.closed_on is None else self.closed_on.isoformat(),
            "origin": self.origin or None,
        }


def _lot_from_dict(raw: dict[str, Any]) -> Lot:
    if not isinstance(raw, dict):
        raise ValueError("Each lot must be an object")
    pallets = _opt_int(raw.get("pallets"), "pallets", minimum=1)
    pieces = _opt_int(raw.get("pieces"), "pieces", minimum=1)
    value = _opt_float(raw.get("value_usd"), "value_usd")
    rate = _opt_float(raw.get("duty_rate"), "duty_rate")
    if pallets is None:
        raise ValueError("Each lot needs pallets")
    if pieces is None:
        raise ValueError("Each lot needs pieces")
    if value is None:
        raise ValueError("Each lot needs value_usd")
    if rate is None:
        raise ValueError("Each lot needs duty_rate")
    extensions = _opt_int(raw.get("extensions"), "extensions") or 0
    return Lot(
        lot_id=str(raw.get("lot_id") or "").strip(),
        entry_no=str(raw.get("entry_no") or "").strip(),
        sku=str(raw.get("sku") or "").strip(),
        admitted_on=parse_date(str(raw.get("admitted_on") or ""), "admitted_on"),
        pallets=pallets,
        pieces=pieces,
        value_usd=value,
        duty_rate=rate,
        status=_enum(str(raw.get("status") or "in_bond"), DISPOSITIONS, "status"),
        holds=parse_tags(raw.get("holds"), HOLDS, "holds"),
        extensions=extensions,
        closed_on=parse_optional_date(raw.get("closed_on"), "closed_on"),
        origin=str(raw.get("origin") or "").strip(),
    )


@dataclass
class Ticket:
    desk: Desk
    lots: list[Lot] = field(default_factory=list)

    def validate(self) -> None:
        if not self.lots:
            raise ValueError("Ticket has no lots")
        if self.desk.dwell_years <= 0 and self.desk.dwell_days <= 0:
            raise ValueError("Desk dwell window is empty")
        seen: set[str] = set()
        for lot in self.lots:
            lot.validate(self.desk)
            if lot.lot_id in seen:
                raise ValueError(f"Duplicate lot_id '{lot.lot_id}'")
            seen.add(lot.lot_id)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Ticket:
        if not isinstance(payload, dict):
            raise ValueError("Ticket must be an object")
        desk = desk_from_dict(payload.get("desk") or {})
        lots = [_lot_from_dict(raw) for raw in payload.get("lots") or []]
        ticket = cls(desk=desk, lots=lots)
        ticket.validate()
        return ticket
