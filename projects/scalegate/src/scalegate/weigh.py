"""Catch-weight decisions: tare, glaze, MAV, commercial bands, lot average."""

from __future__ import annotations

from dataclasses import dataclass, field

from .catalog import minutes_per_weigh
from .model import Sku, Station, Ticket, Weighing

STATUS_RANK = {"accept": 0, "hold": 1, "reject": 2}
EPS = 1e-9


def _worst(*statuses: str) -> str:
    return max(statuses, key=lambda item: STATUS_RANK.get(item, 0), default="accept")


def _round3(value: float | None) -> float | None:
    if value is None:
        return None
    return round(value, 3)


def _round2(value: float | None) -> float | None:
    if value is None:
        return None
    return round(value, 2)


@dataclass
class Decision:
    case_id: str
    sku: str
    status: str
    reason: str
    gross_kg: float | None = None
    tare_kg: float | None = None
    glaze_pct: float | None = None
    net_kg: float | None = None
    product_kg: float | None = None
    labeled_net_kg: float | None = None
    delta_kg: float | None = None
    delta_pct: float | None = None
    extra: bool = False
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "case_id": self.case_id,
            "sku": self.sku,
            "status": self.status,
            "reason": self.reason,
            "gross_kg": _round3(self.gross_kg),
            "tare_kg": _round3(self.tare_kg),
            "glaze_pct": _round2(self.glaze_pct),
            "net_kg": _round3(self.net_kg),
            "product_kg": _round3(self.product_kg),
            "labeled_net_kg": _round3(self.labeled_net_kg),
            "delta_kg": _round3(self.delta_kg),
            "delta_pct": _round2(self.delta_pct),
            "extra": self.extra,
            "notes": list(self.notes),
        }


@dataclass
class Lot:
    sku: str
    name: str
    expected_cases: int
    weighed_cases: int
    missing_cases: int
    extra_cases: int
    labeled_net_kg: float
    nominal_net_kg: float
    mean_product_kg: float | None
    mean_delta_pct: float | None
    expected_kg: float
    billed_kg: float
    status: str
    reason: str
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "sku": self.sku,
            "name": self.name,
            "expected_cases": self.expected_cases,
            "weighed_cases": self.weighed_cases,
            "missing_cases": self.missing_cases,
            "extra_cases": self.extra_cases,
            "labeled_net_kg": _round3(self.labeled_net_kg),
            "nominal_net_kg": _round3(self.nominal_net_kg),
            "mean_product_kg": _round3(self.mean_product_kg),
            "mean_delta_pct": _round2(self.mean_delta_pct),
            "expected_kg": _round3(self.expected_kg),
            "billed_kg": _round3(self.billed_kg),
            "status": self.status,
            "reason": self.reason,
            "notes": list(self.notes),
        }


@dataclass
class WeighResult:
    station: dict[str, object]
    minutes_per_weigh: float
    decisions: list[Decision]
    lots: list[Lot]
    accepted: int
    held: int
    rejected: int
    expected_kg: float
    billed_kg: float
    received_kg: float
    shrink_kg: float
    status: str
    notes: list[str] = field(default_factory=list)

    @property
    def all_ok(self) -> bool:
        return self.status == "ok"

    def as_dict(self) -> dict[str, object]:
        return {
            "station": self.station,
            "minutes_per_weigh": self.minutes_per_weigh,
            "all_ok": self.all_ok,
            "status": self.status,
            "accepted": self.accepted,
            "held": self.held,
            "rejected": self.rejected,
            "expected_kg": _round3(self.expected_kg),
            "billed_kg": _round3(self.billed_kg),
            "received_kg": _round3(self.received_kg),
            "shrink_kg": _round3(self.shrink_kg),
            "decisions": [item.as_dict() for item in self.decisions],
            "lots": [item.as_dict() for item in self.lots],
            "notes": list(self.notes),
        }


