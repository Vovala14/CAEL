"""One representation of the current request (19 December 2026).

Drafts, plans, comparisons, sums and explanations used to be read by different readers, each with its own idea of
what the user had asked, what was still true and what a follow-up pointed at. This module reads the conversation
once into a single `State`, and every reply - whichever layer wrote it - is checked against that same state before
it is sent:

    kind        the deliverable: draft | plan | compare | calc | explain | chat
    thread      the user turn that asked for the deliverable the latest turn belongs to; side questions in between
                are kept apart as `asides`, and "back to the message" / "for the plan" pick the thread by its kind
    facts       what is true now. A correction replaces only the fact of the same slot (the same unit, the same day
                slot, the same thing the user has or lacks); the replaced values go to `superseded`
    removed     things the user asked to leave out ("don't mention the commute")
    hard        constraints the answer must keep: a money cap, a word cap, things ruled out (a diet, missing
                equipment), days that can't be used, needs an option must meet
    prefs       what the user would like, used only to break ties
    options     the options of a comparison, each with its cost as said (amount and the unit it is per)

`problems(state, reply)` lists what a reply gets wrong against the state: it doesn't deliver the kind asked for,
repeats a superseded or removed detail, breaks a hard constraint, compares unlike units, carries instructions meant
for CAEL inside the user's draft, or asks a question when nothing blocks the answer. The assistant uses it to choose
between the reply it has and replies rebuilt from this state (assistant.respond).

Reading is by sentence shape and word meaning (dictionary glosses and hypernyms); no phrases are copied from test
rows.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction

NUMW = r"(?:\d+(?:\.\d+)?|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty)"
WORDN = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8,
         'nine': 9, 'ten': 10, 'eleven': 11, 'twelve': 12, 'fifteen': 15, 'twenty': 20}
DAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
# the grammar of correcting: words that say the turn replaces something said before
CORRECTING = re.compile(r"(?i)^\s*(?:(?:oh|ok|okay|sorry|oops|wait|hmm|no|nope|actually|correction|scratch\s+that|update|"
                        r"change\s+of\s+plan)\b[\s,.!:-]*)+|\bactually\b|\binstead\b|\bnot\s+\w+\s*$|\bnow\b|\bso\s+it'?s\b|"
                        r"\bit'?s\s+(?:actually|really)\b|\bsays\s+it'?s\b|\bmeant\b|\bcorrection\b|\bcan'?t\s+come\b|\bdropped\s+out\b|"
                        r"\bpulled\s+out\b|\bonly\s+\d+\b|\bjust\s+\d+\b")
EDIT_VERB = re.compile(r"(?i)^\s*(?:(?:ok|okay|right|and|also|oh|actually|please|can\s+you|could\s+you)[\s,]+)*"
                       r"(?:make|change|add|swap|switch|move|remove|drop|take\s+out|cut|shorten|lengthen|put|include|say|mention|"
                       r"don'?t|do\s+not|leave\s+out|replace|use|keep|turn|rewrite|redo|tone|start|end|sign|call|spell|fix)\b")
ASK = re.compile(r"(?i)^\s*(?:and\s+|so\s+|but\s+|ok\s+|okay\s+)?(?:how|what|why|when|where|which|who|whose|is|are|was|were|do|does|did|"
                 r"can|could|should|would|will|shall|any)\b|\?\s*$")
REFER = {'draft': r"message|text|email|e-mail|note|letter|invite|invitation|reply|card|post|notice|flyer|reminder|bio|draft|wording",
         'plan': r"plan|schedule|itinerary|timetable|rota|list|routine|programme|program",
         'calc': r"sum|total|calculation|maths|math|split|figures?|numbers?",
         'compare': r"choice|options?|comparison"}
BACK = re.compile(r"(?i)\b(?:back\s+to|return\s+to|for|on|in|about)\s+the\s+(?P<what>[a-z-]+)\b|^\s*(?:ok|okay|right|anyway)?[\s,]*(?:the|that)\s+(?P<what2>[a-z-]+)\s*[:,-]")


@dataclass
class Fact:
    kind: str                    # quantity | have | text
    key: object                  # slot: a unit signature, ('have', 'car'), ...
    value: object
    text: str
    turn: int


@dataclass
class Constraint:
    kind: str                    # max_money | max_words | exclude | not_day | need
    value: object
    text: str
    hard: bool = True


@dataclass
class Option:
    name: str
    text: str
    amount: object = None        # Fraction
    per: str = ''                # '', 'hour', 'month', 'night', 'visit', ...
    times: object = None         # (count, per) said with it: "3 hours a week", "twice a week"
    once: object = 0             # one-off costs on top ("plus £150 upfront")
    extra: list = field(default_factory=list)   # running extras [(amount, period)]


@dataclass
class State:
    users: list = field(default_factory=list)
    latest: str = ''
    kind: str = 'chat'
    thread: int = -1
    goal: str = ''
    edits: list = field(default_factory=list)
    asides: list = field(default_factory=list)
    facts: list = field(default_factory=list)
    superseded: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    hard: list = field(default_factory=list)
    prefs: list = field(default_factory=list)
    options: list = field(default_factory=list)
    calc_text: str = ''
    draft_goal: str = ''

    def constraint(self, kind):
        return [c for c in self.hard if c.kind == kind]


def _num(word):
    w = str(word).lower()
    return Fraction(WORDN[w]) if w in WORDN else Fraction(w.replace(',', ''))


# --------------------------------------------------------------------------------------------- what each turn is

def _turn_kind(text):
    """The deliverable a turn asks for on its own, or None."""
    from . import deliverable
    if EDIT_VERB.match(text) and not re.match(r"(?i)\s*(?:make|give)\s+(?:me|us)\s+(?:a|an)\b", text):
        return None                                   # "make it shorter": an edit, whatever nouns it names
    kind = deliverable.kind_of(text)
    if kind in ('draft', 'plan', 'explain'):
        return kind
    if len(_options_in(text)) >= 2:
        if _off_choice(text):
            return None                           # prices given, but the question is about something else
        return 'compare'
    if kind == 'choose':
        return 'compare'
    from . import rate_chain
    try:
        qs = rate_chain.quantities(text)
    except Exception:
        qs = []
    if len(qs) >= 2 or (qs and re.search(r"(?i)\bhow\s+(?:much|many|long|far)\b|\btotal\b|\beach\b", text)):
        return 'calc'
    if _money(text) and _heads(text, correcting=False):
        return 'calc'                                 # "£900 for the weekend and there are 6 of us": a share to work out
    if re.match(r"(?i)\s*(?:and\s+|but\s+|so\s+)?(?:why|how\s+come|what\s+makes|what'?s\s+the\s+difference)\b", text):
        return 'explain'
    return None


def _refers_to(text):
    """The kind of deliverable a follow-up names ("back to the message", "for the plan"), or None."""
    m = BACK.search(text)
    words = [m['what'] or m['what2']] if m else []
    words += re.findall(r"(?i)\b(?:the|that|this|my|your)\s+([a-z-]+)\b", text)
    for w in words:
        for kind, rx in REFER.items():
            if w and re.fullmatch(rf"(?i)(?:{rx})", w):
                return kind
    return None


def _shares_words(a, b):
    from . import request_reading as R
    sa = {R.stem(w) for w in R.content(a)}
    sb = {R.stem(w) for w in R.content(b)}
    return bool(sa & sb)


def build(messages):
    """The State of the conversation as of its latest user turn."""
    users = [m['content'] for m in messages if isinstance(m, dict) and m.get('role') == 'user' and isinstance(m.get('content'), str)]
    st = State(users=users, latest=users[-1] if users else '')
    if not users:
        return st
    threads = []                                      # [kind, goal index, [edit indices]]
    asides = []
    for i, t in enumerate(users):
        own = _turn_kind(t)
        named = _refers_to(t)
        cur = threads[-1] if threads else None
        if named and threads and (BACK.search(t) or EDIT_VERB.match(t) or CORRECTING.search(t) or not own):
            # "back to the message, add ...", "for the plan, swap day 2 and day 3": the thread of that kind
            pick = next((th for th in reversed(threads) if th[0] == named or (named == 'draft' and th[0] == 'draft')), None)
            if pick:
                pick[2].append(i)
                threads.remove(pick)
                threads.append(pick)
                continue
        limit = re.match(r"(?i)\s*(?:(?:oh|and|but|also|actually|sorry)[\s,]+)?(?:i|we|she|he|they|my\s+\w+)(?:'m|'re|\s+am|\s+are|\s+is|'s)?\s+"
                         r"(?:can'?t|cannot|won'?t|don'?t|doesn'?t|am\s+not|'m\s+not|not|only|working|busy|away|off|prefer|need|have\s+to|must)\b", t)
        if cur and (own in ('calc', 'compare') or own is None) and (CORRECTING.search(t) or limit) and \
                not re.search(r"(?i)\bhow\s+(?:much|many)\b", t) and cur[0] in ('draft', 'plan', 'explain'):
            cur[2].append(i)                          # "it's actually the 4th to the 11th", "I can't do Wednesday": the task in hand
            continue
        if own and not (cur and own in ('calc',) and cur[0] in ('calc', 'compare') and CORRECTING.search(t)):
            if cur and own == 'explain' and cur[0] == 'explain' and re.match(r"(?i)\s*(?:and|but|so)\b", t):
                cur[2].append(i)                      # "and why does the fridge make it worse?": the same subject
                continue
            threads.append([own, i, []])
            continue
        if cur is None:
            continue
        if EDIT_VERB.match(t) or CORRECTING.search(t) or re.match(r"(?i)\s*(?:and|also|plus)\b", t) or \
                (not ASK.search(t) and _shares_words(t, users[cur[1]])) or \
                (cur[0] in ('calc', 'compare') and re.search(r"(?i)\b(?:which|how\s+much|each|cheaper|what\s+if|and\s+if)\b", t)):
            cur[2].append(i)                          # an edit, a correction, or more facts for the same task
            continue
        asides.append(i)                              # a question on another subject
    st.asides = asides
    last = len(users) - 1
    home = next((th for th in reversed(threads) if th[1] == last or last in th[2]), None)
    if home is None:
        st.kind = 'chat'
        return st
    if home[0] in ('calc', 'compare') and not any(_asks(users[k]) for k in [home[1]] + home[2]):
        st.kind = 'chat'                              # prices or amounts told, nothing asked yet: no sum, no pick
        return st
    st.kind, st.thread = home[0], home[1]
    st.goal = users[home[1]]
    st.edits = [users[k] for k in home[2]]
    _read_facts(st)
    _read_constraints(st)
    if st.kind in ('compare', 'calc'):
        opts = {}
        for t in [st.goal] + st.edits:
            t = _actual(t)
            for o in _options_in(t):
                key = o.name.casefold().split()[-1]
                if key in opts and opts[key].amount != o.amount:
                    st.superseded.append(Fact('money', key, opts[key].amount, f"{opts[key].amount}", 0))
                opts[key] = o
        st.options = list(opts.values()) if len(opts) >= 2 or st.kind == 'compare' else []
    if st.kind in ('calc', 'compare'):
        st.calc_text = _calc_text(st)
        if st.options:
            # an option's price is not the base amount of a sum: a corrected price supersedes only that option's price
            names = [o.name.casefold().split()[-1] for o in st.options]
            st.superseded = [g for g in st.superseded if not (g.kind == 'money' and not g.key and any(n in ' '.join(st.edits).casefold() for n in names))]
    if st.kind == 'draft':
        st.draft_goal = draft_request(_resolve_refs(st.goal, users[:home[1]]))
    return st


# ---------------------------------------------------------------------------------------------- facts and edits

def _money(text):
    """Amounts of money with what they are: [(amount, label, said, currency)]; "a £60 cleaning fee" -> (60, 'cleaning fee')."""
    out = []
    for m in re.finditer(r"(?i)(?P<cur>[£$€])\s?(?P<n>\d[\d,]*(?:\.\d+)?)(?P<rest>(?:\s+[a-z]+){0,3})", text):
        label = re.match(r"(?i)\s+((?:[a-z]+\s+){0,2}?(?:fee|charge|deposit|tip|extra|supplement|bill|total))\b", m['rest'] or '')
        out.append((_num(m['n']), label[1].lower() if label else '', f"{m['cur']}{m['n']}", m['cur']))
    return out


def _heads(text, correcting):
    """A head count: "6 of us", "there are 6", "8 people", "just 4 paying"; in a correction also "so it's 5"."""
    pats = [r"\b(?P<n>" + NUMW + r")\s+of\s+us\b", r"\bthere(?:'ll|\s+will)?\s+(?:be|are)\s+(?P<n>" + NUMW + r")\b(?!\s*[£$€%])",
            r"\b(?P<n>" + NUMW + r")\s+(?:people|adults|friends|guests|sharing|paying|splitting|going)\b",
            r"\bsplit\s+(?:between|among)\s+(?P<n>" + NUMW + r")\b"]
    if correcting:
        pats += [r"\b(?:so\s+)?it'?s\s+(?:now\s+)?(?P<n>\d+|two|three|four|five|six|seven|eight|nine|ten)\b(?!\s*(?:[£$€%:]|pm|am|th|st|nd|rd))",
                 r"\b(?:just|only)\s+(?P<n>\d+|two|three|four|five|six|seven|eight|nine|ten)\b(?!\s*(?:[£$€%]|minutes?|hours?|days?|weeks?))",
                 r"\b(?P<n>\d+|two|three|four|five|six|seven|eight|nine|ten)\s+now\b"]
    for p in pats:
        m = re.search(p, text, re.I)
        if m and m['n'].lower() not in ('a', 'an'):
            return (_num(m['n']), m[0])
    return None


def _off_choice(text):
    """The turn asks a question, and every question it asks is about something other than choosing or costing:
    "What does a sit-stand desk actually help with?", "Why are gym contracts so hard to cancel?"."""
    qs = [q for q in re.findall(r"[^.?!]*\?", _actual(text))]
    if not qs:
        return False
    names = [o.name.casefold().split()[-1] for o in _options_in(text)]
    choice = r"(?i)\b(?:which|choose|pick|better|best|cheaper|cheapest|should\s+(?:i|we)|get|buy|hire|book|go\s+for|recommend|worth|afford|fits?|more|less|how\s+much|cost)\b"
    return all(not re.search(choice, q) and not any(n in q.casefold() for n in names) for q in qs)


def _asks(text):
    """The turn asks for something: a question, or an imperative to work out, pick or compare. Quoted words and what
    someone else asked or reads ("The buyer asked which option qualifies") are not the user asking."""
    text = re.sub(r"[\"“][^\"”]{0,120}[\"”]", ' ', text)
    text = re.sub(r"(?i)\b(?:(?:the|a|my|our|his|her|their)\s+[a-z]+|she|he|they|someone|people|(?-i:[A-Z])[a-z]+)\s+(?:keeps\s+|kept\s+|has\s+been\s+|is\s+)?"
                  r"(?:asked|asks|asking|wondered|wondering|wants\s+to\s+know|reads|says|said|tells?|told)\b[^.?!]*[.?!]?|"
                  r"\b(?:they|he|she|someone|people)\s+(?:asked|ask|asks|tell|tells|told|wondered)\b[^.?!]*[.?!]?", ' ', text)
    return bool(ASK.search(text) or re.search(r"(?i)\b(?:which|who'?s|whose|how\s+much|how\s+many|how\s+long|work\s+out|calculate|"
                                            r"compare|split|divide|choose|pick|recommend|tell\s+me|cheaper|better\s+value|each\?|per\s+person)\b", text))


def _actual(text):
    """The text without what is only imagined or quoted: "If Juniper cost $80, that would be different", "the sign says "Budget $10"."."""
    text = re.sub(r"[\"“][^\"”]{0,80}[\"”]", ' ', text)
    return re.sub(r"(?i)\b(?:if|suppose|imagine|say)\s+[^.?!]{0,60}?\b(?:were|was|cost|costs|had\s+been|would)\b[^.?!]*[.?!]?", ' ', text)


def _have_facts(text, turn):
    """"we don't have a car" / "we do have a car now" / "I can't walk far": what the user has, lacks or can do."""
    out = []
    for m in re.finditer(r"(?i)\b(?:i|we|she|he|they|my\s+\w+|mum|dad)\s+(?P<neg>don'?t|do\s+not|doesn'?t|does\s+not|haven'?t\s+got|"
                         r"have\s+no|has\s+no|can'?t|cannot|won'?t\s+have|no\s+longer)?\s*(?P<do>do\s+|does\s+|now\s+|have\s+now\s+)?"
                         r"(?P<verb>have|has|own|drive|walk|eat|drink|use)\s+(?:got\s+)?(?:a\s+|an\s+|any\s+)?(?P<obj>[a-z]+)", text):
        obj = m['obj'].lower()
        if obj in ('to', 'the', 'it', 'that', 'this', 'much', 'more', 'time'):
            continue
        out.append(Fact('have', ('have' if m['verb'].lower() in ('have', 'has', 'own') else m['verb'].lower(), obj),
                        not m['neg'] and not re.match(r"(?i)no\b", m['neg'] or ''), m[0], turn))
    return out


def _read_facts(st):
    from . import deliverable, rate_chain
    turns = [st.goal] + st.edits
    facts, gone = [], []
    for n, t in enumerate(turns):
        for f in _have_facts(t, n):
            old = next((x for x in facts if x.kind == 'have' and x.key == f.key), None)
            if old is not None and old.value != f.value:
                facts.remove(old)
                gone.append(old)
            if old is None or old.value != f.value:
                facts.append(f)
        try:
            qs = rate_chain.quantities(t)
        except Exception:
            qs = []
        correcting = n > 0 and bool(CORRECTING.search(t))
        h = _heads(t, correcting)
        if h:
            old = next((x for x in facts if x.kind == 'heads'), None)
            if old is not None and old.value != h[0]:
                facts.remove(old)
                gone.append(old)
            if old is None or old.value != h[0]:
                facts.append(Fact('heads', 'heads', h[0], h[1], n))
        for m in re.finditer(r"(?i)\b(\d+(?:\.\d+)?)\s*%\s*(tip|service(?:\s+charge)?|gratuity|discount|off|vat|tax)?", t):
            facts.append(Fact('pct', (m[2] or 'tip').lower().split()[0], _num(m[1]), m[0], n))
        payer = re.search(r"(?i)\b(?P<who>he|she|they|(?-i:[A-Z])[a-z]+)(?:'s|\s+is|\s+will\s+be|\s+will|\s+can|\s+wants\s+to)?\s+(?:only\s+)?(?:paying|pay|pays|put(?:ting)?\s+in|chip(?:ping)?\s+in|cover(?:ing)?)\s+"
                          r"(?:just\s+|only\s+)?(?P<cur>[£$€])\s?(?P<n>\d[\d,]*(?:\.\d+)?)", t)
        if payer:
            who = payer['who']
            if who.lower() in ('he', 'she', 'they'):
                named = re.findall(r"\b(?-i:[A-Z])[a-z]+\b", t[:payer.start()])
                named = [x for x in named if x.lower() not in ('actually', 'sorry', 'oh', 'ok', 'okay', 'wait', 'so', 'and', 'but', 'i')]
                who = named[-1] if named else who
            facts.append(Fact('payer', who, _num(payer['n']), payer[0], n))
        rest = re.search(r"(?i)\b(?:between|among|by)\s+the\s+(?:other|remaining|rest\s+of\s+the)\s+(\d+|two|three|four|five|six|seven|eight|nine|ten)\b", t)
        if rest:
            facts.append(Fact('rest_heads', 'rest', _num(rest[1]), rest[0], n))
        for amount, label, said, cur in _money(t):
            if payer and payer.start('cur') <= t.find(said) <= payer.end():
                continue
            if correcting and not label and not _options_in(st.goal):
                old = next((x for x in facts if x.kind == 'money' and not x.key), None)
                if old is not None:
                    facts.remove(old)
                    gone.append(old)          # "actually it's £950": the base amount, not an added fee
            facts.append(Fact('money', label, amount, said, n))
        for q in qs:
            key = tuple(sorted(q.units.items()))
            if key == (('money', 1),):
                continue                      # amounts of money have their own slot (money facts above)
            old = next((x for x in facts if x.kind == 'quantity' and x.key == key), None)
            if old is not None and correcting:
                facts.remove(old)
                gone.append(old)              # "it's 5 now": the same slot, a new value
            facts.append(Fact('quantity', key, q.value, q.text, n))
    if st.kind in ('draft', 'plan'):
        for e in st.edits:
            try:
                ops = deliverable.read_edit(st.goal, e)
            except Exception:
                ops = []
            new_vals = {str(op[2]).casefold() for op in ops if op[0] == 'replace' and len(op) >= 3}
            for op in ops:
                if op[0] == 'replace' and len(op) >= 3 and str(op[1]).casefold() not in new_vals and \
                        not any(str(op[1]).casefold() in v for v in new_vals):
                    gone.append(Fact('text', 'replace', str(op[1]), str(op[1]), 0))
                elif op[0] in ('remove', 'removed', 'exclude'):
                    st.removed.append(str(op[1]))
    for e in st.edits:
        for m in re.finditer(r"(?i)\b(?:don'?t|do\s+not|no\s+need\s+to|without)\s+(?:mention(?:ing)?|say(?:ing)?|include|including|talk\s+about)\s+(?:that\s+)?(?:it'?s\s+|it\s+is\s+)?(?:an?\s+|the\s+|my\s+|our\s+)?([a-z]+(?:\s+[a-z]+)?)", e):
            st.removed.append(m[1])
    st.facts, st.superseded = facts, [g for g in gone if not any(_same_value(g, f) for f in facts)]


def _same_value(a, b):
    return a.kind == b.kind and str(a.value).casefold() == str(b.value).casefold()


def _calc_text(st):
    """The sum as it stands: the first statement with each corrected amount put in place, then what was added."""
    text = st.goal
    tail = []
    for e in st.edits:
        if CORRECTING.search(e):
            continue
        tail.append(e)
    for f in st.facts:
        if f.kind not in ('quantity', 'money') or f.turn == 0:
            continue
        old = next((g for g in st.superseded if g.kind == f.kind and g.key == f.key), None)
        if old is not None and old.text in text:
            text = text.replace(old.text, f.text, 1)
        elif old is None and f.turn > 0 and not any(f.text in t for t in tail):
            tail.append(f.text)
    ask = next((e for e in reversed(st.edits) if ASK.search(e)), '')
    pieces = [text.rstrip(' .') + '.'] + [t.rstrip(' .?') + '.' for t in tail if t is not ask]
    if ask:
        pieces.append(ask)
    return ' '.join(pieces)


# ------------------------------------------------------------------------------------------------- constraints

def _read_constraints(st):
    said = ' '.join([st.goal] + st.edits)
    said = re.sub(r"[\"“][^\"”]{0,80}[\"”]", ' ', said)                         # quoted text is someone else's words
    said = re.sub(r"(?i)\bif\s+[^.?!]{0,60}?\b(?:were|was|had\s+been)\b[^.?!]*[.?!]?", ' ', said)   # "if the cap were $60"
    for m in re.finditer(r"(?i)\b(?:budget(?:\s+is|\s+of|\s+to|\s*:)?|(?:limit|cap|ceiling)(?:\s+is|\s+of|\s+to|\s*:)?|max(?:imum)?|up\s+to|no\s+more\s+than|under|less\s+than|at\s+most|"
                         r"can'?t\s+(?:spend|pay|afford|go)\s+(?:more\s+than|over|above)|(?:won'?t|don'?t\s+want\s+to)\s+(?:spend|pay)\s+(?:more\s+than|over))"
                         r"\s*(?P<cur>[£$€])\s?(?P<n>\d[\d,]*(?:\.\d+)?)(?P<per>\s*(?:a|per|each)\s+(?:month|week|year|night|day))?|"
                         r"\b(?:nothing|not|no\s+more|never)\s+(?:over|above|beyond|more\s+than)\s+(?P<cur3>[£$€])\s?(?P<n3>\d[\d,]*(?:\.\d+)?)|"
                         r"\b(?:can'?t|cannot|can\s+not|won'?t)\s+(?:pay|spend|go)\s+(?:beyond|above|over|past)\s+(?P<cur4>[£$€])\s?(?P<n4>\d[\d,]*(?:\.\d+)?)|"
                         r"(?P<cur5>[£$€])\s?(?P<n5>\d[\d,]*(?:\.\d+)?)\s+is\s+(?:my|our|the)\s+(?:ceiling|limit|cap|budget|max(?:imum)?)\b|"
                         r"\b(?:(?:i|we)\s+(?:(?:only|actually|now|still|really)\s+)?(?:have|'ve\s+got|have\s+got|can\s+spend|could\s+spend|can\s+afford|set\s+aside|put\s+aside|saved)|"
                         r"(?:can|could)\s+(?:now\s+)?spend|set\s+aside|have\s+(?:about\s+)?)\s+(?:up\s+to\s+|about\s+|around\s+)?(?P<cur6>[£$€])\s?(?P<n6>\d[\d,]*(?:\.\d+)?)(?!\s*(?:a|per)\s+(?:head|person))|"
                         r"(?P<cur7>[£$€])\s?(?P<n7>\d[\d,]*(?:\.\d+)?)\s+(?:in\s+)?total\b(?=[^.?!]*$|[^.?!]*[.?!])|"
                         r"(?P<cur2>[£$€])\s?(?P<n2>\d[\d,]*(?:\.\d+)?)\s*(?:max(?:imum)?|tops|limit|or\s+less|at\s+most)\b", said):
        n = _num(m['n'] or m['n2'] or m['n3'] or m['n4'] or m['n5'] or m['n6'] or m['n7'])
        st.hard.append(Constraint('max_money', (n, (m['per'] or '').split()[-1].lower() if m['per'] else ''), m[0]))
    for m in re.finditer(r"(?i)\b(?:under|no\s+more\s+than|max(?:imum)?|at\s+most|less\s+than|within|up\s+to)\s+(\d+)\s+words\b|\b(\d+)\s+words\s+(?:max|or\s+less|tops)\b", said):
        st.hard.append(Constraint('max_words', int(m[1] or m[2]), m[0]))
    for m in re.finditer(r"(?i)\bi'?m\s+(?:a\s+)?(vegetarian|vegan|pescatarian)\b|\b(vegetarian|vegan)\s+(?:diet|food|meals?|plan)\b", said):
        st.hard.append(Constraint('exclude', 'meat', m[0]))
        if (m[1] or m[2]).lower() == 'vegan':
            st.hard.append(Constraint('exclude', 'dairy', m[0]))
            st.hard.append(Constraint('exclude', 'egg', m[0]))
    for f in st.facts:
        if st.kind == 'plan' and f.kind == 'have' and f.value is False and f.key[0] == 'have':
            st.hard.append(Constraint('exclude', f.key[1], f.text))          # "I don't have an oven": nothing that needs one
    for m in re.finditer(r"(?i)\b(?:allergic\s+to|(?:i|we|he|she|they)\s+(?:can'?t|don'?t|doesn'?t|won'?t)\s+eat|no)\s+([a-z]+)\b(?!\s+(?:access|parking|lift|wifi))", said if st.kind == 'plan' else re.sub(r"(?i)\b(?:has|have|with|and)\s+no\s+\w+", '', said)):
        if m[1].lower() not in ('more', 'less', 'longer', 'one', 'need', 'idea', 'car', 'time', 'good', 'way', 'contract', 'exit', 'problem', 'rush', 'worries'):
            st.hard.append(Constraint('exclude', m[1].lower().rstrip('s') if len(m[1]) > 4 else m[1].lower(), m[0]))
    for m in re.finditer(r"(?i)\b(?:can'?t\s+(?:do|make)|not\s+free\s+on|busy\s+on|working\s+on|away\s+on|no\s+good\s+on|off\s+on)\s+(?:a\s+)?(" + '|'.join(DAYS) + r")s?\b|"
                         r"\b(" + '|'.join(DAYS) + r")s?\s+(?:is|are|'s)\s+(?:out|no\s+good|off|busy)\b", said):
        st.hard.append(Constraint('not_day', (m[1] or m[2]).lower(), m[0]))
    for m in re.finditer(r"(?i)\b(?:(?:i|we)(?:'re\s+\w+ing\s+and)?|and)\s+(?:really\s+)?(?:need|must\s+have|have\s+to\s+have|require)\s+(?!to\b)(?:an?\s+|one\s+that\s+|somewhere\s+(?:with\s+)?|something\s+)?(?P<what>[a-z][a-z\s-]{2,40}?)(?=[,.;]|\s+and\b|\s+but\b|$)", said):
        st.hard.append(Constraint('need', m['what'].strip(), m[0]))
    caps = [c for c in st.hard if c.kind == 'max_money']
    if len(caps) > 1:
        st.hard = [c for c in st.hard if c.kind != 'max_money' or c is caps[-1]]
    for m in re.finditer(r"(?i)\b(?:i'?d|we'?d)\s+(?:prefer|rather|like)\s+(?:to\s+)?(?P<what>[^,.;]+)|\bideally\s+(?P<what2>[^,.;]+)", said):
        st.prefs.append(Constraint('prefer', (m['what'] or m['what2']).strip(), m[0], hard=False))


# --------------------------------------------------------------------------------------------------- options

_UNIT = r"(?:hour|hr|night|day|week|fortnight|month|year|visit|session|clean|lesson|class|walk|basket|load|trip|go|time|person|head|item)"


def _options_in(text):
    """Options with a price: "Fit is £22 a month", "a cleaner at £14 an hour for 3 hours a week, or an agency at £170
    a month", "Option A is £449", "the Grand is £120 a night"."""
    out = []
    rx = re.compile(r"(?:(?P<name>\b(?:[a-zA-Z]+\s+)?[a-zA-Z]+\s+(?-i:[A-Z0-9])\b(?![\w'])|(?:[Tt]he\s+)?(?-i:[A-Z])[\w'-]+(?:\s+(?-i:[A-Z])[\w'-]+)?|"
                    r"(?:[Aa]n?|[Tt]he)\s+[a-z]+(?:\s+[a-z]+){0,2})\s*(?:,\s*)?(?:now\s+|also\s+|only\s+|just\s+)?(?:(?:is|are|'s)(?:\s+(?:actually|now|really|only))?|at|costs?|charges?|charge|for|=|:|quoted|quotes|wants|asks\s+for|(?:has\s+)?(?:dropped|fell|rose|gone\s+(?:up|down)|went\s+(?:up|down)|came\s+down|is\s+down|is\s+up)\s+to)\s+(?:about\s+|around\s+|just\s+|only\s+)?)"
                    r"(?P<cur>[£$€])\s?(?P<n>\d[\d,]*(?:\.\d+)?)(?:\s*(?:a|an|per|each|/)\s*(?P<per>" + _UNIT + r"|[a-z]{3,12}?)(?:e?s)?\b)?")
    for m in rx.finditer(text):
        name = re.sub(r"(?i)^the\s+", '', m['name']).strip()
        name = re.sub(r"(?i)^(?:two\s+quotes\s+for\s+\w+:\s*|quotes?:\s*|and\s+|or\s+|but\s+)", '', name)
        if re.fullmatch(r"(?i)(?:it|that|this|which|each|total|budget|price|cost|i|we|they|there|max|maximum|limit|petrol|fuel|parking|"
                        r"(?:a|an|the)\s+(?:month|week|year|night|day|total|budget|price|cost|deposit|fee|bill)|"
                        r"car\s+insurance|car\s+tax|streaming|insurance|energy|broadband|gyms?|hotels?|cleaners?)", name):
            continue
        if re.match(r"(?i)(?:a|an)\s+", name) is None and name.split()[0].casefold() in ('my', 'our', 'your'):
            continue
        end = m.end()
        nxt = rx.search(text, end)
        span = text[m.start():nxt.start() if nxt else len(text)]
        after = text[end:nxt.start() if nxt else len(text)]
        times = re.search(r"(?i)(?<![£$€\d.,])\b(?:for\s+)?(?P<k>" + NUMW + r"|twice|once)\s+(?:times\s+)?(?:(?P<u>hours?|visits?|sessions?|walks?|baskets?|loads?|cleans?|lessons?|nights?|days?)\s+)?"
                          r"(?:a|an|per|each|every)\s+(?P<p>week|fortnight|month|year)\b|\bevery\s+(?:(?P<k2>\d+|two|three|four)\s+)?(?P<p2>week|fortnight|month)s?\b", after)
        t = None
        if times:
            if times['p']:
                k = {'twice': 2, 'once': 1}.get(times['k'].lower()) or _num(times['k'])
                t = (Fraction(k), times['p'].lower())
            else:
                k = _num(times['k2']) if times['k2'] else Fraction(1)
                t = (Fraction(1, 1) / k, times['p2'].lower())
        o = Option(name=name, text=span.strip(' ,.;'), amount=_num(m['n']), per=(m['per'] or '').lower(), times=t)
        # what else this option costs: a one-off ("plus £150 upfront"), a running extra ("petrol is about £15 a month")
        o.once, o.extra = Fraction(0), []
        for x in re.finditer(r"(?i)[£$€]\s?(\d[\d,]*(?:\.\d+)?)(\s*(?:a|an|per|each|/)\s*(week|fortnight|month|year))?(\s+(?:upfront|up\s+front|one-?off|"
                             r"set-?up|deposit|joining|to\s+join|for\s+the\s+handset|installation))?", after):
            if x[4] or re.search(r"(?i)\b(?:upfront|up\s+front|one-?off|set-?up|deposit|joining|installation)\b[^£$€]{0,12}$", after[:x.start()]):
                o.once += _num(x[1])
            elif x[3]:
                o.extra.append((_num(x[1]), x[3].lower()))
        out.append(o)
    seen, uniq = set(), []
    for o in out:
        if o.name.casefold() not in seen:
            seen.add(o.name.casefold())
            uniq.append(o)
    return uniq


