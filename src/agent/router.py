"""Choose plain RAG or the agent from the user's message, without calling a model.

Only a clear English request to create a ticket starts the agent. Everything else
uses RAG: a missed ticket request costs the user one rephrasing, while a wrong
agent run costs money and gives an approver useless work.
"""
import re

# "open a ticket", "create me a new VPN ticket", but not "open the incident policy".
_CREATE_TICKET = (
    r"(?:open|create|raise|file|log|submit)\s+"
    r"(?:(?:me|us)\s+)?(?:(?:a|an|another|one|the)\s+)?"
    r"(?:(?!about\b|for\b|on\b|of\b|in\b|to\b|from\b|with\b|and\b|or\b)[\w-]+\s+){0,3}?"
    r"(?:ticket|tickets|incident|incidents|support request|support requests)\b"
    r"(?!\s+(?:policy|policies|process|procedure|guide|guideline|document|form|rule|rules|template|history|system|report))"
)
_CLAUSE_START = r"(?:^|[,;:]\s*|\s[-–—]\s*|\b(?:and|then|so|but)\s+)"
# Forms that ask for the action directly.
_DIRECT = re.compile(
    rf"\bplease\s+{_CREATE_TICKET}"
    rf"|{_CLAUSE_START}(?:can|could|would|will)\s+you\s+(?:please\s+)?{_CREATE_TICKET}"
    rf"|^{_CREATE_TICKET}"
)
# Forms that are requests only when the sentence is not a question or a condition.
_INDIRECT = re.compile(
    rf"\bi(?:\s+(?:want|need|would\s+like)|'d\s+like)\s+(?:you\s+)?to\s+{_CREATE_TICKET}"
    rf"|{_CLAUSE_START}{_CREATE_TICKET}"
)
_QUESTION_START = re.compile(r"^(?:how|what|when|where|why|who|which|whether|if|do|does|did|should|must|is|are|am|may|can i|can we|could i)\b")


def choose_route(message):
    """Return 'agent' for a clear request to create a ticket, otherwise 'rag'."""
    text = message.lower().replace('’', "'")
    for sentence in re.split(r'[.!?\n]+', text):
        sentence = ' '.join(sentence.split())
        if _DIRECT.search(sentence):
            return 'agent'
        if _INDIRECT.search(sentence) and not _QUESTION_START.match(sentence):
            return 'agent'
    return 'rag'
