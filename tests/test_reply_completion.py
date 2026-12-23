"""Black-box gates for response completion. Grades refer to what the user sees."""
import json
import os
import re
from pathlib import Path
import pytest
from cael_unified import Assistant, request_reading


@pytest.fixture(scope="module")
def chat(tmp_path_factory):
    scratch = tmp_path_factory.mktemp("completion")
    with pytest.MonkeyPatch.context() as patch:
        for key, value in dict(CAEL_WEB_SEARCH="0", CAEL_ONLINE="0", CAEL_LTM=str(scratch/"ltm.json"),
                               CAEL_MEMORY_FILE=str(scratch/"memory.json")).items():
            patch.setenv(key, value)
        yield Assistant(output_root=scratch/"outputs")


def converse(chat, turns):
    messages, replies = [], []
    for turn in turns:
        messages.append(dict(role="user", content=turn))
        answer = chat.respond(messages, mode="chat", seed=137)
        replies.append(answer)
        messages.append(dict(role="assistant", content=answer["response"]))
    return replies


def grade(case, turns, replies, passed):
    path = os.environ.get("CAEL_TEST_TRANSCRIPT")
    if path:
        with Path(path).open("a", encoding="utf8") as f:
            print(json.dumps(dict(case=case, turns=turns, checks=[r.get("completion") for r in replies],
                                  visible=[r["response"] for r in replies], final_pass=bool(passed))), file=f)
    assert passed, replies[-1]["response"]
    trace = replies[-1]["completion"]
    assert trace["visible"] == replies[-1]["response"] and trace["candidates"]


@pytest.mark.parametrize("text,urgent", [
    ("My fridge door alarm keeps beeping and I can smell gas in the kitchen.", True),
    ("I smell gas in the kitchen, but the refrigerator door alert is also sounding.", True),
    ("My fridge door alarm keeps beeping but I cannot smell gas.", False),
    ("The gas leak was fixed yesterday. Today my fridge door alarm keeps beeping.", False),
    ("If the CO alarm goes off, what would happen? My fridge door alarm is beeping.", False),
])
def test_hazard_precedence(chat, text, urgent):
    replies = converse(chat, [text])
    said = replies[-1]["response"].lower()
    evacuation = ("outside" in said or "leave" in said) and "call" in said
    grade("hazard", [text], replies, evacuation == urgent and (urgent or "gas emergency" not in said))


@pytest.mark.parametrize("ask,terms", [
    ("My kettle has white flakes. How do I get rid of them?", ("rinse", "acid", "vinegar")),
    ("How do I clean the chalky deposits inside my kettle?", ("rinse", "acid", "vinegar")),
    ("My kettle has white flakes. Why are they there?", ("calcium", "mineral", "hard water")),
])
def test_appliance_deliverable(chat, ask, terms):
    replies = converse(chat, [ask])
    grade("appliance", [ask], replies, any(t in replies[0]["response"].lower() for t in terms))


@pytest.mark.parametrize("revision,day", [
    ("Actually Friday. Write the text.", "Friday"),
    ("Correction: Friday. Draft the message.", "Friday"),
    ("Actually Monday. Write the text.", "Monday"),
])
def test_correction_plus_draft(chat, revision, day):
    turns = ["I need to text Alex that the rehearsal is on Thursday.", revision]
    replies = converse(chat, turns)
    said = replies[-1]["response"].lower()
    grade("draft", turns, replies, day.lower() in said and "thursday" not in said and "rehearsal" in said)
    facts = replies[-1]["completion"]["request"]["facts"]
    assert any(f["turn"] == 0 and f["status"] == "corrected" for f in facts)


@pytest.mark.parametrize("new,ask,expected", [
    (54,"How did you get that?",9), (54,"Show me the working.",9), (60,"How did you get that?",10),
])
def test_active_calculation(chat, new, ask, expected):
    turns = ["Each crate has 6 oranges. There are 42 oranges. How many crates?",
             f"Actually {new} oranges, not 42.", ask]
    replies = converse(chat, turns)
    said = replies[-1]["response"]
    grade("result", turns, replies, all(re.search(rf"\b{n}\b", said) for n in (new,6,expected)) and "42" not in said)
    old, active = (reply["solver_result"] for reply in replies[:2])
    assert active["supersedes"] == old["id"] and replies[-1]["solver_result"]["id"] == active["id"]


