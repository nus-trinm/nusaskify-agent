"""Time limit, retry and circuit breaker, without real waiting."""
import threading
import time

import pytest

from src import config
from src.resilience import breaker as breaker_module
from src.resilience import retry
from src.resilience.breaker import FAILING, UNCLEAR, WORKING, CircuitBreaker, CircuitOpen
from src.resilience.time_limit import TimeLimitExceeded, call_with_time_limit


class NetworkDown(Exception): pass


class Refused(Exception): pass


# --- time limit

def test_time_limit_returns_results_and_errors():
    assert call_with_time_limit(lambda: 'done', 5) == 'done'
    def fail(): raise TimeoutError('from the function itself')
    with pytest.raises(TimeoutError): call_with_time_limit(fail, 5)


def test_time_limit_stops_waiting():
    release, started = threading.Event(), time.monotonic()
    with pytest.raises(TimeLimitExceeded): call_with_time_limit(release.wait, 0.05)
    release.set()
    assert time.monotonic() - started < 2


# --- retry

@pytest.fixture
def waiting(monkeypatch):
    """Record the pauses and move a fake clock instead of waiting."""
    pauses, now = [], [100.0]
    monkeypatch.setattr(config, 'MAX_RETRIES', 3)
    monkeypatch.setattr(config, 'RETRY_BACKOFF_S', 1.0)
    monkeypatch.setattr(retry.random, 'uniform', lambda low, high: 1.0)
    monkeypatch.setattr(retry, 'clock', lambda: now[0])
    monkeypatch.setattr(retry, 'sleep', lambda s: (pauses.append(s), now.__setitem__(0, now[0] + s)))
    return pauses


def failing(times, error=NetworkDown):
    calls = []
    def attempt():
        calls.append(1)
        if len(calls) <= times: raise error
        return 'ok'
    attempt.calls = calls
    return attempt


def is_network(exc): return isinstance(exc, NetworkDown)


def test_retry_until_it_works(waiting):
    attempt = failing(2)
    assert retry.call_with_retry(attempt, is_network) == 'ok' and len(attempt.calls) == 3 and waiting == [1.0, 2.0]


def test_retry_gives_up(waiting):
    attempt = failing(99)
    with pytest.raises(NetworkDown): retry.call_with_retry(attempt, is_network)
    assert len(attempt.calls) == 4 and waiting == [1.0, 2.0, 4.0]


def test_other_errors_are_not_retried(waiting):
    attempt = failing(1, Refused)
    with pytest.raises(Refused): retry.call_with_retry(attempt, is_network)
    assert len(attempt.calls) == 1 and waiting == []


@pytest.mark.parametrize('deadline, attempts', [(100.5, 1), (101.0, 1), (101.5, 2), (103.5, 3)])
def test_no_pause_ends_after_the_deadline(waiting, deadline, attempts):
    attempt = failing(99)
    with pytest.raises(NetworkDown): retry.call_with_retry(attempt, is_network, deadline)
    assert len(attempt.calls) == attempts


def test_pauses_vary(waiting, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(config, 'MAX_RETRIES', 1)
    monkeypatch.setattr(config, 'RETRY_BACKOFF_S', 1.0)
    pauses = []
    monkeypatch.setattr(retry, 'sleep', pauses.append)
    for _ in range(20): retry.call_with_retry(failing(1), is_network)
    assert len(set(pauses)) > 1 and all(0.75 <= p <= 1.25 for p in pauses)


# --- circuit breaker

@pytest.fixture
def circuit(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(breaker_module, 'clock', lambda: now[0])
    monkeypatch.setattr(config, 'BREAKER_FAILURES', 3)
    monkeypatch.setattr(config, 'BREAKER_COOLDOWN_S', 30.0)
    breaker = CircuitBreaker()
    breaker.now = now
    def use(verdict):
        """Make one call with the given result. Returns 'open' if the call was not made."""
        def function():
            if verdict != WORKING: raise Refused
            return 'ok'
        try: return breaker.call(function, lambda exc: verdict)
        except CircuitOpen: return 'open'
        except Refused: return 'failed'
    breaker.use = use
    return breaker


def test_opens_after_failures_in_a_row(circuit):
    assert [circuit.use(v) for v in (FAILING, FAILING, WORKING, FAILING, FAILING)] == ['failed', 'failed', 'ok', 'failed', 'failed']
    assert circuit.use(FAILING) == 'failed' and circuit.use(WORKING) == 'open'


def test_unclear_results_do_not_count(circuit):
    assert [circuit.use(v) for v in (FAILING, FAILING, UNCLEAR, UNCLEAR, UNCLEAR)] == ['failed'] * 5
    assert circuit.use(WORKING) == 'ok'


def opened(circuit):
    for _ in range(3): circuit.use(FAILING)
    assert circuit.use(WORKING) == 'open'


def test_test_call_closes_or_reopens(circuit):
    opened(circuit)
    circuit.now[0] = 29.9
    assert circuit.use(WORKING) == 'open'
    circuit.now[0] = 30.0
    assert circuit.use(FAILING) == 'failed' and circuit.use(WORKING) == 'open'
    circuit.now[0] = 59.9
    assert circuit.use(WORKING) == 'open'
    circuit.now[0] = 60.0
    assert circuit.use(WORKING) == 'ok' and [circuit.use(FAILING), circuit.use(WORKING)] == ['failed', 'ok']


def test_unclear_test_call_is_repeated(circuit):
    opened(circuit)
    circuit.now[0] = 30.0
    assert circuit.use(UNCLEAR) == 'failed' and circuit.use(WORKING) == 'ok' and circuit.use(WORKING) == 'ok'


def test_interrupted_test_call_does_not_block_the_breaker(circuit):
    opened(circuit)
    circuit.now[0] = 30.0
    def stopped(): raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt): circuit.call(stopped, lambda exc: FAILING)
    assert circuit.use(WORKING) == 'ok'


def start_slow_call(circuit):
    """Start a call in another thread that succeeds once `release` is set."""
    release, entered = threading.Event(), threading.Event()
    def slow():
        entered.set()
        release.wait(5)
        return 'ok'
    thread = threading.Thread(target=lambda: circuit.call(slow, lambda exc: FAILING))
    thread.start()
    assert entered.wait(5)
    return release, thread


def test_only_one_test_call_at_a_time(circuit):
    opened(circuit)
    circuit.now[0] = 30.0
    release, thread = start_slow_call(circuit)
    assert [circuit.use(WORKING) for _ in range(5)] == ['open'] * 5
    release.set()
    thread.join()
    assert circuit.use(WORKING) == 'ok'


def test_late_result_does_not_close_an_open_breaker(circuit):
    """A call that started before the breaker opened says nothing about the provider now."""
    release, thread = start_slow_call(circuit)
    opened(circuit)
    release.set()
    thread.join()
    assert circuit.use(WORKING) == 'open'