PERIOD = {'week': Fraction(52), 'fortnight': Fraction(26), 'month': Fraction(12), 'year': Fraction(1), 'day': Fraction(365)}


def _term_months(said):
    m = re.search(r"(?i)\b(\d+)[- ]?(month|year)s?(?:[- ]long)?\s+(?:contracts?|deals?|terms?|plans?|tie-?ins?)\b|\b(?:over|for)\s+(\d+)\s+(month|year)s?\b", said)
    if not m:
        return None
    n, u = (m[1], m[2]) if m[1] else (m[3], m[4])
    return int(n) * (12 if u.lower() == 'year' else 1)


def _count_of(o, said):
    """How many of the option's unit are needed: "the room is 18 square metres", "for 8 seats", "6 kilos"."""
    if not o.per or o.per in PERIOD:
        return None
    stem = o.per[:max(3, len(o.per) - 1)]
    m = re.search(rf"(?i)\b(\d+(?:\.\d+)?|{'|'.join(w for w in WORDN if w not in ('a', 'an'))})\s+(?:{re.escape(o.per)}|{re.escape(stem)}\w*)", said)
    return _num(m[1]) if m else None


def basis(st):
    """Every option's cost on one footing, or None: (unit label, [(option, cost, working)]). Totals over a contract
    term when there are one-off costs; totals for the amount needed when prices are per thing; otherwise a common
    period (week, month or year) for rates over time."""
    opts = [o for o in st.options if o.amount is not None]
    if len(opts) < 2:
        return None
    said = ' '.join([st.goal] + st.edits)
    cur = (re.search(r"[£$€]", said) or ['£'])[0]
    money = lambda x: _gbp(cur, x)
    terms = re.findall(r"(?i)\b(\d+)[- ]?months?\b", said)
    if len(set(terms)) > 1 or re.search(r"(?i)\b(?:exit|cancell?ation|early\s+(?:exit|termination)|leaving)\s+fee|\bno\s+contract\b|\bmoving\b|"
                                         r"\bin\s+(?:about\s+)?\d+\s+months|\bfor\s+(?:about\s+|only\s+)?\d+\s+months\b(?![^.]*contract)", said):
        return None
    term = _term_months(said)
    if any(o.once for o in opts):
        if not term or any(yearly(o) is None for o in opts):
            return None
        rows = []
        for o in opts:
            monthly = yearly(o) / 12 + sum(a * PERIOD[p] / 12 for a, p in o.extra)
            cost = monthly * term + o.once
            rows.append((o, cost, f"{money(monthly)} a month × {term}" + (f" + {money(o.once)} upfront" if o.once else '')))
        return (f"over {term} months", rows)
    per_thing = [o for o in opts if o.per and o.per not in PERIOD and not o.times]
    if per_thing and len(per_thing) == len(opts) and len({o.per for o in opts}) == 1 and _count_of(opts[0], said) is None:
        return (f"a {opts[0].per}", [(o, o.amount, money(o.amount)) for o in opts])     # "£95 a night" vs "£80 a night"
    if per_thing:
        rows = []
        for o in opts:
            if o in per_thing:
                k = _count_of(o, said)
                if k is None:
                    return None
                rows.append((o, o.amount * k, f"{money(o.amount)} per {o.per} × {float(k):g}"))
            elif not o.per:
                rows.append((o, o.amount, f"{money(o.amount)} for the job"))
            else:
                return None
        return ('in total', rows)
    ys = [yearly(o) for o in opts]
    if any(y is None for y in ys) and not all(not o.per and not o.times for o in opts):
        return None
    if all(not o.per and not o.times for o in opts):
        return ('', [(o, o.amount, money(o.amount)) for o in opts])
    asked = 'year' if re.search(r"(?i)\b(?:a|per|over\s+a|in\s+a)\s+year\b|\byearly\b|\bannual", said) else \
            'week' if re.search(r"(?i)\b(?:a|per)\s+week\b", said) and not any(o.per == 'month' for o in opts) else 'month'
    div = {'year': 1, 'month': 12, 'week': 52}[asked]
    rows = []
    for o, y in zip(opts, ys):
        y = y + sum(a * PERIOD[p] for a, p in o.extra)
        if not o.times:
            how = f"{money(o.amount)} a {o.per}" + (f" × {float(PERIOD[o.per] / div):.4g}" if o.per != asked else '')
        else:
            k, p_ = o.times
            how = f"{money(o.amount)} a {o.per or 'time'} × {float(k):g} a {p_}" + (f" × {float(PERIOD[p_] / div):.4g}" if p_ != asked else '')
        how += ''.join(f" + {money(a)} a {p_} extra" for a, p_ in o.extra)
        rows.append((o, y / div, how))
    return (f"a {asked}", rows)


