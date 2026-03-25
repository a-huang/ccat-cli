"""Terminal I/O boundary for CCAT Prep CLI.

This is the ONLY module that may call print(), sys.stdout.write(), or
read from stdin. All other modules call these functions. This isolation
means the rest of the application can be tested without stdout mocking.
"""

import os
import sys
import shutil
import textwrap
import time
from datetime import datetime

from ccat.models.question import Question

# ---------------------------------------------------------------------------
# ANSI escape codes — suppressed when stdout is not a TTY (pipe/redirect).
# ---------------------------------------------------------------------------

_IS_TTY = sys.stdout.isatty()

BOLD = "\033[1m" if _IS_TTY else ""
RESET = "\033[0m" if _IS_TTY else ""
GREEN = "\033[32m" if _IS_TTY else ""
RED = "\033[31m" if _IS_TTY else ""
YELLOW = "\033[33m" if _IS_TTY else ""
DIM = "\033[2m" if _IS_TTY else ""


# ---------------------------------------------------------------------------
# Platform initialisation
# ---------------------------------------------------------------------------

def init_platform() -> None:
    """Initialise platform-specific terminal behaviour.

    Must be called once at application startup before any terminal output.
    On Windows: enables VT100 ANSI processing and reconfigures stdout/stdin
    for UTF-8.  No-op on macOS/Linux.
    """
    if sys.platform == "win32":
        os.system("")  # Enable VT processing on Windows 10+ CMD/PowerShell
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Screen management
# ---------------------------------------------------------------------------

def clear_screen() -> None:
    """Clear the terminal screen.

    Uses ANSI escape codes (not os.system('cls'/'clear')) so that the
    call is cross-platform and testable.  Falls back to blank lines when
    stdout is not a TTY.
    """
    if _IS_TTY:
        sys.stdout.write("\033[2J\033[3J\033[H")
        sys.stdout.flush()
    else:
        print("\n" * 5)


# ---------------------------------------------------------------------------
# Question display
# ---------------------------------------------------------------------------

def show_header(
    question_num: int,
    total: int,
    remaining_seconds: float,
    category: str,
) -> None:
    """Print the exam header line.

    Format:  Q12/50 | Numerical | 12:34 remaining
    Includes a horizontal rule below the header.
    """
    mins = int(remaining_seconds) // 60
    secs = int(remaining_seconds) % 60
    cat_display = category.capitalize()
    header = f"  Q{question_num}/{total} | {cat_display} | {mins:02d}:{secs:02d} remaining"
    print(f"\n{BOLD}{header}{RESET}")
    term_width = shutil.get_terminal_size(fallback=(80, 24)).columns
    print(f"  {'─' * min(60, term_width - 4)}")


def show_question(question: Question) -> None:
    """Print the question prompt, lettered choices, and input hint.

    Wraps the prompt to the current terminal width.  Shows choices as
    A) ... through E) ...  Displays a key-hint line at the bottom.
    """
    term_width = shutil.get_terminal_size(fallback=(80, 24)).columns
    wrapped = textwrap.fill(question.prompt, width=min(76, term_width - 4))
    print(f"\n  {wrapped}\n")

    labels = "ABCDE"
    for i, choice in enumerate(question.choices):
        print(f"    {labels[i]}) {choice}")

    print()
    last_label = labels[len(question.choices) - 1]
    print(f"  {DIM}[A-{last_label}] answer  |  [Enter] skip  |  [Q] quit{RESET}")


# ---------------------------------------------------------------------------
# Single-keypress input (platform adapters)
# ---------------------------------------------------------------------------

def _get_keypress_windows() -> str:
    """Read one wide character from the Windows console (no Enter required).

    Extended key sequences (arrows, function keys) start with ``\\x00`` or
    ``\\xe0`` followed by a second byte.  Both bytes are consumed and an empty
    string is returned, signalling the caller to re-prompt.

    """
    import msvcrt
    ch = msvcrt.getwch()
    # Consume second byte of two-byte extended key sequences and ignore them.
    if ch in ("\x00", "\xe0"):
        msvcrt.getwch()  # discard second byte
        return ""        # signal: not a valid input key
    return ch.upper()


def _get_keypress_unix() -> str:
    """Read one character from stdin in raw mode (no Enter required)."""
    import tty
    import termios
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
    return ch.upper()


