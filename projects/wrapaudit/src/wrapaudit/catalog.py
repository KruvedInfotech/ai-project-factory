"""Typical wrap lanes, load families, and stretch-wrap stamps."""

from __future__ import annotations

from dataclasses import dataclass

FAMILIES = ("cases", "bottles", "bags", "mixed", "display")
DISPOSITIONS = ("open", "wrapped", "rejected", "held")
METHODS = ("machine", "hand")
DESTINATIONS = ("store", "dc", "export", "yard", "cold")
CUSTOMER_CLASSES = ("standard", "priority", "sla")
STATUSES = (
    "pass",
    "hold",
    "rewrap",
    "wait",
    "reject",
    "escalate",
    "wrapped",
    "rejected",
    "held",
)
ACTIONS = (
    "ship",
    "rewrap",
    "add_sheet",
    "add_boards",
    "send_machine",
    "unwind",
    "queue",
    "quarantine",
    "supervisor",
    "done",
)
STATUS_RANK = {
    "wrapped": -1,
    "rejected": -1,
    "held": -1,
    "pass": 0,
    "hold": 1,
    "rewrap": 2,
    "wait": 3,
    "reject": 4,
    "escalate": 5,
}
CLASS_RANK = {
    "standard": 0,
    "priority": 1,
    "sla": 2,
}
DEST_RANK = {
    "store": 0,
    "dc": 1,
    "cold": 2,
    "yard": 3,
    "export": 4,
}


@dataclass(frozen=True)
class Family:
    id: str
    name: str
    factor: float

    def as_dict(self) -> dict[str, object]:
        return {"id": self.id, "name": self.name, "factor": self.factor}


FAMILIES_SPEC: dict[str, Family] = {
    "cases": Family("cases", "Cased goods", 1.0),
    "bottles": Family("bottles", "Bottles / glass", 1.15),
    "bags": Family("bags", "Bags / sacks", 1.25),
    "mixed": Family("mixed", "Mixed SKU pallet", 1.1),
    "display": Family("display", "Retail display", 0.7),
}


@dataclass(frozen=True)
class Lane:
    id: str
    name: str
    min_micron: int
    min_wraps: int
    min_overlap: int
    min_pretension: int
    min_top_wraps: int
    min_bottom_wraps: int
    lock_to_pallet: bool
    top_sheet: bool
    corner_boards: bool
    wrap_stations: int
    allow_hand: bool
    hand_extra: int
    crush_max_wraps: int | None
    max_height_mm: int
    max_tears: int
    max_holes: int
    base_containment: int
    mode: str  # dry | export | cold | display | bag

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "min_micron": self.min_micron,
            "min_wraps": self.min_wraps,
            "min_overlap": self.min_overlap,
            "min_pretension": self.min_pretension,
            "min_top_wraps": self.min_top_wraps,
            "min_bottom_wraps": self.min_bottom_wraps,
            "lock_to_pallet": self.lock_to_pallet,
            "top_sheet": self.top_sheet,
            "corner_boards": self.corner_boards,
            "wrap_stations": self.wrap_stations,
            "allow_hand": self.allow_hand,
            "hand_extra": self.hand_extra,
            "crush_max_wraps": self.crush_max_wraps,
            "max_height_mm": self.max_height_mm,
            "max_tears": self.max_tears,
            "max_holes": self.max_holes,
            "base_containment": self.base_containment,
            "mode": self.mode,
        }