def yearly(o):
    """What an option costs in a year, or None when its price isn't a rate over time."""
    if o.amount is None:
        return None
    if o.per in PERIOD and o.per != 'day':
        return o.amount * PERIOD[o.per]
    if o.times:
        k, p = o.times
        return o.amount * k * PERIOD[p]
    return None


# ------------------------------------------------------------------------------------------------- the draft ask

def _resolve_refs(text, earlier):
    """"the second one" / "the latter" / "the other one": the item of the latest pair named earlier."""
    m = re.search(r"(?i)\bthe\s+(first|second|former|latter|other)(?:\s+one)?\b", text)
    if not m:
        return text
    for t in reversed(earlier):
        pair = re.search(r"(?i)\b(?:between\s+)?(?P<a>(?:an?\s+|the\s+)?[a-z][a-z\s'-]{1,40}?)\s+(?:and|or|vs\.?|versus)\s+(?P<b>(?:an?\s+|the\s+)?[a-z][a-z\s'-]{1,40}?)(?:\?|$|[.,;])", t)
        if pair:
            a, b = pair['a'].strip(), pair['b'].strip()
            a = re.sub(r"(?i)^.*\b(?:between|difference\s+between|is|are)\s+", '', a)
            pick = a if m[1].lower() in ('first', 'former') else b
            return text[:m.start()] + pick + text[m.end():]
    return text


