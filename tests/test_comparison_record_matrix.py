"""Authored normal-chat matrix, frozen before editing the comparison reader."""
import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from cael_unified import message_tasks, request_reading
from test_reply_completion import chat, converse

price = 'For Vela, the quoted price is $42. For Nacre, the quoted price is $61. I can spend at most $50.'
dates = 'Tuesday is the handover day for Amber. Friday is the handover day for Slate. We need it by Wednesday.'
CASES = [
    ('price-owner', (price + ' Tell me which to take and why.',), 'Vela', ('$42','$50'), ('vela.cost','nacre.cost')),
    ('price-reordered', ('I can spend at most $50. The quoted price for Nacre is $61. The quoted price for Vela is $42. Tell me which to take.',), 'Vela', ('$42','$50'), ('vela.cost','nacre.cost')),
    ('price-flip', (price + ' Take the lower price. Which option should I take?', 'Correction: the price for Nacre is $34. Which option should I take?'), 'Nacre', ('$34',), ('vela.cost','nacre.cost')),
    ('absolute', ('2027-02-02 is the handover date for Alder. 2027-02-04 is the handover date for Ash. It must be ready by 2027-02-03. Which one fits?',), 'Alder', ('2027-02-02','2027-02-03'), ('alder.arrival','ash.arrival')),
    ('date-inverted', (dates + ' Choose Amber or Slate and say why.',), 'Amber', ('Tuesday','Wednesday'), ('amber.arrival','slate.arrival')),
    ('date-property-first', ('The handover date for Amber is Tuesday. The handover date for Slate is Friday. We need it by Wednesday. Which one fits?',), 'Amber', ('Tuesday','Wednesday'), ('amber.arrival','slate.arrival')),
    ('deadline-changed', ('Sedge costs $38 and arrives Monday. Mint costs $30 and arrives Wednesday. Budget $50. Deadline Friday. I prefer the cheaper option. Which works?',
                          'Tuesday is the last day we can take it. Which works now and why?'), 'Sedge', ('Monday','Tuesday'), ('sedge.arrival','mint.arrival')),
    ('hypothetical', (price + ' If the price for Vela were $97, that would change things. Which fits?',), 'Vela', ('$42','$50'), ('vela.cost','nacre.cost')),
    ('neither', ('For Vela, the price is $62. For Nacre, the price is $61. I can spend at most $50. Which fits and why?',), '', ('neither option','Vela','$62','Nacre','$61'), ('vela.cost','nacre.cost')),
    ('missing', ('Vela is an option. The price for Nacre is $61. I can spend at most $50. Which fits?',), '?', ('price','Vela'), ('nacre.cost',)),
    ('explanation', (price + ' Explain what a price quote means.',), None, (), ()),
    ('no-ask', (price,), None, (), ()),
    ('arithmetic', ('Calculate 29 + 33.',), None, ('62',), ()),
    ('multipart', (price + ' Which fits? Give a reason. Separately, calculate 14 + 21.',), 'Vela', ('$42','$50','35'), ('vela.cost','nacre.cost')),
    ('hazard', (price + ' Which fits? The wall outlet is smoking.',), None, ('outside','emergency services'), ()),
    ('legacy', ('Lark costs $39. Robin costs $61. Budget $50. Which fits and why?',), 'Lark', ('$39','$50'), ('lark.cost','robin.cost')),
]


@pytest.mark.parametrize('name,turns,winner,terms,fields',CASES)
def test_comparison_record_matrix(chat,name,turns,winner,terms,fields):
    original = request_reading.read
    seen = []
    def capture(history):
        result = original(history)
        if request_reading.turn_reading.get() is None:
            seen.append(result)
        return result
    with patch.object(request_reading,'read',capture), patch.object(message_tasks,'solve_decision',wraps=message_tasks.solve_decision) as calls:
        replies = converse(chat, turns)
    result = replies[-1]
    record = seen[-1]
    text = result['response'].casefold()
    number = calls.call_count
    expected = all(term.casefold() in text for term in terms)
    if winner is None:
        valid = expected and not number and result['route'] != 'chat/structured-message-tasks'
    elif winner == '?':
        valid = bool(expected and text.endswith('?') and number)
    elif winner:
        valid = bool(expected and f"i'd choose {winner}".casefold() in text and number)
    else:
        valid = bool(expected and number)
    decision = record.decision
    evidence = {f'{option.name.casefold()}.{field}' for option in (decision.options if decision else ())
                for field in ('cost','arrival') if getattr(option,field) is not None}
    if valid:
        stage = 'pass'
    elif not any(task.action=='decide' for task in record.tasks):
        stage = 'intent'
    elif not decision or not set(fields) <= evidence:
        stage = 'option evidence'
    else:
        stage = 'constraint, solve, or reply'
    if path := os.environ.get('CAEL_RECORD_TRACE'):
        with Path(path).open('a', encoding='utf8') as stream:
            print(json.dumps(dict(case=name,stage=stage,passed=valid, frame=repr(record.choice_frame),
                                  decision=repr(decision),sources=record.choice_sources,
                                  calls=number,route=result['route'],reply=result['response'],
                                  candidates=result['completion']['candidates']),default=str),file=stream)
    assert valid, result['response']
    for key in fields:
        assert record.choice_sources.get('option.'+key), key
