"""Authored development controls. Grade visible answers through the chat interface."""

import pytest
from test_reply_completion import chat as chat, converse

START = "Sage wins 12 beads. Lime wins 5 beads. Pick the nover."
END = "West wins 11 beads. East wins 3 beads. Who is the nover?"
PRICES = "Jet costs $22. Wing costs $13."


@pytest.mark.parametrize(
    "edit,winner,amount",
    [
        ("The nover rule is changing from more to fewer.", "East", "3 beads"),
        ("With nover, the smallest value wins.", "East", "3 beads"),
        ("For nover I'd prefer less rather than more.", "East", "3 beads"),
        ("Replace higher with lower for nover.", "East", "3 beads"),
        ("For nover I prefer more instead of fewer.", "West", "11 beads"),
        ("Maybe nover means fewer.", "West", "11 beads"),
        ("Should nover mean lower?", "West", "11 beads"),
        ("My friend prefers lower for nover.", "West", "11 beads"),
    ],
)
def test_role_change(chat, edit, winner, amount):
    reply = converse(chat, [START, "Higher.", "What is 44 times 3?", edit, END])[-1][
        "response"
    ]
    assert "choose " + winner in reply and amount in reply


@pytest.mark.parametrize("price,winner", [(13, "Wing"), (27, "Jet")])
def test_split_objective(chat, price, winner):
    msg = (
        PRICES.replace("13", str(price))
        + " My goal is to minimize spending. Any suggestions?"
    )
    text = converse(chat, [msg])[-1]["response"]
    assert "choose " + winner in text and "$22" in text and "$" + str(price) in text


def test_no_ask(chat):
    reply = converse(chat, [PRICES + " My objective is to save money."])[-1]
    assert (
        reply["route"] != "chat/local-decide" and "I'd choose" not in reply["response"]
    )


@pytest.mark.parametrize(
    "price,winner,value", [(13, "Wing", "$13"), (30, "Jet", "$22")]
)
def test_addressed_request(chat, price, winner, value):
    msg = (
        PRICES.replace("13", str(price))
        + " Draft a short email to Pat requesting the least expensive option."
    )
    text = converse(chat, [msg])[-1]["response"]
    assert (
        text.startswith("Hi Pat,") and winner in text and value in text and "?" in text
    )
    assert "choose" not in text and "sent" not in text


def test_both_prices(chat):
    text = converse(
        chat,
        ["Write a note for Ivy listing the prices. Acorn costs $50. Nut costs $72."],
    )[-1]["response"]
    assert text.startswith("Hi Ivy,") and "Acorn: $50" in text and "Nut: $72" in text


def test_attribution(chat):
    text = converse(
        chat, ['Vic said "Take my seat." Rob said "Have a good day." What did Rob say?']
    )[-1]["response"]
    assert "Rob" in text and "Have a good day." in text and "seat" not in text


def test_quoted_question(chat):
    text = converse(chat, ['Ria wrote: "Is it late?"', "What did Ria write?"])[-1][
        "response"
    ]
    assert "Is it late?" in text and "Ria" in text