_GRANTS = r"(?:manager|boss|supervisor|line\s+manager|team\s+leader|head(?:teacher)?|teacher|tutor|school|college|hr|employer|work)"


def draft_request(goal):
    """The request with what CAEL is told to do turned into what the message says: ", mention my commute is 90
    minutes" -> "and say my commute is 90 minutes"; "asking to work from home" -> "asking if I can work from home";
    "suggesting we help mum" -> "saying I think we should help mum"."""
    g = goal
    if re.search(rf"(?i)\b(?:to|my|our|the)\s+(?:\w+\s+)?{_GRANTS}\b", g):
        g = re.sub(r"(?i)\basking\s+to\s+(?!(?:be|have|get)\s+(?:a|an|the|my|our)\b)(?=[a-z]+\b)", 'asking if I can ', g)
    g = re.sub(r"(?i)\bsuggesting\s+(?:that\s+)?(?=(?:we|i|you|they)\b)", 'saying I think ', g)
    g = re.sub(r"(?i)\bsaying\s+I\s+think\s+(we|you|they)\s+(?!should\b|could\b|might\b)", r'saying I think \1 should ', g)
    g = re.sub(r"(?i),\s*(?:and\s+)?(?:please\s+)?(?:mention|say|add|note|explain|tell\s+(?:them|him|her))\s+(?:that\s+)?", ' and say ', g)
    return g


