"""Ticket input types for the short-pick exception desk."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .catalog import (
    CUSTOMER_CLASSES,
    DISPOSITIONS,
    FAMILIES,
    REASONS,
    UOMS,
    Family,
    Floor,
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
    replen_slots: int
    wait_min: int
    watch_min: int
    allow_sub: bool
    allow_split: bool
    count_on_empty: bool
    drop_ok: bool
    mode: str
    hot_skus: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "preset": self.preset,
            "name": self.name,
            "as_of": _fmt(self.as_of),
            "replen_slots": self.replen_slots,
            "wait_min": self.wait_min,
            "watch_min": self.watch_min,
            "allow_sub": self.allow_sub,
            "allow_split": self.allow_split,
            "count_on_empty": self.count_on_empty,
            "drop_ok": self.drop_ok,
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
    floor: Floor | None = get_preset(preset_key) if preset_key else None
    if floor is None:
        raise ValueError("Desk needs a preset")
    as_of = parse_datetime(str(raw.get("as_of") or ""), "as_of")
    slots = _opt_int(raw.get("replen_slots"), "replen_slots", minimum=1)
    wait = _opt_int(raw.get("wait_min"), "wait_min", minimum=1)
    watch = _opt_int(raw.get("watch_min"), "watch_min")
    mode = str(raw.get("mode") or floor.mode).strip().lower()
    if mode not in ("grocery", "ecom", "gdp", "cold", "threepl"):
        raise ValueError("mode must be grocery, ecom, gdp, cold, or threepl")
    if "allow_sub" in raw and raw.get("allow_sub") not in (None, ""):
        allow_sub = _bool(raw.get("allow_sub"), "allow_sub")
    else:
        allow_sub = floor.allow_sub
    if "allow_split" in raw and raw.get("allow_split") not in (None, ""):
        allow_split = _bool(raw.get("allow_split"), "allow_split")
    else:
        allow_split = floor.allow_split
    if "count_on_empty" in raw and raw.get("count_on_empty") not in (None, ""):
        count_on_empty = _bool(raw.get("count_on_empty"), "count_on_empty")
    else:
        count_on_empty = floor.count_on_empty
    if "drop_ok" in raw and raw.get("drop_ok") not in (None, ""):
        drop_ok = _bool(raw.get("drop_ok"), "drop_ok")
    else:
        drop_ok = floor.drop_ok
    return Desk(
        id=desk_id,
        preset=preset_key,
        name=str(raw.get("name") or floor.name).strip(),
        as_of=as_of,
        replen_slots=floor.replen_slots if slots is None else slots,
        wait_min=floor.wait_min if wait is None else wait,
        watch_min=floor.watch_min if watch is None else watch,
        allow_sub=allow_sub,
        allow_split=allow_split,
        count_on_empty=count_on_empty,
        drop_ok=drop_ok,
        mode=mode,
        hot_skus=parse_tags(raw.get("hot_skus"), "hot_skus"),
    )


@dataclass(frozen=True)
class Line:
    line_id: str
    order_id: str
    sku: str
    family: str
    customer: str
    customer_class: str
    ordered: int
    picked: int
    face_on_hand: int
    cutoff_at: datetime
    picked_at: datetime
    reason: str
    disposition: str
    reserve_qty: int = 0
    replen_eta_min: int | None = None
    substitute_sku: str = ""
    substitute_qty: int = 0
    walkers: int = 1
    uom: str = "each"
    pack: int = 1
    hot_sku: bool = False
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
        if not self.order_id.strip():
            raise ValueError(f"Line '{self.line_id}' needs an order_id")
        if not self.sku.strip():
            raise ValueError(f"Line '{self.line_id}' needs a sku")
        if not self.customer.strip():
            raise ValueError(f"Line '{self.line_id}' needs a customer")
        _enum(self.family, FAMILIES, "family")
        _enum(self.disposition, DISPOSITIONS, "disposition")
        _enum(self.uom, UOMS, "uom")
        _enum(self.reason, REASONS, "reason")
        _enum(self.customer_class, CUSTOMER_CLASSES, "customer_class")
        if self.ordered < 1:
            raise ValueError(f"Line '{self.line_id}' ordered must be at least 1")
        if self.picked < 0:
            raise ValueError(f"Line '{self.line_id}' picked cannot be negative")
        if self.picked > self.ordered:
            raise ValueError(f"Line '{self.line_id}' picked cannot exceed ordered")
        if self.face_on_hand < 0:
            raise ValueError(f"Line '{self.line_id}' face_on_hand cannot be negative")
        if self.reserve_qty < 0:
            raise ValueError(f"Line '{self.line_id}' reserve_qty cannot be negative")
        if self.substitute_qty < 0:
            raise ValueError(f"Line '{self.line_id}' substitute_qty cannot be negative")
        if self.pack < 1:
            raise ValueError(f"Line '{self.line_id}' pack must be at least 1")
        if self.walkers < 1:
            raise ValueError(f"Line '{self.line_id}' walkers must be at least 1")
        if self.replen_eta_min is not None and self.replen_eta_min < 1:
            raise ValueError(f"Line '{self.line_id}' replen_eta_min must be at least 1")
        if self.substitute_qty > 0 and not self.substitute_sku.strip():
            raise ValueError(f"Line '{self.line_id}' substitute_qty needs a substitute_sku")
        if self.picked_at > desk.as_of:
            raise ValueError(f"Line '{self.line_id}' picked_at cannot be after as_of")
        if self.disposition == "open" and self.closed_at is not None:
            raise ValueError(f"Line '{self.line_id}' is still open and cannot have closed_at")
        if self.disposition != "open" and self.closed_at is None:
            raise ValueError(f"Line '{self.line_id}' is {self.disposition} and needs closed_at")
        if self.closed_at is not None and self.closed_at < self.picked_at:
            raise ValueError(f"Line '{self.line_id}' closed_at cannot be before picked_at")

    def as_dict(self) -> dict[str, object]:
        return {
            "line_id": self.line_id,
            "order_id": self.order_id,
            "sku": self.sku,
            "family": self.family,
            "customer": self.customer,
            "customer_class": self.customer_class,
            "ordered": self.ordered,
            "picked": self.picked,
            "face_on_hand": self.face_on_hand,
            "reserve_qty": self.reserve_qty,
            "replen_eta_min": self.replen_eta_min,
            "substitute_sku": self.substitute_sku,
            "substitute_qty": self.substitute_qty,
            "walkers": self.walkers,
            "cutoff_at": _fmt(self.cutoff_at),
            "picked_at": _fmt(self.picked_at),
            "reason": self.reason,
            "disposition": self.disposition,
            "uom": self.uom,
            "pack": self.pack,
            "hot_sku": self.hot_sku,
            "closed_at": None if self.closed_at is None else _fmt(self.closed_at),
        }


def _line_from_dict(raw: dict[str, Any]) -> Line:
    if not isinstance(raw, dict):
        raise ValueError("Each line must be an object")
    ordered = _opt_int(raw.get("ordered"), "ordered", minimum=1)
    picked = _opt_int(raw.get("picked"), "picked")
    face = _opt_int(raw.get("face_on_hand"), "face_on_hand")
    reserve = _opt_int(raw.get("reserve_qty"), "reserve_qty")
    eta = _opt_int(raw.get("replen_eta_min"), "replen_eta_min", minimum=1)
    sub_qty = _opt_int(raw.get("substitute_qty"), "substitute_qty")
    walkers = _opt_int(raw.get("walkers"), "walkers", minimum=1)
    pack = _opt_int(raw.get("pack"), "pack", minimum=1)
    if ordered is None:
        raise ValueError("Each line needs ordered")
    if picked is None:
        raise ValueError("Each line needs picked")
    if face is None:
        raise ValueError("Each line needs face_on_hand")
    if "replen_eta_min" not in raw or raw.get("replen_eta_min") in (None, ""):
        eta = None
    return Line(
        line_id=str(raw.get("line_id") or "").strip(),
        order_id=str(raw.get("order_id") or "").strip(),
        sku=str(raw.get("sku") or "").strip(),
        family=_enum(str(raw.get("family") or ""), FAMILIES, "family"),
        customer=str(raw.get("customer") or "").strip(),
        customer_class=_enum(
            str(raw.get("customer_class") or "standard"), CUSTOMER_CLASSES, "customer_class"
        ),
        ordered=ordered,
        picked=picked,
        face_on_hand=face,
        reserve_qty=0 if reserve is None else reserve,
        replen_eta_min=eta,
        substitute_sku=str(raw.get("substitute_sku") or "").strip(),
        substitute_qty=0 if sub_qty is None else sub_qty,
        walkers=1 if walkers is None else walkers,
        cutoff_at=parse_datetime(str(raw.get("cutoff_at") or ""), "cutoff_at"),
        picked_at=parse_datetime(str(raw.get("picked_at") or ""), "picked_at"),
        reason=_enum(str(raw.get("reason") or "empty_face"), REASONS, "reason"),
        disposition=_enum(str(raw.get("disposition") or "open"), DISPOSITIONS, "disposition"),
        uom=_enum(str(raw.get("uom") or "each"), UOMS, "uom"),
        pack=1 if pack is None else pack,
        hot_sku=_bool(raw.get("hot_sku"), "hot_sku"),
        closed_at=parse_optional_datetime(raw.get("closed_at"), "closed_at"),
    )


@dataclass
class Ticket:
    desk: Desk
    lines: list[Line] = field(default_factory=list)

    def validate(self) -> None:
        if not self.lines:
            raise ValueError("Ticket has no lines")
        if self.desk.replen_slots < 1:
            raise ValueError("Desk replen_slots must be at least 1")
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
            raw_lines = payload.get("picks") or []
        lines = [_line_from_dict(raw) for raw in raw_lines]
        ticket = cls(desk=desk, lines=lines)
        ticket.validate()
        return ticket
