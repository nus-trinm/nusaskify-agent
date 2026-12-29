"""The RAG-versus-agent rule."""
import pytest

from src.agent.router import choose_route

AGENT = [
    'Please open a ticket: the VPN disconnects every hour',
    'Open a ticket for the broken printer',
    'create a new high priority ticket for the login page',
    'Can you raise an incident about the payment errors?',
    'Could you please log a ticket for me?',
    'The VPN is broken. How do I fix it? Please open a ticket.',
    'My laptop does not start, open a ticket',
    'I need to submit a support request for a new monitor',
    "I'd like you to file a ticket about the slow Wi-Fi",
    'I’d like to open a ticket',
    'If possible, please create an IT ticket',
    'The build server is down - raise an incident',
    'CREATE A TICKET\nThe scanner is offline',
    'Check the policy and then open a ticket for a new badge',
]
RAG = [
    'How many days can I work from home?',
    'How do I open a ticket?',
    'How can you open a ticket?',
    'Can I open a ticket for a broken chair?',
    'Can you tell me how to open a ticket?',
    'Who can create tickets?',
    'Should I restart it and open a ticket?',
    'Do I need to open a ticket for a new phone?',
    'If I need to open a ticket, who approves it?',
    'What happens after I submit a support request?',
    'The VPN is broken',
    'Open the incident policy',
    'Please open the document about incident handling',
    'Create a report on ticket volume',
    'Employees must open a ticket within two days.',
    "Don't open a ticket, just tell me the rule",
    'Please do not create a ticket',
    'Bob opened a ticket yesterday',
    'ticket',
    'Abre un ticket para la impresora',
    'Bitte erstelle ein Ticket',
    '   ',
]


@pytest.mark.parametrize('message', AGENT)
def test_clear_ticket_requests_start_the_agent(message):
    assert choose_route(message) == 'agent'


@pytest.mark.parametrize('message', RAG)
def test_everything_else_uses_rag(message):
    assert choose_route(message) == 'rag'


def test_long_input_is_fast():
    import time
    started = time.perf_counter()
    choose_route(('open ' + 'a very ' * 3) * 300 + 'x' * 1000)
    choose_route('i want to ' * 400)
    assert time.perf_counter() - started < 0.5
