"""Client for the OpenAI-compatible chat API."""
import json
import logging
import math
import os
import time
from dataclasses import dataclass

import httpx
from fastapi import HTTPException

from src import config
from src.controls.mask_sensitive import mask_known_formats
from src.resilience import switches
from src.resilience.breaker import FAILING, UNCLEAR, WORKING, CircuitBreaker, CircuitOpen
from src.resilience.retry import call_with_retry
from src.resilience.time_limit import TimeLimitExceeded, call_with_time_limit
from src.tracing import runs

log = logging.getLogger(__name__)
breaker = CircuitBreaker()
CONNECT_TIMEOUT_S = 5


class LLMError(HTTPException):
    """A failed model call. `code` is safe to store: it never contains the response body."""

    def __init__(self, status_code, detail, code):
        super().__init__(status_code, detail)
        self.code = code


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class ModelReply:
    text: str
    tool_calls: tuple[ToolCall, ...]
    input_tokens: int
    output_tokens: int
    tokens_estimated: bool


def complete(messages, *, tools=None, json_mode=False, max_tokens=None, timeout=None) -> ModelReply:
    """Send one chat request. Each attempt is a model step of the active run.

    `timeout` is the time the caller has left, including retries. An attempt never takes longer than LLM_TIMEOUT_S.
    """
    payload = {'model': config.LLM_MODEL, 'stream': False, 'messages': [_mask_message(m) for m in messages]}
    if json_mode:
        payload['response_format'] = {'type': 'json_object'}
    if tools:
        payload['tools'] = tools
    if max_tokens is not None:
        payload['max_tokens'] = max_tokens
    if config.LLM_REASONING_EFFORT:
        payload['reasoning_effort'] = config.LLM_REASONING_EFFORT
    deadline = None if timeout is None else time.monotonic() + timeout

    def attempt():
        left = config.LLM_TIMEOUT_S if deadline is None else min(config.LLM_TIMEOUT_S, max(deadline - time.monotonic(), 0))
        return _attempt(payload, left)

    def judge(exc):
        return _judge(exc, had_full_time=timeout is None or timeout >= config.LLM_TIMEOUT_S)

    try:
        return breaker.call(lambda: call_with_retry(attempt, _is_network_error, deadline), judge)
    except CircuitOpen:
        runs.record('guardrail', 'circuit_breaker', 'model not called after repeated failures', error='circuit_open')
        raise _unavailable('circuit_open') from None
    except LLMError as exc:
        log.warning('model call failed: %s', exc.code)
        raise


def _is_network_error(exc):
    return isinstance(exc, LLMError) and exc.code == 'network_error'


def _judge(exc, had_full_time):
    """What a failed call says about the provider, for the circuit breaker."""
    code = getattr(exc, 'code', None)
    if code == 'timeout':
        # A run with two seconds left says nothing about the provider.
        return FAILING if had_full_time else UNCLEAR
    if code in ('network_error', 'http_429') or str(code).startswith('http_5'):
        return FAILING
    # Any other response, such as 403, shows that the provider can be reached.
    return WORKING if code == 'invalid_response' or str(code).startswith('http_') else UNCLEAR


def _attempt(payload, timeout):
    with runs.step('model', config.LLM_MODEL) as step:
        if switches.fake_model_timeout():
            raise _unavailable('timeout')
        reply = _parse(_send(payload, timeout), payload)
        step.input_tokens, step.output_tokens = reply.input_tokens, reply.output_tokens
        step.tokens_estimated = reply.tokens_estimated
        step.summary = f'tool calls requested: {len(reply.tool_calls)}' if reply.tool_calls else 'text reply'
        return reply


def _mask_message(message):
    """Mask card numbers and keys from any source, such as a document or a tool result."""
    masked = dict(message)
    if message.get('content'):
        masked['content'] = mask_known_formats(message['content']).text
    if message.get('tool_calls'):
        masked['tool_calls'] = [{**call, 'function': {**call['function'], 'arguments': mask_known_formats(call['function']['arguments']).text}}
                                for call in message['tool_calls']]
    return masked


def llm_chat(prompt):
    """Return the text of a single JSON-mode request."""
    return complete([{'role': 'user', 'content': prompt}], json_mode=True).text


def _send(payload, timeout):
    api_key = os.getenv('LLM_API_KEY', '').strip()
    if not api_key:
        raise LLMError(503, 'LLM_API_KEY is not configured', 'not_configured')
    if not config.LLM_BASE_URL:
        raise LLMError(503, 'LLM_BASE_URL is not configured', 'not_configured')
    try:
        response = call_with_time_limit(lambda: httpx.post(
            f'{config.LLM_BASE_URL}/chat/completions', headers={'Authorization': f'Bearer {api_key}'}, json=payload,
            timeout=httpx.Timeout(timeout, connect=min(timeout, CONNECT_TIMEOUT_S))), timeout)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        raise LLMError(502, f'LLM API returned HTTP {status}', f'http_{status}') from exc
    except httpx.ConnectTimeout as exc:
        # Nothing was sent yet, so this can be repeated like any other network error.
        raise _unavailable('network_error') from exc
    except (httpx.TimeoutException, TimeLimitExceeded) as exc:
        raise _unavailable('timeout') from exc
    except httpx.RequestError as exc:
        raise _unavailable('network_error') from exc
    except ValueError as exc:
        raise _unavailable('invalid_response') from exc


def _unavailable(code):
    return LLMError(502, 'LLM API is unavailable or returned an invalid response', code)


def _parse(body, payload):
    try:
        message = body['choices'][0]['message']
        text = message.get('content') or ''
        calls = tuple(_tool_call(call) for call in message.get('tool_calls') or [])
        if not isinstance(text, str):
            raise TypeError('content is not text')
        usage = body.get('usage') or {}
        tokens = usage.get('prompt_tokens'), usage.get('completion_tokens')
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise _unavailable('invalid_response') from exc
    if all(type(n) is int and n >= 0 for n in tokens):
        return ModelReply(text, calls, *tokens, tokens_estimated=False)
    sent = json.dumps([payload['messages'], payload.get('tools')], ensure_ascii=False)
    received = text + ''.join(call.name + call.arguments for call in calls)
    return ModelReply(text, calls, _estimate_tokens(sent), _estimate_tokens(received), tokens_estimated=True)


def _tool_call(call):
    name, arguments = call['function']['name'], call['function'].get('arguments') or '{}'
    if not isinstance(name, str):
        raise TypeError('tool name is not text')
    # Some providers return arguments as an object instead of a JSON string.
    return ToolCall(str(call.get('id') or ''), name, arguments if isinstance(arguments, str) else json.dumps(arguments))


def _estimate_tokens(text):
    return math.ceil(len(text) / 4)
