"""Restriction scope at the public chat boundary."""

from itertools import permutations
import pytest
from test_reply_completion import chat as chat, converse
from cael_unified import measured_choice

MASS = "Pax weighs 750 g, Lea weighs 0.5 kg and Zoe weighs 920 g."
DIST = "Glo spans 1.6 km. Bow spans 3 km. Nile spans 1.9 km."


@pytest.mark.parametrize(
    "turns,required,avoid",
    [
        (
            [MASS + " Which is lightest, excluding Lea?"],
            ["choose Pax", "Lea (excluded)", "750 g"],
            "choose Lea",
        ),
        (
            [MASS + " Apart from Lea, which is lightest?"],
            ["choose Pax", "Lea (excluded)"],
            "choose Lea",
        ),
        (
            [MASS + " Pick the lightest other than Pax and Lea."],
            ["choose Zoe", "Pax (excluded)", "Lea (excluded)"],
            "choose Lea",
        ),
        (
            [MASS + " Which is lightest excluding Lea?", "Include Lea."],
            ["choose Lea", "0.5 kg"],
            "excluded",
        ),
        (
            [MASS + " Which is lightest excluding the broken one?"],
            ["?", "exclude"],
            "choose Lea",
        ),
        (
            [MASS + " Which is lightest excluding the broken one?", "Lea."],
            ["choose Pax", "Lea (excluded)"],
            "choose Lea",
        ),
        (
            [
                MASS + " Which is lightest excluding Zoe?",
                "Actually, Pax weighs 410 g.",
                "Why?",
            ],
            ["Pax", "410 g", "Zoe (excluded)"],
            "750",
        ),
        (
            [DIST + " None of these routes may be at least 1.9 km. Pick the longest."],
            ["choose Glo", "1.9 km"],
            "choose Nile",
        ),
        (
            [
                "None of the routes can be longer than 2 km. "
                + DIST
                + " Pick the longest."
            ],
            ["choose Nile", "2 km", "3 km"],
            "choose Bow",
        ),
        (
            [DIST + " No path may exceed 1.9 km. Pick the longest."],
            ["choose Nile", "1.9 km"],
            "choose Bow",
        ),
        (
            [DIST + " Every path must be shorter than 1.9 km. Pick the longest."],
            ["choose Glo", "1.9 km"],
            "choose Nile",
        ),
        (
            [DIST + " No path may be shorter than 1.9 km. Pick the shortest."],
            ["choose Nile", "1.9 km"],
            "choose Glo",
        ),
        (
            [
                DIST
                + " All routes must be at most 2 km. Pick the longest excluding Nile."
            ],
            ["choose Glo", "Nile (excluded)", "2 km"],
            "choose Bow",
        ),
        (
            [DIST + " No path may exceed 2 km. Pick the longest.", "Lift the limit."],
            ["choose Bow", "3 km"],
            "fails",
        ),
        (
            [DIST + " No path may exceed 1 km. Which qualifies?"],
            ["None qualifies", "1 km"],
            "choose",
        ),
    ],
)
def test_visible(chat, turns, required, avoid):
    reply = converse(chat, turns)[-1]["response"]
    assert all(s in reply for s in required) and avoid not in reply, reply


def test_permutations():
    for items in permutations(
        [
            "Fin takes 12 min.",
            "Sam takes 17 min.",
            "Kai takes 21 min.",
            "No entry may exceed 20 minutes.",
        ]
    ):
        prompt = " ".join(items) + " Which is longest except Sam?"
        frame = measured_choice.read([dict(role="user", content=prompt)])
        assert frame and "choose Fin" in measured_choice.render(frame), prompt
        assert all(
            prompt[f.source[1] : f.source[2]] == f.text
            for f in frame.options + frame.limits
        )


@pytest.mark.parametrize(
    "change",
    [
        "Maybe exclude Lea.",
        "Do not exclude Lea.",
        'Sam said "exclude Lea".',
        "No advice, just listen.",
    ],
)
def test_no_spurious_exclusion(chat, change):
    answer = converse(chat, [MASS + " Which is lightest?", change])[-1]["response"]
    assert "Lea (excluded)" not in answer and "choose Pax" not in answer, answer
