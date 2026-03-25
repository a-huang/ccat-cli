import threading
import time


class CountdownTimer:
    """Exam-level countdown. Start once; poll is_expired between questions.

    Uses time.perf_counter() anchor for all timing calculations.
    Never uses sleep accumulation for elapsed time.
    """

    def __init__(self, duration_seconds: int):
        self._duration = duration_seconds
        self._start: float | None = None
        self._expired = threading.Event()

    def start(self) -> None:
        """Start the countdown. Can only be called once."""
        self._start = time.perf_counter()
        t = threading.Thread(target=self._run, daemon=True)
        t.start()

    def _run(self) -> None:
        """Background thread: sleep for duration then set expired event."""
        time.sleep(self._duration)
        self._expired.set()

    @property
    def is_expired(self) -> bool:
        """True if the countdown has finished."""
        return self._expired.is_set()

    @property
    def remaining_seconds(self) -> float:
        """Seconds remaining, computed from perf_counter anchor. Never negative."""
        if self._start is None:
            return float(self._duration)
        return max(0.0, self._duration - (time.perf_counter() - self._start))

    @property
    def elapsed_seconds(self) -> float:
        """Seconds elapsed since start(). 0.0 if not started."""
        if self._start is None:
            return 0.0
        return time.perf_counter() - self._start
