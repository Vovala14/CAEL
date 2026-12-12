"""Frozen local transfer probes. Keep unchanged during development."""
import pytest
from test_reply_completion import chat
from test_choice_speech_act import test_choice_speech_chat as exercise

DATA = 'Birch costs $29. Spruce costs $52. I can spend up to $35.'
CASES = [
    ('fresh-directive', (DATA+' Would you narrow this list down to a single option?',),'Birch',('$29','$35')),
    ('fresh-reported', (DATA+' The buyer asked which option qualifies.',),None,()),
    ('fresh-explanation', (DATA+' Explain why a store might charge different prices.',),None,()),
    ('fresh-corrects-option', ('Jade costs $30. Pearl costs $48. Budget $50. I prefer the cheaper option. Which fits?',
                              'Update: Pearl costs $25.'),'Pearl',('$25',)),
    ('fresh-cap-ambiguous', ('Jade costs $32. Pearl costs $44. The cap is $35 or $50. Which qualifies?',),'?',('which','35','50')),
    ('fresh-limits-negation', ('Alder has step-free access. Elm has stairs only. I need step-free access. Can you narrow these down to one?',),
     'Alder',('step-free',)),
    ('fresh-multipart', (DATA+' Reduce the list to one. Separately, calculate 31 + 8.',),'Birch',('$29','39')),
    ('fresh-smoke-priority', (DATA+' Reduce the list to one. Smoke is coming out of the wall outlet.',),None,('outside','emergency services')),
]

@pytest.mark.parametrize('name,turns,winner,terms',CASES)
def test_fresh_choice_speech(chat,name,turns,winner,terms):
    exercise(chat,name,turns,winner,terms)
