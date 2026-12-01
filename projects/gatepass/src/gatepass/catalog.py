"""Typical DC gate profiles.

Windows, grace minutes, and door counts are planning figures for a regional
warehouse, not a particular YMS configuration.
"""

from __future__ import annotations

from dataclasses import dataclass


COMMODITIES = ("dry", "reefer", "haz")
MODES = ("live", "drop")


@dataclass(frozen=True)
class Resource:
    id: str
    commodity: str
    kind: str
    name: str = ""

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name or self.id,
            "commodity": self.commodity,
            "kind": self.kind,
        }


@dataclass(frozen=True)
class YardProfile:
    id: str
    name: str
    open: str
    close: str
    early_grace_min: int
    late_grace_min: int
    trucks_per_hour: int
    twic_required: bool
    docks: tuple[Resource, ...]
    yard_slots: tuple[Resource, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "open": self.open,
            "close": self.close,
            "early_grace_min": self.early_grace_min,
            "late_grace_min": self.late_grace_min,
            "trucks_per_hour": self.trucks_per_hour,
            "twic_required": self.twic_required,
            "dock_count": len(self.docks),
            "yard_count": len(self.yard_slots),
            "docks": [item.as_dict() for item in self.docks],
            "yard_slots": [item.as_dict() for item in self.yard_slots],
        }


def _doors(prefix: str, count: int, commodity: str, kind: str) -> tuple[Resource, ...]:
    return tuple(Resource(f"{prefix}{i}", commodity, kind) for i in range(1, count + 1))


PRESETS: dict[str, YardProfile] = {
    "dry_dc": YardProfile(
        id="dry_dc",
        name="Regional dry DC",
        open="06:00",
        close="18:00",
        early_grace_min=30,
        late_grace_min=15,
        trucks_per_hour=12,
        twic_required=False,
        docks=_doors("D", 6, "dry", "live"),
        yard_slots=_doors("Y", 20, "dry", "drop"),
    ),
    "cold_dc": YardProfile(
        id="cold_dc",
        name="Cold storage DC",
        open="05:00",
        close="21:00",
        early_grace_min=20,
        late_grace_min=10,
        trucks_per_hour=8,
        twic_required=False,
        docks=_doors("R", 4, "reefer", "live") + _doors("D", 2, "dry", "live"),
        yard_slots=_doors("P", 8, "reefer", "drop") + _doors("Y", 4, "dry", "drop"),
    ),
    "haz_terminal": YardProfile(
        id="haz_terminal",
        name="Hazmat terminal",
        open="07:00",
        close="17:00",
        early_grace_min=15,
        late_grace_min=10,
        trucks_per_hour=6,
        twic_required=True,
        docks=_doors("H", 2, "haz", "live") + _doors("D", 4, "dry", "live"),
        yard_slots=_doors("HY", 2, "haz", "drop") + _doors("Y", 10, "dry", "drop"),
    ),
    "cross_dock": YardProfile(
        id="cross_dock",
        name="High-flow cross-dock",
        open="04:00",
        close="14:00",
        early_grace_min=15,
        late_grace_min=10,
        trucks_per_hour=20,
        twic_required=False,
        docks=_doors("X", 12, "dry", "live"),
        yard_slots=_doors("Y", 8, "dry", "drop"),
    ),
}


def get_preset(key: str) -> YardProfile:
    if key not in PRESETS:
        known = ", ".join(sorted(PRESETS))
        raise ValueError(f"Unknown yard preset '{key}'. Known: {known}")
    return PRESETS[key]


def parse_hhmm(value: str, field: str = "time") -> int:
    text = str(value).strip()
    parts = text.split(":")
    if len(parts) != 2:
        raise ValueError(f"{field} '{text}' must be HH:MM")
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError as exc:
        raise ValueError(f"{field} '{text}' must be HH:MM") from exc
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"{field} '{text}' is out of range")
    return hour * 60 + minute


def format_hhmm(minutes: int) -> str:
    minutes = int(minutes)
    if minutes < 0:
        raise ValueError("minutes cannot be negative")
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def service_minutes(trucks_per_hour: int) -> int:
    if trucks_per_hour < 1:
        raise ValueError("trucks_per_hour must be at least 1")
    return max(1, 60 // trucks_per_hour)


def parse_resource(raw: dict, kind_default: str | None = None) -> Resource:
    ident = str(raw.get("id", "")).strip()
    if not ident:
        raise ValueError("Each dock or yard slot needs an id")
    commodity = str(raw.get("commodity", "dry")).strip().lower()
    if commodity not in COMMODITIES:
        raise ValueError(f"Resource '{ident}' commodity must be dry, reefer, or haz")
    kind = str(raw.get("kind", kind_default or "")).strip().lower()
    if kind not in MODES:
        raise ValueError(f"Resource '{ident}' kind must be live or drop")
    return Resource(
        id=ident,
        commodity=commodity,
        kind=kind,
        name=str(raw.get("name", "")).strip(),
    )


def presets_payload() -> dict[str, object]:
    return {
        "yards": [PRESETS[key].as_dict() for key in sorted(PRESETS)],
        "commodities": list(COMMODITIES),
        "modes": list(MODES),
        "rule": (
            "Match the appointment, then papers, then the clock. "
            "Live loads take a matching dock; drops take a matching yard slot. "
            "Reefer and haz never sit on a dry door. "
            "The gate checks in at most trucks_per_hour in each hour of clerk time."
        ),
    }
