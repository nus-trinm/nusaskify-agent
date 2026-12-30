"""End a call to another system after a fixed time, whatever that system does.

An HTTP timeout only limits the silence between two pieces of data, so a provider that
keeps sending blank lines could hold a request for much longer.
"""
import threading
from concurrent.futures import Future, wait


class TimeLimitExceeded(Exception):
    """The call may still be running, so its effect is unknown."""


def call_with_time_limit(function, seconds):
    """Run the function in a helper thread and stop waiting when the time is over."""
    future = Future()

    def work():
        try:
            future.set_result(function())
        except BaseException as exc:
            future.set_exception(exc)

    # A daemon thread cannot block the shutdown of the server.
    threading.Thread(target=work, daemon=True).start()
    if not wait([future], timeout=seconds).done:
        raise TimeLimitExceeded
    return future.result()
