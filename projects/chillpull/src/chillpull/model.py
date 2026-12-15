"""Ticket input types for the blast-freezer pull desk."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .catalog import (
    DISPOSITIONS,
    FAMILIES,
    FORMS,
    HOLDS,
    Cell,
    get_family,
    get_preset,
)


def parse_datetime(value: str, label: str = "datetime") -> datetime:
    text = str(value).strip()
    if not text:
        raise ValueError(f"{label} is required")
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError(f"{label} '{value}' must be YYYY-MM-DDTHH:MM")


def parse_optional_datetime(value: Any, label: str) -> datetime | None:
    if value is None or value == "":
        return None
    return parse_datetime(str(value), label)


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
        raise ValueError(f"{label} cannot be negative" if minimum == 0 else f"{label} must be at least {minimum}")
    return value


def _opt_float(raw: Any, label: str, minimum: float | None = 0.0) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a number") from exc
    if minimum is not None and value < minimum:
        raise ValueError(f"{label} cannot be negative" if minimum == 0 else f"{label} must be at least {minimum}")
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


def _fmt(stamp: datetime) -> str:
    if stamp.second or stamp.microsecond:
        return stamp.strftime("%Y-%m-%dT%H:%M:%S")
    return stamp.strftime("%Y-%m-%dT%H:%M")


@dataclass(frozen=True)
class Desk:
    id: str
    preset: str
    name: str
    as_of: datetime
    air_c: float
    slots: int
    watch_min: int
    overfreeze_min: int
    max_dwell_min: int
    door: str
    mode: str

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "preset": self.preset,
            "name": self.name,
            "as_of": _fmt(self.as_of),
            "air_c": self.air_c,
            "slots": self.slots,
            "watch_min": self.watch_min,
            "overfreeze_min": self.overfreeze_min,
            "max_dwell_min": self.max_dwell_min,
            "door": self.door,
            "mode": self.mode,
        }


def desk_from_dict(raw: dict[str, Any]) -> Desk:
    if not isinstance(raw, dict):
        raise ValueError("desk must be an object")
    desk_id = str(raw.get("id") or "").strip()
    if not desk_id:
        raise ValueError("Desk needs an id")
    preset_key = str(raw.get("preset") or "").strip()
    cell: Cell | None = get_preset(preset_key) if preset_key else None
    if cell is None:
        raise ValueError("Desk needs a preset")
    as_of = parse_datetime(str(raw.get("as_of") or ""), "as_of")
    air = _opt_float(raw.get("air_c"), "air_c", minimum=None)
    slots = _opt_int(raw.get("slots"), "slots", minimum=1)
    watch = _opt_int(raw.get("watch_min"), "watch_min")
    overfreeze = _opt_int(raw.get("overfreeze_min"), "overfreeze_min")
    dwell = _opt_int(raw.get("max_dwell_min"), "max_dwell_min", minimum=1)
    door = str(raw.get("door") or cell.door).strip().lower()
    if door not in ("shared", "racked", "continuous"):
        raise ValueError("door must be shared, racked, or continuous")
    mode = str(raw.get("mode") or cell.mode).strip().lower()
    if mode not in ("freeze", "chill"):
        raise ValueError("mode must be freeze or chill")
    return Desk(
        id=desk_id,
        preset=preset_key,
        name=str(raw.get("name") or cell.name).strip(),
        as_of=as_of,
        air_c=cell.air_c if air is None else air,
        slots=cell.slots if slots is None else slots,
        watch_min=cell.watch_min if watch is None else watch,
        overfreeze_min=cell.overfreeze_min if overfreeze is None else overfreeze,
        max_dwell_min=cell.max_dwell_min if dwell is None else dwell,
        door=door,
        mode=mode,
    )


@dataclass(frozen=True)
class Lot:
    lot_id: str
    sku: str
    family: str
    form: str
    thickness_mm: float
    start_c: float
    pallets: int
    admitted_at: datetime
    status: str
    holds: tuple[str, ...]
    target_c: float | None = None
    water: float | None = None
    pulled_at: datetime | None = None

    def family_spec(self):
        return get_family(self.family)

    def resolved_target(self, desk: Desk) -> float:
        if self.target_c is not None:
            return self.target_c
        spec = self.family_spec()
        return spec.chill_target_c if desk.mode == "chill" else spec.freeze_target_c

    def resolved_water(self) -> float:
        if self.water is not None:
            return self.water
        return self.family_spec().water

    def validate(self, desk: Desk) -> None:
        if not self.lot_id.strip():
            raise ValueError("Each lot needs a lot_id")
        if not self.sku.strip():
            raise ValueError(f"Lot '{self.lot_id}' needs a sku")
        _enum(self.family, FAMILIES, "family")
        _enum(self.form, FORMS, "form")
        _enum(self.status, DISPOSITIONS, "status")
        for hold in self.holds:
            _enum(hold, HOLDS, "hold")
        if not 5 <= self.thickness_mm <= 500:
            raise ValueError(f"Lot '{self.lot_id}' thickness_mm must be between 5 and 500")
        if not -40 <= self.start_c <= 100:
            raise ValueError(f"Lot '{self.lot_id}' start_c must be between -40 and 100")
        target = self.resolved_target(desk)
        if not -40 <= target <= 20:
            raise ValueError(f"Lot '{self.lot_id}' target_c must be between -40 and 20")
        water = self.resolved_water()
        if not 0 < water <= 1:
            raise ValueError(f"Lot '{self.lot_id}' water must be between 0 and 1")
        if self.pallets < 1:
            raise ValueError(f"Lot '{self.lot_id}' pallets must be at least 1")
        if self.admitted_at > desk.as_of:
            raise ValueError(f"Lot '{self.lot_id}' admitted_at cannot be after as_of")
        if self.status == "in_cell" and self.pulled_at is not None:
            raise ValueError(f"Lot '{self.lot_id}' is still in the cell and cannot have pulled_at")
        if self.status != "in_cell" and self.pulled_at is None:
            raise ValueError(f"Lot '{self.lot_id}' is {self.status} and needs pulled_at")
        if self.pulled_at is not None and self.pulled_at < self.admitted_at:
            raise ValueError(f"Lot '{self.lot_id}' pulled_at cannot be before admitted_at")
        if self.status != "in_cell" and self.holds:
            raise ValueError(f"Lot '{self.lot_id}' is {self.status} and cannot carry holds")

    def as_dict(self) -> dict[str, object]:
        return {
            "lot_id": self.lot_id,
            "sku": self.sku,
            "family": self.family,
            "form": self.form,
            "thickness_mm": self.thickness_mm,
            "start_c": self.start_c,
            "target_c": self.target_c,
            "pallets": self.pallets,
            "admitted_at": _fmt(self.admitted_at),
            "status": self.status,
            "holds": list(self.holds),
            "water": self.water,
            "pulled_at": None if self.pulled_at is None else _fmt(self.pulled_at),
        }


def _lot_from_dict(raw: dict[str, Any]) -> Lot:
    if not isinstance(raw, dict):
        raise ValueError("Each lot must be an object")
    thickness = _opt_float(raw.get("thickness_mm"), "thickness_mm", minimum=None)
    start = _opt_float(raw.get("start_c"), "start_c", minimum=None)
    pallets = _opt_int(raw.get("pallets"), "pallets", minimum=1)
    target = _opt_float(raw.get("target_c"), "target_c", minimum=None)
    water = _opt_float(raw.get("water"), "water", minimum=None)
    if thickness is None:
        raise ValueError("Each lot needs thickness_mm")
    if start is None:
        raise ValueError("Each lot needs start_c")
    if pallets is None:
        raise ValueError("Each lot needs pallets")
    return Lot(
        lot_id=str(raw.get("lot_id") or "").strip(),
        sku=str(raw.get("sku") or "").strip(),
        family=_enum(str(raw.get("family") or ""), FAMILIES, "family"),
        form=_enum(str(raw.get("form") or ""), FORMS, "form"),
        thickness_mm=thickness,
        start_c=start,
        pallets=pallets,
        admitted_at=parse_datetime(str(raw.get("admitted_at") or ""), "admitted_at"),
        status=_enum(str(raw.get("status") or "in_cell"), DISPOSITIONS, "status"),
        holds=parse_tags(raw.get("holds"), HOLDS, "holds"),
        target_c=target,
        water=water,
        pulled_at=parse_optional_datetime(raw.get("pulled_at"), "pulled_at"),
    )


@dataclass
class Ticket:
    desk: Desk
    lots: list[Lot] = field(default_factory=list)

    def validate(self) -> None:
        if not self.lots:
            raise ValueError("Ticket has no lots")
        if self.desk.slots < 1:
            raise ValueError("Desk slots must be at least 1")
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
