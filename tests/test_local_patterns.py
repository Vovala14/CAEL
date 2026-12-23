"""Test conversational transfer through the normal chat entry point."""

import pytest
from test_reply_completion import chat as chat, converse

ASK = "Dawn takes 12 minutes. Sky takes 40 minutes. Which is snappiest?"
NEW = "Jet takes 50 minutes, Lake takes 15 minutes and Ivy takes 20 minutes. Pick the snappiest."
FIRST = "Zig banks 6 runes. Fen banks 18 runes. Who is the bluest?"
NEXT = "Pit banks 33 runes; Ash banks 2 runes. Choose the bluest."


@pytest.mark.parametrize(
    "question,teaching,next_turn,name",
    [
        (ASK, "Less time.", NEW, "Lake"),
        (ASK, "I mean the longer one.", NEW, "Jet"),
        (FIRST, "Higher.", NEXT, "Pit"),
        (FIRST, "Fewer runes.", NEXT, "Ash"),
    ],
)
def test_transfer(chat, question, teaching, next_turn, name):
    a, b, c = converse(chat, [question, teaching, next_turn])
    assert "?" in a["response"] and "choose " not in a["response"].lower()
    assert "choose " in b["response"]
    assert "choose " + name in c["response"], c["response"]


def test_learning_boundary(chat):
    a = converse(
        chat, [FIRST, "Higher.", NEXT, "Actually, Ash banks 45 runes.", "Why?"]
    )
    assert "Ash" in a[-1]["response"] and "45 runes" in a[-1]["response"]
    assert "bluest" in a[-1]["response"].lower()
    for changed in [NEXT.replace("runes", "coins"), NEXT.replace("banks", "loses")]:
        reply = converse(chat, [FIRST, "Higher.", changed])[-1]["response"]
        assert "?" in reply and "choose Pit" not in reply
    assert "?" in converse(chat, [NEXT])[0]["response"]


def test_feedback(chat):
    seq = converse(chat, [ASK, "Dawn.", "Yes.", NEW])
    assert "?" in seq[1]["response"] and "shorter" in seq[1]["response"].lower()
    assert "choose Lake" in seq[-1]["response"]


@pytest.mark.parametrize(
    "question,required",
    [
        (
            "Tea takes 40 minutes. Jam takes 50 minutes. Oat takes an hour. Pick the slowest.",
            ["choose Oat", "an hour"],
        ),
        (
            "Oak weighs two kilograms. Elm weighs 1500 g. Which weighs least?",
            ["choose Elm", "1500 g"],
        ),
        (
            "Vera takes forty-five minutes and Lin takes an hour. Which is quicker?",
            ["choose Vera", "forty-five minutes"],
        ),
        (
            "Beam takes 40 minutes. Elm takes 50 minutes. Wave takes a while. Pick the slowest.",
            ["Wave", "?"],
        ),
    ],
)
def test_inventory(chat, question, required):
    reply = converse(chat, [question])[-1]["response"]
    assert all(s in reply for s in required), reply


def test_missing_then_supplied(chat):
    replies = converse(
        chat,
        [
            "Rain takes 24 minutes. Cloud takes 35 minutes. Snow takes a while. Pick the fastest.",
            "A quarter of an hour.",
        ],
    )
    assert "Snow" in replies[0]["response"] and "?" in replies[0]["response"]
    assert (
        "choose Snow" in replies[1]["response"] and "quarter" in replies[1]["response"]
    )


def test_never_learn_from_rejection(chat):
    replies = converse(chat, [ASK, "Sky.", "No.", NEW])
    assert (
        "?" in replies[-1]["response"] and "choose Jet" not in replies[-1]["response"]
    )


def test_open_slot_and_reversal(chat):
    first = "Eel has 7 marbles. Carp has 5 marbles. Which is the zorple?"
    last = "Choose the zorple one. Pip has 13 marbles. Dawn has 22 marbles."
    a, b, c, d, e = converse(
        chat, [first, "Higher.", last, "Actually, zorple means fewer.", first]
    )
    assert "zorple" in a["response"] and "?" in a["response"]
    for reply, name in zip([b, c, d, e], ["Eel", "Dawn", "Pip", "Carp"]):
        assert "choose " + name in reply["response"], reply["response"]


def test_tie_does_not_teach(chat):
    replies = converse(chat, [ASK.replace("40", "12"), "Sky.", NEW])
    assert (
        "?" in replies[-1]["response"] and "choose Jet" not in replies[-1]["response"]
    )


def test_reported_question_is_not_a_request(chat):
    reply = converse(
        chat, ["Elm weighs 2 kg. Oak weighs 1 kg. Sam asked which weighs least."]
    )[0]
    assert reply["route"] != "chat/local-decide"


@pytest.mark.parametrize(
    "ask",
    [
        "Show me the bluest.",
        "Can you identify the bluest?",
        "I want the bluest option.",
    ],
)
def test_general_request(chat, ask):
    last = "Pit banks 33 runes; Ash banks 2 runes. " + ask
    reply = converse(chat, [FIRST, "Higher.", last])[-1]["response"]
    assert "choose Pit" in reply and "33 runes" in reply


@pytest.mark.parametrize(
    "remark",
    [
        "My neighbor liked the bluest.",
        "Define bluest.",
        "Sam asked which is the bluest.",
    ],
)
def test_mention(chat, remark):
    last = "Pit banks 33 runes; Ash banks 2 runes. " + remark
    assert converse(chat, [FIRST, "Higher.", last])[-1]["route"] != "chat/local-decide"


def test_mixed_quantity(chat):
    text = "Lime takes an hour and a half. Sky takes 80 minutes. Which is the longest?"
    reply = converse(chat, [text])[-1]["response"]
    assert (
        "choose Lime" in reply
        and "90 vs 80 minutes" in reply
        and "an hour and a half" in reply
    )
