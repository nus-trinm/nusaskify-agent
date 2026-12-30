"""Repeat a call that failed before the other system could start working on it."""
import random
import time

from src import config

clock = time.monotonic
sleep = time.sleep


def call_with_retry(attempt, can_retry, deadline=None):
    """Call `attempt` up to 1 + MAX_RETRIES times, with growing pauses.

    `can_retry` decides per error. No pause may end after `deadline`.
    """
    number = 0
    while True:
        try:
            return attempt()
        except Exception as exc:
            # The variation keeps many clients from returning at the same moment.
            pause = config.RETRY_BACKOFF_S * 2 ** number * random.uniform(0.75, 1.25)
            if number >= config.MAX_RETRIES or not can_retry(exc) or (deadline is not None and clock() + pause >= deadline):
                raise
        sleep(pause)
        number += 1
