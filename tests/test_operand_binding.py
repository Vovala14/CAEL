"""Development checks for operation selection and occurrence identity."""

import pytest
from test_reply_completion import chat as chat, converse
from cael_unified import local_contract, request_reading


@pytest.mark.parametrize(
    "turns,need,avoid",
    [
        (["$31, $23 and $16. Could you add these up?"], ["$70", "$31"], ["choose"]),
        (
            ["My receipts show $7.25, $11 and $7.25. What's the total?"],
            ["$25.50"],
            ["choose"],
        ),
        (["Receipts: $6, $12 and $9.", "What do these total?"], ["$27"], ["choose"]),
        (
            ["I have a $60 budget. I paid $12 and $18. Add my purchases."],
            ["$30"],
            ["$90"],
        ),
        (["$29 or $18. What is the difference?"], ["$11"], ["$47"]),
        (
            ["For six hours show each price separately. $7 an hour or $48 flat."],
            ["$42", "$48"],
            ["$90", "choose"],
        ),
        (
            [
                "A quote for $10 per hour versus $46 flat. Cost is my priority. For six hours, your choice?"
            ],
            ["choose Option 2", "$60", "$46"],
            ["$106"],
        ),
        (
            ["$10 per hour or $46 flat. Find the minimum cost for four hours."],
            ["choose Option 1", "$40", "$46"],
            ["$86"],
        ),
        (
            [
                "Glade costs $55. Torch costs $39. Cost is my main concern. Any thoughts?"
            ],
            ["choose Torch", "$39"],
            ["$94"],
        ),
        (
            ["20 minutes, 8 minutes or 1 hour. Which is quickest?"],
            ["choose Option 2", "8 minutes"],
            [],
        ),
        (["Which is lighter: 5 kg or 940 g?"], ["choose Option 2", "940 g"], []),
        (["Which is lighter: 500 g or 940 g?"], ["choose Option 1", "500 g"], []),
        (
            ["15 cm, 21 cm and 54 cm. Pick the longest."],
            ["choose Option 3", "54 cm"],
            [],
        ),
    ],
)
def test_normal_chat(chat, turns, need, avoid):
    reply = converse(chat, turns)[-1]["response"]
    assert all(t in reply for t in need) and not any(t in reply for t in avoid), reply


@pytest.mark.parametrize(
    "text",
    [
        "I paid $4, $4, $9.",
        'He asked "which costs less, $10 or $11?"',
        "Which is lighter: 1 kg or 1 hour?",
        "Maybe $4 per week and $5 total. Which is cheaper?",
        "Draft a message about $8 and $11.",
        "How much is 1 hour 30 minutes?",
    ],
)
def test_no_implicit_operation(text):
    messages = [dict(role="user", content=text)]
    c = local_contract.read(messages, request_reading.read(messages))
    assert local_contract.checked(c) is None