def get_keypress() -> str:
    """Return a single character, uppercased.  No Enter key required.

    On Windows delegates to msvcrt.getwch(); on Unix uses termios raw mode.
    Returns an empty string for extended/special keys that should be ignored.
    """
    if sys.platform == "win32":
        return _get_keypress_windows()
    return _get_keypress_unix()


# ---------------------------------------------------------------------------
# Score report display
# ---------------------------------------------------------------------------

def _print_separator(width: int | None = None) -> None:
    """Print a horizontal line separator."""
    if width is None:
        width = shutil.get_terminal_size(fallback=(80, 24)).columns
    print(f"  {'─' * min(60, width - 4)}")


def show_score_report(
    summary: dict,
    category_breakdown: dict[str, dict],
    difficulty_breakdown: dict[str, dict],
    pacing: dict,
    results: list,
    questions: list,
) -> None:
    """Display the complete post-exam score report.

    Per D-08: Score headline first.
    Per D-09: ASCII table format for breakdowns.
    Per D-10: Full inline missed question review.
    Per D-11: Pacing summary after headline.

    Args:
        summary: output of scorer.compute_summary()
        category_breakdown: output of scorer.compute_category_breakdown()
        difficulty_breakdown: output of scorer.compute_difficulty_breakdown()
        pacing: output of scorer.compute_pacing()
        results: list of QuestionResult objects
        questions: list of Question objects (for missed question lookup)
    """
    w = shutil.get_terminal_size(fallback=(80, 24)).columns

    # D-08: Score headline — bold summary
    correct = summary["correct"]
    total = summary["total"]
    pct_total = summary["pct_of_total"]
    attempted = summary["attempted"]
    skipped = summary["skipped"]
    unseen = summary["unseen"]
    print(f"\n{BOLD}  {correct}/{total} ({pct_total:.0f}%) — "
          f"{attempted} answered, {skipped} skipped, {unseen} unseen{RESET}")

    # D-11: Pacing summary after headline
    avg_sec = pacing["avg_seconds"]
    delta = pacing["pace_vs_target"]
    if delta > 0:
        pace_label = f"+{delta:.1f}s slow"
    elif delta < 0:
        pace_label = f"{delta:.1f}s fast"
    else:
        pace_label = "on target"
    print(f"  Avg time/question: {avg_sec:.1f}s  ({pace_label} vs 18s target)")

    fastest = pacing.get("fastest_category")
    slowest = pacing.get("slowest_category")
    if fastest and slowest and fastest != slowest:
        print(f"  Fastest: {fastest.capitalize()}  |  Slowest: {slowest.capitalize()}")

    # D-09: Category table
    _print_separator(w)
    print(f"  {'Category':<12} {'Correct':>7} {'Attempted':>9} {'Accuracy':>8} {'Avg Time':>9}")
    _print_separator(w)
    for cat in ["numerical", "verbal", "spatial", "logic"]:
        if cat in category_breakdown:
            s = category_breakdown[cat]
            acc = f"{s['accuracy']:.0%}" if s["attempted"] > 0 else "—"
            avg_t = f"{s['avg_seconds']:.1f}s" if s["attempted"] > 0 else "—"
            print(f"  {cat.capitalize():<12} {s['correct']:>7} {s['attempted']:>9} {acc:>8} {avg_t:>9}")

    # D-09: Difficulty table
    _print_separator(w)
    print(f"\n  {'Difficulty':<12} {'Correct':>7} {'Attempted':>9} {'Accuracy':>8}")
    _print_separator(w)
    for diff in ["easy", "medium", "hard"]:
        if diff in difficulty_breakdown:
            s = difficulty_breakdown[diff]
            acc = f"{s['accuracy']:.0%}" if s["attempted"] > 0 else "—"
            print(f"  {diff.capitalize():<12} {s['correct']:>7} {s['attempted']:>9} {acc:>8}")

    # D-10: Full inline missed question review
    from ccat.models.result import Outcome  # local import to avoid circular
    q_lookup = {q.id: q for q in questions}

    missed = [r for r in results if r.outcome == Outcome.INCORRECT]
    if missed:
        _print_separator(w)
        print(f"\n  {BOLD}Missed Questions ({len(missed)}):{RESET}")
        input("  Press Enter to review...")

        for r in missed:
            q = q_lookup.get(r.question_id)
            if q is None:
                continue
            print(f"\n  {BOLD}{q.id}{RESET}: {q.prompt}")
            correct_idx = ord(r.correct_answer) - ord('A')
            user_idx = ord(r.user_answer) - ord('A') if r.user_answer else -1
            for i, choice in enumerate(q.choices):
                marker = ""
                if i == correct_idx:
                    marker = f" {GREEN}<-- correct{RESET}"
                elif i == user_idx:
                    marker = f" {RED}<-- your answer{RESET}"
                label = chr(65 + i)
                print(f"    {label}) {choice}{marker}")
            print(f"  {DIM}Explanation: {q.explanation}{RESET}")

    # Skipped question review (analogous to missed section above)
    skipped = [r for r in results if r.outcome == Outcome.SKIPPED]
    if skipped:
        _print_separator(w)
        print(f"\n  {BOLD}Skipped Questions ({len(skipped)}):{RESET}")
        input("  Press Enter to review...")

        for r in skipped:
            q = q_lookup.get(r.question_id)
            if q is None:
                continue
            print(f"\n  {BOLD}{q.id}{RESET}: {q.prompt}")
            correct_idx = ord(r.correct_answer) - ord('A')
            for i, choice in enumerate(q.choices):
                marker = ""
                if i == correct_idx:
                    marker = f" {GREEN}<-- correct{RESET}"
                label = chr(65 + i)
                print(f"    {label}) {choice}{marker}")
            print(f"  {DIM}Explanation: {q.explanation}{RESET}")

    _print_separator(w)
    print()


