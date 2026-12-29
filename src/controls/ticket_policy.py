"""Ticket values each tenant allows. An unknown tenant allows nothing."""
from dataclasses import dataclass


@dataclass(frozen=True)
class TicketPolicy:
    priorities: tuple[str, ...] = ()
    teams: tuple[str, ...] = ()


_POLICIES = {
    'acme': TicketPolicy(('P3', 'P4'), ('IT Support', 'Facilities', 'HR')),
    'northstar': TicketPolicy(('P3', 'P4'), ('Service Desk', 'Operations')),
}


def policy_for(tenant_id):
    return _POLICIES.get(tenant_id, TicketPolicy())
