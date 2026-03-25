from dataclasses import dataclass, field
from collections import defaultdict
from datetime import datetime
from ccat.models.result import QuestionResult, Outcome


@dataclass
class CategoryStats:
    correct: int = 0
    attempted: int = 0
    total_seconds: float = 0.0

    @property
    def accuracy(self) -> float:
        return self.correct / self.attempted if self.attempted > 0 else 0.0

    @property
    def avg_seconds(self) -> float:
        return self.total_seconds / self.attempted if self.attempted > 0 else 0.0


@dataclass
class SessionResult:
    results: list[QuestionResult]
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    total_seconds: float = 0.0
    mode: str = "exam"  # "exam", "drill", or "sprint"

    @property
    def correct_count(self) -> int:
        return sum(1 for r in self.results if r.outcome == Outcome.CORRECT)

    @property
    def answered_count(self) -> int:
        return sum(1 for r in self.results if r.outcome in (Outcome.CORRECT, Outcome.INCORRECT))

    @property
    def skipped_count(self) -> int:
        return sum(1 for r in self.results if r.outcome == Outcome.SKIPPED)

    @property
    def unseen_count(self) -> int:
        return sum(1 for r in self.results if r.outcome == Outcome.UNSEEN)

    @property
    def avg_response_seconds(self) -> float:
        answered = [r for r in self.results if r.outcome in (Outcome.CORRECT, Outcome.INCORRECT)]
        if not answered:
            return 0.0
        return sum(r.response_seconds for r in answered) / len(answered)

    @property
    def by_category(self) -> dict[str, CategoryStats]:
        stats: dict[str, CategoryStats] = defaultdict(CategoryStats)
        for r in self.results:
            if r.outcome in (Outcome.CORRECT, Outcome.INCORRECT):
                s = stats[r.category]
                s.attempted += 1
                s.total_seconds += r.response_seconds
                if r.outcome == Outcome.CORRECT:
                    s.correct += 1
        return dict(stats)

    @property
    def by_difficulty(self) -> dict[str, CategoryStats]:
        stats: dict[str, CategoryStats] = defaultdict(CategoryStats)
        for r in self.results:
            if r.outcome in (Outcome.CORRECT, Outcome.INCORRECT):
                s = stats[r.difficulty]
                s.attempted += 1
                s.total_seconds += r.response_seconds
                if r.outcome == Outcome.CORRECT:
                    s.correct += 1
        return dict(stats)

    @classmethod
    def from_results(cls, results: list[QuestionResult], total_seconds: float = 0.0, mode: str = "exam") -> "SessionResult":
        return cls(results=results, total_seconds=total_seconds, mode=mode)
