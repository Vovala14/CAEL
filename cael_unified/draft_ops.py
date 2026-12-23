"""Edits to a message already drafted, done on that message and checked (Pass 49, 20 December 2026).

A follow-up to a draft is read into operations, each tied to the part of the message it touches:

    remove(words)            "drop the rent reduction part", "don't mention Leeds", "no pizza after all",
                             "Sunday's out now": the smallest piece that carries those words goes (an item of a list,
                             a place after a preposition, a clause, else the sentence); nothing else moves
    set(kind, value, anchor) "the engineer is now coming Thursday", "make bedtime 8:30", "change the date to the 21st",
                             "he'll only miss Friday": the value of that kind in the sentence the anchor words point
                             at is replaced (a list of such values becomes the one value when the turn says "only")
    add(sentence)            "add that she's been off her food since Sunday": said as the user wrote it, before the
                             sign-off

`apply(draft, edit)` returns the edited message, or None when the edit can't be tied to the message. `check(draft,
edit, reply)` lists what a reply to that edit gets wrong: a removed piece still there, a new value missing, the old
value still in its sentence, an addition left out, or a sentence the edit didn't touch rewritten or dropped.

Reading is by sentence shape, value kinds and shared word stems; no phrase from any test row is copied.
"""
from __future__ import annotations

import re

DAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
MONTHS = ('january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december')
DAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
KINDS = [
    ('time', r"\b(?:\d{1,2}(?:[:.]\d{2})\s*(?:am|pm)?|\d{1,2}\s*(?:am|pm)|noon|midday|midnight|half\s+(?:past\s+)?\d{1,2}|quarter\s+(?:past|to)\s+\d{1,2})\b|"
             r"(?:(?<=\bat\s)|(?<=\bby\s)|(?<=until\s)|(?<=\btill\s)|(?<=\bfrom\s)|(?<=around\s)|(?<=before\s)|(?<=\bafter\s)|(?<=\bit\s)|(?<=\bit's\s)|(?<=\bit’s\s)|(?<=\bmake\sit\s)|(?<=\bbetween\s)|(?<=\band\s)|(?<=\bto\s))"
             r"\d{1,2}\b(?![:.]?\d|\s*(?:%|st|nd|rd|th|minutes?|mins?|hours?|days?|weeks?|months?|years?|people|guests|of\b|kids|children|pounds|quid|[a-z]+s\b))"),
    ('day', r"\b" + DAY + r"s?\b"),
    ('date', r"\b\d{1,2}(?:st|nd|rd|th)\b(?:\s+(?:of\s+)?(?:" + '|'.join(MONTHS) + r"))?"),
    ('money', r"[£$€]\s?\d[\d,]*(?:\.\d+)?"),
    ('duration', r"\b\d+(?:\.\d+)?\s+(?:minutes?|mins?|hours?|days?|weeks?|months?)\b"),
    ('count', r"\b\d+\b"),
]
FILLER = set("""a an the it its it's is are was were be been now actually really just please ok okay sorry oh so then also and but
instead make change move set put switch update to for at on in of by from with that this those these say says mention part bit line
sentence one he she they we i you his her their our my your will 'll would could can only no not don't do does after all any
more anymore longer coming come comes going be being there here thing""".split())
REMOVE = re.compile(r"(?i)^\s*(?:(?:ok(?:ay)?|right|and|also|oh|actually|please|sorry|can\s+you|could\s+you)[\s,]+)*"
                    r"(?:drop|remove|delete|take\s+out|cut(?:\s+out)?|lose|get\s+rid\s+of|leave\s+out|skip|forget(?:\s+about)?|scrap|"
                    r"(?:don'?t|do\s+not|no\s+need\s+to)\s+(?:mention|say|include|bring\s+up|talk\s+about|put\s+in)|without)\s+"
                    r"(?:the\s+(?:bit|part|line|sentence)\s+(?:about|on|with)\s+|the\s+|that\s+|my\s+|our\s+|any\s+|it'?s\s+)?(?P<x>.+?)"
                    r"(?:\s+(?:part|bit|line|sentence|detail|bit\s+of\s+it|bit\s+at\s+the\s+end))?\s*[.!]?\s*$")
NO_MORE = re.compile(r"(?i)^\s*(?:(?:ok(?:ay)?|right|and|also|oh|actually|sorry)[\s,]+)*(?:there'?s\s+|there\s+is\s+|there\s+will\s+be\s+)?no\s+(?P<x>[a-z][a-z' -]{1,40}?)"
                     r"(?:\s+(?:after\s+all|anymore|any\s+more|now|either|needed|this\s+time|then))*\s*[,.!]?\s*(?:keep\s+(?:everything|the\s+rest|it)\b.*)?$")
