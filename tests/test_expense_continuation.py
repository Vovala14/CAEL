"""Visible completion and scoped continuation for typed expense records."""
import pytest

from test_reply_completion import chat, converse


@pytest.mark.parametrize("turns, expected", [
    (["A company bills $16 per participant and $25 for equipment. What is the total?",
      "There will be eight participants."], ["how many participants", "$153 total"]),
    (["A moving company charges $45 per hour plus $30 for travel. What is the bill?",
      "3"], ["how many hours", "$165 total"]),
    (["The guide charges $9 per guest plus $14 for booking. How much is the total?",
      "Six guests.", "Actually 8 guests.", "How did you get that?"],
     ["how many guests", "$68 total", "$86 total", "$86 total"]),
    (["The caterer bills $12 per diner plus $10 travel. What is the total?",
      "Calculate 19 + 6.", "Actually 7 diners for the bill."],
     ["how many diners", "25", "$94 total"]),
    (["A venue charges $20 per adult plus $10 for setup. What is the total?",
      "The outlet is smoking. What should I do?"],
     ["how many adults", "emergency services"]),
    (["We have 4 crates at $11 each and $3 handling. What is the total cost?",
      "Actually 7 crates."], ["$47 total", "$80 total"]),
])
def test_continuation(chat,turns,expected):
    replies=converse(chat,turns)
    for reply,phrase in zip(replies,expected,strict=True):
        assert phrase.casefold() in reply["response"].casefold(),reply["response"]


def test_unrelated_or_hypothetical_never_changes_pending_bill(chat):
    replies=converse(chat,[
        "A tutor charges $24 per hour plus $10 for materials. What will it cost?",
        "Maybe 4 hours.",
        "Calculate 12 + 6.",
        "There are 3 apples.",
    ])
    assert "$106" not in " ".join(reply["response"] for reply in replies)
    assert "18" in replies[2]["response"]
    assert not any(reply.get("compound_state",{}).get("kind")=="expense" for reply in replies[1:])


def test_quantity_revision_preserves_provenance(chat):
    replies=converse(chat,[
        "We have 8 logs at $3 each plus a $5 fee. What is the total?",
        "Actually 9 logs.",
    ])
    original,revised=(reply["answer_record"] for reply in replies)
    assert revised["supersedes"]==original["id"]
    line=revised["compound_state"]["lines"][0]
    assert line["price_turn"]==0 and line["quantity_turn"]==2
    assert line["price"]=="3" and line["quantity"]==9
