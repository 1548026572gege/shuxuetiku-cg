from fastapi import APIRouter

from app.core.constants import (
    DIFFICULTY_LABELS,
    KP_LEVELS,
    MASTERY_LABELS,
    ORIGINS,
    QUESTION_STATUS,
    QUESTION_TYPES,
    STAGES,
    WRONG_REASONS,
)

router = APIRouter()


def _items(mapping: dict[int, str]) -> list[dict]:
    return [{"value": key, "label": value} for key, value in mapping.items()]


@router.get("/dictionaries", summary="字典项")
def dictionaries() -> dict:
    return {
        "question_types": _items(QUESTION_TYPES),
        "difficulties": _items(DIFFICULTY_LABELS),
        "question_status": _items(QUESTION_STATUS),
        "mastery": _items(MASTERY_LABELS),
        "kp_levels": _items(KP_LEVELS),
        "origins": list(ORIGINS),
        "stages": list(STAGES),
        "wrong_reasons": list(WRONG_REASONS),
    }