# ---------------------------------------------------------------------------
# Drill mode display
# ---------------------------------------------------------------------------

def show_drill_header(
    question_num: int,
    total: int,
    category: str,
    difficulty: str,
    correct_count: int,
    answered_count: int,
    elapsed_on_q: float | None = None,
) -> None:
    """Print drill header with difficulty label and optional per-question timer.

    Per D-08: Show elapsed time when --timer flag is used.
    Per D-09: Difficulty label shown (unlike exam mode).
    Per D-12: Running score displayed.
    """
    parts = [f"Q{question_num}/{total}",
             category.capitalize(),
             difficulty.capitalize()]
    if elapsed_on_q is not None:
        parts.append(f"{elapsed_on_q:.0f}s elapsed")
    if answered_count > 0:
        parts.append(f"{correct_count}/{answered_count}")
    header = " | ".join(parts)
    print(f"\n{BOLD}  {header}{RESET}")
    term_width = shutil.get_terminal_size(fallback=(80, 24)).columns
    print(f"  {'---' * min(20, (term_width - 4) // 3)}")


def show_drill_feedback(
    outcome: str,
    user_answer: str | None,
    correct_answer: str,
    correct_text: str,
    user_text: str | None,
    explanation: str,
    elapsed_seconds: float,
    streak: int,
) -> None:
    """Show inline feedback after a drill answer. Does NOT clear screen.

    Per D-01: Inline below question, keypress to advance.
    Per D-02: Correct shows checkmark + answer + explanation.
    Per D-03: Wrong shows both picks + both explanations.
                NOTE: The ``explanation`` parameter uses the Question model's single
                ``explanation`` field, which per Phase 1 question bank authoring convention
                covers both rationales (why the correct answer is right AND context for
                why common wrong answers fail). This satisfies D-03's "both explanations"
                requirement through content authoring, not code structure.
    Per D-04: Skipped shows correct answer + explanation.
    Per D-11: Elapsed time shown in feedback line.
    Per D-13: Streak shown when >= 2.
    """
    target = 18.0
    time_str = f"({elapsed_seconds:.1f}s -- target: ~{target:.0f}s)"

    if outcome == "correct":
        print(f"\n  {GREEN}Correct! ({correct_answer}: {correct_text}) {time_str}{RESET}")
        if streak >= 2:
            print(f"  {YELLOW}  {streak} in a row{RESET}")
    elif outcome == "skipped":
        print(f"\n  {YELLOW}Skipped{RESET}")
        print(f"  Correct: {correct_answer}: {correct_text}")
    else:  # incorrect
        print(f"\n  {RED}Wrong -- You: {user_answer} ({user_text}), "
              f"Correct: {correct_answer} ({correct_text}) {time_str}{RESET}")

    print(f"  {DIM}{explanation}{RESET}")
    print(f"\n  {DIM}Press any key for next question...{RESET}")


