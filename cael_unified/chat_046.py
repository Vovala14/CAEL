"""Four exact chat readers (0.4.6). Non-neural; each stays silent unless the whole message fits its shape.

- restate: the same fact told twice with different values ("Alice has 3 apples. Alice has 5 apples.") is surfaced,
  not added up; "now" / "actually" / "moved" marks the later value as an update.
- estimate: ranges ("between 20 and 30 guests", "2 to 3 slices each") give a low-high answer and the worst case to
  plan for; a distance with a travel mode uses a typical speed range and says which speed the middle figure assumes.
- timeline: moves with clock times ("Ben went to the garden at 10. At 11 Anna went to the garden.") answer
  "who was in the garden at 10:30?" / "where was Anna at 10?" from the state at that time.
- why: "A, so B." / "B because A." / "A caused B." chains answer "Why did B?" / "What caused B?" by walking the chain
  back to its first cause.
"""
import re

NUM_WORDS = {'zero': 0, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8,
             'nine': 9, 'ten': 10, 'eleven': 11, 'twelve': 12, 'twenty': 20, 'thirty': 30, 'fifty': 50, 'hundred': 100}
NUM = r'(\d+(?:\.\d+)?|' + '|'.join(NUM_WORDS) + r')'


def _num(s):
    s = s.lower()
    return float(NUM_WORDS[s]) if s in NUM_WORDS else float(s)


def _fmt(x):
    return str(int(x)) if abs(x - round(x)) < 1e-9 else ('%.1f' % x).rstrip('0').rstrip('.')


def _sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.!?])\s+', text.strip()) if s.strip()]


def _user_text(messages):
    return [m['content'] for m in messages if isinstance(m, dict) and m.get('role') == 'user']


def _out(text, route, steps):
    return dict(response=text, route=route, helper_reasoning={'steps': steps})


# ---------------------------------------------------------------- restate
UPDATE = re.compile(r"(?i)\b(?:now|actually|anymore|any more|these days|moved|changed|correction|instead|sorry)\b")
HAS = re.compile(r"(?i)^(?P<s>[A-Z][a-z]+|my [a-z]+|I) (?:has|have) " + NUM + r" (?P<n>[a-z]+?)s?(?: now)?[.!]?$")
AGE = re.compile(r"(?i)^(?P<s>[A-Z][a-z]+|my [a-z]+|I)(?: is|'s| am|'m) " + NUM + r"(?: years old| years| now)*[.!]?$")
LIVE = re.compile(r"(?i)^(?:(?:actually|but|now),? )?(?P<s>I|[A-Z][a-z]+|my [a-z]+) (?:live|lives) in (?P<p>[A-Z][\w' -]*?)(?: now)?[.!]?$")
Q_HAS = re.compile(r"(?i)^how many (?P<n>[a-z]+?)s? (?:does|do) (?P<s>[A-Z][a-z]+|my [a-z]+|I) have(?: now)?\?$")
Q_AGE = re.compile(r"(?i)^how old (?:is|am) (?P<s>[A-Z][a-z]+|my [a-z]+|I)(?: now)?\?$")
Q_LIVE = re.compile(r"(?i)^where (?:do|does) (?P<s>I|[A-Z][a-z]+|my [a-z]+) live(?: now)?\?$")


def _key(s):
    s = s.strip()
    return 'i' if s.lower() == 'i' else s.lower()


