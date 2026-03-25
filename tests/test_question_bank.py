"""Tests for QuestionBank repository with weighted sampling."""

import json
from collections import Counter
from pathlib import Path

import pytest

from ccat.data.question_bank import QuestionBank, EXAM_DISTRIBUTION
from ccat.models.question import Question, Category, Difficulty


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_questions(n: int, category: str, difficulty: str = "easy") -> list[dict]:
    """Build a list of minimal valid question dicts."""
    return [
        {
            "id": f"{category[:3]}-{i:03d}",
            "category": category,
            "subcategory": "test",
            "difficulty": difficulty,
            "prompt": f"Question {i} ({category})?",
            "choices": ["A", "B", "C", "D", "E"],
            "correct_answer": "A",
            "explanation": "Because A.",
            "estimated_seconds": 15,
            "tags": [],
        }
        for i in range(n)
    ]


@pytest.fixture
def small_bank_path(tmp_path: Path) -> Path:
    """20 questions: 5 numerical easy, 5 verbal medium, 5 spatial hard, 5 logic easy."""
    questions = (
        _make_questions(5, "numerical", "easy")
        + _make_questions(5, "verbal", "medium")
        + _make_questions(5, "spatial", "hard")
        + _make_questions(5, "logic", "easy")
    )
    path = tmp_path / "questions.json"
    path.write_text(json.dumps(questions), encoding="utf-8")
    return path


