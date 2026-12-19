"""Compare ASN expected vs dock counted, stamp OS&D, and fill FIFO dock slots."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .catalog import STATUS_RANK
from .model import Desk, Line, Ticket, _fmt


def to_units(line: Line, qty: int | None) -> int | None:
    return line.units(qty)


def short_tolerance(line: Line, desk: Desk) -> float:
    tightened = line.vendor_watch or desk.watching(line.vendor)
    if not tightened:
        return desk.short_tol_pct
    return round(desk.short_tol_pct / 2.0, 2)


def variance_pct(expected: int, good: int) -> float | None:
    if expected <= 0:
        return None
    return round(100.0 * (good - expected) / expected, 2)


def damage_pct(counted: int, damaged: int) -> float | None:
    if counted <= 0:
        return None
    return round(100.0 * damaged / counted, 2)


def assign_slots(lines: list[Line], slots: int) -> tuple[set[str], set[str]]:
    """FIFO fill. A line that does not fit waits; later smaller lines do not jump it."""
    remaining = slots
    on_dock: set[str] = set()
    waiting: set[str] = set()
    queued = sorted(
        [line for line in lines if line.disposition == "open"],
        key=lambda line: (line.arrived_at, line.line_id),
    )
    blocked = False
    for line in queued:
        if blocked or line.pallets > remaining:
            waiting.add(line.line_id)
            blocked = True
            continue
        on_dock.add(line.line_id)
        remaining -= line.pallets
    return on_dock, waiting


def recommend(status: str) -> str:
    return {
        "match": "receive",
        "watch": "chase",
        "hold": "wait_count",
        "wait": "queue",
        "short": "claim",
        "over": "hold_over",
        "damage": "osd_damage",
        "missing": "claim",
        "blind": "quarantine",
        "late": "escalate",
        "posted": "done",
        "claimed": "done",
    }.get(status, "done")


def _worse(left: str, right: str) -> str:
    return left if STATUS_RANK.get(left, 0) >= STATUS_RANK.get(right, 0) else right


def _pending_stamp(remaining_min: int, watch_min: int) -> str:
    if remaining_min < 0:
        return "late"
    if remaining_min <= watch_min:
        return "watch"
    return "hold"


def classify_variance(line: Line, desk: Desk) -> tuple[str, list[str]]:
    expected = to_units(line, line.expected) or 0
    counted = to_units(line, line.counted)
    damaged = to_units(line, line.damaged) or 0
    notes: list[str] = []
    if counted is None:
        return "hold", notes
    if expected == 0 and counted > 0:
        notes.append(f"{counted} unit(s) on the dock with no ASN qty — quarantine")
        return "blind", notes
    if expected > 0 and counted == 0:
        notes.append(f"ASN {expected} — counted 0, missing")
        return "missing", notes
    good = max(0, counted - damaged)
    dmg = damage_pct(counted, damaged)
    if damaged > 0 and (desk.damage_tol_pct == 0 or (dmg is not None and dmg > desk.damage_tol_pct)):
        notes.append(
            f"{damaged} damaged of {counted} ({dmg:g}%) over damage tol {desk.damage_tol_pct:g}%"
        )
        return "damage", notes
    tol = short_tolerance(line, desk)
    if expected > 0 and good < expected:
        short = round(100.0 * (expected - good) / expected, 2)
        if short > tol:
            notes.append(f"Short {short:g}% (good {good} vs ASN {expected}); tol {tol:g}%")
            return "short", notes
    if expected > 0 and good > expected:
        over = round(100.0 * (good - expected) / expected, 2)
        if over > desk.over_tol_pct:
            notes.append(f"Over {over:g}% (good {good} vs ASN {expected}); tol {desk.over_tol_pct:g}%")
            return "over", notes
    detail = f"good {good} vs ASN {expected}"
    if dmg:
        detail += f", {dmg:g}% damaged inside {desk.damage_tol_pct:g}%"
    notes.append(f"Checks clear ({detail}) — receive")
    return "match", notes


@dataclass
class LineBoard:
    line_id: str
    sku: str
    lot: str
    family: str
    vendor: str
    expected: int
    counted: int | None
    damaged: int
    expected_units: int
    counted_units: int | None
    damaged_units: int
    good_units: int | None
    variance: int | None
    variance_pct: float | None
    damage_pct: float | None
    short_tol_pct: float
    pallets: int
    arrived_at: datetime
    due_at: datetime
    dwell_min: int
    remaining_min: int
    missing: list[str]
    status: str
    action: str
    disposition: str
    on_dock: bool
    uom: str
    pack: int
    seal_ok: bool
    closed_at: datetime | None
    notes: list[str]

    def as_dict(self) -> dict[str, object]:
        return {
            "line_id": self.line_id,
            "sku": self.sku,
            "lot": self.lot,
            "family": self.family,
            "vendor": self.vendor,
            "expected": self.expected,
            "counted": self.counted,
            "damaged": self.damaged,
            "expected_units": self.expected_units,
            "counted_units": self.counted_units,
            "damaged_units": self.damaged_units,
            "good_units": self.good_units,
            "variance": self.variance,
            "variance_pct": self.variance_pct,
            "damage_pct": self.damage_pct,
            "short_tol_pct": self.short_tol_pct,
            "pallets": self.pallets,
            "arrived_at": _fmt(self.arrived_at),
            "due_at": _fmt(self.due_at),
            "dwell_min": self.dwell_min,
            "remaining_min": self.remaining_min,
            "missing": list(self.missing),
            "status": self.status,
            "action": self.action,
            "disposition": self.disposition,
            "on_dock": self.on_dock,
            "uom": self.uom,
            "pack": self.pack,
            "seal_ok": self.seal_ok,
            "closed_at": None if self.closed_at is None else _fmt(self.closed_at),
            "notes": list(self.notes),
        }


@dataclass
class PlanResult:
    desk: dict[str, object]
    lines: list[LineBoard]
    receive_order: list[str]
    chase: list[str]
    claims: list[str]
    overs: list[str]
    damages: list[str]
    blinds: list[str]
    queued: list[str]
    status: str
    reason: str
    match: int
    watch: int
    holds: int
    late: int
    short: int
    over: int
    damage: int
    missing: int
    blind: int
    waiting: int
    open_lines: int
    slots_used: int
    notes: list[str] = field(default_factory=list)

    @property
    def all_ok(self) -> bool:
        return self.status in ("match", "posted")

    def as_dict(self) -> dict[str, object]:
        payload = {
            "status": self.status,
            "all_ok": self.all_ok,
            "reason": self.reason,
            "match": self.match,
            "watch": self.watch,
            "holds": self.holds,
            "late": self.late,
            "short": self.short,
            "over": self.over,
            "damage": self.damage,
            "missing": self.missing,
            "blind": self.blind,
            "waiting": self.waiting,
            "open_lines": self.open_lines,
            "slots_used": self.slots_used,
            "receive_order": list(self.receive_order),
            "chase": list(self.chase),
            "claims": list(self.claims),
            "overs": list(self.overs),
            "damages": list(self.damages),
            "blinds": list(self.blinds),
            "queued": list(self.queued),
            "desk": self.desk,
            "lines": [line.as_dict() for line in self.lines],
            "board": [line.as_dict() for line in self.lines],
            "notes": list(self.notes),
        }
        return payload


def _clock_line(line: Line, desk: Desk, waiting: bool) -> LineBoard:
    dwell_min = int(round((desk.as_of - line.arrived_at).total_seconds() / 60.0))
    remaining_min = desk.receive_sla_min - dwell_min
    due_at = line.arrived_at + timedelta(minutes=desk.receive_sla_min)
    expected_u = to_units(line, line.expected) or 0
    counted_u = to_units(line, line.counted)
    damaged_u = to_units(line, line.damaged) or 0
    good_u = None if counted_u is None else max(0, counted_u - damaged_u)
    variance = None if good_u is None else good_u - expected_u
    var_pct = None if good_u is None else variance_pct(expected_u, good_u)
    dmg_pct = None if counted_u is None else damage_pct(counted_u, damaged_u)
    tol = short_tolerance(line, desk)
    missing: list[str] = []
    notes: list[str] = []

    if line.disposition == "posted":
        status = "posted"
        notes.append(f"Posted at {_fmt(line.closed_at)}" if line.closed_at else "Posted")
    elif line.disposition == "claimed":
        status = "claimed"
        notes.append(f"Claimed at {_fmt(line.closed_at)}" if line.closed_at else "Claimed")
    elif counted_u is None:
        if not line.seal_ok:
            missing.append("seal")
        missing.append("count")
        status = _pending_stamp(remaining_min, desk.watch_min)
        notes.append("Still missing " + ", ".join(missing))
        if status == "late":
            notes.append(f"Receive SLA was {-remaining_min} min ago")
        elif status == "watch":
            notes.append(f"{remaining_min} min left on the {desk.receive_sla_min} min SLA")
        else:
            notes.append(f"{remaining_min} min remain on the receive clock")
    else:
        status, var_notes = classify_variance(line, desk)
        notes.extend(var_notes)
        if status == "match" and not line.seal_ok:
            status = "hold"
            missing.append("seal")
            notes.append("Seal exception — hold until the seal clears")
        elif not line.seal_ok and status in ("watch", "hold", "late"):
            missing.append("seal")

    if waiting and status in ("match", "watch", "hold", "late"):
        status = "wait"
        notes.append(f"Waiting for a dock slot ({line.pallets} pallet(s); dock holds {desk.slots})")

    action = recommend(status)
    if status == "hold" and "seal" in missing and "count" not in missing:
        action = "wait_seal"
    return LineBoard(
        line_id=line.line_id,
        sku=line.sku,
        lot=line.lot,
        family=line.family,
        vendor=line.vendor,
        expected=line.expected,
        counted=line.counted,
        damaged=line.damaged,
        expected_units=expected_u,
        counted_units=counted_u,
        damaged_units=damaged_u,
        good_units=good_u,
        variance=variance,
        variance_pct=var_pct,
        damage_pct=dmg_pct,
        short_tol_pct=tol,
        pallets=line.pallets,
        arrived_at=line.arrived_at,
        due_at=due_at,
        dwell_min=dwell_min,
        remaining_min=remaining_min,
        missing=missing,
        status=status,
        action=action,
        disposition=line.disposition,
        on_dock=not waiting and line.disposition == "open",
        uom=line.uom,
        pack=line.pack,
        seal_ok=line.seal_ok,
        closed_at=line.closed_at,
        notes=notes,
    )


def run_plan(ticket: Ticket) -> PlanResult:
    _on_dock, waiting = assign_slots(ticket.lines, ticket.desk.slots)
    clocks = [
        _clock_line(line, ticket.desk, waiting=line.line_id in waiting)
        for line in ticket.lines
    ]
    open_lines = [line for line in clocks if line.disposition == "open"]
    receive_order = [
        line.line_id
        for line in sorted(
            [line for line in open_lines if line.action == "receive"],
            key=lambda line: (line.arrived_at, line.line_id),
        )
    ]
    chase = [
        line.line_id
        for line in sorted(
            [line for line in open_lines if line.status in ("watch", "late")],
            key=lambda line: (line.remaining_min, line.line_id),
        )
    ]
    claims = [line.line_id for line in open_lines if line.status in ("short", "missing")]
    overs = [line.line_id for line in open_lines if line.status == "over"]
    damages = [line.line_id for line in open_lines if line.status == "damage"]
    blinds = [line.line_id for line in open_lines if line.status == "blind"]
    queued = [line.line_id for line in open_lines if line.status == "wait"]

    if not open_lines:
        board_status = "posted"
        reason = "dock_cleared"
    else:
        board_status = "match"
        for line in open_lines:
            board_status = _worse(board_status, line.status)
        reason = {
            "late": "receive_overdue",
            "blind": "unexpected_sku",
            "missing": "missing_claim",
            "damage": "osd_damage",
            "over": "over_hold",
            "short": "short_claim",
            "wait": "slot_wait",
            "hold": "pending_count",
            "watch": "sla_window",
            "match": "receive",
        }.get(board_status, board_status)
        if board_status == "hold" and any(
            line.status == "hold" and "seal" in line.missing and "count" not in line.missing
            for line in open_lines
        ) and not any(
            line.status == "hold" and "count" in line.missing for line in open_lines
        ):
            reason = "pending_seal"

    notes = [note for line in clocks for note in line.notes]
    if receive_order:
        notes.append("Receive first: " + " → ".join(receive_order))
    elif not open_lines:
        notes.append("No open lines on the dock")
    elif not receive_order and any(line.status in ("hold", "watch") for line in open_lines):
        notes.append("Open lines still waiting on a count or seal — nothing to post")

    return PlanResult(
        desk=ticket.desk.as_dict(),
        lines=clocks,
        receive_order=receive_order,
        chase=chase,
        claims=claims,
        overs=overs,
        damages=damages,
        blinds=blinds,
        queued=queued,
        status=board_status,
        reason=reason,
        match=sum(1 for line in open_lines if line.status == "match"),
        watch=sum(1 for line in open_lines if line.status == "watch"),
        holds=sum(1 for line in open_lines if line.status == "hold"),
        late=sum(1 for line in open_lines if line.status == "late"),
        short=sum(1 for line in open_lines if line.status == "short"),
        over=sum(1 for line in open_lines if line.status == "over"),
        damage=sum(1 for line in open_lines if line.status == "damage"),
        missing=sum(1 for line in open_lines if line.status == "missing"),
        blind=sum(1 for line in open_lines if line.status == "blind"),
        waiting=sum(1 for line in open_lines if line.status == "wait"),
        open_lines=len(open_lines),
        slots_used=sum(line.pallets for line in clocks if line.on_dock),
        notes=notes,
    )
