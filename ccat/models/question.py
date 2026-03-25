from dataclasses import dataclass, field
from enum import StrEnum


class Category(StrEnum):
    NUMERICAL = "numerical"
    VERBAL = "verbal"
    LOGIC = "logic"
    SPATIAL = "spatial"


class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


@dataclass
class Question:
    id: str
    category: Category
    subcategory: str
    difficulty: Difficulty
    prompt: str
    choices: list[str]
    correct_answer: str      # "A", "B", "C", "D", or "E"
    explanation: str
    estimated_seconds: int
    tags: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "Question":
        return cls(
            id=d["id"],
            category=Category(d["category"]),
            subcategory=d["subcategory"],
            difficulty=Difficulty(d["difficulty"]),
            prompt=d["prompt"],
            choices=d["choices"],
            correct_answer=d["correct_answer"],
            explanation=d["explanation"],
            estimated_seconds=d["estimated_seconds"],
            tags=d.get("tags", []),
        )
