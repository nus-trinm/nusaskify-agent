"""What a user gets when the model gives no usable answer: the passages that match the request."""
from src.rag import retrieval

NOTHING_FOUND = 'No matching passage was found in your documents.'


def search_results(tenant_id, message, document_ids):
    """Search with the user's own (masked) words. Runs locally and needs no model."""
    if not document_ids:
        return []
    return retrieval.relevant_only(retrieval.retrieve(tenant_id, retrieval.SearchQuery(message, document_ids)))
