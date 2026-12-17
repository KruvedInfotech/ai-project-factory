"""Ticket input types for the inbound quality hold desk."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .catalog import DISPOSITIONS, FAMILIES, HOLD_REASONS, Family, Pad, get_family, get_preset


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


def _bool(raw: Any, label: str) -> bool:
    if raw is None or raw == "":
        return False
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
    hold_sla_min: int
    watch_min: int
    max_hold_min: int
    accept_pct: float
    reject_pct: float
    min_sample: int
    mode: str
    vendors_watch: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "preset": self.preset,
            "name": self.name,
            "as_of": _fmt(self.as_of),
            "slots": self.slots,
            "hold_sla_min": self.hold_sla_min,
            "watch_min": self.watch_min,
            "max_hold_min": self.max_hold_min,
            "accept_pct": self.accept_pct,
            "reject_pct": self.reject_pct,
            "min_sample": self.min_sample,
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
    pad: Pad | None = get_preset(preset_key) if preset_key else None
    if pad is None:
        raise ValueError("Desk needs a preset")
    as_of = parse_datetime(str(raw.get("as_of") or ""), "as_of")
    slots = _opt_int(raw.get("slots"), "slots", minimum=1)
    sla = _opt_int(raw.get("hold_sla_min"), "hold_sla_min", minimum=1)
    watch = _opt_int(raw.get("watch_min"), "watch_min")
    dwell = _opt_int(raw.get("max_hold_min"), "max_hold_min", minimum=1)
    accept = _opt_float(raw.get("accept_pct"), "accept_pct")
    reject = _opt_float(raw.get("reject_pct"), "reject_pct")
    sample = _opt_int(raw.get("min_sample"), "min_sample", minimum=1)
    mode = str(raw.get("mode") or pad.mode).strip().lower()
    if mode not in ("ambient", "chill", "freeze", "controlled"):
        raise ValueError("mode must be ambient, chill, freeze, or controlled")
    accept_pct = pad.accept_pct if accept is None else accept
    reject_pct = pad.reject_pct if reject is None else reject
    if reject_pct < accept_pct:
        raise ValueError("reject_pct cannot be below accept_pct")
    return Desk(
        id=desk_id,
        preset=preset_key,
        name=str(raw.get("name") or pad.name).strip(),
        as_of=as_of,
        slots=pad.slots if slots is None else slots,
        hold_sla_min=pad.hold_sla_min if sla is None else sla,
        watch_min=pad.watch_min if watch is None else watch,
        max_hold_min=pad.max_hold_min if dwell is None else dwell,
        accept_pct=accept_pct,
        reject_pct=reject_pct,
        min_sample=pad.min_sample if sample is None else sample,
        mode=mode,
        vendors_watch=parse_tags(raw.get("vendors_watch"), "vendors_watch"),
    )


@dataclass(frozen=True)
class Lot:
    lot_id: str
    sku: str
    family: str
    vendor: str
    hold_reason: str
    lot_size: int
    pallets: int
    received_at: datetime
    disposition: str
    inspected_n: int
    defects: int
    critical: int
    receipt_c: float | None = None
    coa: bool = False
    photo: bool = False
    lab_clear: bool = False
    relabel: bool = False
    vendor_watch: bool = False
    closed_at: datetime | None = None

    def family_spec(self) -> Family:
        return get_family(self.family)

    def validate(self, desk: Desk) -> None:
        if not self.lot_id.strip():
            raise ValueError("Each lot needs a lot_id")
        if not self.sku.strip():
            raise ValueError(f"Lot '{self.lot_id}' needs a sku")
        if not self.vendor.strip():
            raise ValueError(f"Lot '{self.lot_id}' needs a vendor")
        _enum(self.family, FAMILIES, "family")
        _enum(self.hold_reason, HOLD_REASONS, "hold_reason")
        _enum(self.disposition, DISPOSITIONS, "disposition")
        if self.lot_size < 1:
            raise ValueError(f"Lot '{self.lot_id}' lot_size must be at least 1")
        if self.pallets < 1:
            raise ValueError(f"Lot '{self.lot_id}' pallets must be at least 1")
        if self.inspected_n < 0:
            raise ValueError(f"Lot '{self.lot_id}' inspected_n cannot be negative")
        if self.inspected_n > self.lot_size:
            raise ValueError(f"Lot '{self.lot_id}' inspected_n cannot exceed lot_size")
        if self.defects < 0 or self.critical < 0:
            raise ValueError(f"Lot '{self.lot_id}' defect counts cannot be negative")
        if self.defects > self.inspected_n:
            raise ValueError(f"Lot '{self.lot_id}' defects cannot exceed inspected_n")
        if self.critical > self.defects:
            raise ValueError(f"Lot '{self.lot_id}' critical cannot exceed defects")
        if self.received_at > desk.as_of:
            raise ValueError(f"Lot '{self.lot_id}' received_at cannot be after as_of")
        if self.disposition == "open" and self.closed_at is not None:
            raise ValueError(f"Lot '{self.lot_id}' is still open and cannot have closed_at")
        if self.disposition != "open" and self.closed_at is None:
            raise ValueError(f"Lot '{self.lot_id}' is {self.disposition} and needs closed_at")
        if self.closed_at is not None and self.closed_at < self.received_at:
            raise ValueError(f"Lot '{self.lot_id}' closed_at cannot be before received_at")
        if self.receipt_c is not None and not -40 <= self.receipt_c <= 60:
            raise ValueError(f"Lot '{self.lot_id}' receipt_c must be between -40 and 60")

    def as_dict(self) -> dict[str, object]:
        return {
            "lot_id": self.lot_id,
            "sku": self.sku,
            "family": self.family,
            "vendor": self.vendor,
            "hold_reason": self.hold_reason,
            "lot_size": self.lot_size,
            "pallets": self.pallets,
            "received_at": _fmt(self.received_at),
            "disposition": self.disposition,
            "inspected_n": self.inspected_n,
            "defects": self.defects,
            "critical": self.critical,
            "receipt_c": self.receipt_c,
            "coa": self.coa,
            "photo": self.photo,
            "lab_clear": self.lab_clear,
            "relabel": self.relabel,
            "vendor_watch": self.vendor_watch,
            "closed_at": None if self.closed_at is None else _fmt(self.closed_at),
        }


def _lot_from_dict(raw: dict[str, Any]) -> Lot:
    if not isinstance(raw, dict):
        raise ValueError("Each lot must be an object")
    lot_size = _opt_int(raw.get("lot_size"), "lot_size", minimum=1)
    pallets = _opt_int(raw.get("pallets"), "pallets", minimum=1)
    inspected = _opt_int(raw.get("inspected_n"), "inspected_n")
    defects = _opt_int(raw.get("defects"), "defects")
    critical = _opt_int(raw.get("critical"), "critical")
    if lot_size is None:
        raise ValueError("Each lot needs lot_size")
    if pallets is None:
        raise ValueError("Each lot needs pallets")
    return Lot(
        lot_id=str(raw.get("lot_id") or "").strip(),
        sku=str(raw.get("sku") or "").strip(),
        family=_enum(str(raw.get("family") or ""), FAMILIES, "family"),
        vendor=str(raw.get("vendor") or "").strip(),
        hold_reason=_enum(str(raw.get("hold_reason") or "spot_check"), HOLD_REASONS, "hold_reason"),
        lot_size=lot_size,
        pallets=pallets,
        received_at=parse_datetime(str(raw.get("received_at") or ""), "received_at"),
        disposition=_enum(str(raw.get("disposition") or "open"), DISPOSITIONS, "disposition"),
        inspected_n=0 if inspected is None else inspected,
        defects=0 if defects is None else defects,
        critical=0 if critical is None else critical,
        receipt_c=_opt_float(raw.get("receipt_c"), "receipt_c", minimum=None),
        coa=_bool(raw.get("coa"), "coa"),
        photo=_bool(raw.get("photo"), "photo"),
        lab_clear=_bool(raw.get("lab_clear"), "lab_clear"),
        relabel=_bool(raw.get("relabel"), "relabel"),
        vendor_watch=_bool(raw.get("vendor_watch"), "vendor_watch"),
        closed_at=parse_optional_datetime(raw.get("closed_at"), "closed_at"),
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
