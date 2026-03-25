"""Session store using JSONL persistence with atomic writes.

Session history is stored as JSONL.
Atomic write-then-rename prevents corruption on interrupted writes (Ctrl+C).
Best scores are tracked per mode in best_scores.json.
"""

import json
import os
import tempfile
from dataclasses import asdict
from pathlib import Path

from ccat.models.result import QuestionResult, Outcome
from ccat.models.session import SessionResult

DATA_DIR = Path.home() / ".ccat"
SESSIONS_PATH = DATA_DIR / "sessions.jsonl"
BEST_SCORES_PATH = DATA_DIR / "best_scores.json"


def _write_atomic(path: Path, content: str) -> None:
    """Write content to path atomically via temp file + os.replace.

    Creates parent directories if needed. On failure, cleans up the
    temp file before re-raising.

    Parameters
    ----------
    path:
        Target file path.
    content:
        String content to write.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        dir=str(path.parent), suffix=".tmp", prefix=path.stem
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, str(path))
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def append_session(result: SessionResult) -> None:
    """Append a session result as one JSON line to sessions.jsonl.

    Uses atomic write (read existing + append + write-replace) to prevent
    corruption on interrupted writes.

    Parameters
    ----------
    result:
        The completed session to persist.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    existing = SESSIONS_PATH.read_text(encoding="utf-8") if SESSIONS_PATH.exists() else ""
    new_line = json.dumps(asdict(result), ensure_ascii=False) + "\n"
    full_content = existing + new_line
    _write_atomic(SESSIONS_PATH, full_content)


def load_sessions() -> list[dict]:
    """Load all session records from sessions.jsonl.

    Returns an empty list if the file does not exist.
    Skips corrupted or malformed lines without raising an exception.

    Returns
    -------
    list[dict]
        All valid session records as plain dicts.
    """
    if not SESSIONS_PATH.exists():
        return []
    sessions: list[dict] = []
    with SESSIONS_PATH.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue  # Skip blank lines
            try:
                sessions.append(json.loads(line))
            except json.JSONDecodeError:
                pass  # Skip corrupted lines; don't crash
    return sessions


def load_best_scores() -> dict:
    """Load best scores from best_scores.json.

    Returns
    -------
    dict
        Best scores keyed by mode, or empty dict if file missing/corrupted.
    """
    if not BEST_SCORES_PATH.exists():
        return {}
    try:
        return json.loads(BEST_SCORES_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def update_best_score(mode: str, summary: dict, timestamp: str) -> bool:
    """Update best score for a mode if the new score is better.

    For exam mode: best = highest raw correct count (D-10).
    For drill/sprint: best = highest accuracy percentage.

    Parameters
    ----------
    mode:
        Session mode ("exam", "drill", or "sprint").
    summary:
        Score summary dict from compute_summary.
    timestamp:
        ISO timestamp of the session.

    Returns
    -------
    bool
        True if best score was updated, False otherwise.
    """
    bests = load_best_scores()
    current = bests.get(mode, {})
    updated = False

    if mode == "exam":
        if summary["correct"] > current.get("correct", 0):
            bests[mode] = {
                "correct": summary["correct"],
                "total": summary["total"],
                "timestamp": timestamp,
            }
            updated = True
    else:  # drill, sprint
        if summary["pct_of_attempted"] > current.get("accuracy_pct", 0.0):
            bests[mode] = {
                "accuracy_pct": summary["pct_of_attempted"],
                "correct": summary["correct"],
                "attempted": summary["attempted"],
                "timestamp": timestamp,
            }
            updated = True

    if updated:
        _write_atomic(BEST_SCORES_PATH, json.dumps(bests, indent=2, ensure_ascii=False))

    return updated


def get_best_for_mode(mode: str) -> dict | None:
    """Get best score for a specific mode.

    Parameters
    ----------
    mode:
        Session mode ("exam", "drill", or "sprint").

    Returns
    -------
    dict | None
        Best score dict or None if no best recorded.
    """
    return load_best_scores().get(mode)


def deserialize_session(raw: dict) -> SessionResult:
    """Convert a raw dict (from JSON) back to a SessionResult.

    Restores Outcome enums on each QuestionResult.

    Parameters
    ----------
    raw:
        Raw session dict as loaded from JSONL.

    Returns
    -------
    SessionResult
        Fully typed session result with Outcome enums.
    """
    results = [
        QuestionResult(
            question_id=r["question_id"],
            category=r["category"],
            difficulty=r["difficulty"],
            outcome=Outcome(r["outcome"]),
            user_answer=r["user_answer"],
            correct_answer=r["correct_answer"],
            response_seconds=r["response_seconds"],
        )
        for r in raw["results"]
    ]
    return SessionResult(
        results=results,
        timestamp=raw["timestamp"],
        total_seconds=raw["total_seconds"],
        mode=raw.get("mode", "exam"),
    )
