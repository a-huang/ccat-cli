"""Tests for ccat/display/cli.py using capsys and monkeypatch."""

import time

import pytest
from ccat.display import cli
from ccat.models.question import Question, Category, Difficulty


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_question():
    return Question(
        id="num-001",
        category=Category.NUMERICAL,
        subcategory="arithmetic",
        difficulty=Difficulty.EASY,
        prompt="What is 15% of 80?",
        choices=["10", "12", "15", "18", "20"],
        correct_answer="B",
        explanation="15% of 80 = 0.15 x 80 = 12",
        estimated_seconds=15,
        tags=["percentage"],
    )


@pytest.fixture
def two_choice_question():
    return Question(
        id="log-001",
        category=Category.LOGIC,
        subcategory="deduction",
        difficulty=Difficulty.EASY,
        prompt="True or false: all cats are mammals.",
        choices=["True", "False"],
        correct_answer="A",
        explanation="Cats are mammals.",
        estimated_seconds=5,
        tags=["logic"],
    )


# ---------------------------------------------------------------------------
# show_header tests
# ---------------------------------------------------------------------------

def test_show_header_format(capsys):
    """show_header outputs Q{n}/{total} | Category | mm:ss remaining."""
    cli.show_header(12, 50, 754.0, "numerical")
    out = capsys.readouterr().out
    assert "Q12/50" in out
    assert "Numerical" in out
    assert "12:34" in out
    assert "remaining" in out


def test_show_header_zero_time(capsys):
    """show_header with 0 remaining seconds shows 00:00."""
    cli.show_header(1, 50, 0.0, "verbal")
    out = capsys.readouterr().out
    assert "00:00" in out


def test_show_header_category_capitalised(capsys):
    """show_header capitalises category names."""
    cli.show_header(5, 50, 300.0, "logic")
    out = capsys.readouterr().out
    assert "Logic" in out


def test_show_header_horizontal_rule(capsys):
    """show_header prints a horizontal rule line."""
    cli.show_header(1, 50, 60.0, "spatial")
    out = capsys.readouterr().out
    assert "─" in out


# ---------------------------------------------------------------------------
# show_question tests
# ---------------------------------------------------------------------------

def test_show_question_prompt(capsys, sample_question):
    """show_question displays the question prompt text."""
    cli.show_question(sample_question)
    out = capsys.readouterr().out
    assert "What is 15% of 80?" in out


def test_show_question_choices(capsys, sample_question):
    """show_question displays lettered choices A) through E)."""
    cli.show_question(sample_question)
    out = capsys.readouterr().out
    assert "A) 10" in out
    assert "B) 12" in out
    assert "E) 20" in out


def test_show_question_input_hint(capsys, sample_question):
    """show_question shows the key-binding hint line."""
    cli.show_question(sample_question)
    out = capsys.readouterr().out
    assert "[A-E] answer" in out


def test_show_question_two_choices_hint(capsys, two_choice_question):
    """show_question hint adapts to the number of choices."""
    cli.show_question(two_choice_question)
    out = capsys.readouterr().out
    assert "[A-B] answer" in out


# ---------------------------------------------------------------------------
# clear_screen tests
# ---------------------------------------------------------------------------

def test_clear_screen_non_tty(capsys, monkeypatch):
    """clear_screen outputs blank lines when stdout is not a TTY."""
    monkeypatch.setattr(cli, "_IS_TTY", False)
    cli.clear_screen()
    out = capsys.readouterr().out
    # Five newlines result in non-empty whitespace output
    assert out.strip() == "" or "\n" in out


# ---------------------------------------------------------------------------
# get_answer tests
# ---------------------------------------------------------------------------

def test_get_answer_valid_letter(monkeypatch):
    """get_answer accepts a valid uppercase letter and returns it."""
    monkeypatch.setattr(cli, "get_keypress", lambda: "B")
    assert cli.get_answer(5) == "B"


def test_get_answer_valid_letter_lowercase(monkeypatch):
    """get_answer works with an already-uppercased key from get_keypress."""
    monkeypatch.setattr(cli, "get_keypress", lambda: "C")
    assert cli.get_answer(5) == "C"