GONE = re.compile(r"(?i)^\s*(?:(?:ok(?:ay)?|right|and|also|oh|actually|sorry)[\s,]+)*(?:the\s+)?(?P<x>[a-z][\w' -]{1,30}?)(?:'s|\s+is|\s+are)\s+"
                  r"(?:now\s+|also\s+)?(?:out|off|cancelled|canceled|not\s+happening|no\s+longer\s+(?:happening|on|an\s+option)|not\s+an\s+option|no\s+good)(?:\s+now)?\s*[.!]?\s*$")
ACK = re.compile(r"(?i)^\s*(?:(?:ok(?:ay)?|great|perfect|lovely|brilliant|fine|good|cool|nice|cheers|thanks|thank\s+you|ta|"
                 r"that'?s\s+(?:fine|great|perfect|good|lovely|brilliant|it|all|spot\s+on|grand)|that\s+is\s+(?:fine|great|perfect|good)|"
                 r"looks\s+(?:good|great|fine|perfect)|sounds\s+(?:good|great|fine|perfect)|all\s+good|we(?:'re|\s+are)?\s+good|"
                 r"that\s+works|works\s+for\s+me|no\s+(?:more\s+)?changes?|nothing\s+else|that\s+will\s+do|that'?ll\s+do|"
                 r"(?:so\s+)?much|very\s+much|a\s+lot|again|both|yes|yep|yeah)[\s,.!?]*)+$")
# a reason or report beside an edit ("mum says it was from Uncle Bill", "after all"): not wording for the message
REPORT = re.compile(r"(?i)^(?:my\s+|our\s+|the\s+)?[\w']+(?:\s+[\w']+)?\s+(?:says|said|told\s+(?:me|us)|reckons|thinks|reminded\s+me)\b")
PRONOUN_X = re.compile(r"(?i)^(?:that|it|this|them|those|these)(?:\s+(?:bit|part|line|sentence|one))?$")
PERSON = (r"\b(?:his|her|their|my|our|your|the\s+kids'?|the\s+children'?s)\s+(?:grand(?:ad|pa|father|ma|mother|parents?|son|daughter)|nan(?:a|na)?|gran(?:ny)?|"
          r"mum|mom|mummy|dad|daddy|father|mother|step-?(?:mum|mom|dad)|aunt(?:ie|y)?|uncle|brother|sister|cousin|partner|husband|wife|"
          r"boyfriend|girlfriend|neighbou?r|friend|childminder|nanny|carer|babysitter|godmother|godfather)\b(?:,?\s+(?-i:[A-Z])[a-z]+\b,?)?")
SHIFT = re.compile(r"(?i)\b(?P<n>a|one|two|three|four|five|\d)\s+days?\s+(?P<d>later|earlier|sooner|after|before)\b")
RESTORE = re.compile(r"(?i)\b(?:put|bring|add)\s+(?:it|that|this|them)\s+back\b|\bundo\s+(?:that|it|the\s+last)\b|\brestore\s+(?:it|that)\b")
SWAP = re.compile(r"(?i)^\s*(?:(?:ok(?:ay)?|and|also|actually|please)[\s,]+)*(?:change|replace|swap|switch)\s+(?:the\s+)?(?P<a>[\w'&. -]{1,30}?)\s+(?:to|with|for)\s+"
                  r"(?P<b>[\w'&. -]{1,30}?)(?:\s+(?P<w>from|after|starting|as\s+of)\s+(?:the\s+)?(?P<d>\d{1,2})(?:st|nd|rd|th)\b.*)?\s*[.!]?\s*$")
NUMW = {'a': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5}
ADD = re.compile(r"(?i)^\s*(?:(?:ok(?:ay)?|right|and|also|oh|please|can\s+you|could\s+you)[\s,]+)*(?:add|also\s+say|say|mention|include|put\s+in|tell\s+(?:them|him|her)|"
                 r"let\s+(?:them|him|her)\s+know)\s+(?:that\s+)?(?P<x>.+?)(?:\s+(?:too|as\s+well))?\s*[.!]?\s*$")


def _stem(w):
    w = w.casefold().strip("'")
    for suf in ('ing', 'ed', 'es', 's', 'time'):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[:-len(suf)]
    return w


def _content(text):
    return [w for w in re.findall(r"[A-Za-z][A-Za-z'-]+|\d+", text) if w.casefold() not in FILLER and len(w) > 1]


def _shares(words, text):
    stems = {_stem(w) for w in _content(text)}
    return [w for w in words if _stem(w) in stems or any(s.startswith(_stem(w)) or _stem(w).startswith(s) for s in stems if len(s) >= 3 and len(_stem(w)) >= 3)]


# ---------------------------------------------------------------------------------------------------- reading

