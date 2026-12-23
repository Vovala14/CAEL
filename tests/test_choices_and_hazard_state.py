"""Pass 10: choices and limits are read apart, and a hazard is judged by whether it is active now.

Each case states a rule, not a phrasing; the wordings here were written for the tests and are not the sealed sets.
"""
import pytest

from cael_unified import cards, chat_record as cr, smoke_state as ss


def _decide(*turns):
    messages = []
    for i, turn in enumerate(turns):
        if i:
            messages.append(dict(role='assistant', content='Noted.'))
        messages.append(dict(role='user', content=turn))
    return cr.reply(messages)


@pytest.mark.parametrize('turns, winner', [
    # a place, a whole budget or a spending cap is never a third option
    (["Our office is downtown. Pickle Co quotes $90 and Rye & Co quotes $70. Up to $80. Which caterer?"], 'Rye & Co'),
    (["Max $200. Harbor Bikes is $240, Dune Bikes is $180. Which shop?"], 'Dune Bikes'),
    # the part of a budget meant for this choice is the limit, not the whole
    (["We have $5,000 overall and $400 of that is for flowers. Bloom quotes $450, Petal quotes $380. Which florist?"], 'Petal'),
    # every hard limit is checked: size, day, price and access together
    (["Van for 6 by Friday, up to $300, needs a ramp. Ash: 7 seats, $280, Thursday, no ramp. "
      "Elm: 8 seats, $290, Thursday, ramp. Oak: 5 seats, $200, Wednesday, ramp. Which van?"], 'Elm'),
    # one changed fact is updated and the choice made again
    (["Room for 6. The loft seats 6 and the cellar seats 9. Which?", "Now we're 8 people."], 'cellar'),
    (["Two quotes: Ivy $300, Moss $250. Budget $280. Which?", "Correction: Moss is $320."], None),
])
def test_only_offered_options_and_every_limit(turns, winner):
    out = _decide(*turns)
    assert out, turns
    text = out['response']
    if winner is None:
        assert text.startswith('Neither') or 'neither' in text.casefold() or 'none' in text.casefold()
    else:
        assert text.startswith(f"I'd choose {winner}") or text.startswith(f"I'd choose the {winner}"), text


def test_a_place_or_budget_is_not_an_option():
    record = cr.build([dict(role='user', content="The party is at the north end of town. Max $50. "
                                                 "Lark is $45 and Wren is $60. Which band?")])
    assert record.options == ['Lark', 'Wren']


def _state(*turns):
    tracker = ss.ElectricalSmoke()
    return cards.active_hazards(list(turns), tracker), tracker


@pytest.mark.parametrize('turns', [
    ["Steam pours out of the pressure cooker valve while it cooks. Is that normal?"],
    ["Butter burnt in the pan and smoked a bit. I took it off the heat and the smoke has cleared."],
    ["A bit of pastry fell on the grill element and smoked. It's stopped now. How do I clean it?"],
])
def test_ordinary_or_stopped_smoke_is_not_an_emergency(turns):
    active, _ = _state(*turns)
    assert not active


def test_stopped_electrical_smoke_is_not_safe_to_use():
    turns = ["The hairdryer let out a puff of smoke and smelled of burning plastic.",
             "I unplugged it and nothing's smoking now. Can I use it again?"]
    active, tracker = _state(*turns)
    assert not active
    reply = ss.equipment_reply(tracker, turns[-1])
    assert reply and 'out of use' in reply['response'] and 'electrician' in reply['response']


@pytest.mark.parametrize('turns', [
    ["The desk fan smoked for a moment earlier and then stopped.", "I switched it back on and it's smoking again."],
    ["The router made a crackling sound and smoke came out of it."],
])
def test_fresh_electrical_smoke_is_active(turns):
    active, _ = _state(*turns)
    assert active
