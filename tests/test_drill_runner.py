"""Tests for the drill runner module.

Tests verify drill orchestration: category/difficulty filtering, immediate
per-question feedback (D-01 through D-04), optional per-question timer
(D-08), streak tracking (D-13), running score display (D-12), post-drill
report, and session persistence with mode='drill'.
"""

import pytest
from unittest.mock import patch, MagicMock, call


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_questions(
    count: int = 5,
    category: str = "numerical",
    difficulty: str = "easy",
) -> list[MagicMock]:
    """Create a list of mock Question objects with known attributes."""
    questions = []
    for i in range(count):
        q = MagicMock()
        q.id = f"q{i}"
        q.category = category
        q.difficulty = difficulty
        q.correct_answer = "A"
        q.choices = ["Choice 1", "Choice 2", "Choice 3", "Choice 4"]
        q.prompt = f"Mock question q{i}"
        q.explanation = f"Explanation for q{i}"
        questions.append(q)
    return questions


def _drill_patches():
    """Return patch targets for drill runner dependencies."""
    return (
        patch("ccat.runners.drill.QuestionBank"),
        patch("ccat.runners.drill.cli"),
        patch("ccat.runners.drill.append_session"),
        patch("ccat.runners.drill.time"),
        patch("ccat.runners.drill.random"),
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_drill_filters_by_category():
    """run_drill(category='numerical') only presents numerical questions."""
    mock_questions = _make_questions(5, category="numerical")

    with (
        patch("ccat.runners.drill.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.drill.cli") as mock_cli,
        patch("ccat.runners.drill.append_session"),
        patch("ccat.runners.drill.time") as mock_time,
        patch("ccat.runners.drill.random") as mock_random,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions
        mock_random.sample.side_effect = lambda pool, k: pool[:k]

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 10

        from ccat.runners.drill import run_drill
        run_drill(category="numerical", count=5)

        # Verify filter was called with Category("numerical")
        filter_call = mock_bank.filter.call_args
        assert filter_call is not None
        cat_arg = filter_call[1].get("category") or filter_call[0][0]
        assert str(cat_arg) == "numerical"


def test_drill_filters_by_difficulty():
    """run_drill(difficulty='hard') only presents hard questions."""
    mock_questions = _make_questions(5, difficulty="hard")

    with (
        patch("ccat.runners.drill.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.drill.cli") as mock_cli,
        patch("ccat.runners.drill.append_session"),
        patch("ccat.runners.drill.time") as mock_time,
        patch("ccat.runners.drill.random") as mock_random,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions
        mock_random.sample.side_effect = lambda pool, k: pool[:k]

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 10

        from ccat.runners.drill import run_drill
        run_drill(difficulty="hard", count=5)

        filter_call = mock_bank.filter.call_args
        assert filter_call is not None
        diff_arg = filter_call[1].get("difficulty") or filter_call[0][1]
        assert str(diff_arg) == "hard"


def test_drill_respects_count():
    """run_drill(count=5) presents exactly 5 questions."""
    mock_questions = _make_questions(10)

    with (
        patch("ccat.runners.drill.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.drill.cli") as mock_cli,
        patch("ccat.runners.drill.append_session"),
        patch("ccat.runners.drill.time") as mock_time,
        patch("ccat.runners.drill.random") as mock_random,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions
        mock_random.sample.side_effect = lambda pool, k: pool[:k]

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 10

        from ccat.runners.drill import run_drill
        run_drill(count=5)

        # show_question should be called exactly 5 times
        assert mock_cli.show_question.call_count == 5


def test_drill_pool_smaller_than_count():
    """When only 3 questions match filter but count=10, presents 3 and shows warning."""
    mock_questions = _make_questions(3)

    with (
        patch("ccat.runners.drill.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.drill.cli") as mock_cli,
        patch("ccat.runners.drill.append_session"),
        patch("ccat.runners.drill.time") as mock_time,
        patch("ccat.runners.drill.random") as mock_random,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions
        mock_random.sample.side_effect = lambda pool, k: pool[:k]

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 10

        from ccat.runners.drill import run_drill
        run_drill(count=10)

        # Pool warning shown
        mock_cli.show_pool_warning.assert_called_once_with(3, 10, None, None)
        # Only 3 questions presented
        assert mock_cli.show_question.call_count == 3


def test_drill_feedback_correct_answer():
    """Correct answer produces outcome='correct' feedback call with correct_text."""
    mock_questions = _make_questions(1)

    with (
        patch("ccat.runners.drill.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.drill.cli") as mock_cli,
        patch("ccat.runners.drill.append_session"),
        patch("ccat.runners.drill.time") as mock_time,
        patch("ccat.runners.drill.random") as mock_random,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions
        mock_random.sample.side_effect = lambda pool, k: pool[:k]

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer.return_value = "A"  # Matches correct_answer
        mock_time.perf_counter.side_effect = [0.0, 5.0]

        from ccat.runners.drill import run_drill
        run_drill(count=1)

        # Verify show_drill_feedback was called with outcome="correct"
        mock_cli.show_drill_feedback.assert_called_once()
        fb_call = mock_cli.show_drill_feedback.call_args
        assert fb_call[1]["outcome"] == "correct"
        assert fb_call[1]["correct_answer"] == "A"
        assert fb_call[1]["correct_text"] == "Choice 1"  # choices[0]


def test_drill_feedback_incorrect_answer():
    """Wrong answer produces outcome='incorrect' with both user_text and correct_text."""
    mock_questions = _make_questions(1)

    with (
        patch("ccat.runners.drill.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.drill.cli") as mock_cli,
        patch("ccat.runners.drill.append_session"),
        patch("ccat.runners.drill.time") as mock_time,
        patch("ccat.runners.drill.random") as mock_random,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions
        mock_random.sample.side_effect = lambda pool, k: pool[:k]

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer.return_value = "B"  # Wrong, correct is A
        mock_time.perf_counter.side_effect = [0.0, 5.0]

        from ccat.runners.drill import run_drill
        run_drill(count=1)

        mock_cli.show_drill_feedback.assert_called_once()
        fb_call = mock_cli.show_drill_feedback.call_args
        assert fb_call[1]["outcome"] == "incorrect"
        assert fb_call[1]["user_answer"] == "B"
        assert fb_call[1]["user_text"] == "Choice 2"  # choices[1]
        assert fb_call[1]["correct_answer"] == "A"
        assert fb_call[1]["correct_text"] == "Choice 1"  # choices[0]


def test_drill_feedback_skip():
    """Skip produces outcome='skipped' with correct answer shown."""
    mock_questions = _make_questions(1)

    with (
        patch("ccat.runners.drill.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.drill.cli") as mock_cli,
        patch("ccat.runners.drill.append_session"),
        patch("ccat.runners.drill.time") as mock_time,
        patch("ccat.runners.drill.random") as mock_random,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions
        mock_random.sample.side_effect = lambda pool, k: pool[:k]

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer.return_value = "S"
        mock_time.perf_counter.side_effect = [0.0, 3.0]

        from ccat.runners.drill import run_drill
        run_drill(count=1)

        mock_cli.show_drill_feedback.assert_called_once()
        fb_call = mock_cli.show_drill_feedback.call_args
        assert fb_call[1]["outcome"] == "skipped"
        assert fb_call[1]["user_answer"] is None
        assert fb_call[1]["correct_answer"] == "A"
        assert fb_call[1]["correct_text"] == "Choice 1"


def test_drill_streak_tracking():
    """Consecutive correct answers increment streak in feedback calls."""
    mock_questions = _make_questions(3)

    with (
        patch("ccat.runners.drill.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.drill.cli") as mock_cli,
        patch("ccat.runners.drill.append_session"),
        patch("ccat.runners.drill.time") as mock_time,
        patch("ccat.runners.drill.random") as mock_random,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions
        mock_random.sample.side_effect = lambda pool, k: pool[:k]

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer.return_value = "A"  # All correct
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 5

        from ccat.runners.drill import run_drill
        run_drill(count=3)

        fb_calls = mock_cli.show_drill_feedback.call_args_list
        assert len(fb_calls) == 3
        # Streaks: 1, 2, 3
        assert fb_calls[0][1]["streak"] == 1
        assert fb_calls[1][1]["streak"] == 2
        assert fb_calls[2][1]["streak"] == 3


def test_drill_streak_reset_on_wrong():
    """Streak resets to 0 after wrong answer."""
    mock_questions = _make_questions(3)

    with (
        patch("ccat.runners.drill.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.drill.cli") as mock_cli,
        patch("ccat.runners.drill.append_session"),
        patch("ccat.runners.drill.time") as mock_time,
        patch("ccat.runners.drill.random") as mock_random,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions
        mock_random.sample.side_effect = lambda pool, k: pool[:k]

        mock_cli.get_keypress.return_value = " "
        # correct, wrong, correct
        mock_cli.get_answer.side_effect = ["A", "B", "A"]
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 5

        from ccat.runners.drill import run_drill
        run_drill(count=3)

        fb_calls = mock_cli.show_drill_feedback.call_args_list
        assert len(fb_calls) == 3
        assert fb_calls[0][1]["streak"] == 1   # 1st correct
        assert fb_calls[1][1]["streak"] == 0   # wrong resets
        assert fb_calls[2][1]["streak"] == 1   # new streak starts


def test_drill_timer_flag_on():
    """show_timer=True passes elapsed_on_q to show_drill_header."""
    mock_questions = _make_questions(1)

    with (
        patch("ccat.runners.drill.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.drill.cli") as mock_cli,
        patch("ccat.runners.drill.append_session"),
        patch("ccat.runners.drill.time") as mock_time,
        patch("ccat.runners.drill.random") as mock_random,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions
        mock_random.sample.side_effect = lambda pool, k: pool[:k]

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0]

        from ccat.runners.drill import run_drill
        run_drill(count=1, show_timer=True)

        header_call = mock_cli.show_drill_header.call_args
        # elapsed_on_q should be a float (0.0 initially)
        assert header_call[1]["elapsed_on_q"] is not None
        assert isinstance(header_call[1]["elapsed_on_q"], float)


def test_drill_timer_flag_off():
    """show_timer=False passes elapsed_on_q=None to show_drill_header."""
    mock_questions = _make_questions(1)

    with (
        patch("ccat.runners.drill.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.drill.cli") as mock_cli,
        patch("ccat.runners.drill.append_session"),
        patch("ccat.runners.drill.time") as mock_time,
        patch("ccat.runners.drill.random") as mock_random,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions
        mock_random.sample.side_effect = lambda pool, k: pool[:k]

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0]

        from ccat.runners.drill import run_drill
        run_drill(count=1, show_timer=False)

        header_call = mock_cli.show_drill_header.call_args
        assert header_call[1]["elapsed_on_q"] is None


def test_drill_session_persisted():
    """After drill completes, append_session called with mode='drill'."""
    mock_questions = _make_questions(2)

    with (
        patch("ccat.runners.drill.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.drill.cli") as mock_cli,
        patch("ccat.runners.drill.append_session") as mock_append,
        patch("ccat.runners.drill.time") as mock_time,
        patch("ccat.runners.drill.random") as mock_random,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions
        mock_random.sample.side_effect = lambda pool, k: pool[:k]

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 5

        from ccat.runners.drill import run_drill
        run_drill(count=2)

        mock_append.assert_called_once()
        session_arg = mock_append.call_args[0][0]
        assert session_arg.mode == "drill"
        assert len(session_arg.results) == 2


def test_drill_quit_early():
    """Pressing Q exits the drill loop early and still persists results."""
    mock_questions = _make_questions(5)

    with (
        patch("ccat.runners.drill.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.drill.cli") as mock_cli,
        patch("ccat.runners.drill.append_session") as mock_append,
        patch("ccat.runners.drill.time") as mock_time,
        patch("ccat.runners.drill.random") as mock_random,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions
        mock_random.sample.side_effect = lambda pool, k: pool[:k]

        mock_cli.get_keypress.return_value = " "
        # Answer first 2, then quit
        mock_cli.get_answer.side_effect = ["A", "A", "Q"]
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 5

        from ccat.runners.drill import run_drill
        run_drill(count=5)

        mock_append.assert_called_once()
        session_arg = mock_append.call_args[0][0]
        results = session_arg.results

        # 2 answered + 3 UNSEEN (q2 where Q pressed, plus q3 and q4)
        assert len(results) == 5
        from ccat.models.result import Outcome
        assert results[0].outcome == Outcome.CORRECT
        assert results[1].outcome == Outcome.CORRECT
        for r in results[2:]:
            assert r.outcome == Outcome.UNSEEN


def test_drill_report_shown():
    """After all questions, show_drill_report is called with summary data."""
    mock_questions = _make_questions(2)

    with (
        patch("ccat.runners.drill.QuestionBank") as mock_bank_cls,
        patch("ccat.runners.drill.cli") as mock_cli,
        patch("ccat.runners.drill.append_session"),
        patch("ccat.runners.drill.time") as mock_time,
        patch("ccat.runners.drill.random") as mock_random,
    ):
        mock_bank = mock_bank_cls.return_value
        mock_bank.filter.return_value = mock_questions
        mock_random.sample.side_effect = lambda pool, k: pool[:k]

        mock_cli.get_keypress.return_value = " "
        mock_cli.get_answer.return_value = "A"
        mock_time.perf_counter.side_effect = [0.0, 5.0] * 5

        from ccat.runners.drill import run_drill
        run_drill(count=2)

        # show_drill_report must have been called
        mock_cli.show_drill_report.assert_called_once()
        report_call = mock_cli.show_drill_report.call_args
        # Args: summary, category_breakdown, pacing, best_streak
        summary = report_call[0][0]
        assert summary["correct"] == 2
        best_streak = report_call[0][3]
        assert best_streak >= 2