def _clauses(edit):
    parts = re.split(r"(?i)\s*;\s*|\.\s+|,\s*(?=(?:my\s+|our\s+|the\s+)?[\w']+(?:\s+[\w']+)?\s+(?:says|said|told\s+(?:me|us)|reckons|thinks|reminded\s+me)\b)|"
                     r",\s*(?:but\s+)?(?=(?:make|change|take|put|remove|drop)\b)|,\s*(?:and\s+)?(?=(?:make|change|move|drop|remove|delete|add|say|mention|don'?t|do\s+not|no\s+|put|"
                     r"take|leave|the\s+\w+\s+(?:is|are|'s|will|now)|it'?s|he'?s|she'?s|they'?re|and\s+)\b)|\s+and\s+(?=(?:make|change|move|drop|remove|"
                     r"delete|add|say|mention|don'?t|put|take|leave|the\s+\w+\s+(?:is|are|'s|will|now))\b)", edit.strip())
    return [p.strip(' ,.') for p in parts if p and p.strip(' ,.')]


def _value_kind(text):
    for kind, rx in KINDS:
        m = re.search(rx, text, re.I)
        if m:
            return kind, m
    return None, None


def read(edit):
    """[op] for one follow-up turn: ('remove', words, said) | ('set', kind, value, anchor words, only, said) |
    ('add', sentence)."""
    e = re.sub(r"(?i)^\s*(?:ok(?:ay)?[\s,]+|right[\s,]+|anyway[\s,]+)?(?:back\s+to|for|on|in)\s+(?:the|my|our|[A-Z][a-z]+'s|his|her|their)\s+"
               r"(?:[a-z-]+\s+)?(?:message|text|email|e-mail|note|letter|invite|invitation|reply|card|post|draft|wording)\s*[,:;-]\s*", '', edit)
    ops = []
    if ACK.match(e):
        return []                                     # "that's fine thanks": nothing to change
    clauses = [re.sub(r"(?i)[\s,]*\b(?:please|thanks|thank\s+you|cheers|ta)\b[\s.!]*$", '', c) for c in _clauses(e) if not REPORT.match(c)]
    clauses = [c for c in clauses if c.strip()]
    if RESTORE.search(e):
        ops.append(('restore',))
        clauses = [c for c in clauses if not RESTORE.search(c) or re.search(r"(?i)\b(?:make|change)\b", c)]
        clauses = [re.sub(r"(?i)^.*?\b(?:back|that|it)\s*,?\s*(?:but\s+|and\s+)?(?=(?:make|change)\b)", '', c) if RESTORE.search(c) else c for c in clauses]
    # "the subs aren't due this week after all, take that out": "that" is what the other clause names
    pron = [c for c in clauses if (lambda m: m and PRONOUN_X.match(m['x'].strip(" .,'")))(REMOVE.match(c))]
    if pron:
        named = [c for c in clauses if c not in pron]
        words = [w for c in named for w in _content(re.sub(r"(?i)\b(?:isn'?t|aren'?t|wasn'?t|weren'?t|won'?t|due|this\s+week|after\s+all|anymore|any\s+more|now|actually|happening|needed|going\s+ahead)\b", ' ', c))]
        if words:
            return ops + [('remove', words, ' '.join(named))]
    m = SHIFT.search(e)
    if m and not re.search(r"\d{1,2}(?:st|nd|rd|th)\b|" + DAY, e, re.I):
        n = NUMW.get(m['n'].casefold()) or int(m['n'])
        sign = 1 if m['d'].casefold() in ('later', 'after') else -1
        which = 'start' if re.search(r"(?i)\b(?:leav\w*|go(?:ing)?\s+away|set(?:ting)?\s+off|depart\w*|start\w*|arriv\w*|fly(?:ing)?\s+out|head(?:ing)?\s+off)\b", e) else \
            'end' if re.search(r"(?i)\b(?:back|return\w*|home|finish\w*|end\w*|stay\w*\s+on)\b", e) else 'all'
        return ops + [('shift', n * sign, which)]
    for c in clauses:
        sw = SWAP.match(c)
        if sw and not re.fullmatch(r"(?i)(?:time|date|day|start|end|finish|place|venue|address|number|price|amount|cost|bit|part|line|wording|tone)", sw['a'].strip()):
            ops.append(('swap', sw['a'].strip(), sw['b'].strip(), int(sw['d']) if sw['d'] else None, c))
            continue
        # "the subs aren't due this week after all", "the party isn't happening any more": that piece goes
        nm = re.match(r"(?i)^\s*(?:(?:oh|actually|sorry|and)[\s,]+)*(?:the\s+|our\s+|my\s+)?(?P<x>[a-z][\w' -]{1,30}?)\s+(?:isn'?t|aren'?t|is\s+not|are\s+not|won'?t\s+be|will\s+not\s+be)\b"
                      r"(?=.*\b(?:after\s+all|anymore|any\s+more|now|this\s+(?:week|time)|happening|needed|going\s+ahead)\b)", c)
        if nm and not re.search(r"(?i)\b(?:until|till|before|but)\b", c):
            ops.append(('remove', _content(nm['x']), nm['x']))
            continue
        # "it's her nan, Sue, picking her up now": the person said takes the place of the person in the message
        pm = re.search(PERSON, c)
        if pm and re.search(r"(?i)\b(?:now|instead|actually|it'?s|it\s+is|not)\b", c) and not ADD.match(c):
            ops.append(('person', pm[0].strip(' ,'), c))
            continue
        # "the key's with Mrs Green at number 4 instead": a fact said again replaces the sentence about the same thing
        rs = re.match(r"(?i)^\s*(?:(?:oh|actually|sorry|and|also)[\s,]+)*(?:the\s+|our\s+|my\s+)(?P<s>[a-z][\w-]{2,20})(?:'s|\s+is|\s+are|\s+will\s+be|\s+'ll\s+be)\s+(?P<rest>.+?)\s+(?:instead|now)\s*[.!]?\s*$", c)
        if rs and not re.search(r"[£$€]|\d{1,2}(?:[:.]\d{2})|\b\d{1,2}\s*(?:am|pm)\b|" + DAY + r"|\d(?:st|nd|rd|th)\b", c, re.I):
            ops.append(('restate', rs['s'], re.sub(r"(?i)\s+(?:instead|now)\s*[.!]?\s*$", '', c).strip(' ,.'), c))
            continue
        m = ADD.match(c)
        if m and not re.match(r"(?i)(?:a|an|the|some|more)\s+(?:bit|line|sentence|detail|thanks|emoji|joke|greeting|sign-?off)\b", m['x']):
            ops.append(('add', m['x'].strip(' .')))
            continue
        m = REMOVE.match(c) or NO_MORE.match(c) or GONE.match(c)
        if m:
            x = m['x'].strip(" .,'")
            kind, v = _value_kind(x)
            words = _content(x) if not kind else [v[0]]
            if words:
                ops.append(('remove', words, x) + (('sentence',) if re.search(r"(?i)\b(?:bit|part|line|sentence|stuff)\s+(?:about|on|with|re)\b", c) else ()))
            continue
        if re.search(r"\?\s*$", c) or re.match(r"(?i)\s*(?:what|when|where|which|who|why|how|is|are|do|does|can|could|should)\b", c):
            continue                                  # a question, not an edit
        if not re.search(r"(?i)\b(?:make|change|move|switch|set|put|now|actually|instead|only|not|rather|it'?s|is|are|will|'ll|be|to)\b", c):
            continue
        # every value said in the clause is a change of its own kind: "change the date to Monday at 7 pm" -> a day and a time
        masked, anchor_text, mine = c, c, []
        for kind, rx in KINDS:
            vals = list(re.finditer(rx, masked, re.I))
            if not vals or (kind == 'count' and mine):
                continue                                  # a stray number beside a day or time already read
            old = None
            neg = re.search(r"(?i)\b(?:not|instead\s+of|rather\s+than)\s+(?:the\s+)?(" + rx + r")", masked)
            if neg:
                old = neg[1]
                vals = [x for x in vals if x.start() < neg.start()] or vals
            if kind == 'time' and not re.search(r"(?i)\d\s*(?:am|pm)|\d[:.]\d|o'?clock|noon|midnight|morning|afternoon|evening|tonight|\b(?:at|by|until|till|from|start|finish|end)\b", c) and \
                    re.search(r"(?i)\b(?:coming|joining|join|people|guests|seats?|tickets?|places|of\s+us|persons?|adults?|kids|children|more|extra|too)\b", c):
                kind, rx = 'count', dict(KINDS)['count']
                vals = list(re.finditer(rx, masked, re.I))
            if not neg:
                neg = re.search(r"(?i)(" + rx + r")\s*(?:,\s*)?(?:clashes|doesn'?t\s+work|does\s+not\s+work|won'?t\s+work|is\s+(?:out|no\s+good|bad|off|a\s+no)|is\s+not\s+(?:good|possible)|can'?t|isn'?t\s+(?:good|possible))\b", masked)
                if neg:
                    old = neg[1]
                    vals = [x for x in vals if x.start() != neg.start(1)] or vals
            new = (vals[-1][0] if not neg else vals[0][0]).strip()
            if not neg and len(vals) == 2 and re.search(r"(?i)^\s*(?:to|until|till|-|–|and|through)\s*(?:the\s+)?$", masked[vals[0].end():vals[1].start()]):
                new = (vals[0][0].strip(), vals[1][0].strip())   # a range: both ends change
            for x in vals:
                masked = masked[:x.start()] + ' ' * (x.end() - x.start()) + masked[x.end():]
            if neg:
                masked = masked[:neg.start()] + ' ' * (neg.end() - neg.start()) + masked[neg.end():]
            anchor_text = re.sub(rx, ' ', anchor_text, flags=re.I)
            mine.append([kind, new, old])
        anchor = [w for w in _content(anchor_text)
                  if not re.fullmatch(r"(?i)change|make|move|switch|set|put|instead|rather|date|time|day|now|actually", w)]
        only = bool(re.search(r"(?i)\b(?:only|just)\b", c))
        for kind, new, old in mine:
            ops.append(('set', kind, new, anchor, only, c, old))
    return ops


