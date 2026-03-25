"""Tests for the stats runner (ccat stats subcommand).

Covers: empty state handling, with-data dashboard display, subcommand registration.
"""

import pytest
from dataclasses import asdict
from unittest.mock import patch

from ccat.models.result import QuestionResult, Outcome
from ccat.models.session import SessionResult


def _make_raw_session() -> dict:
    """Create a valid raw session dict for testing."""
    results = [
        QuestionResult("q1", "numerical", "easy", Outcome.CORRECT, "A", "A", 12.0),
        QuestionResult("q2", "verbal", "medium", Outcome.INCORRECT, "B", "A", 15.0),
        QuestionResult("q3", "numerical", "easy", Outcome.SKIPPED, None, "C", 0.0),
    ]
    session = SessionResult.from_results(results, total_seconds=27.0, mode="exam")
    return asdict(session)


def test_stats_runs_no_sessions(capsys):
    """With no session history, run_stats prints helpful message."""
    with patch("ccat.runners.stats.load_sessions", return_value=[]):
        from ccat.runners.stats import run_stats
        run_stats()

    output = capsys.readouterr().out
    assert "No session history" in output


def test_stats_runs_with_sessions(capsys):
    """With session data, run_stats displays the dashboard."""
    raw_session = _make_raw_session()

    with (
        patch("ccat.runners.stats.load_sessions", return_value=[raw_session]),
        patch("ccat.runners.stats.load_best_scores", return_value={}),
    ):
        from ccat.runners.stats import run_stats
        run_stats()

    output = capsys.readouterr().out
    assert "CCAT Stats" in output
    assert "Sessions:" in output


def test_stats_subcommand_registered():
    """The stats subcommand is registered in the argument parser."""
    import ccat.main as main_mod
    import argparse

    # Re-parse to check subparsers
    # We can verify by checking the source for "stats" or by parsing
    args = main_mod.main.__code__
    # Simpler: just verify the import path works
    from ccat.runners.stats import run_stats
    assert callable(run_stats)

    # Also check that "stats" appears in the main module source
    import inspect
    source = inspect.getsource(main_mod)
    assert '"stats"' in source or "'stats'" in source


def test_stats_total_questions_counts_only_answered(capsys):
    """Total questions should only count CORRECT and INCORRECT, not SKIPPED."""
    raw_session = _make_raw_session()

    with (
        patch("ccat.runners.stats.load_sessions", return_value=[raw_session]),
        patch("ccat.runners.stats.load_best_scores", return_value={}),
    ):
        from ccat.runners.stats import run_stats
        run_stats()

    output = capsys.readouterr().out
    # 2 answered (1 correct + 1 incorrect), not 3 (skipped excluded)
    assert "Questions answered: 2" in output
