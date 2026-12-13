"""Pass 17: knowledge chosen by the task's goal and steps, facts that must count, one-fact changes, and follow-ups
that keep the task they belong to."""
import os

os.environ.setdefault('CAEL_WEB_SEARCH', '0')
os.environ.setdefault('CAEL_ONLINE', '0')

from cael_unified import choice_features as CF  # noqa: E402
from cael_unified import deliverable as D  # noqa: E402
from cael_unified import plan_engine as E  # noqa: E402
from cael_unified import planner as P  # noqa: E402


def _id(goal):
    card = P.best_card(goal)
    return card.id if card else None


def test_card_must_be_about_the_task_not_share_a_word():
    assert _id('train for a half marathon') == 'fitness.running'          # not the rail-travel card ("train")
    assert _id('give a talk at a conference') == 'learning.public-speaking'
    assert _id('sort out the garage') == 'home.declutter'                 # not car repair ("garage")
    assert _id('regrouting the bathroom') == 'diy.tiles-grout'


def test_card_rejected_when_only_a_common_word_matches():
    assert _id('learn to cook') != 'learning.language'


def test_points_about_other_things_left_out():
    card = P.best_card('paint the garden fence')
    kept = P._points_for(card, 'paint the garden fence')
    assert kept and not any('decking' in p.lower() for p in kept)


def test_value_given_in_a_follow_up_is_changed_there():
    text, rest, last = D.read_all('how does compound interest work?', ['show me with $1,000 at 5% for 3 years', 'now make it 4%'])
    assert ('example', '$1,000 at 4% for 3 years') in rest and ('replace', '5%', '4%') in last


def test_day_list_replaced_as_one_fact():
    text, _, _ = D.read_all('make me a plan to learn basic guitar in 6 weeks',
                            ['I can practise on Mondays, Wednesdays and Sundays', 'actually make that Tuesdays and Fridays'])
    assert 'Tuesdays and Fridays' in text and 'Monday' not in text


def test_name_correction_keeps_title():
    text, _, _ = D.read_all("write a thank you note to my daughter's teacher Ms Patel",
                            ['mention the school play', 'her name is Ms Shah, not Patel'])
    assert 'Ms Shah' in text and 'Patel' not in text


def test_plan_requests_recognised():
    assert D.kind_of('can you map out a swimming plan for the next 4 weeks?') == 'plan'
    assert D.kind_of("we're moving flat on the 3rd, what do we need to do and when?") == 'plan'
    assert D.kind_of('I need to save $3,000 for a trip by October') == 'plan'
    assert D.kind_of('I have 2 days to write a cover letter') == 'draft'


def test_budget_in_pounds_is_a_budget():
    assert E.constraints("plan a weekend away. we've got 400 pounds to spend")['budget'] == ('£', 400)


def test_count_goal_worked_out_and_missing_fact_asked():
    c = E.constraints('I want to read 18 novels by the end of the year. I read about 25 pages a day.', [])
    lines, ask = E.count_plan(c)
    assert 'Pace needed' in lines and 'pages' in ask and ask.endswith('.')


def test_unused_fact_brings_its_card_or_is_named():
    lines, note = E.situation_steps('Here is a plan for moving flat', "we're moving flat on the 10th. we have a cat", [])
    assert lines and lines[0].startswith('- Since you have a cat')
    lines, note = E.situation_steps('a plan', 'help me plan what to grow on my balcony. it is shady most of the day', [])
    assert not lines and 'shady' in note


def test_choice_settled_by_what_the_user_wants():
    msgs = [dict(role='user', content='two gym memberships: FlexFit is $25 a month with no classes, CoreClub is $40 a month with classes'),
            dict(role='assistant', content='x'), dict(role='user', content='I mostly want yoga classes')]
    got = CF.reply(msgs)
    assert got and "I'd choose CoreClub" in got['response']


def test_choice_in_person_axis():
    msgs = [dict(role='user', content='should I take the evening Spanish course for $300 or the online one for $120?'),
            dict(role='assistant', content='x'), dict(role='user', content='I learn better with a teacher in the room')]
    got = CF.reply(msgs)
    assert got and 'evening' in got['response'].split(':')[0]


def test_goal_text_drops_wrappers():
    assert P.goal_text('I have 3 weeks to prepare a best man speech, plan it out') == 'prepare a best man speech'
