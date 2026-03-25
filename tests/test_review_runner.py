"""Tests for the review runner module.

Tests verify review orchestration: session selection, missed question
extraction (INCORRECT + SKIPPED per D-12), review display loop, retry-as-drill
flow, and edge cases (no sessions, perfect score, missing questions).
"""

import pytest
from unittest.mock import patch, MagicMock, call


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_session_dict(
    mode: str = "exam",
    timestamp: str = "2026-03-20T10:00:00",
    results: list[dict] | None = None,
) -> dict:
    """Create a mock session dict as returned by load_sessions."""
    if results is None:
        results = [
            {"question_id": "q1", "category": "numerical", "difficulty": "easy",
             "outcome": "correct", "user_answer": "A", "correct_answer": "A",
             "response_seconds": 10.0},
            {"question_id": "q2", "category": "verbal", "difficulty": "medium",
             "outcome": "incorrect", "user_answer": "B", "correct_answer": "C",
             "response_seconds": 15.0},
            {"question_id": "q3", "category": "logic", "difficulty": "hard",
             "outcome": "skipped", "user_answer": None, "correct_answer": "A",
             "response_seconds": 0.0},
        ]
    return {
        "results": results,
        "timestamp": timestamp,
        "total_seconds": 120.0,
        "mode": mode,
    }


def _make_question_mock(qid: str = "q1", correct_answer: str = "A") -> MagicMock:
    """Create a mock Question object."""
    q = MagicMock()
    q.id = qid
    q.category = "numerical"
    q.difficulty = "easy"
    q.correct_answer = correct_answer
    q.choices = ["Choice 1", "Choice 2", "Choice 3", "Choice 4"]
    q.prompt = f"Mock question {qid}"
    q.explanation = f"Explanation for {qid}"
    return q


