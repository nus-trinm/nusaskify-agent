"""Settings read from environment variables and the .env file."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / '.env')


def _optional_float(name):
    value = os.getenv(name, '').strip()
    return float(value) if value else None


DB_PATH = os.getenv('DATABASE_PATH', str(ROOT / 'data.db'))
EMBED_MODEL = os.getenv('LOCAL_EMBED_MODEL', 'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2')
LLM_MODEL = os.getenv('LLM_MODEL', 'qwen-3.7-flash')
LLM_BASE_URL = os.getenv('LLM_BASE_URL', '').rstrip('/')
RETRIEVAL_MIN_SCORE = float(os.getenv('RETRIEVAL_MIN_SCORE', '0.30'))
CHUNK_THRESHOLD = float(os.getenv('CHUNK_THRESHOLD', '0.55'))
MAX_CHARS = 1200
LLM_PRICE_INPUT_PER_1M = _optional_float('LLM_PRICE_INPUT_PER_1M')
LLM_PRICE_OUTPUT_PER_1M = _optional_float('LLM_PRICE_OUTPUT_PER_1M')
AGENT_MAX_TURNS = int(os.getenv('AGENT_MAX_TURNS', '5'))
AGENT_TIMEOUT_S = float(os.getenv('AGENT_TIMEOUT_S', '60'))
AGENT_TOKEN_BUDGET = int(os.getenv('AGENT_TOKEN_BUDGET', '8000'))
SESSION_TTL_HOURS = float(os.getenv('SESSION_TTL_HOURS', '8'))
SESSION_COOKIE_SECURE = os.getenv('SESSION_COOKIE_SECURE', 'false').strip().lower() in ('1', 'true', 'yes')