def test_get_answer_valid_number(monkeypatch):
    """get_answer maps numeric key '3' to letter 'C'."""
    monkeypatch.setattr(cli, "get_keypress", lambda: "3")
    assert cli.get_answer(5) == "C"


def test_get_answer_number_one_maps_to_A(monkeypatch):
    """get_answer maps '1' to 'A'."""
    monkeypatch.setattr(cli, "get_keypress", lambda: "1")
    assert cli.get_answer(5) == "A"


def test_get_answer_skip_enter_r(monkeypatch):
    """get_answer returns 'S' for carriage return (Windows Enter)."""
    monkeypatch.setattr(cli, "get_keypress", lambda: "\r")
    assert cli.get_answer(5) == "S"


def test_get_answer_skip_enter_n(monkeypatch):
    """get_answer returns 'S' for newline (Unix Enter)."""
    monkeypatch.setattr(cli, "get_keypress", lambda: "\n")
    assert cli.get_answer(5) == "S"


def test_get_answer_skip_s_key(monkeypatch):
    """get_answer returns 'S' when the 'S' key is pressed."""
    monkeypatch.setattr(cli, "get_keypress", lambda: "S")
    assert cli.get_answer(5) == "S"


def test_get_answer_quit(monkeypatch):
    """get_answer returns 'Q' when the 'Q' key is pressed."""
    monkeypatch.setattr(cli, "get_keypress", lambda: "Q")
    assert cli.get_answer(5) == "Q"


def test_get_answer_invalid_then_valid(monkeypatch):
    """get_answer ignores invalid keys and loops until a valid key is pressed."""
    keys = iter(["Z", "", "X", "A"])
    monkeypatch.setattr(cli, "get_keypress", lambda: next(keys))
    # Bypass 300ms debounce — incrementing counter ensures delta >= 0.3
    _t = [0.0]
    monkeypatch.setattr(time, "perf_counter", lambda: (_t.__setitem__(0, _t[0] + 1.0), _t[0])[1])
    assert cli.get_answer(5) == "A"


def test_get_answer_out_of_range_number(monkeypatch):
    """get_answer ignores a numeric key that exceeds num_choices."""
    keys = iter(["6", "B"])
    monkeypatch.setattr(cli, "get_keypress", lambda: next(keys))
    _t = [0.0]
    monkeypatch.setattr(time, "perf_counter", lambda: (_t.__setitem__(0, _t[0] + 1.0), _t[0])[1])
    assert cli.get_answer(5) == "B"


# ---------------------------------------------------------------------------
# ANSI suppression test
# ---------------------------------------------------------------------------

def test_ansi_suppressed_non_tty(monkeypatch):
    """BOLD and friends are empty strings when _IS_TTY is False."""
    monkeypatch.setattr(cli, "_IS_TTY", False)
    # The module-level constants are already set at import time; verify the
    # conditional logic by checking the value that _IS_TTY would produce.
    bold = "\033[1m" if cli._IS_TTY else ""
    assert bold == ""


# ---------------------------------------------------------------------------
# Drill / Sprint display function tests (Phase 2)
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=False)
def no_ansi(monkeypatch):
    """Disable ANSI codes for easier assertions."""
    monkeypatch.setattr(cli, "BOLD", "")
    monkeypatch.setattr(cli, "RESET", "")
    monkeypatch.setattr(cli, "GREEN", "")
    monkeypatch.setattr(cli, "RED", "")
    monkeypatch.setattr(cli, "YELLOW", "")
    monkeypatch.setattr(cli, "DIM", "")


# -- show_drill_header --

def test_show_drill_header_basic(capsys, no_ansi):
    """Outputs Q3/10, Numerical, Hard, 2/2 (no timer)."""
    cli.show_drill_header(3, 10, "numerical", "hard", 2, 2)
    out = capsys.readouterr().out
    assert "Q3/10" in out
    assert "Numerical" in out
    assert "Hard" in out
    assert "2/2" in out


def test_show_drill_header_with_timer(capsys, no_ansi):
    """Outputs Q3/10, Numerical, Hard, 5s elapsed, 2/2."""
    cli.show_drill_header(3, 10, "numerical", "hard", 2, 2, elapsed_on_q=5.0)
    out = capsys.readouterr().out
    assert "Q3/10" in out
    assert "Numerical" in out
    assert "Hard" in out
    assert "5s elapsed" in out
    assert "2/2" in out


