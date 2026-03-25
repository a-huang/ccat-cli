from dataclasses import dataclass
from enum import StrEnum


class Outcome(StrEnum):
    CORRECT = "correct"
    INCORRECT = "incorrect"
    SKIPPED = "skipped"
    UNSEEN = "unseen"    # time expired before question was presented


@dataclass
class QuestionResult:
    question_id: str
    category: str
    difficulty: str
    outcome: Outcome
    user_answer: str | None    # None if skipped or unseen
    correct_answer: str
    response_seconds: float    # 0.0 if skipped/unseen
