"""Frozen local challenge for recommendation frames. Run with the normal Assistant."""
import json
import os
from pathlib import Path

import pytest

from cael_unified import request_reading
from test_reply_completion import chat, converse

CASES = [
    ('table', ['Option | Price | Seats\nRook | 48 USD | 14\nHeron | 35 USD | 8\nMaximum 50 USD; at least 10 seats. Which one would you go for, and why?'], ('Rook','14','10')),
    ('table-reordered', ['Minimum 10 seats and a maximum of 50 USD.\nSeats | Option | Price\n8 | Heron | 35 USD\n14 | Rook | 48 USD\nWhich one would you go for, and why?'], ('Rook','14','10')),
    ('table-flip', ['Option | Price | Seats\nRook | 51 USD | 14\nHeron | 35 USD | 8\nMaximum 50 USD; at least 10 seats. Which one would you go for, and why?'], ('no option','Rook','51','Heron','8')),
    ('labels', ['west room — capacity: 18, step-free. east room — capacity: 24, stairs only. I need step-free access and at least 15 seats. Which would you go for, and why?'], ('west room','18','step-free')),
    ('followup', ['A | Cost | Ready\nKite | $42 | Thursday\nLynx | $58 | Tuesday\nBudget $50. Deadline Friday. Which fits?',
                  'Change the budget to $60 and the deadline to Wednesday. Which fits now? Give me a reason.'], ('Lynx','Tuesday','Wednesday')),
    ('hypothetical', ['Option | Price\nQuartz | 28 EUR\nFlint | 40 EUR\nCap 35 EUR.',
                      'Maybe the cap could go up to 45 EUR. Which fits the current cap?'], ('Quartz','28','35')),
    ('currency', ['Option | Price\nNimbus | 25 EUR\nCirrus | 29 USD\nCap 30 EUR. Which works, and why?'], ('Nimbus','EUR','25')),
    ('unknown', ['Option | Price | Seats\nMarsh | $34 | 6\nBrook | $40 | ?\nBudget $45 and at least 8 seats. Which works?'], ('capacity for Brook?',)),
    ('conflict', ['Option | Price\nSparrow | $35\nSwift | $56\nBudget $40, budget $65. Which fits?'], ('which','budget','40','65')),
]


@pytest.mark.parametrize('name,turns,required',CASES)
def test_frozen_recommendation_frame(chat,name,turns,required):
    replies=converse(chat,turns)
    last=replies[-1]
    transcript=[]
    for turn,reply in zip(turns,replies):
        transcript.append(dict(role='user',content=turn))
        if turn != turns[-1]:
            transcript.append(dict(role='assistant',content=reply['response']))
    request=request_reading.read(transcript)
    answer=last['response']
    visible=all(token.casefold() in answer.casefold() for token in required)
    chosen=required[0] if name in {'table','table-reordered','labels','followup','hypothetical','currency'} else None
    if chosen:
        visible=visible and answer.casefold().startswith(f"i'd choose {chosen}".casefold()) and '?' not in answer
    stage=('intent' if 'decide' not in {task.action for task in request.tasks} else
           'evidence' if not request.decision else 'pass' if visible else 'solver-or-render')
    if path:=os.environ.get('CAEL_FRAME_TRACE'):
        row=dict(case=name,stage=stage,passed=visible,decision=repr(request.decision),sources=request.choice_sources,
                 replies=[reply['response'] for reply in replies],route=last['route'])
        with Path(path).open('a',encoding='utf8') as target:
            print(json.dumps(row),file=target)
    assert visible,answer
