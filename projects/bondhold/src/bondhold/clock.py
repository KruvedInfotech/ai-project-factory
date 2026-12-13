"""Count last-free day, duty at risk, storage, and the pull-first board."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from .catalog import STATUS_RANK
from .model import Desk, Lot, Ticket


def add_years(day: date, years: int) -> date:
    """Add calendar years. Feb 29 rolls to Feb 28 on a non-leap target year."""
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return day.replace(year=day.year + years, month=2, day=28)


def last_free_day(admitted: date, *, days: int, years: int) -> date:
    """Last day the lot may still be withdrawn on time.

    Year clocks use the anniversary (import 1 Mar 2022 → LFD 1 Mar 2027).
    Day clocks add the full window (IT received 1 Dec → LFD 31 Dec for 30 days).
    """
    cursor = admitted
    if years:
        cursor = add_years(cursor, years)
    if days:
        cursor = cursor + timedelta(days=days)
    return cursor


def storage_charge_days(admitted: date, free_days: int, through: date) -> int:
    """Calendar days in (storage LFD, through]. Admission day is free day 1."""
    if through < admitted:
        return 0
    if free_days <= 0:
        storage_lfd = admitted - timedelta(days=1)
    else:
        storage_lfd = admitted + timedelta(days=free_days - 1)
    if through <= storage_lfd:
        return 0
    return (through - storage_lfd).days


def lot_status(days_remaining: int, watch_days: int, holds: tuple[str, ...], disposition: str) -> str:
    if disposition != "in_bond":
        return "closed"
    if days_remaining < 0:
        return "expired"
    if holds:
        return "hold"
    if days_remaining <= watch_days:
        return "watch"
    return "ok"


def recommend(
    status: str,
    holds: tuple[str, ...],
    disposition: str,
    duty_at_risk: float,
    allow_consumption: bool,
) -> str:
    if disposition != "in_bond":
        return disposition
    if holds:
        return "blocked"
    if status == "expired":
        return "file_now"
    if status == "watch":
        if not allow_consumption:
            return "export"
        return "export" if duty_at_risk > 0 else "consume"
    return "wait"


def _worse(left: str, right: str) -> str:
    return left if STATUS_RANK.get(left, 0) >= STATUS_RANK.get(right, 0) else right


@dataclass
class LotClock:
    lot_id: str
    entry_no: str
    sku: str
    origin: str
    admitted_on: date
    lfd: date
    days_remaining: int
    status: str
    action: str
    holds: list[str]
    disposition: str
    extensions: int
    pallets: int
    pieces: int
    value_usd: float
    duty_rate: float
    duty_usd: float
    duty_at_risk: float
    storage_days: int
    storage_usd: float
    closed_on: date | None
    notes: list[str]

    def as_dict(self) -> dict[str, object]:
        return {
            "lot_id": self.lot_id,
            "entry_no": self.entry_no,
            "sku": self.sku,
            "origin": self.origin or None,
            "admitted_on": self.admitted_on.isoformat(),
            "lfd": self.lfd.isoformat(),
            "days_remaining": self.days_remaining,
            "status": self.status,
            "action": self.action,
            "holds": list(self.holds),
            "disposition": self.disposition,
            "extensions": self.extensions,
            "pallets": self.pallets,
            "pieces": self.pieces,
            "value_usd": round(self.value_usd, 2),
            "duty_rate": self.duty_rate,
            "duty_usd": round(self.duty_usd, 2),
            "duty_at_risk": round(self.duty_at_risk, 2),
            "storage_days": self.storage_days,
            "storage_usd": round(self.storage_usd, 2),
            "closed_on": None if self.closed_on is None else self.closed_on.isoformat(),
            "notes": list(self.notes),
        }


@dataclass
class ClockResult:
    desk: dict[str, object]
    lots: list[LotClock]
    pull_order: list[str]
    blocked: list[str]
    status: str
    reason: str
    duty_at_risk: float
    storage_usd: float
    expired: int
    watch: int
    holds: int
    open_lots: int
    notes: list[str] = field(default_factory=list)

    @property
    def all_ok(self) -> bool:
        return self.status == "ok"

    def as_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "all_ok": self.all_ok,
            "reason": self.reason,
            "duty_at_risk": round(self.duty_at_risk, 2),
            "storage_usd": round(self.storage_usd, 2),
            "expired": self.expired,
            "watch": self.watch,
            "holds": self.holds,
            "open_lots": self.open_lots,
            "pull_order": list(self.pull_order),
            "blocked": list(self.blocked),
            "desk": self.desk,
            "lots": [lot.as_dict() for lot in self.lots],
            "board": [lot.as_dict() for lot in self.lots],
            "notes": list(self.notes),
        }


def _clock_lot(lot: Lot, desk: Desk) -> LotClock:
    years = desk.dwell_years + lot.extensions
    lfd = last_free_day(lot.admitted_on, days=desk.dwell_days, years=years)
    days_remaining = (lfd - desk.as_of).days
    through = lot.closed_on if lot.closed_on is not None else desk.as_of
    storage_days = storage_charge_days(lot.admitted_on, desk.free_storage_days, through)
    storage_usd = round(storage_days * desk.daily_storage_usd * lot.pallets, 2)
    duty_usd = round(lot.value_usd * lot.duty_rate, 2)
    open_status = lot_status(days_remaining, desk.watch_days, lot.holds, lot.status)
    in_bond = lot.status == "in_bond"
    duty_at_risk = round(duty_usd * desk.bond_factor, 2) if in_bond else 0.0
    action = recommend(open_status, lot.holds, lot.status, duty_at_risk, desk.allow_consumption)
    notes = _lot_notes(lot, desk, lfd, days_remaining, open_status, duty_at_risk)
    return LotClock(
        lot_id=lot.lot_id,
        entry_no=lot.entry_no,
        sku=lot.sku,
        origin=lot.origin,
        admitted_on=lot.admitted_on,
        lfd=lfd,
        days_remaining=days_remaining,
        status=open_status,
        action=action,
        holds=list(lot.holds),
        disposition=lot.status,
        extensions=lot.extensions,
        pallets=lot.pallets,
        pieces=lot.pieces,
        value_usd=lot.value_usd,
        duty_rate=lot.duty_rate,
        duty_usd=duty_usd,
        duty_at_risk=duty_at_risk,
        storage_days=storage_days,
        storage_usd=storage_usd,
        closed_on=lot.closed_on,
        notes=notes,
    )


def _lot_notes(
    lot: Lot,
    desk: Desk,
    lfd: date,
    days_remaining: int,
    status: str,
    duty_at_risk: float,
) -> list[str]:
    notes: list[str] = []
    if lot.extensions:
        notes.append(f"{lot.extensions} TIB extension(s) on the clock")
    if status == "expired":
        notes.append(f"Past LFD {lfd.isoformat()}; file consumption, export, or destruction")
    elif status == "watch":
        word = "day" if days_remaining == 1 else "days"
        notes.append(f"{days_remaining} {word} to LFD {lfd.isoformat()}")
    elif status == "hold":
        notes.append(f"{days_remaining} days remain; hold still blocks withdrawal")
    elif status == "ok":
        notes.append(f"{days_remaining} days remain; LFD {lfd.isoformat()}")
    else:
        closed = lot.closed_on.isoformat() if lot.closed_on else "—"
        notes.append(f"Closed {lot.status} on {closed}")
    if lot.holds:
        notes.append("Hold " + ", ".join(lot.holds) + " blocks the pull board")
    if not desk.allow_consumption and lot.status == "in_bond":
        notes.append("Consumption is not allowed on this clock — export or destroy")
    if duty_at_risk > 0 and lot.status == "in_bond":
        factor = "" if desk.bond_factor == 1 else f" (bond factor {desk.bond_factor:g}×)"
        notes.append(f"Duty at risk ${duty_at_risk:,.2f}{factor}")
    return notes


def run_clock(ticket: Ticket) -> ClockResult:
    clocks = [_clock_lot(lot, ticket.desk) for lot in ticket.lots]
    open_lots = [lot for lot in clocks if lot.status != "closed"]
    blocked = [lot.lot_id for lot in open_lots if lot.action == "blocked"]
    pullable = [lot for lot in open_lots if lot.action != "blocked"]
    pullable.sort(key=lambda lot: (lot.days_remaining, -lot.duty_at_risk, lot.lot_id))
    pull_order = [lot.lot_id for lot in pullable]

    board_status = "ok"
    reason = "inside_free"
    for lot in open_lots:
        board_status = _worse(board_status, lot.status)
    if board_status == "expired":
        reason = "past_lfd"
    elif board_status == "hold":
        reason = "exam_hold"
    elif board_status == "watch":
        reason = "watch_window"
    elif not open_lots:
        reason = "floor_cleared"

    notes = [note for lot in clocks for note in lot.notes]
    if pull_order:
        notes.append("Pull first: " + " → ".join(pull_order))
    elif blocked and not pull_order:
        notes.append("Every open lot is on hold — nothing to pull")
    elif not open_lots:
        notes.append("No open bonded lots")

    expired = sum(1 for lot in open_lots if lot.status == "expired")
    watch = sum(1 for lot in open_lots if lot.status == "watch")
    holds = sum(1 for lot in open_lots if lot.status == "hold")
    return ClockResult(
        desk=ticket.desk.as_dict(),
        lots=clocks,
        pull_order=pull_order,
        blocked=blocked,
        status=board_status,
        reason=reason,
        duty_at_risk=round(sum(lot.duty_at_risk for lot in clocks), 2),
        storage_usd=round(sum(lot.storage_usd for lot in clocks), 2),
        expired=expired,
        watch=watch,
        holds=holds,
        open_lots=len(open_lots),
        notes=notes,
    )
