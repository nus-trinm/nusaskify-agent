"""What the user is told about a run. Written by code from the status, never by the model."""
_NO_TICKET = 'No ticket was created.'
_MESSAGES = {
    ('running', None): 'The run is still in progress.',
    ('completed', None): 'Answered from your documents.',
    ('completed', 'not_enough_information'): 'Your documents do not contain enough information to answer.',
    ('waiting_approval', None): f'A ticket is proposed and waiting for approval. {_NO_TICKET[:-1]} yet.',
    ('escalated', 'no_proposal'): f'{_NO_TICKET} The agent did not propose one. '
                                  'Each request is handled on its own, so send the complete request again with any missing details.',
    ('escalated', 'multiple_tickets'): f'{_NO_TICKET} The agent proposed several tickets at once; ask for one at a time.',
    ('escalated', 'max_turns'): f'{_NO_TICKET} The run reached its limit of model turns.',
    ('escalated', 'timeout'): f'{_NO_TICKET} The run reached its time limit.',
    ('escalated', 'token_budget'): f'{_NO_TICKET} The run used up its token budget.',
    ('escalated', 'ticket_error'): 'The ticket is not confirmed: the ticket system failed or returned no ticket ID. '
                                   'A lead can approve again; this never creates a second ticket.',
    ('escalated', 'model_error'): 'The language model is unavailable or gave no usable answer.',
    ('rejected', 'rejected_by_approver'): f'{_NO_TICKET} The proposal was rejected.',
    ('failed', 'model_error'): 'The language model is unavailable or returned an unusable reply.',
    ('failed', 'search_error'): 'The document search failed.',
    ('failed', 'interrupted'): 'The server stopped during this run.',
}


SEARCH_RESULT_REASONS = ('model_error', 'timeout')


def status_message(route, status, reason, ticket_id=None, blocked=None, has_passages=False):
    """`blocked` is the explanation of the control that rejected the run."""
    if route == 'agent' and status == 'completed':
        return f'Ticket {ticket_id} was created.'
    if status == 'rejected' and blocked and reason != 'rejected_by_approver':
        return f'{_NO_TICKET} {blocked}'
    text = _MESSAGES.get((status, reason), 'The run did not finish.')
    if route == 'agent' and (status == 'failed' or reason == 'model_error'):
        text = f'{text} {_NO_TICKET}'
    if status == 'escalated' and reason in SEARCH_RESULT_REASONS and has_passages:
        text = f'{text} The matching passages are search results, not an answer.'
    return text
