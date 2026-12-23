"""A choice between listed options settled by what the user says they want from it.

"Two gym memberships: FlexFit is $25 a month with no classes, CoreClub is $40 a month with classes" ... "I mostly
want yoga classes": the options are read with the text that describes each one, the later turn is read as a wish
("I want / need / prefer X", "I learn better with X", "I hate X"), and the option whose own description has X (and
not "no X") is the answer. Options named only by description ("the evening course for $300 or the online one for
$120") are read too. Where the words don't meet, one general axis is known: being there in person against doing it
online or remotely. A budget the user gave still rules options out first. None whenever this does not settle it.
"""
import re

MONEY = r"[$£€]\s?\d[\d,]*(?:\.\d+)?"
STOP = set("""i me my we our you the a an and or but with for of to in on at by is are was be it its it's that this
those these one ones just really mostly mainly much more most very so also do does did have has had want need prefer
like love hate care about better worse would rather main thing things matters matter important lot lots""".split())

IN_PERSON = r"\b(?:in\s+(?:the\s+)?(?:room|person|class(?:room)?)|face[- ]to[- ]face|teacher\s+(?:there|present|in\s+the\s+room)|" \
            r"real\s+people|classroom|on[- ]site|in[- ]person|evening\s+class|night\s+class|meet\s+people)\b"
# heavy use ("we stream a lot of films", "I call abroad every day") wants room: no cap against a cap
HEAVY = r"(?i)\b(?:i|we)\s+(?:\w+\s+){0,4}?(?:a\s+lot|loads|lots|heavily|constantly|all\s+the\s+time|every\s+day|daily|non-?stop)\b"
ROOM = r"\b(?:unlimited|no\s+(?:cap|limit|data\s+cap|fair\s+use)|uncapped|as\s+much\s+as)\b"
CAPPED = r"\b(?:cap(?:ped)?|limit(?:ed)?|allowance|up\s+to|max(?:imum)?|\d+\s*(?:gb|mb|minutes|mins|texts|hours|calls))\b"
REMOTE = r"\b(?:online|remote(?:ly)?|virtual(?:ly)?|from\s+home|at\s+home|app|zoom|self[- ]paced|on\s+my\s+own\s+time)\b"


def _money(s):
    return float(re.sub(r"[^\d.]", '', s))


def _words(text):
    out = []
    for w in re.findall(r"[a-z]+", text.casefold()):
        if len(w) < 3 or w in STOP:
            continue
        out.append(re.sub(r"(?:es|s)$", '', w) if len(w) > 4 else w)
    return out


def options(text):
    """[(name, price or None, description)] for two or more options in one turn, or []."""
    t = re.sub(r"(?i)^\s*(?:two|three|2|3)\s+[\w' -]+?:\s*", '', text.strip())
    # named options, each with its own clause: "FlexFit is $25 a month with no classes, CoreClub is $40 ..."
    named = list(re.finditer(r"(?:^|[,;.]\s*|\band\s+|\bor\s+)(?:the\s+)?(?P<name>(?-i:[A-Z][\w'&-]*(?:\s+[A-Z][\w'&-]*)?))\s+"
                             r"(?:is|costs|has|comes|at|for|offers|gives|pays|includes|charges|seats|gets|runs|lasts)\b", t))
    if len(named) >= 2:
        found = []
        for i, m in enumerate(named):
            end = named[i + 1].start() if i + 1 < len(named) else len(t)
            body = t[m.end():end]
            price = re.search(MONEY, body)
            found.append((m['name'], _money(price[0]) if price else None, body))
        return found
    # described options: "the evening Spanish course for $300 or the online one for $120"
    m = re.search(rf"(?i)\b(?:the|a|an)\s+(?P<a>[\w' -]{{2,40}}?)\s+(?:for|at|costing|which costs)\s+(?P<pa>{MONEY})[^?.,]*?\s+"
                  rf"(?:or|vs\.?|versus)\s+(?:the|a|an)\s+(?P<b>[\w' -]{{2,40}}?)\s+(?:for|at|costing|which costs)\s+(?P<pb>{MONEY})", t)
    if m:
        b = m['b']
        if re.fullmatch(r"(?i)(?:\w+\s+)?one", b):         # "the online one": the noun is the first option's
            noun = m['a'].split()[-1]
            b = re.sub(r"(?i)\bone$", noun, b)
        return [('the ' + m['a'], _money(m['pa']), m['a']), ('the ' + b, _money(m['pb']), b)]
    return []


def wish(text):
    """What the user wants from the choice, as words, or None when the turn is not such a statement."""
    t = text.strip()
    if t.endswith('?') or len(t.split()) > 25:
        return None
    m = re.search(r"(?i)\b(?:i|we)\s+(?:mostly\s+|mainly\s+|really\s+|definitely\s+|just\s+|only\s+)?(?:want|need|prefer|like|love|care\s+about|"
                  r"value|am\s+after|'m\s+after|go\s+for)\s+(?P<x>.+)$|\b(?:i|we)\s+(?:learn|work|do|train|study|focus)\s+(?:much\s+)?"
                  r"better\s+(?P<y>.+)$|\b(?P<z>.+?)\s+(?:is|are)\s+(?:what\s+(?:i|we)\s+(?:want|need)|the\s+main\s+thing|what\s+matters)\b", t)
    if not m:
        return t.strip(' .!') if re.search(HEAVY, t) else None
    x = (m['x'] or m['y'] or m['z']).strip(' .!')
    if re.match(r"(?i)(?:to\s+)?(?:know|ask|check|think|decide|help|it|that|this|both|either)\b", x):
        return None
    return x


