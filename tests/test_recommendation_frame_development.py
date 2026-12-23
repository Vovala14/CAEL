"""Development prompts for the recommendation frame, separate from frozen probes."""
import pytest
from test_reply_completion import chat, converse


@pytest.mark.parametrize('text,expected', [
    ('Name; gear capacity; cost\nAster: 11 seats, $48\nBeech: 7 seats, $26\nAt least 10 seats. Which should I pick and why?', ('Aster','11','10')),
    ('Option | Cost | Capacity\nChestnut | GBP 43 | 10\nAlder | GBP 37 | 18\n15 seats minimum, GBP 45 budget. Recommend an option and explain why.', ('Alder','18','37 GBP')),
    ('Option | Price | Available\nRowan | USD 52 | Friday\nPine | USD 40 | Wednesday\nBefore Thursday, max USD 55. Which qualifies?', ('Pine','Wednesday','Thursday')),
    ('Option | Price\nJuniper | $61\nBirch | $70\nBudget $55. Which fits? Tell me why.', ('neither option','61','70')),
])
def test_recommendation_frame_development(chat,text,expected):
    result=converse(chat,[text])[-1]
    assert all(piece.casefold() in result['response'].casefold() for piece in expected),result['response']

def test_conflicting_option_fact_requests_confirmation(chat):
    prompt = ('Option | Price | Seats\nTern | 39 USD | 11\nTern | 39 USD | 7\nWren | 40 USD | 6\n'
              'Maximum 45 USD and at least 9 seats. Which qualifies?')
    response = converse(chat,[prompt])[-1]['response']
    assert all(token in response for token in ('Tern','11','7','confirmed capacity?')),response
