"""Exam runner: orchestrates the full 50-question timed exam simulation.

Flow:
1. Load question bank and sample 50 questions (CCAT distribution)
2. Start 15-minute countdown timer
3. For each question:
   a. Check if timer expired -- if so, mark remaining as UNSEEN and break
   b. Clear screen, show header (D-01, D-02), show question
   c. Set q_start after display and before input
   d. Get single-keypress answer (D-04)
   e. Record QuestionResult with outcome and response time
4. Compute score summary and breakdowns via scorer (pure functions)
5. Display score report via cli.show_score_report (D-08 through D-11)
6. Save session to JSONL via session_store
7. Update best score if complete exam (no unseen, total == 50)
"""

import time

from ccat.engine.timer import CountdownTimer
from ccat.engine import scorer
from ccat.data.question_bank import QuestionBank
from ccat.data.session_store import (
    append_session, update_best_score, get_best_for_mode,
    load_sessions, deserialize_session,
)
from ccat.engine.scorer import (
    compute_rolling_accuracy, compute_skip_rates, compute_trends,
    compute_recommendations,
)
from ccat.models.result import QuestionResult, Outcome
from ccat.models.session import SessionResult
from ccat.display import cli

EXAM_DURATION = 900  # 15 minutes in seconds
EXAM_QUESTION_COUNT = 50


def run_exam() -> None:
    """Run a full 50-question timed exam simulation.

    Loads the question bank, presents questions one at a time with a
    countdown timer, records user answers, and displays a score report
    after the exam ends (either time expiry or user quit).

    Handles KeyboardInterrupt (Ctrl+C) gracefully: saves partial results
    and displays whatever score report is possible.
    """
    bank = QuestionBank()
    questions = bank.sample_for_exam(EXAM_QUESTION_COUNT)
    timer = CountdownTimer(EXAM_DURATION)
    results: list[QuestionResult] = []

    cli.clear_screen()
    print(f"  Starting exam: {len(questions)} questions, {EXAM_DURATION // 60} minutes")
    best = get_best_for_mode("exam")
    cli.show_best_score("exam", best)
    print(f"  Press any key to begin...")
    cli.get_keypress()

    timer.start()

    try:
        for i, q in enumerate(questions):
            # D-07: Hard cut -- check timer BEFORE presenting each question
            if timer.is_expired:
                # Mark all remaining questions as UNSEEN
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

            # D-01: Clear screen before each question
            cli.clear_screen()
            # D-02: Header with progress, category, timer
            cli.show_header(i + 1, len(questions), timer.remaining_seconds, str(q.category))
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

            if answer == "Q":
                # User quit -- mark current + remaining as UNSEEN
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
                outcome = Outcome.CORRECT if answer == q.correct_answer else Outcome.INCORRECT

            results.append(QuestionResult(
                question_id=q.id,
                category=str(q.category),
                difficulty=str(q.difficulty),
                outcome=outcome,
                user_answer=user_answer,
                correct_answer=q.correct_answer,
                response_seconds=response_time,
            ))
    except KeyboardInterrupt:
        pass  # Fall through to scoring + save

    if results:
        # Compute scores using pure scorer functions
        summary = scorer.compute_summary(results)
        cat_breakdown = scorer.compute_category_breakdown(results)
        diff_breakdown = scorer.compute_difficulty_breakdown(results)
        pacing = scorer.compute_pacing(results)

        # Display score report
        cli.clear_screen()
        cli.show_score_report(summary, cat_breakdown, diff_breakdown, pacing, results, questions)

        # Persist session
        session = SessionResult.from_results(results, total_seconds=timer.elapsed_seconds)
        append_session(session)

        # Update best score only for complete exams (D-10: exam best = correct out of 50)
        is_complete = summary["unseen"] == 0 and summary["total"] == EXAM_QUESTION_COUNT
        is_new_best = False
        if is_complete:
            is_new_best = update_best_score("exam", summary, session.timestamp)
        best = get_best_for_mode("exam")
        cli.show_best_score_report("exam", best, is_new_best)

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
