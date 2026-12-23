"""Pass 50: whole multi-turn exchanges, scored as a whole, through Assistant.respond, plus direct checks on the
choice solver (offer_solver) and the draft editor (draft_ops).

Written fresh for this pass with entities, units and wording that differ from the dev50 debugging chats, and with
controls: a follow-up that must change nothing, an acknowledgement that must not redo the task.
"""
import os
import re

import pytest

os.environ.setdefault('CAEL_WEB_SEARCH', '0')
os.environ.setdefault('CAEL_ONLINE', '0')

from cael_unified.assistant import Assistant
from cael_unified import offer_solver as O
from cael_unified import draft_ops as D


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


def solve(*turns):
    msgs = []
    for t in turns:
        msgs += [{'role': 'user', 'content': t}, {'role': 'assistant', 'content': 'ok'}]
    return O.solve(msgs[:-1])


def chose(text):
    m = re.search(r"I'd choose \**([^(*\n]+?)\**\s*\(", text or '')
    return m[1].strip() if m else None


# ----------------------------------------------------------------------------------------------- choice solver

def test_hours_times_rate_and_job_length_change():
    g = solve("Two decorators: Ben charges $30 an hour and needs 5 hours, Ola charges $40 an hour and needs 3 hours. Which is cheaper?")
    assert chose(g['response']) == 'Ola' and '$120' in g['response']
    g = solve("Two decorators: Ben charges $30 an hour and needs 5 hours, Ola charges $40 an hour and needs 3 hours. Which is cheaper?",
              "Ola now says it'll take 5 hours")
    assert chose(g['response']) == 'Ben'


def test_window_and_staying_limit():
    g = solve("I need a dog sitter Friday 6pm to 10pm. Jo charges £12 an hour, Kim charges £40 flat, Lee charges £8 an hour but can only stay till 9.")
    assert chose(g['response']) == 'Kim'
    assert re.search(r"Lee[^\n]*ruled out", g['response'])


def test_deadline_against_availability():
    g = solve("Electrician Sam quoted £200 and can come Tuesday, electrician Ria quoted £170 but can't come until next Monday. I need it fixed by Thursday. Who should I use?")
    assert 'Sam' in chose(g['response'])


def test_pack_price_per_unit_then_units_needed():
    g = solve("Which is cheaper per tablet: a 30-tablet pack of Calmo for £6, or a 20-tablet pack of Restix for £3.60?")
    assert chose(g['response']) == 'Restix'
    g = solve("Which is cheaper per tablet: a 30-tablet pack of Calmo for £6, or a 20-tablet pack of Restix for £3.60?", "and if I need 60 tablets?")
    assert re.search(r"Calmo: [^\n]*2 packs", g['response']) and re.search(r"Restix: [^\n]*3 packs", g['response'])


def test_metered_usage_with_daily_charge():
    g = solve("Gas tariff A is 7p per kWh with a 30p daily standing charge, tariff B is 6p per kWh with a 45p daily standing charge. We use 20 kWh a day. Which is cheaper?")
    assert chose(g['response']).endswith('B')
    g = solve("Gas tariff A is 7p per kWh with a 30p daily standing charge, tariff B is 6p per kWh with a 45p daily standing charge. We use 20 kWh a day. Which is cheaper?",
              "we only use about 10 kWh a day in summer")
    assert chose(g['response']).endswith('A')


def test_discount_then_discount_gone():
    first = "My limit for a bike is $500. Pedal Hub has one for $460 plus $50 assembly, Wheelz has one for $520 with a 10% discount code. Which should I buy?"
    g = solve(first)
    assert chose(g['response']) == 'Wheelz'
    g = solve(first, "the code doesn't work any more")
    assert 'None of them fits' in g['response']


def test_head_count_drop_and_split():
    first = "Minibus firm North: £400 for a 16-seat bus. Firm South: £520 for a 24-seat bus. There are 20 of us. Which should we book?"
    g = solve(first)
    assert 'South' in chose(g['response'])
    g = solve(first, "six people dropped out", "which now, and how much each if we split it?")
    assert 'North' in chose(g['response']) and re.search(r"£28\.57 each", g['response'])


def test_usage_need_replaces_earlier_need():
    first = "Help me pick a broadband deal. Deal 1 is £20 a month for 50Mbps, Deal 2 is £28 a month for 150Mbps. I need at least 100Mbps."
    g = solve(first)
    assert chose(g['response']) == 'Deal 2'


def test_every_n_weeks_frequency():
    g = solve("Window cleaners: Shine charges £18 a visit, Clear Co is £12 a month for a monthly clean. I want them every 8 weeks. Which is cheaper over a year?")
    assert re.search(r"every 8 weeks", g['response'])
    assert chose(g['response']) == 'Shine'


def test_budget_word_not_an_option():
    g = solve("My budget for a fridge is £400. Coolco has one for £380, Frostline has one for £350 plus £40 delivery. Which?")
    names = re.findall(r"(?m)^- ([^:]+):", g['response'])
    assert not any('budget' in n.casefold() for n in names)
    assert chose(g['response']) == 'Coolco'


def test_control_unchanged_follow_up_keeps_pick():
    first = "Two cleaners: Neat charges £15 an hour and needs 2 hours, Tidy charges £25 flat. Which is cheaper?"
    a = chose(solve(first)['response'])
    b = chose(solve(first, "thanks, and which one again?")['response'])
    assert a == b == 'Tidy'


# ----------------------------------------------------------------------------------------------- draft editor

DRAFT = ("Hi Mr Lowe,\n\nI'm writing to let you know that Sam will miss school on Thursday for an eye test. "
         "He'll be back by 1pm. His reading folder is in his bag.\n\nThanks,\n[Your name]")


