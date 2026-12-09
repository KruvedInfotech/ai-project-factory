"""Typical DC cold-chain bands and receiving-desk policies."""

from __future__ import annotations

from dataclasses import dataclass


PROBES = ("air", "product")
BAND_IDS = ("frozen", "ice_cream", "chilled", "produce", "pharma_cold", "pharma_crt")

# USP <1150> / ICH Q1A mean kinetic temperature constants.
ACTIVATION_KJ_MOL = 83.144
GAS_R_KJ_MOL_K = 0.008314462618
MKT_K = ACTIVATION_KJ_MOL / GAS_R_KJ_MOL_K  # ~10_000 K


@dataclass(frozen=True)
class Band:
    id: str
    name: str
    min_c: float
    max_c: float
    setpoint_c: float
    freeze_c: float | None = None
    freeze_is_reject: bool = False
    use_mkt: bool = False

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "min_c": self.min_c,
            "max_c": self.max_c,
            "setpoint_c": self.setpoint_c,
            "freeze_c": self.freeze_c,
            "freeze_is_reject": self.freeze_is_reject,
            "use_mkt": self.use_mkt,
        }


BANDS: dict[str, Band] = {
    "frozen": Band("frozen", "Frozen", -25.0, -15.0, -18.0),
    "ice_cream": Band("ice_cream", "Ice cream", -30.0, -23.0, -26.0),
    "chilled": Band("chilled", "Chilled", 0.0, 5.0, 2.0, freeze_c=0.0, freeze_is_reject=False),
    "produce": Band("produce", "Produce", 2.0, 8.0, 4.0, freeze_c=0.0, freeze_is_reject=True),
    "pharma_cold": Band(
        "pharma_cold",
        "Pharma 2–8 °C",
        2.0,
        8.0,
        5.0,
        freeze_c=0.0,
        freeze_is_reject=True,
        use_mkt=True,
    ),
    "pharma_crt": Band(
        "pharma_crt",
        "Pharma CRT 15–25 °C",
        15.0,
        25.0,
        20.0,
        use_mkt=True,
    ),
}


@dataclass(frozen=True)
class DeskPolicy:
    id: str
    name: str
    default_band: str
    settle_minutes: int
    grace_minutes: int
    reject_minutes: int
    cumulative_cap: int
    max_gap_min: int
    product_probe_required: bool
    pulp_required: bool
    use_mkt: bool
    dwell_hold: int
    dwell_reject: int

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "default_band": self.default_band,
            "settle_minutes": self.settle_minutes,
            "grace_minutes": self.grace_minutes,
            "reject_minutes": self.reject_minutes,
            "cumulative_cap": self.cumulative_cap,
            "max_gap_min": self.max_gap_min,
            "product_probe_required": self.product_probe_required,
            "pulp_required": self.pulp_required,
            "use_mkt": self.use_mkt,
            "dwell_hold": self.dwell_hold,
            "dwell_reject": self.dwell_reject,
        }


PRESETS: dict[str, DeskPolicy] = {
    "frozen_dc": DeskPolicy(
        id="frozen_dc",
        name="Frozen inbound",
        default_band="frozen",
        settle_minutes=15,
        grace_minutes=5,
        reject_minutes=15,
        cumulative_cap=30,
        max_gap_min=30,
        product_probe_required=False,
        pulp_required=True,
        use_mkt=False,
        dwell_hold=10,
        dwell_reject=20,
    ),
    "chilled_dc": DeskPolicy(
        id="chilled_dc",
        name="Chilled inbound",
        default_band="chilled",
        settle_minutes=10,
        grace_minutes=10,
        reject_minutes=30,
        cumulative_cap=45,
        max_gap_min=30,
        product_probe_required=False,
        pulp_required=False,
        use_mkt=False,
        dwell_hold=20,
        dwell_reject=40,
    ),
    "produce_dc": DeskPolicy(
        id="produce_dc",
        name="Produce inbound",
        default_band="produce",
        settle_minutes=10,
        grace_minutes=15,
        reject_minutes=45,
        cumulative_cap=90,
        max_gap_min=45,
        product_probe_required=False,
        pulp_required=False,
        use_mkt=False,
        dwell_hold=30,
        dwell_reject=60,
    ),
    "pharma_cold": DeskPolicy(
        id="pharma_cold",
        name="Pharma 2–8 °C",
        default_band="pharma_cold",
        settle_minutes=5,
        grace_minutes=15,
        reject_minutes=60,
        cumulative_cap=90,
        max_gap_min=20,
        product_probe_required=True,
        pulp_required=False,
        use_mkt=True,
        dwell_hold=5,
        dwell_reject=10,
    ),
    "reefer_inbound": DeskPolicy(
        id="reefer_inbound",
        name="Reefer inbound",
        default_band="chilled",
        settle_minutes=15,
        grace_minutes=10,
        reject_minutes=20,
        cumulative_cap=40,
        max_gap_min=30,
        product_probe_required=False,
        pulp_required=True,
        use_mkt=False,
        dwell_hold=15,
        dwell_reject=30,
    ),
}


def get_preset(key: str) -> DeskPolicy:
    if key not in PRESETS:
        known = ", ".join(sorted(PRESETS))
        raise ValueError(f"Unknown temp preset '{key}'. Known: {known}")
    return PRESETS[key]


def get_band(key: str) -> Band:
    if key not in BANDS:
        known = ", ".join(sorted(BANDS))
        raise ValueError(f"Unknown temp band '{key}'. Known: {known}")
    return BANDS[key]


def presets_payload() -> dict[str, object]:
    return {
        "policies": [PRESETS[key].as_dict() for key in sorted(PRESETS)],
        "bands": [BANDS[key].as_dict() for key in sorted(BANDS)],
        "probes": list(PROBES),
        "rule": (
            "Skip the settle window after the first sample. A recovered warm/cold spike "
            "shorter than grace is HOLD spike. A consecutive run at or past reject minutes "
            "is REJECT excursion. Cumulative minutes out at or past the cap is REJECT "
            "cumulative. Pharma desks also REJECT when mean kinetic temperature exceeds "
            "the band max. Frozen desks need a pulp temp; produce below 0 °C is freeze. "
            "Logger gaps past max gap HOLD. Product probe is required on pharma desks. "
            "Dock dwell past hold/reject minutes flags the lot even if the logger is clean."
        ),
    }
