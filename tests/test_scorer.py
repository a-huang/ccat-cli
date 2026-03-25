import pytest
from dataclasses import asdict
from datetime import datetime
from ccat.models.result import QuestionResult, Outcome
from ccat.models.session import SessionResult
from ccat.engine.scorer import (
    compute_summary,
    compute_category_breakdown,
    compute_difficulty_breakdown,
    compute_pacing,
    compute_current_streak,
    compute_rolling_accuracy,
    compute_skip_rates,
    compute_trends,
    compute_recommendations,
)


@pytest.fixture
def mixed_results():
    return [
        QuestionResult("q1", "numerical", "easy", Outcome.CORRECT, "A", "A", 10.0),
        QuestionResult("q2", "numerical", "medium", Outcome.INCORRECT, "B", "A", 20.0),
        QuestionResult("q3", "verbal", "easy", Outcome.CORRECT, "C", "C", 8.0),
        QuestionResult("q4", "verbal", "hard", Outcome.CORRECT, "A", "A", 25.0),
        QuestionResult("q5", "spatial", "medium", Outcome.SKIPPED, None, "B", 0.0),
        QuestionResult("q6", "logic", "hard", Outcome.UNSEEN, None, "D", 0.0),
        QuestionResult("q7", "numerical", "easy", Outcome.CORRECT, "D", "D", 12.0),
        QuestionResult("q8", "spatial", "easy", Outcome.INCORRECT, "A", "C", 15.0),
    ]


def test_summary_counts(mixed_results):
    """correct=4, attempted=6, skipped=1, unseen=1, total=8"""
    s = compute_summary(mixed_results)
    assert s["correct"] == 4
    assert s["attempted"] == 6
    assert s["skipped"] == 1
    assert s["unseen"] == 1
    assert s["total"] == 8


def test_summary_percentages(mixed_results):
    """pct_of_attempted=66.67, pct_of_total=50.0"""
    s = compute_summary(mixed_results)
    assert abs(s["pct_of_attempted"] - 66.666) < 0.01
    assert s["pct_of_total"] == 50.0


def test_summary_empty():
    """All zeros, no division error on empty list"""
    s = compute_summary([])
    assert s["correct"] == 0
    assert s["attempted"] == 0
    assert s["skipped"] == 0
    assert s["unseen"] == 0
    assert s["total"] == 0
    assert s["pct_of_attempted"] == 0.0
    assert s["pct_of_total"] == 0.0


def test_category_breakdown_numerical(mixed_results):
    """numerical: correct=2, attempted=3"""
    breakdown = compute_category_breakdown(mixed_results)
    assert breakdown["numerical"]["correct"] == 2
    assert breakdown["numerical"]["attempted"] == 3


def test_category_breakdown_accuracy(mixed_results):
    """verbal accuracy=1.0 (2/2 correct)"""
    breakdown = compute_category_breakdown(mixed_results)
    assert breakdown["verbal"]["accuracy"] == 1.0


def test_category_breakdown_avg_seconds(mixed_results):
    """numerical avg = (10+20+12)/3 = 14.0"""
    breakdown = compute_category_breakdown(mixed_results)
    assert abs(breakdown["numerical"]["avg_seconds"] - 14.0) < 0.01


def test_difficulty_breakdown(mixed_results):
    """easy: correct=3, attempted=4"""
    breakdown = compute_difficulty_breakdown(mixed_results)
    assert breakdown["easy"]["correct"] == 3
    assert breakdown["easy"]["attempted"] == 4


def test_pacing_avg(mixed_results):
    """avg of answered = (10+20+8+25+12+15)/6 = 15.0"""
    pacing = compute_pacing(mixed_results)
    assert abs(pacing["avg_seconds"] - 15.0) < 0.01


def test_pacing_vs_target(mixed_results):
    """15.0 - 18.0 = -3.0 (faster than target)"""
    pacing = compute_pacing(mixed_results)
    assert abs(pacing["pace_vs_target"] - (-3.0)) < 0.01


def test_pacing_fastest_slowest(mixed_results):
    """fastest and slowest categories are identified"""
    pacing = compute_pacing(mixed_results)
    assert pacing["fastest_category"] is not None
    assert pacing["slowest_category"] is not None
    # verbal avg=(8+25)/2=16.5, numerical avg=(10+20+12)/3=14.0, spatial avg=15.0
    # fastest = numerical (14.0), slowest = verbal (16.5)
    assert pacing["fastest_category"] == "numerical"
    assert pacing["slowest_category"] == "verbal"


