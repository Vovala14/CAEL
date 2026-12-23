"""Fixed normal-chat routing probes, written before runtime changes."""
import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from cael_unified import message_tasks as mt
from test_reply_completion import chat, converse

DATA = 'Oak costs $37. Ash costs $56. Budget $45.'
CASES = [
    ('new-root', (DATA+' I need you to narrow these down to one.' ,),'Oak',('$37','$45')),
    ('new-root-paraphrase', (DATA+' Please narrow the alternatives down to one.' ,),'Oak',('$37','$45')),
    ('reported', (DATA+' They tell the guests which option to take.',),None,()),
    ('quoted', (DATA+' The guide reads "Choose Oak or Ash."',),None,()),
    ('bare-statement', (DATA,),None,()),
    ('explanation', (DATA+' Explain what a spending cap is.',),None,()),
    ('correction', ('Oak costs $37. Ash costs $56. Budget $45. Prefer the cheaper option. Which fits?', 'Correction: Ash costs $32.'),'Ash',('$32',)),
    ('one-fact', ('Oak costs $61. Ash costs $35. Budget $45. I need you to narrow these down to one.',),'Ash',('$35','$45')),
    ('ambiguous', ('Oak costs $37. Ash costs $56. Budget $35 or $60. Which fits?',),'?',('which','budget','35','60')),
    ('missing', ('Oak costs $65. Ash is an option. Budget $45. Which fits?',),'?',('price','Ash')),
    ('neither', ('Oak costs $47. Ash costs $56. Budget $45. Please narrow these down to one.',),'',('neither option','$47','$56')),
    ('arithmetic', ('Calculate 6 times 8.',),None,('48',)),
    ('multipart', (DATA+' Please narrow these down to one. Separately calculate 16 + 23.',),'Oak',('$37','$45','39')),
    ('active', (DATA+' Please narrow these down to one. My wall outlet is smoking.',),None,('outside','emergency services')),
    ('cleared', ('The wall outlet is smoking.', 'The fire crew cleared the scene. The smoke is gone.'),None,('out of use',)),
    ('recurrence', ('The wall outlet is smoking.', 'The fire crew cleared the scene. The smoke is gone.', 'Smoke is coming from the wall outlet again.'),None,('outside','emergency services')),
    ('direct', (DATA+' Which option fits and why?',),'Oak',('$37','$45')),
]


@pytest.mark.parametrize('name,turns,winner,terms',CASES)
def test_choice_speech_chat(chat,name,turns,winner,terms):
    with patch.object(mt,'solve_decision',wraps=mt.solve_decision) as calls:
        replies=converse(chat,turns)
    reply=replies[-1]
    text=reply['response'].casefold()
    request=reply['completion']['request']
    tasks=[task['action'] for task in request['tasks']]
    count=calls.call_count
    valid=all(term.casefold() in text for term in terms)
    if winner is None:
        valid=valid and not count and "i'd choose " not in text
    elif winner=='?':
        valid=valid and text.endswith('?')
    elif winner:
        valid=valid and f"i'd choose {winner}".casefold() in text and count>0
    else:
        valid=valid and count>0
    stage='pass' if valid else ('speech act/task' if (winner is None)==('decide' in tasks) else 'evidence/solve/reply')
    if path:=os.environ.get('CAEL_SPEECH_TRACE'):
        with Path(path).open('a',encoding='utf8') as output:
            print(json.dumps(dict(case=name,passed=valid,stage=stage,request=request,route=reply['route'],
                                  calls=count,reply=reply['response'],candidates=reply['completion']['candidates']),default=str),file=output)
    assert valid,reply['response']


def test_verified_solver_contract():
    from decimal import Decimal
    oak=mt.DecisionOption('Oak',cost=Decimal(37))
    ash=mt.DecisionOption('Ash',cost=Decimal(56))
    win,reason,_=mt.solve_decision(mt.DecisionRequest((oak,ash),{'cost':Decimal(45)}))
    assert win=='Oak' and '$37' in reason and '$45' in reason
    _,missing,_=mt.solve_decision(mt.DecisionRequest((ash,mt.DecisionOption('Pine')),{'cost':Decimal(45)}))
    assert 'Pine: price' in missing
