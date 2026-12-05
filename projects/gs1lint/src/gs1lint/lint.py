"""Label-profile decisions over parsed GS1 scans."""

from __future__ import annotations

from dataclasses import dataclass, field

from .ais import expiry_end, production_start
from .catalog import minutes_per_scan
from .model import Desk, Expected, Scan, Ticket
from .parse import Element, ParseResult, parse_payload

STATUS_RANK = {"accept": 0, "hold": 1, "reject": 2}


def _worst(*statuses: str) -> str:
    return max(statuses, key=lambda item: STATUS_RANK.get(item, 0), default="accept")


def _covers(element_ai: str, need: str) -> bool:
    if element_ai == need:
        return True
    if need in {"310", "320", "330"} and element_ai.startswith(need) and len(element_ai) == 4:
        return True
    return False


def _has_group(elements: list[Element], group: tuple[str, ...]) -> bool:
    return any(_covers(item.ai, need) for item in elements for need in group)


def _element(elements: list[Element], need: str) -> Element | None:
    for item in elements:
        if _covers(item.ai, need):
            return item
    return None


@dataclass
class Decision:
    scan_id: str
    sku: str
    status: str
    reason: str
    symbology: str = ""
    payload: str = ""
    gtin: str | None = None
    sscc: str | None = None
    lot: str | None = None
    serial: str | None = None
    expiry: str | None = None
    net_kg: float | None = None
    extra: bool = False
    implied_separator: bool = False
    elements: list[dict[str, object]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "scan_id": self.scan_id,
            "sku": self.sku,
            "status": self.status,
            "reason": self.reason,
            "symbology": self.symbology,
            "payload": self.payload,
            "gtin": self.gtin,
            "sscc": self.sscc,
            "lot": self.lot,
            "serial": self.serial,
            "expiry": self.expiry,
            "net_kg": self.net_kg,
            "extra": self.extra,
            "implied_separator": self.implied_separator,
            "elements": list(self.elements),
            "notes": list(self.notes),
        }


@dataclass
class Lot:
    sku: str
    name: str
    expected_scans: int
    scanned: int
    missing: int
    extra: int
    status: str
    reason: str
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "sku": self.sku,
            "name": self.name,
            "expected_scans": self.expected_scans,
            "scanned": self.scanned,
            "missing": self.missing,
            "extra": self.extra,
            "status": self.status,
            "reason": self.reason,
            "notes": list(self.notes),
        }


@dataclass
class LintResult:
    desk: dict[str, object]
    minutes_per_scan: float
    decisions: list[Decision]
    lots: list[Lot]
    accepted: int
    held: int
    rejected: int
    status: str
    notes: list[str] = field(default_factory=list)

    @property
    def all_ok(self) -> bool:
        return self.status == "ok"

    def as_dict(self) -> dict[str, object]:
        return {
            "desk": self.desk,
            "minutes_per_scan": self.minutes_per_scan,
            "all_ok": self.all_ok,
            "status": self.status,
            "accepted": self.accepted,
            "held": self.held,
            "rejected": self.rejected,
            "decisions": [item.as_dict() for item in self.decisions],
            "lots": [item.as_dict() for item in self.lots],
            "notes": list(self.notes),
        }


def lint(ticket: Ticket) -> LintResult:
    ticket.validate()
    desk = ticket.desk
    expected_map = ticket.expected_map()
    filled: dict[str, int] = {item.sku: 0 for item in ticket.expected}
    decisions: list[Decision] = []

    for scan in ticket.scans:
        expected = _match_expected(scan, ticket.expected, expected_map)
        extra = False
        sku = scan.sku
        if expected is not None:
            extra = filled[expected.sku] >= expected.expected_scans
            filled[expected.sku] += 1
            sku = expected.sku
        decisions.append(_decide_scan(desk, scan, expected, extra, sku, bool(expected_map)))

    for item in ticket.expected:
        missing = item.expected_scans - filled[item.sku]
        for index in range(max(0, missing)):
            decisions.append(
                Decision(
                    scan_id=f"{item.sku}-MISSING-{index + 1}",
                    sku=item.sku,
                    status="hold",
                    reason="unscanned",
                    notes=[f"PO expected {item.expected_scans} scan(s); {filled[item.sku]} reached the gun"],
                )
            )

    lots = [_lot(item, decisions) for item in ticket.expected]
    accepted = sum(1 for item in decisions if item.status == "accept")
    held = sum(1 for item in decisions if item.status == "hold")
    rejected = sum(1 for item in decisions if item.status == "reject")
    status = _worst(*(item.status for item in decisions), *(item.status for item in lots))
    if status == "accept":
        status = "ok"
    notes: list[str] = []
    if rejected:
        notes.append(f"{rejected} scan(s) rejected")
    if held:
        notes.append(f"{held} scan(s) held")
    if accepted:
        notes.append(f"{accepted} scan(s) accepted")
    for lot in lots:
        if lot.status != "accept":
            notes.append(f"{lot.sku}: {lot.reason} — {'; '.join(lot.notes) or lot.reason}")
    return LintResult(
        desk=desk.as_dict(),
        minutes_per_scan=minutes_per_scan(desk.scans_per_hour),
        decisions=decisions,
        lots=lots,
        accepted=accepted,
        held=held,
        rejected=rejected,
        status=status,
        notes=notes,
    )