def said(text):
    """The wish in the user's own words, turned to "you": "I learn better with a teacher" -> "you learn better with a teacher"."""
    t = text.strip().rstrip('.!')
    m = re.search(r"(?i)\b(?:i|we)\s+(.+)$", t)
    if not m:
        return t
    rest = re.sub(r"(?i)^(?:'m|am)\b", 'are', m[1])
    return 'you ' + re.sub(r"(?i)\b(?:my|our)\b", 'your', rest)


def _has(desc, words, phrase):
    """+1 when the option's own description says it has the thing, -1 when it says it doesn't, 0 when silent."""
    d = desc.casefold()
    score = 0
    for w in words:
        for m in re.finditer(rf"\b{re.escape(w)}\w*", d):
            before = d[max(0, m.start() - 20):m.start()]
            score += -1 if re.search(r"\b(?:no|without|not|lacks?|none)\b[^,;]*$", before) else 1
    if score:
        return 1 if score > 0 else -1
    if re.search(HEAVY, phrase) and (re.search(ROOM, d) or re.search(CAPPED, d)):
        return 1 if re.search(ROOM, d) else -1    # a lot of use: the one without a cap
    if re.search(IN_PERSON, phrase, re.I):            # being there in person against doing it online
        if re.search(REMOTE, d):
            return -1
        if re.search(IN_PERSON, d) or re.search(r"(?i)\b(?:evening|night|weekend|day)\s+(?:\w+\s+)?(?:course|class)", d):
            return 1
    if re.search(REMOTE, phrase, re.I):
        return 1 if re.search(REMOTE, d) else -1 if re.search(IN_PERSON, d) else 0
    return 0


def reply(messages):
    users = [m.get('content', '') for m in messages if m.get('role') == 'user']
    if len(users) < 2:
        return None
    opts, at = [], -1
    for i, u in enumerate(users[:-1]):
        o = options(u)
        if len(o) >= 2:
            opts, at = o, i
    if not opts:
        return None
    wanted = None
    budget = None
    for u in users[at + 1:]:
        b = re.search(rf"(?i)\bbudget\s+(?:is|of)\s+(?:about\s+|around\s+)?({MONEY})|\b(?:can|could)\s+(?:only\s+)?(?:spend|afford)\s+(?:up\s+to\s+)?({MONEY})", u)
        if b:
            budget = _money(b[1] or b[2])
        w = wish(u)
        if w:
            wanted = w
    if not wanted or not wish(users[-1]):
        return None
    told = said(next(u for u in reversed(users) if wish(u)))
    words = _words(wanted)
    marks = {name: _has(desc, words, wanted) for name, _, desc in opts}
    fits = [(n, p, d) for n, p, d in opts if budget is None or p is None or p <= budget]
    if not fits:
        return None
    best = [o for o in fits if marks[o[0]] == max(marks[n] for n, _, _ in fits)]
    if len(best) != 1 or marks[best[0][0]] <= 0 and not any(marks[n] < 0 for n, _, _ in fits):
        return None
    name, price, _ = best[0]
    others = [o for o in opts if o[0] != name]
    cost = lambda p: '' if p is None else f" (${p:,.0f})" if p == int(p) else f" (${p:,.2f})"
    lacks = [n for n, _, _ in others if marks[n] < 0 or marks[n] == 0]
    desc = dict((n, d) for n, _, d in opts)
    if re.search(HEAVY, wanted):
        # say what each one has, in its own words: "unlimited data" against "a 100GB cap"
        feat = lambda d: (re.search(rf"(?i)(?:with\s+|has\s+|and\s+)?((?:an?\s+)?[\w-]*\s*(?:{ROOM[2:-2]}|{CAPPED[2:-2]})[^,;.]*)", d) or [None, ''])[1].strip()
        mine = feat(desc[name])
        why = f"{told}, so the limit matters: {name} has {mine}" if mine else f"{told}, and {name} gives you that"
        theirs = [f"{n} has {feat(desc[n])}" for n in lacks if feat(desc[n])]
        why += ('; ' + '; '.join(theirs)) if theirs else (f"; {' and '.join(lacks)} {'does' if len(lacks) == 1 else 'do'} not" if lacks else '')
    else:
        why = f"{told}, and {name} gives you that"
        if lacks:
            why += f"; {' and '.join(lacks)} {'does' if len(lacks) == 1 else 'do'} not"
    extra = ''
    pay = re.search(r"(?i)\bpays?\b|\bsalary\b|\bwage\b", ' '.join(users[at:at + 1]))
    if pay and price is not None and all(p is not None and p > price for _, p, _ in others):
        diff = max(p for _, p, _ in others) - price
        extra = f" It pays {cost(diff).strip(' ()')} less, which is the price of getting what you said matters."
    elif not pay and price is not None and all(p is not None and p < price for _, p, _ in others):
        diff = price - min(p for _, p, _ in others)
        extra = f" It costs {cost(diff).strip(' ()')} more, which is the price of getting what you said matters."
    out = []
    ruled = [n for n, p, _ in opts if budget is not None and p is not None and p > budget]
    if ruled:
        out.append(f"{' and '.join(ruled)} {'is' if len(ruled) == 1 else 'are'} over your ${budget:,.0f} budget.")
    out.append(f"I'd choose {name}{cost(price)}: {why}.{extra}")
    out[-1] = out[-1][0].upper() + out[-1][1:]
    return dict(route='chat/record-decision', response=' '.join(out), sources=[])