# ---------------------------------------------------------------------------
# Sprint mode display
# ---------------------------------------------------------------------------

def show_sprint_header(
    question_num: int,
    total: int,
    category: str,
    difficulty: str,
    remaining_seconds: float,
    correct_count: int,
    answered_count: int,
) -> None:
    """Print sprint header with session countdown and running score.

    Per D-10: Session countdown in MM:SS format.
    Per D-12: Running score displayed.
    """
    mins = int(remaining_seconds) // 60
    secs = int(remaining_seconds) % 60
    parts = [f"Q{question_num}/{total}",
             category.capitalize(),
             difficulty.capitalize(),
             f"{mins:02d}:{secs:02d} left"]
    if answered_count > 0:
        parts.append(f"{correct_count}/{answered_count}")
    header = " | ".join(parts)
    print(f"\n{BOLD}  {header}{RESET}")
    term_width = shutil.get_terminal_size(fallback=(80, 24)).columns
    print(f"  {'---' * min(20, (term_width - 4) // 3)}")


def show_sprint_start(count: int, category: str, time_limit: int) -> None:
    """Display sprint session startup info and wait-to-begin prompt.

    Called by sprint runner before starting the countdown timer.
    All print I/O for the sprint start screen lives here, not in the runner.
    """
    mins = time_limit // 60
    secs = time_limit % 60
    print(f"  Sprint: {count} {category} questions, {mins}:{secs:02d} time limit")
    print(f"  Press any key to begin...")


# ---------------------------------------------------------------------------
# Review mode display
# ---------------------------------------------------------------------------

def show_session_picker(sessions: list[dict], show_all: bool = False) -> None:
    """Display numbered session list for review selection."""
    if not sessions:
        print("\n  No sessions found.")
        return

    display = sessions if show_all else sessions[-10:]
    offset = len(sessions) - len(display)

    print(f"\n  {BOLD}Session History:{RESET}")
    if not show_all and len(sessions) > 10:
        print(f"  {DIM}(showing last 10 of {len(sessions)} -- use --all for full list){RESET}")

    for i, s in enumerate(display):
        idx = offset + i + 1
        ts = datetime.fromisoformat(s["timestamp"])
        date_str = ts.strftime("%b %d")
        mode = s.get("mode", "exam").capitalize()
        results = s.get("results", [])
        correct = sum(1 for r in results if r.get("outcome") == "correct")
        total = len(results)
        attempted = sum(1 for r in results if r.get("outcome") in ("correct", "incorrect"))
        missed = sum(1 for r in results if r.get("outcome") in ("incorrect", "skipped"))

        if s.get("mode", "exam") == "exam":
            score_str = f"{correct}/{total}"
            pct = (correct / total * 100) if total > 0 else 0
        else:
            pct = (correct / attempted * 100) if attempted > 0 else 0
            score_str = f"{correct}/{attempted}"

        print(f"  {idx:>3}. [{date_str}] {mode:<7} -- {score_str} ({pct:.0f}%) -- {missed} missed")

    print(f"\n  {DIM}Enter session number to review (or Q to cancel):{RESET}")


def show_review_header(total_missed: int, mode: str, session_date: str) -> None:
    """Print review batch header showing total missed questions."""
    print(f"\n{BOLD}  Review: {total_missed} missed question(s) | {mode.capitalize()} session [{session_date}]{RESET}")
    term_width = shutil.get_terminal_size(fallback=(80, 24)).columns
    print(f"  {'─' * min(60, term_width - 4)}")


def show_review_question(question_num: int, question, user_answer: str | None, correct_answer: str, explanation: str) -> None:
    """Display a single review question in a batch (no blocking prompt)."""
    term_width = shutil.get_terminal_size(fallback=(80, 24)).columns
    wrapped = textwrap.fill(question.prompt, width=min(76, term_width - 4))
    print(f"\n  {BOLD}{question_num}.{RESET} {wrapped}\n")

    labels = "ABCDE"
    correct_idx = ord(correct_answer) - ord("A")
    user_idx = ord(user_answer) - ord("A") if user_answer else -1

    for i, choice in enumerate(question.choices):
        marker = ""
        if i == correct_idx and i == user_idx:
            marker = f" {GREEN}<-- correct (your answer){RESET}"
        elif i == correct_idx:
            marker = f" {GREEN}<-- correct{RESET}"
        elif i == user_idx:
            marker = f" {RED}<-- your answer{RESET}"
        print(f"    {labels[i]}) {choice}{marker}")

    if user_answer is None:
        print(f"\n  {YELLOW}You skipped this question{RESET}")

    print(f"\n  {DIM}Explanation: {explanation}{RESET}")
    print(f"  {'─' * 40}")


