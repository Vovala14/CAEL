"""Dev 18 mechanisms: recognition of counted and "what has to happen" plans, counts kept apart from money,
item sizes, time windows without "from", the task head over its setting, labelled values, gerund requests,
explanations of a head noun, heavy use against a cap."""
import os

os.environ.setdefault('CAEL_WEB_SEARCH', '0')
os.environ.setdefault('CAEL_ONLINE', '0')

from cael_unified import choice_features as C, deliverable as D, plan_engine as E, planner


def test_plan_recognition_general_forms():
    assert D.kind_of('I want to finish 8 jigsaw puzzles by March') == 'plan'
    assert D.kind_of("we're renovating the kitchen in March, what has to happen and when?") == 'plan'
    assert D.kind_of('help me work out what to plant in my front garden this autumn') == 'plan'
    assert D.kind_of("help me work out what's wrong with my boiler") is None
    assert D.kind_of('I want to read 3 books') is None


def test_count_change_keeps_money_apart():
    goal, _, _ = D.read_all('I need to save $3,000 for a trip by October', ['I can put $400 a month aside', "actually it's $350 a month"])
    assert '$3,000' in goal and '$350' in goal
    goal, _, _ = D.read_all('I want to watch 20 classic films by the end of February', ['make it 25 films'])
    assert '25 classic films' in goal


def test_item_size_and_hours_pace():
    c = E.constraints('I want to listen to 40 episodes of a podcast by the end of January. Each one is about 45 minutes.', [])
    head, _ = E.count_plan(c)
    assert 'Listen to 40 episodes' in head and '40 × 45 minutes' in head


def test_window_without_from():
    assert E.constraints('a baby shower on Sunday, 2pm to 5pm', [])['window'] == (840, 1020)
    assert E.constraints('we have 5 to 10 guests', [])['window'] is None


def test_task_head_beats_setting():
    assert planner.goal_text("I've got a week to prepare a toast at my brother's wedding, can you plan it?").startswith('prepare a toast')
    text = D._schema_plan("I've got a week to prepare a toast at my brother's wedding, can you plan it?")
    assert text and 'venue' not in text and 'supplier' not in text


def test_missing_steps_say_what_is_missing():
    out = D._plan_missing("help me work out what to plant in my front garden this autumn. It's very windy.", [])
    assert 'Which ones are you considering?' in out and "it's very windy" in out


def test_draft_grammar():
    out = D.draft('write a thank you message to my friend Sam for feeding the cat', [('add', 'the cat seemed really happy')])
    assert 'The cat seemed really happy.' in out
    out = D.draft('write an email to the gym cancelling my membership', [('add', 'my member number, 44812')])
    assert "I'm writing to cancel my membership." in out and 'My member number is 44812.' in out


def _conv(a, b):
    return [{'role': 'user', 'content': a}, {'role': 'assistant', 'content': 'x'}, {'role': 'user', 'content': b}]


def test_choice_heavy_use_and_pay():
    r = C.reply(_conv('two phone plans: TalkMore is $30 with unlimited calls, Lite is $12 with 200 minutes', 'I call my mum every day'))
    assert r and "I'd choose TalkMore" in r['response']
    r = C.reply(_conv('two jobs: Oakline pays $60,000 and is fully remote, Pinecrest pays $65,000 and is office-based',
                      'I need to work from home for childcare'))
    assert r and "I'd choose Oakline" in r['response'] and 'pays $5,000 less' in r['response']
