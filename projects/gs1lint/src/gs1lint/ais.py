"""GS1 Application Identifiers used on a receiving dock.

Lengths and check-digit rules follow GS1 General Specifications for the
AIs a DC actually scans. This is a planner, not a GS1-certified verifier.
"""

from __future__ import annotations

from dataclasses import dataclass
from calendar import monthrange
from datetime import date


@dataclass(frozen=True)
class AISpec:
    ai: str
    title: str
    kind: str  # fixed | variable | decimal
    length: int
    min_length: int = 0
    numeric: bool = True
    has_check: bool = False
    is_date: bool = False
    family: str = ""
    decimal_places: int | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "ai": self.ai,
            "title": self.title,
            "kind": self.kind,
            "length": self.length,
            "min_length": self.min_length,
            "numeric": self.numeric,
            "has_check": self.has_check,
            "is_date": self.is_date,
            "family": self.family or self.ai,
            "decimal_places": self.decimal_places,
        }


def _fixed(
    ai: str,
    title: str,
    length: int,
    *,
    has_check: bool = False,
    is_date: bool = False,
    numeric: bool = True,
) -> AISpec:
    return AISpec(
        ai=ai,
        title=title,
        kind="fixed",
        length=length,
        min_length=length,
        numeric=numeric,
        has_check=has_check,
        is_date=is_date,
        family=ai,
    )


def _var(ai: str, title: str, max_len: int, min_len: int = 1, numeric: bool = False) -> AISpec:
    return AISpec(
        ai=ai,
        title=title,
        kind="variable",
        length=max_len,
        min_length=min_len,
        numeric=numeric,
        family=ai,
    )


def _dec(ai: str, title: str, family: str, places: int) -> AISpec:
    return AISpec(
        ai=ai,
        title=title,
        kind="decimal",
        length=6,
        min_length=6,
        numeric=True,
        family=family,
        decimal_places=places,
    )


AIS: dict[str, AISpec] = {}


def _register(spec: AISpec) -> None:
    AIS[spec.ai] = spec


for spec in (
    _fixed("00", "SSCC", 18, has_check=True),
    _fixed("01", "GTIN", 14, has_check=True),
    _fixed("02", "Content GTIN", 14, has_check=True),
    _var("10", "Batch / lot", 20),
    _fixed("11", "Production date", 6, is_date=True),
    _fixed("12", "Due date", 6, is_date=True),
    _fixed("13", "Packaging date", 6, is_date=True),
    _fixed("15", "Best before", 6, is_date=True),
    _fixed("16", "Sell by", 6, is_date=True),
    _fixed("17", "Expiration date", 6, is_date=True),
    _fixed("20", "Variant", 2),
    _var("21", "Serial", 20),
    _var("240", "Additional product id", 30),
    _var("30", "Variable count", 8, numeric=True),
    _var("37", "Count of trade items", 8, numeric=True),
    _var("400", "Customer's PO", 30),
    _fixed("410", "Ship to GLN", 13, has_check=True),
    _fixed("411", "Bill to GLN", 13, has_check=True),
    _fixed("412", "Purchase from GLN", 13, has_check=True),
    _fixed("413", "Ship for GLN", 13, has_check=True),
    _fixed("414", "Physical location GLN", 13, has_check=True),
    _fixed("415", "Pay to GLN", 13, has_check=True),
    _fixed("422", "Origin country", 3),
):
    _register(spec)

for places in range(0, 7):
    _register(_dec(f"310{places}", "Net weight kg", "310", places))
    _register(_dec(f"320{places}", "Net weight lb", "320", places))
    _register(_dec(f"330{places}", "Gross weight kg", "330", places))

for code in range(90, 100):
    _register(_var(str(code), "Internal", 30))


def match_ai(text: str) -> AISpec | None:
    if len(text) >= 4 and text[:4] in AIS:
        return AIS[text[:4]]
    if len(text) >= 3 and text[:3] in AIS:
        return AIS[text[:3]]
    if len(text) >= 2 and text[:2] in AIS:
        return AIS[text[:2]]
    return None


def gs1_check_digit(body: str) -> str:
    if not body or not body.isdigit():
        raise ValueError("GS1 check digit needs a numeric body")
    total = 0
    for index, char in enumerate(reversed(body)):
        total += int(char) * (3 if index % 2 == 0 else 1)
    return str((10 - (total % 10)) % 10)


def gs1_check_ok(digits: str) -> bool:
    if not digits.isdigit() or len(digits) < 8:
        return False
    return digits[-1] == gs1_check_digit(digits[:-1])


def with_gs1_check(body: str) -> str:
    return body + gs1_check_digit(body)


def family_of(ai: str) -> str:
    spec = AIS.get(ai)
    if spec and spec.family:
        return spec.family
    if len(ai) == 4 and ai[:3] in {"310", "320", "330"}:
        return ai[:3]
    return ai


def parse_yymmdd(value: str) -> tuple[date, date, str]:
    """Return (range_start, range_end, display). Day 00 means the whole month."""
    if len(value) != 6 or not value.isdigit():
        raise ValueError(f"Date '{value}' is not YYMMDD")
    year = 2000 + int(value[0:2])
    month = int(value[2:4])
    day = int(value[4:6])
    if month < 1 or month > 12:
        raise ValueError(f"Date '{value}' has month {month:02d}")
    last = monthrange(year, month)[1]
    if day == 0:
        start = date(year, month, 1)
        end = date(year, month, last)
        return start, end, f"{year:04d}-{month:02d}"
    if day < 1 or day > last:
        raise ValueError(f"Date '{value}' is not a real day")
    parsed = date(year, month, day)
    return parsed, parsed, parsed.isoformat()


def expiry_end(value: str) -> date:
    return parse_yymmdd(value)[1]


def production_start(value: str) -> date:
    return parse_yymmdd(value)[0]