def restate(text, messages):
    turns = _user_text(messages) or [text]
    sents = [(i, s) for i, t in enumerate(turns) for s in _sentences(t)]
    if not sents:
        return None
    q = sents[-1][1]
    for qpat, spat, kind in ((Q_HAS, HAS, 'count'), (Q_AGE, AGE, 'age'), (Q_LIVE, LIVE, 'place')):
        mq = qpat.match(q)
        if not mq:
            continue
        subj = _key(mq.group('s'))
        noun = mq.groupdict().get('n')
        facts = []
        for _, s in sents[:-1]:
            m = spat.match(s)
            if m and _key(m.group('s')) == subj and (noun is None or m.group('n').lower().rstrip('s') == noun.lower().rstrip('s')):
                facts.append((m.group(2) if kind != 'place' else m.group('p'), bool(UPDATE.search(s)), s))
            elif re.search(r'(?i)\b' + re.escape(mq.group('s')) + r'\b', s):
                return None              # another sentence about the same subject (a change, a gift...): not a plain restatement
        values = []
        for v, _, _ in facts:
            v = _fmt(_num(v)) if kind != 'place' else v.strip()
            if v not in values:
                values.append(v)
        if len(values) < 2:
            return None
        who = {'i': 'you'}.get(subj, mq.group('s') if not mq.group('s').lower().startswith('my ') else 'your ' + mq.group('s')[3:])
        unit = (' ' + noun.rstrip('s') + 's') if kind == 'count' else {'age': ' years old', 'place': ''}[kind]
        latest = values[-1]
        told = ' and then '.join(v + unit for v in values)
        if facts[-1][1]:
            head = {'place': '**%s**' % latest}.get(kind, '**%s%s**' % (latest, unit))
            text_ = '%s. You first said %s, then updated it to %s, so I\'m going with the newer value.' % (
                head, values[0], latest)
            return _out(text_, 'chat/restate-update', ['Earlier: %s' % facts[0][2], 'Update: %s' % facts[-1][2]])
        text_ = ('Those two statements disagree: you told me %s%s. They can\'t both be true. If the later one is a '
                 'correction, the answer is **%s%s**; tell me which one is right.') % (told, '', latest, unit)
        return _out(text_, 'chat/restate-conflict', ['Stated: ' + f[2] for f in facts] + ['The values differ, so they are not added.'])
    return None


# ---------------------------------------------------------------- estimate
RANGE = re.compile(r"(?i)\b(?:between\s+" + NUM + r"\s+and\s+" + NUM + r"|" + NUM + r"\s*(?:to|-|–)\s*" + NUM + r")\s+(?P<u>[a-z]+)")
SPEED = {'walk': (4, 6, 5, 'km/h'), 'hike': (3, 5, 4, 'km/h'), 'run': (8, 12, 10, 'km/h'), 'jog': (7, 10, 8, 'km/h'),
         'cycle': (15, 25, 20, 'km/h'), 'bike': (15, 25, 20, 'km/h'), 'ride': (15, 25, 20, 'km/h'),
         'swim': (2, 4, 3, 'km/h')}
DIST = re.compile(r"(?i)\b(?:how long|how much time)\b.*?\b(?P<v>walk|hike|run|jog|cycle|bike|ride|swim)\w*\b.*?" + NUM + r"\s*(?P<u>km|kilometres|kilometers|miles?|mi)\b")
DIST2 = re.compile(r"(?i)\b(?:how long|how much time)\b.*?" + NUM + r"\s*(?P<u>km|kilometres|kilometers|miles?|mi)\b.*?\b(?P<v>walk|hike|run|jog|cycle|bike|ride|swim)")


def _hours(h):
    m = int(round(h * 60))
    hh, mm = divmod(m, 60)
    if hh and mm:
        return '%d h %02d min' % (hh, mm)
    return ('%d hour%s' % (hh, '' if hh == 1 else 's')) if hh else '%d min' % mm


