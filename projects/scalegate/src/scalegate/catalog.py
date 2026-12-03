"""Typical inbound scale-station profiles.

Bands are planning figures for a regional DC receiving dock, not a
NIST Handbook 133 worksheet or a particular scale certification.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StationProfile:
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

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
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


PRESETS: dict[str, StationProfile] = {
    "meat_dock": StationProfile(
        id="meat_dock",
        name="Boxed protein",
        accept_under_pct=1.5,
        accept_over_pct=3.0,
        hold_under_pct=3.0,
        hold_over_pct=6.0,
        mav_under_pct=2.0,
        default_tare_kg=0.35,
        default_glaze_pct=0.0,
        lot_average_must_meet_label=True,
        weighs_per_hour=40,
    ),
    "produce_dock": StationProfile(
        id="produce_dock",
        name="Case produce",
        accept_under_pct=3.0,
        accept_over_pct=5.0,
        hold_under_pct=6.0,
        hold_over_pct=10.0,
        mav_under_pct=4.0,
        default_tare_kg=0.5,
        default_glaze_pct=0.0,
        lot_average_must_meet_label=True,
        weighs_per_hour=30,
    ),
    "seafood_dock": StationProfile(
        id="seafood_dock",
        name="Frozen seafood",
        accept_under_pct=1.5,
        accept_over_pct=3.0,
        hold_under_pct=3.0,
        hold_over_pct=6.0,
        mav_under_pct=2.0,
        default_tare_kg=0.4,
        default_glaze_pct=8.0,
        lot_average_must_meet_label=True,
        weighs_per_hour=24,
    ),
    "dairy_dock": StationProfile(
        id="dairy_dock",
        name="Cheese and butter",
        accept_under_pct=2.0,
        accept_over_pct=3.0,
        hold_under_pct=4.0,
        hold_over_pct=6.0,
        mav_under_pct=2.5,
        default_tare_kg=0.3,
        default_glaze_pct=0.0,
        lot_average_must_meet_label=True,
        weighs_per_hour=36,
    ),
    "mill_dock": StationProfile(
        id="mill_dock",
        name="Industrial catch-weight",
        accept_under_pct=1.0,
        accept_over_pct=2.0,
        hold_under_pct=2.0,
        hold_over_pct=4.0,
        mav_under_pct=1.5,
        default_tare_kg=0.2,
        default_glaze_pct=0.0,
        lot_average_must_meet_label=False,
        weighs_per_hour=20,
    ),
}


def get_preset(key: str) -> StationProfile:
    if key not in PRESETS:
        known = ", ".join(sorted(PRESETS))
        raise ValueError(f"Unknown station preset '{key}'. Known: {known}")
    return PRESETS[key]


def minutes_per_weigh(weighs_per_hour: int) -> float:
    if weighs_per_hour < 1:
        raise ValueError("weighs_per_hour must be at least 1")
    return round(60.0 / weighs_per_hour, 2)


def presets_payload() -> dict[str, object]:
    return {
        "stations": [PRESETS[key].as_dict() for key in sorted(PRESETS)],
        "rule": (
            "Tare down, then subtract glaze. Compare product net to the labeled "
            "weight: MAV under is a hard reject, then commercial hold/accept bands "
            "(under is tighter than over). The lot mean must still meet the label "
            "when that flag is on. Short PO lines hold; extra cases hold; unknown "
            "SKUs reject."
        ),
    }
