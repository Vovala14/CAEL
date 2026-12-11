"""Authored diagnostic controls with an independent expected record for each chat."""
import json
import os
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

import pytest

from cael_unified import message_tasks as mt, request_reading
from test_reply_completion import chat, converse

O = mt.DecisionOption
D = Decimal
EXAMPLES = [
    ('cost-inversion', 'Maple costs $70. Cedar costs $40. I cannot pay beyond $55. Pick Maple or Cedar and tell me why.',
     (O('Maple',D(70)),O('Cedar',D(40))), {'cost':D(55)}, 'Cedar', ('40','55')),
    ('cost-flip', 'Cedar costs $65. Maple costs $50. I cannot pay beyond $55. Pick Cedar or Maple and justify it.',
     (O('Cedar',D(65)),O('Maple',D(50))), {'cost':D(55)}, 'Maple', ('50','55')),
    ('dated', 'The Forge unit will be ready on 2027-01-12. The Delta unit will be ready on 2027-01-14. '
     'Anything later than 2027-01-12 is too late. Which one works, and why?',
     (O('Forge unit',arrival='2027-01-12'),O('Delta unit',arrival='2027-01-14')),
     {'deadline':'2027-01-12','deadline_exclusive':False}, 'Forge unit', ('2027-01-12',)),
    ('capacity-access', 'Gallery: space for 14, ramp at the entrance. Studio: space for 9, ramp at the entrance. '
     'Ten people need seats and we need step-free access. Which venue works? Explain your choice.',
     (O('Gallery',seats=14,step_free=True),O('Studio',seats=9,step_free=True)),
     {'seats':10,'step_free':True}, 'Gallery', ('14','10','step-free')),
    ('incompatible', 'Pier costs $75 and is wheelchair accessible. Loft costs $35 and has no wheelchair access. '
     'My spending ceiling is $60. Wheelchair access is required. Which option works?',
     (O('Pier',D(75),wheelchair=True),O('Loft',D(35),wheelchair=False)),
     {'cost':D(60),'wheelchair':True}, None, ('neither option','60','wheelchair')),
    ('missing', 'Alder seats 6. Birch is an option. We need at least 8 seats. Which option works?',
     (O('Alder',seats=6),O('Birch')), {'seats':8}, None, ('Birch','capacity')),
    ('reason-assembly', 'Larch costs $38. Moss costs $59. My budget is $45. Pick Larch or Moss and justify it.',
     (O('Larch',D(38)),O('Moss',D(59))), {'cost':D(45)}, 'Larch', ('38','45')),
    ('reason-only', 'Opal costs $33. Jade costs $52. My budget is $40. Pick Opal or Jade. Justify it.',
     (O('Opal',D(33)),O('Jade',D(52))), {'cost':D(40)}, 'Opal', ('33','40')),
    ('qualified', 'Juniper costs $42. Fern costs $60. My budget is $50. If Juniper cost $80, that would be different. '
     'Which would you choose and why?',
     (O('Juniper',D(42)),O('Fern',D(60))), {'cost':D(50)}, 'Juniper', ('42','50')),
]


def reason_ok(text, tokens):
    return all(token.casefold() in text.casefold() for token in tokens)


@pytest.mark.parametrize('name,prompt,options,limits,winner,reason', EXAMPLES)
def test_typed_decision_control(name,prompt,options,limits,winner,reason):
    for ordered in (options, tuple(reversed(options))):
        picked, rationale, alternatives = mt.solve_decision(mt.DecisionRequest(ordered,limits))
        assert picked == winner
        assert reason_ok(rationale,reason), (rationale, alternatives)


@pytest.mark.parametrize('name,prompt,options,limits,winner,reason', EXAMPLES)
def test_decision_pipeline(chat,name,prompt,options,limits,winner,reason):
    messages = [dict(role='user',content=prompt)]
    actual = request_reading.read(messages)
    typed = actual.decision
    reply = converse(chat,[prompt])[-1]
    actions = [task.action for task in actual.tasks]
    expected_options = {item.name.casefold(): asdict(item) for item in options}
    actual_options = {item.name.casefold(): asdict(item) for item in typed.options} if typed else {}
    stage = 'pass'
    status = mt.solve_decision(typed) if typed else None
    if actions != ['decide'] or not typed:
        stage = 'intent'
    elif actual_options != expected_options or any(typed.limits.get(key) != value for key,value in limits.items()):
        stage = 'evidence'
    elif not status or status[0] != winner or not reason_ok(status[1],reason):
        stage = 'solver'
    elif not reason_ok(reply['response'],reason) or (winner and not reply['response'].startswith(f"I'd choose {winner}")):
        stage = 'reply'
    trace = dict(case=name, first_failure=stage, actions=actions, facts=actual.sourced_facts, normalized=asdict(typed) if typed else None,
                 evidence=getattr(actual,'choice_sources',{}), solver=status, route=reply['route'], visible=reply['response'])
    if path := os.environ.get('CAEL_DECISION_TRACE'):
        with Path(path).open('a',encoding='utf8') as report:
            print(json.dumps(trace,default=str),file=report)
    assert stage == 'pass', trace
    for key in limits:
        assert f'limit.{key}' in trace['evidence']
    for option in options:
        for field, value in asdict(option).items():
            if field != 'name' and value is not None:
                assert f'option.{option.name.casefold()}.{field}' in trace['evidence']
    if name == 'missing':
        assert reply['response'] == 'What is the capacity for Birch?'
    for spans in trace['evidence'].values():
        for turn,start,end in spans:
            assert turn == 0 and 0 <= start < end <= len(prompt) and prompt[start:end].strip()

def test_typed_decision_one_fact_flip():
    baseline = O('North', D(29), arrival='friday')
    alternative = O('South', D(45), arrival='tuesday')
    limits = {'deadline':'wednesday'}
    first = mt.solve_decision(mt.DecisionRequest((baseline,alternative),limits,'cost'))
    revised = O('North', D(29), arrival='monday')
    second = mt.solve_decision(mt.DecisionRequest((revised,alternative),limits,'cost'))
    assert first[0] == 'South' and reason_ok(first[1],('Tuesday','Wednesday'))
    assert second[0] == 'North' and reason_ok(second[1],('29',))
    assert reason_ok(' '.join(second[2]),('45','South'))
