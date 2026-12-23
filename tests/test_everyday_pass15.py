"""Pass 15: the task record keeps roles apart (goal, people, constraints, time window, quantities), a correction changes
only its own field, plans are checked against what the user said, and explanations keep the user's numbers and level.
Wording here is new; none of it is copied from the development conversations."""
import os

os.environ.setdefault('CAEL_ONLINE', '0')
os.environ.setdefault('CAEL_WEB_SEARCH', '0')

from cael_unified import chat_record as C
from cael_unified import deliverable as D
from cael_unified import plan_frame as F
from cael_unified import plan_layout as L


def test_sequential_correction_reaches_a_rate_given_later():
    goal = "I'd like to put away $3,000 for a holiday"
    text, rest, last = D.read_all(goal, ["I can manage $250 a month", "no wait, $300 a month"])
    assert '$3,000' in text and '$300 a month' in text and '$250' not in text


def test_spending_correction_changes_spend_not_target():
    goal = "help me plan our energy bills, we pay about $180 a month and want it under $120"
    text, _, _ = D.read_all(goal, ["actually it's $210 now"])
    assert '$210' in text and '$120' in text and '$180' not in text


def test_have_no_is_a_resource_not_a_food_exclusion():
    ops = D.read_edit("plan our house move on the 14th", "we have no van")
    assert not any(op[0] == 'exclude' for op in ops)
    assert F.read("plan our house move. We have no van.")['lacks'] == ['van']


def test_plan_frame_roles_are_distinct():
    f = F.read("plan a picnic for 8 people on Sunday. Three of them are vegetarian. We only have about 2 hours.")
    assert f['people'] == 8
    assert any('vegetarian' in d for d in map(str, f['diets']))
    assert f['minutes'] == 120


def test_fit_removes_a_disliked_item_from_a_list_and_says_so():
    plan = "1. **Grow**\n   - Easy crops: lettuce, radishes, peppers and spinach\n"
    out = F.fit(plan, F.read("I don't like peppers"))
    assert 'peppers' not in out and 'lettuce, radishes and spinach' in out
    assert 'Checked against what you told me' in out


def test_spend_cut_plan_recomputes_from_a_corrected_amount():
    a = L.spend_cut("help me cut our coffee shop spending, we spend $160 a month and want it down to $60")
    b = L.spend_cut("help me cut our coffee shop spending, we spend $200 a month and want it down to $60")
    assert '$160' in a and '$100 a month' in a
    assert '$200' in b and '$140 a month' in b


def test_road_trip_from_home_is_a_loop_within_the_driving_limit():
    out = L.road_trip("plan a 4 day road trip from Austin", "we can drive at most 5 hours a day")
    assert out.count('**Day ') == 4 and 'back to Austin' in out and '5 hours' in out


def test_care_routine_uses_work_hours_and_lunch():
    out = L.care_routine("make a daily schedule for our kitten", "we work 8 to 4 and my partner comes home for lunch")
    assert '6:30am' in out and '4:30pm' in out and 'lunch' in out


def test_style_request_changes_register_not_content():
    goal = "email the school office that Mia will miss Thursday for a dentist visit"
    plain = D.draft(goal, [])
    polite = D.draft(goal, [('tone', 'polite')])
    assert 'Thursday' in polite and 'dentist' in polite
    assert polite != plain and 'Thank you' in polite


def test_casual_request_with_a_reason_adds_no_reason_text():
    goal = "write a thank you message to my cousin Leo for the lift to the airport"
    ops = D.read_edit(goal, "more casual, he's family")
    assert ('tone', 'casual') in ops
    assert not any(op[0] in ('add', 'fact') and 'family' in str(op[1]) for op in ops)


def test_apology_for_a_missed_birthday_is_not_a_birthday_greeting():
    out = D.draft("write an apology to my friend Ola for forgetting her birthday", [])
    assert 'Happy' not in out and 'sorry' in out.casefold()


def test_runs_until_is_a_closing_time():
    assert C.open_until("the swim class runs until 7pm") == 19 * 60


def test_heavy_use_prefers_the_higher_capacity():
    messages = [dict(role='user', content='two kettles: the Pico is $25 with 1.0L, the Grande is $40 with 1.7L'),
                dict(role='assistant', content="What matters more to you? I'll pick."),
                dict(role='user', content='we make tea for the whole office several times a day')]
    got = C.reply(messages)
    assert got and 'Grande' in got['response'].split('because')[0]


def test_example_without_numbers_reuses_the_explanations_numbers():
    text = "Interest is the price of borrowing. At 6%, a $200 balance grows by about $12 in a year."
    out = D._example_from(text)
    assert out and '$200' in out and '6%' in out and 'After 3 years' in out


def test_shorter_example_keeps_the_users_numbers():
    base = ("Example: $800 at 5% a year for 2 years, with the interest added each year:\n\n"
            "- Year 1: $800 earns $40, so you have $840.\n- Year 2: $840 earns $42, so you have $882.\n\n"
            "After 2 years you have $882. Without compounding you would have $880.")
    out = D.enforce(base, [('max_sentences', 2)], '', '')
    assert '$800' in out and '$882' in out


def test_loan_example_without_a_term_does_not_assume_a_mortgage():
    out = D._loan_example("$2,500 at 18%")
    assert '25 years' not in out and 'Over how long' in out


def test_simpler_text_is_actually_simpler():
    text = ("Antibodies are proteins made by the immune system that recognise a particular germ and help remove it, "
            "and the body keeps memory cells so it can respond faster next time.")
    out = D._simplify(text, keep=6)
    assert 'immune system' not in out and 'recognise' not in out and len(out.split('. ')) >= 2
