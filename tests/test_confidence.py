"""confidence.py (0.4.6): every answer says how it was reached."""
import pytest

from cael_unified import confidence as C


@pytest.mark.parametrize('answer,expected', [
    (dict(route='chat/native-arithmetic', response='391'), 'verified'),
    (dict(route='helper/quantity', response='8'), 'verified'),
    (dict(route='chat/reason-convert', response='3.1069 miles'), 'verified'),
    (dict(route='chat/grid-induction', response='[[1]]'), 'verified'),
    (dict(route='chat/chess-move', response='...'), 'verified'),
    (dict(route='chat/web-wikidata-faq', response='Paris', sources=['x']), 'sourced'),
    (dict(route='chat/plan-move', response='...'), 'inferred'),
    (dict(route='chat/story', response='Story: ...'), 'inferred'),
    (dict(route='chat/core-open', response='...'), 'guessed'),
    (dict(route='chat/guard-unsure', response="I can't..."), 'not answered'),
    (dict(route='chat/grid-clarify', response='Please clarify'), 'not answered'),
    (dict(route='chat/story-view-unknown', response='There is no cat'), 'not answered'),
])
def test_labels(answer, expected):
    assert C.label(answer) == expected


def test_attach_keeps_the_reply_and_adds_the_label():
    a = dict(route='chat/native-arithmetic', response='391')
    b = C.attach(a)
    assert b['response'] == '391' and b['confidence_label'] == 'verified' and 'confidence_label' not in a