def _review_patches():
    """Return common patch context managers for review runner tests."""
    return (
        patch("ccat.runners.review.load_sessions"),
        patch("ccat.runners.review.deserialize_session"),
        patch("ccat.runners.review.QuestionBank"),
        patch("ccat.runners.review.cli"),
        patch("ccat.runners.review.append_session"),
        patch("ccat.runners.review.update_best_score"),
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestReviewNoSessions:
    """Test review when there are no sessions."""

    def test_review_no_sessions(self, capsys):
        """run_review with no sessions prints 'No session history'."""
        with (
            patch("ccat.runners.review.load_sessions", return_value=[]),
            patch("ccat.runners.review.cli") as mock_cli,
        ):
            from ccat.runners.review import run_review
            run_review()
        # Should have called clear_screen and the message is printed directly
        out = capsys.readouterr().out
        assert "No session history" in out


class TestReviewMostRecentDefault:
    """Test that review defaults to most recent session."""

    def test_review_most_recent_default(self):
        """run_review with 2 sessions defaults to the last one."""
        session1 = _make_session_dict(timestamp="2026-03-19T10:00:00")
        session2 = _make_session_dict(timestamp="2026-03-20T14:00:00")

        from ccat.models.result import QuestionResult, Outcome
        from ccat.models.session import SessionResult

        deserialized = SessionResult(
            results=[
                QuestionResult(
                    question_id="q2", category="verbal", difficulty="medium",
                    outcome=Outcome.INCORRECT, user_answer="B", correct_answer="C",
                    response_seconds=15.0,
                ),
                QuestionResult(
                    question_id="q3", category="logic", difficulty="hard",
                    outcome=Outcome.SKIPPED, user_answer=None, correct_answer="A",
                    response_seconds=0.0,
                ),
                QuestionResult(
                    question_id="q1", category="numerical", difficulty="easy",
                    outcome=Outcome.CORRECT, user_answer="A", correct_answer="A",
                    response_seconds=10.0,
                ),
            ],
            timestamp="2026-03-20T14:00:00",
            total_seconds=120.0,
            mode="exam",
        )

        q2 = _make_question_mock("q2", "C")
        q3 = _make_question_mock("q3", "A")

        with (
            patch("ccat.runners.review.load_sessions", return_value=[session1, session2]),
            patch("ccat.runners.review.deserialize_session", return_value=deserialized) as mock_deser,
            patch("ccat.runners.review.QuestionBank") as MockBank,
            patch("ccat.runners.review.cli") as mock_cli,
            patch("ccat.runners.review.append_session"),
            patch("ccat.runners.review.update_best_score"),
        ):
            bank_instance = MockBank.return_value
            bank_instance.get_by_ids.return_value = [q2, q3]
            mock_cli.get_keypress.return_value = "N"  # decline retry

            from ccat.runners.review import run_review
            run_review(use_picker=False)

            # deserialize_session should have been called with session2 (most recent)
            mock_deser.assert_called_once_with(session2)
            # show_review_question should have been called for each missed question
            assert mock_cli.show_review_question.call_count == 2
            # clear_screen called once (batch display), not per-question
            assert mock_cli.clear_screen.call_count == 1
            # show_review_header called once with batch signature (no question_num)
            mock_cli.show_review_header.assert_called_once_with(2, "exam", "Mar 20")


class TestReviewExtractsMissed:
    """Test that review extracts INCORRECT and SKIPPED but not CORRECT/UNSEEN."""

    def test_review_extracts_incorrect_and_skipped(self):
        """Only INCORRECT and SKIPPED questions appear in review (D-12)."""
        from ccat.models.result import QuestionResult, Outcome
        from ccat.models.session import SessionResult

        deserialized = SessionResult(
            results=[
                QuestionResult(
                    question_id="q1", category="numerical", difficulty="easy",
                    outcome=Outcome.CORRECT, user_answer="A", correct_answer="A",
                    response_seconds=10.0,
                ),
                QuestionResult(
                    question_id="q2", category="verbal", difficulty="medium",
                    outcome=Outcome.INCORRECT, user_answer="B", correct_answer="C",
                    response_seconds=15.0,
                ),
                QuestionResult(
                    question_id="q3", category="logic", difficulty="hard",
                    outcome=Outcome.SKIPPED, user_answer=None, correct_answer="A",
                    response_seconds=0.0,
                ),
                QuestionResult(
                    question_id="q4", category="spatial", difficulty="easy",
                    outcome=Outcome.UNSEEN, user_answer=None, correct_answer="B",
                    response_seconds=0.0,
                ),
            ],
            timestamp="2026-03-20T10:00:00",
            total_seconds=120.0,
            mode="exam",
        )

        session = _make_session_dict()
        q2 = _make_question_mock("q2", "C")
        q3 = _make_question_mock("q3", "A")

        with (
            patch("ccat.runners.review.load_sessions", return_value=[session]),
            patch("ccat.runners.review.deserialize_session", return_value=deserialized),
            patch("ccat.runners.review.QuestionBank") as MockBank,
            patch("ccat.runners.review.cli") as mock_cli,
            patch("ccat.runners.review.append_session"),
            patch("ccat.runners.review.update_best_score"),
        ):
            bank_instance = MockBank.return_value
            bank_instance.get_by_ids.return_value = [q2, q3]
            mock_cli.get_keypress.return_value = "N"

            from ccat.runners.review import run_review
            run_review()

        # Only q2 (incorrect) and q3 (skipped) should be looked up
        bank_instance.get_by_ids.assert_called_once_with(["q2", "q3"])


class TestReviewPerfectScore:
    """Test review with a session that has zero missed questions."""

    def test_review_empty_missed(self):
        """Session with all CORRECT shows 'perfect score' message."""
        from ccat.models.result import QuestionResult, Outcome
        from ccat.models.session import SessionResult

        deserialized = SessionResult(
            results=[
                QuestionResult(
                    question_id="q1", category="numerical", difficulty="easy",
                    outcome=Outcome.CORRECT, user_answer="A", correct_answer="A",
                    response_seconds=10.0,
                ),
            ],
            timestamp="2026-03-20T10:00:00",
            total_seconds=60.0,
            mode="drill",
        )

        session = _make_session_dict(mode="drill")

        with (
            patch("ccat.runners.review.load_sessions", return_value=[session]),
            patch("ccat.runners.review.deserialize_session", return_value=deserialized),
            patch("ccat.runners.review.QuestionBank"),
            patch("ccat.runners.review.cli") as mock_cli,
            patch("ccat.runners.review.append_session"),
            patch("ccat.runners.review.update_best_score"),
        ):
            from ccat.runners.review import run_review
            run_review()

        mock_cli.show_review_empty.assert_called_once()


class TestReviewRetry:
    """Test retry-as-drill flow after review."""

    def test_review_retry_yes(self):
        """After review, 'Y' triggers drill loop."""
        from ccat.models.result import QuestionResult, Outcome
        from ccat.models.session import SessionResult

        deserialized = SessionResult(
            results=[
                QuestionResult(
                    question_id="q2", category="verbal", difficulty="medium",
                    outcome=Outcome.INCORRECT, user_answer="B", correct_answer="C",
                    response_seconds=15.0,
                ),
            ],
            timestamp="2026-03-20T10:00:00",
            total_seconds=120.0,
            mode="exam",
        )

        session = _make_session_dict()
        q2 = _make_question_mock("q2", "C")

        drill_results = [
            QuestionResult(
                question_id="q2", category="verbal", difficulty="medium",
                outcome=Outcome.CORRECT, user_answer="C", correct_answer="C",
                response_seconds=8.0,
            ),
        ]

        with (
            patch("ccat.runners.review.load_sessions", return_value=[session]),
            patch("ccat.runners.review.deserialize_session", return_value=deserialized),
            patch("ccat.runners.review.QuestionBank") as MockBank,
            patch("ccat.runners.review.cli") as mock_cli,
            patch("ccat.runners.review.append_session") as mock_append,
            patch("ccat.runners.review.update_best_score"),
            patch("ccat.runners.review._run_drill_loop", return_value=(drill_results, 1)) as mock_drill,
        ):
            bank_instance = MockBank.return_value
            bank_instance.get_by_ids.return_value = [q2]
            # Only keypress needed: 'Y' to retry (no per-question advance)
            mock_cli.get_keypress.side_effect = ["Y"]

            from ccat.runners.review import run_review
            run_review()

        mock_drill.assert_called_once()
        mock_append.assert_called_once()  # retry session saved

    def test_review_retry_no(self):
        """After review, 'N' exits cleanly without drill."""
        from ccat.models.result import QuestionResult, Outcome
        from ccat.models.session import SessionResult

        deserialized = SessionResult(
            results=[
                QuestionResult(
                    question_id="q2", category="verbal", difficulty="medium",
                    outcome=Outcome.INCORRECT, user_answer="B", correct_answer="C",
                    response_seconds=15.0,
                ),
            ],
            timestamp="2026-03-20T10:00:00",
            total_seconds=120.0,
            mode="exam",
        )

        session = _make_session_dict()
        q2 = _make_question_mock("q2", "C")

        with (
            patch("ccat.runners.review.load_sessions", return_value=[session]),
            patch("ccat.runners.review.deserialize_session", return_value=deserialized),
            patch("ccat.runners.review.QuestionBank") as MockBank,
            patch("ccat.runners.review.cli") as mock_cli,
            patch("ccat.runners.review.append_session") as mock_append,
            patch("ccat.runners.review.update_best_score"),
        ):
            bank_instance = MockBank.return_value
            bank_instance.get_by_ids.return_value = [q2]
            # Only keypress needed: 'N' for no retry (no per-question advance)
            mock_cli.get_keypress.side_effect = ["N"]

            from ccat.runners.review import run_review
            run_review()

        # No drill session should be saved
        mock_append.assert_not_called()


class TestReviewMissingQuestion:
    """Test that questions missing from the bank are handled gracefully."""

    def test_review_missing_question_in_bank(self, capsys):
        """Session references question_id not in bank -- skipped without crash."""
        from ccat.models.result import QuestionResult, Outcome
        from ccat.models.session import SessionResult

        deserialized = SessionResult(
            results=[
                QuestionResult(
                    question_id="q_gone", category="numerical", difficulty="easy",
                    outcome=Outcome.INCORRECT, user_answer="A", correct_answer="B",
                    response_seconds=10.0,
                ),
                QuestionResult(
                    question_id="q2", category="verbal", difficulty="medium",
                    outcome=Outcome.INCORRECT, user_answer="B", correct_answer="C",
                    response_seconds=15.0,
                ),
            ],
            timestamp="2026-03-20T10:00:00",
            total_seconds=120.0,
            mode="exam",
        )

        session = _make_session_dict()
        q2 = _make_question_mock("q2", "C")

        with (
            patch("ccat.runners.review.load_sessions", return_value=[session]),
            patch("ccat.runners.review.deserialize_session", return_value=deserialized),
            patch("ccat.runners.review.QuestionBank") as MockBank,
            patch("ccat.runners.review.cli") as mock_cli,
            patch("ccat.runners.review.append_session"),
            patch("ccat.runners.review.update_best_score"),
        ):
            bank_instance = MockBank.return_value
            # get_by_ids only returns q2, not q_gone
            bank_instance.get_by_ids.return_value = [q2]
            mock_cli.get_keypress.return_value = "N"

            from ccat.runners.review import run_review
            run_review()

        # q2 was reviewed, q_gone was skipped
        assert mock_cli.show_review_question.call_count == 1
        # Message about skipped question(s) printed
        out = capsys.readouterr().out
        assert "no longer in question bank" in out


class TestReviewSessionPicker:
    """Test that --session flag triggers picker display."""

    def test_review_with_session_flag(self):
        """run_review with use_picker=True triggers session picker display."""
        from ccat.models.result import QuestionResult, Outcome
        from ccat.models.session import SessionResult

        session = _make_session_dict()

        deserialized = SessionResult(
            results=[
                QuestionResult(
                    question_id="q2", category="verbal", difficulty="medium",
                    outcome=Outcome.INCORRECT, user_answer="B", correct_answer="C",
                    response_seconds=15.0,
                ),
            ],
            timestamp="2026-03-20T10:00:00",
            total_seconds=120.0,
            mode="exam",
        )

        q2 = _make_question_mock("q2", "C")

        with (
            patch("ccat.runners.review.load_sessions", return_value=[session]),
            patch("ccat.runners.review.deserialize_session", return_value=deserialized),
            patch("ccat.runners.review.QuestionBank") as MockBank,
            patch("ccat.runners.review.cli") as mock_cli,
            patch("ccat.runners.review.append_session"),
            patch("ccat.runners.review.update_best_score"),
            patch("builtins.input", return_value="1"),
        ):
            bank_instance = MockBank.return_value
            bank_instance.get_by_ids.return_value = [q2]
            mock_cli.get_keypress.return_value = "N"

            from ccat.runners.review import run_review
            run_review(use_picker=True)

        mock_cli.show_session_picker.assert_called_once()
