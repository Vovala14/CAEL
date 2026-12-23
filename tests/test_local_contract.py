"""Local deliverables are scored on the final Assistant response, with external IO forbidden."""

import socket

import pytest

from cael_unified import local_contract, request_reading, web_search
from test_reply_completion import chat as chat, converse


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("Local request attempted network access")

    monkeypatch.setenv("CAEL_WEB_SEARCH", "0")
    monkeypatch.setenv("CAEL_ONLINE", "0")
    monkeypatch.setattr(web_search, "search", blocked)
    monkeypatch.setattr(web_search, "read_page", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


@pytest.mark.parametrize(
    "prompt,winner,amount",
    [
        (
            "For 7 people, Brio charges $8 per person and Gale charges $52 total. Which costs less?",
            "Gale",
            "$56",
        ),
        ("Which would be cheaper for 7 people? Gale is $52 flat. Brio is $8 each.", "Gale", "$56"),
        ("Which would be cheaper for 6 people? Gale is $52 flat. Brio is $8 each.", "Brio", "$48"),
    ],
)
def test_total_rate(chat, prompt, winner, amount):
    answer = converse(chat, [prompt])[0]["response"]
    assert "choose " + winner in answer and amount in answer and "$52" in answer


def test_ask_only_for_count_then_update_only_price(chat):
    question, first, second = converse(
        chat,
        [
            "Brio charges $8 per person and Gale charges $52 total. Which costs less?",
            "7 people.",
            "Correction: Brio now charges $6.",
        ],
    )
    assert question["response"].count("?") == 1 and "how many" in question["response"].lower()
    assert "choose Gale" in first["response"] and "$56" in first["response"]
    assert all(s in second["response"] for s in ("choose Brio", "$42", "$52"))
    assert "$56" not in second["response"]


@pytest.mark.parametrize(
    "prompt,winner,proof",
    [
        ("Ember: 8 rolls for $12. Moss: 5 rolls for $9. Which is cheaper per roll?", "Ember", "$1.50"),
        ("Which costs less per roll? Moss has 5 rolls for $9; Ember has 8 rolls for $12.", "Ember", "$1.50"),
        ("Ember: 8 rolls for $16. Moss: 5 rolls for $9. Which is cheaper per roll?", "Moss", "$2"),
        (
            "Ember: 8 rolls for $12. Moss: 5 rolls for $9. Which is cheaper per roll? Budget: $10.",
            "Moss",
            "$10",
        ),
    ],
)
def test_cost_basis_and_checkout_limit(chat, prompt, winner, proof):
    reply = converse(chat, [prompt])[0]["response"]
    assert "choose " + winner in reply and proof in reply and "$1.80" in reply


def test_capacity_still_applies(chat):
    choice, revision = converse(
        chat,
        [
            "Aster: $32, seats 4. Reed: $44, seats 6. We need 5 seats. Budget: $50. Which should we pick and why?",
            "Correction: my budget is $39.",
        ],
    )
    assert all(s in choice["response"] for s in ("choose Reed", "6", "5", "$44"))
    assert all(s in revision["response"].lower() for s in ("neither", "$39", "5", "4", "$44"))


def test_explicit_labels_and_revised_limit(chat):
    first, second = converse(
        chat, ["Pick one: red at $45 or blue at $35. Limit $40.", "My budget is now $32."]
    )
    assert "choose blue" in first["response"] and "$35" in first["response"]
    assert "neither" in second["response"].lower() and "$32" in second["response"]


@pytest.mark.parametrize("day,prefix", [("Tuesday", True), ("Tuesday", False), ("Thursday", False)])
def test_summary_is_grounded(chat, day, prefix):
    note = f"The repair team moved the pickup to {day}. The west entrance is closed. Use the north door."
    request = "Summarize this in two bullets: " + note if prefix else note + " Give me a two-bullet summary."
    reply = converse(chat, [request])[0]["response"]
    assert len(reply.splitlines()) == 2
    assert all(s.startswith("- ") and s[2:] in note for s in reply.splitlines())
    assert day in reply and "north door" in reply


def test_checked_draft_replaces_stale_text():
    msg = [dict(role="user", content="What will 8 badges cost at $3.50 per badge?")]
    contract = local_contract.read(msg, request_reading.read(msg))
    reply = local_contract.checked(contract, {"response": "$31.50 total plus free delivery."})
    assert "$28" in reply["response"] and "delivery" not in reply["response"]


def test_quantity_total_and_unrelated_followup(chat):
    total, arithmetic = converse(
        chat, ["What will 8 badges cost at $3.50 per badge?", "How about 43 times 342?"]
    )
    assert "$28" in total["response"]
    assert "14706" in arithmetic["response"].replace(",", "") and "$28" not in arithmetic["response"]


@pytest.mark.parametrize(
    "text",
    [
        "The report says the total was $6 each for 8 badges.",
        "Two lines: It was windy. I stayed inside.",
        "My friend says Brio is $8 per person and Gale is $52 total.",
        "Maybe the tickets are $8 each. How much for 9 people?",
        "Look up the cost of 6 tickets at $8 each online.",
    ],
)
def test_local_scope(text):
    messages = [dict(role="user", content=text)]
    contract = local_contract.read(messages, request_reading.read(messages))
    assert local_contract.checked(contract) is None


def test_explanation_is_about_the_current_recommendation(chat):
    final = converse(
        chat,
        [
            "Cobalt costs $41 and Moss costs $51. Budget is $54. Pick the cheaper one and tell me why.",
            "Cobalt now costs $58.",
            "Explain your recommendation.",
        ],
    )[-1]
    assert all(s in final["response"] for s in ("Moss", "$51", "$54", "$58"))
    assert "$41" not in final["response"]


def test_alarm_stays_first(chat):
    reply = converse(chat, ["The outlet by my bookshelf is smoking. Which is cheaper: Oak $25 or Bay $20?"])[
        0
    ]
    assert "outside" in reply["response"] and "emergency" in reply["response"]
    assert "choose" not in reply["response"] and "unplug" not in reply["response"]


@pytest.mark.parametrize(
    "ask,winner,total",
    [
        ("What costs less for 9 guests?", "Finch", "$63"),
        ("What costs less for 8 guests?", "Alder", "$56"),
        ("Find the lowest price for 9 guests.", "Finch", "$63"),
        ("Where do we pay less for 8 guests?", "Alder", "$56"),
    ],
)
def test_ranking_with_rates(chat, ask, winner, total):
    reply = converse(chat, [ask + " Finch is $62 total, while Alder charges $7 per guest."])[0]
    assert all(word in reply["response"] for word in ("choose " + winner, total, "$62"))
    assert "$69" not in reply["response"]


def test_comparison_then_explicit_sum(chat):
    first, change, addition = converse(
        chat,
        [
            "Aspen charges $6 per guest. Maple is $40 flat. What saves us money for 8 guests?",
            "Make that 5 guests.",
            "Add $6 and $40.",
        ],
    )
    assert "choose Maple" in first["response"] and "$48" in first["response"]
    assert "choose Aspen" in change["response"] and "$30" in change["response"]
    assert "$46" in addition["response"] and "choose" not in addition["response"]


@pytest.mark.parametrize(
    "text",
    [
        "She asked what costs less for 8 guests.",
        'The note reads "What costs less for 8 guests?"',
        "Explain why a group booking costs less.",
        "What is the difference between the two prices?",
    ],
)
def test_comparison_scope(text):
    messages = [dict(role="user", content="Aspen charges $6 per guest. Maple is $40 flat. " + text)]
    assert local_contract.checked(local_contract.read(messages, request_reading.read(messages))) is None


def test_vendor_after_amount(chat):
    reply = converse(
        chat,
        [
            "For 3 hours I can pay $19 per hour at Reef or $61 flat at Elm. Which will leave more in my pocket?"
        ],
    )[0]
    assert all(word in reply["response"] for word in ("choose Reef", "$57", "$61"))
    assert "budget of $19" not in reply["response"]


def test_duration_revision_remains_a_comparison(chat):
    replies = converse(
        chat,
        [
            "For 6 weeks, Lark costs $14 per week. Grove costs $78 flat. Find the least expensive option.",
            "Actually it will only be 4 weeks.",
        ],
    )
    assert "choose Grove" in replies[0]["response"]
    assert all(word in replies[1]["response"] for word in ("choose Lark", "$56", "$78"))


def test_flat_price_before_number(chat):
    reply = converse(chat, ["Who is cheaper? Atlas charges $4 per visitor. Elm charges a flat $36."])[0]
    assert "how many visitors" in reply["response"].lower() and "choose" not in reply["response"]


@pytest.mark.parametrize(
    "unit,plural",
    [
        ("child", "children"),
        ("mouse", "mice"),
        ("foot", "feet"),
        ("box", "boxes"),
        ("shelf", "shelves"),
        ("class", "classes"),
        ("sheep", "sheep"),
        ("bus", "buses"),
        ("status", "statuses"),
    ],
)
def test_billing_unit_forms(chat, unit, plural):
    start = f"Beacon charges $5 per {unit}. Gable is $43 total. Which costs less?"
    ask, result = converse(chat, [start, f"We need 7 {plural}."])
    assert f"how many {plural}" in ask["response"].lower()
    assert all(term in result["response"] for term in ("choose Beacon", "$35", "$43"))
    flip = converse(chat, [start + f" We need 9 {plural}."])[0]
    assert all(term in flip["response"] for term in ("choose Gable", "$45", "$43"))


@pytest.mark.parametrize(
    "detail,expected,total",
    [
        ("We need 4 sessions.", "Pear", "$48"),
        ("6", "Quartz", "$72"),
        ("We'll be booking 6 sessions in total.", "Quartz", "$72"),
    ],
)
def test_pending_rate_keeps_offers(chat, detail, expected, total):
    ask, result = converse(
        chat, ["Pear charges $12 per session. Quartz charges a flat fee of $65. Which costs less?", detail]
    )
    assert "how many sessions" in ask["response"].lower()
    assert all(term in result["response"] for term in ("choose " + expected, total, "$65"))
    assert set(result["completion"]["request"]["options"]) == {"Pear", "Quartz"}


def test_unrelated_math_and_add_on_fee(chat):
    start = "Pear charges $12 per session. Quartz charges a flat fee of $65. Which costs less?"
    reply = converse(chat, [start, "What is 6 times 5?"])[-1]
    assert "30" in reply["response"] and "choose" not in reply["response"]
    messages = [dict(role="user", content=start + " A service fee of $15 applies to Pear.")]
    assert not local_contract.checked(local_contract.read(messages, request_reading.read(messages)))
