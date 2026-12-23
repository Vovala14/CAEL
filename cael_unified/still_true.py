"""A small record of what the conversation said happened, and whether each thing is still the case.

Each user clause is read by the scope automaton (scope.py) and kept with the turn that said it:

    current    said as true now                     "My laptop won't turn on"
    resolved   fixed, passed, sorted, gone          "it's fixed now", "I passed my driving test"
    proposed   only possible or planned             "we might move it to Saturday"

Readers that pick a topic from keywords use scope.live() so resolved and proposed things don't start advice. This
module answers the follow-up that only makes sense against the record: "What should I do?" after the only problem was
fixed is not a request to fix it again (VM test, 8 December 2026). No learning: the scope rules and fixed patterns.
"""
import re

from . import scope

VAGUE = re.compile(r"(?i)^\s*(?:so,?\s+)?(?:what (?:should|do|can|shall) (?:i|we) do(?: now| next| about it)?|what now|now what|"
                   r"what next|what's next|any (?:tips|advice|ideas)|what do you (?:think|suggest|recommend))\s*[?.!]*\s*$")
CONTENT = re.compile(r"[A-Za-z]{3,}")
STOP = set("the and but now yesterday today this that was were have has had just really still again with for from "
           "it's its they them then when what will would could should".split())


def record(messages):
    """[(turn index, clause text, status)] for the user turns."""
    out = []
    users = [m.get('content', '') for m in messages if isinstance(m, dict) and m.get('role') == 'user']
    for i, text in enumerate(users):
        cells = scope.read(text)
        clause, states = [], []
        for w, a, b, s in cells + [('.', len(text), len(text), 'P')]:
            if w in scope.BOUNDARY:
                if clause:
                    status = 'resolved' if 'X' in states else 'proposed' if 'H' in states else 'current'
                    out.append((i, text[clause[0]:clause[1]], status))
                clause, states = [], []
                continue
            clause = [clause[0] if clause else a, b]
            states.append(s)
    return out


def _content(text):
    return [w for w in CONTENT.findall(text.lower()) if w not in STOP]


def _turned(text):
    for pat, rep in ((r"\bI'm\b", "you're"), (r"\bI've\b", "you've"), (r"(?i)\bmy\b", 'your'), (r"(?i)\bme\b", 'you'),
                     (r"\bI\b", 'you'), (r"(?i)\bour\b", 'your'), (r"(?i)\bwe\b", 'you')):
        text = re.sub(pat, rep, text)
    return text.strip(' .!')


def reply(messages, answer):
    """For a vague "what should I do?" when everything said so far is already resolved: say so, instead of advice for
    a problem that is gone. None otherwise."""
    if not isinstance(answer, dict) or not isinstance(messages, list):
        return None
    users = [m.get('content', '') for m in messages if isinstance(m, dict) and m.get('role') == 'user']
    if len(users) < 2 or not VAGUE.match(users[-1]):
        return None
    earlier = [r for r in record(messages) if r[0] < len(users) - 1 and _content(r[1])]
    if not earlier or any(status == 'current' and _problem(text) for _, text, status in earlier):
        return None
    done = [text for _, text, status in earlier if status == 'resolved']
    if not done or any(status == 'proposed' for _, _, status in earlier):
        return None
    route = str(answer.get('route', ''))
    if not re.match(r"chat/(?:goal-general|general|followup-noted|general-answer|reader|thinking|advice|talk-unsure|guard-unsure)", route):
        return None                                    # a route that already speaks to the new stage (a new driver) keeps it
    told = _turned(' '.join(users[i].strip().rstrip('.!') for i in sorted({i for i, _, s in earlier if s == 'resolved'})))
    return dict(response=f"From what you said, {told[0].lower() + told[1:]}, so there's nothing that needs fixing right now. "
                         "If it happens again, note what was going on just before; that's the detail that helps most. "
                         "Is there something else about it you'd like a hand with?",
                route='chat/resolved-followup', replaced_route=route, sources=[],
                details='every problem in the conversation was said to be resolved')


PROBLEM = re.compile(r"(?i)\b(?:won't|wouldn't|can't|couldn't|doesn't|didn't|isn't|broke\w*|broken|stuck|leak\w*|crash\w*|"
                     r"fail\w*|hurts?|pain|problem|issue|error|keeps?|stopped|dead|lost|slow|noisy|beep\w*)\b")


def _problem(text):
    return bool(PROBLEM.search(text))
