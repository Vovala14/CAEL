"""Pass 51: opening hours are a hard limit on a choice.

An option's hours ("open 7am to 9pm", "8am-6pm", "open till 11", "closes at 8pm", "24/7") are read and checked
against when the user goes ("I'd go at 10:30pm", "around 9pm", "I get there at 4pm"). Written with names, prices
and times that differ from the debugging chats, with controls where the time fits both options (price decides)
and where an unmarked time ("at 8") fits one reading.
"""
import os

import pytest

os.environ.setdefault('CAEL_WEB_SEARCH', '0')
os.environ.setdefault('CAEL_ONLINE', '0')

from cael_unified.assistant import Assistant
from cael_unified import offer_solver as O
from cael_unified import chat_record as C


@pytest.fixture(scope='module')
def bot():
    return Assistant()


def run(bot, turns):
    msgs, out = [], []
    for t in turns:
        msgs.append({'role': 'user', 'content': t})
        a = bot.respond(msgs)
        msgs.append({'role': 'assistant', 'content': a['response']})
        out.append(a['response'])
    return out


def pick(text):
    """The name the reply chooses, from "I'd choose X" / "That leaves X"."""
    import re
    m = re.search(r"(?i)(?:I'd choose|I'd go with|That leaves)\s+\**(?:the\s+)?([A-Z][\w ]*?)\**(?:\s*\(|\s+because|[.:,])", text)
    return m[1].strip().casefold() if m else None


def test_open_hours_reader():
    o = O.Offer(name='x', key='x', price=O.Fraction(1))
    assert O._open_hours("£40 a month, open 7am to 9pm", o) == (420, 1260)
    assert O._open_hours("£2 a cup, 7:30am-3pm", o) == (450, 900)
    assert O._open_hours("open round the clock", o) == (0, 1440)
    assert O._open_hours("closes at 8pm", o) == (None, 1200)
    assert O._open_hours("open till 11", o) == (None, 1380)
    assert O._open_hours("£30 a month, 3 classes a week", o) is None


def test_open_at():
    assert O._open_at((420, 1260), 1290) is False
    assert O._open_at((420, 1260), 600) is True
    assert O._open_at((0, 1440), 1410) is True
    assert O._open_at((None, 1380), 1320) is True
    assert O._open_at((1080, 1560), 60) is True          # open 6pm to 2am, at 1am


def test_record_bare_range_is_hours_not_arrival():
    assert C.open_from("£2 a cup, 7am-3pm") == 420
    assert C.open_until("£2 a cup, 7am-3pm") == 900
    assert '7am' not in C.without_hours("£2 a cup, 7am-3pm")
    assert C.open_until("delivers 9am-1pm slot") is None


def test_late_visit_rules_out_closed_option(bot):
    out = run(bot, ["Ironworks is £22 a month and open 7am to 9pm. Lift Lab is £35 a month and open 24/7. "
                    "I'd go at 10:30pm after my shift. Which should I join?",
                    "Why not Ironworks?"])
    assert pick(out[0]) == 'lift lab'
    assert '9' in out[1] and 'ironworks' in out[1].casefold()


def test_control_time_fits_both_price_decides(bot):
    out = run(bot, ["Ironworks is £22 a month and open 7am to 9pm. Lift Lab is £35 a month and open 24/7. "
                    "I'd go at 6pm. Which should I join?"])
    assert 'lift lab' not in (pick(out[0]) or '')
    assert 'ironworks' in out[0].casefold()


def test_closes_at_per_visit(bot):
    out = run(bot, ["Riverside court costs £6 a game and closes at 8pm. Hilltop court costs £8 a game and is open till 11. "
                    "We play after work, around 9pm. Which court?"])
    assert pick(out[0]) == 'hilltop court'


def test_bare_range_afternoon(bot):
    out = run(bot, ["Market bakery: £1.80 a roll, 6am-1pm. Corner deli: £2.40 a roll, 9am-7pm. "
                    "I usually get there at 3pm. Which one works for me?"])
    assert pick(out[0]) == 'corner deli'


def test_unmarked_time_one_reading_fits(bot):
    # "at 8" may be 8am or 8pm; both options are open at one reading, so price decides and nothing is ruled out
    out = run(bot, ["Ironworks is £22 a month and open 7am to 9pm. Lift Lab is £35 a month and open 24/7. "
                    "I'd go at 8. Which should I join?"])
    assert 'ruled out' not in out[0].casefold() or 'ironworks' not in out[0].casefold().split('ruled out')[1][:40]


def test_hours_changed_later(bot):
    first = ("Ironworks is £22 a month and open 7am to 9pm. Lift Lab is £35 a month and open 24/7. "
             "I'd go at 10:30pm after my shift. Which should I join?")
    out = run(bot, [first, "Ironworks is open until midnight from this week. Which one now?"])
    assert pick(out[0]) == 'lift lab'
    # both fit now: the reply is the tie wording, leaning to the cheaper one
    assert 'ironworks saves you £13' in out[1].casefold() and 'closes' not in out[1]
    out = run(bot, [first.replace('10:30pm', '8pm'), "Lift Lab shuts at 6pm these days, and Ironworks closes at 7pm now. Is either any good?"])
    said = out[1].replace(' pm', 'pm')
    assert 'closes at 7pm' in said and 'closes at 6pm' in said and 'meets the :' not in said


def test_delivery_window_is_not_opening_hours():
    assert O._open_hours("£30, delivers within 24 hours") is None