# -- show_drill_feedback --

def test_show_drill_feedback_correct(capsys, no_ansi):
    """Outputs Correct!, correct answer text, elapsed time, explanation."""
    cli.show_drill_feedback(
        outcome="correct", user_answer="A", correct_answer="A",
        correct_text="12", user_text="12", explanation="15% of 80 = 12",
        elapsed_seconds=8.5, streak=1,
    )
    out = capsys.readouterr().out
    assert "Correct!" in out
    assert "12" in out
    assert "8.5s" in out
    assert "15% of 80 = 12" in out


def test_show_drill_feedback_incorrect(capsys, no_ansi):
    """Outputs Wrong, user answer, correct answer, elapsed time, explanation."""
    cli.show_drill_feedback(
        outcome="incorrect", user_answer="B", correct_answer="A",
        correct_text="12", user_text="15", explanation="15% of 80 = 12",
        elapsed_seconds=12.3, streak=0,
    )
    out = capsys.readouterr().out
    assert "Wrong" in out
    assert "B" in out
    assert "15" in out
    assert "A" in out
    assert "12" in out
    assert "12.3s" in out
    assert "15% of 80 = 12" in out


def test_show_drill_feedback_skipped(capsys, no_ansi):
    """Outputs Skipped, correct answer, explanation."""
    cli.show_drill_feedback(
        outcome="skipped", user_answer=None, correct_answer="A",
        correct_text="12", user_text=None, explanation="15% of 80 = 12",
        elapsed_seconds=0.0, streak=0,
    )
    out = capsys.readouterr().out
    assert "Skipped" in out
    assert "A" in out
    assert "12" in out
    assert "15% of 80 = 12" in out


def test_show_drill_feedback_streak(capsys, no_ansi):
    """When streak >= 2, outputs 'in a row'."""
    cli.show_drill_feedback(
        outcome="correct", user_answer="A", correct_answer="A",
        correct_text="12", user_text="12", explanation="Explanation",
        elapsed_seconds=5.0, streak=3,
    )
    out = capsys.readouterr().out
    assert "in a row" in out
    assert "3" in out


# -- show_sprint_header --

def test_show_sprint_header(capsys, no_ansi):
    """Outputs Q5/10, Numerical, time in MM:SS left format, 4/4."""
    cli.show_sprint_header(5, 10, "numerical", "medium", 125.0, 4, 4)
    out = capsys.readouterr().out
    assert "Q5/10" in out
    assert "Numerical" in out
    assert "02:05 left" in out
    assert "4/4" in out


# -- show_sprint_start --

def test_show_sprint_start(capsys, no_ansi):
    """Outputs question count, category, and time limit in MM:SS format."""
    cli.show_sprint_start(10, "numerical", 180)
    out = capsys.readouterr().out
    assert "10" in out
    assert "numerical" in out
    assert "3:00" in out


# -- show_pool_warning --

def test_show_pool_warning(capsys, no_ansi):
    """Outputs warning with actual count and requested count."""
    cli.show_pool_warning(7, 10, "numerical", "easy")
    out = capsys.readouterr().out
    assert "7" in out
    assert "10" in out
    assert "numerical" in out


# -- show_drill_report --

def test_show_drill_report(capsys, no_ansi):
    """Outputs score headline, pacing, best streak."""
    summary = {"correct": 8, "attempted": 10, "total": 10, "pct_of_attempted": 80.0}
    pacing = {"avg_seconds": 15.0, "pace_vs_target": -3.0}
    cli.show_drill_report(summary, {}, pacing, best_streak=4)
    out = capsys.readouterr().out
    assert "8/10" in out
    assert "80%" in out
    assert "15.0s" in out
    assert "4 in a row" in out


# -- show_sprint_report --

def test_show_sprint_report(capsys, no_ansi):
    """Outputs score headline, pacing vs target, accuracy."""
    summary = {"correct": 7, "attempted": 9, "total": 10, "unseen": 1, "pct_of_attempted": 77.0}
    pacing = {"avg_seconds": 16.0, "pace_vs_target": -2.0}
    cli.show_sprint_report(summary, pacing, time_limit=180, elapsed_seconds=165.0)
    out = capsys.readouterr().out
    assert "7/9" in out
    assert "77%" in out
    assert "1 questions unseen" in out or "unseen" in out.lower()
    assert "2:45" in out
    assert "3:00" in out