def test_pacing_empty():
    """Empty results: returns zeros and None, no crash"""
    pacing = compute_pacing([])
    assert pacing["avg_seconds"] == 0.0
    assert pacing["pace_vs_target"] == 0.0
    assert pacing["fastest_category"] is None
    assert pacing["slowest_category"] is None


# ---------------------------------------------------------------------------
# compute_current_streak tests (DRILL-06)
# ---------------------------------------------------------------------------

def _make_result(outcome: Outcome) -> QuestionResult:
    """Helper to create a QuestionResult with only the outcome varying."""
    return QuestionResult(
        question_id="q1",
        category="numerical",
        difficulty="easy",
        outcome=outcome,
        user_answer="A" if outcome != Outcome.SKIPPED else None,
        correct_answer="A",
        response_seconds=5.0,
    )


def test_compute_current_streak_all_correct():
    """3 CORRECT results -> returns 3"""
    results = [_make_result(Outcome.CORRECT) for _ in range(3)]
    assert compute_current_streak(results) == 3


def test_compute_current_streak_broken_by_incorrect():
    """[CORRECT, INCORRECT, CORRECT, CORRECT] -> returns 2"""
    results = [
        _make_result(Outcome.CORRECT),
        _make_result(Outcome.INCORRECT),
        _make_result(Outcome.CORRECT),
        _make_result(Outcome.CORRECT),
    ]
    assert compute_current_streak(results) == 2


def test_compute_current_streak_broken_by_skip():
    """[CORRECT, SKIPPED, CORRECT] -> returns 1"""
    results = [
        _make_result(Outcome.CORRECT),
        _make_result(Outcome.SKIPPED),
        _make_result(Outcome.CORRECT),
    ]
    assert compute_current_streak(results) == 1


def test_compute_current_streak_empty():
    """[] -> returns 0"""
    assert compute_current_streak([]) == 0


def test_compute_current_streak_all_wrong():
    """[INCORRECT, INCORRECT] -> returns 0"""
    results = [_make_result(Outcome.INCORRECT), _make_result(Outcome.INCORRECT)]
    assert compute_current_streak(results) == 0


def test_compute_current_streak_starts_wrong_ends_correct():
    """[INCORRECT, CORRECT, CORRECT, CORRECT] -> returns 3"""
    results = [
        _make_result(Outcome.INCORRECT),
        _make_result(Outcome.CORRECT),
        _make_result(Outcome.CORRECT),
        _make_result(Outcome.CORRECT),
    ]
    assert compute_current_streak(results) == 3


# ---------------------------------------------------------------------------
# Rolling analytics tests (Phase 4: ANALYTICS-01, ANALYTICS-02, ANALYTICS-03)
# ---------------------------------------------------------------------------

def _make_raw_session(results: list[QuestionResult], mode: str = "exam") -> dict:
    """Build a raw session dict matching session_store's JSONL format."""
    session = SessionResult(
        results=results,
        timestamp=datetime.now().isoformat(),
        total_seconds=60.0,
        mode=mode,
    )
    return asdict(session)


def _make_session_results(
    category: str,
    correct: int,
    incorrect: int,
    skipped: int = 0,
    unseen: int = 0,
    response_seconds: float = 10.0,
) -> list[QuestionResult]:
    """Create a list of QuestionResult objects with specified outcome counts."""
    results: list[QuestionResult] = []
    qid = 0
    for _ in range(correct):
        qid += 1
        results.append(QuestionResult(
            f"q{qid}", category, "easy", Outcome.CORRECT, "A", "A", response_seconds
        ))
    for _ in range(incorrect):
        qid += 1
        results.append(QuestionResult(
            f"q{qid}", category, "easy", Outcome.INCORRECT, "B", "A", response_seconds
        ))
    for _ in range(skipped):
        qid += 1
        results.append(QuestionResult(
            f"q{qid}", category, "easy", Outcome.SKIPPED, None, "A", 0.0
        ))
    for _ in range(unseen):
        qid += 1
        results.append(QuestionResult(
            f"q{qid}", category, "easy", Outcome.UNSEEN, None, "A", 0.0
        ))
    return results


# -- compute_rolling_accuracy tests --

