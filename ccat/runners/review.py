"""Review runner: review missed questions from prior sessions and retry as drill.

Flow (per D-01 through D-13):
1. Load sessions from JSONL
2. If --session flag: show session picker, user selects
3. Else: use most recent session
4. Extract missed questions (INCORRECT + SKIPPED per D-12)
5. Look up full Question objects via QuestionBank.get_by_ids()
6. For each missed question: display review screen with keypress advance
7. Prompt: "Retry these N questions as a drill? (y/n)" (D-11)
8. If yes: launch drill session via _run_drill_loop (D-13)
"""

import copy
from datetime import datetime

from ccat.data.question_bank import QuestionBank
from ccat.data.session_store import (
    load_sessions,
    deserialize_session,
    append_session,
    update_best_score,
)
from ccat.display import cli
from ccat.engine import scorer
from ccat.models.result import Outcome, QuestionResult
from ccat.models.session import SessionResult


def _get_missed_results(session: SessionResult) -> list[QuestionResult]:
    """Extract INCORRECT and SKIPPED results from a session (per D-12)."""
    return [
        r for r in session.results
        if r.outcome in (Outcome.INCORRECT, Outcome.SKIPPED)
    ]


def _select_session(sessions: list[dict], show_all: bool) -> dict | None:
    """Show session picker and return selected session dict, or None if cancelled."""
    cli.clear_screen()
    cli.show_session_picker(sessions, show_all=show_all)

    while True:
        try:
            raw = input("  > ")
        except (EOFError, KeyboardInterrupt):
            return None
        raw = raw.strip()
        if raw.upper() == "Q":
            return None
        try:
            idx = int(raw)
        except ValueError:
            print("  Invalid number. Try again (or Q to cancel):")
            continue
        if 1 <= idx <= len(sessions):
            return sessions[idx - 1]
        print(f"  Enter a number between 1 and {len(sessions)} (or Q to cancel):")


def _run_drill_loop(questions, show_timer: bool):
    """Import and delegate to the drill runner's extracted loop."""
    from ccat.runners.drill import _run_drill_loop as _drill_loop
    return _drill_loop(questions, show_timer)


def run_review(use_picker: bool = False, show_all: bool = False) -> None:
    """Run the review flow for missed questions from a prior session.

    Args:
        use_picker: If True, show session picker (--session flag). If False, use most recent.
        show_all: If True, show all sessions in picker (--all flag). Default shows last 10.
    """
    # 1. Load sessions
    raw_sessions = load_sessions()
    if not raw_sessions:
        cli.clear_screen()
        print("\n  No session history found. Complete an exam, drill, or sprint first.")
        return

    # 2. Select session
    if use_picker:
        selected_raw = _select_session(raw_sessions, show_all=show_all)
    else:
        selected_raw = raw_sessions[-1]  # Most recent (D-01)

    if selected_raw is None:
        return

    # 3. Deserialize and extract missed
    session = deserialize_session(selected_raw)
    missed_results = _get_missed_results(session)
    session_date = datetime.fromisoformat(session.timestamp).strftime("%b %d")

    if not missed_results:
        cli.clear_screen()
        cli.show_review_empty(session_date)
        return

    # 4. Look up full question objects
    bank = QuestionBank()
    missed_ids = [r.question_id for r in missed_results]
    questions = bank.get_by_ids(missed_ids)

    # Build lookup for question_id -> QuestionResult (for user_answer)
    result_lookup = {r.question_id: r for r in missed_results}

    # 5. Batch review display: all questions at once
    cli.clear_screen()
    found_questions = [(q, result_lookup[q.id]) for q in questions if q.id in result_lookup]
    cli.show_review_header(len(found_questions), session.mode, session_date)
    for i, (q, r) in enumerate(found_questions, 1):
        cli.show_review_question(i, q, r.user_answer, r.correct_answer, q.explanation)

    # Handle case where some questions were not found in bank (Pitfall 3)
    not_found = len(missed_ids) - len(questions)
    if not_found > 0:
        print(f"\n  {cli.DIM}({not_found} question(s) no longer in question bank -- skipped){cli.RESET}")

    # 6. Retry prompt (D-11)
    cli.show_retry_prompt(len(questions))
    while True:
        ch = cli.get_keypress()
        if ch in ("Y", "\r", "\n"):
            # Launch retry as drill (D-13)
            retry_questions = copy.deepcopy(questions)
            results, best_streak = _run_drill_loop(retry_questions, show_timer=False)

            if results:
                summary = scorer.compute_summary(results)
                cat_breakdown = scorer.compute_category_breakdown(results)
                pacing = scorer.compute_pacing(results)
                cli.clear_screen()
                cli.show_drill_report(summary, cat_breakdown, pacing, best_streak)
                total_seconds = sum(r.response_seconds for r in results)
                retry_session = SessionResult.from_results(
                    results, total_seconds=total_seconds, mode="drill"
                )
                append_session(retry_session)
                update_best_score("drill", summary, retry_session.timestamp)
            return
        elif ch in ("N", "Q"):
            return
        # Ignore other keys, keep waiting