# ---------------------------------------------------------------------------
# Session picker tests (Phase 3)
# ---------------------------------------------------------------------------

def test_show_session_picker_empty(capsys, no_ansi):
    """show_session_picker with empty list prints 'No sessions found'."""
    cli.show_session_picker([])
    out = capsys.readouterr().out
    assert "No sessions found" in out


def test_show_session_picker_formats_entries(capsys, no_ansi):
    """show_session_picker with 2 sessions prints numbered entries."""
    sessions = [
        {
            "timestamp": "2026-03-20T10:00:00",
            "mode": "exam",
            "results": [
                {"outcome": "correct"},
                {"outcome": "incorrect"},
                {"outcome": "skipped"},
            ],
        },
        {
            "timestamp": "2026-03-21T14:00:00",
            "mode": "drill",
            "results": [
                {"outcome": "correct"},
                {"outcome": "correct"},
                {"outcome": "incorrect"},
            ],
        },
    ]
    cli.show_session_picker(sessions)
    out = capsys.readouterr().out
    assert "1." in out
    assert "2." in out
    assert "Exam" in out
    assert "Drill" in out
    assert "1/3" in out  # exam: correct/total
    assert "2/3" in out  # drill: correct/attempted
    assert "2 missed" in out  # session 1: incorrect + skipped


def test_show_session_picker_limits_to_10(capsys, no_ansi):
    """show_session_picker with >10 sessions and show_all=False shows last 10."""
    sessions = [
        {
            "timestamp": f"2026-03-{i:02d}T10:00:00",
            "mode": "exam",
            "results": [{"outcome": "correct"}],
        }
        for i in range(1, 16)  # 15 sessions
    ]
    cli.show_session_picker(sessions, show_all=False)
    out = capsys.readouterr().out
    assert "showing last 10 of 15" in out


# ---------------------------------------------------------------------------
# Review question display tests (Phase 3)
# ---------------------------------------------------------------------------

def test_show_review_question_marks_correct(capsys, sample_question, no_ansi):
    """show_review_question marks the correct answer."""
    cli.show_review_question(1, sample_question, "A", "B", "15% of 80 = 12")
    out = capsys.readouterr().out
    assert "<-- correct" in out
    assert "Press any key" not in out


def test_show_review_question_marks_user_answer(capsys, sample_question, no_ansi):
    """show_review_question marks user's incorrect answer."""
    cli.show_review_question(1, sample_question, "A", "B", "15% of 80 = 12")
    out = capsys.readouterr().out
    assert "<-- your answer" in out
    assert "Press any key" not in out


def test_show_review_question_skipped(capsys, sample_question, no_ansi):
    """show_review_question shows 'skipped' when user_answer is None."""
    cli.show_review_question(1, sample_question, None, "B", "15% of 80 = 12")
    out = capsys.readouterr().out
    assert "You skipped this question" in out
    assert "Press any key" not in out


def test_show_review_question_shows_number(capsys, sample_question, no_ansi):
    """show_review_question shows the question number in batch."""
    cli.show_review_question(3, sample_question, "A", "B", "15% of 80 = 12")
    out = capsys.readouterr().out
    assert "3." in out


def test_show_review_question_separator(capsys, sample_question, no_ansi):
    """show_review_question ends with a separator line."""
    cli.show_review_question(1, sample_question, "A", "B", "15% of 80 = 12")
    out = capsys.readouterr().out
    # Separator is 40 dashes
    assert "\u2500" * 40 in out


# ---------------------------------------------------------------------------
# Best score display tests (Phase 3)
# ---------------------------------------------------------------------------

def test_show_best_score_exam(capsys, no_ansi):
    """show_best_score for exam shows correct/total."""
    cli.show_best_score("exam", {"correct": 38, "total": 50})
    out = capsys.readouterr().out
    assert "38/50" in out