def test_rolling_accuracy_basic():
    """Given 2 sessions with mixed results, returns per-category accuracy."""
    s1 = _make_raw_session(
        _make_session_results("numerical", correct=3, incorrect=1, response_seconds=12.0)
    )
    s2 = _make_raw_session(
        _make_session_results("verbal", correct=2, incorrect=2, response_seconds=15.0)
    )
    rolling = compute_rolling_accuracy([s1, s2])
    assert rolling["numerical"]["correct"] == 3
    assert rolling["numerical"]["attempted"] == 4
    assert abs(rolling["numerical"]["accuracy"] - 0.75) < 0.01
    assert rolling["verbal"]["correct"] == 2
    assert rolling["verbal"]["attempted"] == 4


def test_rolling_accuracy_window_cap():
    """Given 12 sessions, window=10 only aggregates the last 10."""
    # First 2 sessions: spatial with 5 correct each (should NOT appear)
    early = [_make_raw_session(_make_session_results("spatial", correct=5, incorrect=0)) for _ in range(2)]
    # Last 10 sessions: numerical only
    late = [_make_raw_session(_make_session_results("numerical", correct=1, incorrect=1)) for _ in range(10)]
    rolling = compute_rolling_accuracy(early + late, window=10)
    assert "spatial" not in rolling
    assert rolling["numerical"]["correct"] == 10
    assert rolling["numerical"]["attempted"] == 20


def test_rolling_accuracy_empty_sessions():
    """Given empty list, returns empty dict."""
    rolling = compute_rolling_accuracy([])
    assert rolling == {}


def test_rolling_accuracy_includes_avg_seconds():
    """avg_seconds in output matches expected calculation."""
    s1 = _make_raw_session(
        _make_session_results("numerical", correct=2, incorrect=1, response_seconds=12.0)
    )
    rolling = compute_rolling_accuracy([s1])
    assert abs(rolling["numerical"]["avg_seconds"] - 12.0) < 0.01


def test_rolling_accuracy_excludes_skipped_unseen():
    """SKIPPED and UNSEEN do NOT count toward attempted or correct."""
    results = (
        _make_session_results("numerical", correct=2, incorrect=1)
        + _make_session_results("numerical", correct=0, incorrect=0, skipped=3, unseen=2)
    )
    s1 = _make_raw_session(results)
    rolling = compute_rolling_accuracy([s1])
    assert rolling["numerical"]["correct"] == 2
    assert rolling["numerical"]["attempted"] == 3


# -- compute_skip_rates tests --

def test_skip_rates_basic():
    """numerical has 2 skipped out of 6 presented, skip rate = 2/6 = 0.333."""
    results = (
        _make_session_results("numerical", correct=2, incorrect=2, skipped=2)
    )
    s1 = _make_raw_session(results)
    rates = compute_skip_rates([s1])
    assert abs(rates["numerical"] - 2 / 6) < 0.01


def test_skip_rates_excludes_unseen():
    """UNSEEN does NOT inflate skip count or presented count."""
    results = (
        _make_session_results("numerical", correct=2, incorrect=1, skipped=1, unseen=3)
    )
    s1 = _make_raw_session(results)
    rates = compute_skip_rates([s1])
    # presented = correct(2) + incorrect(1) + skipped(1) = 4
    # skip_rate = 1/4 = 0.25
    assert abs(rates["numerical"] - 0.25) < 0.01


def test_skip_rates_empty():
    """Given empty list, returns empty dict."""
    assert compute_skip_rates([]) == {}


# -- compute_trends tests --

def test_trend_detection():
    """First 3 sessions: 100% numerical, last 3: 50%. Trend ~ -0.50."""
    sessions = []
    for _ in range(3):
        sessions.append(_make_raw_session(
            _make_session_results("numerical", correct=4, incorrect=0)
        ))
    for _ in range(3):
        sessions.append(_make_raw_session(
            _make_session_results("numerical", correct=2, incorrect=2)
        ))
    trends = compute_trends(sessions, window=6, min_sessions=3)
    assert abs(trends["numerical"] - (-0.50)) < 0.01


def test_trend_insufficient_sessions():
    """Only 2 sessions (below min_sessions=3), returns empty dict."""
    sessions = [
        _make_raw_session(_make_session_results("numerical", correct=2, incorrect=0)),
        _make_raw_session(_make_session_results("numerical", correct=1, incorrect=1)),
    ]
    trends = compute_trends(sessions, window=10, min_sessions=3)
    assert trends == {}


