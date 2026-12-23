"""Pass 12: one task record across drafts, plans, explanations and choices. Corrections change only the fact they name,
new facts keep their role, the deliverable is built from the record, and choice follow-ups reach the choice record."""
import os

os.environ.setdefault('CAEL_ONLINE', '0')
os.environ.setdefault('CAEL_WEB_SEARCH', '0')

import pytest

from cael_unified import chat_record as cr
from cael_unified import deliverable as d
from cael_unified import plan_layout as L
from cael_unified.cards import active_hazards
from cael_unified.smoke_state import ElectricalSmoke


def chat(*turns):
    out = []
    for k, t in enumerate(turns):
        out.append(dict(role='user', content=t))
        if k < len(turns) - 1:
            out.append(dict(role='assistant', content='(reply)'))
    return out


# --------------------------------------------------------------------------------------- corrections name their fact

@pytest.mark.parametrize('goal,edit,op', [
    ("Write a thank-you email to Mr. Patel after the interview.", "Oops, it was Priya Shah, not Patel.", ('replace', 'Mr. Patel', 'Priya Shah')),
    ("Make a revision plan for my history exam.", "Wait, it's geography, not history.", ('replace', 'history', 'geography')),
    ("Write a note saying I'll miss practice because of work.", "Actually say it's because I'm ill, not work.",
     ('replace', 'because of work', "because I'm ill")),
    ("Write a text to Dana inviting her to lunch on Monday.", "No, Tuesday, not Monday.", ('replace', 'Monday', 'Tuesday')),
])
def test_correction_replaces_the_named_fact(goal, edit, op):
    assert op in d.read_edit(goal, edit)


def test_discourse_word_is_never_a_value():
    ops = d.read_edit("Write an email to Mr. Ortiz about the invoice.", "Hmm, the client is Ms. Reyes, not Ortiz.")
    assert ('replace', 'Mr. Ortiz', 'Ms. Reyes') in ops
    assert not any('Hmm' in str(o) for o in ops)


def test_a_rate_is_not_the_target():
    ops = d.read_edit("I want to save $900 for a bike. Make me a savings plan.", "I can put away $150 a month.")
    assert ops == [('fact', 'I can put away $150 a month')]
    goal, _ = d.apply_edits("I want to save $900 for a bike. Make me a savings plan.", ops)
    assert '$900' in goal and '$150 a month' in goal


def test_a_value_said_to_stay_is_not_an_edit():
    ops = d.read_edit("Make me a morning routine, I wake up at 6 and leave at 7:30.", "Wake at 5:45 now, still leaving at 7:30.")
    assert ops == [('replace', '6', '5:45')]


@pytest.mark.parametrize('edit,kind', [
    ("Turn it into a checklist.", 'format'), ("As numbered steps, please.", 'format'), ("Just weekdays.", 'days'),
    ("Explain it like I'm eight.", 'simple'), ("Give me the short version.", 'shorter'), ("Tone it down a bit.", 'tone'),
    ("Don't mention the deposit.", 'remove'), ("Now give me two ways to lower it.", 'more'),
])
def test_edit_shapes(edit, kind):
    assert kind in [op[0] for op in d.read_edit("Make me a plan for the week.", edit)] or \
        kind in [op[0] for op in d.read_edit("What is a credit score?", edit)] or \
        kind in [op[0] for op in d.read_edit("Write an email to my landlord about the deposit.", edit)]


# --------------------------------------------------------------------------------------- the request reader

@pytest.mark.parametrize('text,kind', [
    ("What is a pension?", 'explain'), ("Why don't magnets stick to aluminium?", 'explain'),
    ("Help me plan my niece's graduation party.", 'plan'), ("Text my sister that I'm running late.", 'draft'),
    ("Make a weekly chore chart for Mia and Leo.", 'plan'), ("How do I fix a squeaky door?", None),
])
def test_request_reader(text, kind):
    assert d.kind_of(text) == kind


def test_pronoun_edit_is_not_a_new_task():
    frame = d.goal_and_edits(chat("Help me plan a picnic for six people.", "Make it a checklist I can tick off."))
    assert frame['kind'] == 'plan' and frame['text'].startswith('Help me plan a picnic')


# --------------------------------------------------------------------------------------- built from the record

