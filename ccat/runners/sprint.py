"""Sprint runner: timed category-isolated practice with exam-like flow.

Flow:
1. Load question bank and filter by category (required)
2. Sample requested count (capped to available pool)
3. Show sprint start screen via cli.show_sprint_start (I/O boundary)
4. Start session-level countdown timer
5. For each question:
   a. Check if timer expired -- if so, mark remaining as UNSEEN and break
   b. Clear screen, show sprint header (D-10, D-12) with countdown and running score
   c. Show question, get single-keypress answer
   d. D-14: NO feedback -- straight to next question
   e. Record QuestionResult with outcome and response time
6. Compute summary and display sprint report (SPRINT-03)
7. Persist session with mode="sprint"
8. Update best score for sprint mode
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
from ccat.engine.timer import CountdownTimer
from ccat.models.question import Category, Difficulty, Question
from ccat.models.result import Outcome, QuestionResult
from ccat.models.session import SessionResult


def _select_questions(
    bank: QuestionBank,
    category: str,
    count: int,
) -> list[Question]:
    """Filter by category and sample. Cap count to pool size with warning."""
    cat = Category(category)
    pool = bank.filter(category=cat)

    if not pool:
        raise SystemExit(f"No questions match: category={category}")

    if len(pool) < count:
        cli.show_pool_warning(len(pool), count, category, None)
        count = len(pool)

    return random.sample(pool, count)


def run_sprint(
    category: str,
    count: int = 10,
    time_limit: int = 180,
) -> None:
    """Run a timed category-isolated sprint session.

    Handles KeyboardInterrupt (Ctrl+C) gracefully: saves partial results
    and displays whatever sprint report is possible.

    Args:
        category: Category to filter (required). One of "numerical",
                  "verbal", "spatial", "logic".
        count: Number of questions (default 10).
        time_limit: Time limit in seconds (default 180 = 3 minutes).
    """
    bank = QuestionBank()
    questions = _select_questions(bank, category, count)
    timer = CountdownTimer(time_limit)
    results: list[QuestionResult] = []
    correct_count = 0

    # Sprint start screen -- all I/O through cli.py (I/O boundary rule)
    cli.clear_screen()
    best = get_best_for_mode("sprint")
    cli.show_best_score("sprint", best)
    cli.show_sprint_start(len(questions), category, time_limit)
    cli.get_keypress()

    timer.start()

    try:
        for i, q in enumerate(questions):
            # Check timer BEFORE presenting each question (same as exam)
            if timer.is_expired:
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

            cli.clear_screen()

            # D-10: Sprint header with countdown + running score
            cli.show_sprint_header(
                question_num=i + 1,
                total=len(questions),
                category=str(q.category),
                difficulty=str(q.difficulty),
                remaining_seconds=timer.remaining_seconds,
                correct_count=correct_count,
                answered_count=i,
            )
            cli.show_question(q)

            # Start timing after rendering and before collecting input.
            q_start = time.perf_counter()
            answer = cli.get_answer_timed(
                len(q.choices), timer, i + 1, len(questions), str(q.category)
            )
            q_elapsed = time.perf_counter() - q_start

            if answer == "T":
                # Timer expired during input -- mark current + remaining as UNSEEN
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

            # Handle quit
            if answer == "Q":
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

            results.append(QuestionResult(
                question_id=q.id,
                category=str(q.category),
                difficulty=str(q.difficulty),
                outcome=outcome,
                user_answer=user_answer,
                correct_answer=q.correct_answer,
                response_seconds=response_time,
            ))

            if outcome == Outcome.CORRECT:
                correct_count += 1

            # D-14: NO feedback between questions -- straight to next
    except KeyboardInterrupt:
        pass  # Fall through to scoring + save

    if results:
        # Post-sprint report (SPRINT-03)
        summary = scorer.compute_summary(results)
        pacing = scorer.compute_pacing(results)

        cli.clear_screen()
        cli.show_sprint_report(summary, pacing, time_limit, timer.elapsed_seconds, results, questions)

        # Persist session with mode="sprint"
        session = SessionResult.from_results(
            results, total_seconds=timer.elapsed_seconds, mode="sprint"
        )
        append_session(session)
        is_new_best = update_best_score("sprint", summary, session.timestamp)
        best = get_best_for_mode("sprint")
        cli.show_best_score_report("sprint", best, is_new_best)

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
