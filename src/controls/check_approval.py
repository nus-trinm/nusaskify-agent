"""Approver control: who may approve or reject a proposal."""
from fastapi import HTTPException

APPROVER_ROLE = 'lead'


class ApprovalRefused(HTTPException):
    def __init__(self, detail):
        super().__init__(403, detail)


def check_approval(user, run):
    """Only a lead of the same tenant may decide, and never on their own request."""
    if user.role != APPROVER_ROLE or user.tenant_id != run['tenant_id']:
        raise ApprovalRefused(f'Only a {APPROVER_ROLE} of the same tenant can approve or reject a ticket')
    if user.username == run['username']:
        raise ApprovalRefused('You cannot decide on your own request')
