"""Orthogonal tests for normalized records and visible dispatch."""
from dataclasses import asdict
from decimal import Decimal

import pytest

from cael_unified import message_tasks as mt, plan_tasks as pt, request_reading
from test_request_transfer_rc5 import record, user
from test_reply_completion import chat, converse


@pytest.mark.parametrize("scenario,description,options,limits,chosen", [
    ("cost", "Forge comes to $42. Vale comes to $58. I have $50 to spend.",
     (mt.DecisionOption("Forge", Decimal(42)), mt.DecisionOption("Vale", Decimal(58))),
     {"cost": Decimal(50), "cost_exclusive": False}, "Forge"),
    ("date", "Pine is due to arrive on Monday. Birch is due to arrive on Wednesday. Tuesday is the latest I can take delivery.",
     (mt.DecisionOption("Pine", arrival="monday"), mt.DecisionOption("Birch", arrival="wednesday")),
     {"deadline": "tuesday", "deadline_exclusive": False}, "Pine"),
    ("access", "Loft has stairs at the only entrance. Hall has a ramp at the entrance. I need a route without stairs.",
     (mt.DecisionOption("Loft", step_free=False), mt.DecisionOption("Hall", step_free=True)),
     {"step_free": True}, "Hall"),
    ("conflict", "Dock comes to $38 and arrives Thursday. Mill comes to $51 and arrives Monday. I have $50 to spend. Tuesday is the latest I can take delivery.",
     (mt.DecisionOption("Dock", Decimal(38), arrival="thursday"), mt.DecisionOption("Mill", Decimal(51), arrival="monday")),
     {"cost": Decimal(50), "cost_exclusive": False, "deadline": "tuesday", "deadline_exclusive": False}, None),
])
def test_orthogonal_decision(chat, scenario, description, options, limits, chosen):
    prompt = description + " I'd appreciate your recommendation."
    control = mt.DecisionRequest(options, limits, "cost" if scenario == "conflict" else None)
    assert mt.solve_decision(control)[0] == chosen
    result = request_reading.read([user(prompt)])
    observed = dict(actions=[task.action for task in result.tasks],
                    decision=asdict(result.decision) if result.decision else None)
    expected = dict(actions=["decide"], decision=asdict(control))
    replies = converse(chat, [prompt])
    text = replies[-1]["response"]
    record("ortho-" + scenario, [prompt], replies, observed, expected,
           (f"I'd choose {chosen} because" in text if chosen else "Neither option" in text))


def test_orthogonal_indirect_draft(chat):
    turns = ["I'd like Sam to know that the handoff is on Monday at 1 pm.",
             "The time should move to 3 pm."]
    expected = mt.Message("Sam", "the handoff is on Monday at 3 pm", turn=0,
                          schedule=(mt.ScheduleFact("day", "Monday", 0), mt.ScheduleFact("time", "3 pm", 2)),
                          source_body="the handoff is on Monday at 1 pm")
    assert mt.schedule_matches(expected, "Hi Sam, the handoff is on Monday at 3 pm.")
    replies = converse(chat, turns)
    observed = mt.read_message([user(turns[0]), dict(role="assistant", content=replies[0]["response"]), user(turns[1])])
    record("ortho-draft", turns, replies, asdict(observed), asdict(expected),
           replies[-1]["response"] == "Hi Sam, the handoff is on Monday at 3 pm.")


@pytest.mark.parametrize("minutes,first", [(17, False), (12, False), (12, True)])
def test_orthogonal_fixed_plan(chat, minutes, first):
    main = (f"I have {minutes} minutes. Can you set up a schedule? "
            "Scanning will take 6 minutes, and filing will take 8 minutes. File after scanning.")
    math = "What's 19 plus 12?"
    text = f"{math} {main}" if first else f"{main} {math}"
    control = pt.Plan(minutes, (("scanning", 6), ("filing", 8)), ((0, 1),))
    expected = dict(actions=["calculate", "plan"], plan=asdict(control))
    reading = request_reading.read([user(text)])
    plan = next((task.plan for task in reading.tasks if task.plan), None)
    observed = dict(actions=sorted(t.action for t in reading.tasks), plan=asdict(plan) if plan else None)
    replies = converse(chat, [text])
    visible = replies[-1]["response"]
    record(f"ortho-plan-{minutes}-{first}", [text], replies, observed, expected,
           pt.build(control)[0] in visible and "31" in visible)


def test_orthogonal_smoke_safe_draft(chat):
    turns = ["Smoke is coming from the socket near the stairs.",
             "Firefighters checked the socket near the stairs. Their inspection found no remaining fire danger. "
             "I still need an electrician. Please text Jo that the meeting is at noon.",
             "Smoke is coming from the socket near the stairs again."]
    replies = converse(chat, turns)
    expected = ["active", "clearance", "active"]
    actual = ["active" if "fire" in row.get("hazards", []) else row.get("electrical_status") for row in replies]
    visible = replies[1]["response"].lower()
    record("ortho-smoke", turns, replies, actual, expected,
           "hi jo, the meeting is at noon." in visible and "out of use" in visible and "outside" in replies[2]["response"])