def show_review_empty(session_date: str) -> None:
    """Display message when session has no missed questions."""
    print(f"\n  {GREEN}No missed questions in session [{session_date}] -- perfect score!{RESET}")


def show_retry_prompt(missed_count: int) -> None:
    """Prompt user to retry missed questions as a drill."""
    print(f"\n  Retry these {missed_count} questions as a drill? (y/n)")


# ---------------------------------------------------------------------------
# Best score display
# ---------------------------------------------------------------------------

def show_best_score(mode: str, best: dict | None) -> None:
    """Display best score for a mode at session start."""
    if best is None:
        return
    if mode == "exam":
        correct = best.get("correct", 0)
        total = best.get("total", 50)
        print(f"  {BOLD}Your best exam: {correct}/{total} -- beat it!{RESET}")
    else:
        accuracy = best.get("accuracy_pct", 0.0)
        label = mode.capitalize()
        print(f"  {BOLD}Your best {label.lower()} accuracy: {accuracy:.0f}% -- beat it!{RESET}")


def show_best_score_report(mode: str, best: dict | None, is_new_best: bool) -> None:
    """Display best score line in post-session report."""
    if is_new_best:
        print(f"  {GREEN}{BOLD}NEW PERSONAL BEST!{RESET}")
    elif best is not None:
        if mode == "exam":
            print(f"  {DIM}Personal best: {best.get('correct', 0)}/{best.get('total', 50)}{RESET}")
        else:
            print(f"  {DIM}Personal best: {best.get('accuracy_pct', 0.0):.0f}% accuracy{RESET}")


# ---------------------------------------------------------------------------
# Analytics display (Phase 4)
# ---------------------------------------------------------------------------

def show_rolling_accuracy(rolling: dict[str, dict], session_count: int) -> None:
    """Display the Historical Performance table for rolling per-category accuracy.

    Per D-01: Appended to post-session report.
    Per D-03: Table format matching existing category breakdown.
    Per D-02: Rolling window label shows session count.

    Parameters
    ----------
    rolling:
        Pre-computed dict from compute_rolling_accuracy().
        ``{category: {"correct": N, "attempted": N, "accuracy": float, "avg_seconds": float}}``
    session_count:
        Total number of sessions available (used for label).
    """
    w = shutil.get_terminal_size(fallback=(80, 24)).columns
    window_label = min(session_count, 10) if session_count > 0 else 0
    if session_count == 0:
        print(f"\n{BOLD}  Historical Performance (no data):{RESET}")
    else:
        print(f"\n{BOLD}  Historical Performance (last {window_label} sessions):{RESET}")

    _print_separator(w)
    print(f"  {'Category':<12} {'Correct':>7} {'Attempted':>9} {'Accuracy':>8} {'Avg Time':>9}")
    _print_separator(w)

    for cat in ["numerical", "verbal", "spatial", "logic"]:
        if cat in rolling:
            s = rolling[cat]
            acc = f"{s['accuracy']:.0%}" if s["attempted"] > 0 else "---"
            avg_t = f"{s['avg_seconds']:.1f}s" if s["attempted"] > 0 else "---"
            print(f"  {cat.capitalize():<12} {s['correct']:>7} {s['attempted']:>9} {acc:>8} {avg_t:>9}")

    _print_separator(w)
    print()


def show_recommendations(recommendations: list[str]) -> None:
    """Display coaching recommendations.

    Per D-06: 2-3 recommendations shown.
    Per D-08: Appears at end of post-session report.

    If list is empty, prints nothing.
    """
    if not recommendations:
        return

    print(f"{BOLD}  Recommendations:{RESET}")
    for rec in recommendations:
        print(f"    - {rec}")
    print()


