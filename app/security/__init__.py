"""Web Security Lab 相关模块（难度分层等）。"""

from app.security.difficulty import (
    DIFFICULTIES,
    DIFFICULTY_EASY,
    DIFFICULTY_INSANE,
    DIFFICULTY_LABELS,
    DIFFICULTY_MEDIUM,
    get_difficulty,
    reset_difficulty,
    set_difficulty,
)

__all__ = [
    'DIFFICULTIES',
    'DIFFICULTY_EASY',
    'DIFFICULTY_MEDIUM',
    'DIFFICULTY_INSANE',
    'DIFFICULTY_LABELS',
    'get_difficulty',
    'set_difficulty',
    'reset_difficulty',
]
