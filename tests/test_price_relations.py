"""Hold the facts fixed and vary the requested operation, then vary facts."""

import pytest
from test_reply_completion import chat as chat, converse

PAIR = "Valley charges $6 per seat. Dusk charges $39 flat. "
MULTI = "Gale charges $7 per crate. Dust charges $4 per kilo. "


def test_no_assumed_preference(chat):
    ask, reply = converse(
        chat, [PAIR + "What would you recommend for 8 seats?", "Lowest cost."]
    )
    assert (
        "?" in ask["response"]
        and "choose Dusk" not in ask["response"]
        and "$87" not in ask["response"]
    )
    assert "choose Dusk" in reply["response"] and "$48" in reply["response"]


@pytest.mark.parametrize(
    "request_text,required,forbidden",
    [
        (
            "I want to minimize costs. For 8 seats, any advice?",
            ("choose Dusk", "$48", "$39"),
            ("$87",),
        ),
        (
            "I want to minimize costs. For 5 seats, any advice?",
            ("choose Valley", "$30", "$39"),
            ("$69",),
        ),
        ("For 8 seats, add both charges together.", ("$87", "$39", "$6"), ("choose",)),
        (
            "What are the separate totals for 8 seats?",
            ("Valley", "$48", "Dusk", "$39"),
            ("$87", "choose"),
        ),
        ("How much for 8 seats?", ("?", "together"), ("$45", "$87", "choose")),
        ("What's the combined cost?", ("?", "seats"), ("$45", "choose")),
        (
            "Draft a message to Rosa listing both prices for 8 seats.",
            ("Hi Rosa", "$48", "$39"),
            ("choose", "$87"),
        ),
    ],
)
def test_operation(chat, request_text, required, forbidden):
    answer = converse(chat, [PAIR + request_text])[-1]["response"]
    assert all(s in answer for s in required) and not any(
        s in answer for s in forbidden
    ), answer


def test_followup_binding(chat):
    answers = converse(
        chat, [PAIR + "Which costs less?", "Eight seats.", "Actually five seats."]
    )
    assert "choose Dusk" in answers[1]["response"] and "$48" in answers[1]["response"]
    assert "choose Valley" in answers[2]["response"] and "$30" in answers[2]["response"]


@pytest.mark.parametrize(
    "answer,required,forbidden",
    [
        ("Together.", "$87", "choose"),
        ("Separately.", "$48", "$87"),
        ("Pick the cheaper one.", "choose Dusk", "$87"),
    ],
)
def test_relation_slot(chat, answer, required, forbidden):
    reply = converse(chat, [PAIR + "How much for 8 seats?", answer])[-1]["response"]
    assert required in reply and forbidden not in reply, reply


def test_independent_quantities(chat):
    replies = converse(
        chat,
        [
            MULTI + "For 6 kilos and 4 crates, which is cheaper?",
            "Correction: 3 crates.",
        ],
    )
    for row, facts in zip(
        replies, [("choose Dust", "$28", "$24"), ("choose Gale", "$21", "$24")]
    ):
        assert all(f in row["response"] for f in facts), row["response"]


def test_components(chat):
    answer = converse(
        chat, [MULTI + "For four crates and six kilos, find the combined cost."]
    )[-1]["response"]
    assert "$52" in answer and "choose" not in answer, answer


def test_missing_dimension(chat):
    answer = converse(chat, [MULTI + "For six kilos, which costs less?"])[-1][
        "response"
    ]
    assert "crates" in answer and "?" in answer and "choose" not in answer, answer
