"""Pack-bench lanes, cargo families, and void-fill stamps."""

from __future__ import annotations

from dataclasses import dataclass

FAMILIES = ("cases", "glass", "food", "electronics", "liquid", "steel", "mixed")
DISPOSITIONS = ("open", "filled", "rejected", "held")
MATERIALS = (
    "auto",
    "air_pillow",
    "kraft",
    "honeycomb",
    "foam",
    "dunnage_bag",
    "blocking",
    "peanuts",
)
DESTINATIONS = ("parcel", "store", "dc", "export", "trailer", "ocean")
CUSTOMER_CLASSES = ("standard", "priority", "sla")
MOISTURE = ("dry", "wet")
GAP_AXES = ("end", "side", "top")
STATUSES = (
    "pass",
    "hold",
    "refill",
    "wait",
    "reject",
    "escalate",
    "filled",
    "rejected",
    "held",
)
ACTIONS = (
    "ship",
    "skip",
    "fill",
    "restow",
    "switch_fill",
    "wrap_first",
    "add_ispm",
    "add_fill",
    "queue",
    "quarantine",
    "supervisor",
    "done",
)
STATUS_RANK = {
    "filled": -1,
    "rejected": -1,
    "held": -1,
    "pass": 0,
    "hold": 1,
    "refill": 2,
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
    "parcel": 0,
    "store": 1,
    "dc": 2,
    "export": 3,
    "trailer": 4,
    "ocean": 5,
}


@dataclass(frozen=True)
class Family:
    id: str
    name: str
    shift_risk: float

    def as_dict(self) -> dict[str, object]:
        return {"id": self.id, "name": self.name, "shift_risk": self.shift_risk}


FAMILIES_SPEC: dict[str, Family] = {
    "cases": Family("cases", "Cased goods", 1.0),
    "glass": Family("glass", "Glass / fragile", 1.4),
    "food": Family("food", "Food / grocery", 1.1),
    "electronics": Family("electronics", "Electronics", 1.2),
    "liquid": Family("liquid", "Drums / totes", 1.5),
    "steel": Family("steel", "Coil / machinery", 1.6),
    "mixed": Family("mixed", "Mixed SKU", 1.15),
}


@dataclass(frozen=True)
class Material:
    id: str
    name: str
    unit: str
    unit_mm3: int
    efficiency: float
    food_ok: bool
    wet_ok: bool
    parcel_ok: bool
    trailer_ok: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "unit": self.unit,
            "unit_mm3": self.unit_mm3,
            "efficiency": self.efficiency,
            "food_ok": self.food_ok,
            "wet_ok": self.wet_ok,
            "parcel_ok": self.parcel_ok,
            "trailer_ok": self.trailer_ok,
        }

    @property
    def effective_mm3(self) -> float:
        return self.unit_mm3 * self.efficiency


MATERIALS_SPEC: dict[str, Material] = {
    "air_pillow": Material(
        "air_pillow", "Air pillow", "pillow", 1_000_000, 0.80, True, True, True, False
    ),
    "kraft": Material("kraft", "Kraft paper pad", "pad", 1_500_000, 0.80, True, False, True, False),
    "honeycomb": Material(
        "honeycomb", "Honeycomb sheet", "sheet", 2_400_000, 0.70, True, False, True, False
    ),
    "foam": Material("foam", "Foam-in-place kit", "kit", 8_000_000, 0.95, False, True, True, False),
    "dunnage_bag": Material(
        "dunnage_bag", "Inflatable dunnage bag", "bag", 0, 1.0, False, True, False, True
    ),
    "blocking": Material(
        "blocking", "Lumber blocking", "piece", 0, 1.0, False, True, False, True
    ),
    "peanuts": Material("peanuts", "Loose-fill peanuts", "bag", 500_000, 0.60, False, True, True, False),
}


@dataclass(frozen=True)
class Lane:
    id: str
    name: str
    default_fill: str
    skip_void: float
    max_void: float
    cover: float
    fill_stations: int
    food_grade: bool
    allow_foam: bool
    min_bag_gap_mm: int
    max_bag_gap_mm: int
    mode: str  # parcel | grocery | export | trailer | ocean

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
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
        }