def show_stats(
    session_count: int,
    total_questions: int,
    rolling: dict[str, dict],
    bests: dict,
    recommendations: list[str],
) -> None:
    """Display the full stats dashboard for ``ccat stats`` subcommand.

    Per D-09: Full stats dashboard.
    Per D-10: Session count + total questions, rolling accuracy, best scores, recommendations.
    Per D-11: Best scores included.

    Parameters
    ----------
    session_count:
        Total number of sessions played.
    total_questions:
        Total number of questions answered across all sessions.
    rolling:
        Pre-computed rolling accuracy dict.
    bests:
        Best scores dict keyed by mode.
    recommendations:
        List of recommendation strings.
    """
    # Section 1: Header
    print(f"\n{BOLD}  CCAT Stats{RESET}")
    print(f"  Sessions: {session_count}  |  Questions answered: {total_questions}")

    # Section 2: Rolling accuracy table (reuse)
    show_rolling_accuracy(rolling, session_count)

    # Section 3: Best scores per mode
    for mode in ["exam", "drill", "sprint"]:
        if mode in bests:
            best = bests[mode]
            if mode == "exam":
                correct = best.get("correct", 0)
                total = best.get("total", 50)
                print(f"  Exam best: {correct}/{total}")
            else:
                accuracy = best.get("accuracy_pct", 0.0)
                print(f"  {mode.capitalize()} best: {accuracy:.0f}% accuracy")

    # Section 4: Recommendations (reuse)
    show_recommendations(recommendations)


# ---------------------------------------------------------------------------
# Shared mode utilities
# ---------------------------------------------------------------------------

def show_pool_warning(available: int, requested: int, category: str | None, difficulty: str | None) -> None:
    """Warn when fewer questions available than requested."""
    filters = []
    if category:
        filters.append(category)
    if difficulty:
        filters.append(difficulty)
    filter_desc = " ".join(filters) if filters else "matching"
    print(f"\n  {YELLOW}Only {available} {filter_desc} questions available (requested {requested}){RESET}")


# ---------------------------------------------------------------------------
# Post-session reports (drill and sprint)
# ---------------------------------------------------------------------------

def show_drill_report(
    summary: dict,
    category_breakdown: dict[str, dict],
    pacing: dict,
    best_streak: int,
    results: list | None = None,
    questions: list | None = None,
) -> None:
    """Display post-drill session summary.

    Shows: score headline, accuracy, pacing, category breakdown (if mixed),
    and best streak achieved.
    """
    w = shutil.get_terminal_size(fallback=(80, 24)).columns
    correct = summary["correct"]
    attempted = summary["attempted"]
    total = summary["total"]
    pct = summary["pct_of_attempted"]

    print(f"\n{BOLD}  Drill Complete: {correct}/{attempted} correct ({pct:.0f}%) out of {total} questions{RESET}")

    avg_sec = pacing["avg_seconds"]
    if avg_sec > 0:
        delta = pacing["pace_vs_target"]
        if delta > 0:
            pace_label = f"+{delta:.1f}s slow"
        elif delta < 0:
            pace_label = f"{delta:.1f}s fast"
        else:
            pace_label = "on target"
        print(f"  Avg time/question: {avg_sec:.1f}s  ({pace_label} vs 18s target)")

    if best_streak >= 2:
        print(f"  Best streak: {best_streak} in a row")

    # Category breakdown if mixed categories
    if len(category_breakdown) > 1:
        _print_separator(w)
        print(f"  {'Category':<12} {'Correct':>7} {'Attempted':>9} {'Accuracy':>8}")
        _print_separator(w)
        for cat in ["numerical", "verbal", "spatial", "logic"]:
            if cat in category_breakdown:
                s = category_breakdown[cat]
                acc = f"{s['accuracy']:.0%}" if s["attempted"] > 0 else "---"
                print(f"  {cat.capitalize():<12} {s['correct']:>7} {s['attempted']:>9} {acc:>8}")

    # Skipped question review (same pattern as show_score_report)
    if results is not None and questions is not None:
        from ccat.models.result import Outcome
        q_lookup = {q.id: q for q in questions}
        skipped = [r for r in results if r.outcome == Outcome.SKIPPED]
        if skipped:
            _print_separator(w)
            print(f"\n  {BOLD}Skipped Questions ({len(skipped)}):{RESET}")
            input("  Press Enter to review...")
            for r in skipped:
                q = q_lookup.get(r.question_id)
                if q is None:
                    continue
                print(f"\n  {BOLD}{q.id}{RESET}: {q.prompt}")
                correct_idx = ord(r.correct_answer) - ord('A')
                for i, choice in enumerate(q.choices):
                    marker = ""
                    if i == correct_idx:
                        marker = f" {GREEN}<-- correct{RESET}"
                    label = chr(65 + i)
                    print(f"    {label}) {choice}{marker}")
                print(f"  {DIM}Explanation: {q.explanation}{RESET}")

    _print_separator(w)
    print()


