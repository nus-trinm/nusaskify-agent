"""Masking control: card numbers, passwords and keys never reach the model, the logs or the database.

`mask_user_text` runs in every endpoint that takes text from a user. `mask_known_formats`
runs again on everything sent to the model and written to the audit log. It only replaces
digits and key characters, so JSON inside a text stays valid.

Known limits: numbers written as words, passwords without a label and passwords with spaces.
"""
import re
from collections import Counter
from typing import NamedTuple

CARD, PASSWORD, CODE, KEY = 'card number', 'password', 'security code', 'key'


class Masked(NamedTuple):
    text: str
    found: Counter  # kind -> how often it was removed; never the value

    def summary(self):
        return 'masked: ' + ', '.join(f'{count} {kind}' for kind, count in self.found.items())


def _placeholder(kind):
    return f'[{kind} removed]'


_GAP = r'[\s._/\-\u00b7\u2010-\u2015\u200b-\u200d\u2060]{1,3}'
# Masked without checking the check digit: typing errors are still card numbers.
_CARD = re.compile(rf'(?<!\d)(?:\d{{13,}}|\d{{4}}(?:{_GAP}\d{{4}}){{2}}{_GAP}\d{{1,4}}(?:{_GAP}\d{{1,3}})?|\d{{4}}{_GAP}\d{{6}}{_GAP}\d{{4,5}})(?!\d)')
# Digits in any other grouping, masked only if a part of them is a valid card number.
_DIGIT_GROUPS = re.compile(rf'(?<!\d)\d+(?:{_GAP}\d+)+(?!\d)')
_DATE = re.compile(r'(?<!\d)(?:\d{4}([-./])\d{1,2}\1\d{1,2}|\d{1,2}([-./])\d{1,2}\2\d{4})(?!\d)')

_KEY = re.compile(r'''(?x)
    -----BEGIN\ [A-Z ]*PRIVATE\ KEY-----(?:[A-Za-z0-9+/=\s]|\\n)*(?:-----END\ [A-Z ]*PRIVATE\ KEY-----)?
  | (?<![A-Za-z0-9])(?:
        sk-[A-Za-z0-9_-]{16,} | (?:AKIA|ASIA)[0-9A-Z]{16} | AIza[A-Za-z0-9_-]{30,}
      | gh[pousr]_[A-Za-z0-9]{20,} | github_pat_[A-Za-z0-9_]{20,} | xox[abeprs]-[A-Za-z0-9-]{10,}
      | eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}(?:\.[A-Za-z0-9_-]+)?
      | [Bb]earer\s+[A-Za-z0-9._~+/=-]{16,})''')

_REMOVED = '|'.join(re.escape(_placeholder(kind)) for kind in (CARD, PASSWORD, CODE, KEY))
_LABELED = re.compile(rf'''(?xi)
    (?<![A-Za-z])
    (?: (?P<password> password|passwd|passcode|passphrase|pwd|pass(?=\s*[:=])|pw(?=\s*[:=]) )
      | (?P<code> pin(?:\s+(?:code|number))?|security\s+code|cvv2?|cvc2? )
      | (?P<key> (?:api|access|private|secret)[\s_-]*key|(?:(?:access|auth|api)[\s_-]*)?token|secret ) )
    s? (?![A-Za-z]) (?P<label_end>) ["']?
    (?: (?:\s+(?:for|to|of|on|at|in)(?:\s+[\w-]+){{1,4}}?)?   # "password for the portal is ..."
        (?: \s*(?:is|was)?\s*(?:[:=]+>?|->)\s*
          | (?P<verb> \s+(?:(?:is|was|has\s+been)\s+)?(?:(?:re)?set|changed)\s+to\s+
                    | \s+(?:is|was|are|were)(?:\s+(?:now|still|currently|actually|just))*\s+(?P<negated>not\s+)? ) )
      | (?P<adjacent> \s+ ) )
    (?P<value> "[^"\n]+" | “[^”\n]+” | (?:{_REMOVED}|\S)+ )''')
_KINDS = {'password': PASSWORD, 'code': CODE, 'key': KEY}
# Words that follow "password is" in a normal sentence about a password.
_ORDINARY = frozenset('''a about accepted already always an and asked at being blocked broken case-sensitive changed compromised correct
    different due empty enough expired expiring for forgotten from generated gone hidden how in incorrect invalid kept leaked locked
    long lost managed missing needed never new no not old on only optional out outdated recognized rejected required reset safe secure
    sent set shared short shown stolen stored strong temporary that the to too unknown valid very visible weak what when where why
    working wrong'''.split())


def mask_user_text(text) -> Masked:
    """Mask everything recognizable in text that a user typed."""
    found = Counter()
    return Masked(_mask_labeled(_mask_formats(text, found), found), found)


def mask_known_formats(text) -> Masked:
    """Mask only card numbers and well-known key formats, which are unambiguous in any text."""
    found = Counter()
    return Masked(_mask_formats(text, found), found)


def _mask_formats(text, found):
    def remove(kind):
        def replace(match):
            found[kind] += 1
            return _placeholder(kind)
        return replace
    text = _KEY.sub(remove(KEY), text)
    text = _CARD.sub(remove(CARD), text)
    return _DIGIT_GROUPS.sub(lambda match: _mask_groups(match.group(), found), text)


def _mask_groups(run, found):
    """Mask consecutive digit groups that together form a valid card number. Dates are left alone."""
    dates = [match.span() for match in _DATE.finditer(run)]
    groups = [m for m in re.finditer(r'\d+', run) if not any(start <= m.start() < end for start, end in dates)]
    result, done, i = [], 0, 0
    while i < len(groups):
        digits = ''
        for j in range(i, len(groups)):
            digits += groups[j].group()
            if len(digits) > 19:
                break
            if len(digits) >= 13 and _is_card(digits):
                found[CARD] += 1
                result += [run[done:groups[i].start()], _placeholder(CARD)]
                done, i = groups[j].end(), j
                break
        i += 1
    return ''.join(result) + run[done:]


def _is_card(digits):
    """Check the first digit and the Luhn check digit."""
    values = [int(d) for d in digits]
    total = sum(values[-1::-2]) + sum(sum(divmod(2 * d, 10)) for d in values[-2::-2])
    return 2 <= values[0] <= 6 and total % 10 == 0


def _mask_labeled(text, found):
    result, done, position = [], 0, 0
    while match := _LABELED.search(text, position):
        if not _is_secret(match):
            # Continue right after the label: the skipped words may contain another one.
            position = match.end('label_end')
            continue
        kind = next(kind for group, kind in _KINDS.items() if match[group])
        found[kind] += 1
        result += [text[done:match.start('value')], _placeholder(kind)]
        done = position = match.end()
    return ''.join(result) + text[done:]


def _is_secret(match):
    value = match['value']
    if re.fullmatch(rf'(?:{_REMOVED})[.,;:!?]*', value):
        return False
    word = value.strip('.,;:!?"\'“”()').lower()
    if match['adjacent']:
        # Without "is" or ":" only a value with digits counts: "password Hunter2", "PIN 1234".
        return bool(re.fullmatch(r'\d{3,}', word) if match['code'] else len(word) >= 4 and re.search(r'\d', word))
    if match['verb']:
        return word not in _ORDINARY and not (match['negated'] and re.fullmatch('[a-z]*', word))
    return True
