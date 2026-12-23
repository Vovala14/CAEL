"""Scope of negation, reported speech, possibility and resolution, read by a one-dimensional cellular automaton.

Each word is a cell. Trigger words switch the cells to their right (or, for "any more" / "gone", to their left) into a
state, and the state spreads one cell per step until a boundary (punctuation, "but", "and", "because"...). After a few
synchronous steps the row settles, and every word carries one of:

    P  plain: said as true now                      "My blinds are dusty"
    N  negated state or desire                       "My blinds aren't dusty", "My son doesn't want a phone"
    X  resolved, no longer the case                  "The leak is fixed", "It isn't dusty any more"
    R  reported about someone else                   "She said her blinds are dusty"
    O  reported, but about me (counts as plain)      "The doctor told me I have high blood pressure"
    H  only possible or hypothetical                 "My son might want a phone"

Negation of an action ("won't start", "never replies", "can't sleep") is usually the problem itself, so only negated
states and desires (no, not, isn't, aren't, doesn't want/have/need) are triggers. A match that starts on the trigger
word itself ("not working", "no friends") stays plain: the trigger switches its neighbours, not itself.

No learning and no neural model: a fixed local rule table, run until the row stops changing.
"""
import re

TOKEN = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)?|\d+(?:[.,]\d+)?|[.,;:!?\"“”]")
BOUNDARY = set('. , ; : ! ? " “ ” but and although though because since while yet so then when whereas unless'.split())
FIRST = set("i i'm i've i'd i'll me my mine myself we we're we've our us".split())

NEG = set("no not isn't aren't wasn't weren't isnt arent nothing none without".split())
NEG_DESIRE = set("want wants need needs have has like likes".split())        # after doesn't/don't/didn't
AUX = set("doesn't don't didn't doesnt dont didnt".split())
REPORT = set('said says saying told tells thinks thought claims claimed reckons reckoned heard mentioned'.split())
PEOPLE = set('she he they her his their friend mum mom dad mother father sister brother wife husband partner boss doctor '
             'teacher neighbour neighbor colleague son daughter everyone somebody someone people'.split())
HYPO = set('might may maybe perhaps if whether wonder wondering suppose supposing hypothetically'.split())
RESOLVED_RIGHT = {('no', 'longer'), ('not', 'anymore')}
RESOLVED_LEFT = set('anymore gone fixed sorted cleared solved stopped resolved'.split())
RESOLVED_TAIL = set('now away completely already it itself up for good'.split())
SOCIAL = set('reply replies call calls ring rings text texts talk talks speak speaks visit visits come comes write writes '
             'message messages invite invites see sees answer answers ask asks'.split())
# a goal reached or a job done by me: "I passed my test", "we've finished the extension", "I fixed my bike"
DONE = set('passed aced completed finished fixed repaired sorted solved cleared stopped unblocked unclogged'.split())
OWNED = set('my our the a an his her their'.split())
DONE_LEAD = set("just finally already have has i've we've and then".split())
SPREAD = set('NXRHO')
NEG_REACH = 3                                              # "no limescale in my kettle": the kettle is still asserted


def tokens(text):
    # "3 a.m." and "e.g." are words, not sentence ends; same length, so positions still point into the original text
    text = re.sub(r"(?i)\b([ap])\.m\.|\b(e)\.g\.|\b(i)\.e\.", lambda m: m.group().replace('.', ' '), text or '')
    return [(m.group().lower().replace('’', "'"), m.start(), m.end()) for m in TOKEN.finditer(text)]


