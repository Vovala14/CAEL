"""Public chat, including unknown nouns and relations."""

import pytest
from test_reply_completion import chat as chat, converse

WEIGHT = "Pico weighs 850 g. Luna weighs 1.2 kg. Which should I carry if I want the lightest one?"
TIME = "Willow takes 90 minutes and Fir takes 2 hours. Which is quicker?"
COUNT = "Jin banks 18 zargs. Elle banks 24 zargs. Who has more?"

RANK = "Birch takes 40 minutes. My cap is 35 minutes. 15 minutes for Alder and 30 minutes for Pine. Pick the longest."
MASS = "Rae weighs 3 kg, Lou weighs 5 kg and Nik weighs 7 kg. Which is lightest?"


@pytest.mark.parametrize(
    "turns,need,avoid",
    [
        (
            ["Choose the longest: 9 cm for Kelp, 105 mm for Iris and 12 cm for Fern."],
            ("choose Fern", "12 cm", "105 mm", "9 cm"),
            "choose Kelp",
        ),
        (
            [
                "I can't go beyond 4 hours. Red takes 3 hours. Tan takes 5 hours. Which works?"
            ],
            ("choose Red", "4 hours", "5 hours"),
            "choose Tan",
        ),
        ([RANK], ("choose Pine", "35 minutes", "Birch", "Alder"), "choose Birch"),
        ([RANK, "Remove the cap."], ("choose Birch", "40 minutes"), "35 minutes"),
        (
            [RANK, "Exclude Pine."],
            ("choose Alder", "Pine (excluded)", "35 minutes"),
            "choose Pine",
        ),
        (
            [MASS, "Don't pick Rae."],
            ("choose Lou", "Rae (excluded)", "5 kg"),
            "choose Rae",
        ),
        ([MASS, "Lou doesn't weigh 5 kg."], ("Lou", "?"), "choose"),
        (
            [MASS, "Lou doesn't weigh 5 kg.", "Lou weighs 2 kg."],
            ("choose Lou", "2 kg"),
            "5 kg",
        ),
        (
            [
                "I prefer under 4 kg. Lou weighs 5 kg, Rae weighs 6 kg, Nik weighs 7 kg. Pick the lightest."
            ],
            ("choose Lou", "optional"),
            "None qualifies",
        ),
        (
            [MASS, "Exclude Nik.", "Actually, Lou weighs 2 kg.", "Why?"],
            ("Lou is lighter", "2 kg", "Nik (excluded)"),
            "5 kg",
        ),
        (
            ["Rae weighs 3 kg, not 4 kg. Lou weighs 5 kg. Which is lighter?"],
            ("choose Rae", "3 kg"),
            "4 kg",
        ),
        (
            [RANK, "The limit is now 50 minutes."],
            ("choose Birch", "40 minutes"),
            "35 minutes",
        ),
        (
            [RANK, "Exclude Alder.", "Remove the cap.", "Exclude Birch."],
            ("choose Pine", "Alder (excluded)", "Birch (excluded)"),
            "35 minutes",
        ),
        (
            [RANK, "Exclude Pine.", "Restore Pine."],
            ("choose Pine", "35 minutes"),
            "excluded",
        ),
    ],
)
def test_scoped_changes(chat, turns, need, avoid):
    text = converse(chat, turns)[-1]["response"]
    assert all(s in text for s in need) and avoid not in text, text


def test_revoke_one_bound(chat):
    ask = "My minimum is 18 minutes. " + RANK
    turns = converse(
        chat, [ask, "The cap no longer applies.", "Pick the shortest instead."]
    )
    assert "choose Pine" in turns[0]["response"]
    assert "choose Birch" in turns[1]["response"]
    assert (
        "choose Pine" in turns[2]["response"] and "18 minutes" in turns[2]["response"]
    )


def test_search_noun_phrase(chat, monkeypatch):
    from cael_unified import web_search

    monkeypatch.setenv("CAEL_WEB_SEARCH", "1")
    url = "https://archive.example.org/releases/892"
    pages = {
        url: "Lumina 8.9.2\nRelease date: March 11, 2025",
        url + "b": "Lumina 8.9.1\nRelease date: March 10, 2025",
    }
    calls = []

    def search(query, **kw):
        calls.append(query)
        return (
            [
                web_search.Result("Lumina", key, "", "fixture")
                for key in reversed(pages)
            ],
            ["fixture"],
        )

    monkeypatch.setattr(web_search, "search", search)
    monkeypatch.setattr(
        web_search,
        "read_page",
        lambda url, **kw: dict(status="read", text=pages[url], url=url),
    )
    turn = (
        "Search online for the release date of Lumina 8.9.2 using archive.example.org."
    )
    reply = converse(chat, [turn])[-1]
    assert "March 11, 2025" in reply["response"] and url in reply["response"], reply[
        "response"
    ]
    assert len(calls) == 1 and "site:archive.example.org" in calls[0]
    pages.pop(url)
    reply = converse(chat, [turn])[-1]
    assert not reply["sources"] and reply["evidence"]["state"] == "insufficient"
    calls.clear()
    converse(chat, [RANK])
    assert not calls