def _match_expected(
    scan: Scan,
    expected: list[Expected],
    expected_map: dict[str, Expected],
) -> Expected | None:
    if scan.sku:
        return expected_map.get(scan.sku)
    parsed = parse_payload(scan.payload)
    gtin = _value(parsed.elements, "01") or _value(parsed.elements, "02")
    sscc = _value(parsed.elements, "00")
    for item in expected:
        if item.gtin and gtin and item.gtin == gtin:
            return item
        if item.sscc and sscc and item.sscc == sscc:
            return item
    if len(expected) == 1:
        return expected[0]
    return None


def _value(elements: list[Element], need: str) -> str | None:
    found = _element(elements, need)
    return found.value if found else None


def _decide_scan(
    desk: Desk,
    scan: Scan,
    expected: Expected | None,
    extra: bool,
    sku: str,
    has_catalog: bool,
) -> Decision:
    parsed = parse_payload(scan.payload)
    notes: list[str] = []
    notes.extend(parsed.errors)
    notes.extend(parsed.warnings)
    gtin = _value(parsed.elements, "01") or _value(parsed.elements, "02")
    sscc = _value(parsed.elements, "00")
    lot = _value(parsed.elements, "10")
    serial = _value(parsed.elements, "21")
    expiry_el = _element(parsed.elements, "17") or _element(parsed.elements, "15") or _element(parsed.elements, "16")
    weight = _element(parsed.elements, "310")
    decision = Decision(
        scan_id=scan.scan_id,
        sku=sku,
        status="accept",
        reason="in_spec",
        symbology=parsed.symbology,
        payload=scan.payload,
        gtin=gtin,
        sscc=sscc,
        lot=lot,
        serial=serial,
        expiry=expiry_el.date_iso if expiry_el else None,
        net_kg=weight.numeric_value if weight else None,
        extra=extra,
        implied_separator=any(item.implied_separator for item in parsed.elements),
        elements=[item.as_dict() for item in parsed.elements],
    )

    def bump(status: str, reason: str, note: str | None = None) -> None:
        if note:
            notes.append(note)
        if STATUS_RANK[status] > STATUS_RANK[decision.status]:
            decision.status = status
            decision.reason = reason
        elif decision.status == status and decision.reason == "in_spec":
            decision.reason = reason

    if parsed.errors:
        reason = _parse_reason(parsed)
        bump("reject", reason)
        decision.notes = notes
        return decision

    families = [item.family() for item in parsed.elements]
    if len(families) != len(set(families)):
        dupes = sorted({fam for fam in families if families.count(fam) > 1})
        bump("hold", "duplicate_ai", f"Duplicate AI family {', '.join(dupes)}")

    has_01 = _has_group(parsed.elements, ("01",))
    has_02 = _has_group(parsed.elements, ("02",))
    has_00 = _has_group(parsed.elements, ("00",))
    if has_01 and has_02:
        bump("reject", "combo_01_02", "(01) GTIN and (02) content GTIN cannot share a symbol")
    if has_00 and has_01:
        bump("hold", "combo_00_01", "(00) SSCC with (01) GTIN — pallet labels usually use (02) for contents")

    for group in desk.required:
        if not _has_group(parsed.elements, group):
            label = " or ".join(f"({ai})" for ai in group)
            bump("reject", "missing_required", f"Required {label} is missing")

    for group in desk.recommended:
        if not _has_group(parsed.elements, group):
            label = " or ".join(f"({ai})" for ai in group)
            bump("hold", "missing_recommended", f"Recommended {label} is missing")

    for forbidden in desk.forbidden:
        if _has_group(parsed.elements, (forbidden,)):
            bump("reject", "forbidden_ai", f"AI ({forbidden}) is not allowed on this label profile")

    if any(item.implied_separator for item in parsed.elements):
        bump("hold", "missing_fnc1", "Variable-length AI was split without an FNC1/GS separator")

    if any("lowercase" in item.notes for item in parsed.elements):
        bump("hold", "lowercase", "Lot/serial uses lowercase; GS1-128 prefers uppercase")

    _date_rules(desk, parsed, bump)

    if expected is None and has_catalog:
        if scan.sku:
            bump("reject", "unbooked", f"SKU '{scan.sku}' is not on the ticket")
        else:
            bump("hold", "unmatched", "Scan did not match a GTIN or SSCC on the ticket")

    if expected is not None:
        if expected.gtin:
            scan_gtin = _value(parsed.elements, "01") or _value(parsed.elements, "02")
            if scan_gtin and scan_gtin != expected.gtin:
                bump(
                    "hold",
                    "gtin_mismatch",
                    f"GTIN {scan_gtin} does not match expected {expected.gtin}",
                )
            elif not scan_gtin:
                bump("hold", "gtin_mismatch", f"Expected GTIN {expected.gtin} was not in the symbol")
        if expected.sscc:
            scan_sscc = _value(parsed.elements, "00")
            if scan_sscc and scan_sscc != expected.sscc:
                bump("hold", "sscc_mismatch", f"SSCC {scan_sscc} does not match expected {expected.sscc}")
            elif not scan_sscc:
                bump("hold", "sscc_mismatch", f"Expected SSCC {expected.sscc} was not in the symbol")
        if expected.lot:
            scan_lot = _value(parsed.elements, "10")
            if scan_lot and scan_lot.upper() != expected.lot.upper():
                bump("hold", "lot_mismatch", f"Lot {scan_lot} does not match expected {expected.lot}")
            elif not scan_lot:
                bump("hold", "lot_mismatch", f"Expected lot {expected.lot} was not in the symbol")

    if extra:
        bump("hold", "extra_scan", f"Scan beyond PO quantity for {sku}")

    if parsed.warnings and decision.status == "accept":
        for warning in parsed.warnings:
            if warning not in notes:
                notes.append(warning)

    decision.notes = notes
    return decision


