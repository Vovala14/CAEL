"""End-to-end contracts for changes to availability and eligibility."""

from test_reply_completion import chat as chat, converse
import pytest

TIME = "Cove takes 21 minutes, Iris takes 19 minutes and Brim takes 15 minutes. "
LOAD = "20 kg for East, 25 kg for North and 30 kg for West. "
ASK = LOAD + "Pick the heaviest except for West."


@pytest.mark.parametrize(
    "turns,expected,avoid",
    [
        (
            [TIME + "Pick the fastest, but leave Brim out."],
            ["choose Iris", "19 minutes", "Brim (excluded)"],
            "choose Brim",
        ),
        (
            [TIME + "Rule Cove out. Which is longest?"],
            ["choose Iris", "Cove (excluded)"],
            "choose Cove",
        ),
        (
            [TIME + "Brim is unavailable. Which takes the least time?"],
            ["choose Iris", "Brim (excluded)"],
            "choose Brim",
        ),
        ([ASK, "Include West again."], ["choose West", "30 kg"], "excluded"),
        ([ASK, "Put West back in.", "Why?"], ["West is heavier", "30 kg"], "excluded"),
        ([ASK, "West is available again."], ["choose West", "30 kg"], "excluded"),
        (
            [LOAD + "Nothing above 24 kg is allowed. Which is heaviest?"],
            ["choose East", "24 kg"],
            "choose West",
        ),
        (
            [LOAD + "Anything over 25 kg is out. Which is heaviest?"],
            ["choose North", "25 kg", "West"],
            "choose West",
        ),
        (
            [LOAD + "Anything under 25 kg is disallowed. Which is lightest?"],
            ["choose North", "25 kg", "East"],
            "choose East",
        ),
        (
            [LOAD + "Only options under 25 kg are eligible. Which is heaviest?"],
            ["choose East", "25 kg"],
            "choose North",
        ),
        (
            [LOAD + "Anything at least 25 kg is forbidden. Pick the heaviest."],
            ["choose East", "25 kg"],
            "choose North",
        ),
        (
            [LOAD + "Nothing under 25 kg. Pick the lightest."],
            ["choose North", "25 kg"],
            "choose East",
        ),
        (
            [LOAD + "Pick the heaviest, but leave the damaged one out.", "West"],
            ["choose North", "West (excluded)"],
            "choose West",
        ),
        (
            [
                TIME + "Which is quickest?",
                "Count Brim out.",
                "Actually, Iris takes 27 minutes.",
            ],
            ["choose Cove", "27 minutes", "Brim (excluded)"],
            "choose Brim",
        ),
    ],
)
def test_visible(chat, turns, expected, avoid):
    text = converse(chat, turns)[-1]["response"]
    assert all(t in text for t in expected) and avoid not in text, text


def test_backreference(chat):
    replies = converse(
        chat,
        [
            TIME + "My limit is 20 minutes. Pick the fastest.",
            "Rule that one out.",
            "Put it back in.",
        ],
    )
    assert "choose Brim" in replies[0]["response"]
    assert all(
        x in replies[1]["response"]
        for x in ("choose Iris", "20 minutes", "Brim (excluded)")
    )
    assert "choose Brim" in replies[-1]["response"]


def test_tie_is_not_a_reference(chat):
    replies = converse(
        chat,
        [
            "Ava takes 1 hour. Cal takes 60 minutes. Who is fastest?",
            "Count that one out.",
            "Ava",
        ],
    )
    assert "?" in replies[1]["response"] and "choose" not in replies[1]["response"]
    assert "choose Cal" in replies[-1]["response"]


@pytest.mark.parametrize("predicate", ["needs review", "is allowed"])
def test_unclear_threshold(chat, predicate):
    replies = converse(
        chat,
        [
            LOAD + f"Anything above 25 kg {predicate}. Which is heaviest?",
            "The maximum is 25 kg.",
        ],
    )
    assert "?" in replies[0]["response"] and "choose" not in replies[0]["response"]
    assert "choose North" in replies[1]["response"]
