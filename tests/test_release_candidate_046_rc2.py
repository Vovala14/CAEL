"""New authored transfer examples. These do not use the external QA holdout."""
import pytest

from test_reply_completion import chat, converse


@pytest.mark.parametrize('prompt, expected, evidence', [
    ('Our ceiling is $65, and it must get here by Friday. '
     'Cobalt: $80, delivery Thu; Hazel: $58, delivery Fri; Larch: $55, delivery Sat. What would you pick?',
     'Hazel', '$58'),
    ('Our ceiling is $65, and it must get here by Friday. '
     'Cobalt: $80, delivery Thu; Hazel: $58, delivery Sat; Larch: $55, delivery Sat. What would you pick?',
     None, 'Friday'),
    ('We must have wheelchair access and stay under $75. Options: Alder ($75, wheelchair accessible), '
     'Bramble ($62, wheelchair accessible), or Cypress ($50, not wheelchair accessible). Which works?',
     'Bramble', 'wheelchair access'),
    ('Wheelchair access is required. Option Pine: $50, wheelchair accessible. '
     'Option Sage: $55, no wheelchair access. Recommend one and give me a reason.',
     'Pine', 'wheelchair access'),
    ('I need delivery by 2026-12-18. North delivers 2026-12-19. South delivers 2026-12-17. Which option works?',
     'South', '2026-12-17'),
    ('Our budget cap is $60. Jade costs $80. What would you pick between Jade and Quartz?',
     None, 'price'),
])
def test_natural_decisions(chat, prompt, expected, evidence):
    reply = converse(chat, [prompt])[-1]
    assert reply['completion']['request']['tasks'][0]['action'] == 'decide', reply['response']
    assert evidence.casefold() in reply['response'].casefold(), reply['response']
    if expected:
        assert reply['response'].startswith(f"I'd choose {expected} because"), reply['response']
    else:
        assert "I'd choose" not in reply['response'], reply['response']
    assert not reply.get('solver_result')


@pytest.mark.parametrize('turns, expected', [
    (['The kitchen outlet is smoking.', 'The fire crew gave us the all clear.', 
      'Smoke is curling out of the kitchen outlet again.'], [True, False, True]),
    (['The garage outlet is smoking.', 'The kitchen outlet is smoking.',
      'No smoke from the kitchen outlet now.'], [True, True, True]),
    (['The socket by the door is smoking.', 'The smoke has cleared.',
      'I can see smoke from the socket by the door again.'], [True, False, True]),
    (['Smoke was coming from the garage outlet yesterday.', 'The example says “Smoke is coming from the outlet.”',
      'No smoke is coming from the garage outlet now.'], [False, False, False]),
])
def test_rc2_smoke_gate(chat, turns, expected):
    replies = converse(chat, turns)
    assert [('fire' in reply.get('hazards', [])) for reply in replies] == expected
