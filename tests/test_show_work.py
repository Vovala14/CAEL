"""show_work.py (0.4.6): the show-your-work toggle, and the fix that keeps an answered word problem out of later
questions."""
import pytest

from cael_unified import show_work as S


@pytest.mark.parametrize('text,expected', [
    ('Show your work from now on', 'on'), ('please show me the steps', 'on'), ('Show your working.', 'on'),
    ('Just the answers', 'off'), ('ok, stop showing your work', 'off'), ('answers only please', 'off'),
    ('Answer only with the number.', None),
    ('What is 2 + 2? Show your work', None), ('I will show my work to the teacher', None), ('Hello', None),
])
def test_toggle_only(text, expected):
    assert S.toggle_only(text) == expected


def test_state_follows_the_latest_toggle():
    on = [dict(role='user', content='show your work'), dict(role='assistant', content='OK'),
          dict(role='user', content='What is 2 + 2?')]
    assert S.state(on)
    off = on + [dict(role='assistant', content='4'), dict(role='user', content='just the answers'),
                dict(role='assistant', content='OK'), dict(role='user', content='What is 3 + 3?')]
    assert not S.state(off)
    assert not S.state([dict(role='user', content='What is 2 + 2?')])


def test_strip_keeps_the_question():
    assert S.strip('Show your work. What is 17 * 23?') == 'What is 17 * 23?'
    assert S.strip('What is 17*23? Show your work') == 'What is 17*23?'


def test_steps_come_from_the_record_not_the_wording():
    a = dict(response='Tom has 8 apples.', route='helper/quantity', confidence_label='verified',
             helper_reasoning={'steps': ['Stated quantity: Tom has 5 apples.', 'Tom buys: 5 + 3 = 8 apples.']})
    out = S.attach(a)
    assert out['response'].startswith('Tom has 8 apples.')
    assert '- Tom buys: 5 + 3 = 8 apples.' in out['response'] and 'Confidence: verified' in out['response']
    plain = S.attach(dict(response='Hi there!', route='chat/smalltalk', confidence_label='inferred'))
    assert 'no recorded steps' in plain['response']


@pytest.fixture(scope='module')
def engine():
    from cael_unified.assistant import Assistant
    return Assistant()


def test_toggle_in_a_conversation(engine):
    conv = [dict(role='user', content='Show your work from now on')]
    a = engine.respond(conv, seed=1, mode='chat')
    assert a['route'] == 'chat/show-work-on'
    conv += [dict(role='assistant', content=a['response']), dict(role='user', content='What is 17 * 23?')]
    b = engine.respond(conv, seed=1, mode='chat')
    assert b['response'].startswith('391') and '17 * 23 = 391' in b['response'] and 'Confidence: verified' in b['response']
    conv += [dict(role='assistant', content=b['response']), dict(role='user', content='just the answers'),
             dict(role='assistant', content='OK'), dict(role='user', content='What is 6 * 7?')]
    c = engine.respond(conv, seed=1, mode='chat')
    assert c['response'].strip() == '42'


def test_an_answered_word_problem_does_not_leak_into_later_questions(engine):
    conv = []
    for q, want in [('Tom has 5 apples and buys 3 more. How many apples does he have?', '8'),
                    ('If x + 3 = 10, what is x?', '7'), ('What is 6 * 7?', '42')]:
        conv.append(dict(role='user', content=q))
        a = engine.respond(conv, seed=1, mode='chat')
        assert want in a['response'] and "can't be worked out" not in a['response'], (q, a['response'])
        conv.append(dict(role='assistant', content=a['response']))
