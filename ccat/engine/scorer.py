from collections import defaultdict
from ccat.models.result import QuestionResult, Outcome


def compute_summary(results: list[QuestionResult]) -> dict:
    """Compute headline stats: correct, attempted, skipped, unseen, percentages.

    Per SCORE-01: total correct, total attempted, total skipped, total unseen.
    Per SCORE-02: percentage correct out of attempted AND out of total.
    """
    correct = sum(1 for r in results if r.outcome == Outcome.CORRECT)
    incorrect = sum(1 for r in results if r.outcome == Outcome.INCORRECT)
    skipped = sum(1 for r in results if r.outcome == Outcome.SKIPPED)
    unseen = sum(1 for r in results if r.outcome == Outcome.UNSEEN)
    attempted = correct + incorrect
    total = len(results)

    return {
        "correct": correct,
        "attempted": attempted,
        "skipped": skipped,
        "unseen": unseen,
        "total": total,
        "pct_of_attempted": (correct / attempted * 100) if attempted > 0 else 0.0,
        "pct_of_total": (correct / total * 100) if total > 0 else 0.0,
    }


def compute_category_breakdown(results: list[QuestionResult]) -> dict[str, dict]:
    """Per-category stats: correct, attempted, accuracy, avg_seconds.

    Per SCORE-03: category-by-category performance breakdown.
    """
    stats: dict[str, dict] = defaultdict(lambda: {
        "correct": 0, "attempted": 0, "total_seconds": 0.0
    })

    for r in results:
        s = stats[r.category]
        if r.outcome in (Outcome.CORRECT, Outcome.INCORRECT):
            s["attempted"] += 1
            s["total_seconds"] += r.response_seconds
            if r.outcome == Outcome.CORRECT:
                s["correct"] += 1

    # Compute derived fields
    for cat, s in stats.items():
        s["accuracy"] = s["correct"] / s["attempted"] if s["attempted"] > 0 else 0.0
        s["avg_seconds"] = s["total_seconds"] / s["attempted"] if s["attempted"] > 0 else 0.0

    return dict(stats)


def compute_difficulty_breakdown(results: list[QuestionResult]) -> dict[str, dict]:
    """Per-difficulty stats: correct, attempted, accuracy.

    Per SCORE-04: difficulty-by-difficulty performance breakdown.
    """
    stats: dict[str, dict] = defaultdict(lambda: {
        "correct": 0, "attempted": 0, "total_seconds": 0.0
    })

    for r in results:
        s = stats[r.difficulty]
        if r.outcome in (Outcome.CORRECT, Outcome.INCORRECT):
            s["attempted"] += 1
            s["total_seconds"] += r.response_seconds
            if r.outcome == Outcome.CORRECT:
                s["correct"] += 1

    for diff, s in stats.items():
        s["accuracy"] = s["correct"] / s["attempted"] if s["attempted"] > 0 else 0.0
        s["avg_seconds"] = s["total_seconds"] / s["attempted"] if s["attempted"] > 0 else 0.0

    return dict(stats)


def compute_current_streak(results: list[QuestionResult]) -> int:
    """Count consecutive CORRECT outcomes from the end of the results list.

    Streak breaks on anything that is NOT Outcome.CORRECT (including SKIPPED).
    Returns 0 for empty list or if the last result is not CORRECT.
    """
    streak = 0
    for r in reversed(results):
        if r.outcome == Outcome.CORRECT:
            streak += 1
        else:
            break
    return streak


def compute_pacing(results: list[QuestionResult]) -> dict:
    """Pacing stats: avg seconds/question, pace vs 18s target, fastest/slowest categories.

    Per SCORE-05: avg seconds/question, fastest/slowest categories, pace vs 18s target.
    """
    TARGET_SECONDS = 18.0

    answered = [r for r in results if r.outcome in (Outcome.CORRECT, Outcome.INCORRECT)]
    if not answered:
        return {
            "avg_seconds": 0.0,
            "pace_vs_target": 0.0,
            "fastest_category": None,
            "slowest_category": None,
        }

    avg = sum(r.response_seconds for r in answered) / len(answered)

    # Per-category average for fastest/slowest
    cat_times: dict[str, list[float]] = defaultdict(list)
    for r in answered:
        cat_times[r.category].append(r.response_seconds)

    cat_avgs = {cat: sum(ts) / len(ts) for cat, ts in cat_times.items()}
    fastest = min(cat_avgs, key=cat_avgs.get) if cat_avgs else None
    slowest = max(cat_avgs, key=cat_avgs.get) if cat_avgs else None

    return {
        "avg_seconds": avg,
        "pace_vs_target": avg - TARGET_SECONDS,
        "fastest_category": fastest,
        "slowest_category": slowest,
    }


# ---------------------------------------------------------------------------
# Rolling analytics (Phase 4: ANALYTICS-01, ANALYTICS-02, ANALYTICS-03)
# ---------------------------------------------------------------------------

