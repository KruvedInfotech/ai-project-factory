"""Stamp short-pick lines and fill FIFO replen-walker slots."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .catalog import CLASS_RANK, STATUS_RANK
from .model import Desk, Line, Ticket, _fmt


def to_units(line: Line, qty: int | None) -> int | None:
    return line.units(qty)


def short_units(line: Line) -> int:
    ordered = to_units(line, line.ordered) or 0
    picked = to_units(line, line.picked) or 0
    return max(0, ordered - picked)


def is_hot(line: Line, desk: Desk) -> bool:
    return line.hot_sku or desk.watching(line.sku)


def is_vip(line: Line) -> bool:
    return line.customer_class in ("priority", "sla")


def must_count(line: Line, desk: Desk) -> bool:
    if line.reason in ("system_vs_physical", "wrong_lot"):
        return True
    if line.reason == "empty_face" and line.face_on_hand > 0 and desk.count_on_empty:
        return True
    return False


def can_wait(line: Line, desk: Desk, remaining_min: int) -> bool:
    eta = line.replen_eta_min
    if eta is None:
        return False
    if remaining_min < 0:
        return False
    if remaining_min <= desk.watch_min:
        return False
    if eta > desk.wait_min:
        return False
    return remaining_min >= eta


def recommend(status: str, queued: bool = False) -> str:
    if status == "wait" and queued:
        return "queue"
    return {
        "clear": "done",
        "fill": "replen_pick",
        "sub": "substitute",
        "wait": "wait_replen",
        "split": "split_backorder",
        "count": "freeze_count",
        "drop": "short_ship",
        "escalate": "supervisor",
        "filled": "done",
        "dropped": "done",
        "counted": "done",
    }.get(status, "done")


def _worse(left: str, right: str) -> str:
    return left if STATUS_RANK.get(left, 0) >= STATUS_RANK.get(right, 0) else right


def _no_path_stamp(line: Line, desk: Desk, remaining_min: int, notes: list[str]) -> str:
    """SPLIT, ESCALATE, or DROP when fill / wait / sub are off the table."""
    vip = is_vip(line)
    hot = is_hot(line, desk)
    if remaining_min < 0:
        notes.append(f"Cutoff was {-remaining_min} min ago")
    if line.picked > 0 and desk.allow_split and not (vip and remaining_min <= desk.watch_min and remaining_min >= 0):
        notes.append(
            f"Ship {to_units(line, line.picked)} of {to_units(line, line.ordered)} and backorder the short"
        )
        return "split"
    if vip or hot or not desk.drop_ok:
        why = []
        if vip:
            why.append(f"{line.customer_class} customer")
        if hot:
            why.append("hot SKU")
        if not desk.drop_ok:
            why.append(f"{desk.mode} floor will not drop")
        notes.append("Escalate — " + ", ".join(why) if why else "Escalate")
        return "escalate"
    notes.append("No fill, wait, or substitute — short-ship the rest")
    return "drop"


def classify_line(line: Line, desk: Desk) -> tuple[str, list[str]]:
    notes: list[str] = []
    remaining_min = int(round((line.cutoff_at - desk.as_of).total_seconds() / 60.0))
    ordered_u = to_units(line, line.ordered) or 0
    picked_u = to_units(line, line.picked) or 0
    short = short_units(line)
    reserve_u = to_units(line, line.reserve_qty) or 0
    sub_u = to_units(line, line.substitute_qty) or 0

    if line.disposition == "filled":
        notes.append(f"Filled at {_fmt(line.closed_at)}" if line.closed_at else "Filled")
        return "filled", notes
    if line.disposition == "dropped":
        notes.append(f"Dropped at {_fmt(line.closed_at)}" if line.closed_at else "Dropped")
        return "dropped", notes
    if line.disposition == "counted":
        notes.append(f"Counted at {_fmt(line.closed_at)}" if line.closed_at else "Counted")
        return "counted", notes

    if picked_u >= ordered_u:
        notes.append(f"Picked {picked_u} of {ordered_u} — clear")
        return "clear", notes

    if must_count(line, desk):
        if line.reason == "wrong_lot":
            notes.append("Wrong lot in the pick face — freeze and cycle-count")
        elif line.reason == "system_vs_physical":
            notes.append(
                f"System face {to_units(line, line.face_on_hand)} vs picker short — freeze and cycle-count"
            )
        else:
            notes.append(
                f"Empty face still shows system {to_units(line, line.face_on_hand)} — freeze and cycle-count"
            )
        return "count", notes

    if remaining_min < 0:
        return _no_path_stamp(line, desk, remaining_min, notes), notes

    if reserve_u >= short:
        notes.append(
            f"Reserve {reserve_u} covers short {short} — replen then finish the pick"
        )
        return "fill", notes

    if can_wait(line, desk, remaining_min):
        notes.append(
            f"Replen ETA {line.replen_eta_min} min inside {desk.wait_min} min wait "
            f"({remaining_min} min to cutoff) — hold the line"
        )
        return "wait", notes

    if desk.allow_sub and line.substitute_sku and sub_u >= short:
        notes.append(
            f"Substitute {line.substitute_sku} qty {sub_u} covers short {short}"
        )
        return "sub", notes

    if reserve_u:
        notes.append(f"Reserve {reserve_u} does not cover short {short}")
    if line.replen_eta_min is not None and not can_wait(line, desk, remaining_min):
        if remaining_min <= desk.watch_min:
            notes.append(
                f"ETA {line.replen_eta_min} min is too close to cutoff "
                f"({remaining_min} min left, watch {desk.watch_min} min)"
            )
        elif line.replen_eta_min > desk.wait_min:
            notes.append(
                f"ETA {line.replen_eta_min} min is outside the {desk.wait_min} min wait window"
            )
        else:
            notes.append(f"ETA {line.replen_eta_min} min would miss cutoff in {remaining_min} min")
    if line.substitute_sku and not desk.allow_sub:
        notes.append(f"{desk.mode} floor does not substitute")
    elif line.substitute_sku and sub_u < short:
        notes.append(f"Substitute {line.substitute_sku} qty {sub_u} does not cover short {short}")

    return _no_path_stamp(line, desk, remaining_min, notes), notes


def assign_slots(lines: list[Line], clocks: list[LineBoard], slots: int) -> tuple[set[str], set[str]]:
    """Soonest cutoff, then VIP, then line id. A line that does not fit waits; later lines do not jump it."""
    by_id = {line.line_id: line for line in lines}
    remaining = slots
    on_replen: set[str] = set()
    waiting: set[str] = set()
    queued = sorted(
        [clock for clock in clocks if clock.status == "fill" and clock.disposition == "open"],
        key=lambda clock: (
            clock.cutoff_at,
            -CLASS_RANK.get(by_id[clock.line_id].customer_class, 0),
            clock.line_id,
        ),
    )
    blocked = False
    for clock in queued:
        line = by_id[clock.line_id]
        if blocked or line.walkers > remaining:
            waiting.add(line.line_id)
            blocked = True
            continue
        on_replen.add(line.line_id)
        remaining -= line.walkers
    return on_replen, waiting


@dataclass
class LineBoard:
    line_id: str
    order_id: str
    sku: str
    family: str
    customer: str
    customer_class: str
    ordered: int
    picked: int
    ordered_units: int
    picked_units: int
    short_units: int
    face_on_hand: int
    reserve_qty: int
    reserve_units: int
    replen_eta_min: int | None
    substitute_sku: str
    substitute_qty: int
    walkers: int
    cutoff_at: datetime
    picked_at: datetime
    remaining_min: int
    reason: str
    missing: list[str]
    status: str
    action: str
    disposition: str
    on_replen: bool
    uom: str
    pack: int
    hot_sku: bool
    closed_at: datetime | None
    notes: list[str]

    def as_dict(self) -> dict[str, object]:
        return {
            "line_id": self.line_id,
            "order_id": self.order_id,
            "sku": self.sku,
            "family": self.family,
            "customer": self.customer,
            "customer_class": self.customer_class,
            "ordered": self.ordered,
            "picked": self.picked,
            "ordered_units": self.ordered_units,
            "picked_units": self.picked_units,
            "short_units": self.short_units,
            "face_on_hand": self.face_on_hand,
            "reserve_qty": self.reserve_qty,
            "reserve_units": self.reserve_units,
            "replen_eta_min": self.replen_eta_min,
            "substitute_sku": self.substitute_sku,
            "substitute_qty": self.substitute_qty,
            "walkers": self.walkers,
            "cutoff_at": _fmt(self.cutoff_at),
            "picked_at": _fmt(self.picked_at),
            "remaining_min": self.remaining_min,
            "reason": self.reason,
            "missing": list(self.missing),
            "status": self.status,
            "action": self.action,
            "disposition": self.disposition,
            "on_replen": self.on_replen,
            "uom": self.uom,
            "pack": self.pack,
            "hot_sku": self.hot_sku,
            "closed_at": None if self.closed_at is None else _fmt(self.closed_at),
            "notes": list(self.notes),
        }


@dataclass
class PlanResult:
    desk: dict[str, object]
    lines: list[LineBoard]
    replen_order: list[str]
    queued: list[str]
    waits: list[str]
    substitutes: list[str]
    splits: list[str]
    counts: list[str]
    drops: list[str]
    escalations: list[str]
    status: str
    reason: str
    clear: int
    fill: int
    sub: int
    waiting: int
    split: int
    count: int
    drop: int
    escalate: int
    open_lines: int
    slots_used: int
    notes: list[str] = field(default_factory=list)

    @property
    def all_ok(self) -> bool:
        return self.status in ("clear", "fill", "filled")

    def as_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "all_ok": self.all_ok,
            "reason": self.reason,
            "clear": self.clear,
            "fill": self.fill,
            "sub": self.sub,
            "waiting": self.waiting,
            "split": self.split,
            "count": self.count,
            "drop": self.drop,
            "escalate": self.escalate,
            "open_lines": self.open_lines,
            "slots_used": self.slots_used,
            "replen_order": list(self.replen_order),
            "queued": list(self.queued),
            "waits": list(self.waits),
            "substitutes": list(self.substitutes),
            "splits": list(self.splits),
            "counts": list(self.counts),
            "drops": list(self.drops),
            "escalations": list(self.escalations),
            "desk": self.desk,
            "lines": [line.as_dict() for line in self.lines],
            "board": [line.as_dict() for line in self.lines],
            "notes": list(self.notes),
        }


def _clock_line(line: Line, desk: Desk, waiting: bool = False) -> LineBoard:
    remaining_min = int(round((line.cutoff_at - desk.as_of).total_seconds() / 60.0))
    ordered_u = to_units(line, line.ordered) or 0
    picked_u = to_units(line, line.picked) or 0
    reserve_u = to_units(line, line.reserve_qty) or 0
    status, notes = classify_line(line, desk)
    missing: list[str] = []
    queued = False
    if waiting and status == "fill":
        status = "wait"
        queued = True
        missing.append("walker")
        notes.append(
            f"Waiting for a replen walker ({line.walkers} walker(s); desk holds {desk.replen_slots})"
        )
    action = recommend(status, queued=queued)
    return LineBoard(
        line_id=line.line_id,
        order_id=line.order_id,
        sku=line.sku,
        family=line.family,
        customer=line.customer,
        customer_class=line.customer_class,
        ordered=line.ordered,
        picked=line.picked,
        ordered_units=ordered_u,
        picked_units=picked_u,
        short_units=short_units(line),
        face_on_hand=line.face_on_hand,
        reserve_qty=line.reserve_qty,
        reserve_units=reserve_u,
        replen_eta_min=line.replen_eta_min,
        substitute_sku=line.substitute_sku,
        substitute_qty=line.substitute_qty,
        walkers=line.walkers,
        cutoff_at=line.cutoff_at,
        picked_at=line.picked_at,
        remaining_min=remaining_min,
        reason=line.reason,
        missing=missing,
        status=status,
        action=action,
        disposition=line.disposition,
        on_replen=False,
        uom=line.uom,
        pack=line.pack,
        hot_sku=is_hot(line, desk),
        closed_at=line.closed_at,
        notes=notes,
    )


def run_plan(ticket: Ticket) -> PlanResult:
    draft = [_clock_line(line, ticket.desk) for line in ticket.lines]
    on_replen, waiting = assign_slots(ticket.lines, draft, ticket.desk.replen_slots)
    clocks = [
        _clock_line(line, ticket.desk, waiting=line.line_id in waiting)
        for line in ticket.lines
    ]
    for clock in clocks:
        clock.on_replen = clock.line_id in on_replen
    open_lines = [line for line in clocks if line.disposition == "open"]
    replen_order = [
        line.line_id
        for line in sorted(
            [line for line in open_lines if line.action == "replen_pick"],
            key=lambda line: (line.cutoff_at, line.line_id),
        )
    ]
    queued = [line.line_id for line in open_lines if line.action == "queue"]
    waits = [line.line_id for line in open_lines if line.action == "wait_replen"]
    substitutes = [line.line_id for line in open_lines if line.status == "sub"]
    splits = [line.line_id for line in open_lines if line.status == "split"]
    counts = [line.line_id for line in open_lines if line.status == "count"]
    drops = [line.line_id for line in open_lines if line.status == "drop"]
    escalations = [line.line_id for line in open_lines if line.status == "escalate"]

    if not open_lines:
        board_status = "filled"
        reason = "wave_cleared"
    else:
        board_status = "clear"
        for line in open_lines:
            board_status = _worse(board_status, line.status)
        reason = {
            "escalate": "supervisor",
            "drop": "short_ship",
            "count": "freeze_count",
            "split": "split_backorder",
            "wait": "replen_wait",
            "sub": "substitute",
            "fill": "replen_pick",
            "clear": "picked",
        }.get(board_status, board_status)
        if board_status == "wait" and queued and not waits:
            reason = "walker_wait"

    notes = [note for line in clocks for note in line.notes]
    if replen_order:
        notes.append("Replen first: " + " → ".join(replen_order))
    elif not open_lines:
        notes.append("No open short-picks on the desk")
    elif not replen_order and any(line.status in ("count", "wait") for line in open_lines):
        notes.append("Open lines still waiting on a count or replen — nothing to finish-pick")

    return PlanResult(
        desk=ticket.desk.as_dict(),
        lines=clocks,
        replen_order=replen_order,
        queued=queued,
        waits=waits,
        substitutes=substitutes,
        splits=splits,
        counts=counts,
        drops=drops,
        escalations=escalations,
        status=board_status,
        reason=reason,
        clear=sum(1 for line in open_lines if line.status == "clear"),
        fill=sum(1 for line in open_lines if line.status == "fill"),
        sub=sum(1 for line in open_lines if line.status == "sub"),
        waiting=sum(1 for line in open_lines if line.status == "wait"),
        split=sum(1 for line in open_lines if line.status == "split"),
        count=sum(1 for line in open_lines if line.status == "count"),
        drop=sum(1 for line in open_lines if line.status == "drop"),
        escalate=sum(1 for line in open_lines if line.status == "escalate"),
        open_lines=len(open_lines),
        slots_used=sum(line.walkers for line in clocks if line.on_replen),
        notes=notes,
    )
