"""Client for the OpenAI-compatible chat API."""
import os

import httpx
from fastapi import HTTPException

from src import config


def llm_chat(prompt):
    api_key = os.getenv('LLM_API_KEY', '').strip()
    if not api_key:
        raise HTTPException(503, 'LLM_API_KEY is not configured')
    if not config.LLM_BASE_URL:
        raise HTTPException(503, 'LLM_BASE_URL is not configured')
    try:
        response = httpx.post(
            f'{config.LLM_BASE_URL}/chat/completions',
            headers={'Authorization': f'Bearer {api_key}'},
            json={'model': config.LLM_MODEL, 'stream': False,
                  'response_format': {'type': 'json_object'},
                  'messages': [{'role': 'user', 'content': prompt}]},
            timeout=180,
        )
        response.raise_for_status()
        return response.json()['choices'][0]['message']['content']
    except httpx.HTTPStatusError as exc:
        raise HTTPException(502, f'LLM API returned HTTP {exc.response.status_code}') from exc
    except (httpx.RequestError, ValueError, KeyError, IndexError, TypeError) as exc:
        raise HTTPException(502, 'LLM API is unavailable or returned an invalid response') from exc