# ----------------------------------------------------------------------------------------------- reply checking

GREETING = re.compile(r"(?im)^\s*(?:hi|hello|hey|dear|good\s+(?:morning|afternoon|evening))\b")
SIGNOFF = re.compile(r"(?im)^\s*(?:thanks|thank\s+you|cheers|best(?:\s+wishes)?|kind\s+regards|regards|love|many\s+thanks|all\s+the\s+best|"
                     r"thinking\s+of\s+you|with\s+love|get\s+well\s+soon|well\s+done|yours)\b[^\n]{0,25}$|\[your name\]")
ABSTAIN = re.compile(r"(?i)\b(?:i\s+couldn'?t\s+(?:work\s+this\s+out|produce)|i\s+don'?t\s+have\s+tested\s+offline|i\s+don'?t\s+have\s+(?:reliable|a\s+reliable)|i'?d\s+rather\s+not\s+guess|"
                     r"i\s+cannot\s+reliably|is\s+there\s+something\s+about\s+it\s+you'?d\s+like)\b")
INSTRUCTION = re.compile(r"(?i)(?:^|[.!?]\s+|,\s*)(?:(?:also\s+)?(?:mention|add\s+that|say\s+that|tell\s+(?:them|him|her)\s+that|make\s+it|don'?t\s+mention|"
                         r"suggesting|asking\s+(?:for|to|if)|write\s+(?:to|a|an)|draft\s+(?:a|an)|message\s+for|note\s+for|to\s+my\b|keep\s+it|"
                         r"in\s+the\s+(?:message|email|text|note))\b|(?:could|can)\s+you\s+(?:please\s+)?(?:mention|add|say|write))")
LIST_LINE = re.compile(r"(?m)^\s*(?:[-*•]|\d+[.)]|\*\*|(?:day\s+\d+|" + '|'.join(DAYS) + r")\b)", re.I)


def _body(reply):
    """A draft's body: without the greeting line and the sign-off."""
    keep = []
    for ln in reply.split('\n'):
        if SIGNOFF.search(ln):
            continue
        ln = re.sub(r"(?i)^\s*(?:hi|hello|hey|dear|good\s+(?:morning|afternoon|evening))\b[^,\n]{0,40},\s*", '', ln) if GREETING.match(ln) else ln
        if ln.strip():
            keep.append(ln)
    return '\n'.join(keep).strip()


def _words(text):
    return len(re.findall(r"[A-Za-z0-9£$€'’-]+", text))


def delivers(st, reply):
    """Does the reply make the thing asked for? Only clear misses count: an abstention, tips where a message was asked
    for, a message about something else, a comparison or sum with no option and no figure, small talk for a plan."""
    r = reply or ''
    if ABSTAIN.search(r) and st.kind != 'chat':
        return False
    if st.kind == 'draft':
        body = _body(r)
        if not body or re.match(r"(?i)\s*(?:here'?s\s+what|what\s+(?:would|should|have)|a\s+couple\s+of\s+things|thanks,\s+that\s+helps)", body):
            return False
        shaped = GREETING.search(r) or SIGNOFF.search(r)
        if shaped:
            return covers(st, body)
        if len(re.findall(r"(?m)^\s*[-*•]\s", r)) >= 2 and not re.search(r"(?im)^\s*\**(?:message|email|text|note|draft|subject)", r):
            return False                          # advice in bullets, no message
        return True
    if st.kind == 'plan':
        return len(LIST_LINE.findall(r)) >= 2 or len(re.findall(r"(?m)^\s*\d+[.)]", r)) >= 2
    if st.kind == 'compare':
        names = [o.name for o in st.options] + [o.name.split()[-1] for o in st.options if len(o.name.split()[-1]) > 2]
        return any(re.search(rf"(?i)\b{re.escape(n)}\b", r) for n in names) or bool(re.search(r"[£$€]\s?\d", r))
    if st.kind == 'calc':
        # a sum gives a figure of its own: a reply that only repeats the user's numbers hasn't worked anything out
        num = lambda t: {x.replace(',', '').rstrip('0').rstrip('.') for x in re.findall(r"\d[\d,]*(?:\.\d+)?", t)}
        body = re.sub(r"(?m)^\s*\d+[.)]\s", ' ', r)      # list numbering is not a result
        return bool(num(body) - num(' '.join(st.users)))
    if st.kind == 'explain':
        sents = [s for s in re.split(r"(?<=[.!?])\s+", r) if len(s.split()) >= 4]
        return len(sents) >= 2 and not r.rstrip().endswith('?')
    return True


def covers(st, body):
    """A draft says what the request asked it to say: most of the request's own content words are in it."""
    from . import request_reading as R, deliverable
    try:
        req = deliverable.parse_message(st.draft_goal or st.goal)
    except Exception:
        req = None
    if not req or not req.get('content'):
        return True
    said = ' '.join([req['content']] + [e for e in st.edits if not EDIT_VERB.match(e) or re.match(r"(?i)\s*(?:add|say|mention|include)\b", e)])
    want = {R.stem(w) for w in R.content(said)} - {R.stem(w) for w in R.content(req.get('role') or '')}
    for x in st.removed:
        want -= {R.stem(w) for w in R.content(x)}
    for g in st.superseded:
        want -= {R.stem(w) for w in R.content(str(g.value))}
    if len(want) < 2:
        return True
    have = {R.stem(w) for w in R.content(body)}
    return len(want & have) * 2 >= len(want)


def _mentions(value, text):
    v = str(value).strip()
    if not v or len(v) < 2:
        return False
    return re.search(rf"(?i)(?<![\w£$€.]){re.escape(v)}(?![\w])", text) is not None


# routes that already keep their own record of options, limits and corrections (chat_record, price relations, the
# structured message tasks): the state checks them only for specific faults, not for the shape of the reply
OWN_RECORD = re.compile(r"^chat/(?:record-|local-|structured-message-tasks|compound-|followup-correction|time-budgeted-plan|price-|"
                        r"decision|choice-|clause-)")


def problems(st, reply, route=''):
    """What the reply gets wrong against the state; an empty list when nothing is found."""
    out = []
    r = reply or ''
    own = bool(OWN_RECORD.match(route or ''))
    if (not own and not delivers(st, r)) or (st.kind != 'chat' and ABSTAIN.search(r)):
        out.append('does not deliver the ' + st.kind)
    elif st.kind == 'draft' and not (GREETING.search(r) or SIGNOFF.search(r)) and re.match(r"(?i)\s*(?:with\s+that\s+correction:\s*)?\*\*[^*]*\d", r):
        out.append('answers a sum, not the message asked for')
    said = ' '.join([st.goal] + st.edits)
    for g in st.superseded:
        val = g.text if g.kind in ('quantity', 'money') else g.value
        if g.kind == 'have' or (g.kind in ('quantity', 'money') and (st.kind == 'plan' or said.count(str(val)) > 1)) or \
                (st.kind == 'plan' and re.search(r"\d", str(val))):
            continue
        if _mentions(val, r) and not re.search(rf"(?i)\b(?:instead\s+of|not|rather\s+than|was|from)\s+(?:the\s+)?{re.escape(str(val))}", r):
            out.append(f'repeats the superseded "{val}"')
    if st.kind == 'draft':
        body = _body(r)
        for x in st.removed:
            if x and _mentions(x, body):
                out.append(f'keeps "{x}", which the user asked to leave out')
        mine = re.search(r"(?i)\basking\s+(?:to|if\s+i\s+(?:can|could|may)|whether\s+i\s+(?:can|could|may)|for\s+permission\s+to)\s+([a-z]+)", st.goal)
        if mine and re.search(rf"(?i)\b(?:to|my|our|the)\s+(?:\w+\s+)?{_GRANTS}\b", st.goal) and \
                re.search(rf"(?i)\b(?:could|can|would|will)\s+you\s+(?:please\s+)?{re.escape(mine[1])}\b", body):
            out.append(f'asks the reader to {mine[1]}, though the writer is the one asking to')
        if INSTRUCTION.search(body):
            out.append('carries an instruction meant for CAEL: "' + INSTRUCTION.search(body)[0].strip(' ,.') + '"')
        for c in st.constraint('max_words'):
            if _words(body) > c.value:
                out.append(f'is {_words(body)} words, over the {c.value}-word limit')
    if st.kind == 'plan':
        for c in st.constraint('not_day'):
            if re.search(rf"(?im)^\s*(?:[-*•]\s*|\d+[.)]\s*)?\**{c.value}\**\s*[:–-]", r):
                out.append(f'schedules {c.value.title()}, which the user can\'t do')
    for c in st.constraint('exclude'):
        bad = forbidden_in(c.value, r)
        if bad:
            out.append(f'includes "{bad}", ruled out by "{c.text}"')
    if st.kind == 'compare':
        out += _compare_problems(st, r)
    if not own and r.rstrip().endswith('?') and st.kind in ('draft', 'compare', 'calc', 'plan') and len(re.split(r"(?<=[.!?])\s+", r.strip())) <= 2 \
            and not re.search(r"[£$€]?\d", r) and not missing(st):
        out.append('asks a question though nothing blocks the answer')
    return out


