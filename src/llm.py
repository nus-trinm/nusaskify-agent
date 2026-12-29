"""Client for the OpenAI-compatible chat API."""
import json
import math
import os
from dataclasses import dataclass

import httpx
from fastapi import HTTPException

from src import config
from src.controls.mask_sensitive import mask_known_formats
from src.tracing import runs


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


def complete(messages, *, tools=None, json_mode=False, max_tokens=None, timeout=180) -> ModelReply:
    """Send one chat request and record it as a model step of the active run."""
    payload = {'model': config.LLM_MODEL, 'stream': False, 'messages': [_mask_message(m) for m in messages]}
    if json_mode:
        payload['response_format'] = {'type': 'json_object'}
    if tools:
        payload['tools'] = tools
    if max_tokens is not None:
        payload['max_tokens'] = max_tokens
    with runs.step('model', config.LLM_MODEL) as step:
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
        response = httpx.post(f'{config.LLM_BASE_URL}/chat/completions',
                              headers={'Authorization': f'Bearer {api_key}'}, json=payload, timeout=timeout)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        raise LLMError(502, f'LLM API returned HTTP {status}', f'http_{status}') from exc
    except httpx.TimeoutException as exc:
        raise LLMError(502, 'LLM API is unavailable or returned an invalid response', 'timeout') from exc
    except httpx.RequestError as exc:
        raise LLMError(502, 'LLM API is unavailable or returned an invalid response', 'network_error') from exc
    except ValueError as exc:
        raise _invalid_response() from exc


def _invalid_response():
    return LLMError(502, 'LLM API is unavailable or returned an invalid response', 'invalid_response')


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
        raise _invalid_response() from exc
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