def show_sprint_report(
    summary: dict,
    pacing: dict,
    time_limit: int,
    elapsed_seconds: float,
    results: list | None = None,
    questions: list | None = None,
) -> None:
    """Display post-sprint session summary.

    Shows: score headline, pacing vs target, time used vs allowed.
    """
    w = shutil.get_terminal_size(fallback=(80, 24)).columns
    correct = summary["correct"]
    attempted = summary["attempted"]
    unseen = summary["unseen"]
    pct = summary["pct_of_attempted"]

    print(f"\n{BOLD}  Sprint Complete: {correct}/{attempted} correct ({pct:.0f}%){RESET}")

    if unseen > 0:
        print(f"  {YELLOW}Time expired! {unseen} questions unseen.{RESET}")

    mins_used = int(elapsed_seconds) // 60
    secs_used = int(elapsed_seconds) % 60
    mins_limit = time_limit // 60
    secs_limit = time_limit % 60
    print(f"  Time: {mins_used}:{secs_used:02d} used of {mins_limit}:{secs_limit:02d} allowed")

    avg_sec = pacing["avg_seconds"]
    if avg_sec > 0:
        delta = pacing["pace_vs_target"]
        if delta > 0:
            pace_label = f"+{delta:.1f}s slow"
        elif delta < 0:
            pace_label = f"{delta:.1f}s fast"
        else:
            pace_label = "on target"
        print(f"  Avg time/question: {avg_sec:.1f}s  ({pace_label} vs 18s target)")

    # Skipped question review (same pattern as show_score_report)
    if results is not None and questions is not None:
        from ccat.models.result import Outcome
        q_lookup = {q.id: q for q in questions}
        skipped = [r for r in results if r.outcome == Outcome.SKIPPED]
        if skipped:
            _print_separator(w)
            print(f"\n  {BOLD}Skipped Questions ({len(skipped)}):{RESET}")
            input("  Press Enter to review...")
            for r in skipped:
                q = q_lookup.get(r.question_id)
                if q is None:
                    continue
                print(f"\n  {BOLD}{q.id}{RESET}: {q.prompt}")
                correct_idx = ord(r.correct_answer) - ord('A')
                for i, choice in enumerate(q.choices):
                    marker = ""
                    if i == correct_idx:
                        marker = f" {GREEN}<-- correct{RESET}"
                    label = chr(65 + i)
                    print(f"    {label}) {choice}{marker}")
                print(f"  {DIM}Explanation: {q.explanation}{RESET}")

    _print_separator(w)
    print()


# ---------------------------------------------------------------------------
# Non-blocking keypress (platform adapters for timed input)
# ---------------------------------------------------------------------------

def _kbhit_windows(timeout: float) -> str:
    """Non-blocking keypress check on Windows. Returns key or '' if timeout."""
    import msvcrt
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        if msvcrt.kbhit():
            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0"):
                msvcrt.getwch()  # consume extended key second byte
                return ""
            return ch.upper()
        time.sleep(0.05)  # 50ms poll interval -- low CPU, responsive enough
    return ""  # timeout with no keypress


def _kbhit_unix(timeout: float) -> str:
    """Non-blocking keypress check on Unix. Returns key or '' if timeout."""
    import select
    import tty
    import termios
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        rlist, _, _ = select.select([sys.stdin], [], [], timeout)
        if rlist:
            ch = sys.stdin.read(1)
            return ch.upper()
        return ""
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


# ---------------------------------------------------------------------------
# In-place timer display update
# ---------------------------------------------------------------------------