def _triggers(words):
    """Per cell: the state it switches its right neighbours into, and any state it switches leftwards."""
    right = [None] * len(words)
    left = [None] * len(words)
    for i, w in enumerate(words):
        nxt = words[i + 1] if i + 1 < len(words) else ''
        prev = words[i - 1] if i else ''
        if (w, nxt) in RESOLVED_RIGHT:
            right[i] = 'X'
        elif w in NEG and not (w == 'no' and prev in ('say', 'said', 'saying', 'says')):
            right[i] = 'N'                                 # "say no to extra work" asks how to refuse; nothing is negated
        elif w in AUX and nxt in NEG_DESIRE:
            right[i] = 'N'
        elif w in REPORT and not (w in ('says', 'saying') and prev not in PEOPLE):
            right[i] = 'R'                                 # "she says..." is reported; "the printer says offline" is not
        elif w in HYPO and not (w in ('might', 'may') and prev in FIRST and nxt in ('be', 'have')) \
                and not (w in ('if', 'whether') and prev in ('asked', 'ask', 'asks', 'asking', 'wonder', 'wondering', 'know', 'check',
                                                             'see', 'wondered')):   # "asked if my rates..." is an embedded question
            right[i] = 'H'                                 # "I might be depressed" is a hedged report about me, not a maybe
        if w in DONE and nxt in OWNED and (prev in FIRST or prev in DONE_LEAD):
            right[i] = 'X'                                 # "I passed my driving test": the test is behind them, not ahead
        if w in ('works', 'working', 'work') and nxt in ('now', 'again') and prev not in ('not', "doesn't", "isn't", "won't"):
            left[i] = 'X'                                  # "it works again": resolved
        elif w in RESOLVED_LEFT - {'anymore'}:
            if ((not nxt or nxt in BOUNDARY or nxt in RESOLVED_TAIL) and prev not in ('was', 'were', 'got', 'been', 'being', 'get')
                    and not (w == 'gone' and nxt in ('up', 'down'))):  # "the price has gone up" is a change, not resolved
                left[i] = 'X'                              # "I was stopped by the police" is passive, not "it's stopped"                              # "the leak is fixed now"; not "gone mouldy", "stopped working"
        elif w == 'anymore' or (w == 'more' and prev == 'any'):
            # "aren't dusty any more", "doesn't leak any more" are resolved; "never replies any more" and
            # "doesn't call any more" are the problem itself
            j = i - 1
            while j >= 0 and words[j] not in BOUNDARY:
                if words[j] in NEG or (words[j] in AUX and words[j + 1] not in SOCIAL):
                    left[i] = 'X'
                    break
                j -= 1
    return right, left


def run(words, max_steps=None):
    """Run the automaton to a fixed point; returns one state letter per word."""
    n = len(words)
    bound = [w in BOUNDARY for w in words]
    first = [w in FIRST for w in words]
    right, left = _triggers(words)
    state = ['P'] * n
    age = [0] * n                                          # how far a negation has travelled: "no" reaches a few words only
    for _ in range(max_steps or n + 2):
        new = list(state)
        new_age = list(age)
        for i in range(n):
            if bound[i]:
                new[i] = 'P'
                continue
            s = state[i]
            if i and not bound[i - 1]:
                if right[i - 1]:
                    s = right[i - 1]                       # a trigger switches its right neighbour
                    new_age[i] = 1
                elif state[i - 1] in SPREAD and s == 'P' and not (state[i - 1] == 'N' and age[i - 1] >= NEG_REACH):
                    s = state[i - 1]                       # a state spreads rightwards to plain cells
                    new_age[i] = age[i - 1] + 1
            if i + 1 < n and not bound[i + 1] and (left[i + 1] == 'X' or (state[i + 1] == 'X' and left[i + 1] is None
                                                                           and right[i] is None and s in 'PN')):
                if not right[i]:
                    s = 'X'                                # "any more", "gone", "fixed" switch leftwards to the boundary
            if s == 'R' and (first[i] or (i and state[i - 1] == 'O' and not bound[i - 1]) or
                             (i + 1 < n and state[i + 1] == 'O' and not bound[i + 1])):
                s = 'O'                                    # reported, but about me: "told me I have..."
            new[i] = s
        if new == state and new_age == age:
            break
        state, age = new, new_age
    return _carry_back(words, state)


PRONOUN = set("it that this they everything all".split())


def _carry_back(words, state):
    """"My laptop wouldn't turn on yesterday, but it's fixed now": the resolved clause's subject is a pronoun for what the
    clause before it said, so that clause is resolved too (VM test, 8 December 2026: a fixed laptop still got device
    fixes). Only the clause right before, in the same text."""
    clauses, start = [], 0
    for i, w in enumerate(words + ['.']):
        if i == len(words) or w in BOUNDARY:
            if i > start:
                clauses.append((start, i))
            start = i + 1
    for k in range(1, len(clauses)):
        a, b = clauses[k]
        head = words[a].split("'")[0]
        if head in PRONOUN and 'X' in state[a:b]:
            pa, pb = clauses[k - 1]
            for j in range(pa, pb):
                if state[j] in 'PN':
                    state[j] = 'X'
    return state


def read(text):
    """[(word, start, end, state)] for a text."""
    toks = tokens(text)
    states = run([t[0] for t in toks])
    return [(w, a, b, s) for (w, a, b), s in zip(toks, states)]


def live(text):
    """The text with resolved ("it's fixed now", "I passed my test") and merely possible ("we might move it") words
    blanked: what is still the case, for readers that pick a topic from keywords."""
    out = list(text or '')
    for w, a, b, s in read(text):
        if s in 'XH':
            out[a:b] = ' ' * (b - a)
    return ''.join(out)


def state_at(cells, pos):
    """The state of the word covering (or starting at, or nearest after) a character position."""
    for w, a, b, s in cells:
        if a <= pos < b or a >= pos:
            return s
    return 'P'


def asserted(cells, pos, question=False):
    """True when the words at pos are said as true now (or, in a question, asked about as possibly true)."""
    s = state_at(cells, pos)
    return s in 'PO' or (question and s == 'H')