@pytest.mark.parametrize(
    "turns,need,avoid",
    [
        (
            [
                "The limit is 30 minutes. Arbor takes 33 min and Gate takes 38 min. Which works?"
            ],
            ("Neither", "30 minutes", "33 min", "38 min"),
            "seats",
        ),
        (
            ["With 950 ml in Tide and 1 litre in Wave, which holds less?"],
            ("choose Tide", "950 vs 1000 ml"),
            "1,950",
        ),
        (
            [
                "With 950 ml in Tide and 1 litre in Wave, which holds less?",
                "Actually, 750 ml in Wave.",
                "Why?",
            ],
            ("Wave", "750 ml", "950 ml"),
            "1 litre",
        ),
        (
            [
                "The minimum is 3 kg. Finch weighs 2 kg; Leo weighs 3000 g. Which qualifies?"
            ],
            ("choose Leo", "3000 g", "3 kg"),
            "choose Finch",
        ),
        (
            [
                "20 minutes for Plum, 34 minutes for Rye. My cap is 25 minutes. Which fits?",
                "My cap is now 19 minutes.",
            ],
            ("Neither", "19 minutes"),
            "25 minutes",
        ),
        (
            ["Which is lighter? 2 kg for Lime versus 2100 g for Coal."],
            ("choose Lime", "2000 vs 2100 g"),
            "mg",
        ),
        (
            ["6 sparks for Vega and 8 sparks for Dusk. Which has more?"],
            ("choose Dusk", "8 sparks", "6 sparks"),
            "choose Vega",
        ),
        (
            [
                "Sky takes 22 minutes. Deep takes 31 minutes. 25 minutes is my limit. Which works?"
            ],
            ("choose Sky", "25 minutes", "31 minutes"),
            "choose Deep",
        ),
        (
            [
                "The maximum is 1 hour. 45 minutes for Wind, 1 hour for Sun. Which is longer?"
            ],
            ("choose Sun", "45 minutes", "1 hour"),
            "choose Wind",
        ),
    ],
)
def test_role_binding(chat, turns, need, avoid):
    text = converse(chat, turns)[-1]["response"]
    assert all(s in text for s in need) and avoid not in text, text


@pytest.mark.parametrize(
    "prompt",
    [
        "2 kg from Lime versus 3 kg to Coal. Which is heavier?",
        "With 5 sparks for Lime and 2 sparks for Coal.",
        "The limit is 4 kg. Maybe 5 kg for Lime and 3 kg for Coal. Which fits?",
        "The limit is 4 kg. 5 kg for Lime and 3 minutes for Coal. Which fits?",
    ],
)
def test_unbound(chat, prompt):
    assert converse(chat, [prompt])[-1]["route"] != "chat/local-decide"


def test_preview_is_not_a_confirmed_edit(chat):
    replies = converse(
        chat,
        [
            TIME,
            "What if I want the longest instead?",
            "Actually, Fir takes 80 minutes.",
        ],
    )
    assert "choose Fir" in replies[1]["response"]
    assert (
        "choose Fir" in replies[2]["response"] and "shorter" in replies[2]["response"]
    )


def test_unit_abbreviation(chat):
    reply = converse(chat, ["Neo takes 240 ms. Law takes 1 second. Which is quicker?"])[
        0
    ]["response"]
    assert "choose Neo" in reply and "240 ms" in reply


@pytest.mark.parametrize(
    "turns,required,excluded",
    [
        ([WEIGHT], ("choose Pico", "lighter", "850 g", "1.2 kg"), "choose Luna"),
        (
            [WEIGHT, "Actually, Luna weighs 700 g.", "Why?"],
            ("Luna is lighter", "700 g", "850 g"),
            "1.2 kg",
        ),
        (
            [WEIGHT, "And the other one?"],
            ("other option is Luna", "1.2 kg"),
            "choose Luna",
        ),
        ([TIME], ("choose Willow", "shorter", "90 minutes", "2 hours"), "seats"),
        (
            [TIME, "What if I want the longest instead?"],
            ("choose Fir", "longer", "2 hours"),
            "seats",
        ),
        (
            [
                "I need at least 2 liters. Reef holds 1800 ml, Bay holds 3 L. Which fits?"
            ],
            ("choose Bay", "1800 ml", "2 liters"),
            "choose Reef",
        ),
        (
            ["Max 400 g. Bolt weighs 500 g, Dot weighs 0.7 kg. Which qualifies?"],
            ("Neither", "400 g", "0.7 kg"),
            "choose",
        ),
        (
            ["Oak weighs 1 kg and Ash weighs 1000 g. Which is lighter?"],
            ("equal", "1 kg", "1000 g"),
            "choose",
        ),
        ([COUNT], ("choose Elle", "24 zargs", "18 zargs"), "choose Jin"),
        (
            [COUNT, "Actually, Jin banks 30 zargs."],
            ("choose Jin", "30 zargs", "24 zargs"),
            "18 zargs",
        ),
        ([COUNT, "What about 13 times 5?"], ("65",), "zargs"),
    ],
)
def test_outcome(chat, turns, required, excluded):
    reply = converse(chat, turns)[-1]["response"]
    assert all(s in reply for s in required) and excluded not in reply, reply


@pytest.mark.parametrize(
    "turns",
    [
        [TIME, "What is the fastest bird?"],
        [WEIGHT, "Maybe Luna weighs 20 g."],
        ["Jun has 13 glints and El has 6 glints."],
        ["Jun earns 13 glints and El spends 6 glints. Who has more?"],
        ["Jun has 13 glints and El has 6 blobs. Who has more?"],
    ],
)
def test_scope(chat, turns):
    assert converse(chat, turns)[-1]["route"] != "chat/local-decide"
