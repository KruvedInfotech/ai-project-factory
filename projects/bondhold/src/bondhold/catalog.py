"""Typical bonded-warehouse, FTZ, TIB, and in-bond dwell clocks."""

from __future__ import annotations

from dataclasses import dataclass

HOLDS = ("customs_exam", "pga_fda", "pga_usda", "cbp_trace")
DISPOSITIONS = ("in_bond", "consumption", "export", "destroy", "transfer")
STATUSES = ("ok", "watch", "hold", "expired", "closed")
ACTIONS = ("wait", "export", "consume", "blocked", "file_now") + DISPOSITIONS
STATUS_RANK = {"ok": 0, "watch": 1, "hold": 2, "expired": 3}


@dataclass(frozen=True)
class Regime:
    id: str
    name: str
    dwell_years: int
    dwell_days: int
    watch_days: int
    free_storage_days: int
    daily_storage_usd: float
    bond_factor: float
    allow_consumption: bool
    max_extensions: int

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "dwell_years": self.dwell_years,
            "dwell_days": self.dwell_days,
            "watch_days": self.watch_days,
            "free_storage_days": self.free_storage_days,
            "daily_storage_usd": self.daily_storage_usd,
            "bond_factor": self.bond_factor,
            "allow_consumption": self.allow_consumption,
            "max_extensions": self.max_extensions,
        }


PRESETS: dict[str, Regime] = {
    "cbw_5y": Regime(
        id="cbw_5y",
        name="US class 2/3 bonded warehouse",
        dwell_years=5,
        dwell_days=0,
        watch_days=90,
        free_storage_days=30,
        daily_storage_usd=4.50,
        bond_factor=1.0,
        allow_consumption=True,
        max_extensions=0,
    ),
    "ftz_policy": Regime(
        id="ftz_policy",
        name="FTZ operator policy clock",
        dwell_years=0,
        dwell_days=365,
        watch_days=30,
        free_storage_days=14,
        daily_storage_usd=3.25,
        bond_factor=1.0,
        allow_consumption=True,
        max_extensions=0,
    ),
    "tib_1y": Regime(
        id="tib_1y",
        name="Temporary importation under bond",
        dwell_years=1,
        dwell_days=0,
        watch_days=45,
        free_storage_days=7,
        daily_storage_usd=6.00,
        bond_factor=2.0,
        allow_consumption=False,
        max_extensions=2,
    ),
    "inbond_it": Regime(
        id="inbond_it",
        name="Immediate transportation in-bond",
        dwell_years=0,
        dwell_days=30,
        watch_days=5,
        free_storage_days=0,
        daily_storage_usd=0.0,
        bond_factor=1.0,
        allow_consumption=True,
        max_extensions=0,
    ),
    "inbond_te": Regime(
        id="inbond_te",
        name="Transportation and exportation",
        dwell_years=0,
        dwell_days=30,
        watch_days=5,
        free_storage_days=0,
        daily_storage_usd=0.0,
        bond_factor=1.0,
        allow_consumption=False,
        max_extensions=0,
    ),
}


def get_preset(key: str) -> Regime:
    if key not in PRESETS:
        known = ", ".join(sorted(PRESETS))
        raise ValueError(f"Unknown BondHold preset '{key}'. Known: {known}")
    return PRESETS[key]


def presets_payload() -> dict[str, object]:
    return {
        "regimes": [PRESETS[key].as_dict() for key in sorted(PRESETS)],
        "holds": list(HOLDS),
        "dispositions": list(DISPOSITIONS),
        "statuses": list(STATUSES),
        "actions": list(ACTIONS),
        "rule": (
            "Last free day is the admission date plus the dwell window "
            "(5-year anniversary on a class 2/3 warehouse, 1-year on TIB, "
            "30 calendar days on in-bond). Withdrawal on LFD is still on time. "
            "The watch window flags lots at or under the remaining-day threshold. "
            "Customs and PGA holds block the pull board; the dwell clock still runs. "
            "Duty at risk is value × duty rate × bond factor (2× on TIB). "
            "TIB and T&E cannot be entered for consumption — export or destroy. "
            "Open lots sort soonest LFD first, then highest duty at risk."
        ),
    }
