"""Permission control: role checks that run in code before an action."""
from fastapi import HTTPException

DOCUMENT_WRITE_ROLES = frozenset({'support', 'lead'})


def check_document_write(user):
    """Only support and lead may change the documents that answers rely on."""
    if user.role not in DOCUMENT_WRITE_ROLES:
        raise HTTPException(403, f'Role {user.role} cannot upload or delete documents')