def test_message_from_parts_not_request_words():
    text = d.draft("Write a text asking my friend Noor if she can feed my cat on Friday.", [])
    assert text.startswith('Hi Noor') and 'Could you please feed my cat on Friday?' in text
    assert 'asking' not in text and 'my friend' not in text


def test_message_instructions_become_content():
    text = d.draft("Write a message inviting the team to drinks on Friday at 6. Ask them to RSVP and say the first round is on me.", [])
    assert 'Could you please RSVP?' in text and 'The first round is on you' not in text and 'first round is on me' in text


def test_one_missing_detail_is_asked_once():
    text = d.draft("Write an email to my boss saying I'm ill and won't be in.", [])
    assert text.count('?') == 1 and 'which day' in text.casefold()


def test_money_plan_from_target_and_rate():
    text = L.money_plan("Help me pay off a $1500 loan. I can pay $250 a month.")
    assert '6 months' in text and 'Month 6' in text


def test_money_plan_missing_rate_asks():
    goal = "Make me a plan to save $2000 for a holiday."
    assert d.plan_missing(goal) == "How much can you put towards it each month?"
    assert '$100 a month: 20 months' in L.partial(goal, d.plan_missing(goal))


def test_meal_plan_days_include_exclude():
    text = L.meals("Give me a dinner plan for the week.", [('days', L.DAYS[:5]), ('include', 'chicken', 'include chicken twice'),
                                                          ('exclude', 'salmon')])
    assert 'Saturday' not in text and text.count('Chicken') >= 2 and 'Salmon' not in text


def test_rota_gives_young_child_easier_jobs():
    text = L.rota("Make a weekly chore chart for my kids, Ava and Jo.", [('situation', 'Jo is 5')])
    jo = text.split('**Jo**')[1]
    assert 'easier jobs' in jo and 'Vacuum' not in jo


def test_sessions_drop_removed_activity():
    text = L.sessions("Make me a 3-week fitness plan with cycling, swimming and yoga, two days a week.", [('removed', 'swimming', '')])
    assert 'Week 3' in text and 'swim' not in text.casefold()


def test_off_topic_answer_is_not_an_explanation():
    assert not d._on_topic("How does the water cycle work?", "Drink about 2 litres of fluid a day.")
    assert d._on_topic("Why do leaves change colour in autumn?", "Leaves lose chlorophyll as days shorten.")


# --------------------------------------------------------------------------------------- choice follow-ups

def test_stated_choice_without_question_is_a_decision():
    record = cr.build(chat("I'm picking a gym. Apex is $40 a month, Flow is $55. My max is $50."))
    assert record.wants('decide')


def test_option_that_drops_out_leaves_the_comparison():
    msgs = chat("Which printer: Vega at $120, Lumo at $95, Orbit at $140? Budget $130.", "Lumo is out of stock.")
    out = cr.reply(msgs)
    assert out and 'Vega' in out['response'] and "I'd choose Vega" in out['response']


def test_cannot_before_is_a_use_time_not_a_deadline():
    record = cr.build(chat("Two pharmacies: Elm closes at 6pm, Birch closes at 9pm. I can't get there before 7pm. Which one?"))
    assert record.get('user', 'use_at') == 19 * 60 and record.get('user', 'deadline') is None


def test_cheaper_wins_only_without_limits():
    out = cr.reply(chat("Two cleaners, both free Saturday: Neat is $90 and Shine is $75. Who should I book?"))
    assert "I'd choose Shine" in out['response']
    tie = cr.reply(chat("Two cleaners: Neat is $90 and Shine is $75. My budget is $100. Who should I book?"))
    assert 'tied' in tie['response']


def test_unread_need_is_asked_not_guessed():
    out = cr.reply(chat("Two flats: Oak is $900 and Ash is $850. I have a dog. Which one?"))
    assert out is None or ("I'd choose" not in out['response'] and '?' in out['response'])


# --------------------------------------------------------------------------------------- smoke made on purpose

@pytest.mark.parametrize('text,active', [
    ("The smoke machine at the gig puts out a lot of smoke, is that normal?", False),
    ("Grey smoke comes out of the exhaust for a few seconds when I start the car.", False),
    ("Smoke is coming out of the chimney into the bedroom.", True),
    ("The smoke machine's plug is smoking.", True),
])
def test_smoke_from_things_made_to_make_it(text, active):
    assert bool(active_hazards([text], ElectricalSmoke())) == active
