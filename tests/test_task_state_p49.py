"""Pass 49: whole multi-turn exchanges, scored as a whole (every turn must hold), through Assistant.respond.

Written fresh for this pass (not taken from any independent test set): different entities, units, wording and turn
order from the debugging chats, plus controls where a follow-up must change nothing.
"""
import os
import re

import pytest

os.environ.setdefault('CAEL_WEB_SEARCH', '0')
os.environ.setdefault('CAEL_ONLINE', '0')

from cael_unified.assistant import Assistant


@pytest.fixture(scope='module')
def bot():
    return Assistant()


def run(bot, turns):
    msgs, out = [], []
    for t in turns:
        msgs.append({'role': 'user', 'content': t})
        a = bot.respond(msgs)
        msgs.append({'role': 'assistant', 'content': a['response']})
        out.append(a)
    return out


def has(text, *words):
    return all(re.search(rf"(?i){w}", text) for w in words)


def lacks(text, *words):
    return not any(re.search(rf"(?i){w}", text) for w in words)


def pick(text):
    """The option a reply chooses, however it is phrased."""
    m = re.search(r"(?i)\b(?:choose|pick|go\s+(?:for|with)|recommend|book)\s+\**(?:the\s+)?([\w' -]{1,30}?)(?:\*\*|\s+(?:because|at|for)\b|[(:.,]|$)", text)
    return m[1] if m else ''


# ------------------------------------------------------------------------------------------------ comparisons

def test_fee_and_horizon_then_longer_horizon(bot):
    a, b = run(bot, ["Storage unit North is £85 a month plus a £40 admin fee, unit South is £95 a month with no fees. "
                     "I need it for 3 months. Which is cheaper?", "actually I'll need it for 8 months, which now?"])
    assert 'South' in pick(a['response']) and has(a['response'], r'£295', r'£285')
    assert 'North' in pick(b['response']) and has(b['response'], r'£720', r'£760')


def test_needs_and_capacity_then_why_not(bot):
    a, b = run(bot, ["Van Alpha is £70 and seats 3, van Beta is £95 and seats 6, van Gamma is £80 and seats 6 but has no tow bar. "
                     "We're 5 people and we need a tow bar. Which van?", "why not Gamma?"])
    assert 'Beta' in pick(a['response'])
    assert has(a['response'], 'Alpha.*ruled out', 'Gamma.*ruled out.*tow bar')
    assert has(b['response'], 'Gamma', 'tow bar') and lacks(b['response'], r"I'd choose \*\*Gamma")


def test_per_person_against_flat_then_more_people(bot):
    a, b = run(bot, ["A minibus is £150 total, coach tickets are £22 each. There are 6 of us. Which is cheaper?",
                     "two more people are coming"])
    assert re.search(r'(?i)coach', pick(a['response'])) and has(a['response'], r'£132')
    assert re.search(r'(?i)minibus', pick(b['response'])) and has(b['response'], r'£176')


def test_need_against_cap_then_cap_raised(bot):
    a, b = run(bot, ["Desk Oak is £310 and has drawers, desk Pine is £240 with no drawers. I need drawers and I can't spend more than £300. Which desk?",
                     "ok I can go up to £320 now"])
    assert re.search(r"(?i)none of them fits|no option meets|neither", a['response']) and has(a['response'], 'Oak') and has(a['response'], 'drawers')
    assert not re.search(r"(?i)choose\s+\**(?:desk\s+)?pine", a['response'])
    assert 'Oak' in pick(b['response']) and has(b['response'], r'£320')


def test_waived_fee_changes_the_pick(bot):
    a, b = run(bot, ["Photographer Lens charges £600 plus a £90 travel fee, photographer Frame charges £650. Which is cheaper?",
                     "Lens says they'll drop the travel fee"])
    assert 'Frame' in pick(a['response']) and has(a['response'], r'£690')
    assert 'Lens' in pick(b['response']) and lacks(b['response'].split('\n')[1] if '\n' in b['response'] else '', r'travel fee')


def test_rate_against_frequency_then_fewer_days(bot):
    a, b = run(bot, ["Dog walker Paws charges £12 a walk, dog walker Trot charges £50 a week. The dog needs walking 5 days a week. Which is cheaper?",
                     "make that 3 days a week"])
    assert 'Trot' in pick(a['response']) and has(a['response'], r'£60')
    assert 'Paws' in pick(b['response']) and has(b['response'], r'£36')


def test_control_side_question_is_not_the_choice(bot):
    a, b = run(bot, ["Gym Flex is £25 a month, gym Lift is £30 a month. Which is cheaper?", "what's a good name for a ginger cat?"])
    assert 'Flex' in pick(a['response'])
    assert b.get('route') != 'chat/offer-solver' and lacks(b['response'], r"I'd choose")


# ------------------------------------------------------------------------------------------------------ drafts

def test_draft_drop_a_place_keeps_the_rest(bot):
    a, b = run(bot, ["Write a text to the team saying the match on Sunday is at 11am at Riverside Park and bring water",
                     "don't mention Riverside Park"])
    assert has(a['response'], 'Riverside')
    assert lacks(b['response'], 'Riverside') and has(b['response'], 'Sunday', '11am', 'water')


def test_draft_change_one_detail_by_its_anchor(bot):
    a, b = run(bot, ["Message my landlord saying the washing machine has been leaking since Tuesday and a plumber can come Thursday at 9am",
                     "the plumber can now only come Friday"])
    assert has(b['response'], 'Friday', 'Tuesday', '9am') and lacks(b['response'], 'Thursday')