def _parse_reason(parsed: ParseResult) -> str:
    joined = " ".join(parsed.errors).lower()
    if "empty payload" in joined:
        return "empty"
    if "check digit" in joined:
        return "bad_check"
    if "not a real day" in joined or "has month" in joined or "not yymmdd" in joined:
        return "bad_date"
    if "truncated" in joined or "shorter than" in joined or "longer than" in joined:
        return "truncated"
    if "unknown ai" in joined:
        return "unknown_ai"
    if "must be numeric" in joined or "non-gs1" in joined:
        return "bad_charset"
    return "parse_error"


def _date_rules(desk: Desk, parsed: ParseResult, bump) -> None:
    as_of = desk.as_of
    prod = _element(parsed.elements, "11") or _element(parsed.elements, "13")
    expiry = _element(parsed.elements, "17") or _element(parsed.elements, "15") or _element(parsed.elements, "16")
    if prod and expiry:
        try:
            start = production_start(prod.value)
            end = expiry_end(expiry.value)
        except ValueError:
            return
        if end < start:
            bump(
                "reject",
                "date_order",
                f"Expiry {expiry.date_iso} is before production/pack {prod.date_iso}",
            )
    if as_of is None:
        return
    if expiry:
        try:
            end = expiry_end(expiry.value)
        except ValueError:
            return
        if end < as_of:
            status = "reject" if desk.expire_is_reject else "hold"
            bump(
                status,
                "expired",
                f"Expiry {expiry.date_iso} is before as-of {as_of.isoformat()}",
            )
    if prod:
        try:
            start = production_start(prod.value)
        except ValueError:
            return
        if start > as_of:
            bump(
                "hold",
                "future_prod",
                f"Production/pack {prod.date_iso} is after as-of {as_of.isoformat()}",
            )


def _lot(expected: Expected, decisions: list[Decision]) -> Lot:
    members = [item for item in decisions if item.sku == expected.sku]
    missing = sum(1 for item in members if item.reason == "unscanned")
    extra = sum(1 for item in members if item.extra)
    scanned = sum(1 for item in members if item.reason != "unscanned")
    notes: list[str] = []
    status = "accept"
    reason = "in_spec"
    if missing:
        notes.append(f"{missing} scan(s) short of PO {expected.expected_scans}")
        status = "hold"
        reason = "unscanned"
    if extra:
        notes.append(f"{extra} extra scan(s) over PO {expected.expected_scans}")
        status = _worst(status, "hold")
        if reason == "in_spec":
            reason = "extra_scan"
    case_worst = _worst(*(item.status for item in members) or ("accept",))
    if STATUS_RANK[case_worst] > STATUS_RANK[status]:
        status = case_worst
        if reason == "in_spec":
            worst = max(members, key=lambda item: STATUS_RANK[item.status])
            reason = worst.reason
    return Lot(
        sku=expected.sku,
        name=expected.name,
        expected_scans=expected.expected_scans,
        scanned=scanned,
        missing=missing,
        extra=extra,
        status=status,
        reason=reason,
        notes=notes,
    )