def estimate(text, messages):
    t = text.strip()
    if not re.search(r'(?i)\b(?:how many|how much|how long)\b', t):
        return None
    m = DIST.search(t) or DIST2.search(t)
    if m and not RANGE.search(t):
        d = _num(m.group(2) if m.re is DIST else m.group(1))
        miles = m.group('u').lower().startswith('mi')
        km = d * 1.609344 if miles else d
        lo, hi, mid, _ = SPEED[m.group('v').lower()]
        verb = m.group('v').lower()
        text_ = ('About **%s** at a typical %s pace of %d km/h; anywhere from %s (at %d km/h) to %s (at %d km/h), '
                 'not counting breaks.') % (_hours(km / mid), verb + 'ing' if not verb.endswith('e') else verb[:-1] + 'ing',
                                            mid, _hours(km / hi), hi, _hours(km / lo), lo)
        steps = (['%s miles = %.1f km' % (_fmt(d), km)] if miles else []) + [
            'Typical speed %d-%d km/h, middle %d km/h.' % (lo, hi, mid), '%.1f km / %d km/h = %s' % (km, mid, _hours(km / mid))]
        return _out(text_, 'chat/estimate-travel', steps)
    ranges = []
    for r in RANGE.finditer(t):
        a = r.group(1) or r.group(3)
        b = r.group(2) or r.group(4)
        lo, hi = sorted((_num(a), _num(b)))
        ranges.append((lo, hi, r.group('u')))
    if len(ranges) != 2 or not re.search(r'(?i)\b(?:each|per|every|apiece)\b', t):
        return None
    mq = re.search(r'(?i)how many (?P<u>[a-z]+)', t)
    if not mq:
        return None
    want = mq.group('u').lower().rstrip('s')
    if ranges[1][2].lower().rstrip('s') != want:
        return None
    (a0, a1, ua), (b0, b1, ub) = ranges
    lo, hi = a0 * b0, a1 * b1
    text_ = ('Between **%s and %s %s**. Plan for %s to be safe (%s %s × %s %s each); the middle guess is %s.' % (
        _fmt(lo), _fmt(hi), ub, _fmt(hi), _fmt(a1), ua, _fmt(b1), ub, _fmt(-(-((a0 + a1) / 2) * ((b0 + b1) / 2) // 1))))
    steps = ['Fewest: %s × %s = %s' % (_fmt(a0), _fmt(b0), _fmt(lo)), 'Most: %s × %s = %s' % (_fmt(a1), _fmt(b1), _fmt(hi))]
    return _out(text_, 'chat/estimate-range', steps)


# ---------------------------------------------------------------- timeline
TIME = r"(?P<t>\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)?|noon|midnight)"
MOVE = re.compile(r"(?i)^(?:at " + TIME.replace('?P<t>', '?P<t1>') + r",? )?(?P<who>[A-Z][a-z]+) (?P<verb>went|moved|walked|ran|came|got|arrived|headed|travelled|traveled|returned|left)"
                  r"(?: back)?(?: (?:to|into|in|at) (?:the )?(?P<place>[a-z]+(?: [a-z]+)?))?(?: (?:the )?(?P<from>[a-z]+))?(?: at " + TIME.replace('?P<t>', '?P<t2>') + r")?[.!]?$")
Q_WHO = re.compile(r"(?i)^who (?:was|is|were) (?:in|at) the (?P<place>[a-z]+(?: [a-z]+)?) at " + TIME + r"\?$")
Q_WHERE = re.compile(r"(?i)^where (?:was|is) (?P<who>[A-Z][a-z]+) at " + TIME + r"\?$")


def _clock(s):
    s = s.lower().replace('.', '').strip()
    if s == 'noon':
        return 720
    if s == 'midnight':
        return 0
    m = re.match(r'(\d{1,2})(?::(\d{2}))?\s*(am|pm)?$', s)
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ap == 'pm' and h < 12:
        h += 12
    if ap == 'am' and h == 12:
        h = 0
    return h * 60 + mi


def _say(mins):
    return '%d:%02d' % divmod(mins, 60) if mins % 60 else str(mins // 60)


def timeline(text, messages):
    sents = _sentences(text)
    if len(sents) < 2:
        return None
    q = sents[-1]
    mw, mh = Q_WHO.match(q), Q_WHERE.match(q)
    if not (mw or mh):
        return None
    events = []
    for s in sents[:-1]:
        m = MOVE.match(s)
        if not m or not (m.group('t1') or m.group('t2')):
            return None
        place = m.group('place')
        if m.group('verb').lower() == 'left':
            place, left = None, (m.group('from') or m.group('place'))
        else:
            left = None
            if not place:
                return None
        events.append((_clock(m.group('t1') or m.group('t2')), m.group('who'), place, left))
    at = _clock((mw or mh).group('t'))
    events.sort(key=lambda e: e[0])
    where, since = {}, {}
    for when, who, place, left in events:
        if when <= at:
            where[who], since[who] = place, when
    if mh:
        who = mh.group('who')
        if who not in {e[1] for e in events}:
            return None
        if who not in where:
            first = min(e[0] for e in events if e[1] == who)
            return _out('I don\'t know where %s was at %s; the first thing you told me about %s is at %s.' % (
                who, _say(at), who, _say(first)), 'chat/timeline-unknown', [])
        if where[who] is None:
            return _out('%s had left by %s (at %s), and you didn\'t say where %s went.' % (who, _say(at), _say(since[who]), who),
                        'chat/timeline', ['%s left at %s.' % (who, _say(since[who]))])
        return _out('**In the %s**: %s went there at %s.' % (where[who], who, _say(since[who])), 'chat/timeline',
                    ['%s at %s: %s' % (w, _say(t0), p or 'left') for t0, w, p, _ in events if t0 <= at])
    place = mw.group('place').lower()
    inside = [w for w, p in where.items() if p and p.lower() == place]
    later = sorted({w for t0, w, p, _ in events if t0 > at and p and p.lower() == place} - set(inside))
    note = (' %s only got there later.' % ' and '.join(later)) if later else ''
    steps = ['%s at %s: %s' % (w, _say(t0), p or 'left') for t0, w, p, _ in events]
    if not inside:
        return _out('Nobody I know of was in the %s at %s.%s' % (place, _say(at), note), 'chat/timeline', steps)
    names = ' and '.join(inside)
    why = '; '.join('%s went there at %s' % (w, _say(since[w])) for w in inside)
    return _out('**%s** (%s).%s' % (names, why, note), 'chat/timeline', steps)


# ---------------------------------------------------------------- why
STOP = {'the', 'a', 'an', 'it', 'he', 'she', 'they', 'his', 'her', 'its', 'their', 'was', 'were', 'is', 'are', 'did',
        'do', 'does', 'had', 'has', 'have', 'be', 'been', 'that', 'this', 'to', 'of', 'and', 'then', 'got', 'get'}


def _stem(w):
    w = w.lower()
    for suf in ('ied', 'ing', 'ed', 'es', 's'):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            w = w[:-len(suf)] + ('y' if suf == 'ied' else '')
            break
    if len(w) > 3 and w[-1] == w[-2] and w[-1] not in 'lsz':
        w = w[:-1]
    return w


def _words(clause):
    return {_stem(w) for w in re.findall(r"[a-zA-Z']+", clause) if w.lower() not in STOP}


LINKS = [(re.compile(r"(?i)^(?P<a>.+?),? so (?P<b>.+)$"), 'ab'), (re.compile(r"(?i)^(?P<b>.+?),? because (?:of )?(?P<a>.+)$"), 'ab'),
         (re.compile(r"(?i)^because (?:of )?(?P<a>.+?), (?P<b>.+)$"), 'ab'),
         (re.compile(r"(?i)^(?P<a>.+?) (?:caused|led to|made|resulted in) (?P<b>.+)$"), 'ab'),
         (re.compile(r"(?i)^(?P<a>.+?),? which (?:caused|made|led to) (?P<b>.+)$"), 'ab')]
Q_WHY = re.compile(r"(?i)^(?:why (?:did|was|were|is|does|do|has|had) (?P<x>.+)|what (?:caused|made|led to) (?P<y>.+))\?$")


def why(text, messages):
    sents = _sentences(text)
    if len(sents) < 2:
        return None
    mq = Q_WHY.match(sents[-1])
    if not mq:
        return None
    edges = []
    for s in sents[:-1]:
        s = s.rstrip('.!')
        for pat, _ in LINKS:
            m = pat.match(s)
            if m:
                edges.append((m.group('a').strip(), m.group('b').strip()))
                break
        else:
            return None
    nodes = []          # (word set, text)

    def node(c):
        w = _words(c)
        for i, (ws, _) in enumerate(nodes):
            if ws == w or (len(ws & w) >= max(1, min(len(ws), len(w)) - 0) and (ws <= w or w <= ws)):
                return i
        nodes.append((w, c))
        return len(nodes) - 1
    cause = {}
    for a, b in edges:
        ia, ib = node(a), node(b)
        cause.setdefault(ib, ia)
    target = _words(mq.group('x') or mq.group('y'))
    best = max(range(len(nodes)), key=lambda i: (len(nodes[i][0] & target), -len(nodes[i][0] ^ target)))
    if len(nodes[best][0] & target) < max(1, len(target) - 1) or best not in cause:
        return None
    chain, seen, i = [], {best}, best
    while i in cause and cause[i] not in seen:
        i = cause[i]
        seen.add(i)
        chain.append(nodes[i][1])
    lead = chain[0]
    if len(chain) == 1:
        text_ = 'Because %s.' % _lc(lead)
    else:
        text_ = 'Because %s; and that happened because %s.' % (_lc(chain[0]), '; which happened because '.join(_lc(c) for c in chain[1:]))
        if len(chain) > 2:
            text_ += ' The first cause in the chain is that %s.' % _lc(chain[-1])
    steps = ['%s -> %s' % (nodes[cause[k]][1], nodes[k][1]) for k in cause]
    return _out(text_, 'chat/why-chain', steps)


def _lc(c):
    c = c.strip().rstrip('.!')
    first = c.split()[0] if c.split() else ''
    return c[0].lower() + c[1:] if first.lower() in STOP or first.lower() in ('there', 'we', 'i') and first != 'I' else c


def reply(text, messages):
    if not isinstance(text, str) or len(text) > 1500:
        return None
    for f in (timeline, why, estimate):
        a = f(text, messages)
        if a is not None:
            return a
    return restate(text, messages)
