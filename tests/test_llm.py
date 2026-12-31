"""LLM client: tool calls, token usage and errors."""
import json

import httpx
import pytest

from src import config, llm
from tests.conftest import reply, tool_call

MESSAGES = [{'role':'user','content':'hello'}]


@pytest.fixture
def api(monkeypatch):
    """Replace httpx.post with a function that returns or raises the given result."""
    monkeypatch.setenv('LLM_API_KEY', 'test-key')
    monkeypatch.setattr(config, 'LLM_BASE_URL', 'https://example.test/v1')
    seen = {}
    def respond(result):
        def post(url, **kwargs):
            seen.update(url=url, **kwargs)
            if isinstance(result, Exception): raise result
            status, body = result
            content = body if isinstance(body, str) else json.dumps(body)
            return httpx.Response(status, request=httpx.Request('POST', url), text=content)
        monkeypatch.setattr(llm.httpx, 'post', post)
        return seen
    return respond


def test_tool_call_and_usage(api):
    seen = api((200, reply(None, tool_call('search_docs', {'query':'leave'}))))
    result = llm.complete(MESSAGES, tools=[{'type':'function'}], max_tokens=50, timeout=7)
    assert result.tool_calls == (llm.ToolCall('call-1', 'search_docs', '{"query": "leave"}'),)
    assert (result.text, result.input_tokens, result.output_tokens, result.tokens_estimated) == ('', 100, 20, False)
    assert seen['json']['tools'] == [{'type':'function'}] and seen['json']['max_tokens'] == 50 and seen['timeout'].connect == 5 and seen['timeout'].read == pytest.approx(7, abs=0.5)
    assert 'response_format' not in seen['json']


@pytest.mark.parametrize('value,sent', [('', {}), ('none', {'reasoning_effort':'none'})])
def test_reasoning_effort_is_sent_only_if_set(api, monkeypatch, value, sent):
    monkeypatch.setattr(config, 'LLM_REASONING_EFFORT', value)
    seen = api((200, reply('hi')))
    llm.complete(MESSAGES)
    assert seen['json'] == {'model':config.LLM_MODEL, 'stream':False, 'messages':MESSAGES, **sent}


def test_arguments_sent_as_an_object_are_accepted(api):
    api((200, reply(None, {'id':'x','function':{'name':'search_docs','arguments':{'query':'leave'}}})))
    assert json.loads(llm.complete(MESSAGES).tool_calls[0].arguments) == {'query':'leave'}


@pytest.mark.parametrize('usage', [None, {}, {'prompt_tokens':None,'completion_tokens':5}, {'prompt_tokens':-1,'completion_tokens':5}])
def test_missing_usage_is_estimated(api, usage):
    api((200, {'choices':[{'message':{'content':'x'*40}}], 'usage':usage}))
    result = llm.complete(MESSAGES)
    assert result.tokens_estimated and result.output_tokens == 10 and result.input_tokens > 0


@pytest.mark.parametrize('result,code', [
    ((500, 'SECRET prompt text'), 'http_500'),
    ((429, {'error':'SECRET prompt text'}), 'http_429'),
    ((200, 'not json SECRET'), 'invalid_response'),
    ((200, {'choices':[]}), 'invalid_response'),
    ((200, {'choices':[{'message':{'content':None,'tool_calls':[{'id':'1'}]}}]}), 'invalid_response'),
    ((200, ['unexpected']), 'invalid_response'),
    (httpx.ReadTimeout('SECRET'), 'timeout'),
    (httpx.ConnectError('SECRET'), 'network_error'),
    (httpx.ConnectTimeout('SECRET'), 'network_error'),
    (httpx.RemoteProtocolError('SECRET'), 'network_error'),
])
def test_errors_have_a_safe_code(api, result, code):
    api(result)
    with pytest.raises(llm.LLMError) as error:
        llm.complete(MESSAGES)
    assert error.value.code == code and error.value.status_code == 502
    assert 'SECRET' not in error.value.code + error.value.detail


def test_missing_configuration(api, monkeypatch):
    api((200, reply('hi')))
    monkeypatch.setattr(config, 'LLM_BASE_URL', '')
    with pytest.raises(llm.LLMError) as error:
        llm.complete(MESSAGES)
    assert (error.value.status_code, error.value.code) == (503, 'not_configured')
