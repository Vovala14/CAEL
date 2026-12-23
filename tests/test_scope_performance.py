"""Development checks for scoped operands, goals and dictionary lookup."""

import sqlite3
import pytest
from test_reply_completion import chat as chat, converse
from cael_unified import open_chat


@pytest.mark.parametrize("mixed", [True, False])
def test_noun_rank(mixed):
    db = sqlite3.connect(":memory:")
    try:
        db.executescript("""
        CREATE TABLE lemma(word, pos, rank, synset);
        CREATE INDEX lemma_word ON lemma(word);
        CREATE TABLE synset(id INTEGER PRIMARY KEY, hypernyms);
        INSERT INTO synset VALUES (1,'a'),(2,'b'),(3,'c');
        INSERT INTO lemma VALUES ('sample','noun',3,3),('sample','noun',2,2),('sample','verb',0,3);
        """)
        db.execute(
            "INSERT INTO lemma VALUES (?,'noun',1,1)",
            ("Sample" if mixed else "sample",),
        )
        assert open_chat.noun_parents(db, "sample", 2).fetchall() == [("a",), ("b",)]
        assert open_chat._lemma_key(db) == ("lower(l.word)" if mixed else "l.word")
    finally:
        db.close()


@pytest.mark.parametrize(
    "turns,required,forbidden",
    [
        (
            [
                "$14 an hour or $80 flat. I care about cost more than location. For six hours, which do you recommend?"
            ],
            ["choose Option 2", "$84", "$80"],
            [],
        ),
        (
            [
                "Cost matters most. $14 an hour or $80 flat. For five hours, which do you recommend?"
            ],
            ["choose Option 1", "$70", "$80"],
            [],
        ),
        (["I'd like a total. $3, $13 and $20."], ["$36"], ["choose"]),
        (
            ["$47 or $28. I'd like them side by side."],
            ["$47", "$28"],
            ["choose", "$75"],
        ),
        (
            ["I have a cap of $35. $35 or $43. Which is cheaper?"],
            ["choose Option 1", "$35", "$43"],
            [],
        ),
        (
            ["My choice must be under $35. $35 or $43. Which is cheaper?"],
            ["Neither", "$35", "$43"],
            ["choose"],
        ),
        (
            ["$18, $25 and $13. Write an email to Dina listing the three prices."],
            ["Dina", "$18", "$25", "$13"],
            ["$56"],
        ),
        (
            ["900 g, 700 g or 1 kg. We'd prefer the lightest choice."],
            ["choose Option 2", "700 g"],
            [],
        ),
        (
            ["I prefer to save money. Food costs $9 and a pass costs $12."],
            [],
            ["choose", "Option 1", "$21"],
        ),
        (["$41, $17, $41. We need the sum."], ["$99"], ["choose"]),
        (
            ["$8 a day versus $50 flat. I'd like to see the totals for seven days."],
            ["$56", "$50"],
            ["choose"],
        ),
        (
            ["Our quotes are $31, $29 and $39.", "Can you put those side by side?"],
            ["$31", "$29", "$39"],
            ["choose", "$99"],
        ),
    ],
)
def test_scope(chat, turns, required, forbidden):
    reply = converse(chat, turns)[-1]["response"].lower()
    assert all(s.lower() in reply for s in required), reply
    assert not any(s.lower() in reply for s in forbidden), reply
