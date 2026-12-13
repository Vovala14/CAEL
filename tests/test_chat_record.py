"""The shared chat record: hand-built solver checks first, then reader + reply triples.

Each behaviour has an original, an unseen paraphrase and a one-fact change that should flip the answer. Every case
asserts the facts the record holds and the visible reply.
"""
from decimal import Decimal as D

import pytest

from cael_unified import chat_record as cr


def hand(options, user=(), prefs=()):
    record = cr.Record()
    record.turns = 1
    for name, facts in options:
        record.add_option(name)
        for field, value in facts.items():
            record.put(name, field, value, 0, 'hand', 'unknown' if value is None else 'stated')
    for field, value in user:
        record.put('user', field, value, 0, 'hand')
    record.preferences = [dict(p, turn=0) for p in prefs]
    record.deliverables = [('decide', 0)]
    return record


# ------------------------------------------------------------------ solver on hand-built records

def test_hard_limit_before_preference():
    record = hand([('A', {'price': D(230)}), ('B', {'price': D(270)}), ('C', {'price': D(190)})],
                  [('budget', D(250))], [dict(field='price', direction='min')])
    text, picked = cr.decision_reply(record)
    assert picked == 'C' and 'ruled out B' in text


def test_neither_names_each_failing_fact():
    record = hand([('A', {'price': D(90)}), ('B', {'price': D(80)})], [('budget', D(75))])
    text, picked = cr.decision_reply(record)
    assert picked is None and text.startswith('Neither') and '$90' in text and '$80' in text


def test_missing_fact_that_could_change_the_pick_is_asked():
    record = hand([('A', {'price': D(18)}), ('B', {'price': None})], [('budget', D(20))])
    text, picked = cr.decision_reply(record)
    assert picked is None and text.endswith("What is B's price?") and text.count('?') == 1


def test_missing_fact_that_cannot_change_the_pick_is_not_asked():
    record = hand([('A', {'price': D(18), 'seats': 10}), ('B', {'price': None, 'seats': 4})],
                  [('budget', D(20)), ('seats', 8)])
    text, picked = cr.decision_reply(record)
    assert picked == 'A' and '?' not in text


def test_deadline_on_days_of_the_month():
    record = hand([('A', {'arrival': 'the 12th'}), ('B', {'arrival': 'the 16th'})], [('deadline', 'the 14th')])
    assert cr.decision_reply(record)[1] == 'A'


def test_quantity_preference_among_eligible():
    record = hand([('A', {'price': D(1850), 'qty:mile': (D(90), 'mile', 'range')}),
                   ('B', {'price': D(1400), 'qty:mile': (D(45), 'mile', 'range')})],
                  [('budget', D(2000))], [dict(quantity='range', direction='max')])
    assert cr.decision_reply(record)[1] == 'A'


def test_tie_says_what_both_meet():
    record = hand([('A', {'price': D(40)}), ('B', {'price': D(40)})], [('budget', D(50))])
    text, picked = cr.decision_reply(record)
    assert picked is None and 'remain tied' in text


# ------------------------------------------------------------------ reader + reply, original / paraphrase / flip

def chat(*turns):
    messages = []
    for turn in turns:
        messages += [dict(role='user', content=turn), dict(role='assistant', content='Noted.')]
    return messages[:-1]


def facts(messages):
    record = cr.build(messages)
    return {f"{f.owner}.{f.field}": f.value for f in record.facts.values() if f.status != 'proposed'}


