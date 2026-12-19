"""Typical inbound docks, commodity families, and OS&D stamps."""

from __future__ import annotations

from dataclasses import dataclass

FAMILIES = ("dry_grocery", "produce", "dairy", "meat", "frozen", "pharma", "parcel")
DISPOSITIONS = ("open", "posted", "claimed")
UOMS = ("each", "case")
STATUSES = (
    "match",
    "watch",
    "hold",
    "wait",
    "short",
    "over",
    "damage",
    "missing",
    "blind",
    "late",
    "posted",
    "claimed",
)
ACTIONS = (
    "receive",
    "chase",
    "wait_count",
    "wait_seal",
    "queue",
    "claim",
    "hold_over",
    "osd_damage",
    "quarantine",
    "escalate",
    "done",
)
STATUS_RANK = {
    "posted": -1,
    "claimed": -1,
    "match": 0,
    "watch": 1,
    "hold": 2,
    "wait": 3,
    "short": 4,
    "over": 5,
    "damage": 6,
    "missing": 7,
    "blind": 8,
    "late": 9,
}


@dataclass(frozen=True)
class Family:
    id: str
    name: str

    def as_dict(self) -> dict[str, object]:
        return {"id": self.id, "name": self.name}


FAMILIES_SPEC: dict[str, Family] = {
    "dry_grocery": Family("dry_grocery", "Dry grocery"),
    "produce": Family("produce", "Produce"),
    "dairy": Family("dairy", "Dairy"),
    "meat": Family("meat", "Meat / protein"),
    "frozen": Family("frozen", "Frozen"),
    "pharma": Family("pharma", "Pharma / GDP"),
    "parcel": Family("parcel", "Parcel / carton"),
}


@dataclass(frozen=True)
class Dock:
    id: str
    name: str
    slots: int
    receive_sla_min: int
    watch_min: int
    short_tol_pct: float
    over_tol_pct: float
    damage_tol_pct: float
    allow_blind: bool
    mode: str  # grocery | produce | crossdock | gdp | parcel

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "slots": self.slots,
            "receive_sla_min": self.receive_sla_min,
            "watch_min": self.watch_min,
            "short_tol_pct": self.short_tol_pct,
            "over_tol_pct": self.over_tol_pct,
            "damage_tol_pct": self.damage_tol_pct,
            "allow_blind": self.allow_blind,
            "mode": self.mode,
        }


PRESETS: dict[str, Dock] = {
    "grocery_dc": Dock(
        id="grocery_dc",
        name="Grocery DC receiving",
        slots=12,
        receive_sla_min=4 * 60,
        watch_min=45,
        short_tol_pct=0.0,
        over_tol_pct=0.0,
        damage_tol_pct=0.0,
        allow_blind=False,
        mode="grocery",
    ),
    "produce_dc": Dock(
        id="produce_dc",
        name="Produce receiving",
        slots=8,
        receive_sla_min=90,
        watch_min=20,
        short_tol_pct=3.0,
        over_tol_pct=2.0,
        damage_tol_pct=5.0,
        allow_blind=False,
        mode="produce",
    ),
    "crossdock": Dock(
        id="crossdock",
        name="Cross-dock inbound",
        slots=6,
        receive_sla_min=60,
        watch_min=15,
        short_tol_pct=0.0,
        over_tol_pct=0.0,
        damage_tol_pct=0.0,
        allow_blind=False,
        mode="crossdock",
    ),
    "pharma_dc": Dock(
        id="pharma_dc",
        name="GDP receiving",
        slots=4,
        receive_sla_min=30,
        watch_min=10,
        short_tol_pct=0.0,
        over_tol_pct=0.0,
        damage_tol_pct=0.0,
        allow_blind=False,
        mode="gdp",
    ),
    "parcel_hub": Dock(
        id="parcel_hub",
        name="Parcel inbound hub",
        slots=16,
        receive_sla_min=2 * 60,
        watch_min=20,
        short_tol_pct=1.0,
        over_tol_pct=1.0,
        damage_tol_pct=2.0,
        allow_blind=True,
        mode="parcel",
    ),
}


def get_preset(key: str) -> Dock:
    if key not in PRESETS:
        known = ", ".join(sorted(PRESETS))
        raise ValueError(f"Unknown AsnGap preset '{key}'. Known: {known}")
    return PRESETS[key]


def get_family(key: str) -> Family:
    if key not in FAMILIES_SPEC:
        known = ", ".join(FAMILIES)
        raise ValueError(f"Unknown family '{key}'. Known: {known}")
    return FAMILIES_SPEC[key]


def presets_payload() -> dict[str, object]:
    return {
        "docks": [PRESETS[key].as_dict() for key in sorted(PRESETS)],
        "families": [FAMILIES_SPEC[key].as_dict() for key in FAMILIES],
        "dispositions": list(DISPOSITIONS),
        "uoms": list(UOMS),
        "statuses": list(STATUSES),
        "actions": list(ACTIONS),
        "rule": (
            "Each line is ASN expected vs dock counted. Good units are counted minus "
            "damaged. A short or over inside the dock tolerance is MATCH and posts to "
            "stock. Beyond short tolerance is SHORT (claim). Beyond over is OVER "
            "(hold extra). Damage over the damage percent is DAMAGE. Expected with a "
            "zero count is MISSING. Counted with no ASN qty is BLIND and quarantines, "
            "even on a parcel hub. A missing count or a broken seal holds the line; "
            "inside the watch window is WATCH; past the receive SLA is LATE. FIFO "
            "pallet slots fill the dock; overflow waits. Vendor-watch halves the short "
            "tolerance. Case UOM multiplies by pack. This is a receiving desk, not a WMS."
        ),
    }
