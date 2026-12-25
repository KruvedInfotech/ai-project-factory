"""Typical strap lanes, load families, and banding stamps."""

from __future__ import annotations

from dataclasses import dataclass

FAMILIES = ("cases", "lumber", "brick", "coil", "bags", "mixed")
DISPOSITIONS = ("open", "strapped", "rejected", "held")
METHODS = ("machine", "hand")
MATERIALS = ("pet", "pp", "steel")
SEALS = ("friction", "metal", "buckle", "notch")
DESTINATIONS = ("store", "dc", "export", "yard", "mill")
CUSTOMER_CLASSES = ("standard", "priority", "sla")
STATUSES = (
    "pass",
    "hold",
    "restrap",
    "wait",
    "reject",
    "escalate",
    "strapped",
    "rejected",
    "held",
)
ACTIONS = (
    "ship",
    "restrap",
    "add_edges",
    "add_girth",
    "send_machine",
    "retension",
    "reseal",
    "queue",
    "quarantine",
    "supervisor",
    "done",
)
STATUS_RANK = {
    "strapped": -1,
    "rejected": -1,
    "held": -1,
    "pass": 0,
    "hold": 1,
    "restrap": 2,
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
    "mill": 2,
    "yard": 3,
    "export": 4,
}
MATERIAL_FACTOR = {
    "steel": 1.4,
    "pet": 1.0,
    "pp": 0.7,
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
    "lumber": Family("lumber", "Lumber / timber", 1.3),
    "brick": Family("brick", "Brick / block", 1.25),
    "coil": Family("coil", "Coil / drum", 1.5),
    "bags": Family("bags", "Bags / sacks", 1.15),
    "mixed": Family("mixed", "Mixed SKU pallet", 1.1),
}


@dataclass(frozen=True)
class Material:
    id: str
    name: str
    factor: float

    def as_dict(self) -> dict[str, object]:
        return {"id": self.id, "name": self.name, "factor": self.factor}


MATERIALS_SPEC: dict[str, Material] = {
    "pet": Material("pet", "PET polyester", 1.0),
    "pp": Material("pp", "PP polypropylene", 0.7),
    "steel": Material("steel", "Steel band", 1.4),
}


@dataclass(frozen=True)
class Lane:
    id: str
    name: str
    min_width_mm: int
    min_vertical: int
    min_horizontal: int
    min_tension_n: int
    edge_protectors: bool
    strap_stations: int
    allow_hand: bool
    hand_extra_vertical: int
    crush_max_tension_n: int | None
    max_height_mm: int
    max_broken: int
    max_cut: int
    base_containment: int
    steel_only: bool
    mode: str  # dry | export | lumber | brick | coil

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "min_width_mm": self.min_width_mm,
            "min_vertical": self.min_vertical,
            "min_horizontal": self.min_horizontal,
            "min_tension_n": self.min_tension_n,
            "edge_protectors": self.edge_protectors,
            "strap_stations": self.strap_stations,
            "allow_hand": self.allow_hand,
            "hand_extra_vertical": self.hand_extra_vertical,
            "crush_max_tension_n": self.crush_max_tension_n,
            "max_height_mm": self.max_height_mm,
            "max_broken": self.max_broken,
            "max_cut": self.max_cut,
            "base_containment": self.base_containment,
            "steel_only": self.steel_only,
            "mode": self.mode,
        }