def test_draft_add_keeps_wording_and_rest(bot):
    a, b = run(bot, ["Write a note for the cleaner: please do the kitchen and bathroom, and the key is under the mat",
                     "add that the cat must stay inside"])
    assert has(b['response'], 'cat must stay inside', 'kitchen', 'key')


def test_draft_time_change_only(bot):
    a, b = run(bot, ["Write an invite to Priya's leaving drinks at the Fox on Friday the 9th at 5:30", "change the time to 6"])
    assert has(b['response'], r'\b6\b', 'Friday', '9th', 'Fox') and lacks(b['response'], r'5:30')


def test_draft_removed_item_from_a_list(bot):
    a, b = run(bot, ["Reply to Tom saying I can't do Monday but I'm free Tuesday or Friday", "Friday's out now"])
    assert lacks(b['response'], 'Friday') and has(b['response'], 'Tuesday', 'Monday')


def test_draft_control_thanks_changes_nothing(bot):
    a, b = run(bot, ["Write a text to Sam saying I'll pick him up at 8", "thanks!"])
    assert b.get('route') not in ('chat/draft-edit',)


# ------------------------------------------------------------------------------------------------------- plans

def test_plan_keeps_the_day_range(bot):
    (a,) = run(bot, ["Plan lunches for Tuesday to Thursday, I'm vegan"])
    assert has(a['response'], 'Tuesday', 'Wednesday', 'Thursday') and lacks(a['response'], r'\*\*Monday', r'\*\*Friday')


def test_timetable_excluded_day_then_weight(bot):
    a, b = run(bot, ["Make a revision timetable for maths, English and science, 1 hour each weekday, not Friday",
                     "English needs twice as much time"])
    assert lacks(a['response'], r'\*\*Friday') and has(a['response'], 'Monday', 'Thursday')
    assert has(b['response'], 'English gets', 'twice') and lacks(b['response'], r'\*\*Friday')


def test_workout_days_then_more_days(bot):
    a, b = run(bot, ["Plan a 2 day workout routine, I have a sore back and 20 minutes per session", "make it 3 days"])
    assert has(a['response'], 'Day 2') and lacks(a['response'], 'Day 3', 'deadlift', 'sit-up')
    assert has(b['response'], 'Day 3', '20 minutes')


def test_plan_one_day_edit_leaves_others(bot):
    a, b = run(bot, ["Plan dinners for Monday to Friday, I'm vegetarian", "make Wednesday a rice dish"])
    lines = lambda t: {m[1]: m[2] for m in re.finditer(r"(?m)^- \*\*(\w+day)\*\*: (.+)$", t)}
    la, lb = lines(a['response']), lines(b['response'])
    assert 'rice' in lb.get('Wednesday', '').lower()
    assert all(la[d] == lb.get(d) for d in la if d != 'Wednesday')


# -------------------------------------------------------------------------------------------------------- sums

def test_group_payers_then_split(bot):
    a, b = run(bot, ["The takeaway was £96 for 6 of us plus a £6 delivery charge", "two of them pay £12 each, split the rest between the other 4"])
    assert has(b['response'], r'£19\.50')


def test_fuel_units_then_corrected_distance(bot):
    a, b = run(bot, ["We drove 180 miles, the car does 40 miles per gallon and diesel is £1.60 a litre. What did the fuel cost?",
                     "it was actually 220 miles"])
    assert has(a['response'], r'£32\.7[34]')
    assert has(b['response'], r'£40\.0[01]')


# ------------------------------------------------------------------------------------- more follow-up shapes

def test_draft_date_range_moves_both_ends(bot):
    a, b = run(bot, ["Write a note to my manager saying I'll be on leave from the 8th to the 15th",
                     "it's the 9th to the 16th now"])
    assert has(b['response'], '9th', '16th') and lacks(b['response'], r'\b8th', r'\b15th')


def test_choice_on_days_then_message_to_the_pick(bot):
    a, b = run(bot, ["Two tutors: Mira is £30 an hour and only weekdays, Jon is £34 an hour and has Sunday free. I can only do Sunday. Which one?",
                     "Great, write a short message to book it."])
    assert 'Jon' in pick(a['response']) and has(a['response'], 'Mira.*ruled out')
    assert has(b['response'], 'Jon') and lacks(b['response'], r'\bMira\b')


def test_access_need_said_as_situation(bot):
    (a,) = run(bot, ["My dad uses a wheelchair. Venue Larch is £400 with a lift to the hall, venue Moss is £320 but the hall is up two flights of stairs. Which venue?"])
    assert 'Larch' in pick(a['response']) and has(a['response'], r'Moss[^\n]*(?:wheelchair|stairs|step)')


def test_option_gone_then_cheapest_left(bot):
    a, b = run(bot, ["Plumber Pike quoted £180, plumber Reed quoted £150 and plumber Hale quoted £210. Which one?",
                     "Reed can't do it this week."])
    assert 'Reed' in pick(a['response'])
    assert 'Pike' in pick(b['response']) and lacks(pick(b['response']), 'Reed')


def test_control_reported_choice_is_not_answered_as_mine(bot):
    (a,) = run(bot, ["My brother is torn between the Lynx at £300 and the Puma at £260, and he told me he'll decide on Friday."])
    assert a.get('route') != 'chat/offer-solver'


def test_control_other_question_beside_prices(bot):
    (a,) = run(bot, ["The Lynx is £300 and the Puma is £260. What's the difference between a road bike and a hybrid?"])
    assert a.get('route') != 'chat/offer-solver'
