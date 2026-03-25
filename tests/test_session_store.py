"""Tests for session store JSONL persistence."""

import json
import pytest
from pathlib import Path

from ccat.data import session_store
from ccat.models.result import QuestionResult, Outcome
from ccat.models.session import SessionResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_session() -> SessionResult:
    """Create a minimal SessionResult for testing."""
    results = [
        QuestionResult(
            question_id="num-001",
            category="numerical",
            difficulty="easy",
            outcome=Outcome.CORRECT,
            user_answer="B",
            correct_answer="B",
            response_seconds=12.5,
        ),
        QuestionResult(
            question_id="ver-001",
            category="verbal",
            difficulty="medium",
            outcome=Outcome.INCORRECT,
            user_answer="A",
            correct_answer="C",
            response_seconds=20.0,
        ),
        QuestionResult(
            question_id="log-001",
            category="logic",
            difficulty="hard",
            outcome=Outcome.SKIPPED,
            user_answer=None,
            correct_answer="D",
            response_seconds=0.0,
        ),
    ]
    return SessionResult.from_results(results, total_seconds=900.0)


# ---------------------------------------------------------------------------
# Fixture: redirect DATA_DIR and SESSIONS_PATH to tmp_path
# ---------------------------------------------------------------------------

@pytest.fixture
def tmp_store(tmp_path: Path, monkeypatch):
    """Redirect session store paths to a temp directory."""
    monkeypatch.setattr(session_store, "DATA_DIR", tmp_path)
    monkeypatch.setattr(session_store, "SESSIONS_PATH", tmp_path / "sessions.jsonl")
    monkeypatch.setattr(session_store, "BEST_SCORES_PATH", tmp_path / "best_scores.json")
    return tmp_path / "sessions.jsonl"


# ---------------------------------------------------------------------------
# append_session tests
# ---------------------------------------------------------------------------

def test_append_creates_file(tmp_store: Path) -> None:
    """append_session creates the JSONL file if it does not exist."""
    assert not tmp_store.exists()
    session_store.append_session(_make_session())
    assert tmp_store.exists()


def test_append_creates_dir_if_missing(tmp_path: Path, monkeypatch) -> None:
    """append_session creates the data directory if it does not exist."""
    nested = tmp_path / "nested" / "data"
    monkeypatch.setattr(session_store, "DATA_DIR", nested)
    monkeypatch.setattr(session_store, "SESSIONS_PATH", nested / "sessions.jsonl")
    assert not nested.exists()
    session_store.append_session(_make_session())
    assert (nested / "sessions.jsonl").exists()