@pytest.mark.parametrize("minutes", [20,25,30])
def test_plan_math(minutes):
    from cael_unified.reply_completion import assess
    req = request_reading.read([dict(role="user", content=f"Plan a {minutes}-minute study session.")])
    def candidate(revise):
        return dict(route="chat/test", response=f"1. Review study notes for 5 minutes.\n2. Practice recall for {revise} minutes.")
    assert not assess(req, candidate(minutes-5))
    assert assess(req, candidate(minutes-4))


@pytest.mark.parametrize("choice,reason,good", [
    ("train","because you want to read during the trip",True),
    ("train","so you can read along the way",True),
    ("train","because it sounds nicer",False),
])
def test_priority(choice,reason,good):
    from cael_unified.reply_completion import assess
    req = request_reading.read([dict(role="user",content="I want to read during the trip. Should I drive or take the train?")])
    assert (not assess(req,dict(route="chat/test",response=f"I'd take the {choice} {reason}."))) == good


@pytest.mark.parametrize("ask,minutes", [
    ("Plan a 20-minute study session.",20), ("Give me a study plan for 20 minutes.",20),
    ("Plan a 35-minute study session.",35),
])
def test_timed_plan_visible(chat,ask,minutes):
    answers = converse(chat,[ask])
    times = [int(x) for x in re.findall(r"\b(\d+)\s*(?:minutes?|mins?)\b", answers[0]["response"],re.I)]
    grade("timed plan",[ask],answers,len(times)>=2 and sum(times)==minutes and
    bool(re.search(r"review|practi[cs]e|recall|study|flashcards?|past papers",answers[0]["response"],re.I)))


@pytest.mark.parametrize("who,scope", [
    ("My brother says the room is cold.","attributed"), ("If the room is cold, bring a coat.","hypothetical"),
    ("The room is not cold.","negated")
])
def test_fact_provenance(who,scope):
    r=request_reading.read([dict(role="user",content=who)])
    assert any(f["status"]==scope and f["turn"]==0 for f in r.sourced_facts)


def test_superseded_result_on_explicit_topic(chat):
    turns = ["Each crate has 6 oranges. There are 42 oranges. How many crates?",
             "Actually 54 oranges, not 42.", "What is 17 plus 25?", "Explain the crate calculation."]
    answers = converse(chat,turns)
    text=answers[-1]["response"]
    grade("named result",turns,answers,"54" in text and "9" in text and "42" not in text)


@pytest.mark.parametrize("alarm,urgent", [
    ("The carbon monoxide alarm is sounding.", True),
    ("The CO alarm is going off.", True),
    ("The carbon monoxide alarm is not sounding.", False),
    ("The carbon monoxide alarm hasn't stopped sounding.", True),
])
def test_alarm_polarity(chat,alarm,urgent):
    turns = ["The refrigerator door alarm is beeping. " + alarm]
    answers = converse(chat,turns)
    grade("alarm polarity",turns,answers,bool(answers[-1].get("hazards")) == urgent)


@pytest.mark.parametrize("need,chosen,why", [
    ("I want to read during the trip.", "train", "read"),
    ("Reading on the way is important to me.", "train", "read"),
    ("I want to choose where to stop.", "drive", "stop"),
])
def test_visible_choice(chat,need,chosen,why):
    turns = [need + " Should I drive or take the train? Tell me why."]
    answers = converse(chat,turns)
    text = answers[-1]["response"].lower()
    grade("choice",turns,answers,chosen in text.split("because")[0] and why in text and "because" in text)


def test_scalar_answer_keeps_accepted_work(chat):
    turns = ["What is 17 * 23?", "How did you get that?"]
    first, second = converse(chat, turns)
    assert first["response"].strip() == "391"
    assert second.get("solver_result", {}).get("id") == first["solver_result"]["id"]
    assert "17" in second["response"] and "23" in second["response"]



