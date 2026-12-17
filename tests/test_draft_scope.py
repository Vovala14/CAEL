"""Draft payload, presentation and correction ownership through normal chat."""
import pytest
from test_reply_completion import chat, converse


@pytest.mark.parametrize("turns, required, forbidden",[
    (["Tell Karim that I will return your ladder Tuesday at 4 pm.","At 6 pm, same day."],
     ["Hi Karim","Tuesday","6 pm","ladder"],["4 pm"]),
    (["Tell Aron that we'll bring snacks Tuesday at 8 pm.","I'm worried about my car.","For the draft, Friday at 7 pm."],
     ["Hi Aron","Friday","7 pm","snacks"],["Tuesday","8 pm"]),
    (["Tell Mina that I'll arrive at 3 pm on Monday.","Make it Wednesday rather than Monday."],
     ["Hi Mina","Wednesday","3 pm"],["Monday"]),
    (["Tell Suri that I have her folder, and please keep the message brief."],
     ["Hi Suri","your folder"],["keep the message"]),
    (["Tell Adi that the meeting is postponed until Wednesday. Also mention that the agenda stays the same."],
     ["Hi Adi","Wednesday","agenda stays the same"],["also mention"]),
    (["Tell Inez that we will bring the blue box; also tell her that we can stay until noon."],
     ["Hi Inez","blue box","until noon"],["Hi her","also tell"]),
    (["Tell Milo that the order will be ready on Friday.","Actually Saturday or Sunday.","Saturday."],
     ["Hi Milo","Saturday","order will be ready"],["Friday","Sunday"]),
    (["Tell Luisa that I'll hand her the package on Friday.","Make it Tuesday instead of Friday."],
     ["Hi Luisa","package","Tuesday"],["Friday"]),
    (["Tell Noor that I will attend Monday, and please make the message formal."],
     ["Dear Noor","attend Monday"],["make the message"]),
])
def test_draft_scope(chat,turns,required,forbidden):
    answer=converse(chat,turns)[-1]["response"]
    assert all(word.casefold() in answer.casefold() for word in required),answer
    assert all(word.casefold() not in answer.casefold() for word in forbidden),answer


def test_returning_to_a_draft_needs_confirmation(chat):
    replies=converse(chat,[
        "Tell Dana that I'm coming Tuesday at noon.",
        "What is 38 plus 11?",
        "Actually at 8 am.",
        "Yes.",
    ])
    assert "49" in replies[1]["response"]
    assert replies[2]["response"]=="Is this change for the message to Dana?"
    assert all(word in replies[3]["response"] for word in ("Hi Dana","Tuesday","8 am"))
    assert "noon" not in replies[3]["response"]


def test_unrelated_numeric_correction_does_not_edit_draft(chat):
    replies=converse(chat,[
        "Tell Bea that I will arrive on Thursday at 10 am.",
        "Calculate 23 plus 6.",
        "Actually 35.",
    ])
    assert "29" in replies[1]["response"]
    assert "Hi Bea" not in replies[2]["response"]
    assert "time should I put in the message" not in replies[2]["response"]