PRESETS: dict[str, Lane] = {
    "parcel_bench": Lane(
        id="parcel_bench",
        name="Parcel pack bench",
        default_fill="air_pillow",
        skip_void=0.08,
        max_void=0.45,
        cover=0.85,
        fill_stations=3,
        food_grade=False,
        allow_foam=True,
        min_bag_gap_mm=80,
        max_bag_gap_mm=400,
        mode="parcel",
    ),
    "grocery_dc": Lane(
        id="grocery_dc",
        name="Grocery outbound",
        default_fill="kraft",
        skip_void=0.06,
        max_void=0.40,
        cover=0.85,
        fill_stations=3,
        food_grade=True,
        allow_foam=False,
        min_bag_gap_mm=80,
        max_bag_gap_mm=400,
        mode="grocery",
    ),
    "export_box": Lane(
        id="export_box",
        name="Export carton / pallet",
        default_fill="honeycomb",
        skip_void=0.05,
        max_void=0.35,
        cover=0.85,
        fill_stations=2,
        food_grade=False,
        allow_foam=False,
        min_bag_gap_mm=80,
        max_bag_gap_mm=400,
        mode="export",
    ),
    "trailer_ftl": Lane(
        id="trailer_ftl",
        name="FTL trailer",
        default_fill="dunnage_bag",
        skip_void=0.03,
        max_void=0.25,
        cover=0.85,
        fill_stations=2,
        food_grade=False,
        allow_foam=False,
        min_bag_gap_mm=80,
        max_bag_gap_mm=400,
        mode="trailer",
    ),
    "ocean_box": Lane(
        id="ocean_box",
        name="Ocean container",
        default_fill="dunnage_bag",
        skip_void=0.03,
        max_void=0.20,
        cover=0.85,
        fill_stations=2,
        food_grade=False,
        allow_foam=False,
        min_bag_gap_mm=80,
        max_bag_gap_mm=400,
        mode="ocean",
    ),
}


def get_preset(key: str) -> Lane:
    if key not in PRESETS:
        known = ", ".join(sorted(PRESETS))
        raise ValueError(f"Unknown DunnageFill preset '{key}'. Known: {known}")
    return PRESETS[key]


def get_family(key: str) -> Family:
    if key not in FAMILIES_SPEC:
        known = ", ".join(FAMILIES)
        raise ValueError(f"Unknown family '{key}'. Known: {known}")
    return FAMILIES_SPEC[key]


def get_material(key: str) -> Material:
    if key not in MATERIALS_SPEC:
        known = ", ".join(m for m in MATERIALS if m != "auto")
        raise ValueError(f"Unknown material '{key}'. Known: {known}")
    return MATERIALS_SPEC[key]


def presets_payload() -> dict[str, object]:
    return {
        "lanes": [PRESETS[key].as_dict() for key in sorted(PRESETS)],
        "families": [FAMILIES_SPEC[key].as_dict() for key in FAMILIES],
        "materials": [MATERIALS_SPEC[key].as_dict() for key in MATERIALS if key != "auto"],
        "dispositions": list(DISPOSITIONS),
        "destinations": list(DESTINATIONS),
        "customer_classes": list(CUSTOMER_CLASSES),
        "moisture": list(MOISTURE),
        "gap_axes": list(GAP_AXES),
        "statuses": list(STATUSES),
        "actions": list(ACTIONS),
        "rule": (
            "Each job gets a void from the cargo box minus the cargo cube, or from named "
            "end / side / top gaps. Void under the lane skip ratio ships with no fill. "
            "Void over the lane max on a parcel / grocery / export carton is HOLD restow. "
            "End or side gaps wider than the bag window on a trailer / ocean desk REJECT. "
            "Fill units are pillows (1 L × 0.80), kraft pads (1.5 L × 0.80), honeycomb "
            "sheets (2.4 L × 0.70), foam kits (8 L × 0.95), or one bag / two blocking "
            "pieces per baggable end or side gap. Cover must reach the lane floor (85%). "
            "Peanuts are banned. Food-grade lanes take kraft only. Glass cannot ride on "
            "shifting pillows when void is over 20%. Liquids and steel need bags or "
            "blocking. Wet kraft / honeycomb wrap first. Export / ocean lumber needs "
            "ISPM-15. VIP / SLA / hot SKUs / hazmat / ocean turn a reject into ESCALATE. "
            "FIFO fill stations take fill / restow / switch / wrap / ISPM / add-fill jobs; "
            "a job that does not fit waits and later jobs do not jump it. This is a "
            "dunnage desk, not a WMS."
        ),
    }
