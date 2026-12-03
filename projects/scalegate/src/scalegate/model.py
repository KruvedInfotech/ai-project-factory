"""Scale-ticket input types."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .catalog import StationProfile, get_preset


def _as_float(raw: Any, field: str) -> float:
    try:
        return float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a number") from exc


def _as_int(raw: Any, field: str) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an integer") from exc
    if value != float(raw):
        raise ValueError(f"{field} must be an integer")
    return value


@dataclass(frozen=True)
class Station:
    id: str
    name: str
    accept_under_pct: float
    accept_over_pct: float
    hold_under_pct: float
    hold_over_pct: float
    mav_under_pct: float
    default_tare_kg: float
    default_glaze_pct: float
    lot_average_must_meet_label: bool
    weighs_per_hour: int
    preset: str = ""

    def validate(self) -> None:
        if not self.id.strip():
            raise ValueError("Station needs an id")
        if self.accept_under_pct < 0 or self.accept_over_pct < 0:
            raise ValueError("Accept bands cannot be negative")
        if self.hold_under_pct < 0 or self.hold_over_pct < 0:
            raise ValueError("Hold bands cannot be negative")
        if self.mav_under_pct < 0:
            raise ValueError("MAV cannot be negative")
        if self.hold_under_pct < self.accept_under_pct:
            raise ValueError("hold_under_pct must be at least accept_under_pct")
        if self.hold_over_pct < self.accept_over_pct:
            raise ValueError("hold_over_pct must be at least accept_over_pct")
        if self.default_tare_kg < 0:
            raise ValueError("default_tare_kg cannot be negative")
        if not 0 <= self.default_glaze_pct < 100:
            raise ValueError("default_glaze_pct must be in [0, 100)")
        if self.weighs_per_hour < 1:
            raise ValueError("weighs_per_hour must be at least 1")

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "preset": self.preset,
            "accept_under_pct": self.accept_under_pct,
            "accept_over_pct": self.accept_over_pct,
            "hold_under_pct": self.hold_under_pct,
            "hold_over_pct": self.hold_over_pct,
            "mav_under_pct": self.mav_under_pct,
            "default_tare_kg": self.default_tare_kg,
            "default_glaze_pct": self.default_glaze_pct,
            "lot_average_must_meet_label": self.lot_average_must_meet_label,
            "weighs_per_hour": self.weighs_per_hour,
        }


@dataclass(frozen=True)
class Sku:
    sku: str
    name: str
    expected_cases: int
    labeled_net_kg: float
    nominal_net_kg: float
    tare_kg: float
    glaze_pct: float

    def validate(self) -> None:
        if not self.sku.strip():
            raise ValueError("Each SKU needs an id")
        if self.expected_cases < 1:
            raise ValueError(f"SKU '{self.sku}' expected_cases must be at least 1")
        if self.labeled_net_kg <= 0:
            raise ValueError(f"SKU '{self.sku}' labeled_net_kg must be positive")
        if self.nominal_net_kg <= 0:
            raise ValueError(f"SKU '{self.sku}' nominal_net_kg must be positive")
        if self.tare_kg < 0:
            raise ValueError(f"SKU '{self.sku}' tare_kg cannot be negative")
        if not 0 <= self.glaze_pct < 100:
            raise ValueError(f"SKU '{self.sku}' glaze_pct must be in [0, 100)")


@dataclass(frozen=True)
class Weighing:
    sku: str
    case_id: str
    gross_kg: float
    tare_kg: float | None = None
    glaze_pct: float | None = None

    def validate(self) -> None:
        if not self.sku.strip():
            raise ValueError("Each weighing needs a sku")
        if not self.case_id.strip():
            raise ValueError("Each weighing needs a case_id")
        if self.gross_kg <= 0:
            raise ValueError(f"Case '{self.case_id}' gross_kg must be positive")
        if self.tare_kg is not None and self.tare_kg < 0:
            raise ValueError(f"Case '{self.case_id}' tare_kg cannot be negative")
        if self.glaze_pct is not None and not 0 <= self.glaze_pct < 100:
            raise ValueError(f"Case '{self.case_id}' glaze_pct must be in [0, 100)")


@dataclass
class Ticket:
    station: Station
    skus: list[Sku]
    weighings: list[Weighing] = field(default_factory=list)

    def sku_map(self) -> dict[str, Sku]:
        return {item.sku: item for item in self.skus}

    def validate(self) -> None:
        self.station.validate()
        if not self.skus:
            raise ValueError("Ticket has no SKUs")
        seen_sku: set[str] = set()
        for sku in self.skus:
            sku.validate()
            if sku.sku in seen_sku:
                raise ValueError(f"Duplicate sku '{sku.sku}'")
            seen_sku.add(sku.sku)
        if not self.weighings:
            raise ValueError("Ticket has no weighings")
        seen_case: set[str] = set()
        for weighing in self.weighings:
            weighing.validate()
            if weighing.case_id in seen_case:
                raise ValueError(f"Duplicate case_id '{weighing.case_id}'")
            seen_case.add(weighing.case_id)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Ticket:
        raw_station = payload.get("station")
        if not isinstance(raw_station, dict):
            raise ValueError("Payload needs a station object")
        profile = _profile(raw_station)
        station = Station(
            id=str(raw_station.get("id") or profile.id).strip(),
            name=str(raw_station.get("name") or profile.name).strip(),
            accept_under_pct=_as_float(
                raw_station.get("accept_under_pct", profile.accept_under_pct),
                "accept_under_pct",
            ),
            accept_over_pct=_as_float(
                raw_station.get("accept_over_pct", profile.accept_over_pct),
                "accept_over_pct",
            ),
            hold_under_pct=_as_float(
                raw_station.get("hold_under_pct", profile.hold_under_pct),
                "hold_under_pct",
            ),
            hold_over_pct=_as_float(
                raw_station.get("hold_over_pct", profile.hold_over_pct),
                "hold_over_pct",
            ),
            mav_under_pct=_as_float(
                raw_station.get("mav_under_pct", profile.mav_under_pct),
                "mav_under_pct",
            ),
            default_tare_kg=_as_float(
                raw_station.get("default_tare_kg", profile.default_tare_kg),
                "default_tare_kg",
            ),
            default_glaze_pct=_as_float(
                raw_station.get("default_glaze_pct", profile.default_glaze_pct),
                "default_glaze_pct",
            ),
            lot_average_must_meet_label=bool(
                raw_station.get(
                    "lot_average_must_meet_label",
                    profile.lot_average_must_meet_label,
                )
            ),
            weighs_per_hour=_as_int(
                raw_station.get("weighs_per_hour", profile.weighs_per_hour),
                "weighs_per_hour",
            ),
            preset=str(raw_station.get("preset") or profile.id),
        )
        skus = [_sku(item, station) for item in payload.get("skus") or []]
        weighings = [_weighing(item) for item in payload.get("weighings") or []]
        ticket = cls(station=station, skus=skus, weighings=weighings)
        ticket.validate()
        return ticket


def _profile(raw_station: dict[str, Any]) -> StationProfile:
    if raw_station.get("preset"):
        return get_preset(str(raw_station["preset"]))
    return StationProfile(
        id="custom",
        name=str(raw_station.get("name") or "Custom station"),
        accept_under_pct=_as_float(raw_station.get("accept_under_pct", 1.5), "accept_under_pct"),
        accept_over_pct=_as_float(raw_station.get("accept_over_pct", 3.0), "accept_over_pct"),
        hold_under_pct=_as_float(raw_station.get("hold_under_pct", 3.0), "hold_under_pct"),
        hold_over_pct=_as_float(raw_station.get("hold_over_pct", 6.0), "hold_over_pct"),
        mav_under_pct=_as_float(raw_station.get("mav_under_pct", 2.0), "mav_under_pct"),
        default_tare_kg=_as_float(raw_station.get("default_tare_kg", 0.0), "default_tare_kg"),
        default_glaze_pct=_as_float(raw_station.get("default_glaze_pct", 0.0), "default_glaze_pct"),
        lot_average_must_meet_label=bool(raw_station.get("lot_average_must_meet_label", True)),
        weighs_per_hour=_as_int(raw_station.get("weighs_per_hour", 30), "weighs_per_hour"),
    )


def _sku(raw: dict[str, Any], station: Station) -> Sku:
    sku = str(raw.get("sku", "")).strip()
    labeled = _as_float(raw.get("labeled_net_kg", raw.get("nominal_net_kg", 0)), "labeled_net_kg")
    nominal = _as_float(raw.get("nominal_net_kg", labeled), "nominal_net_kg")
    return Sku(
        sku=sku,
        name=str(raw.get("name") or sku).strip(),
        expected_cases=_as_int(raw.get("expected_cases", 1), "expected_cases"),
        labeled_net_kg=labeled,
        nominal_net_kg=nominal,
        tare_kg=_as_float(raw.get("tare_kg", station.default_tare_kg), "tare_kg"),
        glaze_pct=_as_float(raw.get("glaze_pct", station.default_glaze_pct), "glaze_pct"),
    )


def _weighing(raw: dict[str, Any]) -> Weighing:
    tare = raw.get("tare_kg", None)
    glaze = raw.get("glaze_pct", None)
    return Weighing(
        sku=str(raw.get("sku", "")).strip(),
        case_id=str(raw.get("case_id", "")).strip(),
        gross_kg=_as_float(raw.get("gross_kg", 0), "gross_kg"),
        tare_kg=None if tare is None else _as_float(tare, "tare_kg"),
        glaze_pct=None if glaze is None else _as_float(glaze, "glaze_pct"),
    )
