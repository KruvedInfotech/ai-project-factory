"""Ticket input types for the void-fill / dunnage desk."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .catalog import (
    CUSTOMER_CLASSES,
    DESTINATIONS,
    DISPOSITIONS,
    FAMILIES,
    GAP_AXES,
    MATERIALS,
    MOISTURE,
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
    default_fill: str
    skip_void: float
    max_void: float
    cover: float
    fill_stations: int
    food_grade: bool
    allow_foam: bool
    min_bag_gap_mm: int
    max_bag_gap_mm: int
    mode: str
    hot_skus: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "preset": self.preset,
            "name": self.name,
            "as_of": _fmt(self.as_of),
            "default_fill": self.default_fill,
            "skip_void": self.skip_void,
            "max_void": self.max_void,
            "cover": self.cover,
            "fill_stations": self.fill_stations,
            "food_grade": self.food_grade,
            "allow_foam": self.allow_foam,
            "min_bag_gap_mm": self.min_bag_gap_mm,
            "max_bag_gap_mm": self.max_bag_gap_mm,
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
    stations = _opt_int(raw.get("fill_stations"), "fill_stations", minimum=1)
    skip = _opt_float(raw.get("skip_void"), "skip_void")
    max_void = _opt_float(raw.get("max_void"), "max_void")
    cover = _opt_float(raw.get("cover"), "cover")
    min_bag = _opt_int(raw.get("min_bag_gap_mm"), "min_bag_gap_mm", minimum=1)
    max_bag = _opt_int(raw.get("max_bag_gap_mm"), "max_bag_gap_mm", minimum=1)
    mode = str(raw.get("mode") or lane.mode).strip().lower()
    if mode not in ("parcel", "grocery", "export", "trailer", "ocean"):
        raise ValueError("mode must be parcel, grocery, export, trailer, or ocean")
    default_fill = str(raw.get("default_fill") or lane.default_fill).strip().lower()
    if default_fill not in MATERIALS or default_fill == "auto":
        raise ValueError("default_fill must be a real fill material")
    if skip is not None and skip > 0.5:
        raise ValueError("skip_void must be at most 0.5")
    if max_void is not None and not (0 < max_void <= 1):
        raise ValueError("max_void must be between 0 and 1")
    if cover is not None and not (0 < cover <= 1):
        raise ValueError("cover must be between 0 and 1")
    return Desk(
        id=desk_id,
        preset=preset_key,
        name=str(raw.get("name") or lane.name).strip(),
        as_of=as_of,
        default_fill=default_fill,
        skip_void=lane.skip_void if skip is None else skip,
        max_void=lane.max_void if max_void is None else max_void,
        cover=lane.cover if cover is None else cover,
        fill_stations=lane.fill_stations if stations is None else stations,
        food_grade=_override_bool(raw, "food_grade", lane.food_grade),
        allow_foam=_override_bool(raw, "allow_foam", lane.allow_foam),
        min_bag_gap_mm=lane.min_bag_gap_mm if min_bag is None else min_bag,
        max_bag_gap_mm=lane.max_bag_gap_mm if max_bag is None else max_bag,
        mode=mode,
        hot_skus=parse_tags(raw.get("hot_skus"), "hot_skus"),
    )


@dataclass(frozen=True)
class Gap:
    axis: str
    width_mm: int
    length_mm: int
    height_mm: int

    @property
    def volume_mm3(self) -> int:
        return self.width_mm * self.length_mm * self.height_mm

    def as_dict(self) -> dict[str, object]:
        return {
            "axis": self.axis,
            "width_mm": self.width_mm,
            "length_mm": self.length_mm,
            "height_mm": self.height_mm,
            "volume_mm3": self.volume_mm3,
        }


def _gap_from_dict(raw: Any) -> Gap:
    if not isinstance(raw, dict):
        raise ValueError("Each gap must be an object")
    width = _opt_int(raw.get("width_mm"), "width_mm")
    length = _opt_int(raw.get("length_mm"), "length_mm", minimum=1)
    height = _opt_int(raw.get("height_mm"), "height_mm", minimum=1)
    if width is None:
        raise ValueError("Each gap needs width_mm")
    if length is None:
        raise ValueError("Each gap needs length_mm")
    if height is None:
        raise ValueError("Each gap needs height_mm")
    return Gap(
        axis=_enum(str(raw.get("axis") or ""), GAP_AXES, "axis"),
        width_mm=width,
        length_mm=length,
        height_mm=height,
    )


@dataclass(frozen=True)
class Job:
    job_id: str
    sku: str
    family: str
    customer: str
    customer_class: str
    dest: str
    box_l_mm: int
    box_w_mm: int
    box_h_mm: int
    cargo_l_mm: int
    cargo_w_mm: int
    cargo_h_mm: int
    weight_kg: float
    material: str
    fill_units: int | None
    moisture: str
    ispm15: bool
    hazmat: bool
    stations: int
    arrived_at: datetime
    disposition: str
    hot_sku: bool = False
    closed_at: datetime | None = None
    gaps: tuple[Gap, ...] = ()

    def family_spec(self) -> Family:
        return get_family(self.family)

    def validate(self, desk: Desk) -> None:
        if not self.job_id.strip():
            raise ValueError("Each job needs a job_id")
        if not self.sku.strip():
            raise ValueError(f"Job '{self.job_id}' needs a sku")
        if not self.customer.strip():
            raise ValueError(f"Job '{self.job_id}' needs a customer")
        _enum(self.family, FAMILIES, "family")
        _enum(self.disposition, DISPOSITIONS, "disposition")
        _enum(self.dest, DESTINATIONS, "dest")
        _enum(self.customer_class, CUSTOMER_CLASSES, "customer_class")
        _enum(self.material, MATERIALS, "material")
        _enum(self.moisture, MOISTURE, "moisture")
        if min(self.box_l_mm, self.box_w_mm, self.box_h_mm) < 1:
            raise ValueError(f"Job '{self.job_id}' box dimensions must be at least 1")
        if min(self.cargo_l_mm, self.cargo_w_mm, self.cargo_h_mm) < 1:
            raise ValueError(f"Job '{self.job_id}' cargo dimensions must be at least 1")
        if self.cargo_l_mm > self.box_l_mm or self.cargo_w_mm > self.box_w_mm or self.cargo_h_mm > self.box_h_mm:
            raise ValueError(f"Job '{self.job_id}' cargo cannot exceed the box")
        if self.weight_kg <= 0:
            raise ValueError(f"Job '{self.job_id}' weight_kg must be positive")
        if self.fill_units is not None and self.fill_units < 0:
            raise ValueError(f"Job '{self.job_id}' fill_units cannot be negative")
        if self.stations < 1:
            raise ValueError(f"Job '{self.job_id}' stations must be at least 1")
        if self.arrived_at > desk.as_of:
            raise ValueError(f"Job '{self.job_id}' arrived_at cannot be after as_of")
        if self.disposition == "open" and self.closed_at is not None:
            raise ValueError(f"Job '{self.job_id}' is still open and cannot have closed_at")
        if self.disposition != "open" and self.closed_at is None:
            raise ValueError(f"Job '{self.job_id}' is {self.disposition} and needs closed_at")
        if self.closed_at is not None and self.closed_at < self.arrived_at:
            raise ValueError(f"Job '{self.job_id}' closed_at cannot be before arrived_at")
        for gap in self.gaps:
            if gap.width_mm < 0:
                raise ValueError(f"Job '{self.job_id}' gap width cannot be negative")

    def as_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "job_id": self.job_id,
            "sku": self.sku,
            "family": self.family,
            "customer": self.customer,
            "customer_class": self.customer_class,
            "dest": self.dest,
            "box_l_mm": self.box_l_mm,
            "box_w_mm": self.box_w_mm,
            "box_h_mm": self.box_h_mm,
            "cargo_l_mm": self.cargo_l_mm,
            "cargo_w_mm": self.cargo_w_mm,
            "cargo_h_mm": self.cargo_h_mm,
            "weight_kg": self.weight_kg,
            "material": self.material,
            "fill_units": self.fill_units,
            "moisture": self.moisture,
            "ispm15": self.ispm15,
            "hazmat": self.hazmat,
            "stations": self.stations,
            "arrived_at": _fmt(self.arrived_at),
            "disposition": self.disposition,
            "hot_sku": self.hot_sku,
            "closed_at": None if self.closed_at is None else _fmt(self.closed_at),
        }
        if self.gaps:
            payload["gaps"] = [gap.as_dict() for gap in self.gaps]
        return payload


def _job_from_dict(raw: dict[str, Any]) -> Job:
    if not isinstance(raw, dict):
        raise ValueError("Each job must be an object")
    box_l = _opt_int(raw.get("box_l_mm"), "box_l_mm", minimum=1)
    box_w = _opt_int(raw.get("box_w_mm"), "box_w_mm", minimum=1)
    box_h = _opt_int(raw.get("box_h_mm"), "box_h_mm", minimum=1)
    cargo_l = _opt_int(raw.get("cargo_l_mm"), "cargo_l_mm", minimum=1)
    cargo_w = _opt_int(raw.get("cargo_w_mm"), "cargo_w_mm", minimum=1)
    cargo_h = _opt_int(raw.get("cargo_h_mm"), "cargo_h_mm", minimum=1)
    weight = _opt_float(raw.get("weight_kg"), "weight_kg", minimum=0)
    fill_units = _opt_int(raw.get("fill_units"), "fill_units")
    stations = _opt_int(raw.get("stations"), "stations", minimum=1)
    if box_l is None or box_w is None or box_h is None:
        raise ValueError("Each job needs box_l_mm, box_w_mm, and box_h_mm")
    if cargo_l is None or cargo_w is None or cargo_h is None:
        raise ValueError("Each job needs cargo_l_mm, cargo_w_mm, and cargo_h_mm")
    if weight is None:
        raise ValueError("Each job needs weight_kg")
    raw_gaps = raw.get("gaps") or ()
    if raw_gaps and not isinstance(raw_gaps, (list, tuple)):
        raise ValueError("gaps must be a list")
    return Job(
        job_id=str(raw.get("job_id") or "").strip(),
        sku=str(raw.get("sku") or "").strip(),
        family=_enum(str(raw.get("family") or ""), FAMILIES, "family"),
        customer=str(raw.get("customer") or "").strip(),
        customer_class=_enum(
            str(raw.get("customer_class") or "standard"), CUSTOMER_CLASSES, "customer_class"
        ),
        dest=_enum(str(raw.get("dest") or "dc"), DESTINATIONS, "dest"),
        box_l_mm=box_l,
        box_w_mm=box_w,
        box_h_mm=box_h,
        cargo_l_mm=cargo_l,
        cargo_w_mm=cargo_w,
        cargo_h_mm=cargo_h,
        weight_kg=weight,
        material=_enum(str(raw.get("material") or "auto"), MATERIALS, "material"),
        fill_units=fill_units,
        moisture=_enum(str(raw.get("moisture") or "dry"), MOISTURE, "moisture"),
        ispm15=_bool(raw.get("ispm15"), "ispm15"),
        hazmat=_bool(raw.get("hazmat"), "hazmat"),
        stations=1 if stations is None else stations,
        arrived_at=parse_datetime(str(raw.get("arrived_at") or ""), "arrived_at"),
        disposition=_enum(str(raw.get("disposition") or "open"), DISPOSITIONS, "disposition"),
        hot_sku=_bool(raw.get("hot_sku"), "hot_sku"),
        closed_at=parse_optional_datetime(raw.get("closed_at"), "closed_at"),
        gaps=tuple(_gap_from_dict(item) for item in raw_gaps),
    )


@dataclass
class Ticket:
    desk: Desk
    jobs: list[Job] = field(default_factory=list)

    def validate(self) -> None:
        if not self.jobs:
            raise ValueError("Ticket has no jobs")
        if self.desk.fill_stations < 1:
            raise ValueError("Desk fill_stations must be at least 1")
        if self.desk.min_bag_gap_mm > self.desk.max_bag_gap_mm:
            raise ValueError("Desk min_bag_gap_mm cannot exceed max_bag_gap_mm")
        seen: set[str] = set()
        for job in self.jobs:
            job.validate(self.desk)
            if job.job_id in seen:
                raise ValueError(f"Duplicate job_id '{job.job_id}'")
            seen.add(job.job_id)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Ticket:
        if not isinstance(payload, dict):
            raise ValueError("Ticket must be an object")
        desk = desk_from_dict(payload.get("desk") or {})
        raw_jobs = payload.get("jobs")
        if raw_jobs is None:
            raw_jobs = payload.get("loads") or payload.get("cartons") or []
        jobs = [_job_from_dict(raw) for raw in raw_jobs]
        ticket = cls(desk=desk, jobs=jobs)
        ticket.validate()
        return ticket
