"""Gate book input types."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .catalog import (
    COMMODITIES,
    MODES,
    Resource,
    YardProfile,
    get_preset,
    parse_hhmm,
    parse_resource,
)


@dataclass(frozen=True)
class Yard:
    id: str
    name: str
    open_min: int
    close_min: int
    early_grace_min: int
    late_grace_min: int
    trucks_per_hour: int
    twic_required: bool
    preset: str = ""

    def validate(self) -> None:
        if not self.id.strip():
            raise ValueError("Yard needs an id")
        if self.close_min <= self.open_min:
            raise ValueError("Yard close must be after open")
        if self.early_grace_min < 0 or self.late_grace_min < 0:
            raise ValueError("Grace minutes cannot be negative")
        if self.trucks_per_hour < 1:
            raise ValueError("trucks_per_hour must be at least 1")

    def as_dict(self) -> dict[str, object]:
        from .catalog import format_hhmm

        return {
            "id": self.id,
            "name": self.name,
            "preset": self.preset,
            "open": format_hhmm(self.open_min),
            "close": format_hhmm(self.close_min),
            "open_min": self.open_min,
            "close_min": self.close_min,
            "early_grace_min": self.early_grace_min,
            "late_grace_min": self.late_grace_min,
            "trucks_per_hour": self.trucks_per_hour,
            "twic_required": self.twic_required,
        }


@dataclass(frozen=True)
class Appointment:
    id: str
    carrier: str
    scac: str
    expected_min: int
    mode: str
    commodity: str
    duration_min: int
    expected_seal: str = ""
    requires_bol: bool = True

    def validate(self) -> None:
        if not self.id.strip():
            raise ValueError("Each appointment needs an id")
        if not self.carrier.strip() or not self.scac.strip():
            raise ValueError(f"Appointment '{self.id}' needs a carrier and SCAC")
        if self.mode not in MODES:
            raise ValueError(f"Appointment '{self.id}' mode must be live or drop")
        if self.commodity not in COMMODITIES:
            raise ValueError(f"Appointment '{self.id}' commodity must be dry, reefer, or haz")
        if self.duration_min < 1:
            raise ValueError(f"Appointment '{self.id}' duration_min must be at least 1")
        if self.expected_min < 0:
            raise ValueError(f"Appointment '{self.id}' expected time is invalid")


@dataclass(frozen=True)
class Arrival:
    trailer: str
    appointment_id: str
    carrier: str
    scac: str
    arrive_min: int
    seal: str = ""
    bol: bool = True
    twic: bool = False

    def validate(self) -> None:
        if not self.trailer.strip():
            raise ValueError("Each arrival needs a trailer id")
        if not self.appointment_id.strip():
            raise ValueError(f"Trailer '{self.trailer}' needs an appointment_id")
        if self.arrive_min < 0:
            raise ValueError(f"Trailer '{self.trailer}' arrive time is invalid")


@dataclass
class Book:
    yard: Yard
    docks: list[Resource]
    yard_slots: list[Resource]
    appointments: list[Appointment]
    arrivals: list[Arrival] = field(default_factory=list)

    def resources(self) -> list[Resource]:
        return [*self.docks, *self.yard_slots]

    def appointment_map(self) -> dict[str, Appointment]:
        return {item.id: item for item in self.appointments}

    def validate(self) -> None:
        self.yard.validate()
        if not self.docks and not self.yard_slots:
            raise ValueError("Yard has no docks or yard slots")
        seen_res: set[str] = set()
        for resource in self.resources():
            if resource.id in seen_res:
                raise ValueError(f"Duplicate resource id '{resource.id}'")
            seen_res.add(resource.id)
        if not self.appointments:
            raise ValueError("Book has no appointments")
        seen_appt: set[str] = set()
        for appointment in self.appointments:
            appointment.validate()
            if appointment.id in seen_appt:
                raise ValueError(f"Duplicate appointment id '{appointment.id}'")
            seen_appt.add(appointment.id)
        if not self.arrivals:
            raise ValueError("Book has no arrivals")
        seen_trl: set[str] = set()
        for arrival in self.arrivals:
            arrival.validate()
            if arrival.trailer in seen_trl:
                raise ValueError(f"Duplicate trailer '{arrival.trailer}'")
            seen_trl.add(arrival.trailer)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Book:
        raw_yard = payload.get("yard")
        if not isinstance(raw_yard, dict):
            raise ValueError("Payload needs a yard object")
        profile = _profile(raw_yard)
        yard = Yard(
            id=str(raw_yard.get("id") or profile.id).strip(),
            name=str(raw_yard.get("name") or profile.name).strip(),
            open_min=parse_hhmm(raw_yard["open"] if "open" in raw_yard else profile.open, "open"),
            close_min=parse_hhmm(raw_yard["close"] if "close" in raw_yard else profile.close, "close"),
            early_grace_min=int(raw_yard.get("early_grace_min", profile.early_grace_min)),
            late_grace_min=int(raw_yard.get("late_grace_min", profile.late_grace_min)),
            trucks_per_hour=int(raw_yard.get("trucks_per_hour", profile.trucks_per_hour)),
            twic_required=bool(raw_yard.get("twic_required", profile.twic_required)),
            preset=str(raw_yard.get("preset") or profile.id),
        )
        if "docks" in payload:
            docks = [parse_resource(item, "live") for item in payload.get("docks") or []]
        else:
            docks = list(profile.docks)
        if "yard_slots" in payload:
            yard_slots = [parse_resource(item, "drop") for item in payload.get("yard_slots") or []]
        else:
            yard_slots = list(profile.yard_slots)
        appointments = [_appointment(item) for item in payload.get("appointments") or []]
        arrivals = [_arrival(item) for item in payload.get("arrivals") or []]
        book = cls(
            yard=yard,
            docks=docks,
            yard_slots=yard_slots,
            appointments=appointments,
            arrivals=arrivals,
        )
        book.validate()
        return book


def _profile(raw_yard: dict[str, Any]) -> YardProfile:
    if raw_yard.get("preset"):
        return get_preset(str(raw_yard["preset"]))
    return YardProfile(
        id="custom",
        name=str(raw_yard.get("name") or "Custom yard"),
        open=str(raw_yard.get("open", "06:00")),
        close=str(raw_yard.get("close", "18:00")),
        early_grace_min=int(raw_yard.get("early_grace_min", 30)),
        late_grace_min=int(raw_yard.get("late_grace_min", 15)),
        trucks_per_hour=int(raw_yard.get("trucks_per_hour", 12)),
        twic_required=bool(raw_yard.get("twic_required", False)),
        docks=(),
        yard_slots=(),
    )


def _appointment(raw: dict[str, Any]) -> Appointment:
    return Appointment(
        id=str(raw.get("id", "")).strip(),
        carrier=str(raw.get("carrier", "")).strip(),
        scac=str(raw.get("scac", "")).strip().upper(),
        expected_min=parse_hhmm(raw["expected"], "expected"),
        mode=str(raw.get("mode", "live")).strip().lower(),
        commodity=str(raw.get("commodity", "dry")).strip().lower(),
        duration_min=int(raw.get("duration_min", 60)),
        expected_seal=str(raw.get("expected_seal", "")).strip(),
        requires_bol=bool(raw.get("requires_bol", True)),
    )


def _arrival(raw: dict[str, Any]) -> Arrival:
    return Arrival(
        trailer=str(raw.get("trailer", "")).strip(),
        appointment_id=str(raw.get("appointment_id", "")).strip(),
        carrier=str(raw.get("carrier", "")).strip(),
        scac=str(raw.get("scac", "")).strip().upper(),
        arrive_min=parse_hhmm(raw["arrive"], "arrive"),
        seal=str(raw.get("seal", "")).strip(),
        bol=bool(raw.get("bol", True)),
        twic=bool(raw.get("twic", False)),
    )
