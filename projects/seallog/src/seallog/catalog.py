"""Typical DC seal policies for inbound, outbound, and transload desks."""

from __future__ import annotations

from dataclasses import dataclass


POSITIONS = ("rear", "side", "kingpin", "recorder", "rail")
KINDS = ("bolt", "cable", "indicative", "recorder")
ACTIONS = ("apply", "inspect", "break", "replace")
CONDITIONS = ("intact", "broken", "missing", "mismatch")
DIRECTIONS = ("inbound", "outbound", "transload")

BOLT_KINDS = ("bolt",)
DRY_KINDS = ("bolt", "cable")
REEFER_REAR = ("cable", "bolt")
TRANSLOAD_KINDS = ("bolt", "cable", "indicative")


def _kinds(**overrides: tuple[str, ...]) -> dict[str, tuple[str, ...]]:
    base: dict[str, tuple[str, ...]] = {
        "rear": DRY_KINDS,
        "side": DRY_KINDS + ("indicative",),
        "kingpin": BOLT_KINDS,
        "recorder": ("recorder",),
        "rail": DRY_KINDS,
    }
    base.update(overrides)
    return base


@dataclass(frozen=True)
class SealPolicy:
    id: str
    name: str
    direction: str
    required: tuple[str, ...]
    allowed_kinds: dict[str, tuple[str, ...]]
    broken_is_reject: bool
    require_inspect: bool
    require_apply: bool
    dual: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "direction": self.direction,
            "required": list(self.required),
            "allowed_kinds": {key: list(value) for key, value in self.allowed_kinds.items()},
            "broken_is_reject": self.broken_is_reject,
            "require_inspect": self.require_inspect,
            "require_apply": self.require_apply,
            "dual": self.dual,
        }


PRESETS: dict[str, SealPolicy] = {
    "inbound_dry": SealPolicy(
        id="inbound_dry",
        name="Dry inbound",
        direction="inbound",
        required=("rear",),
        allowed_kinds=_kinds(),
        broken_is_reject=True,
        require_inspect=True,
        require_apply=False,
        dual=False,
    ),
    "inbound_ctpat": SealPolicy(
        id="inbound_ctpat",
        name="C-TPAT / bonded",
        direction="inbound",
        required=("rear", "kingpin"),
        allowed_kinds=_kinds(rear=BOLT_KINDS, side=BOLT_KINDS, rail=BOLT_KINDS),
        broken_is_reject=True,
        require_inspect=True,
        require_apply=False,
        dual=True,
    ),
    "reefer_door": SealPolicy(
        id="reefer_door",
        name="Reefer inbound",
        direction="inbound",
        required=("rear", "recorder"),
        allowed_kinds=_kinds(rear=REEFER_REAR, side=("cable",)),
        broken_is_reject=True,
        require_inspect=True,
        require_apply=False,
        dual=True,
    ),
    "outbound_ship": SealPolicy(
        id="outbound_ship",
        name="Outbound ship",
        direction="outbound",
        required=("rear",),
        allowed_kinds=_kinds(),
        broken_is_reject=False,
        require_inspect=False,
        require_apply=True,
        dual=False,
    ),
    "transload": SealPolicy(
        id="transload",
        name="Transload swap",
        direction="transload",
        required=("rear",),
        allowed_kinds=_kinds(rear=TRANSLOAD_KINDS, side=TRANSLOAD_KINDS),
        broken_is_reject=False,
        require_inspect=True,
        require_apply=True,
        dual=False,
    ),
}


def get_preset(key: str) -> SealPolicy:
    if key not in PRESETS:
        known = ", ".join(sorted(PRESETS))
        raise ValueError(f"Unknown seal preset '{key}'. Known: {known}")
    return PRESETS[key]


def presets_payload() -> dict[str, object]:
    return {
        "policies": [PRESETS[key].as_dict() for key in sorted(PRESETS)],
        "positions": list(POSITIONS),
        "kinds": list(KINDS),
        "actions": list(ACTIONS),
        "conditions": list(CONDITIONS),
        "rule": (
            "Inspect booked seals before cutting them. C-TPAT needs rear and kingpin; "
            "reefer needs rear and recorder. Broken inbound is tamper on dry/C-TPAT/reefer "
            "desks. Outbound must apply a fresh seal. Transload inspects inbound, breaks, "
            "then applies outbound. Seal serials are unique on the board; bolt 6–12, "
            "cable 8–16, indicative 4–10, recorder 6–14 letters and digits."
        ),
    }
