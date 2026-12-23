"""Development checks through public chat. No shared memory across conversations."""

import pytest
from test_reply_completion import chat as chat, converse

A = "Rose earns 18 stars. Bell earns 5 stars. Who is the narel?"
B = "Grey earns 9 stars. Red earns 14 stars. Pick the narel."
T = "Lime takes 9 minutes. Lilac takes 21 minutes. Pick the narel."
M = "13 times 11?"


def test_same_turn_return(chat):
    replies = converse(chat, [A, "Higher.", M, "Actually narel means lower. " + B, B])
    for r in replies[-2:]:
        assert "choose Grey" in r["response"] and "lower" in r["response"]


@pytest.mark.parametrize(
    "edit",
    [
        "Correction: narel should favor fewer stars.",
        "By narel I mean lower.",
        "Change narel to lowest.",
    ],
)
def test_edit_after_detour(chat, edit):
    replies = converse(chat, [A, "Higher.", M, "12 times 6?", edit, B])
    assert "143" in replies[2]["response"]
    assert "72" in replies[3]["response"]
    assert (
        "choose Grey" in replies[-1]["response"]
        and "9 stars" in replies[-1]["response"]
    )


def test_edit_other_scope(chat):
    replies = converse(
        chat,
        [
            A,
            "Higher.",
            T,
            "Higher.",
            "For stars, narel means lower.",
            "Pick the narel.",
            B,
        ],
    )
    assert "choose Lilac" in replies[-2]["response"]
    assert "choose Grey" in replies[-1]["response"]


def test_ambiguous(chat):
    replies = converse(chat, [A, "Higher.", T, "Higher.", "Change narel to lower.", B])
    for r in replies[-2:]:
        assert "?" in r["response"] and "choose " not in r["response"]


def test_disambiguation(chat):
    replies = converse(
        chat,
        [A, "Higher.", T, "Higher.", "Change narel to lower.", "Lower stars.", B, T],
    )
    assert "choose Grey" in replies[-2]["response"]
    assert "choose Lilac" in replies[-1]["response"]


def test_unclear(chat):
    reply = converse(chat, [A, "Higher.", M, "Actually narel was wrong.", B])[-1][
        "response"
    ]
    assert "?" in reply and "choose " not in reply


def test_revision_preserves_filter(chat):
    reply = converse(
        chat, [A, "Higher.", "Exclude Bell.", "Actually narel means lower."]
    )[-1]["response"]
    assert "choose Rose" in reply and "Bell (excluded)" in reply


@pytest.mark.parametrize(
    "statement",
    [
        "Maybe narel means lower.",
        "Sam says narel means lower.",
        'She wrote "narel means lower".',
    ],
)
def test_no_proposals(chat, statement):
    assert (
        "choose Red" in converse(chat, [A, "Higher.", M, statement, B])[-1]["response"]
    )


@pytest.mark.parametrize(
    "ask,want,fact",
    [
        (
            "Lake costs $22. Hill costs $30. Vale costs $17. Which is cheaper, excluding Vale?",
            "Lake",
            "Vale (excluded)",
        ),
        (
            "For 6 nights, Bay charges $8 a night. Dune charges $44 flat. Which costs less?",
            "Dune",
            "$48",
        ),
        (
            "For 5 nights, Bay charges $8 a night. Dune charges $44 flat. Which costs less?",
            "Bay",
            "$40",
        ),
        (
            "Port takes 12 minutes, Hill takes 20 minutes. I'd like the quicker of the two.",
            "Port",
            "12 minutes",
        ),
        ("Aster costs $26 and Moss costs $21. I want the cheaper one.", "Moss", "$21"),
    ],
)
def test_visible_comparison(chat, ask, want, fact):
    reply = converse(chat, [ask])[-1]["response"]
    assert "choose " + want in reply and fact in reply
