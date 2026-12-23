"""Visible edits to standalone messages."""

import pytest
from test_reply_completion import chat as chat, converse

ASK = "How do I tell Kai that our rehearsal is on Tuesday at 4 pm in Studio 8?"


@pytest.mark.parametrize(
    "edit,day,clock",
    [
        ("Push it back an hour.", "Tuesday", "5 pm"),
        ("Can we bring it forward by thirty minutes?", "Tuesday", "3:30 pm"),
        ("Scratch Tuesday, Friday works better.", "Friday", "4 pm"),
        ("Move it two days earlier.", "Sunday", "4 pm"),
    ],
)
def test_relative(chat, edit, day, clock):
    answer = converse(chat, [ASK, edit])[-1]["response"]
    assert answer == f"Hi Kai, our rehearsal is on {day} at {clock} in Studio 8."


def test_late_is_a_message(chat):
    answer = converse(chat, ["Could you let Lila know that I am running ten minutes late?"])[0]
    assert answer["response"] == "Hi Lila, I am running ten minutes late."


def test_rollover(chat):
    replies = converse(
        chat,
        [
            "Tell Ana that the bus leaves Sunday at 11:50 pm.",
            "Make it 20 minutes later.",
            "Actually Thursday instead.",
        ],
    )
    assert replies[1]["response"] == "Hi Ana, the bus leaves Monday at 12:10 am."
    assert replies[2]["response"] == "Hi Ana, the bus leaves Thursday at 12:10 am."


def test_ambiguous(chat):
    reply = converse(
        chat, ["Tell Jordan that the doors open at 3 pm and close at 7 pm.", "Move it an hour later."]
    )[-1]
    assert "which time" in reply["response"].lower() and "?" in reply["response"]


def test_topic_change(chat):
    answer = converse(chat, [ASK, "How much is 45 times 9?"])[-1]["response"]
    assert "405" in answer and "Kai" not in answer


def test_let_me_know_is_not_a_recipient():
    from cael_unified.message_tasks import message_relation
    assert message_relation("Please let me know what time it is") is None
    assert message_relation("Let us know how it works") is None


def test_postpone(chat):
    reply = converse(chat, [ASK, "Postpone it by 45 minutes."])[-1]
    assert "4:45 pm" in reply["response"]
