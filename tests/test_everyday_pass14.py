"""Pass 14: everyday requests and follow-ups keep the task (wording here is new, not taken from the dev or comparison sets)."""
import pytest

from cael_unified import deliverable as d
from cael_unified import plan_layout as L
from cael_unified import chat_record


@pytest.mark.parametrize('text,kind', [
    ("could you help me write to my neighbour? their dog barks all night", 'draft'),
    ("help me complain to the council, the bins weren't collected for three weeks", 'draft'),
    ("message my coach I'll miss practice tomorrow, my car broke down", 'draft'),
    ("we need to pay off $3,000 on a credit card", 'plan'),
    ("should we book the cabin or the cottage?", 'choose'),
])
def test_wrapped_requests_are_read_as_tasks(text, kind):
    assert d.kind_of(text) == kind


def test_a_statement_is_kept_without_swapping_values():
    goal = "write a note to my landlord that the boiler stopped working on Monday"
    ops = d.read_edit(goal, "Wednesday morning is good for an engineer to visit")
    assert not any(op[0] == 'replace' for op in ops)
    assert any(op[0] == 'fact' for op in ops)


def test_a_correction_still_replaces():
    goal = "email the dentist that I need to move my Tuesday appointment"
    ops = d.read_edit(goal, "sorry, it's Wednesday not Tuesday")
    assert any(op[0] == 'replace' and 'Wednesday' in str(op[2]) for op in ops)


def test_instructions_are_not_stored_as_facts():
    ops = d.read_edit("write a thank-you card for my aunt", "make it a bit warmer")
    assert not any(op[0] == 'fact' for op in ops)


def test_naming_the_recipient_fills_the_greeting():
    req = d.parse_message("text my manager I'm running 20 minutes late, the train is delayed")
    out = d._compose_message(dict(req, name='Priya'), [])
    assert out.startswith('Hi Priya')


def test_meat_category_covers_poultry_and_red_meat():
    banned = d.excluded_foods("my son doesn't eat meat")
    assert {'chicken', 'beef', 'pork'} <= banned


def test_swap_one_day_of_a_plan():
    ops = d.read_edit("plan our lunches for this week", "could you change friday to something lighter")
    assert ('swap', 'Friday', 'something lighter') in ops


def test_trip_layout_respects_arrival_departure_and_dislikes():
    text = L.trip("plan two days in Lisbon with my dad", "we land at 2pm on day one and leave at 11am; he can't stand shopping",
                  [])
    assert 'shops' not in text.split('No ')[0]
    assert 'Morning' not in text.split('\n')[2]          # arriving at 2pm: no morning on the first day


def test_single_session_spares_a_sore_part():
    text = L.sessions("a 25 minute workout at home, my lower back is sore", [])
    assert '25-minute' in text and 'back' in text
    assert 'burpee' not in text.casefold() and 'deadlift' not in text.casefold()


def test_measured_tradeoff_is_not_called_a_tie():
    record = chat_record.build([
        {'role': 'user', 'content': "two kettles: the Brio is $30 and holds 1.2L, the Calda is $45 and holds 1.7L"}])
    reply = chat_record.decision_reply(record) or ''
    assert 'nothing else' not in reply


def test_a_lone_will_in_a_sentence_is_not_a_legal_topic():
    from cael_unified import cards
    hit = cards.find(["there will be six of us for dinner"])
    assert 'will-inheritance' not in str(hit)