def _compare_problems(st, r):
    out = []
    invented = re.search(r"(?i)\b(?:budget|limit|ceiling|cap)\s+of\s+([£$€]\s?\d[\d,.]*)", r)
    if not st.constraint('max_money') and invented and invented[1].replace(' ', '') not in ' '.join(st.users).replace(' ', ''):
        out.append('works to a budget the user never set')
    pick = picked(st, r)
    got = best_option(st) if pick else None
    if got and got[2] is not None and re.search(r"(?i)\b(?:cheap|cheaper|cheapest|less|least|cost|costs|price|value|which|choose|pick|afford|works\s+out|overall)\b", ' '.join([st.goal] + st.edits)):
        label, marked, best, ok = got
        mine = next((m for m in marked if m[0].name == pick), None)
        on_price = re.search(r"(?i)\b(?:costs?|cheaper|cheapest|less\s+than|lower|saves?)\b", r) and not re.search(
            r"(?i)\b(?:access|deliver\w*|arriv\w*|ready\s+by|deadline|required|ruled\s+out|only\s+(?:one|option)|doesn'?t\s+have|has\s+no|step-?free|wheelchair)\b", r)
        said_more = re.search(r"(?i)\b(?:deliver\w*|arriv\w*|by\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|access|required|must\b|step-?free)", ' '.join([st.goal] + st.edits))
        if mine is not None and mine[0] is not best[0] and (mine[3] or mine[1] > best[1]) and on_price and not said_more:
            out.append(f"picks {pick}, but {best[0].name} is the better fit on the same footing ({label or 'total'})")
            return out
    for c in st.constraint('max_money'):
        cap, per = c.value
        o = next((o for o in st.options if o.name == pick), None)
        if o is not None and o.amount is not None and (not per or per == o.per or not o.per):
            cost = o.amount if (not per or per == o.per) else None
            if cost is not None and cost > cap:
                out.append(f'picks {o.name} at {o.amount}, over the cap in "{c.text}"')
    timed = [o for o in st.options if o.amount is not None and yearly(o) is not None]
    pers = {(o.per, o.times[1] if o.times else None) for o in timed}
    if len(timed) == len(st.options) and len(pers) > 1 and pick:
        # unlike rates: the pick must rest on a common period (both shown a month, a week or a year)
        common = [p for p in ('week', 'month', 'year') if len(re.findall(rf"(?i)[£$€]\s?[\d,.]+\s*(?:a|per|each|/)\s*{p}\b|[£$€]\s?[\d,.]+\s+(?:a|per)\s+{p}", r)) >= 2]
        if not common and not re.search(r"(?i)over\s+a\s+year|a\s+year\b.*a\s+year\b|×", r):
            out.append('compares prices given per different units without putting them on the same period')
    return out


def picked(st, reply):
    m = re.search(r"(?i)\b(?:i'?d\s+(?:choose|pick|go\s+for|take|book)|choose|pick|go\s+for)\s+\**(?:the\s+)?([\w'-]+(?:\s+[\w'-]+){0,3})", reply or '')
    if m:
        said = m[1].casefold()
        for o in st.options:
            n = o.name.casefold()
            if n in said or said.split()[0] == n.split()[-1] or said.startswith(n.split()[-1]) and len(n.split()[-1]) > 1:
                return o.name
    m = re.search(r"\*\*(?:the\s+)?([^*]+?)\*\*\s+(?:is|works\s+out)\s+cheaper", reply or '')
    if m:
        for o in st.options:
            if o.name.casefold() in m[1].casefold():
                return o.name
    return None


def forbidden_in(thing, reply):
    """A word in the reply that means something ruled out: for "meat", a dish whose meaning names a meat; for "oven",
    a way of cooking whose meaning needs one. Negated mentions ("no meat") don't count."""
    from . import dictionary
    low = (reply or '').casefold()
    words = set(re.findall(r"[a-z]+", low))
    for w in sorted(words):
        if len(w) < 3 or re.search(rf"\b(?:no|without|not|avoid|instead\s+of|free\s+of|swap\s+the|isn'?t|aren'?t)\s+(?:[\w-]+\s+){{0,3}}{w}\b", low):
            continue
        if w == thing or w.rstrip('s') == thing:
            return w
        try:
            senses = dictionary.senses(w)[0][:2]
        except Exception:
            senses = []
        for s in senses:
            gloss = str(s[1]).casefold()
            if thing == 'meat' and re.search(r"\b(?:meat|beef|pork|lamb|chicken|bacon|ham|sausage|mince|fish|tuna|salmon|prawns?)\b", gloss) \
                    and s[0] == 'noun' and not re.search(r"\b(?:substitute|vegetarian|meatless|imitation|or\s+vegetables?|vegetable\s+stock|"
                                                         r"(?:no|without|abstains?\s+from|does\s+not\s+eat|doesn'?t\s+eat)\s+(?:\w+\s+)?meat)\b", gloss):
                return w
            if thing not in ('meat',) and not re.search(r"\b(?:without|no)\s+" + re.escape(thing), gloss) and (
                    (s[0] == 'verb' and re.search(rf"\b{re.escape(thing)}s?\b", gloss)) or
                    (s[0] == 'noun' and re.search(rf"\b(?:in|from|inside)\s+(?:an?|the)\s+{re.escape(thing)}\b", gloss))):
                return w                      # "bake": "cook and make edible by putting in a hot oven"
    return None


def missing(st):
    """A fact the answer can't be given without, or ''."""
    if st.kind == 'draft':
        from . import deliverable
        try:
            req = deliverable.parse_message(st.draft_goal or st.goal)
            return deliverable.message_missing(req) or '' if req else ''
        except Exception:
            return ''
    if st.kind == 'compare' and len(st.options) < 2:
        return 'options'
    if st.kind in ('compare', 'calc') and st.options:
        # a price per counted thing against a flat price: the count decides, and it hasn't been given
        per_thing = [o for o in st.options if o.per and o.per not in PERIOD and not o.times]
        said = ' '.join([st.goal] + st.edits)
        if per_thing and len(per_thing) < len(st.options) and not re.search(
                rf"(?i)\b(?:\d+|{'|'.join(WORDN)})\s+(?:{'|'.join(re.escape(o.per) for o in per_thing)})", said):
            return 'count'
    return ''


# ------------------------------------------------------------------------------------------- replies from the state

def _gbp(cur, x):
    return f"{cur}{float(x):,.2f}"


def share_reply(st):
    """A total shared by a head count, with what was corrected or added: "£900 for 6" -> "it's 5" -> "+ £60 fee";
    "£186 for 6" + "10% tip" -> "Sam pays £10, split the rest between the other 5"."""
    heads = next((f for f in reversed(st.facts) if f.kind == 'heads'), None)
    money = [f for f in st.facts if f.kind == 'money']
    said = ' '.join([st.goal] + st.edits)
    if not heads or not money or not re.search(r"(?i)\b(?:each|per\s+(?:person|head)|split|share|sharing|between|how\s+much)\b", said):
        return None
    cur = re.search(r"[£$€]", said)[0]
    g = lambda x: _gbp(cur, x)
    base = sum(f.value for f in money)
    total = base
    steps = []
    if len(money) > 1:
        steps.append(' + '.join(g(f.value) + (f" {f.key}" if f.key else '') for f in money) + f" = {g(base)}")
    for p in [f for f in st.facts if f.kind == 'pct' and f.key in ('tip', 'service', 'gratuity', 'vat', 'tax')]:
        add = total * p.value / 100
        steps.append(f"{g(total)} + {float(p.value):g}% {p.key} ({g(add)}) = {g(total + add)}")
        total += add
    payers = [f for f in st.facts if f.kind == 'payer']
    rest_heads = next((f for f in reversed(st.facts) if f.kind == 'rest_heads'), None)
    n = rest_heads.value if rest_heads else heads.value - len(payers) if payers else heads.value
    left = total - sum(f.value for f in payers)
    for f in payers:
        steps.append(f"{g(total)} − {g(f.value)} from {f.key} = {g(left)}")
    each = left / n
    steps.append(f"{g(left)} ÷ {float(n):g} = {g(each)}")
    was = next((x for x in st.superseded if x.kind == 'heads'), None)
    note = f" (it was {g(total / was.value)} each with {int(was.value)})" if was and not payers else ''
    who = f"each for the other {float(n):g}" if payers else f"each with {float(n):g} sharing"
    head = f"**{g(each)} {who}**" + (f", and {', '.join(f'{f.key} pays {g(f.value)}' for f in payers)}" if payers else '') + note + '.'
    return head + "\n\nWorking: " + '; '.join(steps) + '.'


def _fits(st, o, cost, label):
    """Why an option is ruled out by a hard limit or need, or ''."""
    said = ' '.join([st.goal] + st.edits)
    key = re.escape(o.name.split()[-1])
    for sent in re.split(r"(?<=[.!?])\s+", said):
        if re.search(rf"(?i)\b{key}\b", sent) and re.search(r"(?i)\b(?:fully\s+booked|booked\s+up|sold\s+out|unavailable|not\s+available|"
                                                           r"no\s+longer\s+(?:available|an\s+option|doing)|out\s+of\s+stock|closed|can'?t\s+(?:do|make)\s+(?:it|that|the))\b", sent):
            return 'not available'

    cur = (re.search(r"[£$€]", said) or ['£'])[0]
    for c in st.constraint('max_money'):
        cap, per = c.value
        if (per and label.endswith(per)) or (not per and (label in ('', 'in total') or (not o.per and not o.times))):
            if cost > cap:
                return f"over your {_gbp(cur, cap)}{(' a ' + per) if per else ''} limit"
    for c in st.constraint('need'):
        words = [w for w in re.findall(r"[a-z]+", c.value.lower()) if len(w) > 3 and w not in ('need', 'needs', 'have', 'with')]
        mine = o.text.lower()
        if words and any(any(w in x.text.lower() for w in words) for x in st.options):
            if not any(w in mine for w in words) or re.search(r"\b(?:no|without|not)\s+(?:\w+\s+){0,2}(?:" + '|'.join(map(re.escape, words)) + r")", mine):
                return f"doesn't have {c.value}"
    return ''


