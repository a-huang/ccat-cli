"""Unit tests for all domain models: Question, QuestionResult, SessionResult."""
import json
import pytest
from dataclasses import asdict

from ccat.models.question import Category, Difficulty, Question
from ccat.models.result import Outcome, QuestionResult
from ccat.models.session import SessionResult, CategoryStats


# ---------------------------------------------------------------------------
# Category enum
# ---------------------------------------------------------------------------

def test_category_enum_values():
    assert Category.NUMERICAL == "numerical"
    assert Category.VERBAL == "verbal"
    assert Category.LOGIC == "logic"
    assert Category.SPATIAL == "spatial"
    assert len(Category) == 4


def test_difficulty_enum_values():
    assert Difficulty.EASY == "easy"
    assert Difficulty.MEDIUM == "medium"
    assert Difficulty.HARD == "hard"
    assert len(Difficulty) == 3


def test_enum_string_coercion():
    assert Category("numerical") == Category.NUMERICAL
    assert Category("verbal") == Category.VERBAL
    assert Category("logic") == Category.LOGIC
    assert Category("spatial") == Category.SPATIAL
    assert Difficulty("easy") == Difficulty.EASY
    assert Difficulty("medium") == Difficulty.MEDIUM
    assert Difficulty("hard") == Difficulty.HARD


# ---------------------------------------------------------------------------
# Question dataclass
# ---------------------------------------------------------------------------

def _sample_question_dict(**overrides) -> dict:
    base = {
        "id": "num-001",
        "category": "numerical",
        "subcategory": "arithmetic",
        "difficulty": "easy",
        "prompt": "What is 2 + 2?",
        "choices": ["A. 3", "B. 4", "C. 5", "D. 6"],
        "correct_answer": "B",
        "explanation": "2 + 2 = 4",
        "estimated_seconds": 15,
        "tags": ["addition", "basic"],
    }
    base.update(overrides)
    return base


def test_question_from_dict_complete():
    d = _sample_question_dict()
    q = Question.from_dict(d)
    assert q.id == "num-001"
    assert q.category == Category.NUMERICAL
    assert q.subcategory == "arithmetic"
    assert q.difficulty == Difficulty.EASY
    assert q.prompt == "What is 2 + 2?"
    assert q.choices == ["A. 3", "B. 4", "C. 5", "D. 6"]
    assert q.correct_answer == "B"
    assert q.explanation == "2 + 2 = 4"
    assert q.estimated_seconds == 15
    assert q.tags == ["addition", "basic"]


def test_question_from_dict_default_tags():
    d = _sample_question_dict()
    del d["tags"]
    q = Question.from_dict(d)
    assert q.tags == []


def test_question_from_dict_invalid_category():
    d = _sample_question_dict(category="invalid_category")
    with pytest.raises(ValueError):
        Question.from_dict(d)


def test_question_from_dict_invalid_difficulty():
    d = _sample_question_dict(difficulty="ultra_hard")
    with pytest.raises(ValueError):
        Question.from_dict(d)


# ---------------------------------------------------------------------------
# Outcome enum
# ---------------------------------------------------------------------------

def test_outcome_enum_values():
    assert Outcome.CORRECT == "correct"
    assert Outcome.INCORRECT == "incorrect"
    assert Outcome.SKIPPED == "skipped"
    assert Outcome.UNSEEN == "unseen"
    assert len(Outcome) == 4


# ---------------------------------------------------------------------------
# QuestionResult dataclass
# ---------------------------------------------------------------------------

def test_question_result_fields():
    r = QuestionResult(
        question_id="q1",
        category="numerical",
        difficulty="easy",
        outcome=Outcome.CORRECT,
        user_answer="A",
        correct_answer="A",
        response_seconds=5.0,
    )
    assert r.question_id == "q1"
    assert r.category == "numerical"
    assert r.difficulty == "easy"
    assert r.outcome == Outcome.CORRECT
    assert r.user_answer == "A"
    assert r.correct_answer == "A"
    assert r.response_seconds == 5.0


def test_question_result_skipped_user_answer_none():
    r = QuestionResult("q2", "verbal", "medium", Outcome.SKIPPED, None, "B", 0.0)
    assert r.user_answer is None
    assert r.response_seconds == 0.0


# ---------------------------------------------------------------------------
# SessionResult computed properties
# ---------------------------------------------------------------------------

