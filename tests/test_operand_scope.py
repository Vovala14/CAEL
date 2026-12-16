"""Development checks for ownership, bound scope and directional preferences."""

import pytest
from test_reply_completion import chat as chat, converse
from cael_unified import price_relation as pr


@pytest.mark.parametrize(
    "turns,parts",
    [
        [
            [
                "The red canoe costs $40 and the green canoe costs $32. Which costs less?"
            ],
            ["green canoe", "$32"],
        ],
        [
            [
                "The green canoe costs $40 and the red canoe costs $32. Which costs less?"
            ],
            ["red canoe", "$32"],
        ],
        [
            [
                "$9 per person or $50 for the whole party. Which is cheaper?",
                "Six people.",
            ],
            ["Option 2 because", "$54"],
        ],
        [
            [
                "$9 per person or $50 for the whole party. Which is cheaper?",
                "Four people.",
            ],
            ["Option 1 because", "$36"],
        ],
        [["I currently have $88. I paid $31, $19 and $12. What's the total?"], ["$62"]],
        [["I have $31, $19 and $12 in receipts. What's the total?"], ["$62"]],
        [
            [
                "$20 per worker or $105 for the entire team. For 6 workers which costs less?"
            ],
            ["Option 2 because", "$120"],
        ],
        [["$4, $9 and $10.", "I'd like a total."], ["$23"]],
        [
            ["Compose a message to Nora showing the prices. They are $55 and $72."],
            ["Nora", "$55", "$72"],
        ],
        [
            ["$35 or $18. I value durability more than price. Which should I pick?"],
            ["durability", "?"],
        ],
        [
            ["$35 or $18. I value price more than durability. Which should I pick?"],
            ["Option 2", "$18"],
        ],
        [
            [
                "Indigo is $15 per student and Saffron is $15 flat. For three students, which is cheaper?"
            ],
            ["Saffron", "$45"],
        ],
        [
            ["A day ticket is $8 and a weekly ticket is $36. Which costs less?"],
            ["day ticket", "$8"],
        ],
        [
            ["A day ticket is $41 and a weekly ticket is $36. Which costs less?"],
            ["weekly ticket", "$36"],
        ],
        [
            [
                "I was offered $5 per person or $65 for the group. Which costs less?",
                "Fourteen of us.",
            ],
            ["Option 2 because", "$70"],
        ],
    ],
)
def test_visible_scope(chat, turns, parts):
    replies = converse(chat, turns)
    answer = replies[-1]["response"]
    if len(turns) > 1 and "per person" in turns[0]:
        assert "How many people" in replies[0]["response"]
    assert all(s in answer for s in parts), answer
    if "durability" in parts:
        assert "choose" not in answer.lower()
    if "ticket" in turns[0]:
        assert parts[0] in answer.split("because")[0]


def test_scoped_count():
    assert pr.quantities("Five of us.", "room", "rooms") == "Five of us."
    assert (
        pr.quantities("Three of us declined.", "person", "people")
        == "Three of us declined."
    )
    assert pr.bound_role("I have ", " or $80 to spend.")[0] == "unsupported"
