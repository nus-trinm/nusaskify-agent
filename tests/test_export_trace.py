"""The exported trace holds what the user may see, and nothing of the request text."""
import json

import pytest

from scripts import export_trace


def test_export_of_an_approved_run(login, propose):
    run, dave = propose(), login('dave')
    ticket = dave.post(f"/api/agent/runs/{run['id']}/approve").json()['ticket_id']
    result = export_trace.export(dave, run['id'])
    assert result['run']['ticket_id'] == ticket and [s['type'] for s in result['steps']][-2:] == ['approval', 'tool']
    assert [r['event'] for r in result['audit']] == ['proposal_created', 'approved', 'ticket_created'] and result['totals']['input_tokens'] > 0
    # The request of the `propose` fixture.
    assert 'Please open a ticket' not in json.dumps(result)


@pytest.mark.parametrize('username', ['bob', 'carol'])
def test_runs_of_others_cannot_be_exported(login, propose, username):
    with pytest.raises(SystemExit, match='not found'): export_trace.export(login(username), propose()['id'])
