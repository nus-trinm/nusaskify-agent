"""Kill switches and demo flags are read again each time and are safe when unclear."""
import pytest

from src import config
from src.resilience import switches


@pytest.fixture
def env_file(tmp_path, monkeypatch):
    file = tmp_path / '.env'
    monkeypatch.setattr(config, 'ENV_FILE', file)
    monkeypatch.setattr(config, 'SWITCHES_AT_START', {})
    return file


def state():
    return switches.agent_enabled(), switches.ticket_creation_enabled(), switches.fake_model_timeout(), switches.ticket_system_down()


def test_defaults_without_a_file_or_entry(env_file):
    assert state() == (True, True, False, False)
    env_file.write_text('LLM_MODEL=x\n')
    assert state() == (True, True, False, False)


def test_change_works_without_a_restart(env_file):
    for value, expected in (('false', False), ('true', True), ('0', False), ('ON', True)):
        env_file.write_text(f'AGENT_ENABLED={value}\n')
        assert switches.agent_enabled() is expected


@pytest.mark.parametrize('value', ['flase', '', '2', 'enabled', '"tru e"'])
def test_unclear_values_are_never_on(env_file, value):
    env_file.write_text(''.join(f'{name}={value}\n' for name in config.SWITCHES))
    assert state() == (False, False, False, False)


def test_unreadable_file_turns_the_agent_off(env_file):
    env_file.write_bytes(b'AGENT_ENABLED=true\xff\n')
    assert state() == (False, False, False, False)


def test_variable_set_at_start_wins(env_file, monkeypatch):
    env_file.write_text('FAKE_MODEL_TIMEOUT=0\nAGENT_ENABLED=true\n')
    monkeypatch.setattr(config, 'SWITCHES_AT_START', {'FAKE_MODEL_TIMEOUT':'1', 'AGENT_ENABLED':'false'})
    assert state() == (False, True, True, False)


def test_every_switch_is_in_the_example_file():
    text = (config.ROOT / '.env.example').read_text()
    assert all(f'\n{name}=' in text for name in config.SWITCHES)
