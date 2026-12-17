"""Visible-reply tests for source-backed task completion and scope."""

import re

import pytest

from cael_unified import quantity_graph, plan_tasks
from test_reply_completion import chat as chat, converse


@pytest.mark.parametrize(
    "turns,parts,absent",
    [
        (
            [
                "My dentist cancelled my appointment. I can come on Monday at 4 pm. Write a brief email to the receptionist asking to reschedule."
            ],
            ["Monday", "4 pm", "reschedule"],
            ["[Your name]"],
        ),
        (
            [
                "I'm meeting Ezra on Thursday at 6 pm at the library. Draft a text to Ezra confirming the details.",
                "Actually, Friday at 5 pm. Revise the text.",
            ],
            ["Hi Ezra", "Friday", "5 pm", "library", "you"],
            ["Thursday", "6 pm"],
        ),
        (
            [
                "My neighbour Noor borrowed my ladder. I need it back by Tuesday. Please write a friendly message to Noor about that."
            ],
            ["Hi Noor", "You borrowed my ladder", "Tuesday"],
            ["My neighbour Noor"],
        ),
        (
            [
                "I received the parcel yesterday. Please draft a message to Rani asking them to confirm receipt of the return."
            ],
            ["Hi Rani", "received the parcel yesterday", "Could you confirm receipt"],
            ["I'd like to confirm"],
        ),
        (
            [
                "Each tray holds 8 cups. We have 4 trays. Two cups broke. How many cups are left?"
            ],
            ["30 cups", "(4)*(8)", "-(2)"],
            [],
        ),
        (
            [
                "We have 9 baskets with 4 oranges each. We brought 3 additional oranges. How many oranges altogether?"
            ],
            ["39 oranges", "(9)*(4)"],
            [],
        ),
        (
            [
                "I need 28 pencils. Each packet contains 6 pencils. How many packets should I buy?"
            ],
            ["5 packets", "28 / 6"],
            [],
        ),
        (
            [
                "We need 24 pencils. Each packet contains 6 pencils. How many packets should we buy?"
            ],
            ["4 packets"],
            [],
        ),
        (
            [
                "Ari has 16 stamps. Ari gives 7 stamps to Bo. How many stamps does Ari have?",
                "Explain the calculation.",
            ],
            ["9 stamps", "(16)-(7)"],
            [],
        ),
        (
            [
                "We ordered 16 boxes. Four arrived damaged. The supplier promised replacements on Tuesday. Give me a one-sentence summary."
            ],
            ["16 boxes", "Four arrived damaged", "replacements on Tuesday"],
            [],
        ),
        (
            [
                "The museum closes at 5 pm. Tickets cost $12. The lift is out of order. Summarize this in two bullets."
            ],
            ["5 pm", "$12", "lift is out of order"],
            [],
        ),
    ],
)
def test_grounded_deliverables(chat, turns, parts, absent):
    answer = converse(chat, turns)[-1]["response"]
    assert all(p in answer for p in parts), answer
    assert not any(p in answer for p in absent), answer
    if "two bullets" in turns[-1]:
        assert len(answer.splitlines()) == 2


def test_window_and_step_revision(chat):
    turns = [
        "I have from 7 am to 8 am. Exercise takes 20 minutes. Breakfast takes 25 minutes. Travel takes 15 minutes. Breakfast must follow exercise. Make a schedule.",
        "What is 12 times 12?",
        "Change breakfast to 15 minutes.",
    ]
    replies = converse(chat, turns)
    assert "25 minutes: breakfast" in replies[0]["response"]
    assert "144" in replies[1]["response"] and "exercise" not in replies[1]["response"]
    assert (
        "15 minutes: breakfast" in replies[2]["response"]
        and "7:20am–7:35am" in replies[2]["response"]
    )
    assert (
        "20 minutes: exercise" in replies[2]["response"]
        and "15 minutes: travel" in replies[2]["response"]
    )
    assert (
        "8am" in replies[2]["response"]
        and "25 minutes: breakfast" not in replies[2]["response"]
    )


@pytest.mark.parametrize("start,feasible", [("10:30 am", True), ("10:50 am", False)])
def test_individual_time_constraints(chat, start, feasible):
    text = f"From 10 am to 11 am. Packing takes 15 minutes. Checking takes 15 minutes. Labelling takes 15 minutes. Checking starts at {start}. Labelling must finish by 10:30 am. Make a schedule."
    answer = converse(chat, [text])[-1]["response"]
    if feasible:
        assert "checking (10:30am–10:45am)" in answer
        assert "labelling (10am–10:15am)" in answer
        assert sum(map(int, re.findall(r"(\d+) minutes:", answer))) == 60
    else:
        assert "cannot all fit" in answer


def test_ambiguous_quantity():
    answer = quantity_graph.reply(
        "Each shelf holds 4 books. Lee has 2 shelves. Jo has 3 shelves. Two books broke. How many books are left?"
    )
    assert answer and not answer.get("exact")
    assert "Which stock" in answer["response"]


def test_changed_container_is_not_silently_counted():
    answer = quantity_graph.reply(
        "We have 4 cartons with 3 cans each. We brought 2 more cans. We received 2 more cartons. How many cans altogether?"
    )
    assert answer and not answer.get("exact")
    assert "container count changed" in answer["response"]