PRESETS: dict[str, Lane] = {
    "dry_dc": Lane(
        id="dry_dc",
        name="Dry grocery outbound",
        min_micron=20,
        min_wraps=4,
        min_overlap=40,
        min_pretension=40,
        min_top_wraps=2,
        min_bottom_wraps=2,
        lock_to_pallet=True,
        top_sheet=False,
        corner_boards=False,
        wrap_stations=3,
        allow_hand=True,
        hand_extra=2,
        crush_max_wraps=None,
        max_height_mm=1800,
        max_tears=0,
        max_holes=0,
        base_containment=400,
        mode="dry",
    ),
    "export_box": Lane(
        id="export_box",
        name="Export / container",
        min_micron=23,
        min_wraps=6,
        min_overlap=50,
        min_pretension=50,
        min_top_wraps=3,
        min_bottom_wraps=3,
        lock_to_pallet=True,
        top_sheet=True,
        corner_boards=True,
        wrap_stations=2,
        allow_hand=False,
        hand_extra=0,
        crush_max_wraps=None,
        max_height_mm=1600,
        max_tears=0,
        max_holes=0,
        base_containment=700,
        mode="export",
    ),
    "cold_dc": Lane(
        id="cold_dc",
        name="Frozen / cold wrap",
        min_micron=23,
        min_wraps=5,
        min_overlap=50,
        min_pretension=45,
        min_top_wraps=3,
        min_bottom_wraps=2,
        lock_to_pallet=True,
        top_sheet=True,
        corner_boards=False,
        wrap_stations=2,
        allow_hand=True,
        hand_extra=2,
        crush_max_wraps=None,
        max_height_mm=1700,
        max_tears=0,
        max_holes=0,
        base_containment=550,
        mode="cold",
    ),
    "display_store": Lane(
        id="display_store",
        name="Retail display wrap",
        min_micron=17,
        min_wraps=3,
        min_overlap=30,
        min_pretension=25,
        min_top_wraps=1,
        min_bottom_wraps=1,
        lock_to_pallet=True,
        top_sheet=False,
        corner_boards=False,
        wrap_stations=2,
        allow_hand=True,
        hand_extra=1,
        crush_max_wraps=5,
        max_height_mm=1400,
        max_tears=0,
        max_holes=0,
        base_containment=220,
        mode="display",
    ),
    "bag_mill": Lane(
        id="bag_mill",
        name="Bags / sacks wrap",
        min_micron=25,
        min_wraps=8,
        min_overlap=55,
        min_pretension=55,
        min_top_wraps=3,
        min_bottom_wraps=4,
        lock_to_pallet=True,
        top_sheet=False,
        corner_boards=False,
        wrap_stations=3,
        allow_hand=True,
        hand_extra=3,
        crush_max_wraps=None,
        max_height_mm=1500,
        max_tears=0,
        max_holes=0,
        base_containment=800,
        mode="bag",
    ),
}


def get_preset(key: str) -> Lane:
    if key not in PRESETS:
        known = ", ".join(sorted(PRESETS))
        raise ValueError(f"Unknown WrapAudit preset '{key}'. Known: {known}")
    return PRESETS[key]


def get_family(key: str) -> Family:
    if key not in FAMILIES_SPEC:
        known = ", ".join(FAMILIES)
        raise ValueError(f"Unknown family '{key}'. Known: {known}")
    return FAMILIES_SPEC[key]


def presets_payload() -> dict[str, object]:
    return {
        "lanes": [PRESETS[key].as_dict() for key in sorted(PRESETS)],
        "families": [FAMILIES_SPEC[key].as_dict() for key in FAMILIES],
        "dispositions": list(DISPOSITIONS),
        "methods": list(METHODS),
        "destinations": list(DESTINATIONS),
        "customer_classes": list(CUSTOMER_CLASSES),
        "statuses": list(STATUSES),
        "actions": list(ACTIONS),
        "rule": (
            "Each pallet gets a containment score: film micron × effective wraps "
            "× (overlap/50) × (pretension/50) × method (hand is 0.75) × 10. "
            "Tears subtract a wrap; holes subtract two. Required containment is "
            "the lane base × family factor, plus height over 1200 mm and weight "
            "over 400 kg. Film under 70% of the lane micron, or any under-spec "
            "film on export, is REJECT. Holes and over-height reject. Tears, "
            "short wraps, short overlap, short pretension, or a score under "
            "required is REWRAP. Missing lock, top sheet, or corner boards is "
            "HOLD. Hand wrap on an export lane goes to the machine. Display "
            "over-wrap unwinds. Export, yard, and cold destinations need a top "
            "sheet even on a dry lane; export bottles need corner boards. "
            "VIP / hot SKUs / export turn a reject into ESCALATE. FIFO wrap "
            "stations fill the desk; a pallet that does not fit waits and later "
            "pallets do not jump it. This is a wrap-integrity desk, not a WMS."
        ),
    }