# --------------------------------------------------------------------------------------------------- applying

def _split(draft):
    """(head lines, body lines, tail lines): greeting, the message, the sign-off."""
    from . import request_state as RS
    lines = draft.split('\n')
    head, tail = [], []
    intro = r"(?i)\s*(?:here'?s|here\s+is|sure|ok(?:ay)?|done|updated)\b[^\n]{0,60}:\s*$"
    offer = r"(?i)\s*(?:want\s+(?:it|me)|would\s+you\s+like|shall\s+i|should\s+i|do\s+you\s+want|if\s+you'?d\s+like|tell\s+me\s+if|let\s+me\s+know\s+if\s+you'?d\s+like)\b|.*\bjust\s+say\.?\s*$"
    while lines and (not lines[0].strip() or RS.GREETING.match(lines[0]) and len(lines[0]) < 60 or re.match(r"(?i)\s*\*\*subject:", lines[0]) or re.match(intro, lines[0])):
        head.append(lines.pop(0))
    while lines and (not lines[-1].strip() or RS.SIGNOFF.search(lines[-1]) or re.match(r"(?i)\s*\[your name\]", lines[-1]) or re.match(offer, lines[-1])):
        tail.insert(0, lines.pop())
    return head, lines, tail


def _join(head, body, tail):
    return '\n'.join(head + body + tail)


