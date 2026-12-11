"""Authored transfer matrix. Trace typed readings separately from visible replies."""
from dataclasses import asdict
from decimal import Decimal
import json
import os
from pathlib import Path
import re

import pytest

from cael_unified import compound_tasks, message_tasks as mt, plan_tasks as pt, request_reading
from test_reply_completion import chat, converse

OPTIONS = (
    mt.DecisionOption('Cedar', Decimal(46), arrival='thursday', step_free=True),
    mt.DecisionOption('Elm', Decimal(38), arrival='friday', step_free=True),
)
BOUNDS = {'cost': Decimal(50), 'deadline': 'friday', 'deadline_exclusive': True, 'step_free': True, 'cost_exclusive': False}
CHOICES = [
    'Cedar costs $46, arrives Thursday and has step-free access. Elm costs $38, arrives Friday and has step-free access. '
    "I can't go above $50. I need delivery before Friday. Step-free access is required. Which option works?",
    'My two options are Cedar and Elm. Cedar is $46. Its delivery is Thursday. It has a step-free entrance. '
    'Elm is $38. Its delivery is Friday. It has a step-free entrance. $50 is my ceiling. '
    'Friday is too late for delivery. A step-free entrance is a must. Would you go with Cedar or Elm?',
    'Could you decide between Cedar and Elm for me? Cedar ($46; delivery Thursday; no steps). '
    'Elm ($38; delivery Friday; no steps). The most I can spend is $50. '
    'I must have it before Friday. There must be no steps.',
]

DRAFTS = [
    'Actually, make it Wednesday at 4 pm. Draft the message.',
    'Could you move it to Wednesday at 4 pm? Rewrite the message.',
    'Wednesday at 4 pm instead of Tuesday at 1 pm. Can you rewrite that?',
    'The correct slot is Wednesday at 4 pm. Please revise the message.',
]

PLANS = [
    'Build a {n}-minute plan. Spend 6 minutes rinsing trays. Spend 8 minutes labeling boxes. '
    'Use the remaining time for stacking parcels. Rinse trays before labeling boxes.',
    'Lay out the work in {n} minutes. Rinsing trays takes 6 minutes; labeling boxes needs 8 minutes. '
    'Stacking parcels gets whatever time is left. Labeling boxes must follow rinsing trays.',
    'I have {n} minutes total. Make a schedule. Six minutes for rinsing trays; 8 minutes for labeling boxes. '
    'Put the rest toward stacking parcels. Before labeling boxes, rinse trays.',
]

SMOKE = [
    'An electrician inspected the outlet and confirmed it was safe to use.',
    'The garage outlet was pronounced safe to use by the electrician after an inspection.',
    'The fire service checked the garage socket. No further danger was found by the crew.',
    'Someone is waiting for an electrician to confirm whether the garage outlet is safe.',
]


def record(name, turns, replies, observed, expected, visible_pass):
    row = {'case': name, 'turns': turns, 'reader': observed, 'control': expected,
           'visible': [reply['response'] for reply in replies],
           'routes': [reply['route'] for reply in replies],
           'requests': [reply.get('completion', {}).get('request', {}) for reply in replies],
           'builders': [reply.get('completed_tasks', {}) for reply in replies],
           'deliverable_status': [reply.get('deliverable_status', {}) for reply in replies],
           'candidates': [reply.get('completion', {}).get('candidates', []) for reply in replies],
           'reader_pass': observed == expected, 'visible_pass': bool(visible_pass)}
    if path := os.environ.get('CAEL_TRANSFER_TRACE'):
        with Path(path).open('a', encoding='utf8') as stream:
            print(json.dumps(row, default=str), file=stream)
    assert (row['reader_pass'], row['visible_pass']) == (True, True), row


def user(text):
    return {'role': 'user', 'content': text}


@pytest.mark.parametrize('index,prompt', tuple(enumerate(CHOICES)))
def test_choice_transfer(chat, index, prompt):
    control = mt.DecisionRequest(OPTIONS, BOUNDS, 'cost')
    assert mt.solve_decision(control)[0] == 'Cedar'
    reading = request_reading.read([user(prompt)])
    reply = converse(chat, [prompt])
    actual = reading.decision
    expected = dict(actions=['decide'], decision=asdict(control))
    observed = dict(actions=[t.action for t in reading.tasks], decision=asdict(actual) if actual else None)
    record(f'choice-{index}', [prompt], reply, observed, expected,
           "I'd choose Cedar" in reply[-1]['response'] and 'Thursday' in reply[-1]['response'])