PRESETS: dict[str, Lane] = {
    "dry_dc": Lane(
        id="dry_dc",
        name="Dry grocery outbound",
        min_width_mm=16,
        min_vertical=2,
        min_horizontal=0,
        min_tension_n=2000,
        edge_protectors=False,
        strap_stations=3,
        allow_hand=True,
        hand_extra_vertical=1,
        crush_max_tension_n=None,
        max_height_mm=1800,
        max_broken=0,
        max_cut=0,
        base_containment=400,
        steel_only=False,
        mode="dry",
    ),
    "export_box": Lane(
        id="export_box",
        name="Export / container",
        min_width_mm=19,
        min_vertical=4,
        min_horizontal=2,
        min_tension_n=2800,
        edge_protectors=True,
        strap_stations=2,
        allow_hand=False,
        hand_extra_vertical=0,
        crush_max_tension_n=None,
        max_height_mm=1600,
        max_broken=0,
        max_cut=0,
        base_containment=700,
        steel_only=False,
        mode="export",
    ),
    "lumber_yard": Lane(
        id="lumber_yard",
        name="Lumber / timber banding",
        min_width_mm=19,
        min_vertical=4,
        min_horizontal=2,
        min_tension_n=4500,
        edge_protectors=True,
        strap_stations=2,
        allow_hand=True,
        hand_extra_vertical=1,
        crush_max_tension_n=None,
        max_height_mm=1400,
        max_broken=0,
        max_cut=0,
        base_containment=900,
        steel_only=True,
        mode="lumber",
    ),
    "brick_mill": Lane(
        id="brick_mill",
        name="Brick / block mill",
        min_width_mm=16,
        min_vertical=3,
        min_horizontal=1,
        min_tension_n=2500,
        edge_protectors=True,
        strap_stations=2,
        allow_hand=True,
        hand_extra_vertical=1,
        crush_max_tension_n=4000,
        max_height_mm=1500,
        max_broken=0,
        max_cut=0,
        base_containment=650,
        steel_only=False,
        mode="brick",
    ),
    "coil_pad": Lane(
        id="coil_pad",
        name="Coil / drum banding",
        min_width_mm=32,
        min_vertical=2,
        min_horizontal=2,
        min_tension_n=6000,
        edge_protectors=True,
        strap_stations=2,
        allow_hand=False,
        hand_extra_vertical=0,
        crush_max_tension_n=None,
        max_height_mm=1300,
        max_broken=0,
        max_cut=0,
        base_containment=1200,
        steel_only=True,
        mode="coil",
    ),
}


def get_preset(key: str) -> Lane:
    if key not in PRESETS:
        known = ", ".join(sorted(PRESETS))
        raise ValueError(f"Unknown StrapCheck preset '{key}'. Known: {known}")
    return PRESETS[key]


def get_family(key: str) -> Family:
    if key not in FAMILIES_SPEC:
        known = ", ".join(FAMILIES)
        raise ValueError(f"Unknown family '{key}'. Known: {known}")
    return FAMILIES_SPEC[key]


def get_material(key: str) -> Material:
    if key not in MATERIALS_SPEC:
        known = ", ".join(MATERIALS)
        raise ValueError(f"Unknown material '{key}'. Known: {known}")
    return MATERIALS_SPEC[key]


def presets_payload() -> dict[str, object]:
    return {
        "lanes": [PRESETS[key].as_dict() for key in sorted(PRESETS)],
        "families": [FAMILIES_SPEC[key].as_dict() for key in FAMILIES],
        "materials": [MATERIALS_SPEC[key].as_dict() for key in MATERIALS],
        "seals": list(SEALS),
        "dispositions": list(DISPOSITIONS),
        "methods": list(METHODS),
        "destinations": list(DESTINATIONS),
        "customer_classes": list(CUSTOMER_CLASSES),
        "statuses": list(STATUSES),
        "actions": list(ACTIONS),
        "rule": (
            "Each pallet gets a banding score: strap width mm × effective straps "
            "× (tension N / 1000) × material (steel 1.4, PET 1.0, PP 0.7) × method "
            "(hand is 0.75) × 10. Effective straps are vertical plus half the girth "
            "straps, minus broken, minus two per cut. Required containment is the "
            "lane base × family factor, plus height over 1200 mm and weight over "
            "400 kg. Width under 70% of the lane millimetres, or any under-spec "
            "width on export / lumber / coil, is REJECT. Cut straps and over-height "
            "reject. PP or PET on a steel-only lane reject. Broken straps, short "
            "vertical / girth / tension, or a score under required is RESTRAP. "
            "Missing edge protectors, missing girth, or a buckle on export / steel "
            "is HOLD. Hand strap on an export or coil lane goes to the machine. "
            "Brick over the crush tension cap retensions. Export dest needs edges "
            "and girth even on a dry lane; lumber and coil families need both. "
            "VIP / hot SKUs / export turn a reject into ESCALATE. FIFO strap "
            "stations fill the desk; a pallet that does not fit waits and later "
            "pallets do not jump it. This is a banding desk, not a WMS."
        ),
    }
