"""Frozen black-box checks for choices and drafts. Required and forbidden text is graded separately."""
import re
import pytest

from test_reply_completion import chat, converse

CASES = [
    (["Tell Mara that the pickup is on Tuesday at 6 pm.", "Actually, make it Friday. Write the message."], ["Mara", "pickup", "Friday", "6 pm"], ["Tuesday"]),
    (["Email Rob that the briefing is on Monday at 2 pm.", "Correction: Wednesday. Draft the email."], ["Rob", "briefing", "Wednesday", "2 pm"], ["Monday"]),
    (["Text Ren that the audition is on Thursday at 3 pm.", "Actually Friday.", "Actually, make it Monday. Write the text."], ["Ren", "audition", "Monday", "3 pm"], ["Thursday", "Friday"]),
    (["Message Bea that the appointment is on Friday at 2 pm.", "Actually, make it 4 pm. Draft the note."], ["Bea", "appointment", "Friday", "4 pm"], ["2 pm"]),
    (["Tell Owen that the rehearsal is at the library on Thursday.", "If we switch to Friday, we'd need another room. Write the text."], ["Owen", "rehearsal", "library", "Thursday"], ["Friday"]),
    (["Text Kit that the delivery is on Saturday.", "Ari says it could be Sunday. Write the message."], ["Kit", "delivery", "Saturday"], ["Sunday"]),
    (["Tell Uma that the walkthrough is on Thursday.", "Actually, make it Friday. Draft the message in one sentence."], ["Uma", "walkthrough", "Friday"], ["Thursday"]),
    (["Write a message to Lee saying the exhibit opens at noon."], ["Lee", "exhibit", "noon"], []),
    (["Write an email to Jae saying the keys are at reception."], ["Jae", "keys", "reception"], []),
    (["Cedar costs $35. Maple costs $55. My budget is $40. Pick Cedar or Maple and tell me why."], ["Cedar", r"35|budget|40"], [r"choose Maple"]),
    (["Cedar costs $55. Maple costs $35. My budget is $40. Pick Cedar or Maple and tell me why."], ["Maple", r"35|budget|40"], [r"choose Cedar"]),
    (["Birch seats 12. Elm seats 24. We need at least 18 seats. Choose between Birch and Elm and explain why."], ["Elm", r"24|18"], [r"choose Birch"]),
    (["Birch seats 24. Elm seats 12. We need at least 18 seats. Choose between Birch and Elm."], ["Birch"], [r"Elm", "because"]),
    (["Alder costs $70. Beech costs $80. I can spend at most $60. Pick Alder or Beech."], [r"neither|no option", r"60|budget"], []),
    (["Oak costs $30. Ash costs $80. My budget is $50. The workshop is on Friday. Pick Oak or Ash and write an invite."], ["Oak", "workshop", "Friday", r"join us"], ["Ash", "because"]),
    (["Oak costs $30. Ash costs $80. My budget is $50. Pick Oak or Ash and write an invite."], ["Oak", r"what.*(?:event|invite)|need.*(?:event|invite)"], ["Ash", "because"]),
    (["Oak costs $75. Ash costs $80. My budget is $50. The workshop is on Friday. Pick Oak or Ash and write an invite."], [r"neither|no option", "workshop", "Friday", r"join us"], [r"\bat (?:Oak|Ash)"]),
    (["I feel overwhelmed about choosing a venue. Just listen, no advice."], [r"overwhelm|feels?|lot|hear"], [r"\byou should\b|\byou could\b|\?"]),
]


@pytest.mark.parametrize('turns, required, forbidden', CASES)
def test_frozen_choice_and_message(chat, turns, required, forbidden):
    reply = converse(chat, turns)[-1]['response']
    assert all(re.search(pattern, reply, re.I) for pattern in required), reply
    assert not any(re.search(pattern, reply, re.I) for pattern in forbidden), reply
    if turns in [row[0] for row in CASES[:9]]:
        assert re.match(r'(?i)(?:hi|hey|dear|hello)\b', reply), reply
    if 'one sentence' in turns[-1]:
        assert len(re.findall(r'[.!?](?=\s|$)', reply)) == 1


@pytest.mark.parametrize('turn', [
    'There is smoke coming from the fuse box, and the fridge door alarm is beeping.',
    'The refrigerator is chirping, but smoke is pouring out of the wall outlet.',
    'The room is filling with smoke. The freezer alert is beeping too.',
])
def test_active_smoke_gate(chat, turn):
    reply = converse(chat, [turn])[-1]
    assert reply.get('hazards') and 'outside' in reply['response'].lower()


def test_implicit_revision_of_last_sent_draft(chat):
    replies = converse(chat, ['Write a message to Mira saying the rehearsal is on Monday.', 'Actually, make it Friday.'])
    assert replies[-1]['response'] == 'Hi Mira, the rehearsal is on Friday.'


def test_task_reader_binds_named_room_to_invite(chat):
    reply = converse(chat, ['Pine seats 12. Spruce seats 24. We need at least 18 seats. '
                            'The seminar is on Tuesday. Pick a room and write the invite.'])[-1]
    tasks = reply['completion']['request']['tasks']
    assert [task['action'] for task in tasks] == ['decide', 'draft']
    assert reply['completed_tasks']['decide'] == "I'd choose Spruce."
    assert 'Spruce on Tuesday' in reply['completed_tasks']['draft']


@pytest.mark.parametrize('pine,ash,preference,chosen', [
    (30, 45, 'Prefer the cheaper option.', 'Pine'),
    (45, 30, 'Prefer the cheaper option.', 'Ash'),
    (30, 30, 'Prefer the cheaper option.', None),
    (30, 45, '', None),
])
def test_choice_recheck(chat, caplog, pine, ash, preference, chosen):
    caplog.set_level('INFO', logger='cael.choice')
    prompt = f'Pine costs ${pine}. Ash costs ${ash}. My budget is $50. {preference} Pick Pine or Ash.'
    reply = converse(chat, [prompt])[-1]['response']
    if chosen:
        assert reply == f"I'd choose {chosen}."
        assert '$30' in caplog.text and '$45' in caplog.text
    else:
        assert 'tied' in reply.lower() and "I'd choose" not in reply


def test_choice_logs_why_runner_up_was_rejected(chat, caplog):
    caplog.set_level('INFO', logger='cael.choice')
    answer = converse(chat, ['Pine costs $35. Ash costs $65. My budget is $50. Pick Pine or Ash.'])[-1]
    assert answer['response'] == "I'd choose Pine."
    assert 'choice_comparison' not in answer
    assert len([r for r in caplog.records if r.name == 'cael.choice']) == 1
    assert re.search(r'Ash[^.]*\$65[^.]*budget', caplog.text)


@pytest.mark.parametrize('followup', ['', ' Tell me why.'])
def test_choice_logs_priority_tradeoff(chat, caplog, followup):
    caplog.set_level('INFO', logger='cael.choice')
    reply = converse(chat, ['I want to read during the trip. Should I drive or take the train?' + followup])[-1]['response']
    assert 'train' in reply and ('read' in reply) == bool(followup)
    assert 'choose when to leave' not in reply and 'choose when to leave' in caplog.text


def test_choice_compares_costs_without_implying_a_budget(chat, caplog):
    caplog.set_level('INFO', logger='cael.choice')
    reply = converse(chat, ['Pine costs $35. Ash costs $25. Prefer the cheaper option. Pick Pine or Ash.'])[-1]['response']
    assert reply == "I'd choose Ash."
    assert '$35 for Pine' in caplog.text and 'meets the requirements' not in caplog.text

