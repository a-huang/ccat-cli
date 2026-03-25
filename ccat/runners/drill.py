"""Drill runner: untimed practice with immediate per-question feedback.

Flow:
1. Load question bank and filter by category/difficulty
2. Sample requested count (capped to available pool)
3. For each question:
   a. Clear screen, show drill header (D-08, D-09, D-12)
   b. Show question, get single-keypress answer
   c. Determine outcome (correct/incorrect/skipped)
   d. Show inline feedback below question (D-01 through D-04, D-11, D-13)
   e. Wait for keypress to advance (D-01)
4. Compute summary and display drill report
5. Persist session with mode="drill"
6. Update best score for drill mode

The inner loop is extracted into _run_drill_loop so the review retry
path (Plan 02) can reuse it directly.
"""

import random
import time

from ccat.data.question_bank import QuestionBank
from ccat.data.session_store import (
    append_session, update_best_score, get_best_for_mode,
    load_sessions, deserialize_session,
)
from ccat.engine.scorer import (
    compute_rolling_accuracy, compute_skip_rates, compute_trends,
    compute_recommendations,
)
from ccat.display import cli
from ccat.engine import scorer
from ccat.models.question import Category, Difficulty, Question
from ccat.models.result import Outcome, QuestionResult
from ccat.models.session import SessionResult


def _select_questions(
    bank: QuestionBank,
    category: str | None,
    difficulty: str | None,
    count: int,
) -> list[Question]:
    """Filter and sample questions. Cap count to pool size with warning."""
    cat = Category(category) if category else None
    diff = Difficulty(difficulty) if difficulty else None
    pool = bank.filter(category=cat, difficulty=diff)

    if not pool:
        raise SystemExit(
            f"No questions match: category={category}, difficulty={difficulty}"
        )

    if len(pool) < count:
        cli.show_pool_warning(len(pool), count, category, difficulty)
        count = len(pool)

    return random.sample(pool, count)


def _run_drill_loop(
    questions: list[Question],
    show_timer: bool,
) -> tuple[list[QuestionResult], int]:
    """Execute the drill question loop with immediate feedback.

    Extracted so the review retry path can call this directly with
    a list of previously-missed questions.

    Handles KeyboardInterrupt gracefully: returns whatever results
    were collected before the interrupt.

    Args:
        questions: List of Question objects to present.
        show_timer: Show per-question elapsed time in header.

    Returns:
        Tuple of (results list, best_streak count).
    """
    results: list[QuestionResult] = []
    correct_count = 0
    best_streak = 0

    try:
        for i, q in enumerate(questions):
            cli.clear_screen()

            # D-08: elapsed_on_q only shown when --timer flag is used
            elapsed_on_q = 0.0 if show_timer else None

            cli.show_drill_header(
                question_num=i + 1,
                total=len(questions),
                category=str(q.category),
                difficulty=str(q.difficulty),
                correct_count=correct_count,
                answered_count=i,
                elapsed_on_q=elapsed_on_q,
            )
            cli.show_question(q)

            # Start timing after rendering and before collecting input.
            q_start = time.perf_counter()
            answer = cli.get_answer(len(q.choices))
            q_elapsed = time.perf_counter() - q_start

            # Handle quit
            if answer == "Q":
                # Mark remaining (including current) as UNSEEN, persist, and exit
                for remaining in questions[i:]:
                    results.append(QuestionResult(
                        question_id=remaining.id,
                        category=str(remaining.category),
                        difficulty=str(remaining.difficulty),
                        outcome=Outcome.UNSEEN,
                        user_answer=None,
                        correct_answer=remaining.correct_answer,
                        response_seconds=0.0,
                    ))
                break

            # Determine outcome
            if answer == "S":
                outcome = Outcome.SKIPPED
                user_answer = None
                response_time = 0.0
            else:
                user_answer = answer
                response_time = q_elapsed
                outcome = (Outcome.CORRECT
                           if answer == q.correct_answer
                           else Outcome.INCORRECT)

            result = QuestionResult(
                question_id=q.id,
                category=str(q.category),
                difficulty=str(q.difficulty),
                outcome=outcome,
                user_answer=user_answer,
                correct_answer=q.correct_answer,
                response_seconds=response_time,
            )
            results.append(result)

            # Update running score
            if outcome == Outcome.CORRECT:
                correct_count += 1

            # Compute streak from results so far
            streak = scorer.compute_current_streak(results)
            if streak > best_streak:
                best_streak = streak

            # D-01 through D-04: Inline feedback
            correct_idx = ord(q.correct_answer) - ord("A")
            correct_text = q.choices[correct_idx]
            user_text = None
            if user_answer and user_answer != q.correct_answer:
                user_idx = ord(user_answer) - ord("A")
                user_text = q.choices[user_idx]

            feedback_outcome = str(outcome)  # "correct", "incorrect", "skipped"
            cli.show_drill_feedback(
                outcome=feedback_outcome,
                user_answer=user_answer,
                correct_answer=q.correct_answer,
                correct_text=correct_text,
                user_text=user_text,
                explanation=q.explanation,
                elapsed_seconds=q_elapsed,
                streak=streak,
            )

            # D-01: Keypress to advance to next question
            cli.get_keypress()
    except KeyboardInterrupt:
        pass  # Fall through -- return what we have

    return results, best_streak


def run_drill(
    category: str | None = None,
    difficulty: str | None = None,
    count: int = 10,
    show_timer: bool = False,
) -> None:
    """Run an untimed drill session with immediate feedback.

    Args:
        category: Filter by category (None = any).
        difficulty: Filter by difficulty (None = any).
        count: Number of questions (default 10).
        show_timer: Show per-question elapsed time in header (D-08).
    """
    bank = QuestionBank()
    questions = _select_questions(bank, category, difficulty, count)

    best = get_best_for_mode("drill")
    if best is not None:
        cli.clear_screen()
        cli.show_best_score("drill", best)
        print()

    results, best_streak = _run_drill_loop(questions, show_timer)

    if results:
        # Post-drill report
        summary = scorer.compute_summary(results)
        cat_breakdown = scorer.compute_category_breakdown(results)
        pacing = scorer.compute_pacing(results)

        cli.clear_screen()
        cli.show_drill_report(summary, cat_breakdown, pacing, best_streak, results, questions)

        # Persist session with mode="drill"
        total_seconds = sum(r.response_seconds for r in results)
        session = SessionResult.from_results(
            results, total_seconds=total_seconds, mode="drill"
        )
        append_session(session)
        is_new_best = update_best_score("drill", summary, session.timestamp)
        best = get_best_for_mode("drill")
        cli.show_best_score_report("drill", best, is_new_best)

        # Phase 4: Rolling analytics + recommendations (D-01, D-08)
        raw_sessions = load_sessions()
        if raw_sessions:
            rolling = compute_rolling_accuracy(raw_sessions)
            # Compute rolling pacing from merged results
            merged_results = []
            for raw in raw_sessions[-10:]:
                s = deserialize_session(raw)
                merged_results.extend(
                    r for r in s.results
                    if r.outcome in (Outcome.CORRECT, Outcome.INCORRECT)
                )
            rolling_pacing = scorer.compute_pacing(merged_results)
            skip_rates = compute_skip_rates(raw_sessions)
            trends = compute_trends(raw_sessions)
            recommendations = compute_recommendations(
                rolling, rolling_pacing, skip_rates, trends
            )
            cli.show_rolling_accuracy(rolling, len(raw_sessions))
            cli.show_recommendations(recommendations)