def update_timer_display(
    question_num: int,
    total: int,
    remaining_seconds: float,
    category: str,
) -> None:
    """Update the timer in the header line in-place using ANSI cursor positioning.

    Saves cursor position, moves to line 2 (the header line), overwrites it,
    then restores cursor position. This avoids clearing the screen or
    reprinting the question.
    """
    if not _IS_TTY:
        return  # no in-place updates when piped

    mins = int(remaining_seconds) // 60
    secs = int(remaining_seconds) % 60
    cat_display = category.capitalize()
    header = f"  Q{question_num}/{total} | {cat_display} | {mins:02d}:{secs:02d} remaining"
    term_width = shutil.get_terminal_size(fallback=(80, 24)).columns
    # Pad to terminal width to clear any leftover characters from previous header
    padded = header.ljust(min(60, term_width - 4))

    # Save cursor, move to row 2 col 1, clear line, print header, restore cursor
    sys.stdout.write("\033[s")           # save cursor position
    sys.stdout.write("\033[2;1H")        # move to row 2, col 1 (header line)
    sys.stdout.write("\033[2K")          # clear entire line
    sys.stdout.write(f"{BOLD}{padded}{RESET}")
    sys.stdout.write("\033[u")           # restore cursor position
    sys.stdout.flush()


# ---------------------------------------------------------------------------
# Answer input loop (timed variant with real-time timer refresh)
# ---------------------------------------------------------------------------

def get_answer_timed(
    num_choices: int,
    timer,   # CountdownTimer -- not type-hinted to avoid circular import
    question_num: int,
    total: int,
    category: str,
) -> str:
    """Like get_answer() but refreshes the countdown timer display every ~1 second.

    Uses platform-specific non-blocking I/O to poll for keypresses with
    1-second timeouts. Between polls, updates the timer display in-place.

    Returns:
        ``'A'``-``'E'``  valid answer letter
        ``'S'``          skip (Enter key or 'S')
        ``'Q'``          quit
        ``'T'``          time expired during input
    """
    valid_letters = {chr(65 + i) for i in range(num_choices)}
    valid_numbers = {str(i + 1) for i in range(num_choices)}

    # Drain any buffered keystrokes (keyboard repeat from previous answer)
    if sys.platform == "win32":
        import msvcrt
        while msvcrt.kbhit():
            msvcrt.getwch()

    input_start = time.perf_counter()
    _MIN_RESPONSE = 0.3

    kbhit = _kbhit_windows if sys.platform == "win32" else _kbhit_unix

    while True:
        # Check timer expiry
        if timer.is_expired:
            return "T"  # time expired during input

        # Poll for keypress with 1-second timeout
        ch = kbhit(1.0)

        if ch == "":
            # No key pressed -- refresh timer display and continue
            update_timer_display(question_num, total, timer.remaining_seconds, category)
            continue

        # Debounce: discard keys arriving within 300ms of question display
        if time.perf_counter() - input_start < _MIN_RESPONSE:
            continue

        if ch in ("\r", "\n", "S"):
            return "S"
        if ch == "Q":
            return "Q"
        if ch in valid_letters:
            return ch
        if ch in valid_numbers:
            return chr(64 + int(ch))  # '1'->'A', '2'->'B', etc.
        # Invalid key: silently ignore and re-poll


# ---------------------------------------------------------------------------
# Answer input loop
# ---------------------------------------------------------------------------

def get_answer(num_choices: int) -> str:
    """Block until the user presses a valid answer key.

    Returns:
        ``'A'``–``'E'``  valid answer letter
        ``'S'``          skip (Enter key or 'S')
        ``'Q'``          quit

    Single keypress — no Enter required for answer keys.
    Enter alone = skip (D-05).
    Numbers 1–5 are accepted as aliases for A–E (EXAM-04).
    Invalid keys (including extended key sequences) are silently ignored
    and the function re-prompts (INFRA-04).
    No undo or confirmation (D-06).
    """
    valid_letters = {chr(65 + i) for i in range(num_choices)}
    valid_numbers = {str(i + 1) for i in range(num_choices)}

    # Drain any buffered keystrokes (keyboard repeat from previous answer)
    if sys.platform == "win32":
        import msvcrt
        while msvcrt.kbhit():
            msvcrt.getwch()

    # Keypresses arriving within this window are stale repeats, not real input.
    # No human reads a question and answers in under 300ms.
    input_start = time.perf_counter()
    _MIN_RESPONSE = 0.3

    while True:
        ch = get_keypress()

        if time.perf_counter() - input_start < _MIN_RESPONSE:
            continue  # discard keyboard repeat from previous answer

        if ch in ("\r", "\n", "S"):
            return "S"
        if ch == "Q":
            return "Q"
        if ch in valid_letters:
            return ch
        if ch in valid_numbers:
            return chr(64 + int(ch))  # '1'->'A', '2'->'B', etc.
        # Empty string (extended key consumed) or any other key: re-prompt silently.
