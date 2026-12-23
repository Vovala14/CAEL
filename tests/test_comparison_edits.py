"""Visible follow-ups on priced alternatives."""

import pytest
from cael_unified import Assistant
from test_reply_completion import chat as chat, converse

ASK = "Echo charges $9 per ride. Pines charges $52 flat. Which costs less?"


@pytest.mark.parametrize(
    "edit,expected,stale",
    [
        ("Actually make that 7.", ("choose Pines", "$63", "$52"), "$36"),
        ("My budget is $34.", ("Neither", "$34", "$36", "$52"), "choose"),
        ("How much would I save?", ("Echo", "$16", "Pines"), "choose"),
        ("Echo now charges $14 per ride.", ("choose Pines", "$56", "$52"), "$36"),
        ("How about 23 times 12?", ("276",), "choose"),
    ],
)
def test_one_field(chat, edit, expected, stale):
    reply = converse(chat, [ASK, "4", edit])[-1]["response"]
    assert all(term in reply for term in expected) and stale not in reply


def test_preview_then_reason(chat):
    replies = converse(chat, [ASK, "4", "What if we take 7 rides?", "Explain your recommendation."])
    assert "choose Pines" in replies[2]["response"] and "$63" in replies[2]["response"]
    assert not replies[2].get("answer_record")
    assert "choose Echo" in replies[3]["response"] and "$36" in replies[3]["response"]
    assert "$63" not in replies[3]["response"]


def test_later_budget_and_reason(chat):
    reply = converse(chat, [ASK, "4", "Make that 7 rides.", "My budget is $50.", "Explain your decision."])[
        -1
    ]["response"]
    assert all(term in reply for term in ("Neither", "$50", "$63", "$52"))


def test_transcript_alone(chat, tmp_path):
    turns = [ASK, "4", "Make that 6 rides."]
    replies = converse(chat, turns)
    messages = []
    for question, answer in zip(turns, replies):
        messages.extend(
            [dict(role="user", content=question), dict(role="assistant", content=answer["response"])]
        )
    messages.append(dict(role="user", content="How much cheaper is it?"))
    result = Assistant(output_root=tmp_path / "new").respond(messages, mode="chat", seed=137)
    assert all(s in result["response"] for s in ("Pines", "Echo", "$2 less", "$54", "$52"))
