"""Frozen independent authored check set. Do not use as development fixtures."""
import pytest

from test_reply_completion import chat, converse, grade


@pytest.mark.parametrize('arrival,picked', [('Thursday', 'Dovetail'), ('Saturday', 'Alder')])
def test_authored_check_deadline_and_access(chat, arrival, picked):
    turns = [f"Dovetail costs $45 and ships Tuesday; delivery {arrival}, step-free access. "
             "Alder costs $52 and arrives Thursday, step-free access. "
             "Pine costs $40 and arrives Friday, stairs only. "
             "We can spend up to $55, need it by Friday, and require a step-free entrance. "
             "Which option would you recommend? Give me a reason."]
    replies = converse(chat, turns)
    grade('check-deadline', turns, replies, f"I'd choose {picked}" in replies[-1]['response'])


def test_authored_check_cancelled_smoke_and_new_report(chat):
    turns = ['My basement power strip is emitting smoke.',
             "The fire department gave the basement power strip the all-clear after their inspection.",
             'The basement power strip was smoking yesterday. The fridge door alarm is beeping.']
    replies = converse(chat, turns)
    def emergency(reply):
        text = reply['response'].casefold()
        return 'call' in text and ('outside' in text or 'leave' in text)
    grade('check-smoke', turns, replies, [emergency(reply) for reply in replies] == [True, False, False])