def test_append_writes_valid_json_line(tmp_store: Path) -> None:
    """append_session writes a single parseable JSON line."""
    session_store.append_session(_make_session())
    lines = [ln.strip() for ln in tmp_store.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 1
    parsed = json.loads(lines[0])
    assert isinstance(parsed, dict)
    assert "results" in parsed
    assert "timestamp" in parsed
    assert "total_seconds" in parsed


def test_multiple_appends_produce_multiple_lines(tmp_store: Path) -> None:
    """Three append_session calls produce three separate lines."""
    for _ in range(3):
        session_store.append_session(_make_session())
    lines = [ln.strip() for ln in tmp_store.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 3
    for line in lines:
        json.loads(line)  # each line must be valid JSON


def test_append_does_not_overwrite(tmp_store: Path) -> None:
    """Second append does not overwrite first (append mode)."""
    session_store.append_session(_make_session())
    first_content = tmp_store.read_text(encoding="utf-8")
    session_store.append_session(_make_session())
    second_content = tmp_store.read_text(encoding="utf-8")
    assert second_content.startswith(first_content)


# ---------------------------------------------------------------------------
# load_sessions tests
# ---------------------------------------------------------------------------

def test_load_sessions_empty_when_no_file(tmp_store: Path) -> None:
    """load_sessions returns empty list when file does not exist."""
    assert not tmp_store.exists()
    result = session_store.load_sessions()
    assert result == []


def test_load_sessions_returns_dicts(tmp_store: Path) -> None:
    """load_sessions returns a list of dicts after append."""
    session_store.append_session(_make_session())
    sessions = session_store.load_sessions()
    assert len(sessions) == 1
    assert isinstance(sessions[0], dict)


def test_load_sessions_returns_all(tmp_store: Path) -> None:
    """load_sessions returns all appended sessions."""
    for _ in range(3):
        session_store.append_session(_make_session())
    sessions = session_store.load_sessions()
    assert len(sessions) == 3


def test_load_sessions_skips_corrupted_lines(tmp_store: Path) -> None:
    """Corrupted JSONL lines are skipped without raising an exception."""
    # Write: valid + garbage + valid
    session = _make_session()
    valid_line = json.dumps({"results": [], "timestamp": "2026-01-01T00:00:00", "total_seconds": 0.0})
    garbage_line = "this is not json {{{"
    tmp_store.write_text(
        valid_line + "\n" + garbage_line + "\n" + valid_line + "\n",
        encoding="utf-8",
    )
    sessions = session_store.load_sessions()
    assert len(sessions) == 2


def test_load_sessions_skips_empty_lines(tmp_store: Path) -> None:
    """Empty lines in the JSONL file are skipped without crashing."""
    valid_line = json.dumps({"results": [], "timestamp": "2026-01-01T00:00:00", "total_seconds": 0.0})
    tmp_store.write_text(
        "\n" + valid_line + "\n\n" + valid_line + "\n",
        encoding="utf-8",
    )
    sessions = session_store.load_sessions()
    assert len(sessions) == 2


# ---------------------------------------------------------------------------
# Atomic write tests
# ---------------------------------------------------------------------------

def test_append_session_atomic_writes_valid_content(tmp_store: Path) -> None:
    """append_session uses atomic write (temp+replace) and file is valid JSON lines."""
    session_store.append_session(_make_session())
    assert tmp_store.exists()
    lines = [ln.strip() for ln in tmp_store.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 1
    parsed = json.loads(lines[0])
    assert "results" in parsed


def test_append_session_preserves_existing(tmp_store: Path) -> None:
    """append_session preserves existing sessions when appending (read-append-rewrite)."""
    session_store.append_session(_make_session())
    first_content = tmp_store.read_text(encoding="utf-8")
    session_store.append_session(_make_session())
    second_content = tmp_store.read_text(encoding="utf-8")
    assert second_content.startswith(first_content)
    lines = [ln.strip() for ln in second_content.splitlines() if ln.strip()]
    assert len(lines) == 2


def test_write_atomic_cleans_up_on_failure(tmp_store: Path) -> None:
    """_write_atomic cleans up temp file on write failure."""
    import glob
    parent = tmp_store.parent
    # Count existing tmp files before
    before = set(glob.glob(str(parent / "*.tmp")))
    # Try to write to an invalid path that will fail
    try:
        session_store._write_atomic(parent / "sub" / "nonexistent" / "file.json", "test")
    except Exception:
        pass
    after = set(glob.glob(str(parent / "*.tmp")))
    # No leftover tmp files
    assert after == before


# ---------------------------------------------------------------------------
# Best scores tests
# ---------------------------------------------------------------------------

def test_load_best_scores_empty_when_no_file(tmp_store: Path) -> None:
    """load_best_scores returns empty dict when file does not exist."""
    result = session_store.load_best_scores()
    assert result == {}


def test_load_best_scores_empty_on_corrupted_json(tmp_store: Path) -> None:
    """load_best_scores returns empty dict on corrupted JSON."""
    best_path = tmp_store.parent / "best_scores.json"
    best_path.write_text("{{{not valid json", encoding="utf-8")
    result = session_store.load_best_scores()
    assert result == {}


def test_update_best_score_exam_creates_entry(tmp_store: Path) -> None:
    """update_best_score creates exam entry with correct count."""
    summary = {"correct": 38, "total": 50, "pct_of_attempted": 76.0, "attempted": 50}
    result = session_store.update_best_score("exam", summary, "2026-01-01T00:00:00")
    assert result is True
    best = session_store.load_best_scores()
    assert best["exam"]["correct"] == 38
    assert best["exam"]["total"] == 50


def test_update_best_score_exam_no_overwrite_when_worse(tmp_store: Path) -> None:
    """update_best_score does NOT overwrite existing best of 38 with 35."""
    summary_good = {"correct": 38, "total": 50, "pct_of_attempted": 76.0, "attempted": 50}
    session_store.update_best_score("exam", summary_good, "2026-01-01T00:00:00")
    summary_worse = {"correct": 35, "total": 50, "pct_of_attempted": 70.0, "attempted": 50}
    result = session_store.update_best_score("exam", summary_worse, "2026-01-02T00:00:00")
    assert result is False
    best = session_store.load_best_scores()
    assert best["exam"]["correct"] == 38


def test_update_best_score_exam_overwrites_when_better(tmp_store: Path) -> None:
    """update_best_score DOES overwrite existing best of 38 with 40."""
    summary_ok = {"correct": 38, "total": 50, "pct_of_attempted": 76.0, "attempted": 50}
    session_store.update_best_score("exam", summary_ok, "2026-01-01T00:00:00")
    summary_better = {"correct": 40, "total": 50, "pct_of_attempted": 80.0, "attempted": 50}
    result = session_store.update_best_score("exam", summary_better, "2026-01-02T00:00:00")
    assert result is True
    best = session_store.load_best_scores()
    assert best["exam"]["correct"] == 40


def test_update_best_score_drill_creates_entry(tmp_store: Path) -> None:
    """update_best_score creates drill entry with accuracy percentage."""
    summary = {"pct_of_attempted": 85.0, "correct": 17, "attempted": 20, "total": 20}
    result = session_store.update_best_score("drill", summary, "2026-01-01T00:00:00")
    assert result is True
    best = session_store.load_best_scores()
    assert best["drill"]["accuracy_pct"] == 85.0
    assert best["drill"]["correct"] == 17
    assert best["drill"]["attempted"] == 20


def test_update_best_score_sprint_uses_accuracy(tmp_store: Path) -> None:
    """update_best_score for sprint uses same accuracy logic as drill."""
    summary = {"pct_of_attempted": 90.0, "correct": 9, "attempted": 10, "total": 10}
    result = session_store.update_best_score("sprint", summary, "2026-01-01T00:00:00")
    assert result is True
    best = session_store.load_best_scores()
    assert best["sprint"]["accuracy_pct"] == 90.0


def test_get_best_for_mode_returns_stored(tmp_store: Path) -> None:
    """get_best_for_mode returns stored best dict."""
    summary = {"correct": 38, "total": 50, "pct_of_attempted": 76.0, "attempted": 50}
    session_store.update_best_score("exam", summary, "2026-01-01T00:00:00")
    result = session_store.get_best_for_mode("exam")
    assert result is not None
    assert result["correct"] == 38


def test_get_best_for_mode_returns_none_when_missing(tmp_store: Path) -> None:
    """get_best_for_mode returns None when no best recorded."""
    result = session_store.get_best_for_mode("exam")
    assert result is None


# ---------------------------------------------------------------------------
# Deserialization tests
# ---------------------------------------------------------------------------

def test_deserialize_session_round_trip(tmp_store: Path) -> None:
    """deserialize_session converts raw dict back to SessionResult with Outcome enums."""
    original = _make_session()
    from dataclasses import asdict
    raw = asdict(original)
    restored = session_store.deserialize_session(raw)
    assert isinstance(restored, SessionResult)
    assert len(restored.results) == 3
    assert restored.results[0].outcome == Outcome.CORRECT
    assert restored.results[1].outcome == Outcome.INCORRECT
    assert restored.results[2].outcome == Outcome.SKIPPED
    assert restored.timestamp == original.timestamp
    assert restored.total_seconds == original.total_seconds


def test_deserialize_session_missing_mode_defaults_exam(tmp_store: Path) -> None:
    """deserialize_session handles missing 'mode' key by defaulting to 'exam'."""
    original = _make_session()
    from dataclasses import asdict
    raw = asdict(original)
    del raw["mode"]
    restored = session_store.deserialize_session(raw)
    assert restored.mode == "exam"