def test_trend_requires_both_halves():
    """Category only in newer half is excluded from trends."""
    # 6 sessions total. First 3: numerical only. Last 3: numerical + verbal.
    sessions = []
    for _ in range(3):
        sessions.append(_make_raw_session(
            _make_session_results("numerical", correct=2, incorrect=0)
        ))
    for _ in range(3):
        sessions.append(_make_raw_session(
            _make_session_results("numerical", correct=2, incorrect=0)
            + _make_session_results("verbal", correct=1, incorrect=1)
        ))
    trends = compute_trends(sessions, window=6, min_sessions=3)
    assert "numerical" in trends
    assert "verbal" not in trends


# -- compute_recommendations tests --

def test_recommendations_low_accuracy():
    """Rolling accuracy with numerical at 40% (>=5 attempts) produces recommendation."""
    rolling = {"numerical": {"correct": 2, "attempted": 5, "accuracy": 0.40, "avg_seconds": 10.0}}
    recs = compute_recommendations(rolling, {"avg_seconds": 15.0}, {}, {})
    assert any("numerical" in r.lower() for r in recs)
    assert any("40%" in r for r in recs)


def test_recommendations_pacing():
    """avg_seconds=28.0 (>25s threshold) produces pacing recommendation."""
    recs = compute_recommendations({}, {"avg_seconds": 28.0}, {}, {})
    assert any("28s" in r for r in recs)


def test_recommendations_declining_trend():
    """verbal at -0.15 (<-0.10 threshold) produces declining recommendation."""
    recs = compute_recommendations(
        {"verbal": {"correct": 5, "attempted": 10, "accuracy": 0.50, "avg_seconds": 10.0}},
        {"avg_seconds": 15.0},
        {},
        {"verbal": -0.15},
    )
    assert any("verbal" in r.lower() for r in recs)
    assert any("declining" in r.lower() for r in recs)


def test_recommendations_skip_rate():
    """spatial at 0.40 (>0.30 threshold) produces skip recommendation."""
    recs = compute_recommendations({}, {"avg_seconds": 15.0}, {"spatial": 0.40}, {})
    assert any("spatial" in r.lower() for r in recs)
    assert any("skip" in r.lower() for r in recs)


def test_recommendations_max_three():
    """Data triggering all 4 signals across multiple categories, output capped at 3."""
    rolling = {
        "numerical": {"correct": 1, "attempted": 5, "accuracy": 0.20, "avg_seconds": 10.0},
        "verbal": {"correct": 2, "attempted": 5, "accuracy": 0.40, "avg_seconds": 10.0},
        "spatial": {"correct": 1, "attempted": 5, "accuracy": 0.20, "avg_seconds": 10.0},
    }
    pacing = {"avg_seconds": 30.0}
    skip_rates = {"logic": 0.50}
    trends = {"verbal": -0.20}
    recs = compute_recommendations(rolling, pacing, skip_rates, trends)
    assert len(recs) <= 3


def test_recommendations_priority_order():
    """Low accuracy (priority 1) appears before pacing (priority 3)."""
    rolling = {
        "numerical": {"correct": 2, "attempted": 5, "accuracy": 0.40, "avg_seconds": 10.0},
    }
    pacing = {"avg_seconds": 30.0}
    recs = compute_recommendations(rolling, pacing, {}, {})
    # Find indices
    acc_idx = next((i for i, r in enumerate(recs) if "numerical" in r.lower()), None)
    pace_idx = next((i for i, r in enumerate(recs) if "average time" in r.lower()), None)
    assert acc_idx is not None
    assert pace_idx is not None
    assert acc_idx < pace_idx


def test_recommendations_skips_low_attempt_categories():
    """logic at 0% but only 3 attempts (<5 minimum): NO recommendation for logic."""
    rolling = {"logic": {"correct": 0, "attempted": 3, "accuracy": 0.0, "avg_seconds": 10.0}}
    recs = compute_recommendations(rolling, {"avg_seconds": 15.0}, {}, {})
    assert not any("logic" in r.lower() for r in recs)


def test_recommendations_empty_data():
    """All empty inputs returns empty list."""
    recs = compute_recommendations({}, {}, {}, {})
    assert recs == []
