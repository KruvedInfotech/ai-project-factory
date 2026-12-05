"""Typical inbound GS1 label profiles for a regional DC receiving desk."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LabelProfile:
    id: str
    name: str
    required: tuple[tuple[str, ...], ...]
    recommended: tuple[tuple[str, ...], ...]
    forbidden: tuple[str, ...]
    expire_is_reject: bool
    scans_per_hour: int

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "required": [list(group) for group in self.required],
            "recommended": [list(group) for group in self.recommended],
            "forbidden": list(self.forbidden),
            "expire_is_reject": self.expire_is_reject,
            "scans_per_hour": self.scans_per_hour,
        }


PRESETS: dict[str, LabelProfile] = {
    "case_dated": LabelProfile(
        id="case_dated",
        name="Dated food case",
        required=(("01",), ("10",), ("17",)),
        recommended=(("11", "13"),),
        forbidden=("00",),
        expire_is_reject=True,
        scans_per_hour=60,
    ),
    "catch_weight": LabelProfile(
        id="catch_weight",
        name="Catch-weight case",
        required=(("01",), ("310", "320"), ("10",)),
        recommended=(("17",),),
        forbidden=("00",),
        expire_is_reject=True,
        scans_per_hour=40,
    ),
    "serialized": LabelProfile(
        id="serialized",
        name="Serialized GTIN",
        required=(("01",), ("21",)),
        recommended=(("10",),),
        forbidden=("00",),
        expire_is_reject=False,
        scans_per_hour=50,
    ),
    "sscc_pallet": LabelProfile(
        id="sscc_pallet",
        name="Pallet SSCC",
        required=(("00",),),
        recommended=(("02",), ("37",)),
        forbidden=("01",),
        expire_is_reject=False,
        scans_per_hour=30,
    ),
    "gate_sscc": LabelProfile(
        id="gate_sscc",
        name="Gate / yard SSCC",
        required=(("00",),),
        recommended=(),
        forbidden=(),
        expire_is_reject=False,
        scans_per_hour=80,
    ),
}


def get_preset(key: str) -> LabelProfile:
    if key not in PRESETS:
        known = ", ".join(sorted(PRESETS))
        raise ValueError(f"Unknown label preset '{key}'. Known: {known}")
    return PRESETS[key]


def minutes_per_scan(scans_per_hour: int) -> float:
    if scans_per_hour < 1:
        raise ValueError("scans_per_hour must be at least 1")
    return round(60.0 / scans_per_hour, 2)


def presets_payload() -> dict[str, object]:
    return {
        "profiles": [PRESETS[key].as_dict() for key in sorted(PRESETS)],
        "rule": (
            "Parse the GS1 element string (parentheses, AIM ]C1, or FNC1/GS). "
            "Check digits on SSCC/GTIN/GLN. Dates must be real YYMMDD (day 00 = whole month). "
            "Missing required AIs reject; missing recommended AIs hold; expired food "
            "dates reject on dated-case and catch-weight desks. (01) and (02) together reject."
        ),
    }
