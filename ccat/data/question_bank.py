"""Question bank repository with CCAT-weighted sampling.

Loads questions from a JSON file and provides filtering and sampling
with the target category distribution for a 50-question CCAT-style exam.
"""

import json
import random
from collections import defaultdict
from pathlib import Path

from ccat.models.question import Category, Difficulty, Question

# CCAT target distribution for 50-question exam (per QBANK-05)
# ~34% numerical, ~34% verbal, ~22% spatial, ~10% logic
EXAM_DISTRIBUTION: dict[str, int] = {
    "numerical": 17,
    "verbal": 17,
    "spatial": 11,
    "logic": 5,
}


class QuestionBank:
    """Repository for loading, filtering, and sampling exam questions."""

    def __init__(self, path: Path | None = None) -> None:
        if path is None:
            path = Path(__file__).parent / "questions.json"
        with path.open(encoding="utf-8") as f:
            raw = json.load(f)
        self._questions: list[Question] = [Question.from_dict(d) for d in raw]

    def __len__(self) -> int:
        return len(self._questions)

    def all(self) -> list[Question]:
        """Return all questions as a list."""
        return list(self._questions)

    def filter(
        self,
        category: Category | None = None,
        difficulty: Difficulty | None = None,
    ) -> list[Question]:
        """Return questions matching all provided filter criteria.

        Parameters
        ----------
        category:
            If provided, restrict to questions in this category.
        difficulty:
            If provided, restrict to questions of this difficulty.

        Returns
        -------
        list[Question]
            Questions matching all filters. Empty list if none match.
        """
        result = self._questions
        if category is not None:
            result = [q for q in result if q.category == category]
        if difficulty is not None:
            result = [q for q in result if q.difficulty == difficulty]
        return result

    def sample_for_exam(self, total: int = 50) -> list[Question]:
        """Return a shuffled sample of ``total`` questions using CCAT distribution.

        Samples without replacement within each category using EXAM_DISTRIBUTION
        quotas. If a category has fewer questions than its quota, all available
        questions from that category are taken and the shortfall is filled from
        the remaining pool (any category).

        Parameters
        ----------
        total:
            Target number of questions. Default 50 (standard CCAT exam size).

        Returns
        -------
        list[Question]
            Shuffled list with no duplicate question IDs.
        """
        by_category: dict[str, list[Question]] = defaultdict(list)
        for q in self._questions:
            by_category[str(q.category)].append(q)

        selected: list[Question] = []
        shortfall = 0

        for cat, count in EXAM_DISTRIBUTION.items():
            pool = by_category.get(cat, [])
            take = min(count, len(pool))
            selected.extend(random.sample(pool, take))
            shortfall += count - take

        # Fill any shortfall from questions not yet selected
        if shortfall > 0:
            selected_ids = {q.id for q in selected}
            extras = [q for q in self._questions if q.id not in selected_ids]
            fill = min(shortfall, len(extras))
            if fill > 0:
                selected.extend(random.sample(extras, fill))

        random.shuffle(selected)
        return selected[:total]

    def get_by_id(self, question_id: str) -> Question | None:
        """Look up a single question by its ID.

        Parameters
        ----------
        question_id:
            The question ID to find.

        Returns
        -------
        Question | None
            The matching Question, or None if not found.
        """
        for q in self._questions:
            if q.id == question_id:
                return q
        return None

    def get_by_ids(self, question_ids: list[str]) -> list[Question]:
        """Look up multiple questions by ID, preserving order.

        Skips IDs that are not found in the bank.

        Parameters
        ----------
        question_ids:
            List of question IDs to look up.

        Returns
        -------
        list[Question]
            Found questions in the order of the input IDs.
        """
        id_set = set(question_ids)
        lookup = {q.id: q for q in self._questions if q.id in id_set}
        return [lookup[qid] for qid in question_ids if qid in lookup]
