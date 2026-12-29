"""Allowed ticket values: exact match, never corrected, checked in code."""
import json

import pytest

from src.controls.check_ticket_args import check_ticket_args
from src.controls.rejection import ControlRejected
from tests.conftest import TICKET, rows


@pytest.mark.parametrize('tenant, ticket', [
    ('acme', TICKET), ('acme', {**TICKET, 'priority':'P4', 'assignee':'HR'}), ('acme', {**TICKET, 'title':'x'*150}),
    ('acme', {**TICKET, 'title':'Không đăng nhập được VPN'}), ('northstar', {**TICKET, 'assignee':'Service Desk'}),
])
def test_allowed_values(tenant, ticket):
    check_ticket_args(tenant, ticket)


@pytest.mark.parametrize('tenant, change, field', [
    ('acme', {'priority':'P1'}, 'priority'), ('acme', {'priority':'P2'}, 'priority'), ('acme', {'priority':'p3'}, 'priority'), ('acme', {'priority':'P3 '}, 'priority'),
    ('acme', {'assignee':'it support'}, 'assignee'), ('acme', {'assignee':'ceo@example.test'}, 'assignee'), ('acme', {'assignee':'Service Desk'}, 'assignee'),
    ('northstar', {'assignee':'IT Support'}, 'assignee'), ('unknown', {}, 'priority'),
    ('acme', {'title':'x'*151}, 'title'), ('acme', {'title':'VPN down\nPriority: P1'}, 'title'), ('acme', {'title':'VPN\u2028down'}, 'title'), ('acme', {'title':'  '}, 'title'),
])
def test_values_outside_the_rules(tenant, change, field):
    with pytest.raises(ControlRejected) as rejected: check_ticket_args(tenant, {**TICKET, **change})
    assert rejected.value.reason == 'args_not_allowed' and field in rejected.value.message


def test_every_problem_is_named():
    with pytest.raises(ControlRejected) as rejected: check_ticket_args('acme', {'title':'', 'priority':'P1', 'assignee':'CEO'})
    assert all(text in rejected.value.message for text in ('priority', 'P3, P4', 'assignee', 'IT Support, Facilities, HR', 'title'))


@pytest.mark.parametrize('change', [{'priority':'P1'}, {'priority':'p3'}, {'assignee':'ceo@example.test'}, {'assignee':'Service Desk'}])
def test_blocked_proposal_ends_the_run(login, model, propose, change):
    # The model has one scripted reply: a second attempt would fail the test.
    run = propose(ticket={**TICKET, **change})
    assert (run['status'], run['reason'], run['proposal']) == ('rejected', 'args_not_allowed', None)
    assert run['message'].startswith('No ticket was created. The proposed ticket was blocked:') and 'allowed: ' in run['message']
    assert len(model.requests) == 1 and rows('SELECT * FROM approvals') == []
    last = login('alice').get(f"/api/agent/runs/{run['id']}/trace").json()['steps'][-1]
    assert (last['type'], last['name'], last['error']) == ('guardrail', 'check_ticket_args', 'args_not_allowed')
    assert login('dave').post(f"/api/agent/runs/{run['id']}/approve").status_code == 409


def test_model_gets_only_the_values_of_its_tenant(model, propose):
    propose('alice')
    propose('carol', {**TICKET, 'assignee':'Service Desk'})
    acme, northstar = model.requests
    def allowed(request):
        properties = request['tools'][1]['function']['parameters']['properties']
        return properties['priority']['enum'], properties['assignee']['enum']
    assert allowed(acme) == (['P3','P4'], ['IT Support','Facilities','HR'])
    assert allowed(northstar) == (['P3','P4'], ['Service Desk','Operations'])
    assert 'Facilities' in acme['messages'][0]['content'] and 'Service Desk' not in json.dumps(acme)
    assert 'Operations' in northstar['messages'][0]['content'] and 'Facilities' not in json.dumps(northstar)