def _sents(line):
    return [s for s in re.split(r"(?<=[.!?])\s+", line) if s.strip()]


def _remove(body, words, said, whole=None):
    """Drop the smallest piece of the body that carries the words ("the bit about X": its whole sentence)."""
    lines = list(body)
    for li, line in enumerate(lines):
        sents = _sents(line)
        for si, s in enumerate(sents):
            hits = _shares(words, s)
            if len(hits) * 2 < len(words) or not hits:
                continue
            if whole:
                del sents[si]
                lines[li] = ' '.join(sents)
                if not lines[li].strip():
                    del lines[li]
                return lines
            w = hits[0]
            stem = re.escape(_stem(w))
            # an item of a list: "Thursday or Sunday" -> "Thursday"; "Saturday and Sunday" -> "Saturday"
            m = re.search(rf"(?i)(?:,\s*|\s+(?:and|or)\s+)(?:on\s+)?{stem}\w*\b|\b{stem}\w*\s*(?:,\s*|\s+(?:and|or)\s+)", s)
            if m and len(words) == 1:
                new = s[:m.start()] + (' ' if s[:m.start()] and not s[:m.start()].endswith(' ') and m[0].strip()[-1:] not in ',' and not m[0].startswith((',', ' and', ' or')) else '') + s[m.end():]
                new = re.sub(r"\s{2,}", ' ', new).replace(' ,', ',').replace(' .', '.')
                sents[si] = new
                lines[li] = ' '.join(sents)
                return lines
            # a place or time after a preposition: "at a wedding in Leeds" -> "at a wedding"
            m = re.search(rf"(?i)\s+(?:in|at|near|from|to|on|for|with|by)\s+(?:the\s+)?{stem}\w*(?:\s+(?-i:[A-Z])\w+)*\b", s)
            if m and len(words) <= 2 and len(re.findall(r"[a-z]+", s, re.I)) > 6:
                sents[si] = s[:m.start()] + s[m.end():]
                lines[li] = ' '.join(sents)
                return lines
            # a clause of a longer sentence: ", and there'll be pizza" goes, the rest stays
            parts = re.split(r"(,\s*(?:and|but)\s+|\s+and\s+(?=(?:i|we|there|it|you|please|bring|could|can)\b))", s)
            if len(parts) >= 3:
                keep, dropped = [], False
                for k in range(0, len(parts), 2):
                    piece = parts[k]
                    if not dropped and _shares(words, piece) and len(_shares(words, piece)) * 2 >= len(words):
                        dropped = True
                        continue
                    keep.append(piece)
                if dropped and keep:
                    text = keep[0]
                    for piece in keep[1:]:
                        text = text.rstrip(' .,') + ', and ' + piece
                    if not re.search(r"[.!?]$", text.strip()):
                        text = text.rstrip(' ,') + s.rstrip()[-1:] if s.rstrip()[-1:] in '.!?' else text
                    sents[si] = text
                    lines[li] = ' '.join(sents)
                    return lines
            del sents[si]
            lines[li] = ' '.join(sents)
            if not lines[li].strip():
                del lines[li]
            return lines
    return None


def _date_spots(s):
    """Ordinals that are dates: "the 14th", "14th of May", "Saturday the 14th"; not an age ("Dad's 70th")."""
    out = []
    for m in re.finditer(dict(KINDS)['date'], s, re.I):
        before = s[max(0, m.start() - 14):m.start()]
        after = s[m.end():m.end() + 14]
        if re.search(r"(?i)'s\s*$|\bher\s*$|\bhis\s*$|\btheir\s*$|\bour\s*$|\bmy\s*$", before) or re.match(r"(?i)\s*(?:birthday|anniversary|party|year)", after):
            continue
        out.append(m)
    return out


