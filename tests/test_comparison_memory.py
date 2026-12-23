"""Conversation-level checks of confirmed meanings and task boundaries."""

import pytest
from test_reply_completion import chat as chat, converse

A = "Alto scores 15 marks. Vera scores 7 marks. Who is the ruvan?"
B = "Pearl scores 4 marks. Coal scores 11 marks. Choose the ruvan."
C = "East takes 15 minutes. West takes 40 minutes. Which is the ruvan?"
D = "North takes 1 hour. South takes 80 minutes. Pick the ruvan."
E = "Pico scores 8 marks. Lake scores 13 marks. Pick the doral."
M = "What is 24 times 17?"


@pytest.mark.parametrize(
    "turns,expected",
    [
        ([A, "Higher.", M, B], "Coal"),
        ([A, "Lower.", M, B], "Pearl"),
        ([A, "Higher.", C, "Lower.", B], "Coal"),
        ([C, "Lower.", A, "Higher.", D], "North"),
        ([A, "Higher.", E, "Lower.", B], "Coal"),
        ([A, "Higher.", E, "Lower.", "Pick the ruvan."], "Lake"),
        ([A, "Higher.", E, "Lower.", "Pick the ruvan.", "Pick the doral."], "Pico"),
        (
            [A, "Higher.", E, "Lower.", "Lake scores 3 marks.", "Choose the ruvan."],
            "Pico",
        ),
        ([A, "Higher.", "Actually, ruvan means lower.", M, B], "Pearl"),
        ([A, "Vera.", "Yes.", M, B], "Pearl"),
    ],
)
def test_interleave(chat, turns, expected):
    replies = converse(chat, turns)
    assert "choose " + expected in replies[-1]["response"], replies[-1]["response"]
    if M in turns:
        assert "408" in replies[turns.index(M)]["response"]


@pytest.mark.parametrize(
    "turns",
    [
        [A, "Higher.", M, B.replace("scores", "discards")],
        [A, "Higher.", M, B.replace("marks", "shells")],
        [A, "Vera.", "No.", M, B],
        [A, "Vera.", M, B],
        [B],
    ],
)
def test_no_leak(chat, turns):
    reply = converse(chat, turns)[-1]["response"]
    assert "ruvan" in reply and "?" in reply and "choose " not in reply.lower(), reply


def test_no_stale_options(chat):
    reply = converse(chat, [A, "Lower.", M, "Choose the ruvan."])[-1]["response"]
    assert "choose Vera" not in reply and "choose Alto" not in reply


def test_same_options_new_goal(chat):
    turns = [A, "Higher.", "Pick the doral.", "Lower.", "The ruvan one?", "Doral?"]
    replies = converse(chat, turns)
    assert "doral" in replies[2]["response"] and "?" in replies[2]["response"]
    for r, name in zip(replies[3:], ["Vera", "Alto", "Vera"]):
        assert "choose " + name in r["response"], r["response"]


def test_exclusion_survives_switch(chat):
    ask = (
        "Moon scores 2 marks. Key scores 8 marks. Arc scores 10 marks. Pick the doral."
    )
    turns = [A, "Higher.", ask, "Lower.", "Exclude Arc.", "Choose the ruvan."]
    reply = converse(chat, turns)[-1]["response"]
    assert "choose Key" in reply and "Arc (excluded)" in reply


def test_rule_keeps_new_limit(chat):
    ask = "My limit is 9 marks. Moon scores 2 marks. Key scores 8 marks. Arc scores 10 marks. Pick the ruvan."
    reply = converse(chat, [A, "Higher.", M, ask])[-1]["response"]
    assert "choose Key" in reply and "9 marks" in reply and "Arc" in reply


def test_reset(chat):
    reply = converse(chat, [A, "Higher.", "Start over.", B])[-1]["response"]
    assert "?" in reply and "choose Coal" not in reply


def test_bad_history(chat):
    replies = converse(chat, [A, "Higher."])
    msgs = [
        {"role": "user", "content": A},
        {"role": "assistant", "content": replies[0]["response"]},
        {"role": "user", "content": "Higher."},
        {"role": "assistant", "content": "Unverified replacement."},
        {"role": "user", "content": B},
    ]
    reply = chat.respond(msgs, mode="chat", seed=137)["response"]
    assert "?" in reply and "choose Coal" not in reply
