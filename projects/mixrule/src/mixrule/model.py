"""Ticket input types for the allergen changeover desk."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .catalog import ALLERGENS, CLAIMS, FORMS, LinePolicy, get_preset


def parse_hhmm(value: str) -> int:
    text = str(value).strip()
    parts = text.split(":")
    if len(parts) not in (2, 3) or not parts[0].isdigit() or not parts[1].isdigit():
        raise ValueError(f"Time '{value}' must be HH:MM")
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59 and len(parts[1]) == 2):
        raise ValueError(f"Time '{value}' is out of range")
    return hour * 60 + minute


def format_clock(minutes: int) -> str:
    day, rem = divmod(int(minutes), 24 * 60)
    hour, minute = divmod(rem, 60)
    stamp = f"{hour:02d}:{minute:02d}"
    return stamp if day == 0 else f"{stamp}+{day}"


def parse_date(value: str) -> str:
    text = str(value).strip()
    if not text:
        return ""
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError(f"as_of '{value}' must be YYYY-MM-DD") from exc
    return text


def _enum(value: str, allowed: tuple[str, ...], label: str) -> str:
    text = str(value).strip().lower()
    if text not in allowed:
        known = ", ".join(allowed)
        raise ValueError(f"Unknown {label} '{value}'. Known: {known}")
    return text


def _opt_int(raw: Any, label: str, minimum: int = 0) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be an integer") from exc
    if value < minimum:
        raise ValueError(f"{label} cannot be negative")
    return value


def _opt_float(raw: Any, label: str, minimum: float = 0.0) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a number") from exc
    if value < minimum:
        raise ValueError(f"{label} cannot be negative")
    return value


def parse_tags(raw: Any, allowed: tuple[str, ...], label: str) -> tuple[str, ...]:
    if raw is None or raw == "":
        return ()
    if isinstance(raw, str):
        items = [part.strip() for part in raw.split(",")]
    elif isinstance(raw, (list, tuple)):
        items = [str(part).strip() for part in raw]
    else:
        raise ValueError(f"{label} must be a list or comma-separated string")
    seen: list[str] = []
    for item in items:
        if not item:
            continue
        tag = _enum(item, allowed, label[:-1] if label.endswith("s") else label)
        if tag not in seen:
            seen.append(tag)
    return tuple(seen)


def _truthy(raw: Any) -> bool:
    if isinstance(raw, str):
        return raw.strip().lower() in ("1", "true", "yes", "on")
    return bool(raw)


@dataclass(frozen=True)
class Sku:
    sku: str
    name: str
    contains: tuple[str, ...]
    claims: tuple[str, ...]
    form: str

    def validate(self) -> None:
        if not self.sku.strip():
            raise ValueError("Each SKU needs a sku code")
        _enum(self.form, FORMS, "form")
        for allergen in self.contains:
            _enum(allergen, ALLERGENS, "allergen")
        for claim in self.claims:
            _enum(claim, CLAIMS, "claim")
        has = set(self.contains)
        if "allergen_free" in self.claims and has:
            raise ValueError(f"SKU '{self.sku}' claims allergen_free but lists {sorted(has)}")
        if "gluten_free" in self.claims and "wheat" in has:
            raise ValueError(f"SKU '{self.sku}' claims gluten_free but contains wheat")
        if "vegan" in self.claims and has & {"milk", "egg"}:
            raise ValueError(f"SKU '{self.sku}' claims vegan but contains milk or egg")

    def as_dict(self) -> dict[str, object]:
        return {
            "sku": self.sku,
            "name": self.name,
            "contains": list(self.contains),
            "claims": list(self.claims),
            "form": self.form,
        }


@dataclass(frozen=True)
class Job:
    job_id: str
    sku: str
    cases: int
    due: str = ""
    pin: bool = False

    def due_minutes(self) -> int | None:
        if not self.due:
            return None
        return parse_hhmm(self.due)

    def validate(self) -> None:
        if not self.job_id.strip():
            raise ValueError("Each job needs a job_id")
        if not self.sku.strip():
            raise ValueError(f"Job '{self.job_id}' needs a sku")
        if self.cases < 1:
            raise ValueError(f"Job '{self.job_id}' cases must be at least 1")
        if self.due:
            parse_hhmm(self.due)

    def as_dict(self) -> dict[str, object]:
        return {
            "job_id": self.job_id,
            "sku": self.sku,
            "cases": self.cases,
            "due": self.due or None,
            "pin": self.pin,
        }


@dataclass(frozen=True)
class Desk:
    id: str
    preset: str
    name: str
    as_of: str
    last_sku: str
    shift_start: str
    minutes_per_case: float
    like_grade: str
    default_clean: str
    priority: tuple[str, ...]
    tool_allergens: tuple[str, ...]
    minutes: dict[str, int]
    operators: dict[str, int]
    swab_grades: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "preset": self.preset,
            "name": self.name,
            "as_of": self.as_of or None,
            "last_sku": self.last_sku or None,
            "shift_start": self.shift_start,
            "minutes_per_case": self.minutes_per_case,
            "like_grade": self.like_grade,
            "default_clean": self.default_clean,
            "priority": list(self.priority),
            "tool_allergens": list(self.tool_allergens),
            "minutes": dict(self.minutes),
            "operators": dict(self.operators),
            "swab_grades": list(self.swab_grades),
        }


def _int_field(raw: dict[str, Any], key: str, fallback: int, label: str) -> int:
    if raw.get(key) is None or raw.get(key) == "":
        return fallback
    value = _opt_int(raw.get(key), label, minimum=0)
    assert value is not None
    return value


def desk_from_dict(raw: dict[str, Any]) -> Desk:
    if not isinstance(raw, dict):
        raise ValueError("desk must be an object")
    desk_id = str(raw.get("id") or "").strip()
    if not desk_id:
        raise ValueError("Desk needs an id")
    preset_key = str(raw.get("preset") or "").strip()
    policy: LinePolicy | None = get_preset(preset_key) if preset_key else None
    if policy is None:
        raise ValueError("Desk needs a preset")

    shift = str(raw.get("shift_start") or policy.shift_start).strip()
    parse_hhmm(shift)
    per_case = _opt_float(raw.get("minutes_per_case"), "minutes_per_case")
    minutes = dict(policy.minutes)
    for grade, value in (raw.get("minutes") or {}).items():
        minutes[str(grade)] = _int_field({"n": value}, "n", minutes.get(str(grade), 0), f"minutes.{grade}")
    operators = dict(policy.operators)
    for grade, value in (raw.get("operators") or {}).items():
        operators[str(grade)] = _int_field(
            {"n": value}, "n", operators.get(str(grade), 0), f"operators.{grade}"
        )
    like_grade = str(raw.get("like_grade") or policy.like_grade).strip()
    default_clean = str(raw.get("default_clean") or policy.default_clean).strip()
    priority = parse_tags(raw.get("priority") if raw.get("priority") is not None else policy.priority, ALLERGENS, "priority")
    tools = parse_tags(
        raw.get("tool_allergens") if raw.get("tool_allergens") is not None else policy.tool_allergens,
        ALLERGENS,
        "tool_allergens",
    )
    swabs = parse_tags(
        raw.get("swab_grades") if raw.get("swab_grades") is not None else policy.swab_grades,
        (
            "continue",
            "like_to_like",
            "flush",
            "dry_clean",
            "wet_cip",
            "validated_cip",
        ),
        "swab_grades",
    )
    return Desk(
        id=desk_id,
        preset=preset_key,
        name=str(raw.get("name") or policy.name).strip(),
        as_of=parse_date(str(raw.get("as_of") or "")),
        last_sku=str(raw.get("last_sku") or "").strip(),
        shift_start=shift,
        minutes_per_case=policy.minutes_per_case if per_case is None else per_case,
        like_grade=like_grade,
        default_clean=default_clean,
        priority=priority,
        tool_allergens=tools,
        minutes=minutes,
        operators=operators,
        swab_grades=swabs,
    )


@dataclass
class Ticket:
    desk: Desk
    skus: list[Sku]
    jobs: list[Job] = field(default_factory=list)

    def sku_map(self) -> dict[str, Sku]:
        return {item.sku: item for item in self.skus}

    def require_sku(self, code: str, label: str) -> Sku:
        found = self.sku_map().get(code)
        if found is None:
            raise ValueError(f"{label} '{code}' is not on the SKU board")
        return found

    def validate(self) -> None:
        if not self.skus:
            raise ValueError("Ticket has no SKUs")
        if not self.jobs:
            raise ValueError("Ticket has no jobs")
        seen_sku: set[str] = set()
        for sku in self.skus:
            sku.validate()
            if sku.sku in seen_sku:
                raise ValueError(f"Duplicate sku '{sku.sku}'")
            seen_sku.add(sku.sku)
        seen_job: set[str] = set()
        for job in self.jobs:
            job.validate()
            if job.job_id in seen_job:
                raise ValueError(f"Duplicate job_id '{job.job_id}'")
            seen_job.add(job.job_id)
            self.require_sku(job.sku, f"Job '{job.job_id}' sku")
        if self.desk.last_sku:
            self.require_sku(self.desk.last_sku, "last_sku")

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Ticket:
        if not isinstance(payload, dict):
            raise ValueError("Ticket must be an object")
        desk = desk_from_dict(payload.get("desk") or {})
        skus: list[Sku] = []
        for raw in payload.get("skus") or []:
            if not isinstance(raw, dict):
                raise ValueError("Each SKU must be an object")
            skus.append(
                Sku(
                    sku=str(raw.get("sku") or "").strip(),
                    name=str(raw.get("name") or raw.get("sku") or "").strip(),
                    contains=parse_tags(raw.get("contains"), ALLERGENS, "contains"),
                    claims=parse_tags(raw.get("claims"), CLAIMS, "claims"),
                    form=_enum(str(raw.get("form") or "wet"), FORMS, "form"),
                )
            )
        jobs: list[Job] = []
        for raw in payload.get("jobs") or []:
            if not isinstance(raw, dict):
                raise ValueError("Each job must be an object")
            cases = _opt_int(raw.get("cases"), "cases", minimum=1)
            if cases is None:
                raise ValueError("Each job needs cases")
            due = str(raw.get("due") or "").strip()
            jobs.append(
                Job(
                    job_id=str(raw.get("job_id") or "").strip(),
                    sku=str(raw.get("sku") or "").strip(),
                    cases=cases,
                    due=due,
                    pin=_truthy(raw.get("pin")),
                )
            )
        ticket = cls(desk=desk, skus=skus, jobs=jobs)
        ticket.validate()
        return ticket
