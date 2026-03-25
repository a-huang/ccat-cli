"""Integration tests for the exam runner.

Tests verify the runner's orchestration logic: question sampling,
result recording for each outcome type, and session persistence.
"""

import pytest
from unittest.mock import patch, MagicMock, call
from ccat.models.result import QuestionResult, Outcome


# ---------------------------------------------------------------------------
# Unit tests for QuestionResult outcome tracking
# ---------------------------------------------------------------------------

def test_outcome_correct():
    """Correct answer creates CORRECT outcome."""
    r = QuestionResult("q1", "numerical", "easy", Outcome.CORRECT, "A", "A", 5.0)
    assert r.outcome == Outcome.CORRECT
    assert r.user_answer == "A"
    assert r.response_seconds == 5.0


def test_outcome_incorrect():
    """Wrong answer creates INCORRECT outcome."""
    r = QuestionResult("q1", "numerical", "easy", Outcome.INCORRECT, "B", "A", 7.5)
    assert r.outcome == Outcome.INCORRECT
    assert r.user_answer == "B"
    assert r.correct_answer == "A"


def test_outcome_skip():
    """Skipped question has no user_answer and zero response_seconds."""
    r = QuestionResult("q1", "numerical", "easy", Outcome.SKIPPED, None, "A", 0.0)
    assert r.outcome == Outcome.SKIPPED
    assert r.user_answer is None
    assert r.response_seconds == 0.0


def test_outcome_unseen():
    """Unseen question (timer expired) has no user_answer and zero response_seconds."""
    r = QuestionResult("q1", "numerical", "easy", Outcome.UNSEEN, None, "A", 0.0)
    assert r.outcome == Outcome.UNSEEN
    assert r.user_answer is None
    assert r.response_seconds == 0.0


# ---------------------------------------------------------------------------
# Integration test: run_exam with mocked I/O
# ---------------------------------------------------------------------------

def _make_mock_question(qid: str, category: str = "numerical", difficulty: str = "easy") -> MagicMock:
    """Helper: create a mock Question object with required attributes."""
    q = MagicMock()
    q.id = qid
    q.category = category
    q.difficulty = difficulty
    q.correct_answer = "A"
    q.choices = ["Choice 1", "Choice 2", "Choice 3", "Choice 4", "Choice 5"]
    q.prompt = f"Mock question {qid}"
    q.explanation = "Mock explanation"
    return q


def test_run_exam_records_all_results():
    """run_exam produces exactly one result per question (quit after 3 answered)."""
    # Build 5 mock questions
    mock_questions = [_make_mock_question(f"q{i}") for i in range(5)]

    # get_answer returns: "A", "A", "Q" (quit on 3rd question)
    answer_sequence = ["A", "A", "Q"]

    with (
        patch("ccat.runners.exam.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.exam.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.exam.cli") as mock_cli,
        patch("ccat.runners.exam.append_session") as mock_append,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.sample_for_exam.return_value = mock_questions

        mock_timer = mock_timer_cls.return_value
        mock_timer.is_expired = False
        mock_timer.remaining_seconds = 900.0
        mock_timer.elapsed_seconds = 30.0

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.side_effect = answer_sequence

        from ccat.runners.exam import run_exam
        run_exam()

        # Sample was called with correct count
        mock_bank.sample_for_exam.assert_called_once_with(50)

        # Timer was started
        mock_timer.start.assert_called_once()

        # show_score_report was called once
        mock_cli.show_score_report.assert_called_once()

        # append_session was called once
        mock_append.assert_called_once()

        # Verify the session's results: 2 answered + 3 unseen (quit on q2 index=2)
        session_arg = mock_append.call_args[0][0]
        assert len(session_arg.results) == 5
        assert session_arg.results[0].outcome == Outcome.CORRECT   # "A" == "A"
        assert session_arg.results[1].outcome == Outcome.CORRECT   # "A" == "A"
        # q2 (index=2) and remaining (q3, q4) are UNSEEN due to "Q"
        for r in session_arg.results[2:]:
            assert r.outcome == Outcome.UNSEEN


def test_run_exam_timer_expiry_marks_remaining_unseen():
    """When timer expires mid-exam, all remaining questions become UNSEEN."""
    mock_questions = [_make_mock_question(f"q{i}") for i in range(5)]

    # Timer expires after q0 is answered
    call_count = [0]

    def is_expired_side_effect():
        call_count[0] += 1
        # Expires on the 2nd check (before question index 1)
        return call_count[0] >= 2

    with (
        patch("ccat.runners.exam.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.exam.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.exam.cli") as mock_cli,
        patch("ccat.runners.exam.append_session") as mock_append,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.sample_for_exam.return_value = mock_questions

        mock_timer = mock_timer_cls.return_value
        type(mock_timer).is_expired = property(lambda self: is_expired_side_effect())
        mock_timer.remaining_seconds = 900.0
        mock_timer.elapsed_seconds = 900.0

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.return_value = "A"

        from ccat.runners.exam import run_exam
        run_exam()

        session_arg = mock_append.call_args[0][0]
        assert len(session_arg.results) == 5
        # First question answered (before timer check fires on i=1)
        assert session_arg.results[0].outcome == Outcome.CORRECT
        # Remaining 4 are UNSEEN
        for r in session_arg.results[1:]:
            assert r.outcome == Outcome.UNSEEN


def test_run_exam_skip_records_zero_time():
    """Skipped questions have zero response_seconds and no user_answer."""
    mock_questions = [_make_mock_question("q0")]

    with (
        patch("ccat.runners.exam.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.exam.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.exam.cli") as mock_cli,
        patch("ccat.runners.exam.append_session") as mock_append,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.sample_for_exam.return_value = mock_questions

        mock_timer = mock_timer_cls.return_value
        mock_timer.is_expired = False
        mock_timer.remaining_seconds = 900.0
        mock_timer.elapsed_seconds = 5.0

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.return_value = "S"

        from ccat.runners.exam import run_exam
        run_exam()

        session_arg = mock_append.call_args[0][0]
        assert len(session_arg.results) == 1
        r = session_arg.results[0]
        assert r.outcome == Outcome.SKIPPED
        assert r.user_answer is None
        assert r.response_seconds == 0.0


# ---------------------------------------------------------------------------
# Verify module-level constants
# ---------------------------------------------------------------------------

def test_exam_constants():
    """EXAM_DURATION and EXAM_QUESTION_COUNT are correctly defined."""
    from ccat.runners.exam import EXAM_DURATION, EXAM_QUESTION_COUNT
    assert EXAM_DURATION == 900
    assert EXAM_QUESTION_COUNT == 50
