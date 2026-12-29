"""Send one request to the configured LLM API and report whether it supports tool calling.

Uses the settings in .env. Prints no URL, key or response body.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import config, llm  # noqa: E402

TOOL = {'type': 'function', 'function': {
    'name': 'search_docs', 'description': 'Search internal policy documents.',
    'parameters': {'type': 'object', 'properties': {'query': {'type': 'string'}}, 'required': ['query']}}}

try:
    reply = llm.complete([{'role': 'system', 'content': 'Use the search_docs tool to look up policies before answering.'},
                          {'role': 'user', 'content': 'How many days of annual leave do I get?'}],
                         tools=[TOOL], max_tokens=300, timeout=60)
except llm.LLMError as exc:
    sys.exit(f'Request failed: {exc.code}')
print(f'Model: {config.LLM_MODEL}')
print(f"Tool calling: {'yes' if any(c.name == 'search_docs' for c in reply.tool_calls) else 'no'}")
print(f"Token usage reported: {'no' if reply.tokens_estimated else 'yes'}")
print(f'Tokens: {reply.input_tokens} input, {reply.output_tokens} output')
