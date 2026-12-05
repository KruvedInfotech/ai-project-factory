"""Parse GS1 element strings from parentheses, AIM identifiers, or FNC1/GS."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .ais import AISpec, family_of, gs1_check_ok, match_ai, parse_yymmdd

GS = "\x1d"
AIM_PREFIXES = ("]C1", "]e0", "]d2", "]Q3", "]C0")
TOKEN_GS = (
    "<GS>",
    "{GS}",
    "[GS]",
    "<FNC1>",
    "{FNC1}",
    "[FNC1]",
)
BRACKET = re.compile(r"\((\d{2,4})\)")
ALNUM = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-./ ")
SYMBOLOGY = {
    "]C1": "GS1-128",
    "]C0": "Code 128",
    "]e0": "GS1 DataBar",
    "]d2": "GS1 DataMatrix",
    "]Q3": "GS1 QR",
}


@dataclass
class Element:
    ai: str
    title: str
    value: str
    start: int
    end: int
    implied_separator: bool = False
    check_ok: bool | None = None
    date_iso: str | None = None
    numeric_value: float | None = None
    notes: list[str] = field(default_factory=list)

    def family(self) -> str:
        return family_of(self.ai)

    def as_dict(self) -> dict[str, object]:
        return {
            "ai": self.ai,
            "title": self.title,
            "value": self.value,
            "start": self.start,
            "end": self.end,
            "family": self.family(),
            "implied_separator": self.implied_separator,
            "check_ok": self.check_ok,
            "date_iso": self.date_iso,
            "numeric_value": self.numeric_value,
            "notes": list(self.notes),
        }


@dataclass
class ParseResult:
    payload: str
    normalized: str
    aim: str
    symbology: str
    elements: list[Element]
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "payload": self.payload,
            "normalized": self.normalized.replace(GS, "<GS>"),
            "aim": self.aim,
            "symbology": self.symbology,
            "elements": [item.as_dict() for item in self.elements],
            "errors": list(self.errors),
            "warnings": list(self.warnings),
        }


def normalize_payload(payload: str) -> tuple[str, str]:
    text = payload.strip()
    for token in TOKEN_GS:
        text = text.replace(token, GS)
    aim = ""
    for prefix in AIM_PREFIXES:
        if text.startswith(prefix):
            aim = prefix
            text = text[len(prefix) :]
            break
    if text.startswith("C1") and len(text) > 4 and text[2:4].isdigit():
        # some wedges drop the AIM ']'
        aim = "]C1"
        text = text[2:]
    return text, aim


def parse_payload(payload: str) -> ParseResult:
    if payload is None or not str(payload).strip():
        return ParseResult(
            payload=payload or "",
            normalized="",
            aim="",
            symbology="GS1 element string",
            elements=[],
            errors=["empty payload"],
        )
    normalized, aim = normalize_payload(str(payload))
    symbology = SYMBOLOGY.get(aim, "GS1 element string")
    result = ParseResult(
        payload=str(payload),
        normalized=normalized,
        aim=aim,
        symbology=symbology,
        elements=[],
    )
    if "(" in normalized and BRACKET.search(normalized):
        _parse_bracketed(normalized, result)
    else:
        _parse_linear(normalized, result)
    for element in result.elements:
        _annotate(element, result)
    return result


def _parse_bracketed(text: str, result: ParseResult) -> None:
    matches = list(BRACKET.finditer(text))
    if not matches:
        result.errors.append("no Application Identifiers in parentheses")
        return
    for index, match in enumerate(matches):
        ai = match.group(1)
        spec = match_ai(ai)
        if spec is None or spec.ai != ai:
            result.errors.append(f"unknown AI ({ai})")
            continue
        value_start = match.end()
        value_end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        value = text[value_start:value_end].strip().replace(GS, "")
        result.elements.append(
            Element(ai=spec.ai, title=spec.title, value=value, start=match.start(), end=value_end)
        )
    leftover = text[: matches[0].start()].strip()
    if leftover and leftover not in {GS}:
        result.warnings.append(f"ignored prefix {leftover!r}")


def _parse_linear(text: str, result: ParseResult) -> None:
    index = 0
    length = len(text)
    while index < length:
        if text[index] == GS:
            index += 1
            continue
        spec = match_ai(text[index:])
        if spec is None:
            snippet = text[index : index + 8]
            result.errors.append(f"unknown AI at {index}: {snippet!r}")
            return
        ai_end = index + len(spec.ai)
        rest = text[ai_end:]
        value, consumed, implied, err = _take_value(spec, rest)
        if err:
            result.errors.append(err)
            return
        end = ai_end + consumed
        result.elements.append(
            Element(
                ai=spec.ai,
                title=spec.title,
                value=value,
                start=index,
                end=end,
                implied_separator=implied,
            )
        )
        if implied:
            result.warnings.append(f"AI ({spec.ai}) had no FNC1/GS before the next AI")
        index = end


def _take_value(spec: AISpec, rest: str) -> tuple[str, int, bool, str]:
    if spec.kind in ("fixed", "decimal"):
        if len(rest) < spec.length:
            return "", 0, False, f"AI ({spec.ai}) truncated: need {spec.length} characters"
        value = rest[: spec.length]
        consumed = spec.length
        if consumed < len(rest) and rest[consumed] == GS:
            consumed += 1
        return value, consumed, False, ""

    gs_at = rest.find(GS)
    if gs_at == 0:
        return "", 0, False, f"AI ({spec.ai}) has an empty value"
    if gs_at > 0:
        value = rest[:gs_at]
        if len(value) > spec.length:
            return "", 0, False, f"AI ({spec.ai}) longer than {spec.length} characters"
        if len(value) < spec.min_length:
            return "", 0, False, f"AI ({spec.ai}) shorter than {spec.min_length} characters"
        return value, gs_at + 1, False, ""

    split_at = _implied_split(spec, rest)
    if split_at is not None:
        value = rest[:split_at]
        return value, split_at, True, ""

    value = rest
    if len(value) > spec.length:
        return "", 0, False, f"AI ({spec.ai}) longer than {spec.length} characters"
    if len(value) < spec.min_length:
        return "", 0, False, f"AI ({spec.ai}) shorter than {spec.min_length} characters"
    return value, len(rest), False, ""


def _implied_split(spec: AISpec, rest: str) -> int | None:
    start = spec.min_length
    stop = min(len(rest), spec.length)
    for offset in range(start, stop):
        if rest[offset] == GS:
            return None
        if match_ai(rest[offset:]) is not None:
            return offset
    return None


def _annotate(element: Element, result: ParseResult) -> None:
    spec = match_ai(element.ai)
    if spec is None:
        return
    if spec.numeric:
        if not element.value.isdigit():
            result.errors.append(f"AI ({element.ai}) must be numeric, got {element.value!r}")
            return
    else:
        extra = "".join(ch for ch in element.value if ch.upper() not in ALNUM)
        if extra:
            result.errors.append(f"AI ({element.ai}) has non-GS1 characters {extra!r}")
        if any(ch.islower() for ch in element.value if ch.isalpha()):
            element.notes.append("lowercase letters; GS1-128 prefers uppercase")
            result.warnings.append(f"AI ({element.ai}) uses lowercase")

    if spec.has_check:
        element.check_ok = gs1_check_ok(element.value)
        if not element.check_ok:
            result.errors.append(f"AI ({element.ai}) check digit is wrong")

    if spec.is_date:
        try:
            _start, _end, display = parse_yymmdd(element.value)
        except ValueError as exc:
            result.errors.append(str(exc))
        else:
            element.date_iso = display

    if spec.kind == "decimal" and spec.decimal_places is not None and element.value.isdigit():
        scale = 10 ** spec.decimal_places
        element.numeric_value = int(element.value) / scale
        unit = "kg" if spec.family in {"310", "330"} else "lb"
        element.notes.append(f"{element.numeric_value:g} {unit}")
