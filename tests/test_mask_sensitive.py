"""Which values are masked in user text, and which ordinary texts stay unchanged."""
import json
import time

import pytest

from src.controls.mask_sensitive import mask_known_formats, mask_user_text

# Built from parts so that secret scanners do not report invented keys.
KEYS = ['sk-' + 'a1B2' * 6, 'AKIA' + 'ABCD1234' * 2, 'ghp_' + 'a1B2' * 6, 'eyJ' + 'hbGciOiJI' + '.' + 'eyJzdWIiOiIx' + '.' + 'c2lnbmF0dXJl',
        'Bearer ' + 'a1B2' * 6, '-----BEGIN RSA PRIVATE' + ' KEY-----\nMIIEow\n-----END RSA PRIVATE' + ' KEY-----']


@pytest.mark.parametrize('number', [
    '4111 1111 1111 1111', '4111-1111-1111-1111', '4111111111111111', '4111.1111.1111.1111', '4111  1111  1111  1111', '4111 - 1111 - 1111 - 1111',
    '3782 822463 10005', '378282246310005', '3056 930902 5904', '1234 5678 9012 3456', '6304 0000 0000 0000 017',
    '4111 1111 1111 1111 123', '411111 1111111111', '41111111 11111111', '4 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1', '4111\u200b1111\u200b1111\u200b1111',
    '４１１１ １１１１ １１１１ １１１１', '4111_1111_1111_1111', '4111/1111/1111/1111', '4111\n1111\n1111\n1111', '41111111111111112222'])
@pytest.mark.parametrize('mask', [mask_user_text, mask_known_formats])
def test_card_numbers(mask, number):
    masked = mask(f'My card {number}, was declined twice')
    assert masked.text == 'My card [card number removed], was declined twice' and masked.found == {'card number':1}


def test_card_number_next_to_other_digits():
    for text in ('card4111111111111111x', 'Order 12, card 411111 1111111111 12 26', 'since 2026-12-01 411111 1111111111'):
        masked = mask_user_text(text)
        assert '1111' not in masked.text and masked.found == {'card number':1}, masked.text
    assert '2026-12-01' in masked.text


@pytest.mark.parametrize('key', KEYS)
@pytest.mark.parametrize('mask', [mask_user_text, mask_known_formats])
def test_known_key_formats(mask, key):
    masked = mask(f'I pasted {key} by mistake')
    assert masked.text == 'I pasted [key removed] by mistake' and masked.found == {'key':1}


@pytest.mark.parametrize('text, expected', [
    ('My password is Hunter2! and I cannot log in', 'My password is [password removed] and I cannot log in'),
    ('My password is hunter', 'My password is [password removed]'),
    ('password: Hunter2!', 'password: [password removed]'), ('PASSWORD=Hunter2!', 'PASSWORD=[password removed]'),
    ('DB_PASSWORD=Hunter2!', 'DB_PASSWORD=[password removed]'), ('password is: Hunter2!', 'password is: [password removed]'),
    ('{"password": "Hunter2!"}', '{"password": [password removed]}'), ('My password is "two Hunter2! words"', 'My password is [password removed]'),
    ('The password for the VPN is Hunter2!', 'The password for the VPN is [password removed]'), ('my VPN password for the portal: Hunter2!', 'my VPN password for the portal: [password removed]'),
    ('password was changed to Hunter2!', 'password was changed to [password removed]'), ('password is now Hunter2!', 'password is now [password removed]'),
    ('password is not Hunter2!', 'password is not [password removed]'), ('my password Hunter2! fails', 'my password [password removed] fails'),
    ('pwd: x', 'pwd: [password removed]'), ('pass: Hunter2!', 'pass: [password removed]'), ('passcode is 9911', 'passcode is [password removed]'),
    ('PIN 1234 is blocked', 'PIN [security code removed] is blocked'), ('CVV: 123', 'CVV: [security code removed]'), ('security code is 987', 'security code is [security code removed]'),
    ('my password token: abcdef', 'my password token: [key removed]'), ('Is my password wrong? password: Hunter2!', 'Is my password wrong? password: [password removed]'),
    ('api key: abcdef', 'api key: [key removed]'), ('API_KEY=abcdef', 'API_KEY=[key removed]'), ('the access token is abcdef', 'the access token is [key removed]'),
])
def test_labeled_secrets(text, expected):
    masked = mask_user_text(text)
    assert masked.text == expected and sum(masked.found.values()) == 1


@pytest.mark.parametrize('text', [
    'How often must I change my password?', 'My password is expired', 'My password is not working', 'the password is wrong.', 'My password was reset yesterday',
    'Password reset does not work', 'The password policy requires 12 characters', 'My password for the VPN is not accepted', 'The PIN pad on floor 2 is broken',
    'The token is invalid', 'I passed the exam', 'Please pin the note', 'from 2025-01-01 to 2025-12-31', '2025-01-01 2025-12-31', '01/02/2026 - 28/02/2026',
    'Call +84 912 345 678', 'Call 0912 345 678', 'invoice of 1,250,000.00 USD', 'ticket TCK-1234ABCD', '550e8400-e29b-41d4-a716-446655440000',
    'Please open a ticket: the VPN disconnects every hour', 'Rooms 101 102 103 104', 'since 2026-12-29 10:15:30',
])
def test_ordinary_text_is_unchanged(text):
    masked = mask_user_text(text)
    assert masked.text == text and not masked.found


def test_several_values_in_one_text():
    masked = mask_user_text('Cards 4111 1111 1111 1111 and 5500 0000 0000 0004, password: Hunter2! and password 4111 1111 1111 1111')
    assert masked.text == 'Cards [card number removed] and [card number removed], password: [password removed] and password [card number removed]'
    assert masked.found == {'card number':3, 'password':1} and masked.summary() == 'masked: 3 card number, 1 password'


def test_masking_twice_changes_nothing():
    once = mask_user_text('card 4111 1111 1111 1111, password: Hunter2!').text
    assert mask_user_text(once).text == once


def test_labels_in_documents_are_kept():
    text = 'Password: at least 12 characters. The PIN is changed every 90 days.'
    assert mask_known_formats(text).text == text


@pytest.mark.parametrize('value', ['4111 1111 1111 1111', '411111 1111111111', *KEYS])
def test_json_stays_valid(value):
    masked = mask_known_formats(json.dumps({'a':value, 'b':f'x {value}'}, ensure_ascii=False)).text
    assert set(json.loads(masked)) == {'a','b'} and value not in masked


@pytest.mark.parametrize('text', ['1' * 4000, '1 ' * 2000, '1-' * 2000, 'password ' * 444, 'password for a ' * 266, 'password is ' * 333, 'eyJ' * 1333, ' ' * 4000, 'sk-' * 1333,
                                  'password' + ' ' * 3990, '4111 1111 ' * 400])
def test_worst_case_is_fast(text):
    started = time.perf_counter()
    mask_user_text(text)
    assert time.perf_counter() - started < 0.5
