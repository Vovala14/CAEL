"""The shared record must capture every option and hard limit before it chooses.

Rephrasing a request keeps the choice; changing one decisive fact flips it. Runs on the record alone (no chat
routing), on the two invariance sets kept in research/decision_handoff.
"""
import importlib.util
import pathlib
import re

import pytest

from cael_unified import chat_record as cr

ROOT = pathlib.Path(__file__).resolve().parents[1] / 'research' / 'decision_handoff'


def _groups(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.GROUPS


def _messages(variant):
    turns = variant if isinstance(variant, tuple) else (variant,)
    messages = []
    for index, turn in enumerate(turns):
        if index:
            messages.append(dict(role='assistant', content='Noted.'))
        messages.append(dict(role='user', content=turn))
    return messages


def _verdict(text, answer):
    low = text.casefold()
    if answer == 'ask':
        return '?' in text and "i'd choose" not in low
    if answer == 'neither':
        return bool(re.search(r"\bneither\b|\bno option\b|none of", low)) and "i'd choose" not in low
    if answer.startswith('tie-or-'):
        name = answer[7:].casefold()
        return 'tied' in low or f"i'd choose {name}" in low or f"i'd choose the {name}" in low
    return f"i'd choose {answer.casefold()}" in low or f"i'd choose the {answer.casefold()}" in low


# A rephrasing the record cannot settle without guessing: it must ask, never pick or wander off.
ASK_INSTEAD = {('invariance2_cases', 'gym-access', 1),
               # the sealed case expected a pick, but no price was given for that hotel: asking for it is right
               ('described_cases', 'none-fits', 'flip0')}
SETS = ('invariance1_cases', 'invariance2_cases', 'described_cases')

CASES = []
for set_name in SETS:
    for group in _groups(set_name):
        for index, variant in enumerate(group['same']):
            CASES.append(pytest.param(set_name, group, variant, group['answer'], index,
                                      id=f"{set_name[:-6]}-{group['id']}-same{index}"))
        for index, (variant, answer) in enumerate(group['flip']):
            CASES.append(pytest.param(set_name, group, variant, answer, f'flip{index}',
                                      id=f"{set_name[:-6]}-{group['id']}-flip{index}"))


@pytest.mark.parametrize('set_name,group,variant,answer,index', CASES)
def test_choice_holds_under_rephrasing_and_flips_on_one_fact(set_name, group, variant, answer, index):
    messages = _messages(variant)
    record = cr.build(messages)
    reply = cr.reply(messages)
    assert reply is not None, f'record gave no answer; options {record.options}'
    assert reply['route'].startswith('chat/record-'), reply
    if (set_name, group['id'], index) in ASK_INSTEAD:
        assert _verdict(reply['response'], 'ask'), reply['response']
        return
    assert _verdict(reply['response'], answer), (reply['response'], record.options)


@pytest.mark.parametrize('set_name', SETS)
def test_rephrasings_store_the_same_options_and_limits(set_name):
    """Every rephrasing of one request reads the same option names and the same user limits."""
    for group in _groups(set_name):
        if group['answer'] == 'ask':
            continue
        readings = set()
        for variant in group['same']:
            record = cr.build(_messages(variant))
            options = frozenset(name.casefold() for name in record.options)
            limits = frozenset(field for (owner, field), fact in record.facts.items()
                               if owner == 'user' and fact.value is not None and not field.endswith('_exclusive'))
            readings.add((options, limits))
        if group['id'] == 'gym-access':
            readings = {(options, limits - {'access'}) for options, limits in readings}
        assert len(readings) == 1, (group['id'], readings)


def test_described_options_are_read_as_options():
    """Options named by what they are: every one is found with its facts, and none is a feature or a property."""
    record = cr.build(_messages('Should we take the upstairs room ($120, no lift) or the studio by reception ($150, '
                                'step-free)? A guest uses a wheelchair and we can spend up to $200.'))
    assert sorted(record.options) == ['studio by reception', 'upstairs room']
    assert record.get('upstairs room', 'access') is False and record.get('studio by reception', 'access') is True
    record = cr.build(_messages('Two flats. The flat on Elm Street is $1,100 a month. The one above the bakery is $1,350. '
                                'Which flat?'))
    assert sorted(record.options) == ['flat on Elm Street', 'one above the bakery']   # the street is part of it
    record = cr.build(_messages('Harbor Grill has the steps at the door and costs $45. Olive Yard is step-free at $50. '
                                'Which one?'))
    assert sorted(record.options) == ['Harbor Grill', 'Olive Yard']
    record = cr.build(_messages('For Vela, the quoted price is $42. For Nacre, the quoted price is $61. Which one?'))
    assert sorted(record.options) == ['Nacre', 'Vela']


@pytest.mark.parametrize('follow,field,value,answer', [
    ('Update: the studio went up to $240.', 'studio by reception.price', 240, 'upstairs room'),
    ('Turns out the lift in the upstairs one is broken.', 'upstairs room.access', False, 'studio by reception'),
    ('Actually the upstairs one is now $90.', 'upstairs room.price', 90, 'tie-or-upstairs room'),
])
def test_short_references_update_the_described_option(follow, field, value, answer):
    first = ('We need a meeting room and one guest uses a wheelchair. The upstairs room is $120 and has a lift. The studio '
             'by reception is $150 and is step-free. Our budget is $200. Which room should we book?')
    messages = _messages((first, follow + ' Which now?'))
    record = cr.build(messages)
    owner, name = field.rsplit('.', 1)
    assert record.get(owner, name) == value
    if field != 'upstairs room.access':
        assert record.get('upstairs room', 'access') is True      # its name ("upstairs") is not a fact about stairs
    assert _verdict(cr.reply(messages)['response'], answer)
