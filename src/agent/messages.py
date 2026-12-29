"""What the user is told about a run. Written by code from the status, never by the model."""
_NO_TICKET = 'No ticket was created.'
_MESSAGES = {
    ('running', None): 'The run is still in progress.',
    ('completed', None): 'Answered from your documents.',
    ('completed', 'not_enough_information'): 'Your documents do not contain enough information to answer.',
    ('waiting_approval', None): f'A ticket is proposed and waiting for approval. {_NO_TICKET[:-1]} yet.',
    ('escalated', 'no_proposal'): f'{_NO_TICKET} The agent did not propose one.',
    ('escalated', 'multiple_tickets'): f'{_NO_TICKET} The agent proposed several tickets at once; ask for one at a time.',
    ('escalated', 'max_turns'): f'{_NO_TICKET} The run reached its limit of model turns.',
    ('escalated', 'timeout'): f'{_NO_TICKET} The run reached its time limit.',
    ('escalated', 'token_budget'): f'{_NO_TICKET} The run used up its token budget.',
    ('failed', 'model_error'): 'The language model is unavailable or returned an unusable reply.',
    ('failed', 'search_error'): 'The document search failed.',
    ('failed', 'interrupted'): 'The server stopped during this run.',
}


def status_message(route, status, reason):
    text = _MESSAGES.get((status, reason), 'The run did not finish.')
    return f'{text} {_NO_TICKET}' if status == 'failed' and route == 'agent' else text
