"""Count hold clocks, defect gates, evidence, pad slots, and the putaway-first board."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .catalog import STATUS_RANK
from .model import Desk, Lot, Ticket, _fmt


INSPECT_REASONS = ("spot_check", "damage_claim", "vendor_watch")


def required_sample(lot: Lot, desk: Desk) -> int:
    tightened = lot.hold_reason == "vendor_watch" or lot.vendor_watch or desk.watching(lot.vendor)
    base = desk.min_sample * (2 if tightened else 1)
    return min(base, lot.lot_size)


def inspect_required(lot: Lot, desk: Desk) -> bool:
    return lot.hold_reason in INSPECT_REASONS or lot.vendor_watch or desk.watching(lot.vendor)


def defect_pct(lot: Lot) -> float | None:
    if lot.inspected_n <= 0:
        return None
    return round(100.0 * lot.defects / lot.inspected_n, 2)


def temp_out_of_window(lot: Lot) -> bool:
    spec = lot.family_spec()
    if spec.temp_min_c is None or spec.temp_max_c is None or lot.receipt_c is None:
        return False
    return lot.receipt_c < spec.temp_min_c or lot.receipt_c > spec.temp_max_c


def missing_evidence(lot: Lot, desk: Desk) -> list[str]:
    missing: list[str] = []
    spec = lot.family_spec()
    if lot.hold_reason == "pending_coa" and not lot.coa:
        missing.append("coa")
    if lot.hold_reason == "lab" and not lot.lab_clear:
        missing.append("lab_clear")
    if lot.hold_reason == "damage_claim" and not lot.photo:
        missing.append("photo")
    if lot.hold_reason == "temp_abuse" and lot.receipt_c is None:
        missing.append("receipt_c")
    if spec.temp_min_c is not None and lot.receipt_c is None:
        if "receipt_c" not in missing:
            missing.append("receipt_c")
    if inspect_required(lot, desk) and lot.inspected_n < required_sample(lot, desk):
        missing.append("sample")
    return missing


def assign_slots(lots: list[Lot], slots: int) -> tuple[set[str], set[str]]:
    """FIFO fill. A lot that does not fit waits; later smaller lots do not jump it."""
    remaining = slots
    on_pad: set[str] = set()
    waiting: set[str] = set()
    queued = sorted(
        [lot for lot in lots if lot.disposition == "open"],
        key=lambda lot: (lot.received_at, lot.lot_id),
    )
    blocked = False
    for lot in queued:
        if blocked or lot.pallets > remaining:
            waiting.add(lot.lot_id)
            blocked = True
            continue
        on_pad.add(lot.lot_id)
        remaining -= lot.pallets
    return on_pad, waiting


def recommend(status: str, dump: bool) -> str:
    if status == "release":
        return "putaway"
    if status == "watch":
        return "chase"
    if status == "hold":
        return "wait_check"
    if status == "wait":
        return "queue"
    if status == "quarantine":
        return "sort_100"
    if status == "late":
        return "escalate"
    if status == "reject":
        return "dump" if dump else "return_vendor"
    return "done"


def _worse(left: str, right: str) -> str:
    return left if STATUS_RANK.get(left, 0) >= STATUS_RANK.get(right, 0) else right


def _pending_stamp(remaining_min: int, watch_min: int) -> str:
    if remaining_min < 0:
        return "late"
    if remaining_min <= watch_min:
        return "watch"
    return "hold"


@dataclass
class LotBoard:
    lot_id: str
    sku: str
    family: str
    vendor: str
    hold_reason: str
    lot_size: int
    pallets: int
    received_at: datetime
    due_at: datetime
    hold_min: int
    remaining_min: int
    inspected_n: int
    defects: int
    critical: int
    defect_pct: float | None
    required_sample: int
    receipt_c: float | None
    missing: list[str]
    status: str
    action: str
    disposition: str
    on_pad: bool
    dump: bool
    closed_at: datetime | None
    notes: list[str]

    def as_dict(self) -> dict[str, object]:
        return {
            "lot_id": self.lot_id,
            "sku": self.sku,
            "family": self.family,
            "vendor": self.vendor,
            "hold_reason": self.hold_reason,
            "lot_size": self.lot_size,
            "pallets": self.pallets,
            "received_at": _fmt(self.received_at),
            "due_at": _fmt(self.due_at),
            "hold_min": self.hold_min,
            "remaining_min": self.remaining_min,
            "inspected_n": self.inspected_n,
            "defects": self.defects,
            "critical": self.critical,
            "defect_pct": self.defect_pct,
            "required_sample": self.required_sample,
            "receipt_c": self.receipt_c,
            "missing": list(self.missing),
            "status": self.status,
            "action": self.action,
            "disposition": self.disposition,
            "on_pad": self.on_pad,
            "dump": self.dump,
            "closed_at": None if self.closed_at is None else _fmt(self.closed_at),
            "notes": list(self.notes),
        }


@dataclass
class PlanResult:
    desk: dict[str, object]
    lots: list[LotBoard]
    release_order: list[str]
    chase: list[str]
    sort: list[str]
    returns: list[str]
    queued: list[str]
    status: str
    reason: str
    release: int
    watch: int
    holds: int
    late: int
    quarantine: int
    reject: int
    waiting: int
    open_lots: int
    slots_used: int
    notes: list[str] = field(default_factory=list)

    @property
    def all_ok(self) -> bool:
        return self.status == "release" or self.status == "released"

    def as_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "all_ok": self.all_ok,
            "reason": self.reason,
            "release": self.release,
            "watch": self.watch,
            "holds": self.holds,
            "late": self.late,
            "quarantine": self.quarantine,
            "reject": self.reject,
            "waiting": self.waiting,
            "open_lots": self.open_lots,
            "slots_used": self.slots_used,
            "release_order": list(self.release_order),
            "chase": list(self.chase),
            "sort": list(self.sort),
            "returns": list(self.returns),
            "queued": list(self.queued),
            "desk": self.desk,
            "lots": [lot.as_dict() for lot in self.lots],
            "board": [lot.as_dict() for lot in self.lots],
            "notes": list(self.notes),
        }


def _clock_lot(lot: Lot, desk: Desk, waiting: bool) -> LotBoard:
    hold_min = int(round((desk.as_of - lot.received_at).total_seconds() / 60.0))
    remaining_min = desk.hold_sla_min - hold_min
    due_at = lot.received_at + timedelta(minutes=desk.hold_sla_min)
    sample = required_sample(lot, desk)
    pct = defect_pct(lot)
    missing = missing_evidence(lot, desk)
    dump = False
    notes: list[str] = []

    if lot.disposition == "released":
        status = "released"
        notes.append(f"Released at {_fmt(lot.closed_at)}" if lot.closed_at else "Released")
    elif lot.disposition == "rejected":
        status = "rejected"
        notes.append(f"Rejected at {_fmt(lot.closed_at)}" if lot.closed_at else "Rejected")
    elif lot.critical > 0:
        status = "reject"
        notes.append(f"{lot.critical} critical defect(s) — return to vendor")
    elif temp_out_of_window(lot):
        status = "reject"
        dump = True
        spec = lot.family_spec()
        notes.append(
            f"Receipt {lot.receipt_c:g}°C is outside {spec.temp_min_c:g}–{spec.temp_max_c:g}°C — dump"
        )
    elif hold_min > desk.max_hold_min and lot.family_spec().clock_fail == "dump":
        status = "reject"
        dump = True
        notes.append(
            f"On hold {hold_min} min; max hold is {desk.max_hold_min} min — dump"
        )
    elif pct is not None and pct >= desk.reject_pct:
        status = "reject"
        notes.append(f"Defect rate {pct:g}% ≥ reject {desk.reject_pct:g}% — return to vendor")
    elif pct is not None and pct > desk.accept_pct:
        status = "quarantine"
        notes.append(
            f"Defect rate {pct:g}% is between accept {desk.accept_pct:g}% and "
            f"reject {desk.reject_pct:g}% — 100% sort"
        )
    elif lot.hold_reason == "label_mismatch" and not lot.relabel:
        status = "quarantine"
        notes.append("Label mismatch — quarantine until relabel")
    elif missing:
        status = _pending_stamp(remaining_min, desk.watch_min)
        notes.append("Still missing " + ", ".join(missing))
        if status == "late":
            notes.append(f"Hold SLA was {-remaining_min} min ago")
        elif status == "watch":
            notes.append(f"{remaining_min} min left on the {desk.hold_sla_min} min SLA")
        else:
            notes.append(f"{remaining_min} min remain on the hold clock")
    else:
        status = "release"
        detail = f"{lot.inspected_n}/{sample} sampled"
        if pct is not None:
            detail += f", {pct:g}% defects"
        notes.append(f"Checks clear ({detail}) — putaway")

    if waiting and status in ("hold", "watch", "late", "release"):
        status = "wait"
        notes.append(f"Waiting for a pad slot ({lot.pallets} pallet(s); pad holds {desk.slots})")

    action = recommend(status, dump)
    return LotBoard(
        lot_id=lot.lot_id,
        sku=lot.sku,
        family=lot.family,
        vendor=lot.vendor,
        hold_reason=lot.hold_reason,
        lot_size=lot.lot_size,
        pallets=lot.pallets,
        received_at=lot.received_at,
        due_at=due_at,
        hold_min=hold_min,
        remaining_min=remaining_min,
        inspected_n=lot.inspected_n,
        defects=lot.defects,
        critical=lot.critical,
        defect_pct=pct,
        required_sample=sample,
        receipt_c=lot.receipt_c,
        missing=missing,
        status=status,
        action=action,
        disposition=lot.disposition,
        on_pad=not waiting and lot.disposition == "open",
        dump=dump,
        closed_at=lot.closed_at,
        notes=notes,
    )


def run_plan(ticket: Ticket) -> PlanResult:
    _on_pad, waiting = assign_slots(ticket.lots, ticket.desk.slots)
    clocks = [
        _clock_lot(lot, ticket.desk, waiting=lot.lot_id in waiting)
        for lot in ticket.lots
    ]
    open_lots = [lot for lot in clocks if lot.disposition == "open"]
    release_order = [
        lot.lot_id
        for lot in sorted(
            [lot for lot in open_lots if lot.action == "putaway"],
            key=lambda lot: (lot.received_at, lot.lot_id),
        )
    ]
    chase = [
        lot.lot_id
        for lot in sorted(
            [lot for lot in open_lots if lot.status in ("watch", "late")],
            key=lambda lot: (lot.remaining_min, lot.lot_id),
        )
    ]
    sort = [lot.lot_id for lot in open_lots if lot.status == "quarantine"]
    returns = [lot.lot_id for lot in open_lots if lot.status == "reject"]
    queued = [lot.lot_id for lot in open_lots if lot.status == "wait"]

    if not open_lots:
        board_status = "released"
        reason = "pad_cleared"
    else:
        board_status = "release"
        for lot in open_lots:
            board_status = _worse(board_status, lot.status)
        reason = {
            "reject": "quality_fail",
            "late": "hold_overdue",
            "quarantine": "sort_required",
            "wait": "slot_wait",
            "hold": "pending_check",
            "watch": "sla_window",
            "release": "putaway",
        }.get(board_status, board_status)

    notes = [note for lot in clocks for note in lot.notes]
    if release_order:
        notes.append("Putaway first: " + " → ".join(release_order))
    elif not open_lots:
        notes.append("No lots on the pad")
    elif not release_order and any(lot.status == "hold" for lot in open_lots):
        notes.append("Open lots still waiting on evidence — nothing to putaway")

    return PlanResult(
        desk=ticket.desk.as_dict(),
        lots=clocks,
        release_order=release_order,
        chase=chase,
        sort=sort,
        returns=returns,
        queued=queued,
        status=board_status,
        reason=reason,
        release=sum(1 for lot in open_lots if lot.status == "release"),
        watch=sum(1 for lot in open_lots if lot.status == "watch"),
        holds=sum(1 for lot in open_lots if lot.status == "hold"),
        late=sum(1 for lot in open_lots if lot.status == "late"),
        quarantine=sum(1 for lot in open_lots if lot.status == "quarantine"),
        reject=sum(1 for lot in open_lots if lot.status == "reject"),
        waiting=sum(1 for lot in open_lots if lot.status == "wait"),
        open_lots=len(open_lots),
        slots_used=sum(lot.pallets for lot in clocks if lot.on_pad),
        notes=notes,
    )
