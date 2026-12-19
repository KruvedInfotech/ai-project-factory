"""Ticket input types for the inbound ASN vs physical count desk."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .catalog import DISPOSITIONS, FAMILIES, UOMS, Family, Dock, get_family, get_preset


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


@dataclass(frozen=True)
class Desk:
    id: str
    preset: str
    name: str
    as_of: datetime
    slots: int
    receive_sla_min: int
    watch_min: int
    short_tol_pct: float
    over_tol_pct: float
    damage_tol_pct: float
    allow_blind: bool
    mode: str
    vendors_watch: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "preset": self.preset,
            "name": self.name,
            "as_of": _fmt(self.as_of),
            "slots": self.slots,
            "receive_sla_min": self.receive_sla_min,
            "watch_min": self.watch_min,
            "short_tol_pct": self.short_tol_pct,
            "over_tol_pct": self.over_tol_pct,
            "damage_tol_pct": self.damage_tol_pct,
            "allow_blind": self.allow_blind,
            "mode": self.mode,
            "vendors_watch": list(self.vendors_watch),
        }

    def watching(self, vendor: str) -> bool:
        needle = vendor.strip().lower()
        return any(name.strip().lower() == needle for name in self.vendors_watch if needle)


def desk_from_dict(raw: dict[str, Any]) -> Desk:
    if not isinstance(raw, dict):
        raise ValueError("desk must be an object")
    desk_id = str(raw.get("id") or "").strip()
    if not desk_id:
        raise ValueError("Desk needs an id")
    preset_key = str(raw.get("preset") or "").strip()
    dock: Dock | None = get_preset(preset_key) if preset_key else None
    if dock is None:
        raise ValueError("Desk needs a preset")
    as_of = parse_datetime(str(raw.get("as_of") or ""), "as_of")
    slots = _opt_int(raw.get("slots"), "slots", minimum=1)
    sla = _opt_int(raw.get("receive_sla_min"), "receive_sla_min", minimum=1)
    watch = _opt_int(raw.get("watch_min"), "watch_min")
    short_tol = _opt_float(raw.get("short_tol_pct"), "short_tol_pct")
    over_tol = _opt_float(raw.get("over_tol_pct"), "over_tol_pct")
    damage_tol = _opt_float(raw.get("damage_tol_pct"), "damage_tol_pct")
    mode = str(raw.get("mode") or dock.mode).strip().lower()
    if mode not in ("grocery", "produce", "crossdock", "gdp", "parcel"):
        raise ValueError("mode must be grocery, produce, crossdock, gdp, or parcel")
    if "allow_blind" in raw and raw.get("allow_blind") not in (None, ""):
        allow_blind = _bool(raw.get("allow_blind"), "allow_blind")
    else:
        allow_blind = dock.allow_blind
    return Desk(
        id=desk_id,
        preset=preset_key,
        name=str(raw.get("name") or dock.name).strip(),
        as_of=as_of,
        slots=dock.slots if slots is None else slots,
        receive_sla_min=dock.receive_sla_min if sla is None else sla,
        watch_min=dock.watch_min if watch is None else watch,
        short_tol_pct=dock.short_tol_pct if short_tol is None else short_tol,
        over_tol_pct=dock.over_tol_pct if over_tol is None else over_tol,
        damage_tol_pct=dock.damage_tol_pct if damage_tol is None else damage_tol,
        allow_blind=allow_blind,
        mode=mode,
        vendors_watch=parse_tags(raw.get("vendors_watch"), "vendors_watch"),
    )


@dataclass(frozen=True)
class Line:
    line_id: str
    sku: str
    family: str
    vendor: str
    expected: int
    pallets: int
    arrived_at: datetime
    disposition: str
    counted: int | None = None
    damaged: int = 0
    lot: str = ""
    uom: str = "each"
    pack: int = 1
    seal_ok: bool = True
    vendor_watch: bool = False
    closed_at: datetime | None = None

    def family_spec(self) -> Family:
        return get_family(self.family)

    def units(self, qty: int | None) -> int | None:
        if qty is None:
            return None
        return qty * self.pack if self.uom == "case" else qty

    def validate(self, desk: Desk) -> None:
        if not self.line_id.strip():
            raise ValueError("Each line needs a line_id")
        if not self.sku.strip():
            raise ValueError(f"Line '{self.line_id}' needs a sku")
        if not self.vendor.strip():
            raise ValueError(f"Line '{self.line_id}' needs a vendor")
        _enum(self.family, FAMILIES, "family")
        _enum(self.disposition, DISPOSITIONS, "disposition")
        _enum(self.uom, UOMS, "uom")
        if self.expected < 0:
            raise ValueError(f"Line '{self.line_id}' expected cannot be negative")
        if self.pallets < 1:
            raise ValueError(f"Line '{self.line_id}' pallets must be at least 1")
        if self.pack < 1:
            raise ValueError(f"Line '{self.line_id}' pack must be at least 1")
        if self.uom == "case" and self.pack < 1:
            raise ValueError(f"Line '{self.line_id}' case pack must be at least 1")
        if self.counted is not None and self.counted < 0:
            raise ValueError(f"Line '{self.line_id}' counted cannot be negative")
        if self.damaged < 0:
            raise ValueError(f"Line '{self.line_id}' damaged cannot be negative")
        if self.counted is None and self.damaged > 0:
            raise ValueError(f"Line '{self.line_id}' cannot have damaged units before a count")
        if self.counted is not None and self.damaged > self.counted:
            raise ValueError(f"Line '{self.line_id}' damaged cannot exceed counted")
        if self.expected == 0 and (self.counted is None or self.counted == 0):
            raise ValueError(f"Line '{self.line_id}' needs an ASN qty or a counted qty")
        if self.arrived_at > desk.as_of:
            raise ValueError(f"Line '{self.line_id}' arrived_at cannot be after as_of")
        if self.disposition == "open" and self.closed_at is not None:
            raise ValueError(f"Line '{self.line_id}' is still open and cannot have closed_at")
        if self.disposition != "open" and self.closed_at is None:
            raise ValueError(f"Line '{self.line_id}' is {self.disposition} and needs closed_at")
        if self.closed_at is not None and self.closed_at < self.arrived_at:
            raise ValueError(f"Line '{self.line_id}' closed_at cannot be before arrived_at")

    def as_dict(self) -> dict[str, object]:
        return {
            "line_id": self.line_id,
            "sku": self.sku,
            "lot": self.lot,
            "family": self.family,
            "vendor": self.vendor,
            "expected": self.expected,
            "counted": self.counted,
            "damaged": self.damaged,
            "pallets": self.pallets,
            "arrived_at": _fmt(self.arrived_at),
            "disposition": self.disposition,
            "uom": self.uom,
            "pack": self.pack,
            "seal_ok": self.seal_ok,
            "vendor_watch": self.vendor_watch,
            "closed_at": None if self.closed_at is None else _fmt(self.closed_at),
        }


def _line_from_dict(raw: dict[str, Any]) -> Line:
    if not isinstance(raw, dict):
        raise ValueError("Each line must be an object")
    expected = _opt_int(raw.get("expected"), "expected")
    pallets = _opt_int(raw.get("pallets"), "pallets", minimum=1)
    counted = _opt_int(raw.get("counted"), "counted")
    damaged = _opt_int(raw.get("damaged"), "damaged")
    pack = _opt_int(raw.get("pack"), "pack", minimum=1)
    if expected is None:
        raise ValueError("Each line needs expected")
    if pallets is None:
        raise ValueError("Each line needs pallets")
    if "counted" not in raw or raw.get("counted") in (None, ""):
        counted = None
    return Line(
        line_id=str(raw.get("line_id") or "").strip(),
        sku=str(raw.get("sku") or "").strip(),
        lot=str(raw.get("lot") or "").strip(),
        family=_enum(str(raw.get("family") or ""), FAMILIES, "family"),
        vendor=str(raw.get("vendor") or "").strip(),
        expected=expected,
        counted=counted,
        damaged=0 if damaged is None else damaged,
        pallets=pallets,
        arrived_at=parse_datetime(str(raw.get("arrived_at") or ""), "arrived_at"),
        disposition=_enum(str(raw.get("disposition") or "open"), DISPOSITIONS, "disposition"),
        uom=_enum(str(raw.get("uom") or "each"), UOMS, "uom"),
        pack=1 if pack is None else pack,
        seal_ok=_bool(raw.get("seal_ok"), "seal_ok", default=True),
        vendor_watch=_bool(raw.get("vendor_watch"), "vendor_watch"),
        closed_at=parse_optional_datetime(raw.get("closed_at"), "closed_at"),
    )


@dataclass
class Ticket:
    desk: Desk
    lines: list[Line] = field(default_factory=list)

    def validate(self) -> None:
        if not self.lines:
            raise ValueError("Ticket has no lines")
        if self.desk.slots < 1:
            raise ValueError("Desk slots must be at least 1")
        seen: set[str] = set()
        for line in self.lines:
            line.validate(self.desk)
            if line.line_id in seen:
                raise ValueError(f"Duplicate line_id '{line.line_id}'")
            seen.add(line.line_id)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Ticket:
        if not isinstance(payload, dict):
            raise ValueError("Ticket must be an object")
        desk = desk_from_dict(payload.get("desk") or {})
        raw_lines = payload.get("lines")
        if raw_lines is None:
            raw_lines = payload.get("lots") or []
        lines = [_line_from_dict(raw) for raw in raw_lines]
        ticket = cls(desk=desk, lines=lines)
        ticket.validate()
        return ticket
