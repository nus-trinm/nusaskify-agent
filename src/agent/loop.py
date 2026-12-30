"""The agent loop: call the model, run its tool, repeat until a proposal or a limit."""
import json
import time
from dataclasses import dataclass, field

from fastapi import HTTPException

from src import config, llm
from src.agent import tools
from src.agent.prompt import system_prompt
from src.controls.check_ticket_args import check_ticket_args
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
    """Run until a proposal, a text reply or a limit. Raises ControlRejected if a proposal is not allowed."""
    deadline = clock() + config.AGENT_TIMEOUT_S
    messages = [{'role': 'system', 'content': system_prompt(toolbox.tenant_id)}, {'role': 'user', 'content': message}]
    schemas = tools.schemas(toolbox.tenant_id)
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
            reply = llm.complete(messages, tools=schemas, timeout=remaining,
                                 max_tokens=config.AGENT_TOKEN_BUDGET - tokens)
        except llm.LLMError as exc:
            # A slow model ends the run by itself; the run is out of time only if its own limit has passed.
            return _limit('timeout') if exc.code == 'timeout' and clock() >= deadline else Outcome('escalated', 'model_error')
        turns += 1
        tokens += reply.input_tokens + reply.output_tokens
        # A slow reply can arrive after the deadline; discard it, including any proposal.
        if clock() >= deadline:
            return _limit('timeout')
        if not reply.tool_calls:
            if not reply.text.strip():
                return Outcome('escalated', 'model_error')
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
    """Check the values and stop the run with a proposal. Nothing here creates a ticket.

    A blocked proposal ends the run: with another attempt the model could change
    P1 to P3 on its own, and neither the user nor the approver would know.
    """
    check_ticket_args(toolbox.tenant_id, arguments)
    with runs.step('tool', 'create_ticket') as step:
        step.summary, step.chunk_ids = 'ticket proposed, waiting for approval', list(toolbox.source_chunk_ids)
    return Outcome('waiting_approval', proposal=arguments, source_chunk_ids=list(toolbox.source_chunk_ids))


def _limit(reason):
    runs.record('guardrail', 'limit', 'run stopped by a limit', error=reason)
    return Outcome('escalated', reason)