def _liked(st, fitting):
    """The fitting option the user said something better about ("the Rowan is a lot comfier", "Volt Rider has a 90-mile
    range ... which gives us more range?"), or None."""
    said = ' '.join([st.goal] + st.edits)
    for o in fitting:
        k = re.escape(o.name.split()[-1])
        if re.search(rf"(?i)\b{k}\b\s+(?:is|'s|feels|looks|seems)\s+(?:a\s+lot\s+|much\s+|far\s+|way\s+|so\s+much\s+)?(?:\w+er|more\s+\w+|nicer|better)\b", said) \
                or re.search(rf"(?i)\b(?:we|i)\s+(?:prefer|like|love)\s+(?:the\s+)?{k}\b", said):
            return o
    want = re.search(r"(?i)\b(?:which|what)\b[^?]*\b(?:more|most|longer|bigger|larger|faster|better)\s+(\w+)", said)
    if want:
        best, top = None, None
        for o in fitting:
            m = re.search(rf"(?i)\b{re.escape(o.name.split()[-1])}\b[^.;]*?(\d[\d,.]*)[- ](?:\w+[- ])?{re.escape(want[1])}", said)
            if m and (top is None or float(m[1].replace(',', '')) > top):
                best, top = o, float(m[1].replace(',', ''))
        return best
    return None


def best_option(st):
    """(label, rows with reasons, the best fitting row) on one basis, or None."""
    b = basis(st)
    if not b:
        return None
    label, rows = b
    marked = [(o, cost, how, _fits(st, o, cost, label)) for o, cost, how in rows]
    ok = sorted([r for r in marked if not r[3]], key=lambda r: r[1])
    liked = _liked(st, [r[0] for r in ok])
    if liked is not None:
        ok = [r for r in ok if r[0] is liked] + [r for r in ok if r[0] is not liked]
    return label, marked, (ok[0] if ok else None), ok


def compare_reply(st):
    """Options put on the same footing before they are compared; hard limits and needs rule options out, preferences
    only break ties or are said."""
    got = best_option(st)
    if not got:
        return None
    label, marked, best, ok = got
    said = ' '.join([st.goal] + st.edits)
    cur = (re.search(r"[£$€]", said) or ['£'])[0]
    unit = f" {label}" if label else ''
    lines = '\n'.join(f"- {o.name}: {how} = {_gbp(cur, cost)}{unit}" + (f" ({why})" if why else '') for o, cost, how, why in marked)
    out = [r for r in marked if r[3]]
    if best is None:
        near = min(marked, key=lambda r: r[1])
        return f"None of them fits everything you said; the closest is {near[0].name} ({_gbp(cur, near[1])}{unit}), but it is {near[3]}.\n{lines}"
    if len(ok) == 1 and out:
        reason = f"it's the only one that fits ({out[0][0].name} {out[0][3].replace('over', 'is over', 1) if out[0][3].startswith('over') else out[0][3]})"
    elif len(ok) > 1 and ok[1][1] == best[1]:
        reason = "they cost the same, so either works"
    else:
        reason = "it's cheaper" + (f", by {_gbp(cur, ok[1][1] - best[1])}{unit}" if len(ok) > 1 else '')
    pref = ''
    for c in st.prefs:
        words = [w for w in re.findall(r"[a-z]+", c.value.lower()) if len(w) > 3]
        liked = [r for r in marked if any(w in r[0].text.lower() for w in words)]
        if liked and liked[0][0] is not best[0]:
            pref = f"\n\n{liked[0][0].name} would suit your preference ({c.value})" + (f", but it is {liked[0][3]}." if liked[0][3] else ", so it may be worth the extra if that matters more to you.")
    return f"I'd choose **{best[0].name}** ({_gbp(cur, best[1])}{unit}): {reason}.\n{lines}{pref}"


def _thread_ops(goal, edits):
    from . import deliverable
    ops = []
    for e in edits:
        try:
            ops += deliverable.read_edit(goal, e)
        except Exception:
            pass
    return ops


def draft_reply(st):
    from . import deliverable
    goal = st.draft_goal or st.goal
    try:
        new_goal, rest = deliverable.apply_edits(goal, _thread_ops(goal, st.edits))
        return deliverable.draft(new_goal, rest)
    except Exception:
        return None


def plan_reply(st, assistant):
    from . import deliverable
    try:
        new_goal, rest = deliverable.apply_edits(st.goal, _thread_ops(st.goal, st.edits))
        text = deliverable.plan(assistant, new_goal, rest)
        if text:
            text = deliverable.enforce(text, rest, st.goal, new_goal)
            text = deliverable._swap_days(text, rest, new_goal)
        return text
    except Exception:
        return None


def candidates(st, assistant, messages):
    """Replies rebuilt from the state, best first for the kind asked."""
    out = []
    from . import rate_chain
    if st.kind == 'calc':
        out.append(('chat/state-share', share_reply(st)))
        if st.calc_text:
            got = rate_chain.reply([{'role': 'user', 'content': st.calc_text}])
            out.append(('chat/state-calc', got and got['response']))
    if st.kind == 'compare':
        out.append(('chat/state-compare', compare_reply(st)))
        from . import chat_record
        try:
            got = chat_record.reply(messages)
            out.append(('chat/state-record', got and got.get('response')))
        except Exception:
            pass
        if st.calc_text:
            got = rate_chain.reply([{'role': 'user', 'content': st.calc_text}])
            out.append(('chat/state-calc', got and got['response']))
    if st.kind == 'draft':
        if st.edits:
            out.append(('chat/state-draft-edit', draft_edit(st, messages)))
        out.append(('chat/state-draft', draft_reply(st)))
    if st.kind == 'plan':
        if st.edits:
            out.append(('chat/state-plan-edit', plan_edit(st, messages)))
        out.append(('chat/state-plan', plan_reply(st, assistant)))
    return [(r, t) for r, t in out if t]


def select(assistant, messages, answer):
    """The reply to send: the one in hand when it has no problems against the state, else the rebuilt reply with the
    fewest problems (the one in hand wins ties)."""
    if not isinstance(answer, dict) or answer.get('hazards') or re.search(r"urgent|crisis|safety|emergency|electrical", str(answer.get('route', ''))):
        return answer
    st = build(messages)
    if st.kind == 'chat':
        return answer
    mine = problems(st, answer.get('response', ''), answer.get('route', ''))
    if st.kind == 'plan' and st.edits and not edit_applied(st, messages, answer.get('response', '')):
        mine.append('does not make the change asked for')
    if st.kind == 'draft' and st.edits:
        mine += draft_edit_problems(st, messages, answer.get('response', ''))
    if not mine:
        return dict(answer, state_checked=True)
    best, best_p = answer, mine
    for route, text in candidates(st, assistant, messages):
        p = problems(st, text)
        if st.kind == 'plan' and st.edits and not edit_applied(st, messages, text):
            p.append('does not make the change asked for')
        if st.kind == 'draft' and st.edits:
            p += draft_edit_problems(st, messages, text)
        if len(p) < len(best_p):
            best, best_p = dict(route=route, response=text, sources=[], state_checked=not p, replaced_route=answer.get('route'),
                                state_problems=p), p
    if best is answer:
        return dict(answer, state_problems=mine)
    import os
    if os.environ.get('CAEL_STATE_LOG'):
        import json
        with open(os.environ['CAEL_STATE_LOG'], 'a', encoding='utf-8') as f:
            f.write(json.dumps({'latest': st.latest[:160], 'kind': st.kind, 'from': answer.get('route'), 'to': best['route'],
                                'problems': mine, 'left': best_p}) + '\n')
    return best


# ------------------------------------------------------------------------------------------- edits to a given plan

_DAYLINE = r"(?im)^(?P<lead>\s*(?:[-*•]|\d+[.)])?\s*\*\*)(?P<label>(?:day|week|session)\s+{n}|{name})(?P<close>\*\*\s*:?)(?P<body>.*)$"


def _plan_given(messages, st):
    """The latest plan CAEL gave in this thread."""
    for m in reversed(messages[:-1]):
        if isinstance(m, dict) and m.get('role') == 'assistant' and len(LIST_LINE.findall(m.get('content') or '')) >= 3:
            return m['content']
    return ''


def _day_line(text, which):
    n = re.escape(which) if not which.isdigit() else which
    rx = _DAYLINE.format(n=n if which.isdigit() else r'\d+(?!\d)', name=n if not which.isdigit() else r'(?!x)x')
    return re.search(rx, text)


def plan_edit(st, messages):
    """ "swap day 2 and day 3", "move Saturday's to Sunday", "drop day 4": done on the plan already given, nothing
    else in it changed."""
    edit = st.latest
    given = _plan_given(messages, st)
    if not given:
        return None
    m = re.search(r"(?i)\b(?:swap|switch|exchange|flip)\s+(?:round\s+)?(?:day\s+)?(\d+|" + '|'.join(DAYS) + r")\s+(?:and|with|&)\s+(?:day\s+)?(\d+|" + '|'.join(DAYS) + r")\b", edit)
    if m:
        a, b = (_day_line(given, x.title() if not x.isdigit() else x) for x in (m[1], m[2]))
        if not a or not b:
            return None
        first, second = (a, b) if a.start() < b.start() else (b, a)
        out = given[:first.start('body')] + second['body'] + given[first.end('body'):second.start('body')] + first['body'] + given[second.end('body'):]
        return re.sub(r"\n\nYou said [^\n]*$", '', out)
    m = re.search(r"(?i)\b(?:drop|remove|delete|cut|skip|take\s+out)\s+(?:day\s+)?(\d+|" + '|'.join(DAYS) + r")\b", edit)
    if m:
        a = _day_line(given, m[1].title() if not m[1].isdigit() else m[1])
        if not a:
            return None
        return given[:a.start()] + given[a.end() + 1:]
    return None


def edit_applied(st, messages, reply):
    """A swap asked for and not made: the reply's lines for those days are as they were."""
    m = re.search(r"(?i)\b(?:swap|switch|exchange|flip)\s+(?:round\s+)?(?:day\s+)?(\d+|" + '|'.join(DAYS) + r")\s+(?:and|with|&)\s+(?:day\s+)?(\d+|" + '|'.join(DAYS) + r")\b", st.latest)
    given = _plan_given(messages, st)
    if not m or not given:
        return True
    x = m[1].title() if not m[1].isdigit() else m[1]
    a, r = _day_line(given, x), _day_line(reply or '', x)
    return not (a and r and a['body'].strip() == r['body'].strip())