def _make_mixed_session() -> SessionResult:
    results = [
        QuestionResult("q1", "numerical", "easy", Outcome.CORRECT, "A", "A", 5.0),
        QuestionResult("q2", "verbal", "medium", Outcome.INCORRECT, "B", "A", 8.0),
        QuestionResult("q3", "numerical", "easy", Outcome.SKIPPED, None, "C", 0.0),
        QuestionResult("q4", "logic", "hard", Outcome.UNSEEN, None, "D", 0.0),
    ]
    return SessionResult.from_results(results)


def test_session_result_counts():
    sr = _make_mixed_session()
    assert sr.correct_count == 1
    assert sr.answered_count == 2
    assert sr.skipped_count == 1
    assert sr.unseen_count == 1


def test_session_result_avg_response_seconds():
    sr = _make_mixed_session()
    # Only q1 (5.0s) and q2 (8.0s) are answered; avg = (5.0 + 8.0) / 2 = 6.5
    assert abs(sr.avg_response_seconds - 6.5) < 0.001


def test_session_result_avg_response_seconds_no_answered():
    results = [
        QuestionResult("q1", "numerical", "easy", Outcome.SKIPPED, None, "A", 0.0),
        QuestionResult("q2", "verbal", "medium", Outcome.UNSEEN, None, "B", 0.0),
    ]
    sr = SessionResult.from_results(results)
    assert sr.avg_response_seconds == 0.0


def test_session_result_by_category():
    sr = _make_mixed_session()
    by_cat = sr.by_category
    # numerical: q1 correct (5s) + q3 skipped (not counted)
    assert "numerical" in by_cat
    assert by_cat["numerical"].correct == 1
    assert by_cat["numerical"].attempted == 1
    # verbal: q2 incorrect (8s)
    assert "verbal" in by_cat
    assert by_cat["verbal"].correct == 0
    assert by_cat["verbal"].attempted == 1
    # logic: q4 unseen (not counted)
    assert "logic" not in by_cat


def test_session_result_by_difficulty():
    sr = _make_mixed_session()
    by_diff = sr.by_difficulty
    # easy: q1 correct (5s) + q3 skipped (not counted)
    assert "easy" in by_diff
    assert by_diff["easy"].correct == 1
    assert by_diff["easy"].attempted == 1
    # medium: q2 incorrect (8s)
    assert "medium" in by_diff
    assert by_diff["medium"].correct == 0
    assert by_diff["medium"].attempted == 1
    # hard: q4 unseen (not counted)
    assert "hard" not in by_diff


# ---------------------------------------------------------------------------
# CategoryStats
# ---------------------------------------------------------------------------

def test_category_stats_empty():
    stats = CategoryStats()
    assert stats.accuracy == 0.0
    assert stats.avg_seconds == 0.0


def test_category_stats_with_data():
    stats = CategoryStats(correct=3, attempted=5, total_seconds=25.0)
    assert stats.accuracy == pytest.approx(0.6)
    assert stats.avg_seconds == pytest.approx(5.0)


# ---------------------------------------------------------------------------
# JSON serialization
# ---------------------------------------------------------------------------

def test_asdict_json_serializable():
    r = QuestionResult("q1", "numerical", "easy", Outcome.CORRECT, "A", "A", 5.0)
    d = asdict(r)
    # Should not raise
    serialized = json.dumps(d)
    loaded = json.loads(serialized)
    assert loaded["outcome"] == "correct"
    assert loaded["user_answer"] == "A"
    assert loaded["response_seconds"] == 5.0


# ---------------------------------------------------------------------------
# SessionResult mode field (Phase 2 addition)
# ---------------------------------------------------------------------------

def test_session_result_mode_default():
    """SessionResult() has mode == 'exam' by default."""
    sr = SessionResult(results=[])
    assert sr.mode == "exam"


def test_session_result_mode_drill():
    """SessionResult(mode='drill') stores 'drill'."""
    sr = SessionResult(results=[], mode="drill")
    assert sr.mode == "drill"


def test_session_result_from_results_mode_default():
    """from_results() defaults mode to 'exam'."""
    sr = SessionResult.from_results([])
    assert sr.mode == "exam"


def test_session_result_from_results_mode_sprint():
    """from_results(mode='sprint') stores 'sprint'."""
    sr = SessionResult.from_results([], mode="sprint")
    assert sr.mode == "sprint"
