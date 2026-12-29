"""Cost of model calls in USD."""
from src import config


def model_cost(input_tokens, output_tokens):
    """Return None when a price is missing, so an unknown cost never looks like a free call."""
    if config.LLM_PRICE_INPUT_PER_1M is None or config.LLM_PRICE_OUTPUT_PER_1M is None:
        return None
    return (input_tokens * config.LLM_PRICE_INPUT_PER_1M + output_tokens * config.LLM_PRICE_OUTPUT_PER_1M) / 1_000_000