def weigh(ticket: Ticket) -> WeighResult:
    ticket.validate()
    station = ticket.station
    sku_map = ticket.sku_map()
    filled: dict[str, int] = {item.sku: 0 for item in ticket.skus}
    decisions: list[Decision] = []

    for weighing in ticket.weighings:
        sku = sku_map.get(weighing.sku)
        extra = bool(sku and filled[sku.sku] >= sku.expected_cases)
        if sku is not None:
            filled[sku.sku] += 1
        decisions.append(_decide_case(station, sku, weighing, extra))

    for sku in ticket.skus:
        missing = sku.expected_cases - filled[sku.sku]
        for index in range(max(0, missing)):
            decisions.append(
                Decision(
                    case_id=f"{sku.sku}-MISSING-{index + 1}",
                    sku=sku.sku,
                    status="hold",
                    reason="short_ship",
                    labeled_net_kg=sku.labeled_net_kg,
                    notes=[f"PO expected {sku.expected_cases} cases; {filled[sku.sku]} reached the scale"],
                )
            )

    lots = [_lot(station, sku, decisions) for sku in ticket.skus]
    accepted = sum(1 for item in decisions if item.status == "accept")
    held = sum(1 for item in decisions if item.status == "hold")
    rejected = sum(1 for item in decisions if item.status == "reject")
    expected_kg = sum(sku.expected_cases * sku.nominal_net_kg for sku in ticket.skus)
    billed_kg = sum(item.product_kg or 0.0 for item in decisions if item.status == "accept")
    received_kg = sum(
        item.product_kg or 0.0
        for item in decisions
        if item.product_kg is not None and item.reason not in ("duplicate_case", "unbooked", "short_ship")
    )
    status = _worst(*(item.status for item in decisions), *(item.status for item in lots))
    if status == "accept":
        status = "ok"
    notes: list[str] = []
    if rejected:
        notes.append(f"{rejected} case(s) rejected")
    if held:
        notes.append(f"{held} case(s) held")
    if accepted:
        notes.append(f"{accepted} case(s) accepted")
    for lot in lots:
        if lot.status != "accept":
            notes.append(f"{lot.sku}: {lot.reason} — {'; '.join(lot.notes) or lot.reason}")
    return WeighResult(
        station=station.as_dict(),
        minutes_per_weigh=minutes_per_weigh(station.weighs_per_hour),
        decisions=decisions,
        lots=lots,
        accepted=accepted,
        held=held,
        rejected=rejected,
        expected_kg=expected_kg,
        billed_kg=billed_kg,
        received_kg=received_kg,
        shrink_kg=expected_kg - billed_kg,
        status=status,
        notes=notes,
    )


def _decide_case(
    station: Station,
    sku: Sku | None,
    weighing: Weighing,
    extra: bool,
) -> Decision:
    notes: list[str] = []
    tare = weighing.tare_kg if weighing.tare_kg is not None else (sku.tare_kg if sku else station.default_tare_kg)
    glaze = (
        weighing.glaze_pct
        if weighing.glaze_pct is not None
        else (sku.glaze_pct if sku else station.default_glaze_pct)
    )
    net = weighing.gross_kg - tare
    product = net * (1.0 - glaze / 100.0)
    labeled = sku.labeled_net_kg if sku else None
    delta = (product - labeled) if labeled is not None else None
    delta_pct = (100.0 * delta / labeled) if labeled and labeled > 0 and delta is not None else None

    decision = Decision(
        case_id=weighing.case_id,
        sku=weighing.sku,
        status="reject",
        reason="unbooked",
        gross_kg=weighing.gross_kg,
        tare_kg=tare,
        glaze_pct=glaze,
        net_kg=net,
        product_kg=product,
        labeled_net_kg=labeled,
        delta_kg=delta,
        delta_pct=delta_pct,
        extra=extra,
    )

    if sku is None:
        notes.append(f"SKU '{weighing.sku}' is not on the ticket")
        decision.notes = notes
        return decision

    if product <= EPS:
        notes.append(f"Tare {tare:g} kg and glaze {glaze:g}% leave no product from gross {weighing.gross_kg:g} kg")
        decision.status = "reject"
        decision.reason = "bad_tare"
        decision.notes = notes
        return decision

    under_pct = max(0.0, -(delta_pct or 0.0))
    over_pct = max(0.0, delta_pct or 0.0)

    if under_pct > station.mav_under_pct + EPS:
        notes.append(
            f"{under_pct:.2f}% under labeled {labeled:g} kg "
            f"(MAV {station.mav_under_pct:g}%)"
        )
        decision.status = "reject"
        decision.reason = "under_label"
    elif under_pct > station.hold_under_pct + EPS or over_pct > station.hold_over_pct + EPS:
        side = f"{under_pct:.2f}% under" if under_pct else f"{over_pct:.2f}% over"
        notes.append(f"{side} labeled {labeled:g} kg — past the hold band")
        decision.status = "reject"
        decision.reason = "out_of_tol"
    elif under_pct > station.accept_under_pct + EPS or over_pct > station.accept_over_pct + EPS:
        side = f"{under_pct:.2f}% under" if under_pct else f"{over_pct:.2f}% over"
        notes.append(f"{side} labeled {labeled:g} kg — QA band")
        decision.status = "hold"
        decision.reason = "qa"
    else:
        notes.append(f"{(delta_pct or 0.0):+.2f}% vs labeled {labeled:g} kg")
        decision.status = "accept"
        decision.reason = "in_tol"

    if extra:
        notes.append(f"Case beyond PO quantity {sku.expected_cases}")
        if STATUS_RANK[decision.status] < STATUS_RANK["hold"]:
            decision.status = "hold"
            decision.reason = "extra_case"

    decision.notes = notes
    return decision