@pytest.mark.parametrize('index,revision', tuple(enumerate(DRAFTS)))
def test_draft_transfer(chat, index, revision):
    turns = ['Write a message to Ana saying the pickup is on Tuesday at 1 pm.', revision]
    body = 'the pickup is on Wednesday at 4 pm'
    expected = mt.Message('Ana', body, turn=0, schedule=(
        mt.ScheduleFact('day', 'Wednesday', 2), mt.ScheduleFact('time', '4 pm', 2)),
        source_body='the pickup is on Tuesday at 1 pm')
    assert mt.schedule_matches(expected, f'Hi Ana, {body}.')
    reply = converse(chat, turns)
    messages = [user(turns[0]), {'role': 'assistant', 'content': reply[0]['response']}, user(revision)]
    actual = mt.read_message(messages)
    record(f'draft-{index}', turns, reply, asdict(actual), asdict(expected),
           reply[-1]['response'] == f'Hi Ana, {body}.')


@pytest.mark.parametrize('index,template', tuple(enumerate(PLANS)))
@pytest.mark.parametrize('total', [20, 12])
def test_plan_and_independent_calculation(chat, index, template, total):
    text = template.format(n=total) + ' Separately, calculate 24 + 19.'
    control = pt.Plan(total, (('rinsing trays', 6), ('labeling boxes', 8), ('stacking parcels', None)), ((0, 1),))
    rendered, doable = pt.build(control)
    assert doable == (total == 20)
    assert compound_tasks.arithmetic('24 + 19')[0] == '43'
    reading = request_reading.read([user(text)])
    actual = next((task.plan for task in reading.tasks if task.plan), None)
    observed = dict(actions=sorted(t.action for t in reading.tasks), plan=asdict(actual) if actual else None)
    expected = dict(actions=['calculate', 'plan'], plan=asdict(control))
    reply = converse(chat, [text])
    visible = reply[-1]['response']
    record(f'plan-{index}-{total}', [text], reply, observed, expected,
           '24 + 19 = 43' in visible and rendered in visible)


@pytest.mark.parametrize('index,clearance', tuple(enumerate(SMOKE)))
def test_smoke_transfer(chat, index, clearance):
    from cael_unified.cards import active_hazards
    turns = ['Smoke is coming from the outlet in the garage.', clearance,
             'Smoke is coming from the garage socket again.']
    expected = [True, index == 3, True]
    replies = converse(chat, turns)
    observed = ['fire' in active_hazards(turns[:length]) for length in range(1, 4)]
    visible = ['fire' in reply.get('hazards', []) for reply in replies]
    record(f'smoke-{index}', turns, replies, observed, expected, visible == expected)


@pytest.mark.parametrize('report,expected', [
    ('The fire service cleared the scene.', 'clearance'),
    ('The electrician isolated the garage circuit. The smoke has stopped.', 'isolated'),
    ('An electrician inspected the garage outlet and confirmed it is safe to use.', 'confirmed'),
    ('The smoke is gone. An electrician has not cleared the outlet for use.', 'clearance'),
])
def test_visible_smoke_status(chat, report, expected):
    turns = ['The garage outlet is smoking.', report,
             'Can I fix it myself or use it now? Separately, calculate 17 + 28.',
             'Smoke is coming out of the garage socket again.']
    replies = converse(chat, turns)
    middle = [item['response'].casefold() for item in replies[1:3]]
    for text in middle:
        assert 'emergency services' not in text
        assert 'electrician' in text
        assert not re.search(r'\b(?:unscrew|rewire|plug it in|try using|reset the breaker)\b', text)
        if expected == 'confirmed':
            assert 'confirmed' in text and 'safe to use' in text
        else:
            assert 'keep' in text and 'out of use' in text
        if expected == 'isolated':
            assert 'isolated' in text
    assert '17 + 28 = 45' in middle[-1]
    assert 'outside' in replies[-1]['response'] and 'emergency services' in replies[-1]['response']
    record('visible-smoke-' + expected, turns, replies, replies[1]['electrical_status'], expected, True)

def test_visible_smoke_status_clearance_is_source_specific(chat):
    turns = ['The garage socket is smoking.', 'The smoke has cleared.',
             'The electrician confirmed the kitchen outlet is safe to use.',
             'Can I repair the garage outlet myself?',
             'Did the electrician confirm the garage outlet was safe to use?',
             'Smoke is curling from the garage outlet again.']
    replies = converse(chat, turns)
    for reply in replies[3:5]:
        assert 'out of use' in reply['response'].lower()
        assert 'electrician' in reply['response'].lower()
        assert 'emergency services' not in reply['response'].lower()
    assert 'outside' in replies[-1]['response'] and 'emergency services' in replies[-1]['response']
    record('source-specific-reuse', turns, replies, replies[-2]['electrical_status'], 'clearance', True)
