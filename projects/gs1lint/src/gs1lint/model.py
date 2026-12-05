"""Scan-ticket input types."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from .catalog import LabelProfile, get_preset


def _as_int(raw: Any, field_name: str) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be an integer") from exc
    if value != float(raw):
        raise ValueError(f"{field_name} must be an integer")
    return value


def _as_date(raw: Any, field_name: str) -> date | None:
    if raw in (None, ""):
        return None
    text = str(raw).strip()
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"{field_name} must be YYYY-MM-DD") from exc


def _digits(raw: Any) -> str:
    return "".join(ch for ch in str(raw or "") if ch.isdigit())


@dataclass(frozen=True)
class Desk:
    id: str
    name: str
    preset: str
    as_of: date | None
    expire_is_reject: bool
    scans_per_hour: int
    required: tuple[tuple[str, ...], ...]
    recommended: tuple[tuple[str, ...], ...]
    forbidden: tuple[str, ...]

    def validate(self) -> None:
        if not self.id.strip():
            raise ValueError("Desk needs an id")
        if self.scans_per_hour < 1:
            raise ValueError("scans_per_hour must be at least 1")

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "preset": self.preset,
            "as_of": self.as_of.isoformat() if self.as_of else None,
            "expire_is_reject": self.expire_is_reject,
            "scans_per_hour": self.scans_per_hour,
            "required": [list(group) for group in self.required],
            "recommended": [list(group) for group in self.recommended],
            "forbidden": list(self.forbidden),
        }


@dataclass(frozen=True)
class Expected:
    sku: str
    name: str
    gtin: str
    sscc: str
    lot: str
    expected_scans: int

    def validate(self) -> None:
        if not self.sku.strip():
            raise ValueError("Each expected line needs a sku")
        if self.expected_scans < 1:
            raise ValueError(f"SKU '{self.sku}' expected_scans must be at least 1")
        if self.gtin and (len(self.gtin) != 14 or not self.gtin.isdigit()):
            raise ValueError(f"SKU '{self.sku}' gtin must be 14 digits")
        if self.sscc and (len(self.sscc) != 18 or not self.sscc.isdigit()):
            raise ValueError(f"SKU '{self.sku}' sscc must be 18 digits")

    def as_dict(self) -> dict[str, object]:
        return {
            "sku": self.sku,
            "name": self.name,
            "gtin": self.gtin,
            "sscc": self.sscc,
            "lot": self.lot,
            "expected_scans": self.expected_scans,
        }


@dataclass(frozen=True)
class Scan:
    scan_id: str
    payload: str
    sku: str = ""

    def validate(self) -> None:
        if not self.scan_id.strip():
            raise ValueError("Each scan needs a scan_id")
        if not str(self.payload).strip():
            raise ValueError(f"Scan '{self.scan_id}' has an empty payload")


@dataclass
class Ticket:
    desk: Desk
    expected: list[Expected] = field(default_factory=list)
    scans: list[Scan] = field(default_factory=list)

    def expected_map(self) -> dict[str, Expected]:
        return {item.sku: item for item in self.expected}

    def validate(self) -> None:
        self.desk.validate()
        if not self.scans:
            raise ValueError("Ticket has no scans")
        seen_sku: set[str] = set()
        for item in self.expected:
            item.validate()
            if item.sku in seen_sku:
                raise ValueError(f"Duplicate sku '{item.sku}'")
            seen_sku.add(item.sku)
        seen_scan: set[str] = set()
        for scan in self.scans:
            scan.validate()
            if scan.scan_id in seen_scan:
                raise ValueError(f"Duplicate scan_id '{scan.scan_id}'")
            seen_scan.add(scan.scan_id)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Ticket:
        raw_desk = payload.get("desk")
        if not isinstance(raw_desk, dict):
            raise ValueError("Payload needs a desk object")
        profile = _profile(raw_desk)
        required = _groups(raw_desk.get("required"), profile.required, "required")
        recommended = _groups(raw_desk.get("recommended"), profile.recommended, "recommended")
        forbidden_raw = raw_desk.get("forbidden")
        if forbidden_raw is None:
            forbidden = profile.forbidden
        else:
            if not isinstance(forbidden_raw, list):
                raise ValueError("forbidden must be a list of AI prefixes")
            forbidden = tuple(str(item) for item in forbidden_raw)
        expire = raw_desk.get("expire_is_reject")
        desk = Desk(
            id=str(raw_desk.get("id") or profile.id).strip(),
            name=str(raw_desk.get("name") or profile.name).strip(),
            preset=str(raw_desk.get("preset") or profile.id),
            as_of=_as_date(raw_desk.get("as_of"), "as_of"),
            expire_is_reject=profile.expire_is_reject if expire is None else bool(expire),
            scans_per_hour=_as_int(
                raw_desk.get("scans_per_hour", profile.scans_per_hour),
                "scans_per_hour",
            ),
            required=required,
            recommended=recommended,
            forbidden=forbidden,
        )
        expected = [_expected(item) for item in payload.get("expected") or []]
        scans = [_scan(item) for item in payload.get("scans") or []]
        ticket = cls(desk=desk, expected=expected, scans=scans)
        ticket.validate()
        return ticket


def _profile(raw_desk: dict[str, Any]) -> LabelProfile:
    if raw_desk.get("preset"):
        return get_preset(str(raw_desk["preset"]))
    return LabelProfile(
        id="custom",
        name=str(raw_desk.get("name") or "Custom desk"),
        required=_groups(raw_desk.get("required"), (("01",),), "required"),
        recommended=_groups(raw_desk.get("recommended"), (), "recommended"),
        forbidden=tuple(str(item) for item in (raw_desk.get("forbidden") or [])),
        expire_is_reject=bool(raw_desk.get("expire_is_reject", True)),
        scans_per_hour=_as_int(raw_desk.get("scans_per_hour", 40), "scans_per_hour"),
    )


def _groups(raw: Any, default: tuple[tuple[str, ...], ...], field_name: str) -> tuple[tuple[str, ...], ...]:
    if raw is None:
        return default
    if not isinstance(raw, list):
        raise ValueError(f"{field_name} must be a list of AI groups")
    groups: list[tuple[str, ...]] = []
    for item in raw:
        if isinstance(item, str):
            groups.append((item,))
        elif isinstance(item, list) and item:
            groups.append(tuple(str(part) for part in item))
        else:
            raise ValueError(f"{field_name} entries must be AI strings or lists")
    return tuple(groups)


def _expected(raw: dict[str, Any]) -> Expected:
    sku = str(raw.get("sku", "")).strip()
    gtin = _digits(raw.get("gtin", ""))
    if gtin and len(gtin) < 14:
        gtin = gtin.zfill(14)
    sscc = _digits(raw.get("sscc", ""))
    return Expected(
        sku=sku,
        name=str(raw.get("name") or sku).strip(),
        gtin=gtin,
        sscc=sscc,
        lot=str(raw.get("lot") or "").strip(),
        expected_scans=_as_int(raw.get("expected_scans", 1), "expected_scans"),
    )


def _scan(raw: dict[str, Any]) -> Scan:
    return Scan(
        scan_id=str(raw.get("scan_id", "")).strip(),
        payload=str(raw.get("payload", "")),
        sku=str(raw.get("sku", "")).strip(),
    )
