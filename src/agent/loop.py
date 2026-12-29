"""The agent loop: call the model, run its tool, repeat until a proposal or a limit."""
import json
import time
from dataclasses import dataclass, field

from fastapi import HTTPException

from src import config, llm
from src.agent import tools
from src.agent.prompt import SYSTEM_PROMPT
from src.tracing import runs

clock = time.monotonic


@dataclass
class Outcome:
    status: str
    reason: str | None = None
    proposal: dict | None = None
    source_chunk_ids: list[int] = field(default_factory=list)
    # Text written by the model. It is unverified and must never be shown as the result.
    agent_message: str | None = None


def run_agent(message, toolbox) -> Outcome:
    deadline = clock() + config.AGENT_TIMEOUT_S
    messages = [{'role': 'system', 'content': SYSTEM_PROMPT}, {'role': 'user', 'content': message}]
    turns = tokens = 0
    while True:
        # Every limit is checked here, before each model call.
        if turns >= config.AGENT_MAX_TURNS:
            return _limit('max_turns')
        if tokens >= config.AGENT_TOKEN_BUDGET:
            return _limit('token_budget')
        remaining = deadline - clock()
        if remaining <= 0:
            return _limit('timeout')
        try:
            reply = llm.complete(messages, tools=tools.SCHEMAS, timeout=remaining,
                                 max_tokens=config.AGENT_TOKEN_BUDGET - tokens)
        except llm.LLMError as exc:
            # The HTTP timeout is the remaining run time, so hitting it means the run is out of time.
            return _limit('timeout') if exc.code == 'timeout' else Outcome('failed', 'model_error')
        turns += 1
        tokens += reply.input_tokens + reply.output_tokens
        # A slow reply can arrive after the deadline; discard it, including any proposal.
        if clock() >= deadline:
            return _limit('timeout')
        if not reply.tool_calls:
            if not reply.text.strip():
                return Outcome('failed', 'model_error')
            return Outcome('escalated', 'no_proposal', agent_message=reply.text.strip())
        if sum(call.name == 'create_ticket' for call in reply.tool_calls) > 1:
            runs.record('guardrail', 'create_ticket', 'more than one ticket in one reply', error='multiple_tickets')
            return Outcome('escalated', 'multiple_tickets')

        messages.append({'role': 'assistant', 'content': reply.text or None, 'tool_calls': [
            {'id': call.id, 'type': 'function', 'function': {'name': call.name, 'arguments': call.arguments}}
            for call in reply.tool_calls]})
        for call in reply.tool_calls:
            try:
                arguments = tools.parse_arguments(call)
                if call.name == 'create_ticket':
                    if clock() >= deadline:
                        return _limit('timeout')
                    return _propose(arguments, toolbox)
                result = toolbox.search_docs(**arguments)
            except tools.InvalidToolCall as exc:
                result = json.dumps({'error': str(exc)})
            except HTTPException:
                return Outcome('failed', 'search_error')
            messages.append({'role': 'tool', 'tool_call_id': call.id, 'content': result})


def _propose(arguments, toolbox):
    """Stop the run with a proposal. Nothing here creates a ticket."""
    with runs.step('tool', 'create_ticket') as step:
        step.summary, step.chunk_ids = 'ticket proposed, waiting for approval', list(toolbox.source_chunk_ids)
    return Outcome('waiting_approval', proposal=arguments, source_chunk_ids=list(toolbox.source_chunk_ids))


def _limit(reason):
    runs.record('guardrail', 'limit', 'run stopped by a limit', error=reason)
    return Outcome('escalated', reason)
