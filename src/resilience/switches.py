"""Kill switches and demo flags, read again on every request so that they work without a restart.

A variable set when the server was started wins; otherwise the current content of .env counts.
"""
from dotenv import dotenv_values

from src import config

_ON = {'1', 'true', 'yes', 'on'}


def agent_enabled():
    return _read('AGENT_ENABLED', default=True)


def ticket_creation_enabled():
    return _read('TICKET_CREATION_ENABLED', default=True)


def fake_model_timeout():
    return _read('FAKE_MODEL_TIMEOUT', default=False)


def ticket_system_down():
    return _read('TICKET_SYSTEM_DOWN', default=False)


def _read(name, default):
    if name in config.SWITCHES_AT_START:
        value = config.SWITCHES_AT_START[name]
    else:
        try:
            values = dotenv_values(config.ENV_FILE, interpolate=False)
        except (OSError, UnicodeDecodeError):
            values = {name: 'unreadable'}
        if name not in values:
            return default
        value = values[name]
    value = (value or '').strip().lower()
    # An unclear value is never "on": the agent stays off, and so do the demo flags.
    return value in _ON
