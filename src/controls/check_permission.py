"""Permission control: role checks that run in code before an action."""
from fastapi import HTTPException

from src.controls.rejection import ControlRejected

DOCUMENT_WRITE_ROLES = frozenset({'support', 'lead'})
TICKET_ROLE = 'support'


def check_document_write(user):
    """Only support and lead may change the documents that answers rely on."""
    if user.role not in DOCUMENT_WRITE_ROLES:
        raise HTTPException(403, f'Role {user.role} cannot upload or delete documents')


def check_ticket_create(user):
    """Only support may request tickets. Runs before the model is called and again at approval."""
    if user.role != TICKET_ROLE:
        raise ControlRejected('check_ticket_create', 'permission_denied',
                              f'Only the {TICKET_ROLE} role can request tickets; {user.username} has the role {user.role}.')
