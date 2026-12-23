"""Ticket input types for the stretch-wrap integrity desk."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .catalog import (
    CUSTOMER_CLASSES,
    DESTINATIONS,
    DISPOSITIONS,
    FAMILIES,
    METHODS,
    Family,
    Lane,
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


def _opt_int(raw: Any, label: str, minimum: int | None = 0) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be an integer") from exc
    if minimum is not None and value < minimum:
        raise ValueError(
            f"{label} cannot be negative" if minimum == 0 else f"{label} must be at least {minimum}"
        )
    return value


def _opt_float(raw: Any, label: str, minimum: float | None = 0) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a number") from exc
    if minimum is not None and value < minimum:
        raise ValueError(
            f"{label} cannot be negative" if minimum == 0 else f"{label} must be at least {minimum}"
        )
    return value


def _bool(raw: Any, label: str, default: bool = False) -> bool:
    if raw is None or raw == "":
        return default
    if isinstance(raw, bool):
        return raw
    text = str(raw).strip().lower()
    if text in ("1", "true", "yes", "y"):
        return True
    if text in ("0", "false", "no", "n"):
        return False
    raise ValueError(f"{label} must be true or false")


def parse_tags(raw: Any, label: str) -> tuple[str, ...]:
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
        if item not in seen:
            seen.append(item)
    return tuple(seen)


def _fmt(stamp: datetime) -> str:
    if stamp.second or stamp.microsecond:
        return stamp.strftime("%Y-%m-%dT%H:%M:%S")
    return stamp.strftime("%Y-%m-%dT%H:%M")


def _override_bool(raw: dict[str, Any], key: str, default: bool) -> bool:
    if key in raw and raw.get(key) not in (None, ""):
        return _bool(raw.get(key), key)
    return default


@dataclass(frozen=True)
class Desk:
    id: str
    preset: str
    name: str
    as_of: datetime
    min_micron: int
    min_wraps: int
    min_overlap: int
    min_pretension: int
    min_top_wraps: int
    min_bottom_wraps: int
    lock_to_pallet: bool
    top_sheet: bool
    corner_boards: bool
    wrap_stations: int
    allow_hand: bool
    hand_extra: int
    crush_max_wraps: int | None
    max_height_mm: int
    max_tears: int
    max_holes: int
    base_containment: int
    mode: str
    hot_skus: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "preset": self.preset,
            "name": self.name,
            "as_of": _fmt(self.as_of),
            "min_micron": self.min_micron,
            "min_wraps": self.min_wraps,
            "min_overlap": self.min_overlap,
            "min_pretension": self.min_pretension,
            "min_top_wraps": self.min_top_wraps,
            "min_bottom_wraps": self.min_bottom_wraps,
            "lock_to_pallet": self.lock_to_pallet,
            "top_sheet": self.top_sheet,
            "corner_boards": self.corner_boards,
            "wrap_stations": self.wrap_stations,
            "allow_hand": self.allow_hand,
            "hand_extra": self.hand_extra,
            "crush_max_wraps": self.crush_max_wraps,
            "max_height_mm": self.max_height_mm,
            "max_tears": self.max_tears,
            "max_holes": self.max_holes,
            "base_containment": self.base_containment,
            "mode": self.mode,
            "hot_skus": list(self.hot_skus),
        }

    def watching(self, sku: str) -> bool:
        needle = sku.strip().lower()
        return any(name.strip().lower() == needle for name in self.hot_skus if needle)


def desk_from_dict(raw: dict[str, Any]) -> Desk:
    if not isinstance(raw, dict):
        raise ValueError("desk must be an object")
    desk_id = str(raw.get("id") or "").strip()
    if not desk_id:
        raise ValueError("Desk needs an id")
    preset_key = str(raw.get("preset") or "").strip()
    lane: Lane | None = get_preset(preset_key) if preset_key else None
    if lane is None:
        raise ValueError("Desk needs a preset")
    as_of = parse_datetime(str(raw.get("as_of") or ""), "as_of")
    stations = _opt_int(raw.get("wrap_stations"), "wrap_stations", minimum=1)
    micron = _opt_int(raw.get("min_micron"), "min_micron", minimum=1)
    wraps = _opt_int(raw.get("min_wraps"), "min_wraps", minimum=1)
    overlap = _opt_int(raw.get("min_overlap"), "min_overlap")
    pretension = _opt_int(raw.get("min_pretension"), "min_pretension")
    top = _opt_int(raw.get("min_top_wraps"), "min_top_wraps")
    bottom = _opt_int(raw.get("min_bottom_wraps"), "min_bottom_wraps")
    hand_extra = _opt_int(raw.get("hand_extra"), "hand_extra")
    crush = _opt_int(raw.get("crush_max_wraps"), "crush_max_wraps", minimum=1)
    height = _opt_int(raw.get("max_height_mm"), "max_height_mm", minimum=1)
    tears = _opt_int(raw.get("max_tears"), "max_tears")
    holes = _opt_int(raw.get("max_holes"), "max_holes")
    base = _opt_int(raw.get("base_containment"), "base_containment", minimum=1)
    mode = str(raw.get("mode") or lane.mode).strip().lower()
    if mode not in ("dry", "export", "cold", "display", "bag"):
        raise ValueError("mode must be dry, export, cold, display, or bag")
    crush_max = lane.crush_max_wraps if crush is None else crush
    if "crush_max_wraps" in raw and raw.get("crush_max_wraps") in (None, ""):
        crush_max = None
    return Desk(
        id=desk_id,
        preset=preset_key,
        name=str(raw.get("name") or lane.name).strip(),
        as_of=as_of,
        min_micron=lane.min_micron if micron is None else micron,
        min_wraps=lane.min_wraps if wraps is None else wraps,
        min_overlap=lane.min_overlap if overlap is None else overlap,
        min_pretension=lane.min_pretension if pretension is None else pretension,
        min_top_wraps=lane.min_top_wraps if top is None else top,
        min_bottom_wraps=lane.min_bottom_wraps if bottom is None else bottom,
        lock_to_pallet=_override_bool(raw, "lock_to_pallet", lane.lock_to_pallet),
        top_sheet=_override_bool(raw, "top_sheet", lane.top_sheet),
        corner_boards=_override_bool(raw, "corner_boards", lane.corner_boards),
        wrap_stations=lane.wrap_stations if stations is None else stations,
        allow_hand=_override_bool(raw, "allow_hand", lane.allow_hand),
        hand_extra=lane.hand_extra if hand_extra is None else hand_extra,
        crush_max_wraps=crush_max,
        max_height_mm=lane.max_height_mm if height is None else height,
        max_tears=lane.max_tears if tears is None else tears,
        max_holes=lane.max_holes if holes is None else holes,
        base_containment=lane.base_containment if base is None else base,
        mode=mode,
        hot_skus=parse_tags(raw.get("hot_skus"), "hot_skus"),
    )


@dataclass(frozen=True)
class Pallet:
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
    wrapped_at: datetime
    disposition: str
    stations: int = 1
    hot_sku: bool = False
    closed_at: datetime | None = None

    def family_spec(self) -> Family:
        return get_family(self.family)

    def validate(self, desk: Desk) -> None:
        if not self.pallet_id.strip():
            raise ValueError("Each pallet needs a pallet_id")
        if not self.sku.strip():
            raise ValueError(f"Pallet '{self.pallet_id}' needs a sku")
        if not self.customer.strip():
            raise ValueError(f"Pallet '{self.pallet_id}' needs a customer")
        _enum(self.family, FAMILIES, "family")
        _enum(self.disposition, DISPOSITIONS, "disposition")
        _enum(self.method, METHODS, "method")
        _enum(self.dest, DESTINATIONS, "dest")
        _enum(self.customer_class, CUSTOMER_CLASSES, "customer_class")
        if self.height_mm < 1:
            raise ValueError(f"Pallet '{self.pallet_id}' height_mm must be at least 1")
        if self.weight_kg <= 0:
            raise ValueError(f"Pallet '{self.pallet_id}' weight_kg must be positive")
        if self.film_micron < 1:
            raise ValueError(f"Pallet '{self.pallet_id}' film_micron must be at least 1")
        if self.wraps < 0:
            raise ValueError(f"Pallet '{self.pallet_id}' wraps cannot be negative")
        if not 0 <= self.overlap_pct <= 100:
            raise ValueError(f"Pallet '{self.pallet_id}' overlap_pct must be 0–100")
        if not 0 <= self.pretension_pct <= 100:
            raise ValueError(f"Pallet '{self.pallet_id}' pretension_pct must be 0–100")
        if self.top_wraps < 0:
            raise ValueError(f"Pallet '{self.pallet_id}' top_wraps cannot be negative")
        if self.bottom_wraps < 0:
            raise ValueError(f"Pallet '{self.pallet_id}' bottom_wraps cannot be negative")
        if self.tears < 0:
            raise ValueError(f"Pallet '{self.pallet_id}' tears cannot be negative")
        if self.holes < 0:
            raise ValueError(f"Pallet '{self.pallet_id}' holes cannot be negative")
        if self.stations < 1:
            raise ValueError(f"Pallet '{self.pallet_id}' stations must be at least 1")
        if self.wrapped_at > desk.as_of:
            raise ValueError(f"Pallet '{self.pallet_id}' wrapped_at cannot be after as_of")
        if self.disposition == "open" and self.closed_at is not None:
            raise ValueError(f"Pallet '{self.pallet_id}' is still open and cannot have closed_at")
        if self.disposition != "open" and self.closed_at is None:
            raise ValueError(f"Pallet '{self.pallet_id}' is {self.disposition} and needs closed_at")
        if self.closed_at is not None and self.closed_at < self.wrapped_at:
            raise ValueError(f"Pallet '{self.pallet_id}' closed_at cannot be before wrapped_at")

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
            "disposition": self.disposition,
            "hot_sku": self.hot_sku,
            "closed_at": None if self.closed_at is None else _fmt(self.closed_at),
        }


def _pallet_from_dict(raw: dict[str, Any]) -> Pallet:
    if not isinstance(raw, dict):
        raise ValueError("Each pallet must be an object")
    height = _opt_int(raw.get("height_mm"), "height_mm", minimum=1)
    weight = _opt_float(raw.get("weight_kg"), "weight_kg", minimum=0)
    micron = _opt_int(raw.get("film_micron"), "film_micron", minimum=1)
    wraps = _opt_int(raw.get("wraps"), "wraps")
    overlap = _opt_int(raw.get("overlap_pct"), "overlap_pct")
    pretension = _opt_int(raw.get("pretension_pct"), "pretension_pct")
    top = _opt_int(raw.get("top_wraps"), "top_wraps")
    bottom = _opt_int(raw.get("bottom_wraps"), "bottom_wraps")
    tears = _opt_int(raw.get("tears"), "tears")
    holes = _opt_int(raw.get("holes"), "holes")
    stations = _opt_int(raw.get("stations"), "stations", minimum=1)
    if height is None:
        raise ValueError("Each pallet needs height_mm")
    if weight is None:
        raise ValueError("Each pallet needs weight_kg")
    if micron is None:
        raise ValueError("Each pallet needs film_micron")
    if wraps is None:
        raise ValueError("Each pallet needs wraps")
    if overlap is None:
        raise ValueError("Each pallet needs overlap_pct")
    if pretension is None:
        raise ValueError("Each pallet needs pretension_pct")
    if top is None:
        raise ValueError("Each pallet needs top_wraps")
    if bottom is None:
        raise ValueError("Each pallet needs bottom_wraps")
    return Pallet(
        pallet_id=str(raw.get("pallet_id") or "").strip(),
        sku=str(raw.get("sku") or "").strip(),
        family=_enum(str(raw.get("family") or ""), FAMILIES, "family"),
        customer=str(raw.get("customer") or "").strip(),
        customer_class=_enum(
            str(raw.get("customer_class") or "standard"), CUSTOMER_CLASSES, "customer_class"
        ),
        dest=_enum(str(raw.get("dest") or "dc"), DESTINATIONS, "dest"),
        height_mm=height,
        weight_kg=weight,
        film_micron=micron,
        wraps=wraps,
        overlap_pct=overlap,
        pretension_pct=pretension,
        top_wraps=top,
        bottom_wraps=bottom,
        lock_to_pallet=_bool(raw.get("lock_to_pallet"), "lock_to_pallet", default=True),
        top_sheet=_bool(raw.get("top_sheet"), "top_sheet"),
        corner_boards=_bool(raw.get("corner_boards"), "corner_boards"),
        tears=0 if tears is None else tears,
        holes=0 if holes is None else holes,
        method=_enum(str(raw.get("method") or "machine"), METHODS, "method"),
        stations=1 if stations is None else stations,
        wrapped_at=parse_datetime(str(raw.get("wrapped_at") or ""), "wrapped_at"),
        disposition=_enum(str(raw.get("disposition") or "open"), DISPOSITIONS, "disposition"),
        hot_sku=_bool(raw.get("hot_sku"), "hot_sku"),
        closed_at=parse_optional_datetime(raw.get("closed_at"), "closed_at"),
    )


@dataclass
class Ticket:
    desk: Desk
    pallets: list[Pallet] = field(default_factory=list)

    def validate(self) -> None:
        if not self.pallets:
            raise ValueError("Ticket has no pallets")
        if self.desk.wrap_stations < 1:
            raise ValueError("Desk wrap_stations must be at least 1")
        seen: set[str] = set()
        for pallet in self.pallets:
            pallet.validate(self.desk)
            if pallet.pallet_id in seen:
                raise ValueError(f"Duplicate pallet_id '{pallet.pallet_id}'")
            seen.add(pallet.pallet_id)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Ticket:
        if not isinstance(payload, dict):
            raise ValueError("Ticket must be an object")
        desk = desk_from_dict(payload.get("desk") or {})
        raw_pallets = payload.get("pallets")
        if raw_pallets is None:
            raw_pallets = payload.get("loads") or []
        pallets = [_pallet_from_dict(raw) for raw in raw_pallets]
        ticket = cls(desk=desk, pallets=pallets)
        ticket.validate()
        return ticket
