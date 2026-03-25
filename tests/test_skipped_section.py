"""Tests for the Skipped Questions section in show_score_report.

Plan 01-07: Verifies that skipped questions get a dedicated review section
in the post-exam score report, with correct answer and explanation.
"""

import pytest
from ccat.display import cli
from ccat.models.question import Question, Category, Difficulty
from ccat.models.result import QuestionResult, Outcome


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def no_ansi(monkeypatch):
    """Disable ANSI codes for easier assertions."""
    monkeypatch.setattr(cli, "BOLD", "")
    monkeypatch.setattr(cli, "RESET", "")
    monkeypatch.setattr(cli, "GREEN", "")
    monkeypatch.setattr(cli, "RED", "")
    monkeypatch.setattr(cli, "YELLOW", "")
    monkeypatch.setattr(cli, "DIM", "")


@pytest.fixture
def sample_questions():
    """Two questions for testing review sections."""
    return [
        Question(
            id="num-001",
            category=Category.NUMERICAL,
            subcategory="arithmetic",
            difficulty=Difficulty.EASY,
            prompt="What is 15% of 80?",
            choices=["10", "12", "15", "18"],
            correct_answer="B",
            explanation="15% of 80 = 0.15 x 80 = 12",
            estimated_seconds=15,
            tags=["percentage"],
        ),
        Question(
            id="verb-001",
            category=Category.VERBAL,
            subcategory="analogies",
            difficulty=Difficulty.MEDIUM,
            prompt="Hot is to cold as up is to:",
            choices=["Left", "Down", "Right", "Sideways"],
            correct_answer="B",
            explanation="Hot/cold and up/down are antonym pairs.",
            estimated_seconds=12,
            tags=["antonyms"],
        ),
    ]


@pytest.fixture
def base_summary():
    """Minimal summary dict for show_score_report."""
    return {
        "correct": 0,
        "total": 2,
        "pct_of_total": 0.0,
        "attempted": 0,
        "skipped": 2,
        "unseen": 0,
    }


@pytest.fixture
def base_pacing():
    """Minimal pacing dict for show_score_report."""
    return {
        "avg_seconds": 0.0,
        "pace_vs_target": -18.0,
    }


def _make_result(question_id, outcome, user_answer=None, correct_answer="B"):
    """Helper to build QuestionResult objects."""
    return QuestionResult(
        question_id=question_id,
        category="numerical",
        difficulty="easy",
        outcome=Outcome(outcome),
        user_answer=user_answer,
        correct_answer=correct_answer,
        response_seconds=0.0 if outcome == "skipped" else 10.0,
    )


# ---------------------------------------------------------------------------
# Test 1: Skipped section appears with header and count
# ---------------------------------------------------------------------------

def test_skipped_section_header_appears(
    capsys, monkeypatch, sample_questions, base_summary, base_pacing,
):
    """When results contain SKIPPED outcomes, output includes
    'Skipped Questions (N):' header where N is the count."""
    results = [
        _make_result("num-001", "skipped"),
        _make_result("verb-001", "skipped"),
    ]
    # Stub input() calls (missed section's "Press Enter" and skipped section's)
    monkeypatch.setattr("builtins.input", lambda *a, **kw: "")

    cli.show_score_report(
        summary=base_summary,
        category_breakdown={},
        difficulty_breakdown={},
        pacing=base_pacing,
        results=results,
        questions=sample_questions,
    )
    out = capsys.readouterr().out
    assert "Skipped Questions (2):" in out


# ---------------------------------------------------------------------------
# Test 2: Skipped question shows prompt, correct answer, explanation
# ---------------------------------------------------------------------------

def test_skipped_question_shows_details(
    capsys, monkeypatch, sample_questions, base_summary, base_pacing,
):
    """For each skipped question, output includes the question prompt,
    correct answer marked with '<-- correct', and the explanation."""
    results = [_make_result("num-001", "skipped")]
    base_summary["skipped"] = 1
    monkeypatch.setattr("builtins.input", lambda *a, **kw: "")

    cli.show_score_report(
        summary=base_summary,
        category_breakdown={},
        difficulty_breakdown={},
        pacing=base_pacing,
        results=results,
        questions=sample_questions,
    )
    out = capsys.readouterr().out
    assert "What is 15% of 80?" in out
    assert "<-- correct" in out
    assert "15% of 80 = 0.15 x 80 = 12" in out


# ---------------------------------------------------------------------------
# Test 3: No skipped section when nothing was skipped
# ---------------------------------------------------------------------------

def test_no_skipped_section_when_none_skipped(
    capsys, monkeypatch, sample_questions, base_pacing,
):
    """When results contain NO skipped outcomes, 'Skipped Questions'
    does NOT appear in output."""
    results = [
        _make_result("num-001", "correct", user_answer="B"),
        _make_result("verb-001", "incorrect", user_answer="A"),
    ]
    summary = {
        "correct": 1,
        "total": 2,
        "pct_of_total": 50.0,
        "attempted": 2,
        "skipped": 0,
        "unseen": 0,
    }
    monkeypatch.setattr("builtins.input", lambda *a, **kw: "")

    cli.show_score_report(
        summary=summary,
        category_breakdown={},
        difficulty_breakdown={},
        pacing=base_pacing,
        results=results,
        questions=sample_questions,
    )
    out = capsys.readouterr().out
    assert "Skipped Questions" not in out


# ---------------------------------------------------------------------------
# Test 4: Both missed and skipped sections appear in correct order
# ---------------------------------------------------------------------------

def test_missed_before_skipped(
    capsys, monkeypatch, sample_questions, base_pacing,
):
    """When results contain BOTH missed and skipped, both sections appear
    with missed first, skipped second."""
    results = [
        _make_result("num-001", "incorrect", user_answer="A"),
        _make_result("verb-001", "skipped"),
    ]
    summary = {
        "correct": 0,
        "total": 2,
        "pct_of_total": 0.0,
        "attempted": 1,
        "skipped": 1,
        "unseen": 0,
    }
    monkeypatch.setattr("builtins.input", lambda *a, **kw: "")

    cli.show_score_report(
        summary=summary,
        category_breakdown={},
        difficulty_breakdown={},
        pacing=base_pacing,
        results=results,
        questions=sample_questions,
    )
    out = capsys.readouterr().out

    # Both sections present
    assert "Missed Questions (1):" in out
    assert "Skipped Questions (1):" in out

    # Missed appears before skipped
    missed_pos = out.index("Missed Questions")
    skipped_pos = out.index("Skipped Questions")
    assert missed_pos < skipped_pos