# ------------------------------------------------------------------------------------------ edits to a given draft

def _draft_given(messages):
    """The latest message CAEL drafted, or ''."""
    for m in reversed(messages[:-1]):
        if isinstance(m, dict) and m.get('role') == 'assistant':
            text = m.get('content') or ''
            if GREETING.search(text) or SIGNOFF.search(text) or re.match(r"(?i)\s*\*\*subject:", text):
                return text
    return ''


def _sentences(text):
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+", text or '') if x.strip()]


def _statement(x):
    """What the user wants said, as a sentence of the message: "two are gluten free" -> "Two are gluten free."."""
    x = re.sub(r"(?i)^(?:that\s+)?", '', x.strip(' .,!'))
    x = re.sub(r"(?i)\b(?:my|our)\s+(?=\w)", lambda m: m[0], x)
    return x[:1].upper() + x[1:] + '.'


def _insert(draft, sentence):
    """A sentence put at the end of the body, before the sign-off and any request to reply."""
    lines = draft.split('\n')
    at = len(lines)
    for i in range(len(lines) - 1, -1, -1):
        if SIGNOFF.search(lines[i]) or not lines[i].strip() or re.match(r"(?i)\s*\[your name\]", lines[i]):
            at = i
            continue
        break
    body_end = at
    while body_end > 0 and not lines[body_end - 1].strip():
        body_end -= 1
    last = lines[body_end - 1] if body_end else ''
    parts = _sentences(last)
    if parts and re.match(r"(?i)(?:please\s+(?:let\s+me\s+know|reply|confirm)|let\s+me\s+know|thanks|thank\s+you)", parts[-1]) and len(parts) > 1:
        lines[body_end - 1] = ' '.join(parts[:-1] + [sentence, parts[-1]])
    elif body_end:
        lines[body_end - 1] = last.rstrip() + ' ' + sentence
    else:
        lines.insert(0, sentence)
    return '\n'.join(lines)


def _strip_back(edit):
    """ "back to the flyer, add that ..." -> "add that ..."."""
    return re.sub(r"(?i)^\s*(?:ok(?:ay)?[\s,]+|right[\s,]+|anyway[\s,]+)?(?:back\s+to|for|on|in)\s+the\s+[a-z-]+\s*[,:;-]\s*", '', edit)


_SLOTS = {
    'time': r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)?\b(?=(?:\s*(?:am|pm|o'?clock))?(?:[\s.,!?]|$))",
    'day': r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
    'date': r"\b\d{1,2}(?:st|nd|rd|th)\b",
}


def _slot_change(edit, draft):
    """ "change the time to 8", "make the day Friday", "move it to the 12th": the one value of that kind in the draft
    replaced, nothing else touched."""
    m = re.search(r"(?i)\b(?:change|make|move|switch|set|put)\s+(?:the\s+)?(?P<slot>time|day|date|start(?:\s+time)?)\s+(?:to|for)\s+(?P<new>[^,.;!?]+)", edit) or \
        re.search(r"(?i)\b(?:change|make|move|switch)\s+it\s+to\s+(?P<new>[^,.;!?]+)", edit)
    if not m:
        return None
    new = m['new'].strip()
    slot = (m.groupdict().get('slot') or '').split()[0].lower() if m.groupdict().get('slot') else \
        'day' if re.fullmatch(_SLOTS['day'], new, re.I) else 'date' if re.search(_SLOTS['date'], new) else 'time' if re.fullmatch(r"\d{1,2}(?::\d{2})?\s*(?:am|pm)?", new, re.I) else ''
    slot = 'time' if slot == 'start' else slot
    if slot not in _SLOTS:
        return None
    body_start = draft.find('\n')
    head, body = (draft[:body_start], draft[body_start:]) if body_start > 0 else ('', draft)
    hits = [x for x in re.finditer(_SLOTS[slot], body, re.I) if not (slot == 'time' and re.match(r"\d{1,2}(?:st|nd|rd|th)", body[x.start():]))]
    if slot == 'time':
        hits = [x for x in hits if re.search(r"(?i)\b(?:at|from|until|till|by|to)\s*$", body[max(0, x.start() - 8):x.start()]) or re.search(r"[:]|am|pm", x[0], re.I)]
    if len(hits) != 1:
        return None
    x = hits[0]
    return head + body[:x.start()] + new + body[x.end():]


def draft_edit(st, messages):
    """The latest turn done on the draft already given, nothing else in it changed: a corrected value replaced, a
    sentence added, a detail swapped for what the user wants said instead."""
    given = _draft_given(messages)
    edit = _strip_back(st.latest)
    if not given:
        return None
    out = given
    slot = _slot_change(edit, out)
    if slot:
        return slot
    # "don't say it's a family thing, just say personal reasons"
    m = re.search(r"(?i)\b(?:don'?t|do\s+not)\s+(?:say|mention|put)\s+(?:that\s+)?(?:it'?s\s+|it\s+is\s+)?(?:an?\s+|the\s+)?(?P<x>[^,.;]+?)\s*[,;.]?\s*"
                  r"(?:just\s+|instead\s+|only\s+)?(?:say|put|write)\s+(?:that\s+)?(?:it'?s\s+)?(?P<y>[^,.;]+)", edit)
    if m:
        x, y = m['x'].strip(), m['y'].strip()
        hit = re.search(rf"(?i)\b(?:an?\s+|the\s+)?{re.escape(x)}\b", out)
        if not hit:
            return None
        return out[:hit.start()] + y + out[hit.end():]
    # "add that two are gluten free", "and say it's bring a bottle", "also mention parking is free"
    m = re.match(r"(?i)\s*(?:(?:and|also|oh|ok|okay|please|can\s+you|could\s+you)[\s,]+)*(?:add|say|mention|include|put\s+in|tell\s+them)\s+(?:that\s+)?(?P<x>.+)$", edit)
    if m and not re.match(r"(?i)(?:a|an|the|some|more)\s+(?:bit|line|sentence|detail|thanks|emoji|joke|greeting|sign-?off)\b", m['x']):
        x = m['x'].strip(' .!')
        x = re.sub(r"(?i)^(?:it'?s|it\s+is)\s+", "It's ", x)
        return _insert(out, _statement(x))
    # "training is at 5:30 not 6": the old value swapped for the new one wherever it stands as a whole value
    pair = _plain_correction(edit)
    if pair:
        old, new = pair
        hit = list(re.finditer(rf"(?<![\w:.]){re.escape(old)}(?![\w:])", out))
        if hit:
            return re.sub(rf"(?<![\w:.]){re.escape(old)}(?![\w:])", new, out)
    # a correction: each superseded value replaced by the value now true, in place
    changed = False
    for g in st.superseded:
        if g.kind not in ('quantity', 'money', 'text'):
            continue
        new = next((f for f in st.facts if f.kind == g.kind and f.key == g.key and f.text != g.text), None)
        old_t, new_t = (str(g.value), None) if g.kind == 'text' else (g.text, new.text if new else None)
        if g.kind == 'text':
            try:
                from . import deliverable
                ops = deliverable.read_edit(st.goal, edit)
                new_t = next((str(op[2]) for op in ops if op[0] == 'replace' and str(op[1]) == old_t), None)
            except Exception:
                new_t = None
        if new_t and old_t in out:
            out = out.replace(old_t, new_t)
            changed = True
    return out if changed else None


def draft_edit_problems(st, messages, reply):
    """A correction that rewrote more than the value it replaces, an addition left out, a detail kept that the user
    asked to swap or drop."""
    given = _draft_given(messages)
    if not given or st.kind != 'draft':
        return []
    out = []
    edit = _strip_back(st.latest)
    m = re.match(r"(?i)\s*(?:(?:and|also|oh|ok|okay|please)[\s,]+)*(?:add|say|mention|include)\s+(?:that\s+)?(?P<x>.+)$", edit)
    if m:
        from . import request_reading as R
        want = {R.stem(w) for w in R.content(m['x'])}
        have = {R.stem(w) for w in R.content(reply or '')}
        if want and len(want & have) * 2 < len(want):
            out.append('leaves out what the user asked to add')
    m = re.search(r"(?i)\b(?:don'?t|do\s+not)\s+(?:say|mention|put)\s+(?:that\s+)?(?:it'?s\s+|it\s+is\s+)?(?:an?\s+|the\s+)?(?P<x>[^,.;]+?)\s*(?:[,;.]|$)", edit)
    if m and re.search(rf"(?i)\b{re.escape(m['x'].strip())}\b", _body(reply or '')):
        out.append(f'still says "{m["x"].strip()}"')
    if CORRECTING.search(edit) and not EDIT_VERB.match(edit) and st.superseded:
        expected = draft_edit(st, messages)
        if expected:
            clean = lambda t: re.sub(r"\s+", ' ', re.sub(r"\[[^\]]*\]|\*\*", '', t)).strip(' .').casefold()
            want = [clean(x) for x in _sentences(_body(expected)) if len(clean(x).split()) >= 3]
            body = clean(_body(reply or ''))
            lost = [x for x in want if x not in body]
            if want and len(lost) * 2 >= len(want):
                out.append('rewrites parts of the message the correction did not touch')
    return out


def _plain_correction(edit):
    """ "training is at 5:30 not 6", "it's Leo, not Theo": (old, new) said in one breath, or None."""
    e = re.sub(r"(?i)^\s*(?:ok|okay|right|sorry|oh|actually|back\s+to\s+the\s+\w+|for\s+the\s+\w+)[\s,:;-]*", '', edit)
    e = re.sub(r"(?i)^\s*(?:ok|okay|right|sorry|oh|actually)[\s,:;-]*", '', e)
    m = re.search(r"(?i)(?P<new>[\w:.£$€'-]+)\s*,?\s+(?:not|instead\s+of|rather\s+than)\s+(?P<old>[\w:.£$€'-]+)\s*[.!]?\s*$", e)
    if m:
        return m['old'], m['new']
    m = re.search(r"(?i)\b(?:not|no\s+longer)\s+(?P<old>[\w:.£$€'-]+)\s*,?\s+(?:but|it'?s|now)\s+(?P<new>[\w:.£$€'-]+)\s*[.!]?\s*$", e)
    return (m['old'], m['new']) if m else None
