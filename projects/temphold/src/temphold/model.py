"""Ticket input types for the temperature desk."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .catalog import BAND_IDS, PROBES, Band, DeskPolicy, get_band, get_preset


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


def _enum(value: str, allowed: tuple[str, ...], label: str) -> str:
    text = str(value).strip().lower()
    if text not in allowed:
        known = ", ".join(allowed)
        raise ValueError(f"Unknown {label} '{value}'. Known: {known}")
    return text


def _opt_float(raw: Any, label: str) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a number") from exc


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


@dataclass(frozen=True)
class Lot:
    lot_id: str
    sku: str
    band_id: str
    logger: str = ""
    trailer: str = ""
    pulp_c: float | None = None
    dwell_minutes: int | None = None
    min_c: float | None = None
    max_c: float | None = None

    def band(self) -> Band:
        base = get_band(self.band_id)
        min_c = base.min_c if self.min_c is None else self.min_c
        max_c = base.max_c if self.max_c is None else self.max_c
        if min_c >= max_c:
            raise ValueError(f"Lot '{self.lot_id}' min_c must be below max_c")
        return Band(
            id=base.id,
            name=base.name,
            min_c=min_c,
            max_c=max_c,
            setpoint_c=base.setpoint_c,
            freeze_c=base.freeze_c,
            freeze_is_reject=base.freeze_is_reject,
            use_mkt=base.use_mkt,
        )

    def validate(self) -> None:
        if not self.lot_id.strip():
            raise ValueError("Each lot needs a lot_id")
        if not self.sku.strip():
            raise ValueError(f"Lot '{self.lot_id}' needs a sku")
        _enum(self.band_id, BAND_IDS, "band")
        self.band()
        if self.pulp_c is not None and not -80.0 <= self.pulp_c <= 80.0:
            raise ValueError(f"Lot '{self.lot_id}' pulp_c is out of range")
        if self.dwell_minutes is not None and self.dwell_minutes < 0:
            raise ValueError(f"Lot '{self.lot_id}' dwell_minutes cannot be negative")


@dataclass(frozen=True)
class Sample:
    lot_id: str
    at: str
    temp_c: float
    probe: str = "product"

    def validate(self) -> None:
        if not self.lot_id.strip():
            raise ValueError("Each sample needs a lot_id")
        parse_hhmm(self.at)
        _enum(self.probe, PROBES, "probe")
        if not -80.0 <= self.temp_c <= 80.0:
            raise ValueError(f"Sample at {self.at} temp_c is out of range")


@dataclass(frozen=True)
class Desk:
    id: str
    preset: str
    name: str
    as_of: str
    default_band: str
    settle_minutes: int
    grace_minutes: int
    reject_minutes: int
    cumulative_cap: int
    max_gap_min: int
    product_probe_required: bool
    pulp_required: bool
    use_mkt: bool
    dwell_hold: int
    dwell_reject: int

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "preset": self.preset,
            "name": self.name,
            "as_of": self.as_of or None,
            "default_band": self.default_band,
            "settle_minutes": self.settle_minutes,
            "grace_minutes": self.grace_minutes,
            "reject_minutes": self.reject_minutes,
            "cumulative_cap": self.cumulative_cap,
            "max_gap_min": self.max_gap_min,
            "product_probe_required": self.product_probe_required,
            "pulp_required": self.pulp_required,
            "use_mkt": self.use_mkt,
            "dwell_hold": self.dwell_hold,
            "dwell_reject": self.dwell_reject,
        }


def _int_field(raw: dict[str, Any], key: str, fallback: int, label: str) -> int:
    if raw.get(key) is None or raw.get(key) == "":
        return fallback
    value = _opt_int(raw.get(key), label, minimum=0)
    assert value is not None
    return value


def desk_from_dict(raw: dict[str, Any]) -> Desk:
    if not isinstance(raw, dict):
        raise ValueError("desk must be an object")
    desk_id = str(raw.get("id") or "").strip()
    if not desk_id:
        raise ValueError("Desk needs an id")
    preset_key = str(raw.get("preset") or "").strip()
    policy: DeskPolicy | None = get_preset(preset_key) if preset_key else None
    if policy is None and not preset_key:
        raise ValueError("Desk needs a preset")

    def flag(key: str, fallback: bool) -> bool:
        if raw.get(key) is None:
            return fallback
        return bool(raw.get(key))

    default_band = str(raw.get("default_band") or (policy.default_band if policy else "")).strip()
    _enum(default_band, BAND_IDS, "band")

    assert policy is not None
    return Desk(
        id=desk_id,
        preset=preset_key or policy.id,
        name=str(raw.get("name") or policy.name).strip(),
        as_of=parse_date(str(raw.get("as_of") or "")),
        default_band=default_band,
        settle_minutes=_int_field(raw, "settle_minutes", policy.settle_minutes, "settle_minutes"),
        grace_minutes=_int_field(raw, "grace_minutes", policy.grace_minutes, "grace_minutes"),
        reject_minutes=_int_field(raw, "reject_minutes", policy.reject_minutes, "reject_minutes"),
        cumulative_cap=_int_field(raw, "cumulative_cap", policy.cumulative_cap, "cumulative_cap"),
        max_gap_min=_int_field(raw, "max_gap_min", policy.max_gap_min, "max_gap_min"),
        product_probe_required=flag("product_probe_required", policy.product_probe_required),
        pulp_required=flag("pulp_required", policy.pulp_required),
        use_mkt=flag("use_mkt", policy.use_mkt),
        dwell_hold=_int_field(raw, "dwell_hold", policy.dwell_hold, "dwell_hold"),
        dwell_reject=_int_field(raw, "dwell_reject", policy.dwell_reject, "dwell_reject"),
    )


@dataclass
class Ticket:
    desk: Desk
    lots: list[Lot]
    samples: list[Sample] = field(default_factory=list)

    def validate(self) -> None:
        if not self.lots:
            raise ValueError("Ticket has no lots")
        seen: set[str] = set()
        for lot in self.lots:
            lot.validate()
            if lot.lot_id in seen:
                raise ValueError(f"Duplicate lot_id '{lot.lot_id}'")
            seen.add(lot.lot_id)
        last_at: dict[tuple[str, str], int] = {}
        for sample in self.samples:
            sample.validate()
            minutes = parse_hhmm(sample.at)
            key = (sample.lot_id, sample.probe)
            prev = last_at.get(key)
            if prev is not None and minutes < prev:
                raise ValueError(
                    f"Samples on lot '{sample.lot_id}' {sample.probe} probe "
                    f"must stay in clock order ({sample.at} is before the previous sample)"
                )
            last_at[key] = minutes

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Ticket:
        if not isinstance(payload, dict):
            raise ValueError("Ticket must be an object")
        desk = desk_from_dict(payload.get("desk") or {})
        lots: list[Lot] = []
        for raw in payload.get("lots") or []:
            if not isinstance(raw, dict):
                raise ValueError("Each lot must be an object")
            band_id = str(raw.get("band") or desk.default_band).strip()
            lots.append(
                Lot(
                    lot_id=str(raw.get("lot_id") or "").strip(),
                    sku=str(raw.get("sku") or "").strip(),
                    band_id=band_id,
                    logger=str(raw.get("logger") or "").strip(),
                    trailer=str(raw.get("trailer") or "").strip(),
                    pulp_c=_opt_float(raw.get("pulp_c"), "pulp_c"),
                    dwell_minutes=_opt_int(raw.get("dwell_minutes"), "dwell_minutes"),
                    min_c=_opt_float(raw.get("min_c"), "min_c"),
                    max_c=_opt_float(raw.get("max_c"), "max_c"),
                )
            )
        samples: list[Sample] = []
        for raw in payload.get("samples") or []:
            if not isinstance(raw, dict):
                raise ValueError("Each sample must be an object")
            probe = str(raw.get("probe") or "product").strip() or "product"
            samples.append(
                Sample(
                    lot_id=str(raw.get("lot_id") or "").strip(),
                    at=str(raw.get("at") or "").strip(),
                    temp_c=float(raw["temp_c"]),
                    probe=_enum(probe, PROBES, "probe"),
                )
            )
        ticket = cls(desk=desk, lots=lots, samples=samples)
        ticket.validate()
        return ticket
