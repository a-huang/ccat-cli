"""Tests for the Skipped Questions section in show_drill_report and show_sprint_report.

Plan 02-04: Verifies that drill and sprint reports show a dedicated review
section for skipped questions with correct answers and explanations, following
the same pattern as show_score_report (added in plan 01-07).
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
# Drill report fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def drill_summary():
    """Summary dict for drill report with some skipped questions."""
    return {
        "correct": 0,
        "attempted": 0,
        "total": 2,
        "pct_of_attempted": 0.0,
    }


@pytest.fixture
def drill_pacing():
    """Pacing dict for drill report."""
    return {
        "avg_seconds": 0.0,
        "pace_vs_target": -18.0,
    }


# ---------------------------------------------------------------------------
# Sprint report fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sprint_summary():
    """Summary dict for sprint report with some skipped questions."""
    return {
        "correct": 0,
        "attempted": 0,
        "total": 2,
        "unseen": 0,
        "pct_of_attempted": 0.0,
    }


@pytest.fixture
def sprint_pacing():
    """Pacing dict for sprint report."""
    return {
        "avg_seconds": 0.0,
        "pace_vs_target": -18.0,
    }


# ---------------------------------------------------------------------------
# Test 1: show_drill_report with skipped results includes header
# ---------------------------------------------------------------------------

def test_drill_report_skipped_header(
    capsys, monkeypatch, sample_questions, drill_summary, drill_pacing,
):
    """When drill results contain SKIPPED outcomes and questions/results are
    passed, output includes 'Skipped Questions (N):' header."""
    results = [
        _make_result("num-001", "skipped"),
        _make_result("verb-001", "skipped"),
    ]
    monkeypatch.setattr("builtins.input", lambda *a, **kw: "")

    cli.show_drill_report(
        drill_summary, {}, drill_pacing, best_streak=0,
        results=results, questions=sample_questions,
    )
    out = capsys.readouterr().out
    assert "Skipped Questions (2):" in out


# ---------------------------------------------------------------------------
# Test 2: show_drill_report with no skipped results omits section
# ---------------------------------------------------------------------------

def test_drill_report_no_skipped_section_when_none_skipped(
    capsys, monkeypatch, sample_questions, drill_pacing,
):
    """When drill results contain NO skipped outcomes, 'Skipped Questions'
    does NOT appear in output."""
    results = [
        _make_result("num-001", "correct", user_answer="B"),
        _make_result("verb-001", "incorrect", user_answer="A"),
    ]
    summary = {"correct": 1, "attempted": 2, "total": 2, "pct_of_attempted": 50.0}

    cli.show_drill_report(
        summary, {}, drill_pacing, best_streak=1,
        results=results, questions=sample_questions,
    )
    out = capsys.readouterr().out
    assert "Skipped Questions" not in out


# ---------------------------------------------------------------------------
# Test 3: show_sprint_report with skipped results includes header
# ---------------------------------------------------------------------------

def test_sprint_report_skipped_header(
    capsys, monkeypatch, sample_questions, sprint_summary, sprint_pacing,
):
    """When sprint results contain SKIPPED outcomes and questions/results are
    passed, output includes 'Skipped Questions (N):' header."""
    results = [
        _make_result("num-001", "skipped"),
        _make_result("verb-001", "skipped"),
    ]
    monkeypatch.setattr("builtins.input", lambda *a, **kw: "")

    cli.show_sprint_report(
        sprint_summary, sprint_pacing, time_limit=180, elapsed_seconds=120.0,
        results=results, questions=sample_questions,
    )
    out = capsys.readouterr().out
    assert "Skipped Questions (2):" in out


# ---------------------------------------------------------------------------
# Test 4: show_sprint_report with no skipped results omits section
# ---------------------------------------------------------------------------

def test_sprint_report_no_skipped_section_when_none_skipped(
    capsys, monkeypatch, sample_questions, sprint_pacing,
):
    """When sprint results contain NO skipped outcomes, 'Skipped Questions'
    does NOT appear in output."""
    results = [
        _make_result("num-001", "correct", user_answer="B"),
        _make_result("verb-001", "incorrect", user_answer="A"),
    ]
    summary = {
        "correct": 1, "attempted": 2, "total": 2, "unseen": 0,
        "pct_of_attempted": 50.0,
    }

    cli.show_sprint_report(
        summary, sprint_pacing, time_limit=180, elapsed_seconds=120.0,
        results=results, questions=sample_questions,
    )
    out = capsys.readouterr().out
    assert "Skipped Questions" not in out


# ---------------------------------------------------------------------------
# Test 5: show_drill_report with both correct and skipped shows both
# ---------------------------------------------------------------------------

def test_drill_report_correct_and_skipped(
    capsys, monkeypatch, sample_questions, drill_pacing,
):
    """When drill results contain BOTH correct and skipped, output shows
    report stats AND the Skipped Questions section."""
    results = [
        _make_result("num-001", "correct", user_answer="B"),
        _make_result("verb-001", "skipped"),
    ]
    summary = {"correct": 1, "attempted": 1, "total": 2, "pct_of_attempted": 100.0}
    monkeypatch.setattr("builtins.input", lambda *a, **kw: "")

    cli.show_drill_report(
        summary, {}, drill_pacing, best_streak=1,
        results=results, questions=sample_questions,
    )
    out = capsys.readouterr().out
    # Report stats present
    assert "Drill Complete" in out
    assert "1/1" in out
    # Skipped section present with details
    assert "Skipped Questions (1):" in out
    assert "Hot is to cold" in out
    assert "<-- correct" in out
    assert "antonym pairs" in out
