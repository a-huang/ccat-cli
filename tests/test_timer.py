import time
import pytest
from ccat.engine.timer import CountdownTimer


def test_initial_state():
    t = CountdownTimer(900)
    assert not t.is_expired
    assert t.remaining_seconds == 900.0
    assert t.elapsed_seconds == 0.0


def test_remaining_decreases_after_start():
    t = CountdownTimer(10)
    t.start()
    time.sleep(0.05)
    assert t.remaining_seconds < 10.0
    assert t.elapsed_seconds > 0.0


def test_expires_after_duration():
    t = CountdownTimer(duration_seconds=1)
    t.start()
    # Wait slightly longer than duration
    time.sleep(1.2)
    assert t.is_expired
    assert t.remaining_seconds == 0.0


def test_remaining_never_negative():
    t = CountdownTimer(duration_seconds=1)
    t.start()
    time.sleep(1.5)
    assert t.remaining_seconds == 0.0  # clamped, not negative


def test_uses_perf_counter(monkeypatch):
    calls = []
    base = time.perf_counter()

    def mock_perf():
        calls.append(1)
        return base + len(calls) * 5.0  # each call advances 5s

    monkeypatch.setattr(time, "perf_counter", mock_perf)
    t = CountdownTimer(900)
    t._start = base  # manually set start to avoid thread
    _ = t.remaining_seconds
    assert len(calls) > 0, "perf_counter must be called for remaining_seconds"
