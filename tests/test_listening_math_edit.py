"""Regression checks for request modes and genuine missing input."""
import re

import pytest

from cael_unified import answer_guard
from test_reply_completion import chat, converse


def test_keep_previous_grounded_listening_reply(chat):
    reply = converse(chat, ['I lost the theatre contract. Just listen.'])[-1]
    assert reply['response'] == ("That sounds like a lot to carry: you lost the theatre contract. "
                                 "I'm here and I'm listening, with no advice unless you ask for it.")


@pytest.mark.parametrize('turns', [
    ['My bike chain slipped during the ride home.', 'No advice.'],
    ['Just listen: my bike chain slipped during the ride home.'],
    ['My bike chain slipped during the ride home, no advice please.'],
    ['Just listen.', 'My bike chain slipped during the ride home.'],
    ['My bike chain slipped during the ride home and I just want you to listen.'],
])
def test_listening_reflects_event_without_question_or_fix(chat, turns):
    reply = converse(chat, turns)[-1]
    assert reply['route'] == 'chat/listening-held'
    assert 'bike chain slipped' in reply['response'].lower()
    assert not re.search(r"\?|\byou should\b|\byou could\b|\bcheck\b|\blube\b", reply['response'], re.I)


@pytest.mark.parametrize('prefix,expression,number', [
    ('How about ', '43 times 342', '14706'),
    ('And what about ', '21 × 19', '399'),
    ('What about ', '45 divided by 9', '5'),
])
def test_complete_math_followup_uses_the_standalone_solver(chat, prefix, expression, number):
    direct = converse(chat, [expression])[-1]
    followup = converse(chat, ['What is 12 times 3?', prefix + expression + '?'])[-1]
    assert followup['route'] == direct['route']
    assert followup['response'] == direct['response']
    assert re.search(rf'\b{number}\b', followup['response'].replace(',', ''))


@pytest.mark.parametrize('turn', ['Could you make this message shorter?', 'Shorten this:', 'Please condense my email.'])
def test_missing_edit_asks_for_the_message(chat, turn):
    reply = converse(chat, [turn])[-1]
    assert reply['response'] == 'Paste the message you want shortened.'


def test_pasted_edit_reaches_existing_rewriter(chat):
    replies = converse(chat, ['Could you make this message shorter?',
                              'I would like to let you know that the office opens at noon.'])
    assert replies[-1]['route'] == 'chat/task-rewrite-short'
    assert '> The office opens at noon.' in replies[-1]['response']


def test_prior_labeled_message_is_not_missing(chat):
    replies = converse(chat, ['My draft: I would like to let you know that the office opens at noon.', 'Make it shorter.'])
    assert '> The office opens at noon.' in replies[-1]['response']


def test_number_only_complete_followup_after_listening(chat):
    replies = converse(chat, ['Just listen. I lost the theatre contract.',
                              'Answer only with the number.\nHow about 43 times 342?'])
    assert replies[-1]['response'] == '14706'


def test_present_edit_that_cannot_be_shortened_does_not_request_text(chat):
    reply = converse(chat, ['Shorten this: Bring the keys.'])[-1]
    assert 'could not find anything to change' in reply['response']
    assert 'Paste' not in reply['response']


@pytest.mark.parametrize('guard', [answer_guard.refuse, answer_guard.decline])
def test_guard_does_not_ask_for_restatement_when_unable_to_answer(guard):
    messages = [{'role': 'user', 'content': 'Seal follows paint. Could paint be first?'}]
    reply = guard(messages, {'route': 'chat/advice'}, 'unverified candidate')
    assert 'reliably' in reply['response'] and 'restate' not in reply['response']


def test_active_smoke_takes_priority_over_listening(chat):
    reply = converse(chat, ['There is smoke pouring out of the wall outlet. Just listen.'])[-1]
    assert reply.get('hazards') and 'outside' in reply['response'].lower()
