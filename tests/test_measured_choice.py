"""Public chat, including unknown nouns and relations."""

import pytest
from test_reply_completion import chat as chat, converse

WEIGHT = "Pico weighs 850 g. Luna weighs 1.2 kg. Which should I carry if I want the lightest one?"
TIME = "Willow takes 90 minutes and Fir takes 2 hours. Which is quicker?"
COUNT = "Jin banks 18 zargs. Elle banks 24 zargs. Who has more?"


def test_preview_is_not_a_confirmed_edit(chat):
    replies = converse(
        chat,
        [
            TIME,
            "What if I want the longest instead?",
            "Actually, Fir takes 80 minutes.",
        ],
    )
    assert "choose Fir" in replies[1]["response"]
    assert (
        "choose Fir" in replies[2]["response"] and "shorter" in replies[2]["response"]
    )


def test_unit_abbreviation(chat):
    reply = converse(chat, ["Neo takes 240 ms. Law takes 1 second. Which is quicker?"])[
        0
    ]["response"]
    assert "choose Neo" in reply and "240 ms" in reply


@pytest.mark.parametrize(
    "turns,required,excluded",
    [
        ([WEIGHT], ("choose Pico", "lighter", "850 g", "1.2 kg"), "choose Luna"),
        (
            [WEIGHT, "Actually, Luna weighs 700 g.", "Why?"],
            ("Luna is lighter", "700 g", "850 g"),
            "1.2 kg",
        ),
        (
            [WEIGHT, "And the other one?"],
            ("other option is Luna", "1.2 kg"),
            "choose Luna",
        ),
        ([TIME], ("choose Willow", "shorter", "90 minutes", "2 hours"), "seats"),
        (
            [TIME, "What if I want the longest instead?"],
            ("choose Fir", "longer", "2 hours"),
            "seats",
        ),
        (
            [
                "I need at least 2 liters. Reef holds 1800 ml, Bay holds 3 L. Which fits?"
            ],
            ("choose Bay", "1800 ml", "2 liters"),
            "choose Reef",
        ),
        (
            ["Max 400 g. Bolt weighs 500 g, Dot weighs 0.7 kg. Which qualifies?"],
            ("Neither", "400 g", "0.7 kg"),
            "choose",
        ),
        (
            ["Oak weighs 1 kg and Ash weighs 1000 g. Which is lighter?"],
            ("equal", "1 kg", "1000 g"),
            "choose",
        ),
        ([COUNT], ("choose Elle", "24 zargs", "18 zargs"), "choose Jin"),
        (
            [COUNT, "Actually, Jin banks 30 zargs."],
            ("choose Jin", "30 zargs", "24 zargs"),
            "18 zargs",
        ),
        ([COUNT, "What about 13 times 5?"], ("65",), "zargs"),
    ],
)
def test_outcome(chat, turns, required, excluded):
    reply = converse(chat, turns)[-1]["response"]
    assert all(s in reply for s in required) and excluded not in reply, reply


@pytest.mark.parametrize(
    "turns",
    [
        [TIME, "What is the fastest bird?"],
        [WEIGHT, "Maybe Luna weighs 20 g."],
        ["Jun has 13 glints and El has 6 glints."],
        ["Jun earns 13 glints and El spends 6 glints. Who has more?"],
        ["Jun has 13 glints and El has 6 blobs. Who has more?"],
    ],
)
def test_scope(chat, turns):
    assert converse(chat, turns)[-1]["route"] != "chat/local-decide"
