"""Shared clause and field binding with negative-control events."""
import pytest

from cael_unified.task_reply import count_fact
from cael_unified.turn_clauses import coordinated_statements
from test_reply_completion import chat, converse


@pytest.mark.parametrize("text,count,unit",[
    ("The rental lasts seven days.",7,"day"),
    ("Eight visitors will attend.",8,"visitor"),
    ("The group will need 11 tickets.",11,"ticket"),
    ("9 sheets, thanks.",9,"sheet"),
    ("Correction: we will have 5 rooms.",5,"room"),
])
def test_count_assertions(text,count,unit):
    fact=count_fact(text)
    assert fact and (fact.quantity,fact.unit)==(count,unit)
    assert text[slice(*fact.span)]


@pytest.mark.parametrize("text",[
    "Maybe 8 tickets.", "Seven guests canceled.", "There are not 4 guests.",
    "6 or 8 places.", "I bought 2 books and 5 pens.", "He said \"6 guests\".",
    "How many seats?", "Four seats are broken.",
])
def test_no_assumption_from_other_events(text):
    assert count_fact(text) is None


def test_composed_confirmation(chat):
    replies=converse(chat,[
        "Tell Ana that the delivery will be Monday at 11 am.",
        "What is 20 plus 12?",
        "Actually at 9 am.",
        "Correct, for the draft.",
    ])
    assert "32" in replies[1]["response"]
    assert "Is this change for the message to Ana?" in replies[2]["response"]
    assert "Monday at 9 am" in replies[3]["response"]


def test_prefixed_literal_edit(chat):
    reply=converse(chat,[
        "Tell Luis that I will drop the parcel at the front desk.",
        "Correction: replace front desk with the loading dock.",
    ])[-1]["response"]
    assert "loading dock" in reply and "front desk" not in reply


def test_independent_statements_not_noun_list(chat):
    parts=coordinated_statements("The door opens at noon, the meeting starts at one, and the staff will check IDs.")
    assert len(parts)==3
    assert len(coordinated_statements("We need bread, milk, and eggs."))==1
    reply=converse(chat,[
        "Summarize in two bullets: The door opens at noon, the meeting starts at one, and the staff will check IDs."
    ])[-1]["response"]
    assert len(reply.splitlines())==2
    assert all(word in reply for word in ("opens at noon","starts at one","check IDs"))


def test_asserted_duration_continues_billed_relation(chat):
    replies=converse(chat,[
        "The equipment costs $13 per day plus $10 for pickup. Give me the total.",
        "The rental lasts seven days.",
        "Correction: it will be 8 days.",
    ])
    assert "$101 total" in replies[1]["response"]
    assert "$114 total" in replies[2]["response"]
