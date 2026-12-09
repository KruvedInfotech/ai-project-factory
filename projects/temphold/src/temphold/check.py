"""Temperature excursion checker."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .catalog import MKT_K, Band
from .model import Desk, Lot, Sample, Ticket, parse_hhmm

RANK = {"ok": 0, "accept": 0, "hold": 1, "reject": 2}

REJECT_RANK = {
    "no_logger": 90,
    "unbooked": 85,
    "unsettled": 80,
    "freeze": 70,
    "pulp": 65,
    "mkt": 60,
    "excursion": 50,
    "cumulative": 45,
    "dwell": 40,
}
HOLD_RANK = {
    "air_only": 35,
    "logger_gap": 30,
    "freeze": 28,
    "no_pulp": 25,
    "dwell": 20,
    "unsettled": 18,
    "excursion": 15,
    "spike": 10,
}


def _worse(left: str, right: str) -> str:
    return left if RANK.get(left, 0) >= RANK.get(right, 0) else right


def _out(temp_c: float, band: Band) -> str | None:
    if temp_c < band.min_c:
        return "low"
    if temp_c > band.max_c:
        return "high"
    return None


def mean_kinetic_temp_c(temps_c: list[float]) -> float | None:
    """USP <1150> mean kinetic temperature from equal-weight samples, °C."""
    if not temps_c:
        return None
    acc = 0.0
    for temp in temps_c:
        kelvin = temp + 273.15
        if kelvin <= 0:
            return None
        acc += math.exp(-MKT_K / kelvin)
    mean_exp = acc / len(temps_c)
    if mean_exp <= 0:
        return None
    return MKT_K / -math.log(mean_exp) - 273.15


@dataclass
class Run:
    side: str
    start: str
    end: str
    minutes: int
    recovered: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "side": self.side,
            "start": self.start,
            "end": self.end,
            "minutes": self.minutes,
            "recovered": self.recovered,
        }


@dataclass
class Point:
    lot_id: str
    at: str
    temp_c: float
    probe: str
    in_band: bool
    settled: bool
    side: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "lot_id": self.lot_id,
            "at": self.at,
            "temp_c": self.temp_c,
            "probe": self.probe,
            "in_band": self.in_band,
            "settled": self.settled,
            "side": self.side,
        }


@dataclass
class Decision:
    lot_id: str
    at: str
    status: str
    reason: str
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "lot_id": self.lot_id,
            "at": self.at,
            "status": self.status,
            "reason": self.reason,
            "notes": list(self.notes),
        }


@dataclass
class LotResult:
    lot_id: str
    sku: str
    band: str
    logger: str
    trailer: str
    status: str
    reason: str
    min_temp: float | None
    max_temp: float | None
    mkt_c: float | None
    minutes_out: int
    longest_run: int
    pulp_c: float | None
    dwell_minutes: int | None
    used_probe: str
    notes: list[str] = field(default_factory=list)
    runs: list[Run] = field(default_factory=list)
    series: list[Point] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "lot_id": self.lot_id,
            "sku": self.sku,
            "band": self.band,
            "logger": self.logger,
            "trailer": self.trailer,
            "status": self.status,
            "reason": self.reason,
            "min_temp": self.min_temp,
            "max_temp": self.max_temp,
            "mkt_c": None if self.mkt_c is None else round(self.mkt_c, 2),
            "minutes_out": self.minutes_out,
            "longest_run": self.longest_run,
            "pulp_c": self.pulp_c,
            "dwell_minutes": self.dwell_minutes,
            "used_probe": self.used_probe,
            "notes": list(self.notes),
            "runs": [item.as_dict() for item in self.runs],
            "series": [item.as_dict() for item in self.series],
        }


@dataclass
class CheckResult:
    desk: dict[str, object]
    status: str
    lots: list[LotResult]
    decisions: list[Decision]
    notes: list[str]
    accepted: int
    held: int
    rejected: int

    @property
    def all_ok(self) -> bool:
        return self.status == "ok"

    def as_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "all_ok": self.all_ok,
            "accepted": self.accepted,
            "held": self.held,
            "rejected": self.rejected,
            "desk": self.desk,
            "lots": [item.as_dict() for item in self.lots],
            "board": [item.as_dict() for item in self.lots],
            "decisions": [item.as_dict() for item in self.decisions],
            "notes": list(self.notes),
        }


def check(ticket: Ticket) -> CheckResult:
    by_id = {lot.lot_id: lot for lot in ticket.lots}
    grouped: dict[str, list[Sample]] = {lot.lot_id: [] for lot in ticket.lots}
    decisions: list[Decision] = []

    for sample in ticket.samples:
        if sample.lot_id not in by_id:
            decisions.append(
                Decision(
                    lot_id=sample.lot_id,
                    at=sample.at,
                    status="reject",
                    reason="unbooked",
                    notes=[f"{sample.lot_id} is not on the board"],
                )
            )
            continue
        grouped[sample.lot_id].append(sample)

    lot_results: list[LotResult] = []
    ticket_status = "ok"
    notes: list[str] = []
    for lot in ticket.lots:
        result = _close_lot(ticket.desk, lot, grouped.get(lot.lot_id, []))
        lot_results.append(result)
        mapped = result.status if result.status != "accept" else "ok"
        ticket_status = _worse(ticket_status, mapped)
        if result.status != "accept":
            notes.append(f"{lot.lot_id}: {result.reason}")
            decisions.append(
                Decision(
                    lot_id=lot.lot_id,
                    at=result.series[-1].at if result.series else "",
                    status=result.status,
                    reason=result.reason,
                    notes=list(result.notes),
                )
            )

    for item in decisions:
        if item.status == "reject" and item.reason == "unbooked":
            ticket_status = "reject"

    accepted = sum(1 for item in lot_results if item.status == "accept")
    held = sum(1 for item in lot_results if item.status == "hold")
    rejected = sum(1 for item in lot_results if item.status == "reject")
    if not notes and ticket_status == "ok":
        notes.append(f"{len(lot_results)} lot(s) in spec")
    return CheckResult(
        desk=ticket.desk.as_dict(),
        status=ticket_status,
        lots=lot_results,
        decisions=decisions,
        notes=notes,
        accepted=accepted,
        held=held,
        rejected=rejected,
    )


def _close_lot(desk: Desk, lot: Lot, samples: list[Sample]) -> LotResult:
    band = lot.band()
    notes: list[str] = []
    findings: list[tuple[str, str]] = []

    if not samples:
        findings.append(("reject", "no_logger"))
        notes.append("No logger samples on this lot")
        return _lot_result(
            lot, band, "reject", "no_logger", notes, [], [], "none", desk
        )

    ordered = sorted(samples, key=lambda item: (parse_hhmm(item.at), item.probe))
    first_minute = parse_hhmm(ordered[0].at)
    settle_cut = first_minute + desk.settle_minutes

    gaps = 0
    for left, right in zip(ordered, ordered[1:]):
        dt = parse_hhmm(right.at) - parse_hhmm(left.at)
        if dt > desk.max_gap_min:
            gaps += 1
            notes.append(
                f"Logger gap {dt} min between {left.at} and {right.at} (max {desk.max_gap_min})"
            )
    if gaps:
        findings.append(("hold", "logger_gap"))

    product = [item for item in ordered if item.probe == "product"]
    air = [item for item in ordered if item.probe == "air"]
    if product:
        series_src = product
        used_probe = "product"
    else:
        series_src = air
        used_probe = "air"
        if desk.product_probe_required:
            findings.append(("hold", "air_only"))
            notes.append("Pharma / product-probe desks need a product probe")

    scoring = [item for item in series_src if parse_hhmm(item.at) >= settle_cut]
    series: list[Point] = []
    for item in ordered:
        minutes = parse_hhmm(item.at)
        settled = minutes >= settle_cut
        side = _out(item.temp_c, band) if item in series_src else None
        series.append(
            Point(
                lot_id=lot.lot_id,
                at=item.at,
                temp_c=item.temp_c,
                probe=item.probe,
                in_band=side is None if item in series_src else True,
                settled=settled,
                side=side if settled and item in series_src else None,
            )
        )

    if not scoring:
        findings.append(("hold", "unsettled"))
        notes.append(
            f"All samples fell inside the {desk.settle_minutes} min settle window"
        )
        return _lot_result(
            lot, band, *_pick(findings, "hold", "unsettled"), notes, [], series, used_probe, desk
        )

    runs = _runs(scoring, band, desk.max_gap_min)
    minutes_out = sum(run.minutes for run in runs)
    longest = max((run.minutes for run in runs), default=0)

    for run in runs:
        label = "warm" if run.side == "high" else "cold"
        if run.minutes >= desk.reject_minutes:
            findings.append(("reject", "excursion"))
            notes.append(
                f"{label.title()} excursion {run.minutes} min {run.start}–{run.end} "
                f"(reject at {desk.reject_minutes})"
            )
        elif run.recovered and run.minutes < desk.grace_minutes:
            findings.append(("hold", "spike"))
            notes.append(
                f"Recovered {label} spike {run.minutes} min {run.start}–{run.end} "
                f"(grace {desk.grace_minutes})"
            )
        else:
            findings.append(("hold", "excursion"))
            recovery = "recovered" if run.recovered else "still out at end of log"
            notes.append(
                f"{label.title()} run {run.minutes} min {run.start}–{run.end} ({recovery})"
            )

    if minutes_out >= desk.cumulative_cap:
        findings.append(("reject", "cumulative"))
        notes.append(
            f"Cumulative {minutes_out} min out of band (cap {desk.cumulative_cap})"
        )

    freeze_hits = [
        item
        for item in scoring
        if band.freeze_c is not None and item.temp_c < band.freeze_c
    ]
    if freeze_hits:
        lowest = min(item.temp_c for item in freeze_hits)
        if band.freeze_is_reject:
            findings.append(("reject", "freeze"))
            notes.append(f"Product probe {lowest:g} °C is below freeze {band.freeze_c:g} °C")
        else:
            findings.append(("hold", "freeze"))
            notes.append(f"Product probe {lowest:g} °C risks freeze at {band.freeze_c:g} °C")

    mkt = mean_kinetic_temp_c([item.temp_c for item in scoring])
    use_mkt = desk.use_mkt or band.use_mkt
    if use_mkt and mkt is not None and mkt > band.max_c:
        findings.append(("reject", "mkt"))
        notes.append(f"MKT {mkt:.2f} °C exceeds band max {band.max_c:g} °C")

    if lot.pulp_c is None:
        if desk.pulp_required:
            findings.append(("hold", "no_pulp"))
            notes.append("Pulp temperature is required on this desk")
    elif _out(lot.pulp_c, band):
        findings.append(("reject", "pulp"))
        notes.append(
            f"Pulp {lot.pulp_c:g} °C is outside {band.min_c:g} to {band.max_c:g} °C"
        )

    if lot.dwell_minutes is not None:
        if lot.dwell_minutes >= desk.dwell_reject:
            findings.append(("reject", "dwell"))
            notes.append(
                f"Dock dwell {lot.dwell_minutes} min (reject at {desk.dwell_reject})"
            )
        elif lot.dwell_minutes >= desk.dwell_hold:
            findings.append(("hold", "dwell"))
            notes.append(
                f"Dock dwell {lot.dwell_minutes} min (hold at {desk.dwell_hold})"
            )

    status, reason = _pick(findings, "accept", "in_spec")
    if status == "accept" and not notes:
        notes.append(f"In spec on {band.name} ({band.min_c:g} to {band.max_c:g} °C)")
    temps = [item.temp_c for item in scoring]
    return LotResult(
        lot_id=lot.lot_id,
        sku=lot.sku,
        band=band.id,
        logger=lot.logger,
        trailer=lot.trailer,
        status=status,
        reason=reason,
        min_temp=min(temps) if temps else None,
        max_temp=max(temps) if temps else None,
        mkt_c=mkt,
        minutes_out=minutes_out,
        longest_run=longest,
        pulp_c=lot.pulp_c,
        dwell_minutes=lot.dwell_minutes,
        used_probe=used_probe,
        notes=notes,
        runs=runs,
        series=series,
    )


def _runs(scoring: list[Sample], band: Band, max_gap_min: int) -> list[Run]:
    points: list[tuple[Sample, str | None, int]] = []
    for index, sample in enumerate(scoring):
        dt = 0
        if index + 1 < len(scoring):
            dt = parse_hhmm(scoring[index + 1].at) - parse_hhmm(sample.at)
            if dt > max_gap_min:
                dt = 0
        points.append((sample, _out(sample.temp_c, band), dt))

    runs: list[Run] = []
    current: Run | None = None
    for sample, side, dt in points:
        if side:
            if current is None or current.side != side:
                if current is not None:
                    runs.append(current)
                current = Run(side=side, start=sample.at, end=sample.at, minutes=0, recovered=False)
            current.end = sample.at
            current.minutes += dt
        elif current is not None:
            current.recovered = True
            runs.append(current)
            current = None
    if current is not None:
        current.recovered = False
        runs.append(current)
    return runs


def _pick(findings: list[tuple[str, str]], default_status: str, default_reason: str) -> tuple[str, str]:
    if not findings:
        return default_status, default_reason
    best_status, best_reason = findings[0]
    for status, reason in findings[1:]:
        if RANK[status] > RANK[best_status]:
            best_status, best_reason = status, reason
            continue
        if status != best_status:
            continue
        table = REJECT_RANK if status == "reject" else HOLD_RANK
        if table.get(reason, 0) > table.get(best_reason, 0):
            best_reason = reason
    return best_status, best_reason


def _lot_result(
    lot: Lot,
    band: Band,
    status: str,
    reason: str,
    notes: list[str],
    runs: list[Run],
    series: list[Point],
    used_probe: str,
    desk: Desk,
) -> LotResult:
    del desk
    scored = [item for item in series if item.settled and item.probe == used_probe]
    temps = [item.temp_c for item in scored]
    return LotResult(
        lot_id=lot.lot_id,
        sku=lot.sku,
        band=band.id,
        logger=lot.logger,
        trailer=lot.trailer,
        status=status,
        reason=reason,
        min_temp=min(temps) if temps else None,
        max_temp=max(temps) if temps else None,
        mkt_c=mean_kinetic_temp_c(temps) if temps else None,
        minutes_out=sum(run.minutes for run in runs),
        longest_run=max((run.minutes for run in runs), default=0),
        pulp_c=lot.pulp_c,
        dwell_minutes=lot.dwell_minutes,
        used_probe=used_probe,
        notes=notes,
        runs=runs,
        series=series,
    )
