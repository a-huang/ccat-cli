"""Stats runner: on-demand analytics dashboard.

Loads all session history and displays comprehensive performance data
without requiring the user to complete a session first (D-09).
"""

from ccat.data.session_store import (
    load_sessions, load_best_scores, deserialize_session,
)
from ccat.engine.scorer import (
    compute_rolling_accuracy, compute_skip_rates, compute_trends,
    compute_recommendations, compute_pacing,
)
from ccat.display import cli
from ccat.models.result import Outcome


def run_stats() -> None:
    """Display the cross-session analytics dashboard.

    Computes and displays: session count, total questions answered,
    rolling per-category accuracy, best scores, and coaching
    recommendations.

    If no sessions exist, prints a helpful message and returns.
    """
    raw_sessions = load_sessions()

    # Empty state guard
    if not raw_sessions:
        print("\n  No session history. Complete a session first.\n")
        return

    session_count = len(raw_sessions)

    # Total questions answered (CORRECT or INCORRECT only)
    total_questions = 0
    for s in raw_sessions:
        for r in s["results"]:
            if r.get("outcome") in ("correct", "incorrect"):
                total_questions += 1

    # Rolling analytics
    rolling = compute_rolling_accuracy(raw_sessions)

    # Rolling pacing from merged results of last 10 sessions
    merged_results = []
    for raw in raw_sessions[-10:]:
        session = deserialize_session(raw)
        merged_results.extend(
            r for r in session.results
            if r.outcome in (Outcome.CORRECT, Outcome.INCORRECT)
        )
    rolling_pacing = compute_pacing(merged_results)

    skip_rates = compute_skip_rates(raw_sessions)
    trends = compute_trends(raw_sessions)
    recommendations = compute_recommendations(
        rolling, rolling_pacing, skip_rates, trends
    )

    # Best scores
    bests = load_best_scores()

    # Display dashboard
    cli.show_stats(session_count, total_questions, rolling, bests, recommendations)
