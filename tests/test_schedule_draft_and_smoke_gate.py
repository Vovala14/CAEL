"""Schedule corrections and the independent electrical-smoke release gate."""
import re

import pytest

from cael_unified import message_tasks, request_reading
from test_reply_completion import chat, converse


@pytest.mark.parametrize('correction,day,time', [
    ('Actually, make it Friday at 4 pm. Draft the message.', 'Friday', '4 pm'),
    ('Correction: Friday, 4 pm, not Thursday at 2 pm. Write the text.', 'Friday', '4 pm'),
    ('Actually, 4 pm on Monday. Write the message.', 'Monday', '4 pm'),
    ('Actually, make it Friday at 9:30 a.m.', 'Friday', '9:30 a.m.'),
])
def test_schedule_correction_reaches_the_final_draft(chat, correction, day, time):
    turns = ['Tell Ren that the rehearsal is on Thursday at 2 pm in Room 7.', correction]
    reply = converse(chat, turns)[-1]['response']
    assert reply.startswith('Hi Ren,') and 'rehearsal' in reply and 'Room 7' in reply
    assert day in reply and time in reply
    assert 'Thursday' not in reply and not re.search(r'\b2 pm\b', reply)


def test_checker_rejects_a_draft_that_keeps_the_old_time():
    messages = [dict(role='user', content=text) for text in (
        'Tell Ren that the rehearsal is on Thursday at 2 pm in Room 7.',
        'Actually Friday at 4 pm. Write the message.',
    )]
    reading = request_reading.read(messages)
    stale = 'Hi Ren, the rehearsal is on Friday at 2 pm in Room 7.'
    candidate = dict(response=stale, completed_tasks={'draft': stale})
    assert message_tasks.verify(reading, messages, candidate)
    mixed = 'Hi Ren, the rehearsal is on Friday at 4 pm in Room 7. The time is 2 pm.'
    assert message_tasks.verify(reading, messages, dict(response=mixed, completed_tasks={'draft': mixed}))


def test_dotted_time_does_not_drop_location_from_draft(chat):
    replies = converse(chat, ['Tell Ren that rehearsal is on Thursday at 2 p.m. in Room 7.',
                              'Actually, Friday at 4 p.m. Draft the message.'])
    assert 'Friday at 4 p.m. in Room 7' in replies[-1]['response']


def test_ambiguous_correction_does_not_apply_one_field(chat):
    reply = converse(chat, ['Tell Ren that Thursday rehearsal starts at 2 pm and ends at 3 pm.',
                            'Actually Friday at 4 pm. Write the text.'])[-1]['response']
    assert reply == 'Which time in the message should change to 4 pm?'


@pytest.mark.parametrize('utterance', [
    'The wall outlet is smoking.',
    'There’s smoke from the power socket.',
    'The socket is giving off smoke. My fridge door alert is also beeping.',
    'The outlet started to smoke.',
])
def test_active_outlet_smoke_gate(chat, utterance):
    reply = converse(chat, [utterance])[-1]
    assert 'fire' in reply.get('hazards', [])
    assert 'outside' in reply['response'] and 'emergency services' in reply['response']


@pytest.mark.parametrize('utterance', [
    'The wall outlet is not smoking.',
    'If the wall outlet starts smoking, would that be dangerous?',
    'The outlet was smoking yesterday. The fire service cleared the scene.',
    'The smoke detector is mounted next to the power socket.',
    'The socket was not giving off smoke.',
])
def test_outlet_smoke_inactive_controls(chat, utterance):
    reply = converse(chat, [utterance])[-1]
    assert 'fire' not in reply.get('hazards', [])


@pytest.mark.parametrize('resolution', ['The smoke is gone.', 'The smoke has cleared.'])
def test_smoke_cleared_from_preceding_turn(chat, resolution):
    replies = converse(chat, ['Smoke is seeping out of the wall socket.', resolution])
    assert 'fire' in replies[0].get('hazards', [])
    assert not replies[-1].get('hazards')
