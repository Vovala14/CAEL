"""General task-transfer development checks through Assistant.respond."""

import pytest
from test_reply_completion import chat as chat, converse
from cael_unified import knowledge, knowledge_query, quantity_graph


@pytest.mark.parametrize(
    "turns,required,forbidden",
    [
        [
            [
                "Our printer jammed twice. The replacement cartridge arrived damaged and I have order number Z318. Write a short email to the supplier asking for a replacement."
            ],
            ["replacement", "Z318", "damaged"],
            [],
        ],
        [
            [
                "I missed the practice because the train broke down. I have already paid for the session.",
                "Could you write a polite note to Amir about this?",
            ],
            ["Hi Amir", "practice", "train broke down", "paid"],
            [],
        ],
        [
            [
                "Tell Lia that I will bring the blue folders to the office on Tuesday at noon.",
                "Replace blue folders with green notebooks. Keep the rest.",
            ],
            ["Hi Lia", "green notebooks", "office", "Tuesday", "noon"],
            ["blue folders"],
        ],
        [
            [
                "Tell Mika that I'll send the invoice for $45 on Monday.",
                "Actually $54 instead of $45. Same day.",
            ],
            ["Hi Mika", "$54", "Monday", "invoice"],
            ["$45"],
        ],
        [
            [
                "I need to decline a dinner invitation because I'll be working late. Draft a polite reply in two sentences."
            ],
            ["Thank you", "can't accept", "working late"],
            ["[Day"],
        ],
        [
            [
                "I have 75 minutes before my 6 pm call. Updating the slides takes 25 minutes. Checking the figures takes 20 minutes. Rehearsing takes 30 minutes. Give me the order and start times."
            ],
            ["4:45pm", "6pm", "25 minutes", "20 minutes", "30 minutes"],
            [],
        ],
        [
            [
                "I need to leave at 9 am. Packing takes 15 minutes, breakfast takes 20 minutes, and walking to the station takes 10 minutes. Make a schedule working backwards."
            ],
            ["8:15am", "9am", "packing", "breakfast", "station"],
            [],
        ],
        [
            [
                "For our 40-minute meeting, introductions need 5 minutes, the demo needs 20 minutes, and the discussion needs 15 minutes. Demo after introductions. Make an agenda."
            ],
            [
                "5 minutes: introductions",
                "20 minutes: the demo",
                "15 minutes: the discussion",
            ],
            [],
        ],
        [
            [
                "A tank contains 5 litres. I drain 700 ml and then another 800 ml. How much water remains in litres?"
            ],
            ["7/2 litres", "(7/10)", "(4/5)"],
            [],
        ],
        [
            [
                "I have 36 stickers. I gave away 8 on Monday and 7 on Tuesday. How many stickers are left?"
            ],
            ["21 stickers", "(8)", "(7)"],
            ["36 = 36"],
        ],
        [
            [
                "Each shelf holds 9 mugs. We have 5 shelves. We added 4 mugs and then broke 2 mugs. How many mugs remain?"
            ],
            ["47 mugs", "(4)", "(2)"],
            [],
        ],
        [
            [
                "Why do metal objects feel colder than wooden ones at the same temperature?"
            ],
            ["heat", "skin", "temperature"],
            [],
        ],
        [
            ["Why does condensation form on the outside of a cold glass?"],
            ["condensation", "cool surface", "water vapor"],
            [],
        ],
        [["Why do hot air balloons rise?"], ["less dense", "buoyancy"], []],
        [
            ["How do I organise a small entryway so shoes and keys don't pile up?"],
            ["shoes", "keys", "assigned place"],
            ["take each part off"],
        ],
        [
            [
                "I need 3 packed lunches for a trip, no refrigerator. Give me a shopping list and a simple plan."
            ],
            ["Meal for 3", "Shopping list", "3 whole apples", "room-temperature"],
            ["passports"],
        ],
        [
            [
                "I bought a rug yesterday. It is too large for the room. How can I return it politely? Draft a message to the shop."
            ],
            ["rug", "too large", "return it"],
            [],
        ],
        [
            [
                "I need 4 batches with 9 pastries each. We already made 13. How many more pastries do we need?"
            ],
            ["23 pastries", "(4)*(9)", "(13)"],
            [],
        ],
    ],
)
def test_scope_chat(chat, turns, required, forbidden):
    reply = converse(chat, turns)[-1]
    body = reply["response"]
    assert all(token.casefold() in body.casefold() for token in required), body
    assert not any(token.casefold() in body.casefold() for token in forbidden), body
    assert reply["completion"]["visible"] == body
    assert reply["completion"]["route"] == reply["route"]


def test_safe_causal_passage():
    store = knowledge.KnowledgeStore()
    query = knowledge_query.KnowledgeQuery()
    wrong = store.relational_lookup(
        query.parse("Why do two people remember the same event differently?")
    )
    assert wrong is None
    answer = store.relational_lookup(
        query.parse("Why does condensation form on the outside of a cold glass?")
    )
    assert answer and answer["sources"] and answer["knowledge"]["relation"] == "causal"
    assert "cool surface" in answer["response"]


def test_ambiguous_container():
    answer = quantity_graph.reply(
        "A tank contains 5 litres. A jug contains 2 litres. I drain 700 ml. How much remains in litres?"
    )
    assert not answer or not answer.get("exact")