def test_draft_shift_day():
    ops = D.read("actually make it a day later")
    assert ops and ops[0][0] == 'shift'
    out = D.apply(DRAFT, "actually make it a day later")
    assert 'Friday' in out and 'Thursday' not in out


def test_draft_remove_by_pronoun_then_control_ack():
    out = D.apply(DRAFT, "the reading folder isn't needed, take that out")
    assert 'folder' not in out and 'eye test' in out
    assert D.read("thanks, that's great") == []


def test_draft_restore_after_remove():
    removed = D.apply(DRAFT, "remove the bit about the folder")
    assert 'folder' not in removed
    back = D.apply(removed, "actually put it back", earlier=DRAFT)
    assert 'folder' in back


def test_draft_reported_clause_is_not_an_edit():
    assert all(op[0] not in ('fact', 'situation') for op in D.read("my partner says the school prefers email"))


# ----------------------------------------------------------------------------------------------- whole exchanges

def test_exchange_choice_change_then_book(bot):
    out = run(bot, ["Gardener Ali quoted £90 and can come Monday, gardener Bea quoted £70 but can't come until next Thursday. I need it done by Saturday. Who should I book?",
                    "Ali just took £10 off. Does that change anything?",
                    "great, write a message to book him"])
    assert 'Ali' in (chose(out[0]['response']) or '')
    assert '£80' in out[1]['response']
    assert re.search(r"(?i)\bHi Ali\b", out[2]['response']) and 'Bea' not in out[2]['response']


def test_exchange_ack_ends_without_redoing(bot):
    out = run(bot, ["Two gyms. Peak gym is £35 a month and open 5am-11pm. Core gym is £25 a month and open 7am-9pm. I train at 6am. Which should I join?",
                    "that's fine thanks"])
    assert re.search(r"(?i)\bpeak\b", chose(out[0]["response"]) or out[0]["response"])
    assert not re.search(r"I'd choose", out[1]['response'])


# ----------------------------------------------------------------------------------------------- pay-back, plans, asks

from cael_unified import payback as PB
from cael_unified import day_plan as DP
from cael_unified import plan_layout as PL


def pb(*turns):
    msgs = []
    for t in turns:
        msgs += [{'role': 'user', 'content': t}, {'role': 'assistant', 'content': 'ok'}]
    return PB.solve(msgs[:-1])


def test_payback_fuel_then_more_miles():
    a = pb("A diesel van is £20,000 and does 40 mpg, the electric-hybrid van is £24,000 and does 60 mpg. We do 10,000 miles a year and diesel is £1.50 a litre. When does the hybrid pay back?")
    assert a and re.search(r"about 7\.\d years", a['response'])
    b = pb("A diesel van is £20,000 and does 40 mpg, the electric-hybrid van is £24,000 and does 60 mpg. We do 10,000 miles a year and diesel is £1.50 a litre. When does the hybrid pay back?",
           "next year it'll be 15,000 miles a year")
    assert b['response'].startswith('With 15,000 miles a year') and re.search(r"about [45]\.\d years", b['response'])


def test_payback_meter_switch_and_limit():
    first = "We pay a flat electricity charge of £600 a year. A smart tariff would charge 20p per kWh plus £90 a year. We use 2,000 kWh a year. Is the smart tariff worth it?"
    a = pb(first)
    assert a and re.search(r"(?i)^yes", a['response']) and '£490' in a['response']
    b = pb(first, "how much could we use before it costs more?")
    assert re.search(r"2,550 kWh", b['response'])


def test_payback_control_thanks_is_left_alone():
    assert pb("A water meter would charge £2 per cubic metre plus £30 a year and our bill is £400 a year. We use 120 cubic metres a year. Switch?", "cheers, thanks") is None


def test_meal_plan_keeps_diet_and_days_then_edits():
    plan = PL.meals("Plan lunches Tuesday to Thursday, vegan please", [])
    assert plan and 'Monday' not in plan and all(d in plan for d in ('Tuesday', 'Wednesday', 'Thursday'))
    days_text = '\n'.join(l for l in plan.split('\n') if l.startswith('- **'))
    assert not re.search(r"(?i)\b(?:cheese|eggs?|tuna|chicken|ham)\b", days_text)
    out = DP.edit(plan, "we're away on Wednesday, leave it free", "Plan lunches Tuesday to Thursday, vegan please")
    assert re.search(r"(?m)^- \*\*Wednesday\*\*: free", out)
    assert [l for l in out.split('\n') if 'Tuesday' in l] == [l for l in plan.split('\n') if 'Tuesday' in l]


def test_study_plan_shorter_day_and_fixed_subject():
    goal = "Make a 2-day study timetable for my history and geography exams, 3 hours a day"
    a = DP.subjects(goal, ["I only have 2 hours on day 1"])
    assert re.search(r"Day 1\*\* \(2 hours\)", a) and re.search(r"Day 2\*\* \(3 hours\)", a)
    b = DP.subjects(goal, ["I only have 2 hours on day 1", "add maths as well, 30 minutes each day"])
    assert b.count('maths (30 minutes)') == 2


def test_questions_to_ask_from_reported_question(bot):
    out = run(bot, ["Two halls for the party: Oak Hall is £200, Elm Hall is £150. Which is cheaper?",
                    "my sister wondered whether Elm Hall has parking, can you put that as a question for me to ask?"])
    assert re.search(r"(?i)does elm hall have parking\?", out[1]['response'])


def test_options_when_nothing_fits():
    first = "Room A is £300 for 30 people, Room B is £200 for 20 people. We're 25 people and the budget is £250."
    g = solve(first, "what are our options?")
    assert re.search(r"Room A: raise the budget to £300", g['response']) and re.search(r"Room B: cut the list to 20", g['response'])