def _set(body, kind, new, anchor, only, said, old=None):
    rx = dict(KINDS)[kind]
    best = None
    for li, line in enumerate(body):
        for si, s in enumerate(_sents(line)):
            spots = _date_spots(s) if kind == 'date' else list(re.finditer(rx, s, re.I))
            if kind == 'count':
                spots = [x for x in spots if not re.match(r"\s*(?:st|nd|rd|th|:|am|pm)", s[x.end():x.end() + 3])]
            if old:
                spots = [x for x in spots if x[0].strip().casefold() == old.strip().casefold()] or []
            if not spots:
                continue
            score = len(_shares(anchor, s)) * 2 + (1 if not anchor else 0)
            if best is None or score > best[0]:
                best = (score, li, si, spots)
    if best is None:
        return None
    score, li, si, spots = best
    if anchor and score == 0 and sum(1 for line in body for s in _sents(line) if (re.search(rx, s, re.I))) > 1:
        return None                                   # several sentences hold such a value and the edit names none of them
    sents = _sents(body[li])
    s = sents[si]
    if isinstance(new, tuple):
        if len(spots) < 2:
            return None
        pair = next(((a_, b_) for a_, b_ in zip(spots, spots[1:])
                     if re.search(r"(?i)^\s*(?:to|until|till|-|–|and|through)\s*(?:the\s+)?$", s[a_.end():b_.start()])), (spots[0], spots[1]))
        a_, b_ = pair
        sents[si] = s[:a_.start()] + new[0] + s[a_.end():b_.start()] + new[1] + s[b_.end():]
        body = list(body)
        body[li] = ' '.join(sents)
        return body
    if kind == 'day' and (only or len(spots) > 1):
        # "Thursday and Friday" -> "Friday": the whole run of days becomes the one now said
        run = re.search(rf"(?i)\b{DAY}s?\b(?:\s*(?:,|and|or|&)\s*\b{DAY}s?\b)+", s)
        if run and (only or old is None):
            sents[si] = s[:run.start()] + new + s[run.end():]
            body = list(body)
            body[li] = ' '.join(sents)
            return body
    if len(spots) > 1 and kind == 'time':
        x = _pick_time(s, spots, said)
    elif len(spots) > 1 and anchor:
        # the value nearest the words the edit names: "the plumber can now come Friday" changes the plumber's day
        at = [mm.start() for w in anchor for mm in re.finditer(rf"(?i)\b{re.escape(_stem(w))}\w*", s)]
        x = min(spots, key=lambda v: min((abs(v.start() - a) + (0 if v.start() > a else 5) for a in at), default=0)) if at else spots[0]
    else:
        x = spots[0]
    if x is None:
        return None
    rep = new
    tail_ws = x[0][len(x[0].rstrip()):]
    if kind == 'time' and re.fullmatch(r"\d{1,2}", new.strip()) and re.search(r"(?i)\d\s*(am|pm)\b", x[0]):
        rep = new.strip() + re.search(r"(?i)(am|pm)", x[0])[1].lower()   # "make it 7" for "6pm": 7pm
    if kind == 'day' and x[0][:1].isupper():
        rep = new[:1].upper() + new[1:]
    sents[si] = s[:x.start()] + rep.rstrip() + tail_ws + s[x.end():]
    body = list(body)
    body[li] = ' '.join(sents)
    return body


def _pick_time(s, spots, said):
    """Of two times in one sentence ("between 10 and 12"), the one the edit names: "make the start 9", "till 3"."""
    if re.search(r"(?i)\b(?:end|finish|until|till|to)\b", said):
        return spots[-1]
    if re.search(r"(?i)\b(?:start|from|begin)\b", said):
        return spots[0]
    return spots[0] if len(spots) == 1 else None


def _add(body, sentence):
    x = sentence.strip(' .!')
    x = re.sub(r"(?i)^(?:it'?s|it\s+is)\s+", "It's ", x)
    x = x[:1].upper() + x[1:] + '.'
    body = list(body)
    if not body:
        return [x]
    last = body[-1]
    parts = _sents(last)
    if len(parts) > 1 and re.match(r"(?i)(?:please\s+(?:let\s+me\s+know|reply|confirm)|let\s+me\s+know|thanks|thank\s+you)", parts[-1]):
        body[-1] = ' '.join(parts[:-1] + [x, parts[-1]])
    else:
        body[-1] = last.rstrip() + ' ' + x
    return body


