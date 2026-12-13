"""Pass 16: plans built from and checked against the hard constraints the conversation recorded."""
import os

os.environ.setdefault('CAEL_WEB_SEARCH', '0')

from cael_unified import deliverable as d
from cael_unified import plan_engine as E
from cael_unified import plan_layout as L
from cael_unified import planner


def test_plan_recognised_from_help_and_time():
    assert d.kind_of("I'm holding a yard sale on Sunday, help me get organised") == 'plan'
    assert d.kind_of("I'm moving to a new flat on the 20th, what should I do and when?") == 'plan'
    assert d.kind_of("I've got 2 weeks to get ready for a sales pitch, plan it out for me") == 'plan'
    assert d.kind_of("help me clear out the spare room over the next week") == 'plan'


def test_not_a_plan():
    assert d.kind_of("two phone plans: Plan A is $20 with 10GB, Plan B is $35 with 50GB") is None
    assert d.kind_of("can you help me write a note to Sam for Friday") == 'draft'
    assert d.kind_of("help me choose between two flats by Friday") == 'choose'


def test_constraints_roles():
    c = E.constraints("help me train for a 5k in 8 weeks. I can run on Tuesdays, Thursdays and Saturdays. my left knee gets sore")
    assert c['days_allowed'] == ['tuesday', 'thursday', 'saturday'] and c['health'] == ['knee'] and c['span_days'] == 56
    c = E.constraints("can you plan our dinners for next week? we don't eat beef. we're out on Wednesday")
    assert 'beef' in c['exclude'] and c['days_off'] == ['wednesday'] and not c['days_allowed']
    c = E.constraints("I'm looking after my niece on Saturday from 10am to 4pm. she's 5")
    assert c['window'] == (600, 960) and c['age']
    c = E.constraints("I work from 9 to 6")
    assert c['busy'] == (540, 1080)


def test_busy_day_is_a_fact_not_a_new_date():
    ops = d.read_edit("can you plan our dinners for next week? it's me and my husband", "we're out on Wednesday")
    assert not any(op[0] == 'replace' for op in ops) and any(op[0] == 'fact' for op in ops)
    assert d.read_edit("can you plan our dinners for next week?", "actually make it Thursday instead")[0][0] == 'replace'


def test_count_change_of_any_noun():
    assert d.read_edit("plan a dinner for 8 friends next Friday", "make it 10 people") == [('replace', '8 friends', '10 friends')]
    assert d.read_edit("I want to finish 10 books by the end of the year", "make it 15 books") == [('replace', '10 books', '15 books')]


def test_approximate_amount_correction():
    g = "we spend about $180 a month on coffee shops, help me get that down to $60"
    assert d.read_edit(g, "actually it's closer to $220") == [('replace', '$180', '$220')]
    assert d.read_edit(g, "make it $50") == [('replace', '$60', '$50')]


def test_conflict_blocks_plan_and_asks():
    out = E.apply("Here is a plan:\n\n1. **Go**\n   - Walk", "plan a 3 day hiking trip, we can walk at most 10 km a day. we want to cover 50 km in total")
    assert '30 km' in out and '?' in out and 'Day 1' not in out


def test_missing_fact_question():
    assert E.missing("help me plan a surprise party", E.constraints("help me plan a surprise party"))
    assert E.missing("help me plan a surprise party on Saturday for 20 people", E.constraints("help me plan a surprise party on Saturday for 20 people")) is None


def test_savings_shortfall_is_explained():
    out = E.apply("**Plan**\n\n- **Month 1**: put aside $250", "I want to save $2,400 for a holiday in August. I can put away $250 a month")
    assert 'short' in out and '?' in out


def test_exclusion_checked_on_structure():
    plan = "**Dinner plan**\n\n- **Monday**: Pasta\n- **Sunday**: Beef and broccoli stir-fry"
    out, held, broken = E.check(plan, E.constraints("plan our dinners. we don't eat beef"))
    assert 'Beef' not in out.split('\n')[-1] and not broken


def test_taken_day_left_free():
    plan = "**Dinner plan**\n\n- **Monday**: Pasta\n- **Wednesday**: Curry"
    out, held, broken = E.check(plan, E.constraints("plan our dinners for next week. we're out on Wednesday"))
    assert "**Wednesday**: you're out" in out


def test_allowed_days_schedule():
    text = planner.plan("help me plan training for a 5k over 3 weeks")[1]
    out = E.apply(text, "help me train for a 5k in 3 weeks. I can run on Mondays and Fridays")
    assert 'Monday' in out and 'Friday' in out and 'Tuesday' not in out


def test_window_day_fixed_points():
    text = "1. **Play**\n   - Build a den\n   - Paint pictures\n2. **Outside**\n   - Go to the park"
    out = E.apply(text, "looking after my niece on Saturday from 10am to 4pm. she has a nap after lunch")
    assert '12:30pm**: Lunch' in out and 'Nap' in out and '4pm' in out


def test_meal_layout_from_request_not_fact():
    assert L.meals("I'm looking after my niece on Saturday, help me plan the day. she has a nap after lunch", []) is None
    assert L.meals("plan a dinner for 8 friends next Friday", []) is None


def test_animal_routine_uses_its_needs():
    out = L.care_routine('make a daily routine for my 15 year old cat', 'I work from 9 to 6')
    assert 'litter' in out and 'walk' not in out and 'vet' in out


def test_card_lookup_by_base_verb_and_phrasal():
    assert planner._base_verb('repainting') == 'paint'
    assert any('declutter' in q for q in planner._card_queries('clear out the spare room'))


def test_allowed_days_written_into_week_plans():
    plan = "**8-week plan**\n\n1. **Week 1**: 3 runs: run 2 min, walk 3 min.\n2. **Week 2**: 3 runs."
    out, held, broken = E.check(plan, E.constraints("help me train for a 5k in 8 weeks. I can run on Tuesdays and Saturdays"))
    assert 'every session goes on Tuesday and Saturday' in out and not broken
