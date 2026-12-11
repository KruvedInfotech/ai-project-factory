"""Typical packing-line allergen policies and CIP grades."""

from __future__ import annotations

from dataclasses import dataclass

ALLERGENS = (
    "peanut",
    "tree_nut",
    "milk",
    "egg",
    "soy",
    "wheat",
    "fish",
    "crustacean",
    "sesame",
    "sulphite",
)

CLAIMS = ("allergen_free", "gluten_free", "vegan")
FORMS = ("dry", "wet", "packed")
GRADES = (
    "continue",
    "like_to_like",
    "flush",
    "dry_clean",
    "wet_cip",
    "validated_cip",
)

GRADE_RANK = {name: index for index, name in enumerate(GRADES)}


@dataclass(frozen=True)
class LinePolicy:
    id: str
    name: str
    like_grade: str
    default_clean: str
    priority: tuple[str, ...]
    tool_allergens: tuple[str, ...]
    minutes: dict[str, int]
    operators: dict[str, int]
    swab_grades: tuple[str, ...]
    minutes_per_case: float
    shift_start: str

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "like_grade": self.like_grade,
            "default_clean": self.default_clean,
            "priority": list(self.priority),
            "tool_allergens": list(self.tool_allergens),
            "minutes": dict(self.minutes),
            "operators": dict(self.operators),
            "swab_grades": list(self.swab_grades),
            "minutes_per_case": self.minutes_per_case,
            "shift_start": self.shift_start,
        }


def _minutes(
    like: int,
    flush: int,
    dry: int,
    wet: int,
    validated: int,
) -> dict[str, int]:
    return {
        "continue": 0,
        "like_to_like": like,
        "flush": flush,
        "dry_clean": dry,
        "wet_cip": wet,
        "validated_cip": validated,
    }


def _crew(like: int, flush: int, dry: int, wet: int, validated: int) -> dict[str, int]:
    return {
        "continue": 0,
        "like_to_like": like,
        "flush": flush,
        "dry_clean": dry,
        "wet_cip": wet,
        "validated_cip": validated,
    }


PRESETS: dict[str, LinePolicy] = {
    "bakery_shared": LinePolicy(
        id="bakery_shared",
        name="Shared bakery",
        like_grade="like_to_like",
        default_clean="wet_cip",
        priority=("peanut", "sesame", "tree_nut"),
        tool_allergens=("peanut", "sesame", "tree_nut"),
        minutes=_minutes(15, 25, 40, 90, 150),
        operators=_crew(1, 1, 2, 2, 3),
        swab_grades=("validated_cip",),
        minutes_per_case=1.2,
        shift_start="06:00",
    ),
    "snack_dry": LinePolicy(
        id="snack_dry",
        name="Dry snack",
        like_grade="like_to_like",
        default_clean="dry_clean",
        priority=("peanut", "sesame"),
        tool_allergens=("peanut", "sesame"),
        minutes=_minutes(8, 15, 30, 60, 100),
        operators=_crew(1, 1, 1, 2, 3),
        swab_grades=("validated_cip",),
        minutes_per_case=0.4,
        shift_start="06:00",
    ),
    "dairy_fill": LinePolicy(
        id="dairy_fill",
        name="Dairy fill",
        like_grade="flush",
        default_clean="wet_cip",
        priority=(),
        tool_allergens=(),
        minutes=_minutes(10, 20, 35, 80, 120),
        operators=_crew(1, 1, 1, 2, 3),
        swab_grades=("validated_cip",),
        minutes_per_case=0.6,
        shift_start="05:30",
    ),
    "kit_pack": LinePolicy(
        id="kit_pack",
        name="Kitting / VAS",
        like_grade="like_to_like",
        default_clean="dry_clean",
        priority=("peanut",),
        tool_allergens=("peanut", "tree_nut"),
        minutes=_minutes(5, 10, 20, 45, 75),
        operators=_crew(1, 1, 1, 2, 2),
        swab_grades=("validated_cip",),
        minutes_per_case=2.0,
        shift_start="07:00",
    ),
    "nut_butter": LinePolicy(
        id="nut_butter",
        name="Nut butter",
        like_grade="like_to_like",
        default_clean="wet_cip",
        priority=("peanut", "tree_nut"),
        tool_allergens=("peanut", "tree_nut"),
        minutes=_minutes(12, 20, 40, 90, 180),
        operators=_crew(1, 1, 2, 2, 3),
        swab_grades=("validated_cip",),
        minutes_per_case=0.9,
        shift_start="06:00",
    ),
}


def get_preset(key: str) -> LinePolicy:
    if key not in PRESETS:
        known = ", ".join(sorted(PRESETS))
        raise ValueError(f"Unknown MixRule preset '{key}'. Known: {known}")
    return PRESETS[key]


def presets_payload() -> dict[str, object]:
    return {
        "policies": [PRESETS[key].as_dict() for key in sorted(PRESETS)],
        "allergens": list(ALLERGENS),
        "claims": list(CLAIMS),
        "forms": list(FORMS),
        "grades": list(GRADES),
        "rule": (
            "Carryover is outgoing allergens the next SKU does not contain. "
            "Empty carryover is like-to-like (flush on dairy fill). "
            "Peanut, sesame, or tree nut in carryover — and allergen-free or gluten-free "
            "claim upgrades — take a validated CIP plus an allergen swab hold. "
            "Other carryover uses the line's default dry clean or wet CIP. "
            "Same SKU continues with no wash. MixRule can resequence unpinned jobs, "
            "plain SKUs first, if that cuts CIP minutes without adding late jobs."
        ),
    }