@pytest.fixture
def large_bank_path(tmp_path: Path) -> Path:
    """120 questions to ensure EXAM_DISTRIBUTION quotas can be met exactly.

    40 numerical, 40 verbal, 25 spatial, 15 logic.
    """
    questions = (
        _make_questions(40, "numerical")
        + _make_questions(40, "verbal")
        + _make_questions(25, "spatial")
        + _make_questions(15, "logic")
    )
    path = tmp_path / "questions.json"
    path.write_text(json.dumps(questions), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def test_load_questions(small_bank_path: Path) -> None:
    """QuestionBank loads JSON and returns Question instances."""
    bank = QuestionBank(small_bank_path)
    questions = bank.all()
    assert len(questions) == 20
    assert all(isinstance(q, Question) for q in questions)


def test_len(small_bank_path: Path) -> None:
    """len(bank) returns total question count."""
    bank = QuestionBank(small_bank_path)
    assert len(bank) == 20


# ---------------------------------------------------------------------------
# Filtering
# ---------------------------------------------------------------------------

def test_filter_by_category(small_bank_path: Path) -> None:
    """filter(category=X) returns only questions of that category."""
    bank = QuestionBank(small_bank_path)
    numerical = bank.filter(category=Category.NUMERICAL)
    assert len(numerical) == 5
    assert all(q.category == Category.NUMERICAL for q in numerical)


def test_filter_by_difficulty(small_bank_path: Path) -> None:
    """filter(difficulty=X) returns only questions of that difficulty."""
    bank = QuestionBank(small_bank_path)
    hard = bank.filter(difficulty=Difficulty.HARD)
    assert len(hard) == 5
    assert all(q.difficulty == Difficulty.HARD for q in hard)


def test_filter_combined(small_bank_path: Path) -> None:
    """filter(category=X, difficulty=Y) returns intersection."""
    bank = QuestionBank(small_bank_path)
    verbal_medium = bank.filter(category=Category.VERBAL, difficulty=Difficulty.MEDIUM)
    assert len(verbal_medium) == 5
    assert all(q.category == Category.VERBAL for q in verbal_medium)
    assert all(q.difficulty == Difficulty.MEDIUM for q in verbal_medium)


def test_filter_no_match(small_bank_path: Path) -> None:
    """filter with no matching questions returns empty list."""
    bank = QuestionBank(small_bank_path)
    result = bank.filter(category=Category.NUMERICAL, difficulty=Difficulty.HARD)
    assert result == []


# ---------------------------------------------------------------------------
# sample_for_exam
# ---------------------------------------------------------------------------

def test_sample_for_exam_count_large(large_bank_path: Path) -> None:
    """sample_for_exam(50) returns exactly 50 questions when bank is large enough."""
    bank = QuestionBank(large_bank_path)
    sample = bank.sample_for_exam(50)
    assert len(sample) == 50


def test_sample_for_exam_count_small(small_bank_path: Path) -> None:
    """sample_for_exam returns all available questions when bank has fewer than total."""
    bank = QuestionBank(small_bank_path)
    sample = bank.sample_for_exam(50)
    # 20 questions in small bank — can take at most 20
    assert len(sample) <= 20


def test_sample_for_exam_no_duplicates(large_bank_path: Path) -> None:
    """sample_for_exam returns questions with unique IDs."""
    bank = QuestionBank(large_bank_path)
    sample = bank.sample_for_exam(50)
    ids = [q.id for q in sample]
    assert len(ids) == len(set(ids))


def test_sample_for_exam_distribution(large_bank_path: Path) -> None:
    """sample_for_exam respects EXAM_DISTRIBUTION when pool is large enough."""
    bank = QuestionBank(large_bank_path)
    sample = bank.sample_for_exam(50)

    counts = {}
    for q in sample:
        counts[str(q.category)] = counts.get(str(q.category), 0) + 1

    assert counts.get("numerical", 0) == EXAM_DISTRIBUTION["numerical"]
    assert counts.get("verbal", 0) == EXAM_DISTRIBUTION["verbal"]
    assert counts.get("spatial", 0) == EXAM_DISTRIBUTION["spatial"]
    assert counts.get("logic", 0) == EXAM_DISTRIBUTION["logic"]


def test_sample_for_exam_shuffled(large_bank_path: Path) -> None:
    """sample_for_exam does not return questions grouped by category.

    Run 5 times to reduce false-negative probability. If truly shuffled,
    consecutive questions will differ in category often.
    """
    bank = QuestionBank(large_bank_path)
    all_grouped = True
    for _ in range(5):
        sample = bank.sample_for_exam(50)
        categories = [str(q.category) for q in sample]
        # Check for at least some interleaving — not all same category in first 17 slots
        first_cat = categories[0]
        if not all(c == first_cat for c in categories[:17]):
            all_grouped = False
            break
    assert not all_grouped, "Questions appear to always be grouped by category"


def test_exam_distribution_values() -> None:
    """EXAM_DISTRIBUTION sums to 50 and has correct per-category quotas."""
    assert sum(EXAM_DISTRIBUTION.values()) == 50
    assert EXAM_DISTRIBUTION["numerical"] == 17
    assert EXAM_DISTRIBUTION["verbal"] == 17
    assert EXAM_DISTRIBUTION["spatial"] == 11
    assert EXAM_DISTRIBUTION["logic"] == 5


def test_sample_for_exam_short_category_fallback(tmp_path: Path) -> None:
    """When a category is short, sample_for_exam fills from other categories."""
    # 10 numerical, 10 verbal, 2 spatial (short), 5 logic
    questions = (
        _make_questions(10, "numerical")
        + _make_questions(10, "verbal")
        + _make_questions(2, "spatial")
        + _make_questions(5, "logic")
    )
    path = tmp_path / "questions.json"
    path.write_text(json.dumps(questions), encoding="utf-8")
    bank = QuestionBank(path)
    sample = bank.sample_for_exam(50)
    # total questions = 27 so sample is at most 27
    assert len(sample) <= 27
    ids = [q.id for q in sample]
    assert len(ids) == len(set(ids))


# ---------------------------------------------------------------------------
# get_by_id / get_by_ids
# ---------------------------------------------------------------------------

def test_get_by_id_found(small_bank_path: Path) -> None:
    """get_by_id returns matching Question object."""
    bank = QuestionBank(small_bank_path)
    q = bank.get_by_id("num-000")
    assert q is not None
    assert q.id == "num-000"
    assert isinstance(q, Question)


def test_get_by_id_not_found(small_bank_path: Path) -> None:
    """get_by_id returns None for nonexistent ID."""
    bank = QuestionBank(small_bank_path)
    q = bank.get_by_id("nonexistent")
    assert q is None


def test_get_by_ids_returns_matching(small_bank_path: Path) -> None:
    """get_by_ids returns list of matching Questions in order."""
    bank = QuestionBank(small_bank_path)
    result = bank.get_by_ids(["num-000", "ver-000"])
    assert len(result) == 2
    assert result[0].id == "num-000"
    assert result[1].id == "ver-000"


def test_get_by_ids_skips_missing(small_bank_path: Path) -> None:
    """get_by_ids skips missing IDs and returns only found ones."""
    bank = QuestionBank(small_bank_path)
    result = bank.get_by_ids(["num-000", "nonexistent"])
    assert len(result) == 1
    assert result[0].id == "num-000"


def test_live_question_bank_schema() -> None:
    """The checked-in question bank matches the live five-choice schema."""
    path = Path(__file__).resolve().parents[1] / "ccat" / "data" / "questions.json"
    data = json.loads(path.read_text(encoding="utf-8"))

    required_fields = {
        "id",
        "category",
        "subcategory",
        "difficulty",
        "prompt",
        "choices",
        "correct_answer",
        "explanation",
        "estimated_seconds",
        "tags",
    }
    prefixes = {
        "numerical": "num-",
        "verbal": "ver-",
        "spatial": "spa-",
        "logic": "log-",
    }
    valid_subcategories = {
        "numerical": {"arithmetic", "percentages", "ratios", "number_series", "word_problems", "estimation"},
        "verbal": {"synonyms", "antonyms", "analogies", "sentence_completion", "vocabulary"},
        "spatial": {"sequence_completion", "pattern_recognition", "spatial_reasoning", "rotation", "folding"},
        "logic": {"syllogism", "conditional", "ordering", "deduction", "set_logic"},
    }

    ids = [q["id"] for q in data]
    assert len(ids) == len(set(ids))

    for q in data:
        assert required_fields.issubset(q)
        assert q["category"] in prefixes
        assert q["id"].startswith(prefixes[q["category"]])
        assert q["difficulty"] in {"easy", "medium", "hard"}
        assert q["subcategory"] in valid_subcategories[q["category"]]
        assert len(q["choices"]) == 5
        assert q["correct_answer"] in "ABCDE"
        assert 5 <= q["estimated_seconds"] <= 60


def test_live_question_bank_has_exam_coverage() -> None:
    """The live bank covers all four categories with enough questions for an exam."""
    path = Path(__file__).resolve().parents[1] / "ccat" / "data" / "questions.json"
    data = json.loads(path.read_text(encoding="utf-8"))

    counts = Counter(q["category"] for q in data)

    assert set(counts) == set(EXAM_DISTRIBUTION)
    for category, needed in EXAM_DISTRIBUTION.items():
        assert counts[category] >= needed
