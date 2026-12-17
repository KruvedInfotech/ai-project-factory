"""Typical inbound hold pads, commodity families, and hold reasons."""

from __future__ import annotations

from dataclasses import dataclass

HOLD_REASONS = (
    "spot_check",
    "pending_coa",
    "damage_claim",
    "temp_abuse",
    "lab",
    "label_mismatch",
    "vendor_watch",
)
DISPOSITIONS = ("open", "released", "rejected")
FAMILIES = ("dry_grocery", "produce", "dairy", "meat", "frozen", "pharma", "chemical")
STATUSES = ("release", "watch", "hold", "wait", "quarantine", "late", "reject", "released", "rejected")
ACTIONS = ("putaway", "chase", "wait_check", "queue", "sort_100", "escalate", "return_vendor", "dump", "done")
STATUS_RANK = {
    "released": -1,
    "rejected": -1,
    "release": 0,
    "watch": 1,
    "hold": 2,
    "wait": 3,
    "quarantine": 4,
    "late": 5,
    "reject": 6,
}


@dataclass(frozen=True)
class Family:
    id: str
    name: str
    temp_min_c: float | None
    temp_max_c: float | None
    clock_fail: str  # late | dump

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "temp_min_c": self.temp_min_c,
            "temp_max_c": self.temp_max_c,
            "clock_fail": self.clock_fail,
        }


FAMILIES_SPEC: dict[str, Family] = {
    "dry_grocery": Family("dry_grocery", "Dry grocery", None, None, "late"),
    "produce": Family("produce", "Produce", 1.0, 12.0, "dump"),
    "dairy": Family("dairy", "Dairy", 0.0, 5.0, "dump"),
    "meat": Family("meat", "Meat / protein", -1.0, 4.0, "dump"),
    "frozen": Family("frozen", "Frozen", -25.0, -12.0, "dump"),
    "pharma": Family("pharma", "Pharma / GDP", 15.0, 25.0, "dump"),
    "chemical": Family("chemical", "Chemicals / DG", None, None, "late"),
}


@dataclass(frozen=True)
class Pad:
    id: str
    name: str
    slots: int
    hold_sla_min: int
    watch_min: int
    max_hold_min: int
    accept_pct: float
    reject_pct: float
    min_sample: int
    mode: str  # ambient | chill | freeze | controlled

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "slots": self.slots,
            "hold_sla_min": self.hold_sla_min,
            "watch_min": self.watch_min,
            "max_hold_min": self.max_hold_min,
            "accept_pct": self.accept_pct,
            "reject_pct": self.reject_pct,
            "min_sample": self.min_sample,
            "mode": self.mode,
        }


PRESETS: dict[str, Pad] = {
    "dry_pad": Pad(
        id="dry_pad",
        name="Ambient hold pad",
        slots=16,
        hold_sla_min=48 * 60,
        watch_min=8 * 60,
        max_hold_min=72 * 60,
        accept_pct=2.5,
        reject_pct=6.5,
        min_sample=8,
        mode="ambient",
    ),
    "chill_pad": Pad(
        id="chill_pad",
        name="Chilled inbound pad",
        slots=10,
        hold_sla_min=12 * 60,
        watch_min=2 * 60,
        max_hold_min=18 * 60,
        accept_pct=1.5,
        reject_pct=4.0,
        min_sample=13,
        mode="chill",
    ),
    "freeze_pad": Pad(
        id="freeze_pad",
        name="Frozen inbound pad",
        slots=8,
        hold_sla_min=8 * 60,
        watch_min=60,
        max_hold_min=12 * 60,
        accept_pct=1.0,
        reject_pct=3.0,
        min_sample=13,
        mode="freeze",
    ),
    "produce_pad": Pad(
        id="produce_pad",
        name="Produce hold pad",
        slots=12,
        hold_sla_min=6 * 60,
        watch_min=60,
        max_hold_min=10 * 60,
        accept_pct=5.0,
        reject_pct=12.0,
        min_sample=20,
        mode="chill",
    ),
    "pharma_pad": Pad(
        id="pharma_pad",
        name="GDP hold pad",
        slots=6,
        hold_sla_min=4 * 60,
        watch_min=30,
        max_hold_min=6 * 60,
        accept_pct=0.0,
        reject_pct=0.65,
        min_sample=32,
        mode="controlled",
    ),
}


def get_preset(key: str) -> Pad:
    if key not in PRESETS:
        known = ", ".join(sorted(PRESETS))
        raise ValueError(f"Unknown SpotCheck preset '{key}'. Known: {known}")
    return PRESETS[key]


def get_family(key: str) -> Family:
    if key not in FAMILIES_SPEC:
        known = ", ".join(FAMILIES)
        raise ValueError(f"Unknown family '{key}'. Known: {known}")
    return FAMILIES_SPEC[key]


def presets_payload() -> dict[str, object]:
    return {
        "pads": [PRESETS[key].as_dict() for key in sorted(PRESETS)],
        "families": [FAMILIES_SPEC[key].as_dict() for key in FAMILIES],
        "hold_reasons": list(HOLD_REASONS),
        "dispositions": list(DISPOSITIONS),
        "statuses": list(STATUSES),
        "actions": list(ACTIONS),
        "rule": (
            "A lot stays on the hold pad until its evidence clears and the defect rate "
            "is at or under the pad accept percent. Critical defects always reject. "
            "Missing COA, lab, photo, sample, or receipt temperature keeps the lot on "
            "hold. Past the SLA is LATE; a perishable or GDP lot past max hold is "
            "REJECT and dump. Between accept and reject percents is QUARANTINE for a "
            "100% sort. Label mismatch without a relabel is QUARANTINE. FIFO pallet "
            "slots fill the pad; overflow waits on the dock. Vendor-watch doubles the "
            "sample. This is a dock desk, not a QMS or a lab LIMS."
        ),
    }