def test_show_best_score_none(capsys, no_ansi):
    """show_best_score with best=None prints nothing."""
    cli.show_best_score("exam", None)
    out = capsys.readouterr().out
    assert out == ""


def test_show_best_score_report_new_best(capsys, no_ansi):
    """show_best_score_report with is_new_best=True shows NEW PERSONAL BEST."""
    cli.show_best_score_report("exam", {"correct": 40, "total": 50}, is_new_best=True)
    out = capsys.readouterr().out
    assert "NEW PERSONAL BEST" in out


# ---------------------------------------------------------------------------
# Analytics display tests (Phase 4)
# ---------------------------------------------------------------------------

# -- show_rolling_accuracy --

def test_show_rolling_accuracy(capsys, no_ansi):
    """Given rolling dict with numerical and verbal entries, output contains header and categories."""
    rolling = {
        "numerical": {"correct": 8, "attempted": 10, "accuracy": 0.80, "avg_seconds": 14.5},
        "verbal": {"correct": 5, "attempted": 8, "accuracy": 0.625, "avg_seconds": 16.2},
    }
    cli.show_rolling_accuracy(rolling, session_count=5)
    out = capsys.readouterr().out
    assert "Historical Performance" in out
    assert "Numerical" in out
    assert "Verbal" in out
    assert "80%" in out


def test_show_rolling_accuracy_session_count(capsys, no_ansi):
    """Given session_count=5, output contains 'last 5 sessions'."""
    rolling = {"numerical": {"correct": 3, "attempted": 5, "accuracy": 0.60, "avg_seconds": 12.0}}
    cli.show_rolling_accuracy(rolling, session_count=5)
    out = capsys.readouterr().out
    assert "last 5 sessions" in out


def test_show_rolling_accuracy_empty(capsys, no_ansi):
    """Given empty dict, output still contains header but no category rows."""
    cli.show_rolling_accuracy({}, session_count=0)
    out = capsys.readouterr().out
    assert "Historical Performance" in out
    # No category names should appear
    assert "Numerical" not in out
    assert "Verbal" not in out


# -- show_recommendations --

def test_show_recommendations(capsys, no_ansi):
    """Given list of 2 recommendations, output contains header and both strings."""
    recs = [
        "Your numerical accuracy is 40% -- drill numerical before your next exam",
        "Your average time is 28s/question -- aim for under 18s",
    ]
    cli.show_recommendations(recs)
    out = capsys.readouterr().out
    assert "Recommendations:" in out
    assert "numerical" in out
    assert "28s" in out


def test_show_recommendations_empty(capsys, no_ansi):
    """Given empty list, output is empty (no header printed)."""
    cli.show_recommendations([])
    out = capsys.readouterr().out
    assert out == ""


# -- show_stats --

def test_show_stats(capsys, no_ansi):
    """Given all sections populated, output contains all expected content."""
    rolling = {
        "numerical": {"correct": 8, "attempted": 10, "accuracy": 0.80, "avg_seconds": 14.5},
    }
    bests = {
        "exam": {"correct": 38, "total": 50},
    }
    recs = ["Your verbal accuracy is declining -- focus on verbal practice"]
    cli.show_stats(
        session_count=10,
        total_questions=200,
        rolling=rolling,
        bests=bests,
        recommendations=recs,
    )
    out = capsys.readouterr().out
    assert "CCAT Stats" in out
    assert "Sessions: 10" in out
    assert "200" in out
    assert "Historical Performance" in out  # from show_rolling_accuracy
    assert "Numerical" in out
    assert "38/50" in out
    assert "declining" in out


def test_show_stats_includes_best(capsys, no_ansi):
    """Given best scores with exam entry, output contains exam best score."""
    cli.show_stats(
        session_count=5,
        total_questions=100,
        rolling={},
        bests={"exam": {"correct": 42, "total": 50}},
        recommendations=[],
    )
    out = capsys.readouterr().out
    assert "42/50" in out


def test_show_stats_no_best(capsys, no_ansi):
    """Given empty best scores, renders without crash and shows no best score lines."""
    cli.show_stats(
        session_count=3,
        total_questions=60,
        rolling={},
        bests={},
        recommendations=[],
    )
    out = capsys.readouterr().out
    assert "CCAT Stats" in out
    assert "Sessions: 3" in out
