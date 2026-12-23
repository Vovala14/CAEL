"""Frozen local transfer set for RC7. Inputs are distinct from development fixtures."""
import pytest

from test_reply_completion import chat, converse


@pytest.mark.parametrize('prompt,expected', [
    ('The budget limit is $70. $67 for the North cart. $75 for the South cart. Which is the better choice?', "I'd choose North cart"),
    ('Willow becomes available on Wednesday. The Juniper frame will be completed by Monday. '
     'We must have the frame by Tuesday. Which is eligible?', "I'd choose Juniper frame"),
    ('There is a ramp into Main Library. The only path into East Library is stairs. '
     'I must be able to enter without steps. Which works?', "I'd choose Main Library"),
    ('$49 for the Aster rig. $57 for the Beryl rig. We must stay below $49 for this purchase. '
     'How should we decide which fits?', 'Neither option'),
    ('Cobalt costs $31; Amber costs $48. For an illustration, "budget $8." '
     'Our spending limit is $40. Which fits?', "I'd choose Cobalt"),
])
def test_rc7_holdout_decision(chat, prompt, expected):
    reply = converse(chat, [prompt])[-1]
    assert expected in reply['response'], reply
    assert reply['completion']['request']['action'] == 'decide'
    assert '?' not in reply['response']


def test_rc7_holdout_confirmed_fields(chat):
    replies = converse(chat, ['Omar has to be told that the walkthrough is Thursday at 10 am.',
                              'Maybe Friday instead.', 'The new time is noon. Write a note.'])
    assert replies[-1]['response'] == 'Hi Omar, the walkthrough is Thursday at noon.'


def test_rc7_holdout_current_bounds(chat):
    replies = converse(chat, ['The limit is $44. Reed costs $60. Spruce costs $42. Which fits?',
                              'Set the budget to $62. Reed is ready Monday. Spruce is ready Friday. '
                              'It needs to be ready by Wednesday. Which fits?'])
    assert "I'd choose Spruce" in replies[0]['response']
    assert "I'd choose Reed" in replies[-1]['response']