TRIPLES = [
    # budget correction: only the budget changes
    ('budget-fix',
     chat('Two tile setters: Grout Bros asks $2,600 and Square Edge asks $2,100. We can spend $2,000. Which one?',
          'Hold on, we can actually spend $2,700. Which one now?'),
     {'user.budget': D(2700), 'Grout Bros.price': D(2600), 'Square Edge.price': D(2100)}, 'tied'),
    ('budget-fix-paraphrase',
     chat("Comparing two tile setters. Square Edge quoted $2,100, Grout Bros quoted $2,600. My cap is $2,000.",
          "Correction: my cap is $2,200. Which should I hire?"),
     {'user.budget': D(2200)}, 'Square Edge'),
    ('budget-fix-flip',
     chat('Two tile setters: Grout Bros asks $2,600 and Square Edge asks $2,100. We can spend $2,000. Which one?',
          'Sorry, we can only spend $1,900. Which one?'),
     {'user.budget': D(1900)}, 'Neither'),
    # price correction on one option keeps the other and the budget
    ('price-fix',
     chat('Fernway charges $95 a night and Pebble Inn charges $120. My limit is $110. Where should I stay?',
          "Oops, Fernway's rate is $115."),
     {'Fernway.price': D(115), 'Pebble Inn.price': D(120), 'user.budget': D(110)}, 'Neither'),
    ('price-fix-paraphrase',
     chat('Pebble Inn is $120 per night, Fernway is $95 per night, and I have $110 a night to spend. Which one?',
          'Wait, Pebble Inn is actually $105.'),
     {'Pebble Inn.price': D(105), 'Fernway.price': D(95)}, 'tied'),
    ('price-fix-flip',
     chat('Fernway charges $95 a night and Pebble Inn charges $120. My limit is $110. Where should I stay?',
          "Oops, Fernway's rate is $105."),
     {'Fernway.price': D(105)}, 'Fernway'),
    # a fee that applies to both options does not move the pick
    ('shared-fee',
     chat('Bike rental: Spokes is $45 and Gearhub is $62. I want to stay under $50. Which one?',
          'There is also a $10 helmet fee either way.'),
     {'Spokes.price': D(45), 'Gearhub.price': D(62), 'user.budget': D(50)}, 'Spokes'),
    # a proposal is not a confirmed update
    ('proposal',
     chat('Bike rental: Spokes is $45 and Gearhub is $62. I want to stay under $50. Which one?',
          'What if I went up to $70? Which one then?'),
     {'user.budget': D(50)}, 'Spokes'),
    # an unknown price that could change the pick is asked for
    ('unknown',
     chat("Two caterers. Olive Branch quoted $900. Basil & Co hasn't sent a quote yet. Our budget is $1,000. Who should we book?"),
     {'Olive Branch.price': D(900)}, "Basil & Co"),
    ('unknown-flip',
     chat("Two caterers. Olive Branch quoted $900. Basil & Co quoted $850. Our budget is $1,000. Who should we book?"),
     {'Basil & Co.price': D(850)}, 'tied'),
    # group size is a hard limit
    ('seats',
     chat('Party of 6 for the airport run. The Corolla seats 5 and costs $40. The Sienna seats 7 and costs $65. Which one?'),
     {'user.seats': 6, 'Corolla.seats': 5, 'Sienna.seats': 7}, 'Sienna'),
    ('seats-flip',
     chat('Party of 4 for the airport run. The Corolla seats 5 and costs $40. The Sienna seats 7 and costs $65. '
          'I want the cheapest. Which one?'),
     {'user.seats': 4}, 'Corolla'),
]


@pytest.mark.parametrize('name,messages,expected,answer', TRIPLES, ids=[t[0] for t in TRIPLES])
def test_record_facts_and_reply(name, messages, expected, answer):
    held = facts(messages)
    for key, value in expected.items():
        assert held.get(key) == value, (key, held)
    out = cr.reply(messages)
    assert out, cr.build(messages).log
    assert answer.casefold() in out['response'].casefold(), out['response']
    if answer not in ('Neither', 'tied') and not name.startswith('unknown'):
        assert f"I'd choose {answer}" in out['response'] or f"I'd choose the {answer}" in out['response'], out['response']


def test_room_change_keeps_date_time_and_recipient():
    messages = [dict(role='user', content='Write an invite to the design team for the sprint demo on Thursday at 3pm in Room 4B.'),
                dict(role='assistant', content="Hi design team, you're invited to the sprint demo on Thursday at 3pm in Room 4B."),
                dict(role='user', content='Change the room to 6A.')]
    out = cr.reply(messages)
    assert out['route'] == 'chat/record-draft'
    assert out['response'] == "Hi design team, you're invited to the sprint demo on Thursday at 3pm in Room 6A."


def test_time_change_paraphrase_keeps_room():
    messages = [dict(role='user', content='Draft a reminder for the choir about rehearsal on Monday at 7 pm in Hall 2.'),
                dict(role='assistant', content='Reminder for the choir: rehearsal is on Monday at 7 pm in Hall 2.'),
                dict(role='user', content='Could you push it to 8 pm?')]
    out = cr.reply(messages)
    assert out['response'] == 'Reminder for the choir: rehearsal is on Monday at 8 pm in Hall 2.'


def test_blocked_pick_still_drafts_and_asks_once():
    messages = [dict(role='user', content='Pick the cheaper venue between Oak Barn and Mill House and write an invite '
                                          'to the team for the summer party on Saturday.')]
    out = cr.reply(messages)
    assert 'Saturday' in out['response'] and '[Oak Barn or Mill House]' in out['response']
    assert out['response'].count('?') == 1


def test_known_prices_fill_the_draft():
    messages = [dict(role='user', content='Write an invite to the team for the summer party on Saturday in the cheaper '
                                          'of Oak Barn ($400) and Mill House ($350).')]
    out = cr.reply(messages)
    assert "I'd choose Mill House" in out['response'] and 'in Mill House' in out['response'] and '?' not in out['response']