def compute_rolling_accuracy(
    sessions: list[dict],
    window: int = 10,
) -> dict[str, dict]:
    """Compute per-category accuracy across the last *window* sessions.

    Takes raw session dicts (from load_sessions()), NOT SessionResult objects.
    Calls deserialize_session internally to restore typed models.

    Only CORRECT and INCORRECT outcomes count toward attempted/correct.
    SKIPPED and UNSEEN are excluded.

    Returns dict matching compute_category_breakdown() output shape:
    ``{category: {"correct": N, "attempted": N, "accuracy": float, "avg_seconds": float}}``

    Returns empty dict for empty input.
    """
    if not sessions:
        return {}

    from ccat.data.session_store import deserialize_session

    recent = sessions[-window:]
    stats: dict[str, dict] = defaultdict(lambda: {
        "correct": 0, "attempted": 0, "total_seconds": 0.0
    })

    for raw in recent:
        session = deserialize_session(raw)
        for r in session.results:
            if r.outcome in (Outcome.CORRECT, Outcome.INCORRECT):
                s = stats[r.category]
                s["attempted"] += 1
                s["total_seconds"] += r.response_seconds
                if r.outcome == Outcome.CORRECT:
                    s["correct"] += 1

    result: dict[str, dict] = {}
    for cat, s in stats.items():
        result[cat] = {
            "correct": s["correct"],
            "attempted": s["attempted"],
            "accuracy": s["correct"] / s["attempted"] if s["attempted"] > 0 else 0.0,
            "avg_seconds": s["total_seconds"] / s["attempted"] if s["attempted"] > 0 else 0.0,
        }
    return result


def compute_skip_rates(
    sessions: list[dict],
    window: int = 10,
) -> dict[str, float]:
    """Compute per-category skip rates across the last *window* sessions.

    Skip rate = skipped / (attempted + skipped), EXCLUDING UNSEEN.
    'presented' = CORRECT + INCORRECT + SKIPPED.

    Returns ``{category: float}``. Returns empty dict for empty input.
    """
    if not sessions:
        return {}

    from ccat.data.session_store import deserialize_session

    recent = sessions[-window:]
    cat_skipped: dict[str, int] = defaultdict(int)
    cat_presented: dict[str, int] = defaultdict(int)

    for raw in recent:
        session = deserialize_session(raw)
        for r in session.results:
            if r.outcome in (Outcome.CORRECT, Outcome.INCORRECT, Outcome.SKIPPED):
                cat_presented[r.category] += 1
                if r.outcome == Outcome.SKIPPED:
                    cat_skipped[r.category] += 1

    result: dict[str, float] = {}
    for cat, presented in cat_presented.items():
        if presented > 0:
            result[cat] = cat_skipped[cat] / presented
    return result


def compute_trends(
    sessions: list[dict],
    window: int = 10,
    min_sessions: int = 3,
) -> dict[str, float]:
    """Detect per-category accuracy trends by comparing halves of the rolling window.

    Returns empty dict if fewer than min_sessions in the window.
    Splits rolling window at midpoint: older = recent[:mid], newer = recent[mid:].
    Returns ``{category: newer_accuracy - older_accuracy}``. Negative = declining.
    Only includes categories present in BOTH halves.
    """
    if not sessions:
        return {}

    from ccat.data.session_store import deserialize_session

    recent = sessions[-window:]
    if len(recent) < min_sessions:
        return {}

    mid = len(recent) // 2

    def _half_accuracy(session_slice: list[dict]) -> dict[str, dict]:
        """Compute per-category correct/attempted for a slice of sessions."""
        stats: dict[str, dict] = defaultdict(lambda: {"correct": 0, "attempted": 0})
        for raw in session_slice:
            session = deserialize_session(raw)
            for r in session.results:
                if r.outcome in (Outcome.CORRECT, Outcome.INCORRECT):
                    s = stats[r.category]
                    s["attempted"] += 1
                    if r.outcome == Outcome.CORRECT:
                        s["correct"] += 1
        return dict(stats)

    older = _half_accuracy(recent[:mid])
    newer = _half_accuracy(recent[mid:])

    result: dict[str, float] = {}
    for cat in older:
        if cat in newer:
            old_acc = older[cat]["correct"] / older[cat]["attempted"] if older[cat]["attempted"] > 0 else 0.0
            new_acc = newer[cat]["correct"] / newer[cat]["attempted"] if newer[cat]["attempted"] > 0 else 0.0
            result[cat] = new_acc - old_acc
    return result


def compute_recommendations(
    rolling_accuracy: dict[str, dict],
    rolling_pacing: dict,
    skip_rates: dict[str, float],
    trends: dict[str, float],
) -> list[str]:
    """Generate up to 3 prioritized coaching recommendations from 4 signals.

    Signal 1 (priority 1): Low category accuracy (<0.60 with >=5 attempts).
    Signal 2 (priority 2): Declining trend (delta < -0.10).
    Signal 3 (priority 3): Pacing problems (avg_seconds > 25.0).
    Signal 4 (priority 4): High skip rate (rate > 0.30).

    Returns list of up to 3 recommendation strings, sorted by priority.
    Returns empty list for all-empty inputs.
    """
    candidates: list[tuple[int, str]] = []

    # Signal 1: Low category accuracy
    for cat, stats in rolling_accuracy.items():
        if stats.get("attempted", 0) >= 5 and stats.get("accuracy", 1.0) < 0.60:
            pct = int(stats["accuracy"] * 100)
            candidates.append((1, f"Your {cat} accuracy is {pct}% -- drill {cat} before your next exam"))

    # Signal 2: Declining trend
    for cat, delta in trends.items():
        if delta < -0.10:
            candidates.append((2, f"Your {cat} accuracy is declining -- focus on {cat} practice"))

    # Signal 3: Pacing problems
    avg_sec = rolling_pacing.get("avg_seconds", 0.0)
    if avg_sec > 25.0:
        candidates.append((3, f"Your average time is {avg_sec:.0f}s/question -- aim for under 18s"))

    # Signal 4: High skip rate
    for cat, rate in skip_rates.items():
        if rate > 0.30:
            pct = int(rate * 100)
            candidates.append((4, f"You skip {pct}% of {cat} questions -- practice to build confidence"))

    # Sort by priority (ascending), return first 3
    candidates.sort(key=lambda x: x[0])
    return [msg for _, msg in candidates[:3]]
