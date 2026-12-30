"""Circuit breaker: stop calling a system that keeps failing, and test it again after a pause.

A breaker rather than a rate limit: the token budget already limits what a run can cost.
What it cannot do is spare users the full timeout, and the provider more load, during an outage.
"""
import logging
import threading
import time

from src import config

log = logging.getLogger(__name__)
clock = time.monotonic

# What a finished call says about the other system.
WORKING, FAILING, UNCLEAR = 'working', 'failing', 'unclear'


class CircuitOpen(Exception):
    """The call was not made."""


class CircuitBreaker:
    """Shared by all requests of this process. Its state is lost on a restart."""

    def __init__(self):
        self._lock = threading.Lock()
        self._failures = 0
        self._opened_at = None
        self._testing = False

    def call(self, function, judge):
        """Run the function unless the breaker is open. `judge` maps an exception to WORKING, FAILING or UNCLEAR."""
        is_test = self._enter()
        verdict = UNCLEAR
        try:
            result = function()
            verdict = WORKING
            return result
        except Exception as exc:
            verdict = judge(exc)
            raise
        finally:
            self._leave(is_test, verdict)

    def _enter(self):
        with self._lock:
            if self._opened_at is None:
                return False
            if self._testing or clock() - self._opened_at < config.BREAKER_COOLDOWN_S:
                raise CircuitOpen
            self._testing = True
            return True

    def _leave(self, is_test, verdict):
        with self._lock:
            if is_test:
                self._testing = False
            elif self._opened_at is not None:
                return  # The call started before the breaker opened; only a test call may close it.
            if verdict == WORKING:
                self._failures, self._opened_at = 0, None
            elif verdict == FAILING:
                self._failures += 1
                if is_test or self._failures >= config.BREAKER_FAILURES:
                    self._opened_at = clock()
                    log.warning('circuit breaker open for %g s after %d failed calls', config.BREAKER_COOLDOWN_S, self._failures)
