"""Independent authored transfer probes for clause evidence and pending drafts."""
from dataclasses import asdict
from decimal import Decimal

import pytest

from cael_unified import message_tasks as mt, request_reading
from test_reply_completion import chat, converse
from test_request_transfer_rc5 import record, user


@pytest.mark.parametrize('name,turns,options,mandatory,winner', [
    ('amount-first', ['$21 for the Sable kit; $34 for the Haze kit. The purchase must stay within $30. What makes sense here?'],
     ('Sable kit','Haze kit'), {'cost':Decimal(30)}, 'Sable kit'),
    ('ready', ['For the exhibit we can use the Atlas board or the Meridian board. The Atlas board will be finished by Wednesday. '
               'The Meridian board will be finished by Friday. We need the board ready by Thursday. Which one can we use?'],
     ('Atlas board','Meridian board'), {'deadline':'thursday'}, 'Atlas board'),
    ('access-inverted', ['There is a ramp at Dock Hall. The only way into Ridge Hall is up a flight of stairs. '
                         'Everyone must be able to get in without using stairs. What would work for us?'],
     ('Dock Hall','Ridge Hall'), {'step_free':True}, 'Dock Hall'),
    ('constraint-revised', ['Birch costs $20 and arrives Friday. Cedar costs $48 and arrives Tuesday. My budget is $35.',
                            'Change the budget to $50. It has to be ready by Wednesday. What fits the bill?'],
     ('Birch','Cedar'), {'cost':Decimal(50), 'deadline':'wednesday'}, 'Cedar'),
    ('scoped', ['Iris costs $28; Oak costs $50. If the cap were $60, that would be different. '
                'The sign says "Budget $10." We have to keep it below $45. I’m trying to decide which one works.'],
     ('Iris','Oak'), {'cost':Decimal(45), 'cost_exclusive':True}, 'Iris'),
])
def test_clause_record_transfer(chat, name, turns, options, mandatory, winner):
    expected = dict(actions=['decide'], options=sorted(options), limits=mandatory)
    # A hand-built solver record separates feasibility from reading and routing.
    control = mt.DecisionRequest(tuple(mt.DecisionOption(option, **{
        field: good if option == winner else bad
        for field, good, bad in [('cost', Decimal(20), Decimal(80)), ('arrival', 'tuesday', 'saturday'), ('step_free', True, False)]
    }) for option in options), mandatory)
    assert mt.solve_decision(control)[0] == winner
    replies = converse(chat, turns)
    history = [user(turns[0]), dict(role='assistant', content=replies[0]['response']), user(turns[-1])] if len(turns)>1 else [user(turns[0])]
    reader = request_reading.read(history)
    actual = dict(actions=[task.action for task in reader.tasks], options=sorted(o.name for o in reader.decision.options)
                  if reader.decision else [], limits={key: reader.decision.limits.get(key) if reader.decision else None for key in mandatory})
    visible = replies[-1]['response']
    record(name, turns, replies, actual, expected, f"I'd choose {winner} because" in visible and '?' not in visible)


def test_pending_draft_uses_user_history_despite_unrelated_previous_reply(chat):
    turns = ['Nina needs to hear that collection is Friday at 4 pm.', 'Maybe change the day to Thursday.',
             'Keep the day. The new time is 6 pm. Can you put that in a note?']
    history = [user(turns[0]), dict(role='assistant',content='I can help you with that.'),
               user(turns[1]), dict(role='assistant',content='I will wait for confirmation.'), user(turns[2])]
    expected = mt.Message('Nina','collection is Friday at 6 pm',turn=0,schedule=(
        mt.ScheduleFact('day','Friday',0),mt.ScheduleFact('time','6 pm',4)),
        source_body='collection is Friday at 4 pm')
    assert mt.schedule_matches(expected, 'Hi Nina, collection is Friday at 6 pm.')
    actual = mt.read_message(history)
    reply = chat.respond(history,mode='chat',seed=137)
    record('pending-draft', turns,[reply],asdict(actual),asdict(expected),reply['response']=='Hi Nina, collection is Friday at 6 pm.')

def test_rc7_holdout_quoted_draft_is_not_pending(chat):
    history = [user('The exercise says "Tell Mira that pickup is Monday at 9 am."'),
               dict(role='assistant',content='That is an example.'), user('The new time is noon. Write a note.')]
    state = mt.read_message(history)
    reply = chat.respond(history,mode='chat',seed=137)
    assert not state.recipient
    assert 'Hi Mira' not in reply['response']