def _lot(station: Station, sku: Sku, decisions: list[Decision]) -> Lot:
    members = [
        item
        for item in decisions
        if item.sku == sku.sku
        and item.product_kg is not None
        and item.product_kg > EPS
        and item.reason not in ("unbooked", "duplicate_case", "short_ship", "bad_tare")
    ]
    missing = sum(1 for item in decisions if item.sku == sku.sku and item.reason == "short_ship")
    extra = sum(1 for item in decisions if item.sku == sku.sku and item.extra)
    weighed = sum(
        1
        for item in decisions
        if item.sku == sku.sku and item.reason not in ("short_ship", "unbooked", "duplicate_case")
    )
    billed = sum(item.product_kg or 0.0 for item in members if item.status == "accept")
    expected_kg = sku.expected_cases * sku.nominal_net_kg
    notes: list[str] = []
    status = "accept"
    reason = "in_tol"
    mean = None
    mean_delta_pct = None

    if missing:
        notes.append(f"{missing} case(s) short of PO {sku.expected_cases}")
        status = "hold"
        reason = "short_ship"
    if extra:
        notes.append(f"{extra} extra case(s) over PO {sku.expected_cases}")
        status = _worst(status, "hold")
        if reason == "in_tol":
            reason = "extra_case"

    if not members:
        notes.append("No usable scale tickets for a lot average")
        status = _worst(status, "hold")
        reason = "no_sample" if reason == "in_tol" else reason
    else:
        mean = sum(item.product_kg or 0.0 for item in members) / len(members)
        mean_delta_pct = 100.0 * (mean - sku.labeled_net_kg) / sku.labeled_net_kg
        if station.lot_average_must_meet_label and mean + EPS < sku.labeled_net_kg:
            shortfall = 100.0 * (sku.labeled_net_kg - mean) / sku.labeled_net_kg
            notes.append(
                f"Lot mean {mean:.3f} kg is {shortfall:.2f}% under labeled {sku.labeled_net_kg:g} kg"
            )
            if shortfall > station.hold_under_pct + EPS or shortfall > station.mav_under_pct + EPS:
                status = _worst(status, "reject")
                reason = "lot_short"
            else:
                status = _worst(status, "hold")
                reason = "lot_short"

    case_worst = _worst(*(item.status for item in decisions if item.sku == sku.sku) or ("accept",))
    if STATUS_RANK[case_worst] > STATUS_RANK[status]:
        status = case_worst
        if reason == "in_tol":
            worst_case = max(
                (item for item in decisions if item.sku == sku.sku),
                key=lambda item: STATUS_RANK[item.status],
            )
            reason = worst_case.reason

    return Lot(
        sku=sku.sku,
        name=sku.name,
        expected_cases=sku.expected_cases,
        weighed_cases=weighed,
        missing_cases=missing,
        extra_cases=extra,
        labeled_net_kg=sku.labeled_net_kg,
        nominal_net_kg=sku.nominal_net_kg,
        mean_product_kg=mean,
        mean_delta_pct=mean_delta_pct,
        expected_kg=expected_kg,
        billed_kg=billed,
        status=status,
        reason=reason,
        notes=notes,
    )
