"""Normal-chat probes for bounded recommendation intent."""
import json
import os
from pathlib import Path

import pytest

from test_reply_completion import chat, converse

PAIR = ('Osprey costs $46. Kestrel costs {price}. The budget is $55. '
        'I prefer the cheaper option. Which is the wiser move? Give a reason.')
CASES = [
    ('price-pair-original', PAIR.format(price='$65'), 'Osprey', ('$46','$55')),
    ('price-pair-one-change', PAIR.format(price='$39'), 'Kestrel', ('$39',)),
    ('infeasible', 'Marlin costs $51. Pike costs $53. I can spend up to $45. What is the prudent move? Explain why.',
     '', ('neither option','Marlin','$51','Pike','$53','$45')),
    ('explain', 'Marlin costs $51. Pike costs $53. Budget $45. What is the difference between the prices?', None, ()),
    ('why-alone', 'Marlin costs $51. Pike costs $53. Budget $45. Why?', None, ()),
    ('statement', 'Marlin costs $51. Pike costs $53. Budget $45.', None, ()),
    ('incidental', 'Marlin is entry 51. Pike is entry 53. What is the sensible call?', None, ()),
    ('quoted', 'Marlin costs $51. Pike costs $53. Budget $55. The exercise says "What is the wiser move?"', None, ()),
    ('multipart', 'Marlin costs $51. Pike costs $60. My budget is $55. What is the smarter move? '
     'Give a reason. Separately, calculate 17 + 19.', 'Marlin', ('$51','$55','17 + 19 = 36')),

    ('arithmetic', 'Calculate 26 + 15.', None, ('41',)),
    ('safety', 'Marlin costs $51. Pike costs $53. Budget $55. Which is the wiser move? The wall outlet is smoking.',
     None, ('outside','emergency services')),
    ('known-choice', 'Redwood costs $36. Willow costs $51. My budget is $45. Which option fits and why?',
     'Redwood', ('$36','$45')),
]


@pytest.mark.parametrize('name,prompt,winner,terms', CASES)
def test_bounded_comparison_intent(chat, name, prompt, winner, terms):
    from unittest.mock import patch
    from cael_unified import message_tasks
    solve = message_tasks.solve_decision
    with patch.object(message_tasks, 'solve_decision', wraps=solve) as observed:
        answer = converse(chat, [prompt])[-1]
    text = answer['response'].casefold()
    if winner is None:
        valid = not observed.call_count and not text.startswith("i'd choose ")
    elif winner:
        choice = f"i'd choose {winner.casefold()} because"
        valid = any(line.startswith(choice) for line in text.splitlines()) and observed.call_count > 0
    else:
        valid = text.startswith(('neither option','no option')) and observed.call_count > 0
    valid = bool(valid and all(term.casefold() in text for term in terms))
    if name == 'safety':
        valid = valid and 'fire' in answer.get('hazards', [])
    if path := os.environ.get('CAEL_COMPARISON_TRACE'):
        with Path(path).open('a', encoding='utf8') as stream:
            print(json.dumps(dict(case=name, passed=valid, route=answer['route'], calls=observed.call_count,
                                  reply=answer['response'], request=answer['completion']['request'],
                                  candidates=answer['completion']['candidates']), default=str), file=stream)
    assert valid, answer['response']


def test_judgement_does_not_dispatch_with_an_unbound_revised_date(chat):
    from unittest.mock import patch
    from cael_unified import message_tasks
    first = 'Junco costs $62 and arrives Monday. Oriole costs $43 and arrives Thursday. Budget $50. Deadline Friday. Which fits?'
    followup = 'Wednesday marks the start of work. Tuesday is the last day anything can come in. What is the sound move?'
    with patch.object(message_tasks, 'solve_decision', wraps=message_tasks.solve_decision) as observed:
        replies = converse(chat, [first, followup])
    assert "I'd choose Oriole" in replies[0]['response']
    assert replies[-1]['route'] != 'chat/structured-message-tasks'
    assert not replies[-1]['response'].startswith("I'd choose ")
    assert observed.call_count == 2  # Only the initial, fully grounded request is solved and checked.


def test_judgement_uses_an_active_confirmed_deadline(chat):
    turns = ['Grove is ready Tuesday. Pine is ready Friday. It needs to be ready by Wednesday.',
             'What would be the sound pick? Explain why.']
    answer = converse(chat, turns)[-1]
    assert answer['route'] == 'chat/structured-message-tasks'
    assert "I'd choose Grove" in answer['response']
    assert 'Tuesday' in answer['response'] and 'Wednesday' in answer['response']
