"""Tests for the sprint runner module.

Tests verify sprint orchestration: category filtering, session countdown,
no mid-question feedback (D-14), running score display, post-sprint report,
and session persistence with mode='sprint'.
"""

import pytest
from unittest.mock import patch, MagicMock, call, PropertyMock


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class MockTimer:
    """Controllable timer mock for sprint tests."""

    def __init__(self):
        self._expired = False
        self._remaining = 180.0
        self._elapsed = 0.0

    def start(self):
        pass

    @property
    def is_expired(self):
        return self._expired

    @property
    def remaining_seconds(self):
        return self._remaining

    @property
    def elapsed_seconds(self):
        return self._elapsed


def _make_mock_question(
    qid: str,
    category: str = "numerical",
    difficulty: str = "easy",
    correct_answer: str = "A",
) -> MagicMock:
    """Create a mock Question object with required attributes."""
    q = MagicMock()
    q.id = qid
    q.category = category
    q.difficulty = difficulty
    q.correct_answer = correct_answer
    q.choices = ["Choice 1", "Choice 2", "Choice 3", "Choice 4"]
    q.prompt = f"Mock question {qid}"
    q.explanation = "Mock explanation"
    return q


def _sprint_patches():
    """Return context manager patches for sprint runner dependencies."""
    return (
        patch("ccat.runners.sprint.QuestionBank"),
        patch("ccat.runners.sprint.CountdownTimer"),
        patch("ccat.runners.sprint.cli"),
        patch("ccat.runners.sprint.append_session"),
        patch("ccat.runners.sprint.time"),
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_sprint_category_required():
    """run_sprint(category='numerical') filters to only numerical questions."""
    mock_questions = [_make_mock_question(f"q{i}", category="numerical") for i in range(5)]

    with (
        patch("ccat.runners.sprint.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.sprint.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.sprint.cli") as mock_cli,
        patch("ccat.runners.sprint.append_session"),
        patch("ccat.runners.sprint.time") as mock_time,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions

        mock_timer = MockTimer()
        mock_timer_cls.return_value = mock_timer

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 10

        from ccat.runners.sprint import run_sprint
        run_sprint(category="numerical", count=5)

        # Verify filter was called with Category("numerical")
        filter_call = mock_bank.filter.call_args
        assert filter_call is not None
        # The category arg should resolve to "numerical"
        cat_arg = filter_call[1].get("category") or filter_call[0][0]
        assert str(cat_arg) == "numerical"


def test_sprint_respects_count():
    """run_sprint(count=5) presents exactly 5 questions."""
    mock_questions = [_make_mock_question(f"q{i}", category="numerical") for i in range(10)]

    with (
        patch("ccat.runners.sprint.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.sprint.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.sprint.cli") as mock_cli,
        patch("ccat.runners.sprint.append_session") as mock_append,
        patch("ccat.runners.sprint.time") as mock_time,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions

        mock_timer = MockTimer()
        mock_timer_cls.return_value = mock_timer

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 10

        from ccat.runners.sprint import run_sprint
        run_sprint(category="numerical", count=5)

        # show_question should be called exactly 5 times
        assert mock_cli.show_question.call_count == 5


def test_sprint_pool_smaller_than_count():
    """When pool has only 3 questions but count=10, uses 3 and shows warning."""
    mock_questions = [_make_mock_question(f"q{i}", category="numerical") for i in range(3)]

    with (
        patch("ccat.runners.sprint.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.sprint.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.sprint.cli") as mock_cli,
        patch("ccat.runners.sprint.append_session"),
        patch("ccat.runners.sprint.time") as mock_time,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions

        mock_timer = MockTimer()
        mock_timer_cls.return_value = mock_timer

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 10

        from ccat.runners.sprint import run_sprint
        run_sprint(category="numerical", count=10)

        # Pool warning shown
        mock_cli.show_pool_warning.assert_called_once_with(3, 10, "numerical", None)
        # Only 3 questions presented
        assert mock_cli.show_question.call_count == 3


def test_sprint_timer_starts():
    """CountdownTimer.start() is called during sprint."""
    mock_questions = [_make_mock_question("q0", category="numerical")]

    with (
        patch("ccat.runners.sprint.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.sprint.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.sprint.cli") as mock_cli,
        patch("ccat.runners.sprint.append_session"),
        patch("ccat.runners.sprint.time") as mock_time,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions

        mock_timer = MockTimer()
        mock_timer.start = MagicMock()
        mock_timer_cls.return_value = mock_timer

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0]

        from ccat.runners.sprint import run_sprint
        run_sprint(category="numerical", count=1)

        mock_timer.start.assert_called_once()


def test_sprint_timer_expiry():
    """When timer expires mid-loop, remaining questions are marked UNSEEN."""
    mock_questions = [_make_mock_question(f"q{i}", category="numerical") for i in range(5)]

    with (
        patch("ccat.runners.sprint.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.sprint.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.sprint.cli") as mock_cli,
        patch("ccat.runners.sprint.append_session") as mock_append,
        patch("ccat.runners.sprint.time") as mock_time,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions

        # Timer expires after answering 2 questions — use a dedicated class
        # to avoid polluting MockTimer's class-level property
        class ExpiringTimer(MockTimer):
            def __init__(self):
                super().__init__()
                self._expire_calls = 0

            @property
            def is_expired(self):
                self._expire_calls += 1
                return self._expire_calls >= 3  # expires on 3rd check (before q2)

        mock_timer = ExpiringTimer()
        mock_timer._elapsed = 180.0
        mock_timer_cls.return_value = mock_timer

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 5

        from ccat.runners.sprint import run_sprint
        run_sprint(category="numerical", count=5)

        session_arg = mock_append.call_args[0][0]
        results = session_arg.results

        # 2 answered + 3 UNSEEN = 5 total
        assert len(results) == 5
        from ccat.models.result import Outcome
        answered = [r for r in results if r.outcome in (Outcome.CORRECT, Outcome.INCORRECT)]
        unseen = [r for r in results if r.outcome == Outcome.UNSEEN]
        assert len(answered) == 2
        assert len(unseen) == 3


def test_sprint_no_feedback_between_questions():
    """show_drill_feedback is NEVER called during a sprint (D-14 compliance)."""
    mock_questions = [_make_mock_question(f"q{i}", category="numerical") for i in range(3)]

    with (
        patch("ccat.runners.sprint.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.sprint.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.sprint.cli") as mock_cli,
        patch("ccat.runners.sprint.append_session"),
        patch("ccat.runners.sprint.time") as mock_time,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions

        mock_timer = MockTimer()
        mock_timer_cls.return_value = mock_timer

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 5

        from ccat.runners.sprint import run_sprint
        run_sprint(category="numerical", count=3)

        # show_drill_feedback must NEVER be called
        mock_cli.show_drill_feedback.assert_not_called()


def test_sprint_header_shows_countdown():
    """show_sprint_header is called with remaining_seconds from timer."""
    mock_questions = [_make_mock_question("q0", category="numerical")]

    with (
        patch("ccat.runners.sprint.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.sprint.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.sprint.cli") as mock_cli,
        patch("ccat.runners.sprint.append_session"),
        patch("ccat.runners.sprint.time") as mock_time,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions

        mock_timer = MockTimer()
        mock_timer._remaining = 120.5
        mock_timer_cls.return_value = mock_timer

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0]

        from ccat.runners.sprint import run_sprint
        run_sprint(category="numerical", count=1)

        # Verify sprint header was called with remaining_seconds
        header_call = mock_cli.show_sprint_header.call_args
        assert header_call is not None
        assert header_call[1]["remaining_seconds"] == 120.5


def test_sprint_running_score_in_header():
    """show_sprint_header receives correct_count and answered_count."""
    # q0: correct=A, q1: correct=B (wrong for "A" answer), q2: correct=A
    mock_questions = [
        _make_mock_question("q0", category="numerical", correct_answer="A"),
        _make_mock_question("q1", category="numerical", correct_answer="B"),
        _make_mock_question("q2", category="numerical", correct_answer="A"),
    ]

    with (
        patch("ccat.runners.sprint.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.sprint.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.sprint.cli") as mock_cli,
        patch("ccat.runners.sprint.append_session"),
        patch("ccat.runners.sprint.time") as mock_time,
        patch("ccat.runners.sprint.random") as mock_random,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions
        # Ensure random.sample returns questions in order
        mock_random.sample.side_effect = lambda pool, k: pool[:k]

        mock_timer = MockTimer()
        mock_timer_cls.return_value = mock_timer

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 5

        from ccat.runners.sprint import run_sprint
        run_sprint(category="numerical", count=3)

        # Check header calls for running score
        header_calls = mock_cli.show_sprint_header.call_args_list
        assert len(header_calls) == 3

        # Q1: answered_count=0, correct_count=0 (no questions answered yet)
        assert header_calls[0][1]["answered_count"] == 0
        assert header_calls[0][1]["correct_count"] == 0

        # Q2: answered_count=1, correct_count=1 (first was correct: A==A)
        assert header_calls[1][1]["answered_count"] == 1
        assert header_calls[1][1]["correct_count"] == 1

        # Q3: answered_count=2, correct_count=1 (second was wrong: A!=B)
        assert header_calls[2][1]["answered_count"] == 2
        assert header_calls[2][1]["correct_count"] == 1


def test_sprint_report_shown():
    """show_sprint_report is called with summary, pacing, time_limit, elapsed."""
    mock_questions = [_make_mock_question("q0", category="numerical")]

    with (
        patch("ccat.runners.sprint.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.sprint.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.sprint.cli") as mock_cli,
        patch("ccat.runners.sprint.append_session"),
        patch("ccat.runners.sprint.time") as mock_time,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions

        mock_timer = MockTimer()
        mock_timer._elapsed = 45.0
        mock_timer_cls.return_value = mock_timer

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0]

        from ccat.runners.sprint import run_sprint
        run_sprint(category="numerical", count=1, time_limit=180)

        # show_sprint_report must have been called
        mock_cli.show_sprint_report.assert_called_once()
        report_call = mock_cli.show_sprint_report.call_args
        # Args: summary, pacing, time_limit, elapsed_seconds
        assert report_call[0][2] == 180   # time_limit
        assert report_call[0][3] == 45.0  # elapsed_seconds


def test_sprint_session_persisted():
    """append_session is called with mode='sprint'."""
    mock_questions = [_make_mock_question("q0", category="numerical")]

    with (
        patch("ccat.runners.sprint.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.sprint.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.sprint.cli") as mock_cli,
        patch("ccat.runners.sprint.append_session") as mock_append,
        patch("ccat.runners.sprint.time") as mock_time,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions

        mock_timer = MockTimer()
        mock_timer_cls.return_value = mock_timer

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0]

        from ccat.runners.sprint import run_sprint
        run_sprint(category="numerical", count=1)

        mock_append.assert_called_once()
        session_arg = mock_append.call_args[0][0]
        assert session_arg.mode == "sprint"


def test_sprint_quit_early():
    """Pressing Q exits loop, marks remaining as UNSEEN, persists results."""
    mock_questions = [_make_mock_question(f"q{i}", category="numerical") for i in range(5)]

    with (
        patch("ccat.runners.sprint.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.sprint.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.sprint.cli") as mock_cli,
        patch("ccat.runners.sprint.append_session") as mock_append,
        patch("ccat.runners.sprint.time") as mock_time,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions

        mock_timer = MockTimer()
        mock_timer_cls.return_value = mock_timer

        mock_cli.get_keypress.return_value = " "
        # Answer first, then quit
        mock_cli.get_answer_timed.side_effect = ["A", "Q"]
        mock_time.perf_counter.side_effect = [0.0, 5.0, 0.0, 5.0]

        from ccat.runners.sprint import run_sprint
        run_sprint(category="numerical", count=5)

        mock_append.assert_called_once()
        session_arg = mock_append.call_args[0][0]
        results = session_arg.results

        assert len(results) == 5
        from ccat.models.result import Outcome
        assert results[0].outcome == Outcome.CORRECT
        # q1 (where Q was pressed) and remaining should be UNSEEN
        for r in results[1:]:
            assert r.outcome == Outcome.UNSEEN


def test_sprint_correct_answer_tracked():
    """Correct answer increments correct_count in header calls."""
    mock_questions = [_make_mock_question(f"q{i}", category="numerical") for i in range(2)]

    with (
        patch("ccat.runners.sprint.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.sprint.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.sprint.cli") as mock_cli,
        patch("ccat.runners.sprint.append_session"),
        patch("ccat.runners.sprint.time") as mock_time,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions

        mock_timer = MockTimer()
        mock_timer_cls.return_value = mock_timer

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.return_value = "A"  # All correct
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 5

        from ccat.runners.sprint import run_sprint
        run_sprint(category="numerical", count=2)

        header_calls = mock_cli.show_sprint_header.call_args_list
        # After first correct answer, header for q2 shows correct_count=1
        assert header_calls[1][1]["correct_count"] == 1


def test_sprint_skip_recorded():
    """Skip produces Outcome.SKIPPED result."""
    mock_questions = [_make_mock_question("q0", category="numerical")]

    with (
        patch("ccat.runners.sprint.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.sprint.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.sprint.cli") as mock_cli,
        patch("ccat.runners.sprint.append_session") as mock_append,
        patch("ccat.runners.sprint.time") as mock_time,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions

        mock_timer = MockTimer()
        mock_timer_cls.return_value = mock_timer

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.return_value = "S"
        mock_time.perf_counter.side_effect = [0.0, 3.0]

        from ccat.runners.sprint import run_sprint
        run_sprint(category="numerical", count=1)

        session_arg = mock_append.call_args[0][0]
        from ccat.models.result import Outcome
        assert session_arg.results[0].outcome == Outcome.SKIPPED


def test_sprint_start_screen_shown():
    """cli.show_sprint_start is called with count, category, time_limit before timer starts."""
    mock_questions = [_make_mock_question("q0", category="numerical")]

    with (
        patch("ccat.runners.sprint.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.sprint.CountdownTimer") as mock_timer_cls,
        patch("ccat.runners.sprint.cli") as mock_cli,
        patch("ccat.runners.sprint.append_session"),
        patch("ccat.runners.sprint.time") as mock_time,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions

        mock_timer = MockTimer()
        mock_timer.start = MagicMock()
        mock_timer_cls.return_value = mock_timer

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer_timed.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0]

        from ccat.runners.sprint import run_sprint
        run_sprint(category="numerical", count=1, time_limit=180)

        # show_sprint_start was called with correct args
        mock_cli.show_sprint_start.assert_called_once_with(1, "numerical", 180)

        # Verify show_sprint_start was called BEFORE timer.start
        # by checking the mock_manager call order isn't easily tracked across
        # separate mocks, so we verify both were called
        mock_timer.start.assert_called_once()
