"""Ticket input types for the pallet banding / strapping desk."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .catalog import (
    CUSTOMER_CLASSES,
    DESTINATIONS,
    DISPOSITIONS,
    FAMILIES,
    MATERIALS,
    METHODS,
    SEALS,
    Family,
    Lane,
    get_family,
    get_material,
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
    min_width_mm: int
    min_vertical: int
    min_horizontal: int
    min_tension_n: int
    edge_protectors: bool
    strap_stations: int
    allow_hand: bool
    hand_extra_vertical: int
    crush_max_tension_n: int | None
    max_height_mm: int
    max_broken: int
    max_cut: int
    base_containment: int
    steel_only: bool
    mode: str
    hot_skus: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "preset": self.preset,
            "name": self.name,
            "as_of": _fmt(self.as_of),
            "min_width_mm": self.min_width_mm,
            "min_vertical": self.min_vertical,
            "min_horizontal": self.min_horizontal,
            "min_tension_n": self.min_tension_n,
            "edge_protectors": self.edge_protectors,
            "strap_stations": self.strap_stations,
            "allow_hand": self.allow_hand,
            "hand_extra_vertical": self.hand_extra_vertical,
            "crush_max_tension_n": self.crush_max_tension_n,
            "max_height_mm": self.max_height_mm,
            "max_broken": self.max_broken,
            "max_cut": self.max_cut,
            "base_containment": self.base_containment,
            "steel_only": self.steel_only,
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
    stations = _opt_int(raw.get("strap_stations"), "strap_stations", minimum=1)
    width = _opt_int(raw.get("min_width_mm"), "min_width_mm", minimum=1)
    vertical = _opt_int(raw.get("min_vertical"), "min_vertical")
    horizontal = _opt_int(raw.get("min_horizontal"), "min_horizontal")
    tension = _opt_int(raw.get("min_tension_n"), "min_tension_n", minimum=1)
    extra = _opt_int(raw.get("hand_extra_vertical"), "hand_extra_vertical")
    crush = _opt_int(raw.get("crush_max_tension_n"), "crush_max_tension_n", minimum=1)
    height = _opt_int(raw.get("max_height_mm"), "max_height_mm", minimum=1)
    broken = _opt_int(raw.get("max_broken"), "max_broken")
    cut = _opt_int(raw.get("max_cut"), "max_cut")
    base = _opt_int(raw.get("base_containment"), "base_containment", minimum=1)
    mode = str(raw.get("mode") or lane.mode).strip().lower()
    if mode not in ("dry", "export", "lumber", "brick", "coil"):
        raise ValueError("mode must be dry, export, lumber, brick, or coil")
    crush_max = lane.crush_max_tension_n if crush is None else crush
    if "crush_max_tension_n" in raw and raw.get("crush_max_tension_n") in (None, ""):
        crush_max = None
    return Desk(
        id=desk_id,
        preset=preset_key,
        name=str(raw.get("name") or lane.name).strip(),
        as_of=as_of,
        min_width_mm=lane.min_width_mm if width is None else width,
        min_vertical=lane.min_vertical if vertical is None else vertical,
        min_horizontal=lane.min_horizontal if horizontal is None else horizontal,
        min_tension_n=lane.min_tension_n if tension is None else tension,
        edge_protectors=_override_bool(raw, "edge_protectors", lane.edge_protectors),
        strap_stations=lane.strap_stations if stations is None else stations,
        allow_hand=_override_bool(raw, "allow_hand", lane.allow_hand),
        hand_extra_vertical=lane.hand_extra_vertical if extra is None else extra,
        crush_max_tension_n=crush_max,
        max_height_mm=lane.max_height_mm if height is None else height,
        max_broken=lane.max_broken if broken is None else broken,
        max_cut=lane.max_cut if cut is None else cut,
        base_containment=lane.base_containment if base is None else base,
        steel_only=_override_bool(raw, "steel_only", lane.steel_only),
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
    strapped_at: datetime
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
        _enum(self.material, MATERIALS, "material")
        _enum(self.seal, SEALS, "seal")
        get_material(self.material)
        if self.height_mm < 1:
            raise ValueError(f"Pallet '{self.pallet_id}' height_mm must be at least 1")
        if self.weight_kg <= 0:
            raise ValueError(f"Pallet '{self.pallet_id}' weight_kg must be positive")
        if self.width_mm < 1:
            raise ValueError(f"Pallet '{self.pallet_id}' width_mm must be at least 1")
        if self.vertical < 0:
            raise ValueError(f"Pallet '{self.pallet_id}' vertical cannot be negative")
        if self.horizontal < 0:
            raise ValueError(f"Pallet '{self.pallet_id}' horizontal cannot be negative")
        if self.tension_n < 0:
            raise ValueError(f"Pallet '{self.pallet_id}' tension_n cannot be negative")
        if self.broken < 0:
            raise ValueError(f"Pallet '{self.pallet_id}' broken cannot be negative")
        if self.cut < 0:
            raise ValueError(f"Pallet '{self.pallet_id}' cut cannot be negative")
        if self.stations < 1:
            raise ValueError(f"Pallet '{self.pallet_id}' stations must be at least 1")
        if self.strapped_at > desk.as_of:
            raise ValueError(f"Pallet '{self.pallet_id}' strapped_at cannot be after as_of")
        if self.disposition == "open" and self.closed_at is not None:
            raise ValueError(f"Pallet '{self.pallet_id}' is still open and cannot have closed_at")
        if self.disposition != "open" and self.closed_at is None:
            raise ValueError(f"Pallet '{self.pallet_id}' is {self.disposition} and needs closed_at")
        if self.closed_at is not None and self.closed_at < self.strapped_at:
            raise ValueError(f"Pallet '{self.pallet_id}' closed_at cannot be before strapped_at")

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
            "disposition": self.disposition,
            "hot_sku": self.hot_sku,
            "closed_at": None if self.closed_at is None else _fmt(self.closed_at),
        }


def _pallet_from_dict(raw: dict[str, Any]) -> Pallet:
    if not isinstance(raw, dict):
        raise ValueError("Each pallet must be an object")
    height = _opt_int(raw.get("height_mm"), "height_mm", minimum=1)
    weight = _opt_float(raw.get("weight_kg"), "weight_kg", minimum=0)
    width = _opt_int(raw.get("width_mm"), "width_mm", minimum=1)
    vertical = _opt_int(raw.get("vertical"), "vertical")
    horizontal = _opt_int(raw.get("horizontal"), "horizontal")
    tension = _opt_int(raw.get("tension_n"), "tension_n")
    broken = _opt_int(raw.get("broken"), "broken")
    cut = _opt_int(raw.get("cut"), "cut")
    stations = _opt_int(raw.get("stations"), "stations", minimum=1)
    if height is None:
        raise ValueError("Each pallet needs height_mm")
    if weight is None:
        raise ValueError("Each pallet needs weight_kg")
    if width is None:
        raise ValueError("Each pallet needs width_mm")
    if vertical is None:
        raise ValueError("Each pallet needs vertical")
    if horizontal is None:
        raise ValueError("Each pallet needs horizontal")
    if tension is None:
        raise ValueError("Each pallet needs tension_n")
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
        material=_enum(str(raw.get("material") or "pet"), MATERIALS, "material"),
        width_mm=width,
        vertical=vertical,
        horizontal=horizontal,
        tension_n=tension,
        seal=_enum(str(raw.get("seal") or "friction"), SEALS, "seal"),
        edge_protectors=_bool(raw.get("edge_protectors"), "edge_protectors"),
        broken=0 if broken is None else broken,
        cut=0 if cut is None else cut,
        method=_enum(str(raw.get("method") or "machine"), METHODS, "method"),
        stations=1 if stations is None else stations,
        strapped_at=parse_datetime(str(raw.get("strapped_at") or ""), "strapped_at"),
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
        if self.desk.strap_stations < 1:
            raise ValueError("Desk strap_stations must be at least 1")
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
