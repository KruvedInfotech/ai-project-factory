"""Typical pick floors, commodity families, and short-pick stamps."""

from __future__ import annotations

from dataclasses import dataclass

FAMILIES = ("dry_grocery", "produce", "dairy", "meat", "frozen", "pharma", "parcel")
DISPOSITIONS = ("open", "filled", "dropped", "counted")
UOMS = ("each", "case")
REASONS = ("empty_face", "damaged", "wrong_lot", "system_vs_physical", "lot_expired")
CUSTOMER_CLASSES = ("standard", "priority", "sla")
STATUSES = (
    "clear",
    "fill",
    "sub",
    "wait",
    "split",
    "count",
    "drop",
    "escalate",
    "filled",
    "dropped",
    "counted",
)
ACTIONS = (
    "done",
    "replen_pick",
    "substitute",
    "wait_replen",
    "queue",
    "split_backorder",
    "freeze_count",
    "short_ship",
    "supervisor",
)
STATUS_RANK = {
    "filled": -1,
    "dropped": -1,
    "counted": -1,
    "clear": 0,
    "fill": 1,
    "sub": 2,
    "wait": 3,
    "split": 4,
    "count": 5,
    "drop": 6,
    "escalate": 7,
}
CLASS_RANK = {
    "standard": 0,
    "priority": 1,
    "sla": 2,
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
    "parcel": Family("parcel", "Parcel / each"),
}


@dataclass(frozen=True)
class Floor:
    id: str
    name: str
    replen_slots: int
    wait_min: int
    watch_min: int
    allow_sub: bool
    allow_split: bool
    count_on_empty: bool
    drop_ok: bool
    mode: str  # grocery | ecom | gdp | cold | threepl

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "replen_slots": self.replen_slots,
            "wait_min": self.wait_min,
            "watch_min": self.watch_min,
            "allow_sub": self.allow_sub,
            "allow_split": self.allow_split,
            "count_on_empty": self.count_on_empty,
            "drop_ok": self.drop_ok,
            "mode": self.mode,
        }


PRESETS: dict[str, Floor] = {
    "grocery_dc": Floor(
        id="grocery_dc",
        name="Grocery DC pick",
        replen_slots=4,
        wait_min=45,
        watch_min=20,
        allow_sub=False,
        allow_split=True,
        count_on_empty=True,
        drop_ok=True,
        mode="grocery",
    ),
    "ecom_fc": Floor(
        id="ecom_fc",
        name="E-commerce FC pick",
        replen_slots=8,
        wait_min=20,
        watch_min=15,
        allow_sub=True,
        allow_split=True,
        count_on_empty=True,
        drop_ok=True,
        mode="ecom",
    ),
    "pharma_dc": Floor(
        id="pharma_dc",
        name="GDP / pharma pick",
        replen_slots=2,
        wait_min=15,
        watch_min=10,
        allow_sub=False,
        allow_split=False,
        count_on_empty=True,
        drop_ok=False,
        mode="gdp",
    ),
    "cold_dc": Floor(
        id="cold_dc",
        name="Frozen / cold pick",
        replen_slots=3,
        wait_min=30,
        watch_min=15,
        allow_sub=False,
        allow_split=True,
        count_on_empty=True,
        drop_ok=True,
        mode="cold",
    ),
    "threepl": Floor(
        id="threepl",
        name="3PL mixed pick",
        replen_slots=6,
        wait_min=60,
        watch_min=25,
        allow_sub=True,
        allow_split=True,
        count_on_empty=False,
        drop_ok=True,
        mode="threepl",
    ),
}


def get_preset(key: str) -> Floor:
    if key not in PRESETS:
        known = ", ".join(sorted(PRESETS))
        raise ValueError(f"Unknown PickShort preset '{key}'. Known: {known}")
    return PRESETS[key]


def get_family(key: str) -> Family:
    if key not in FAMILIES_SPEC:
        known = ", ".join(FAMILIES)
        raise ValueError(f"Unknown family '{key}'. Known: {known}")
    return FAMILIES_SPEC[key]


def presets_payload() -> dict[str, object]:
    return {
        "floors": [PRESETS[key].as_dict() for key in sorted(PRESETS)],
        "families": [FAMILIES_SPEC[key].as_dict() for key in FAMILIES],
        "dispositions": list(DISPOSITIONS),
        "uoms": list(UOMS),
        "reasons": list(REASONS),
        "customer_classes": list(CUSTOMER_CLASSES),
        "statuses": list(STATUSES),
        "actions": list(ACTIONS),
        "rule": (
            "Each line is ordered vs picked. Short units are ordered minus picked, "
            "in eaches (case UOM multiplies by pack). A picker-empty face that still "
            "shows system on-hand freezes for cycle count, except on a 3PL that turns "
            "count-on-empty off. Wrong-lot and system-vs-physical always freeze. "
            "Reserve that covers the short is FILL (replen then finish). An inbound "
            "ETA inside the wait window, and outside the watch window before cutoff, "
            "is WAIT. Approved substitutes fill on floors that allow them. Partial "
            "picks split and backorder when the floor allows. Past cutoff, or no path "
            "left, DROPs a standard line; VIP, SLA, hot SKUs, and GDP floors escalate "
            "instead of dropping. FIFO replen walkers fill the desk; a line that does "
            "not fit waits and later lines do not jump it. This is a pick-exception "
            "desk, not a WMS."
        ),
    }
