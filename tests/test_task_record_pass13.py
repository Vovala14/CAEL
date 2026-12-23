"""Pass 13: readers keep options, limits, measurements, participants and edits by role; smoke is read by sense, source,
denial and state. These check recorded state as well as text, with wording not taken from any evaluation set."""
import os

os.environ.setdefault('CAEL_ONLINE', '0')
os.environ.setdefault('CAEL_WEB_SEARCH', '0')

import pytest  # noqa: E402

from cael_unified import chat_record, deliverable as d, plan_layout as L, smoke_incident  # noqa: E402


def users(*turns):
    out = []
    for t in turns:
        out += [dict(role='user', content=t), dict(role='assistant', content='ok')]
    return out[:-1]


def test_unit_after_number_is_not_an_option():
    r = chat_record.build(users("Kinto has 50GB for $20 and Ralo has 100GB for $30. Which?"))
    assert set(r.options) == {'Kinto', 'Ralo'}


def test_measured_need_rules_out_smaller_option():
    r = chat_record.build(users("Tarn offers 2TB for $8 a month, Vell offers 5TB for $12. We store about 3TB and can pay up to $15. Which?"))
    assert 'Tarn' in r.gone and r.options == ['Vell']


def test_need_met_by_both_keeps_tie_contract():
    reply = chat_record.reply(users("Tarn offers 2TB for $8 a month, Vell offers 5TB for $12. We store about 1TB and can pay up to $15. Which?"))
    assert reply and 'tied' in reply['response']


@pytest.mark.parametrize('text, seats', [
    ("Ferry or bus? The Wave seats 4 for $30, the Gull seats 9 for $55. There are five of us. Which?", 5),
    ("Two vans: Ox seats 6 for $90, Elk seats 12 for $140. Four adults and three kids are going. Which one?", 7),
])
def test_head_count_in_words_and_sums(text, seats):
    assert chat_record.build(users(text)).get('user', 'seats') == seats


def test_head_count_grows_by_more():
    r = chat_record.build(users("Ox seats 6 for $90, Elk seats 12 for $140. We are 5. Which one?", "Two more friends are joining."))
    assert r.get('user', 'seats') == 7


def test_opening_time_and_bare_use_time():
    reply = chat_record.reply(users("Swim at Delta Pool for $5, opens 7am, or Kelp Baths for $8, opens 6am. I swim at 6:30 before work. Which?"))
    assert reply and "I'd choose Kelp Baths" in reply['response']


def test_option_drops_out_with_contraction():
    r = chat_record.build(users("Rowan is $40 and Birch is $35. Budget $50. Which?", "Birch emailed, they're booked up."))
    assert 'Birch' in r.gone


def test_verb_form_message_and_recipient_edit():
    goal = "Email my coach that I'll miss Thursday's session."
    assert d.parse_message(goal)['role'] == 'coach'
    ops = d.read_edit(goal, "Send it to my manager Lena instead.")
    assert ('recipient', 'my manager Lena') in ops
    text = d.draft(*d.apply_edits(goal, ops))
    assert 'Lena' in text and 'Thursday' in text


def test_third_person_pronoun_kept():
    text = d.draft("Write a note to my son's coach Mr. Dale saying he'll be late on Monday.", [])
    assert 'My son will be late' in text


def test_reason_correction_and_article():
    goal = "Write a message to Ivy saying I'm late because of a flat tyre."
    ops = d.read_edit(goal, "Actually it's an accident on the road.")
    new, _ = d.apply_edits(goal, ops)
    assert 'an accident on the road' in new and 'tyre' not in new


def test_range_edit_moves_both_ends():
    goal = "Write a note to Ana that I'm away from the 4th to the 9th."
    new, _ = d.apply_edits(goal, d.read_edit(goal, "Now it's the 6th to the 11th."))
    assert '6th' in new and '11th' in new and '4th' not in new and '9th' not in new


def test_duration_units_are_one_field():
    goal = "Plan a garden tidy-up, I have 2 hours."
    assert d.read_edit(goal, "Only 45 minutes now.") == [('replace', '2 hours', '45 minutes')]


def test_worked_interest_uses_term():
    assert '$1,331' in d._interest_example('$1,000 at 10% for 3 years')
    assert '$1,210' in d._interest_example('$1,000 at 10% for 2 years')
    assert '$150' in d._interest_example('$500 at 10% for 3 years', simple=True)


def test_budget_split_and_menu_layouts():
    assert '$50 a person' in L.budget_split("A monthly food budget of $100 for 2 people.")
    assert 'vegan main' in L.menu("A dinner menu for 8, one is vegan.")


@pytest.mark.parametrize('turns, hazard', [
    (["I smoked some salmon last weekend, how long does it keep?"], False),
    (["My uncle smokes in the garden and the smell gets in. Ideas?"], False),
    (["The candle smoked a lot when I lit it, then settled. Normal?"], False),
    (["There's no smoke but the plug feels hot."], False),
    (["The fire pit is smoking a bit, is that the wood?"], False),
    (["Black smoke is pouring out of the vent in the hall."], True),
    (["The kettle smoked and stopped.", "Now it's smoking again."], True),
    (["The fireplace is pushing smoke into the lounge and we're coughing."], True),
])
def test_smoke_state(turns, hazard):
    assert smoke_incident.read(turns).hazard is hazard