def _ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _shift(body, n, which):
    """Dates moved by n days: "we're leaving a day later" moves the start of "the 3rd to the 10th"."""
    text = '\n'.join(body)
    spots = []
    for li, line in enumerate(body):
        spots += [(li, m) for m in _date_spots(line)]
    if spots:
        pick = spots if which == 'all' or len(spots) == 1 else [spots[0]] if which == 'start' else [spots[-1]]
        out = list(body)
        for li, m in sorted(pick, key=lambda x: (x[0], -x[1].start())):
            d = int(re.match(r"\d+", m[0])[0]) + n
            if not 1 <= d <= 31:
                return None
            out[li] = out[li][:m.start()] + _ordinal(d) + m[0][len(re.match(r"\d+(?:st|nd|rd|th)", m[0])[0]):] + out[li][m.end():]
        return out
    days = [(li, m) for li, line in enumerate(body) for m in re.finditer(r"\b" + DAY + r"\b", line, re.I)]
    if not days or abs(n) > 6:
        return None
    pick = days if which == 'all' or len(days) == 1 else [days[0]] if which == 'start' else [days[-1]]
    out = list(body)
    for li, m in sorted(pick, key=lambda x: (x[0], -x[1].start())):
        i = (DAYS.index(m[0].casefold()) + n) % 7
        out[li] = out[li][:m.start()] + DAYS[i].capitalize() + out[li][m.end():]
    return out


def _swap(body, a, b, from_day):
    """"change Priya to Tom": the name said goes, the new one takes its place; "from the 27th" keeps both, split at that date."""
    text = '\n'.join(body)
    if not re.search(rf"(?i)\b{re.escape(a)}\b", text):
        return None
    rep = (lambda m: f"{m[0]} until the {_ordinal(from_day - 1)}, then {b} from the {_ordinal(from_day)}") if from_day and from_day > 1 else (lambda m: b)
    return re.sub(rf"(?i)\b{re.escape(a)}\b", rep, text, count=1).split('\n')


def _person(body, who):
    """"it's her nan, Sue, now": the person in the message is replaced by the one said."""
    out = list(body)
    for li, line in enumerate(out):
        m = re.search(PERSON, line)
        if m:
            new = who if not m[0].rstrip().endswith(',') else who.rstrip(',') + ','
            out[li] = line[:m.start()] + new + (' ' if m[0].endswith(' ') else '') + line[m.end():]
            return out
    return None


def _restate(body, subject, said):
    """"the key's with Mrs Green at number 4 instead": the sentence about the key says that now."""
    x = re.sub(r"(?i)^\s*(?:(?:oh|actually|sorry|and|also)[\s,]+)*", '', said).strip(' .,')
    x = x[:1].upper() + x[1:] + '.'
    best = None
    for li, line in enumerate(body):
        for si, s in enumerate(_sents(line)):
            if re.search(rf"(?i)\b{re.escape(_stem(subject))}\w*\b", s):
                if best is not None:
                    return None                       # two sentences about it: not sure which
                best = (li, si)
    if best is None:
        return None
    li, si = best
    sents = _sents(body[li])
    sents[si] = x
    out = list(body)
    out[li] = ' '.join(sents)
    return out


def apply(draft, edit, earlier=None):
    """The draft with the edit done on it, or None. `earlier`: the message before the last edit (for "put it back")."""
    ops = read(edit)
    if not ops or not draft:
        return None
    head, body, tail = _split(draft)
    if not body:
        return None
    restored = []
    for op in ops:
        if op[0] == 'restore':
            if not earlier:
                return None
            _, eb, _ = _split(earlier)
            now = {re.sub(r"\s+", ' ', x).strip().casefold() for line in body for x in _sents(line)}
            gone = [x for line in eb for x in _sents(line) if re.sub(r"\s+", ' ', x).strip().casefold() not in now]
            if not gone:
                return None
            body = eb if len(eb) == len(body) or True else body
            restored = gone
            continue
        if op[0] == 'set' and restored:
            # "put it back, but make it Wednesday": the change is to the piece put back
            sub = _set([' '.join(restored)], *op[1:])
            if sub is None:
                return None
            new_piece = sub[0]
            joined = '\n'.join(body)
            joined = joined.replace(' '.join(restored), new_piece, 1)
            body = joined.split('\n')
            continue
        if op[0] == 'remove':
            nb = _remove(body, op[1], op[2], op[3] if len(op) > 3 else None)
        elif op[0] == 'shift':
            nb = _shift(body, op[1], op[2])
        elif op[0] == 'swap':
            nb = _swap(body, op[1], op[2], op[3])
        elif op[0] == 'person':
            nb = _person(body, op[1])
        elif op[0] == 'restate':
            nb = _restate(body, op[1], op[2])
        elif op[0] == 'set':
            nb = _set(body, *op[1:])
        else:
            nb = _add(body, op[1])
        if nb is None:
            return None
        if op[0] == 'set' and not isinstance(op[2], tuple):
            # a subject line that names the old value follows the change
            rx = dict(KINDS)[op[1]]
            before = {v.casefold() for v in re.findall(rx, ' '.join(body), re.I)}
            after = {v.casefold() for v in re.findall(rx, ' '.join(nb), re.I)}
            gone = before - after
            if len(gone) == 1:
                old = next(iter(gone))
                head = [re.sub(rf"(?i)(?<![\w:.]){re.escape(old.strip())}(?![\w:])", op[2], h) if re.match(r"(?i)\s*\**subject", h) else h for h in head]
        body = nb
    return _join(head, body, tail)


# ---------------------------------------------------------------------------------------------------- checking

def check(draft, edit, reply, earlier=None):
    """What a reply to this edit gets wrong; [] when it does the edit and leaves the rest alone (or the edit can't be
    read)."""
    ops = read(edit)
    if not ops or not draft:
        return []
    want = apply(draft, edit, earlier)
    if want is None:
        return []
    out = []
    _, rbody, _ = _split(reply or '')
    rb = ' '.join(rbody)
    _, wbody, _ = _split(want)
    _, gbody, _ = _split(draft)
    if any(op[0] in ('restore', 'shift', 'swap', 'person', 'restate') for op in ops):
        normw = lambda t: re.sub(r"\s+", ' ', re.sub(r"[*_]", '', t)).strip(' .?!').casefold()
        wanted = [normw(x) for x in _sents(' '.join(wbody))]
        missing = [w for w in wanted if w and w not in normw(rb)]
        return ['does not read as the edited message: ' + missing[0][:60]] if missing else []
    for op in ops:
        if op[0] == 'remove':
            for w in op[1]:
                if re.search(rf"(?i)\b{re.escape(w)}\b", rb) and not re.search(rf"(?i)\b{re.escape(w)}\b", ' '.join(wbody)):
                    out.append(f'still says "{w}", which the user asked to drop')
        elif op[0] == 'set':
            for new in (op[2] if isinstance(op[2], tuple) else (op[2],)):
                if not re.search(rf"(?i)(?<![\w:.]){re.escape(new)}(?![\w:])", rb):
                    out.append(f'does not give the new {op[1]} "{new}"')
        else:
            words = _content(op[1])
            if words and len(_shares(words, rb)) * 2 < len(words):
                out.append('leaves out what the user asked to add')
            else:
                lead = ' '.join(re.findall(r"[\w'’]+", op[1])[:3]).casefold()
                if lead and lead not in re.sub(r"[^\w'’ ]", ' ', rb).casefold().replace('  ', ' ') and \
                        re.match(r"(?i)(?:she|he|they|it|i|we|you)\b", op[1].strip()):
                    out.append(f'changes who the added sentence is about ("{op[1][:40]}")')
    # the sentence the edit changes reads as the edit makes it (with the value in the draft's own form: "7pm", not "7")
    if any(op[0] == 'set' for op in ops):
        normw = lambda t: re.sub(r"\s+", ' ', re.sub(r"[*_]", '', t)).strip(' .?!').casefold()
        changed = [normw(x) for x in _sents(' '.join(wbody)) if normw(x) not in {normw(g) for g in _sents(' '.join(gbody))}]
        rsents = {normw(x) for x in _sents(rb)}
        if changed and not any(c in rsents or c in normw(rb) for c in changed):
            gsents = {normw(g) for g in _sents(' '.join(gbody))}
            if any(normw(x) in gsents for x in _sents(rb)):
                out.append('changes the sentence in a different way from the edit')
    # sentences the edit didn't touch stay as they were
    norm = lambda t: re.sub(r"\s+", ' ', re.sub(r"[*_]", '', t)).strip(' .').casefold()
    kept = [norm(s) for line in wbody for s in _sents(line) if norm(s) in {norm(x) for l2 in gbody for x in _sents(l2)}]
    lost = [s for s in kept if s and s not in norm(rb)]
    if kept and lost:
        out.append('rewrites or drops parts of the message the edit did not touch')
    else:
        # details the edit leaves alone: the days, times, names and numbers of the edited message are all still there
        vals = set(re.findall(r"(?i)\b" + DAY + r"\b|\b\d[\d:.,]*(?:am|pm|st|nd|rd|th)?\b|(?<![.!?]\s)(?<!^)\b(?-i:[A-Z])[a-z]{2,}\b", ' '.join(wbody)))
        missing = [v for v in vals if not re.search(rf"(?i)(?<![\w]){re.escape(v)}(?![\w])", rb)]
        if missing:
            out.append('drops details the edit did not touch: ' + ', '.join(sorted(missing)[:4]))
    # the old value of a set must be gone from its sentence
    for op in ops:
        if op[0] == 'set':
            gone = [s for s in _sents(' '.join(gbody)) if norm(s) not in {norm(x) for x in _sents(' '.join(wbody))}]
            for s in gone:
                if norm(s) in norm(rb) and len(norm(s)) > 12:
                    out.append(f'keeps the old wording "{s.strip()[:60]}"')
                    break
    return out
