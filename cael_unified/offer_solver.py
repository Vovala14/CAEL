"""Choosing between priced options, solved from one task record (Pass 49, 20 December 2026).

Every user turn of the comparison thread is read again on each turn into one record, so a follow-up changes only the
field it names and everything else said still holds:

    offers      each option: its price and what the price is per, one-off fees (joining, setup, cleaning, exit),
                running extras (a bus pass a month), contract length, what it has and lacks, numbers it is described
                by (128GB, holds 30), a time (leaves at 6am)
    context     the horizon (6 months, 5 days), how often (4 days a week), the head count, the money cap, needs
                (a headphone jack, at least 128GB, wheelchair access), an earliest time the user can make
    changes     a later turn replaces the field it names: a new horizon, cap or head count, a waived fee, a dropped
                extra, a lifted limit ("my friend can drive me now"), a new price

Then every option is costed on one footing (the whole horizon, or a common period), the options that break a hard
need or the cap are ruled out with the reason said, and the cheapest that fits is chosen. The reply names the pick,
the working for each option and why each other option is out, so a recommendation never rests on an unstated
constraint. Questions about the choice ("why not Hall A?", "explain why the others are out") are answered from the
same record. A question is asked only when the missing fact changes which option wins.

Reading is by sentence shape and units; no phrase from any test row is copied.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from fractions import Fraction

CUR = r"[£$€]"
MONEY = r"[£$€]\s?(\d[\d,]*(?:\.\d+)?)"
NUMWORDS = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8,
            'nine': 9, 'ten': 10, 'eleven': 11, 'twelve': 12, 'fifteen': 15, 'eighteen': 18, 'twenty': 20,
            'twenty-four': 24, 'thirty': 30, 'forty': 40, 'fifty': 50, 'hundred': 100}
ORDINALS = {'second': 2, 'third': 3, 'fourth': 4, 'fifth': 5, 'sixth': 6, 'seventh': 7, 'eighth': 8, 'ninth': 9, 'tenth': 10}
NUM = r"(?:\d+(?:\.\d+)?|" + '|'.join(sorted((w for w in NUMWORDS if w not in ('a', 'an')), key=len, reverse=True)) + r")"
DAYS_IN = {'day': Fraction(1), 'night': Fraction(1), 'week': Fraction(7), 'fortnight': Fraction(14),
           'month': Fraction(365, 12), 'year': Fraction(365)}
PERIODS = ('day', 'night', 'week', 'fortnight', 'month', 'year')
PER_YEAR = {'day': Fraction(365), 'night': Fraction(365), 'week': Fraction(52), 'fortnight': Fraction(26), 'month': Fraction(12), 'year': Fraction(1)}
HEAD_UNITS = ('person', 'head', 'each', 'adult', 'guest', 'ticket', 'seat')


def _n(word):
    w = str(word).casefold().replace(',', '')
    if w in NUMWORDS:
        return Fraction(NUMWORDS[w])
    return Fraction(w)


def _money(x):
    if 0 < x < 1 and x * 100 != int(x * 100):
        return f"{float(x):.3f}".rstrip('0')       # a price per wash or per kWh: 22.5p shows as 0.225
    return f"{x:,.2f}".replace('.00', '') if x == int(x) else f"{x:,.2f}"


@dataclass
class Offer:
    name: str
    key: str
    price: Fraction
    per: str = ''                 # '' (the whole thing) | a period | 'person' | 'hour' | 'visit' | ...
    times: tuple = None           # (count, period): "every fortnight" -> (1, 'fortnight')
    fees: list = field(default_factory=list)       # [label, amount, 'once' | 'exit']
    extras: list = field(default_factory=list)     # [label, amount, period]
    contract: Fraction = None     # months
    has: list = field(default_factory=list)
    lacks: list = field(default_factory=list)
    nums: list = field(default_factory=list)       # [(value, unit, qualifier)]
    capacity: int = None
    time: int = None              # minutes after midnight
    time_verb: str = 'is'
    text: str = ''
    included: list = field(default_factory=list)
    days: object = None
    qty: tuple = None             # (n, unit) the job takes: "needs 3 hours"
    until: int = None             # minutes after midnight the option can stay to: "can only stay till 10"
    avail: tuple = None           # (day index, said) the earliest day it can do it: "can't come until next Monday"
    discount: Fraction = Fraction(0)   # percent off: "a 10% discount code"
    pack: tuple = None            # (size, unit): "a 40-wash pack"
    hours: tuple = None           # (opens, closes) minutes after midnight: "open 6am to 10pm", "24 hours", "closes at 9"


@dataclass
class Record:
    offers: list
    turns: list                   # the thread's user turns, oldest first
    horizon: tuple = None         # (Fraction, unit)
    freq: tuple = None            # (count, unit, period): "4 days a week" -> (4, 'day', 'week')
    heads: Fraction = None
    cap: tuple = None             # (amount, per or '')
    needs: list = field(default_factory=list)      # ('feature', words, said) | ('min', value, unit, qualifier, said)
    earliest: tuple = None        # (minutes, said)
    prefs: list = field(default_factory=list)
    cur: str = '£'
    notes: list = field(default_factory=list)      # what changed in the latest turn, said back
    tail: list = field(default_factory=list)
    head_noun: str = 'people'
    overall: bool = False
    unknown_need: bool = False
    days: object = None
    open_by: object = None
    window: tuple = None          # (start, end) minutes: "Saturday 7pm to 11pm"
    by_day: tuple = None          # (day index, said): "the leak needs fixing by Friday"
    usage: tuple = None           # (n, unit, period): "we use about 10 kWh a day"
    need_units: tuple = None      # (n, unit): "if I need 100 washes"
    split: bool = False           # "how much each if we split it"
    free: list = field(default_factory=list)       # [(name, condition)]: "the pub's back room is free but we must buy drinks"


# ------------------------------------------------------------------------------------------------ reading offers

_NAME_FALLBACK = re.compile(r"(?i)(?P<name>\b(?:[a-z]+\s+)?(?:[a-z]+)\s+(?:one|two|three|four|1|2|3|4)|\b(?:option|plan|quote|offer)\s+[a-z0-9]\b|"
                            r"(?:(?<=^)|(?<=[,.;:]\s)|(?<=\band\s)|(?<=\bor\s)|(?<=\bbut\s))(?:the\s+|a\s+|an\s+)?(?!(?:it|that|this|which|there|total|budget|bill|price|cost|petrol|fuel|each|we|i|they|he|she)\b)[a-z]+(?:\s+[a-z]+)?)"
                            r"(?:\s+(?:is|are|costs?|charges?|at|for)\s+|\s*:\s*)" + MONEY)


def _offer_spans(text):
    """[(name, start, end of its clause, price, per)]: each option and the stretch of text that describes it."""
    from . import request_state as RS
    found = []
    try:
        opts = RS._options_in(text)
    except Exception:
        opts = []
    for o in opts:
        if o.amount is None:
            continue
        at = text.find(o.text[:30]) if o.text else -1
        found.append([o.name, at if at >= 0 else 0, o])
    names = {f[0].casefold() for f in found}
    for m in _NAME_FALLBACK.finditer(text):
        nm = m['name'].strip()
        if nm.casefold() not in names and not any(nm.casefold().endswith(x.casefold().split()[-1]) for x in names):
            o = RS.Option(name=nm, text=text[m.start():], amount=_n(m[2]), per='')
            per = re.match(r"(?i)\s*(?:a|an|per|each|/)\s*(day|night|week|fortnight|month|year|hour|visit|session|person|head)\b", text[m.end():])
            o.per = per[1].lower() if per else ''
            found.append([nm, m.start(), o])
    found = [f for f in found if not NOT_OPTION.search(re.sub(r"(?i)^(?:a|an|the)\s+", '', f[0].strip()))]
    # "my budget for a sofa is £800": the thing the budget is for, not an option
    found = [f for f in found if not re.search(r"(?i)\b(?:budget|limit|cap|ceiling|max(?:imum)?|allowance)\b[^.?!,;]{0,25}$", text[max(0, f[1] - 40):f[1]])]
    found.sort(key=lambda f: f[1])
    out = []
    for i, (name, start, o) in enumerate(found):
        nxt = found[i + 1][1] if i + 1 < len(found) else len(text)
        # the clause ends where the next option starts, or where its sentence ends
        stop = re.search(r"[.?!](?:\s|$)", text[start:nxt])
        end = start + stop.start() if stop else nxt
        out.append((name, start, end, o))
    return out


NOT_OPTION = re.compile(r"(?i)\b(?:budget|limit|cap|ceiling|max(?:imum)?|spend(?:ing)?|allowance|afford|aside|total|bill)\b|^(?:both|all|each|either|they|them|it|we|i)$")


def _clean_name(name):
    name = re.sub(r"(?i)^(?:a|an|the)\s+", '', name.strip())
    name = re.sub(r"(?i)\s+(?:seats?|sleeps?|holds?|has|have|is|costs?|charges?|with|at|for)\b.*$", '', name)
    return name


def _features(span, offer):
    s = span
    for m in re.finditer(r"(?i)\b(?:with|has|have|includes?|comes\s+with|offers?)\s+(?:a|an|its\s+own|free|built-?in)?\s*(?P<f>[a-z][a-z -]{2,32}?)(?=\s*(?:[,.;)]|\band\b|\bbut\b|\bfor\b|\bat\b|$))", s):
        f = m['f'].strip()
        if re.match(r"(?i)(?:no|out|nothing|none|up\s+to|only|about|around)\b", f) or re.search(r"\d", f):
            continue
        if re.match(r"(?i)(?:joining|setup|set-up|cleaning|delivery|exit|cancellation)\s+fee", f) or f.casefold() in ('fee', 'charge', 'contract'):
            continue
        offer.has.append(f.casefold())
    for m in re.finditer(r"(?i)\b(?:no|without(?:\s+an?)?|has\s+no|have\s+no|doesn'?t\s+have(?:\s+an?)?|lacks?(?:\s+an?)?|not)\s+(?P<f>[a-z][a-z -]{2,32}?)(?=\s*(?:[,.;)]|\band\b|\bbut\b|$))", s):
        f = m['f'].strip()
        if re.match(r"(?i)(?:joining|setup|set-up|cleaning|delivery|exit|cancellation)\s+(?:fee|charge)|(?:fee|charge|contract|more|longer|extra)\b", f):
            continue
        offer.lacks.append(f.casefold())
    for m in re.finditer(r"(?i)\b(?P<only>only\s+|just\s+)?(?P<v>\d+(?:\.\d+)?)\s*(?P<u>mbps|gbps|mb/s|gb|tb|mb|mp|inch(?:es)?|in|hours?\s+battery|mah|w|kw|mph|mpg|litres?|l|kg|sq\s*m|bedrooms?|seats?|doors?)(?![\w/])(?:\s+(?P<q>ram|storage|memory|battery|screen|boot))?", s):
        u = m['u'].casefold()
        u = {'inches': 'inch', 'in': 'inch', 'litre': 'l', 'litres': 'l', 'bedroom': 'bedrooms', 'seat': 'seats', 'door': 'doors'}.get(u, u)
        offer.nums.append((Fraction(m['v']), u, (m['q'] or '').casefold()))
    cap = re.search(r"(?i)\b(?:holds?|sleeps?|seats?|takes?|fits?|room\s+for|capacity\s+(?:of\s+)?|for\s+up\s+to)\s+(?:up\s+to\s+)?(?P<n>" + NUM + r")\b(?!\s*(?:days?|weeks?|months?|hours?|gb|%))", s)
    if cap:
        offer.capacity = int(_n(cap['n']))
    t = re.search(r"(?i)\b(?:leaves?|departs?|starts?|opens?|closes?|shuts?|runs?|is)\s+(?:at\s+)?(?P<t>\d{1,2}(?::\d{2})?\s*(?:am|pm)|\d{1,2}:\d{2})\b", s)
    if t:
        offer.time = _clock(t['t'])
        verb = re.match(r"(?i)(leaves?|departs?|starts?|opens?|closes?|shuts?|runs?)", t[0])
        offer.time_verb = (verb[1].lower().rstrip('s') + 's') if verb else 'is'
    offer.hours = _open_hours(s, offer)
    c = re.search(r"(?i)\b(?P<n>" + NUM + r")[- ]?(?P<u>months?|years?)[- ](?:long\s+)?(?:contract|deal|term|tie-?in|minimum)", s) or \
        re.search(r"(?i)\b(?:contract|deal|term|tie-?in)\s+(?:of|for|is)\s+(?P<n>" + NUM + r")\s+(?P<u>months?|years?)", s)
    if not c:
        c = re.search(r"(?i)" + MONEY + r"\s*(?:a|an|per|/)\s*month\s*,?\s*(?:(?:fixed|locked|tied\s+in)\s+)?for\s+(?:a\s+)?(?P<n>" + NUM + r")\s+(?P<u>months?|years?)\b", s)
    if c:
        offer.contract = _n(c['n']) * (12 if c['u'].lower().startswith('year') else 1)


WEEKDAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"


def _day_index(word, nxt=False):
    i = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'].index(word.casefold().rstrip('s'))
    return i + (7 if nxt else 0)


def _job_facts(span, o):
    """What one option says about the job: how long it takes, how late it can stay, the first day it can come, a
    discount, a pack size, how many it takes."""
    m = re.search(r"(?i)\b(?:needs?|takes?|will\s+take|'ll\s+take|would\s+take|reckons?(?:\s+on)?|estimates?|quoted\s+for|for)\s+(?:about\s+|around\s+|roughly\s+)?"
                  r"(?P<n>" + NUM + r"(?:\.\d+)?)\s+(?P<u>hours?|hrs?|days?|sessions?|visits?)\b", span)
    if m:
        u = {'hrs': 'hour', 'hr': 'hour'}.get(m['u'].casefold(), m['u'].casefold().rstrip('s'))
        o.qty = (_n(m['n']), u)
    m = re.search(r"(?i)\b(?:until|till|til|up\s+to)\s+(?P<t>\d{1,2}(?::\d{2})?\s*(?:am|pm)?|midnight)\b", span)
    if m and re.search(r"(?i)\b(?:only|stay|available|free|work|there|leave|has\s+to\s+go|must\s+leave)\b", span):
        o.until = 24 * 60 if m['t'].casefold() == 'midnight' else _clock(m['t'])
        if not re.search(r"(?i)am|pm", m['t']) and o.until is not None and o.until < 12 * 60:
            o.until += 12 * 60                        # "till 10" for an evening: 10pm
    m = re.search(r"(?i)\b(?:can'?t|cannot|won'?t\s+be\s+able\s+to|isn'?t\s+free\s+to|not\s+free\s+to)\s+(?:come|do\s+it|start|fit\s+(?:me|us|it|you)\s+in|get\s+here|get\s+there|be\s+here)\s+"
                  r"(?:until|till|before)\s+(?P<next>next\s+)?(?P<d>" + WEEKDAY + r")\b|"
                  r"\b(?:can|could)\s+(?:only\s+)?(?:come|do\s+it|start|fit\s+(?:me|us|it|you)\s+in|get\s+here|be\s+here|make\s+it)\s+(?:on\s+)?(?:from\s+)?(?P<next2>next\s+)?(?P<d2>" + WEEKDAY + r")\b|"
                  r"\b(?:not\s+free|booked\s+up|busy)\s+(?:until|till)\s+(?P<next3>next\s+)?(?P<d3>" + WEEKDAY + r")\b", span)
    if m:
        d = m['d'] or m['d2'] or m['d3']
        nxt = bool(m['next'] or m['next2'] or m['next3'])
        o.avail = (_day_index(d, nxt), m[0].strip())
    m = re.search(r"(?i)\b(?P<p>\d+(?:\.\d+)?)\s*%\s*(?:off|discount|reduction)|\bdiscount\s+(?:code\s+)?(?:of|for)\s+(?P<p2>\d+(?:\.\d+)?)\s*%", span)
    if m:
        o.discount = Fraction(m['p'] or m['p2'])
    pm_ = re.search(MONEY, span)
    m = re.search(r"(?i)\b(?P<n>\d+)[- ](?P<u>[a-z]+?)(?:es|s)?\s+(?:pack|box|bag|bottle|tub|roll|bundle|multipack)\b|\b(?:pack|box|bag|tub|bundle)\s+of\s+(?P<n2>\d+)\s*(?P<u2>[a-z]+?)(?:es|s)?\b",
                  (getattr(o, '_pre', '') + ' ' + span[:pm_.end() if pm_ else len(span)]))
    if m:
        o.pack = (int(m['n'] or m['n2']), (m['u'] or m['u2'] or 'item').casefold())
    cap = re.search(r"(?i)\b(?P<n>\d+)[- ]seat(?:er|ed)?\b|\bfor\s+(?:up\s+to\s+)?(?P<n2>\d+)\s+(?:people|guests|persons|pax)\b(?!\s+(?:each|per))", span)
    if cap and not re.search(r"(?i)" + MONEY + r"\s*(?:each|per\s+(?:person|head)|a\s+head|pp)\b", span):
        o.capacity = int(cap['n'] or cap['n2'])


def _open_hours(s, offer=None):
    """When a place is open: "open 6am to 10pm", "6am-10pm daily", "open 24 hours", "24/7", "open until 9", "closes at 9pm"."""
    if re.search(r"(?i)(?<!within )(?<!in )(?<!every )(?<!for )\b(?:open\s+)?(?:24\s*(?:hours?|hrs?|h)\b(?:\s+a\s+day)?|24\s*/\s*7|round\s+the\s+clock|around\s+the\s+clock|all\s+night|never\s+clos\w*)", s):
        return (0, 24 * 60)
    m = re.search(r"(?i)\b(?:open(?:s|ing)?(?:\s+hours?)?|hours?|from)\s*:?\s*(?:from\s+)?(?P<a>\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\s*(?:to|until|till|til|-|–)\s*(?P<b>\d{1,2}(?::\d{2})?\s*(?:am|pm)?|midnight)\b|"
                  r"\b(?P<a2>\d{1,2}(?::\d{2})?\s*(?:am|pm))\s*(?:-|–|to)\s*(?P<b2>\d{1,2}(?::\d{2})?\s*(?:am|pm)|midnight)\b(?!\s*(?:people|guests|days?|weeks?|months?))", s)
    if m:
        w = _window(f"{m['a'] or m['a2']} to {m['b'] or m['b2']}")
        if w:
            return w
    m = re.search(r"(?i)\b(?:open|opens|is\s+open)\s+(?:until|till|til|to)\s+(?P<b>\d{1,2}(?::\d{2})?\s*(?:am|pm)?|midnight)\b|"
                  r"\b(?:closes?|shuts?|closing\s+time\s+is)\s+(?:at\s+)?(?P<b2>\d{1,2}(?::\d{2})?\s*(?:am|pm)?|midnight)\b", s)
    if m:
        b = m['b'] or m['b2']
        end = 24 * 60 if b.casefold() == 'midnight' else _clock(b)
        if end is None:
            return None
        if not re.search(r"(?i)am|pm", b) and b.casefold() != 'midnight' and end < 12 * 60:
            end += 12 * 60                                  # "open till 9": 9pm
        start = offer.time if offer is not None and offer.time is not None and offer.time_verb == 'opens' else None
        return (start, end)
    return None


def _open_at(hours, mins):
    """Is a place with these hours open at this time of day? None when its hours don't say."""
    if not hours:
        return None
    a, b = hours
    for t in (mins, mins + 24 * 60):
        if (a is None or a <= t) and t < b:
            return True
    if a is None and mins < 5 * 60:                         # "till 10pm" says nothing about 2am
        return None
    return False


def _clock(t):
    m = re.match(r"(?i)\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", t)
    if not m:
        return None
    h, mi = int(m[1]), int(m[2] or 0)
    if (m[3] or '').lower() == 'pm' and h < 12:
        h += 12
    if (m[3] or '').lower() == 'am' and h == 12:
        h = 0
    return h * 60 + mi


def _show_clock(mins):
    h, m = divmod(mins, 60)
    suffix = 'am' if h < 12 else 'pm'
    h12 = h % 12 or 12
    return f"{h12}{':%02d' % m if m else ''}{suffix}"


FEE_LABEL = r"(?P<label>(?:[a-z]+[\s-]){0,2}?(?:fee|charge|surcharge|deposit|setup|set-up|installation|joining\s+fee|permit))"


def _fees(span, offer, price_said):
    """One-off and exit fees, running extras, what the price already includes."""
    for m in re.finditer(r"(?i)(?:\bplus\s+|\band\s+|\bwith\s+|\+\s*|,\s*)?(?:a\s+|an\s+)?" + MONEY + r"(?P<per>\s*(?:a|an|per|each|/)\s*(?:day|week|fortnight|month|year))?"
                         r"(?P<rest>(?:\s+[a-z-]+){0,4})", span):
        said = m[0]
        if price_said and m.start() <= price_said < m.end():
            continue
        amt = _n(m[1])
        rest = (m['rest'] or '').strip().casefold()
        before = span[max(0, m.start() - 40):m.start()].casefold()
        if re.search(r"\b(?:i|we)\s+(?:\w+\s+){0,2}(?:have|'ve\s+got|spend|afford|manage|set|put|budget|pay\s+up\s+to|go\s+up\s+to)\b[^£$€]{0,15}$|"
                     r"\b(?:budget|limit|cap|ceiling|max(?:imum)?|aside)\b[^£$€]{0,15}$", before) or \
                re.match(r"(?:to\s+spend|max|maximum|tops|limit|budget|or\s+less)\b", rest):
            continue
        per = re.search(r"(day|week|fortnight|month|year)", m['per'] or '')
        label = re.match(r"(?:(?:[a-z]+[\s-]){0,2}?(?:fee|charge|surcharge|deposit|setup|set-up|installation|permit|pass|card|insurance|parking|ticket|subscription|membership|joining|registration|delivery|postage|admin))\b", rest)
        exit_ = re.search(r"\b(?:to\s+leave|to\s+cancel|leaving|exit|cancell?ation|early\s+termination|to\s+get\s+out)\b", rest + ' ' + before[-25:])
        if exit_:
            offer.fees.append(['exit fee', amt, 'exit'])
            continue
        if per and not label:
            noun = re.search(r"([a-z]+(?:\s+[a-z]+)?)\s*$", re.sub(r"(?i)\b(?:a|an|the|need|i'?d|would|also|plus|for|and|is|are|about|around|roughly|costs?|comes\s+to|"
                                                                    r"works\s+out\s+at|probably|maybe|another|extra|on\s+top)\b|[,.;:]", ' ', before[-30:]).strip())
            lab = ' '.join((noun[1] if noun else 'extra').split())
            lab = re.sub(r"(?i)^(?:drive|need|use|pay|buy|get|take|add|plus|run|have)\s+", '', lab)
            offer.extras.append([lab, amt, per[1]])
            continue
        if per and label:
            offer.extras.append([label[0], amt, per[1]])
            continue
        every = re.search(r"\b(daily|weekly|monthly|annual|yearly)\b", rest)
        if every and label:
            offer.extras.append([re.sub(r"\b(?:daily|weekly|monthly|annual|yearly)\s+", '', label[0]), amt,
                                 {'daily': 'day', 'weekly': 'week', 'monthly': 'month', 'annual': 'year', 'yearly': 'year'}[every[1]]])
            continue
        lab = label[0] if label else ('upfront' if re.search(r"\b(?:upfront|up\s+front|one-?off|to\s+join|to\s+set\s+up)\b", rest) else '')
        if not lab and not re.search(r"\b(?:plus|on\s+top|extra|added|and)\b", before[-12:] + ' ' + rest[:12]):
            continue
        offer.fees.append([lab or 'extra', amt, 'once'])
    for m in re.finditer(r"(?i)\b(?:including|includes|inclusive\s+of|with)\s+(?:the\s+)?(?P<x>[a-z]+(?:\s+[a-z]+)?)\b", span):
        offer.included.append(m['x'].casefold())


def _read_offers(text):
    out = []
    for name, start, end, o in _offer_spans(text):
        if NOT_OPTION.search(name):
            continue                                      # "my budget is $500" is a limit, not an option
        span = text[start:end]
        price = Fraction(o.amount)
        per = (o.per or '').casefold()
        if per in ('each', 'pp', 'head'):
            per = 'person'
        if per in ('and', 'or', 'but', 'the', 'a', 'an', 'with', 'for', 'we', 'i', 'you', 'they', 'it', 'is', 'are', 'so', 'then', 'plus', 'if',
                   'which', 'that', 'this', 'to', 'in', 'on', 'at', 'of', 'by', 'from', 'all', 'both', 'now', 'only', 'just'):
            per = ''                                      # a function word read after the price ("£5 each and we're"): not a unit
        unit = re.search(r"(?i)" + MONEY + r"\s*(?:a|an|per|/|for\s+(?:each|every))\s*(?P<u>kwh|units?|litres?|gallons?|gb|mb|miles?|km|kg|washes|wash|loads?|cubic\s+metres?|m3)\b", span)
        if unit and per in ('', 'unit'):
            per = re.sub(r"(?i)s$|es$", '', unit['u'].casefold()).replace('cubic metre', 'm3') if unit['u'].casefold() not in ('kwh', 'gb', 'mb', 'km', 'kg', 'm3') else unit['u'].casefold()
            per = {'wash': 'wash', 'washe': 'wash', 'load': 'load', 'litre': 'litre', 'gallon': 'gallon', 'mile': 'mile', 'unit': 'kwh' if re.search(r"(?i)electric|energy|gas", text) else 'unit'}.get(per, per)
        per = {'hr': 'hour', 'head': 'person', 'each': 'person', 'clean': 'visit', 'go': 'visit', 'time': 'visit', 'lesson': 'session',
               'class': 'session', 'walk': 'visit', 'trip': 'visit', 'load': 'visit', 'wash': 'visit', 'cut': 'visit', 'groom': 'visit',
               'ride': 'visit', 'journey': 'visit', 'call': 'visit', 'treatment': 'session'}.get(per, per)
        if per in ('', None, 'person') and re.search(r"(?i)" + MONEY + r"\s*(?:each|per\s+(?:person|head)|a\s+(?:person|head)|pp)\b|\btickets?\b[^£$€]{0,20}" + MONEY, span):
            per = 'person'
        if per == '' and re.search(r"(?i)" + MONEY + r"\s+(?:in\s+)?total\b", span):
            per = ''
        times = o.times
        if times and per in PERIODS and not re.search(r"(?i)\bevery\b", span):
            times = None                                  # "£280 a week ... my daughter goes 4 days a week": the user's frequency
        off = Offer(name=_clean_name(name), key=_clean_name(name).casefold().split()[-1], price=price, per=per, times=times, text=span)
        off._pre = re.split(r"(?i)[,;:]|\bor\b|\band\b|\bvs\.?\b|\bversus\b", text[max(0, start - 40):start])[-1]
        bundle = getattr(o, 'bundle', None)
        if bundle:
            off.price, off.per = Fraction(o.amount), o.per
        pm = re.search(MONEY, span)
        _job_facts(span, off)
        _features(span, off)
        _access(span, off)
        off.days = _offer_days(span)
        _fees(span, off, pm.start() if pm else None)
        if (o.once or 0) and not off.fees:
            off.fees.append(['upfront', Fraction(o.once), 'once'])
        out.append(off)
    pers = {o.per for o in out if o.per in PERIODS}
    if len(pers) == 1:
        for o in out:
            if o.per == '' and not o.times and not o.fees and not re.search(
                    r"(?i)\b(?:flat|total|in\s+all|one-?off|once|outright|upfront|up\s+front|to\s+buy|lump)\b", o.text):
                o.per = next(iter(pers))
    # the same option read twice ("Sofa Bay" and "Bay"): one, with what either reading found
    keep = []
    for o in sorted(out, key=lambda x: -len(x.name)):
        twin = next((k for k in keep if k.price == o.price and (k.name.casefold().endswith(o.name.casefold()) or k.name.casefold().startswith(o.name.casefold()))), None)
        if twin is None:
            keep.append(o)
            continue
        if any(f[0] != 'upfront' for f in o.fees) and all(f[0] == 'upfront' for f in twin.fees):
            twin.fees = o.fees
        twin.discount = max(twin.discount, o.discount)
        for f in ('qty', 'until', 'avail', 'pack', 'capacity', 'contract', 'time', 'days'):
            if getattr(twin, f) is None and getattr(o, f) is not None:
                setattr(twin, f, getattr(o, f))
    out = [o for o in out if o in keep]
    # options that share their last word ("Iron gym", "Flex gym") are told apart by the word that differs
    for o in out:
        if sum(1 for x in out if x.key == o.key) > 1:
            words = [w for w in o.name.casefold().split() if not any(w in x.name.casefold().split() for x in out if x is not o)]
            if words:
                o.key = words[0]
    uniq = {}
    for o in out:
        uniq.setdefault(o.key, o)
    # "unlimited" against allowances in GB: more than any of them
    units = {x[1] for o in out for x in o.nums}
    for o in out:
        if re.search(r"(?i)\bunlimited\b", o.text) and units:
            for u in units:
                if not any(x[1] == u for x in o.nums):
                    o.nums.append((Fraction(10 ** 6), u, 'unlimited'))
    return list(uniq.values())


# ---------------------------------------------------------------------------------------------- reading context

def _context_text(text, offers_spans):
    keep, at = [], 0
    for _, s, e, _ in sorted(offers_spans, key=lambda x: x[1]):
        keep.append(text[at:s])
        at = max(at, e)
    keep.append(text[at:])
    return ' '.join(keep)


def _horizon(t):
    """How long the options are needed: "we'll be there 6 months", "I need it for 5 days", "moving out in 12 months"."""
    m = None
    for m_ in re.finditer(r"(?i)\b(?:for|there|stay(?:ing)?|keep(?:ing)?\s+it|need\s+it\s+for|use\s+it\s+for|in|away|move\s+(?:is\s+)?|over|lasts?|(?:will|'ll|would)\s+(?:only\s+|now\s+|just\s+)?be|it'?s\s+(?:now\s+|only\s+|just\s+)?|"
                          r"(?:moving|leaving|relocating|emigrating|going)(?:\s+(?:out|away|abroad|home))?\s+in|(?:staying|living|renting|here|there)\s+(?:here|there|in\s+the\s+\w+)?)\s+(?:for\s+)?(?:about\s+|around\s+|only\s+|just\s+|another\s+|the\s+next\s+)?"
                          r"(?P<n>" + NUM + r"|a|an)\s+(?P<u>days?|nights?|weeks?|fortnights?|months?|years?)\b(?!\s*(?:a|an|per|each|every|/)\s+(?:week|month|year|fortnight)\b)"
                          r"(?![- ](?:contract|deal|term|long|old|tie))", t):
        m = m_
    if not m:
        m = None
        for m_ in re.finditer(r"(?i)\b(?P<n>" + NUM + r")\s+(?P<u>days?|nights?|weeks?|months?|years?)\s+(?:away|from\s+now|time|only|instead)\b", t):
            m = m_
    if not m:
        return None
    u = m['u'].casefold().rstrip('s')
    return (_n(m['n']), u)


def _window(t):
    """The stretch of time the job covers: "Saturday 7pm to 11pm", "from 9 till 3"."""
    m = None
    for m_ in re.finditer(r"(?i)\b(?:from\s+)?(?P<a>\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\s*(?:to|until|till|-|–)\s*(?P<b>\d{1,2}(?::\d{2})?\s*(?:am|pm)|\d{1,2}(?::\d{2})?|midnight)\b"
                          r"(?!\s*(?:people|guests|days?|weeks?|months?|years?|hours?|kwh|gb|%))", t):
        if re.search(r"(?i)am|pm|:|midnight", m_[0]):
            m = m_
    if not m:
        return None
    a, b = m['a'], m['b']
    sa = re.search(r"(?i)am|pm", a)
    sb = re.search(r"(?i)am|pm", b)
    if not sa and sb:
        a = a + sb[0]
    if sa and not sb and b.casefold() != 'midnight':
        b = b + sa[0]
    start = _clock(a)
    end = 24 * 60 if b.casefold() == 'midnight' else _clock(b)
    if start is None or end is None:
        return None
    if end <= start:
        end += 12 * 60 if end + 12 * 60 > start else 24 * 60
    return (start, end)


def _end_change(t, window):
    """ "we're now back by 10:30": the end of the stretch moves."""
    m = re.search(r"(?i)\b(?:back|home|in|finish(?:ed)?|done|need\s+(?:her|him|them|someone|you)(?:\s+there)?|out)\s+(?:by|at|until|till|around|for)\s+(?:about\s+)?(?P<t>\d{1,2}(?::\d{2})?\s*(?:am|pm)?|midnight)\b", t)
    if not m or not window:
        return None
    end = 24 * 60 if m['t'].casefold() == 'midnight' else _clock(m['t'])
    if end is None:
        return None
    if not re.search(r"(?i)am|pm", m['t']) and end < 12 * 60 and window[1] >= 12 * 60:
        end += 12 * 60
    return (window[0], end)


def _by_day(t):
    m = None
    for m_ in re.finditer(r"(?i)\b(?:by|before|no\s+later\s+than|in\s+time\s+for)\s+(?:this\s+)?(?P<d>" + WEEKDAY + r")\b", t):
        m = m_
    return (_day_index(m['d']), m[0].strip()) if m else None


METERED = r"kwh|units?|litres?|gallons?|cubic\s+metres?|m3|gb|mb"


def _usage(t):
    m = None
    for m_ in re.finditer(r"(?i)\b(?P<n>" + NUM + r"(?:\.\d+)?)\s*(?P<u>" + METERED + r")\s*(?:a|an|per|each|every|/)\s*(?P<p>day|week|month|quarter|year)\b", t):
        m = m_
    if not m:
        return None
    u = m['u'].casefold()
    u = 'm3' if 'cubic' in u or u == 'm3' else re.sub(r"s$", '', u)
    return (_n(m['n']), u, m['p'].casefold())


def _need_units(t):
    m = None
    for m_ in re.finditer(r"(?i)\b(?:need|want|buy|get|for|do|use)\s+(?:about\s+|around\s+)?(?P<n>\d+)\s+(?P<u>[a-z]+?)(?:es|s)?\b(?!\s+(?:a|an|per|each)\s+(?:day|week|month|year))", t):
        if m_['u'].casefold() not in ('day', 'night', 'week', 'month', 'year', 'hour', 'minute', 'people', 'person', 'guest', 'time', 'mile', 'kwh', 'gb'):
            m = m_
    return (int(m['n']), m['u'].casefold()) if m else None


def _freq(t):
    m = None
    for m_ in re.finditer(r"(?i)\b(?P<n>" + NUM + r"|once|twice)\s+(?P<u>days?|nights?|times|sessions?|visits?|lessons?|classes|hours?)?\s*(?:a|an|per|each|every)\s+(?P<p>week|fortnight|month|year)\b", t):
        m = m_
    if not m:
        ev = None
        for m_ in re.finditer(r"(?i)\bevery\s+(?:(?P<n>" + NUM + r"|other)\s+)?(?P<p>days?|weeks?|fortnights?|months?)\b|\b(?P<w>daily|weekly|fortnightly|monthly)\b(?!\s+(?:standing\s+)?(?:charge|fee|rate|cost|price))", t):
            ev = m_
        if not ev:
            return None
        if ev['w']:
            p = {'daily': 'day', 'weekly': 'week', 'fortnightly': 'fortnight', 'monthly': 'month'}[ev['w'].casefold()]
            return (Fraction(1), 'visit', p)
        k = 2 if (ev['n'] or '').casefold() == 'other' else (_n(ev['n']) if ev['n'] else 1)
        return (Fraction(1) / Fraction(k), 'visit', ev['p'].casefold().rstrip('s'))
    n = {'once': 1, 'twice': 2}.get(m['n'].casefold()) or _n(m['n'])
    u = (m['u'] or 'time').casefold().rstrip('s')
    u = {'classe': 'session', 'lesson': 'session', 'visit': 'visit', 'time': 'visit'}.get(u, u)
    return (Fraction(n), u, m['p'].casefold())


def _heads(t, prior=None):
    h = prior
    for m in re.finditer(r"(?i)\b(?:for|of|there\s+are|there'?ll\s+be|(?:we'?re|we\s+are)(?:\s+(?:usually|normally|about|around|roughly|generally|typically|often))*|party\s+of|group\s+of|table\s+for)\s+(?P<n>" + NUM + r")\s*(?:of\s+us|people|adults|guests|friends|of\s+them)?\b(?!\s*(?:days?|nights?|weeks?|months?|years?|hours?|minutes?|gb|%|[£$€]))|"
                         r"\b(?P<n2>" + NUM + r")\s+(?:of\s+us|people|adults|guests|friends|passengers|travellers|kids|children)\b", t):
        word = m['n'] or m['n2']
        if re.match(r"(?i)\s*(?:have\s+|has\s+)?(?:dropped|can'?t|cannot|aren'?t|isn'?t|pulled|backed|cancell?ed|won'?t|more\b|extra\b)", t[m.end():]):
            continue                                  # "seven people dropped out": a change, read below
        if m['n'] and not re.search(r"(?i)of\s+us|people|adults|guests|friends", m[0]) and not re.match(r"(?i)\s*(?:for|of|there|we|party|group|table)", m[0]):
            continue
        if m['n'] and re.match(r"(?i)\s*for\s", m[0]) and not re.search(r"(?i)of\s+us|people|adults|guests|friends", m[0]):
            continue
        h = _n(word)
    part = re.search(r"(?i)\b(?P<a>" + NUM + r")\s+(?:adults?|grown-?ups?)\s+and\s+(?P<b>" + NUM + r")\s+(?:kids?|children|child|teens?|babies|baby)\b", t)
    if part:
        h = _n(part['a']) + _n(part['b'])
    for m in re.finditer(r"(?i)\b(?:a|the)\s+(?P<o>second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+(?:person|friend|guest|adult|one)\b", t):
        h = Fraction(ORDINALS[m['o'].casefold()])
    for m in re.finditer(r"(?i)\b(?P<n>one|two|three|four|five|\d+|another)\s+(?:more|extra)?\s*(?:person|people|friends?|guests?)\s+(?:(?:is|are)\s+)?(?:joins?|joining|comes?|coming)\b|"
                         r"\b(?P<n2>one|two|three|four|five|\d+|another)\s+more\b", t):
        if h is not None:
            w = (m['n'] or m['n2']).casefold()
            h = h + (1 if w == 'another' else _n(w))
    for m in re.finditer(r"(?i)\b(?P<n>" + NUM + r")\s+(?:of\s+them|of\s+us|people|friends?|guests?|kids|adults)?\s*(?:can'?t\s+(?:come|make\s+it)|(?:has|have)\s+(?:dropped|pulled|backed)\s+out|"
                         r"dropped\s+out|pulled\s+out|backed\s+out|aren'?t\s+coming|isn'?t\s+coming|cancell?ed|won'?t\s+be\s+coming)\b", t):
        if h is not None:
            h = h - _n(m['n'])
    m = re.search(r"(?i)\b(?:guest\s+list|numbers?|head\s*count|group|list|it|we)\b[^.?!]{0,25}\b(?:grew|grown|gone\s+up|went\s+up|risen|rose|increased|dropped|fallen|fell|gone\s+down|went\s+down|is\s+now|'s\s+now|now)\s+(?:to\s+)?(?:about\s+|around\s+)?(?P<n>\d+)\b(?!\s*(?:%|[£$€]|am|pm|:))", t)
    if m:
        h = _n(m['n'])
    return h


def _cap(t, prior=None):
    cap = prior
    rx = (r"(?i)\b(?:budget|limit|cap|max(?:imum)?|ceiling)(?:'s|\s+is|\s+of|\s*:)?\s*(?:now\s+|only\s+|still\s+|just\s+|actually\s+|(?:gone\s+)?up\s+to\s+|(?:been\s+)?(?:raised|increased|lowered|cut|dropped)\s+to\s+)*"
          r"(?P<a>[£$€]\s?\d[\d,]*(?:\.\d+)?)|"
          r"\b(?:up\s+to|under|no\s+more\s+than|less\s+than|at\s+most|below|within|nothing\s+(?:over|above|more\s+than)|not\s+(?:over|above))\s+(?P<b>[£$€]\s?\d[\d,]*(?:\.\d+)?)|"
          r"\b(?:can'?t|cannot|won'?t|don'?t\s+want\s+to)\s+(?:go|spend|pay)\s+(?:more\s+than|over|above|beyond)\s+(?P<c>[£$€]\s?\d[\d,]*(?:\.\d+)?)|"
          r"\b(?:can|could)\s+(?:now\s+)?(?:go|stretch|spend|afford)\s+(?:(?:up\s+)?to\s+)?(?P<d>[£$€]\s?\d[\d,]*(?:\.\d+)?)|"
          r"(?P<e>[£$€]\s?\d[\d,]*(?:\.\d+)?)\s+(?:max|maximum|tops|limit|or\s+less|is\s+(?:my|our|the)\s+(?:limit|max|budget|ceiling))\b|"
          r"\b(?:i|we)(?:\s+(?:only|actually|now|really|still))*(?:'ve\s+got|\s+have(?:\s+got)?|\s+got)\s+(?:about\s+|around\s+)?(?P<f>[£$€]\s?\d[\d,]*(?:\.\d+)?)\s+(?:to\s+spend|in\s+total|for\s+(?:it|this|the))|"
          r"\b(?:i|we|they)\s+(?:can\s+|could\s+|only\s+)*(?:set|put)\s+aside\s+(?:about\s+)?(?P<g>[£$€]\s?\d[\d,]*(?:\.\d+)?)|"
          r"\b(?:i|we)\s+(?:can|could)\s+(?:only\s+)?(?:manage|afford|stretch\s+to|do)\s+(?:about\s+)?(?P<h>[£$€]\s?\d[\d,]*(?:\.\d+)?)|"
          r"\bnot\s+to\s+(?:go|spend|pay)\s+(?:past|over|above|beyond|more\s+than)\s+(?P<i>[£$€]\s?\d[\d,]*(?:\.\d+)?)|"
          r"\b(?:money|budget|limit|cap|ceiling|spend(?:ing)?)\b[^.?!£$€]{0,30}\b(?:it'?s|it\s+is|is|was)\s+(?:actually\s+|now\s+|really\s+)?(?P<j>[£$€]\s?\d[\d,]*(?:\.\d+)?)")
    for m in re.finditer(rx, t):
        said = next(g for g in (m['a'], m['b'], m['c'], m['d'], m['e'], m['f'], m['g'], m['h'], m['i'], m['j']) if g)
        per = re.match(r"(?i)\s*(?:a|an|per|each|/)\s*(day|night|week|month|year|person|head)\b", t[m.end():])
        cap = (_n(re.sub(r"[£$€\s]", '', said)), per[1].casefold() if per else '')
    return cap


_NEED_VERB = r"(?:need|needs|must\s+have|has\s+to\s+have|have\s+to\s+have|require|requires|want|wants|it\s+has\s+to\s+have)"


def _needs(t):
    out = []
    for m in re.finditer(r"(?i)\b(?:i|we)(?:'ll|'d|\s+will|\s+would)?(?:\s+(?:only|usually|normally|now|actually|just|probably))*\s+(?:use|get\s+through|go\s+through|need)\s+(?:only\s+|about\s+|around\s+|roughly\s+|maybe\s+)*"
                         r"(?P<v>\d+(?:\.\d+)?)\s*(?P<u>gb|mb|minutes|texts)\b", t):
        out.append(('min', Fraction(m['v']), m['u'].casefold(), '', m[0].strip()))
    for m in re.finditer(r"(?i)\b(?:i|we|she|he|they|it|you)\s+(?:really\s+|definitely\s+|do\s+|also\s+)?" + _NEED_VERB + r"\s+(?:it\s+to\s+have\s+)?(?P<what>[^.?!;]+)", t):
        what = m['what']
        what = re.split(r"(?i)\s+(?:for|so|because|since|to\s+(?!have\b)|which|and\s+(?:my|our|the)\s+budget|but|,\s*(?:which|so|and\s+my))\b", what)[0]
        for part in re.split(r"(?i)\s*,\s*|\s+and\s+|\s+plus\s+", what):
            part = part.strip(' .')
            act = re.match(r"(?i)to\s+([a-z]{3,})\b", part or '')
            if act and act[1].casefold() not in ('have', 'be', 'get', 'go', 'spend', 'pay', 'keep', 'know', 'pick', 'choose', 'book', 'find', 'save',
                                                  'buy', 'stay', 'move', 'leave', 'use', 'make', 'do', 'see', 'try', 'ask', 'check', 'compare', 'decide'):
                out.append(('feature', [act[1].casefold()], part))   # an activity the option has to allow: "I want to swim as well"
                continue
            if not part or re.match(r"(?i)(?:to|it|them|one|something|somewhere|a\s+place|more|less|the\s+cheapest|help|advice)\b", part) and not re.match(r"(?i)one\s+(?:with|that)", part):
                continue
            mn = re.match(r"(?i)(?:at\s+least|minimum(?:\s+of)?|min|no\s+less\s+than)?\s*(?P<v>\d+(?:\.\d+)?)\s*(?P<u>mbps|gbps|mb/s|gb|tb|mb|mp|inch(?:es)?|mah|seats?|bedrooms?|doors?|hours?)(?![\w/])(?:\s+(?:of\s+)?(?P<q>ram|storage|memory|battery|screen))?", part)
            if mn:
                u = mn['u'].casefold()
                u = {'inches': 'inch', 'seat': 'seats', 'bedroom': 'bedrooms', 'door': 'doors'}.get(u, u)
                out.append(('min', Fraction(mn['v']), u, (mn['q'] or '').casefold(), part))
                continue
            if re.fullmatch(r"(?i)(?:about\s+|around\s+|roughly\s+)?\d+\s+[a-z]+", part):
                continue                                  # "I need 100 washes": how many, read as a count, not a feature
            bare = re.sub(r"(?i)\b(?:on|at|from|to|until|till|this|next|tonight|tomorrow|(?:mon|tues|wednes|thurs|fri|satur|sun)day|weekend|evening|morning|afternoon|night|"
                          r"\d{1,2}(?::\d{2})?\s*(?:am|pm)?|\d{1,2}(?:st|nd|rd|th))\b|[-–]", ' ', part)
            kind_only = bool(re.fullmatch(r"(?i)\s*(?:a|an|the)\s+[a-z]+(?:\s+[a-z]+)?\s*", bare) and not re.search(r"(?i)\b(?:with|that|which)\b", part))
            part = re.sub(r"(?i)^(?:a|an|the|one\s+(?:with|that\s+has)|something\s+with|somewhere\s+with|with)\s+", '', part)
            words = [w for w in re.findall(r"[a-z]+", part.casefold()) if len(w) > 2 and w not in ('with', 'that', 'has', 'have', 'the', 'and', 'one', 'some', 'good', 'decent')]
            if words and len(words) <= 4:
                # "I need a venue", "a babysitter Saturday 7pm to 11pm" may be the kind of thing sought, not a feature:
                # read decides, by whether any option is said to have or lack it
                out.append(('feature', words, part, 'kind') if kind_only else ('feature', words, part))
    return out


STEP_FREE = 'step-free access'


def _access(span, offer):
    """Getting in without steps, said many ways."""
    if re.search(r"(?i)\b(?:ramp|lift|elevator|step-?free|level\s+access|ground[- ]floor|wheelchair[- ]accessible|wheelchair\s+access)\b", span) and \
            not re.search(r"(?i)\b(?:no|not|without|isn'?t|lacks?)\s+(?:a\s+)?(?:ramp|lift|elevator|step-?free|level\s+access|wheelchair)", span):
        offer.has.append(STEP_FREE)
    elif re.search(r"(?i)\b(?:steps?|stairs?|staircase)\b|\b(?:no|not|without|isn'?t)\s+(?:a\s+)?(?:ramp|lift|elevator|step-?free|wheelchair)", span):
        offer.lacks.append(STEP_FREE)


DAYNAMES = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']


def _days_said(text):
    low = text.casefold()
    out = set()
    if re.search(r"\bweekdays?\b|\bmon(?:day)?\s*(?:-|–|to)\s*fri(?:day)?\b", low):
        out |= set(DAYNAMES[:5])
    if re.search(r"\bweekends?\b", low):
        out |= {'saturday', 'sunday'}
    for d in DAYNAMES:
        if re.search(rf"\b{d}s?\b", low):
            out.add(d)
    return out


def _offer_days(span):
    """The days an option is open or free, when it says: "has Saturday free", "only weekdays", "open Mon-Fri"."""
    m = re.search(r"(?i)\b(?:only|just|open|available|free|works?|runs?)\b[^.;]{0,25}?\b(?:weekdays?|weekends?|(?:mon|tues|wednes|thurs|fri|satur|sun)days?)\b[^.;,]*|"
                  r"\b(?:weekdays?|weekends?|(?:mon|tues|wednes|thurs|fri|satur|sun)days?)\b[^.;,]{0,12}\b(?:free|only|available|open)\b", span)
    if not m:
        return None
    if re.search(r"(?i)\b(?:not|never|closed|no)\b", m[0]):
        return None
    return _days_said(m[0]) or None


def _user_days(t):
    m = None
    for m_ in re.finditer(r"(?i)\b(?:i|we)\s+(?:can\s+)?(?:only\s+)?(?:go|make\s+it|do|come|get\s+there|be\s+there|manage|am\s+free|'?m\s+free|are\s+free|'?re\s+free)\s+(?:on\s+)?(?:a\s+)?"
                          r"(?P<d>(?:(?:weekdays?|weekends?|(?:mon|tues|wednes|thurs|fri|satur|sun)days?)(?:\s*(?:,|or|and)\s*)?)+)", t):
        if re.search(r"(?i)\bonly\b", m_[0]):
            m = m_
    return _days_said(m['d']) if m else None


def _shut_when(hours, said):
    """True when the place is shut at the time the user goes (an unmarked "at 8" may be morning or evening)."""
    mins, text = said
    readings = [mins]
    if not re.search(r"(?i)am|pm", text.split()[-1] if text.split() else '') and mins < 12 * 60:
        readings.append(mins + 12 * 60)
    got = [_open_at(hours, r) for r in readings]
    return all(g is False for g in got)


def _shut_reason(hours, mins, said):
    a, b = hours
    if a is not None and (mins < a) and (mins + 24 * 60 >= b):
        return f"it opens at {_show_clock(a)}, after {_show_clock(mins)} when you want to be there"
    return f"it closes at {_show_clock(b % (24 * 60))}" + (f" (open {_show_clock(a)} to {_show_clock(b % (24 * 60))})" if a is not None else '') + f", and you want to go at {_show_clock(mins)}"


def _need_open_by(t):
    """A time the user must get in by: "I want to train at 5:15", "I need to be there by 7"."""
    m = None
    for m_ in re.finditer(r"(?i)\b(?:i|we)(?:'ll|'d)?\s+(?:(?:want|need|have|'d\s+like|plan)\s+to\s+|(?:will|usually|normally|always|would)\s+|now\s+|then\s+)?(?:train|go|swim|work\s+out|be\s+there|get\s+in|get\s+there|go\s+there|come|call\s+in|drop\s+in|pop\s+in|stop\s+by|head\s+(?:in|over|there|down)|visit|start|arrive|exercise|run|lift|"
                          r"(?!(?:need|want|have|had|was|were|am|paid|pay|bought|booked|called|ordered|finish|leave|left|got|get|spent|spend|said|think|guess)\b)[a-z]{3,})\s+"
                          r"(?:[a-z]+,?\s+){0,2}?(?:at|by|for|around|about|after)\s+(?:about\s+|around\s+)?(?P<t>\d{1,2}(?::\d{2})?\s*(?:am|pm)?)"
                          r"(?!\s*(?:hours?|hrs?|minutes?|mins?|days?|weeks?|months?|people|of\b|[a-z]*%|[£$€\d]))", t):
        m = m_
    if not m:
        return None
    said = m['t']
    return (_clock(said if re.search(r"(?i)am|pm|:", said) else said + 'am'), m[0].strip())


def _implied_needs(t, offers, needs):
    """A need said as a situation: "my gran uses a wheelchair" when an option has (or lacks) wheelchair access."""
    out = []
    feats = {}
    for o in offers:
        for f in o.has + o.lacks:
            for w in re.findall(r"[a-z]{4,}", f):
                feats.setdefault(w, f)
    said = t.casefold()
    for w, f in feats.items():
        if any(w in n[1] for n in needs if n[0] == 'feature'):
            continue
        if re.search(rf"\b{w}\w*\b", said) and not re.search(rf"\b(?:don'?t|do\s+not|doesn'?t|no)\s+(?:need|care\s+about|mind|use)\s+(?:a|an|the|any)?\s*{w}", said):
            cue = re.search(rf"[^.?!;,]*\b{w}\w*\b[^.?!;,]*", t)
            out.append(('feature', [w], cue[0].strip() if cue else w))
    return out


def _earliest(t):
    m = None
    for m_ in re.finditer(r"(?i)\bno\s+(?:[a-z]+\s+){0,4}?(?:before|until|till)\s+(?P<t>\d{1,2}(?::\d{2})?\s*(?:am|pm)?)|"
                          r"\b(?:can'?t|cannot|won'?t\s+be\s+able\s+to)\s+(?:(?:get|be)\s+(?:there|to\s+[a-z ]{1,25}?)|pick\s+(?:up|[a-z]+\s+up)|collect(?:\s+[a-z]+)?|arrive|leave\s+work|finish(?:\s+work)?|get\s+away)\s+(?:before|until|till)\s+(?P<t2>\d{1,2}(?::\d{2})?\s*(?:am|pm)?)|"
                          r"\bnot\s+(?:free|available|up|around|ready)\s+(?:before|until|till)\s+(?P<t3>\d{1,2}(?::\d{2})?\s*(?:am|pm)?)", t):
        m = m_
    if not m:
        return None
    said = m['t'] or m['t2'] or m['t3']
    mins = _clock(said if re.search(r"(?i)am|pm|:", said) else said + ('am' if int(re.match(r"\d+", said)[0]) >= 6 else 'pm'))
    return (mins, m[0].strip())


# -------------------------------------------------------------------------------------------------- the thread

def _pence(t):
    """ "28p per kWh" -> "£0.28 per kWh": amounts in pence read as pounds."""
    if not re.search(r"\b\d+(?:\.\d+)?p\b", t) or re.search(r"[$€]", t):
        return t
    return re.sub(r"\b(\d+(?:\.\d+)?)p\b", lambda m: f"£{float(m[1]) / 100:.4g}" if float(m[1]) < 100 else f"£{float(m[1]) / 100:.2f}", t)


def _user_turns(messages):
    return [_pence(m['content']) for m in messages if isinstance(m, dict) and m.get('role') == 'user' and isinstance(m.get('content'), str)]


_ABOUT = re.compile(r"(?i)\b(?:which|why|explain|what\s+about|what\s+if|and\s+if|how\s+about|instead|now|anymore|any\s+more|budget|cap|limit|max|"
                    r"options?|discount|code|voucher|expired|offer|split|each|difference|grew|grown|dropped|hours?|until|till|back\s+by|only|"
                    r"waive\w*|drop\w*|scrap\w*|remove\w*|no\s+longer|free|fee|charge|pass|months?|weeks?|days?|years?|nights?|people|person|guests?|"
                    r"of\s+us|joins?|joining|coming|comes|out|ruled|cheaper|cheapest|better|best|pick|choose|go\s+for|recommend|other\s+(?:one|two|ones)|others|"
                    r"either|neither|both|can\s+now|after\s+all|actually|make\s+(?:it|that)|change|sold\s+out|gone|available)\b|[£$€]\s?\d")


def thread(messages):
    """(the comparison's first turn index, the thread's turns) when the latest turn belongs to a comparison of priced
    options, else None."""
    users = _user_turns(messages)
    if not users:
        return None
    goal = None
    for i in range(len(users) - 1, -1, -1):
        if len(_read_offers(users[i])) >= 2:
            goal = i
            break
    if goal is None:
        return None
    from . import deliverable, request_state as RS
    try:
        if RS._turn_kind(users[goal]) in ('draft', 'plan'):
            return None                                  # prices inside a message or a plan, not a choice
    except Exception:
        return None
    turns = [users[goal]]
    keys = [o.key for o in _read_offers(users[goal])]
    for t in users[goal + 1:]:
        try:
            kind = deliverable.kind_of(t)
        except Exception:
            kind = None
        named = any(re.search(rf"(?i)\b{re.escape(k)}\b", t) for k in keys)
        if kind in ('draft', 'plan') and not named:
            return None if t is users[-1] else None
        if named or _ABOUT.search(t):
            turns.append(t)
        elif t is users[-1]:
            return None                                  # the latest turn is about something else
    def asks(t):
        # the choice is put to me: a question, or an order to choose; not someone else's choice told about
        t = re.sub(r"(?i)[^.?!]*\b(?:she|he|they|my\s+[a-z]+|her\s+[a-z]+|his\s+[a-z]+)\s+(?:keeps?\s+|is\s+|was\s+|has\s+been\s+)?"
                   r"(?:asking|asked|debating|deciding|wondering|told\s+me|said|says|will\s+pick|will\s+choose)\b[^.?!]*[.?!]?", ' ', t)
        t = re.sub(r"[\"“][^\"”]*[\"”]", ' ', t)
        for q in re.findall(r"[^.?!]*\?", t):
            if re.search(r"(?i)\b(?:which|cheaper|cheapest|better|best|should|recommend|worth|go\s+(?:for|with)|pick|choose|book|get|buy|hire|apply|join|take|"
                         r"one|fits?|works?|or|options?|alternatives?)\b", q) or any(re.search(rf"(?i)\b{re.escape(k)}\b", q) for k in keys):
                return True
        t = re.sub(r"[^.?!]*\?", ' ', t)
        return re.search(r"(?:^|[.!:]\s+)(?:please\s+|so\s+|ok(?:ay)?,?\s+)?(?:choose|pick|recommend|compare|tell\s+me|help\s+me|decide|work\s+out|find|figure\s+out|reduce|narrow)\b|"
                         r"(?:^|[.!:]\s+)(?:i|we)\s+(?:need|want|'re\s+looking\s+for|are\s+looking\s+for|am\s+looking\s+for|'m\s+looking\s+for)\s+(?:a|an|to\s+(?:choose|pick|find|book|hire))\b|"
                         r"\bwhich\s+(?:one|is|should|would|of|fits|works|do|plan|option)\b", t, re.I)
    if not any(asks(t) for t in turns):
        return None                                      # prices told, a choice reported, or a sum asked: no choice to make
    if re.search(r"(?i)\b(?:don'?t|do\s+not)\s+(?:yet\s+)?know\s+(?:its|their|the|his|her)\s+(?:price|cost|quote)|\bstill\s+(?:working\s+on|waiting\s+(?:on|for))\s+(?:a|the|their|its)\s+(?:quote|price)|"
                 r"\bno\s+(?:price|quote)\s+(?:yet|so\s+far)|\bhaven'?t\s+(?:got|had|heard)\s+(?:a|the|their|its)\s+(?:price|quote)", ' '.join(users[goal:])):
        return None                                      # an option without a price yet: the reply asks for it
    return goal, turns


def read(messages):
    """The task record of the comparison the latest turn belongs to, or None."""
    th = thread(messages)
    if not th:
        return None
    _, turns = th
    goal = turns[0]
    spans = _offer_spans(goal)
    offers = _read_offers(goal)
    if len(offers) < 2:
        return None
    rec = Record(offers=offers, turns=turns)
    rec.cur = (re.search(CUR, goal) or ['£'])[0]
    ctx0 = _context_text(goal, spans)
    # shared terms said once for all: "both charge £100 to leave early", "all on a 12 month contract"
    for sent in re.split(r"(?<=[.?!])\s+", ctx0):
        if re.search(r"(?i)\b(?:both|all|each|either|they\s+both|they\s+all|all\s+of\s+them|both\s+of\s+them)\b", sent):
            dummy = Offer(name='_', key='_', price=Fraction(0))
            _fees(sent, dummy, None)
            _features(sent, dummy)
            for o in offers:
                for f in dummy.fees:
                    if not any(g[2] == f[2] and g[0] == f[0] for g in o.fees):
                        o.fees.append(list(f))
                if dummy.contract and not o.contract:
                    o.contract = dummy.contract
    ctx = [ctx0] + turns[1:]
    whole = [goal] + turns[1:]
    rec.horizon = None
    noun = re.search(r"(?i)\b\d+\s+(guests|people|adults|kids|children|players|pupils|staff|passengers)\b", ' '.join(ctx))
    rec.head_noun = noun[1].lower() if noun else 'people'
    masked0 = re.sub(r"(?i)(" + MONEY + r"\s*(?:a|an|per|/)\s*(?:day|night|week|month|year)\s*,?\s*(?:(?:fixed|locked|tied\s+in)\s+)?)for\s+(?:a\s+)?" + NUM + r"\s+(?:months?|years?)\b",
                     lambda m: m[1], goal)
    masked0 = re.sub(r"(?i)\b" + NUM + r"[- ]?(?:months?|years?)[- ](?:long\s+)?(?:contract|deal|term|tie-?in|minimum)\b|\b(?:contract|deal|term)\s+(?:of|for|is)\s+" + NUM + r"\s+(?:months?|years?)\b", ' ', masked0)
    hz = [masked0] + turns[1:]
    for n, t in enumerate(ctx):
        h = _horizon(hz[n])
        if h:
            if rec.horizon and n:
                rec.notes.append(f"{_say_amount(h)} instead of {_say_amount(rec.horizon)}")
            rec.horizon = h
        f = _freq(t) if n else _freq(t)
        if f and not (n == 0 and any(o.times for o in offers) and f[2] in ('fortnight',)):
            if rec.freq and n:
                rec.notes.append(f"{_say_freq(f)} instead of {_say_freq(rec.freq)}")
            rec.freq = f
        tw = whole[n]
        before = rec.heads
        rec.heads = _heads(tw, rec.heads)
        if n and before is not None and rec.heads != before:
            rec.notes.append(f"{float(rec.heads):g} {rec.head_noun} instead of {float(before):g}")
        cb = rec.cap
        rec.cap = _cap(tw, rec.cap)
        if n and rec.cap != cb and cb:
            rec.notes.append(f"a budget of {rec.cur}{_money(rec.cap[0])} instead of {rec.cur}{_money(cb[0])}")
        for need in _needs(tw):
            if need[0] == 'feature' and len(need) > 3:
                said_of = ' '.join(' '.join(o.has + o.lacks) for o in offers)
                if not any(w in said_of for w in need[1]):
                    continue
                need = need[:3]
            if need[0] == 'min':
                old = [x for x in rec.needs if x[0] == 'min' and x[2] == need[2] and x[3] == need[3]]
                if old and n:
                    rec.notes.append(f"{float(need[1]):g}{need[2].upper() if need[2] in ('gb', 'mb') else ' ' + need[2]} instead of {float(old[-1][1]):g}{need[2].upper() if need[2] in ('gb', 'mb') else ' ' + need[2]}")
                rec.needs = [x for x in rec.needs if x not in old]
            rec.needs.append(need)
        w = _window(tw)
        if w:
            rec.window = w
        elif n and rec.window:
            w2 = _end_change(tw, rec.window)
            if w2 and w2 != rec.window:
                rec.notes.append(f"cover until {_show_clock(w2[1])} instead of {_show_clock(rec.window[1])}")
                rec.window = w2
        bd = _by_day(tw)
        if bd:
            rec.by_day = bd
        us = _usage(tw)
        if us:
            if rec.usage and n and us != rec.usage:
                rec.notes.append(f"{float(us[0]):g} {'kWh' if us[1] == 'kwh' else us[1]} a {us[2]} instead of {float(rec.usage[0]):g} {rec.usage[1]} a {rec.usage[2]}")
            rec.usage = us
        nu = _need_units(tw)
        if nu and any(o.pack for o in offers):
            rec.need_units = nu
        if n and re.search(r"(?i)\b(?:each|per\s+(?:person|head)|split|share|divide)\b", tw):
            rec.split = True
        e = _earliest(tw)
        if e:
            rec.earliest = e
        ud = _user_days(tw)
        if ud:
            rec.days = ud
        ob = _need_open_by(tw)
        if ob:
            rec.open_by = ob
        if n:
            _apply_change(rec, t)
    for fm in re.finditer(r"(?i)(?:^|[,;.]\s*|\band\s+|\bor\s+)(?P<name>(?:the\s+)?[\w'’ -]{2,30}?)\s+(?:is|are|'s)\s+free\b(?:\s*,?\s*but\s+(?P<cond>[^.?!,;]+))?", goal):
        nm = fm['name'].strip()
        if not any(o.name.casefold() in nm.casefold() for o in offers) and not re.match(r"(?i)(?:it|that|this|delivery|parking|entry|wifi)$", nm):
            rec.free.append((nm, (fm['cond'] or '').strip()))
    rec.overall = bool(re.search(r"(?i)\boverall\b|\bin\s+total\b|\bover\s+the\s+(?:whole\s+)?(?:contract|term|deal)\b|\bwhole\s+(?:contract|term|deal)\b", ' '.join(whole)))
    said_needs = list(rec.needs)
    rec.needs += _implied_needs(' '.join(ctx), offers, rec.needs)
    sit = re.search(r"(?i)[^.?!,;]*\b(?:wheelchair|pushchair|buggy|pram|stroller|mobility\s+scooter|walking\s+frame|zimmer|crutches|can'?t\s+(?:manage|do|climb)\s+(?:the\s+)?(?:stairs|steps))\b[^.?!,;]*", ' '.join(whole))
    if sit and any(STEP_FREE in o.has + o.lacks for o in offers):
        rec.needs = [nd for nd in rec.needs if not (nd[0] == 'feature' and set(nd[1]) & {'wheelchair', 'access', 'accessible', 'step', 'steps', 'stairs'})]
        cue = re.search(r"(?i)\b(?:my|our|his|her|their|i|we|she|he|they)\b[^.?!,;]*\b(?:wheelchair|pushchair|buggy|pram|stroller|scooter|frame|zimmer|crutches|stairs|steps)\b", ' '.join(whole))
        rec.needs.append(('feature', ['step', 'free', 'access'], cue[0].strip() if cue else 'step-free access'))
    # a need that every option meets or none could be checked against is not a constraint on the choice
    rec.unknown_need = any(all(_need_status(o, nd) is None for o in offers) for nd in said_needs)
    rec.needs = [nd for nd in rec.needs if any(_need_status(o, nd) is not None for o in offers)]
    seen, uniq = set(), []
    for nd in rec.needs:
        k = (nd[0], tuple(nd[1]) if nd[0] == 'feature' else (nd[1], nd[2]))
        if k not in seen:
            seen.add(k)
            uniq.append(nd)
    rec.needs = uniq
    for t in ctx:
        for m in re.finditer(r"(?i)\b(?:we|i|they|the\s+kids|she|he)\s+(?:really\s+|much\s+|all\s+)?(?:prefer(?:red)?|love[ds]?|liked?|adored?|enjoyed)\s+(?:the\s+)?(?P<x>[\w'-]+)", t):
            rec.prefs.append(m['x'].casefold())
        for o in rec.offers:
            if re.search(rf"(?i)\b{re.escape(o.key)}\b\s+(?:is|'s|feels|looks|seems)\s+(?:a\s+lot\s+|much\s+|way\s+|far\s+|so\s+much\s+)?(?:[a-z]+ier|[a-z]{{3,}}er|more\s+[a-z]+|better|nicer)\b", t) and \
                    not re.search(rf"(?i)\b{re.escape(o.key)}\b\s+(?:is|'s)\s+(?:a\s+lot\s+|much\s+)?(?:cheaper|dearer|pricier|costlier|more\s+expensive|over|under)\b", t):
                rec.prefs.append(o.key)
    return rec


def _say_amount(h):
    n, u = h
    return f"{float(n):g} {u}{'s' if n != 1 else ''}"


def _say_freq(f):
    n, u, p = f
    if n < 1 and (1 / n) == int(1 / n):
        return f"every {int(1 / n)} {p}s"
    return f"{float(n):g} {u}{'s' if n != 1 else ''} a {p}"


def _apply_change(rec, t):
    """A later turn changes the fields it names: a waived fee, a dropped extra, a new price, an option gone, a limit
    lifted."""
    low = t.casefold()
    named = [o for o in rec.offers if re.search(rf"\b{re.escape(o.key)}\b", low)]
    # waived or dropped costs: "Zip will waive the cleaning fee", "no bus pass", "the setup fee is free now"
    for m in re.finditer(r"(?i)\b(?:waive[sd]?|waiving|drop(?:s|ped|ping)?|scrap(?:s|ped)?|remove[sd]?|cancel(?:s|led)?|knock(?:s|ed)?\s+off|won'?t\s+(?:charge|need)|"
                         r"no\s+longer\s+(?:charge|need)|don'?t\s+need|not\s+needed|no(?:\s+need\s+for)?|without)\s+(?:the|a|an|any|that|their)?\s*(?P<x>[a-z]+(?:[\s-][a-z]+){0,2})", t):
        words = [w for w in re.findall(r"[a-z]{3,}", m['x'].casefold()) if w not in ('fee', 'charge', 'the', 'and')] or re.findall(r"[a-z]{3,}", m['x'].casefold())
        for o in (named or rec.offers):
            before = len(o.fees) + len(o.extras)
            o.fees = [f for f in o.fees if not any(w in f[0] for w in words)]
            o.extras = [x for x in o.extras if not any(w in x[0] for w in words)]
            if len(o.fees) + len(o.extras) < before:
                rec.notes.append(f"no {m['x'].strip()} for {o.name}")
    if re.search(r"(?i)\b(?:both|all|each|either)\b[^.?!]{0,30}\b(?:same|also)?\b[^.?!]{0,10}" + MONEY, t):
        rec.tail.append("That cost applies to every option, so it doesn't change the comparison.")
    for m in re.finditer(r"(?i)\b(?P<x>[a-z]+(?:[\s-][a-z]+)?)\s+(?:fee|charge)\s+(?:is|'s)\s+(?:now\s+)?(?:free|waived|gone|off|dropped)\b", t):
        for o in (named or rec.offers):
            o.fees = [f for f in o.fees if m['x'].casefold().split()[-1] not in f[0]]
    # a new price for a named option
    from . import request_state as RS
    try:
        new = RS._options_in(t)
    except Exception:
        new = []
    for x in new:
        o = next((o for o in rec.offers if o.key == _clean_name(x.name).casefold().split()[-1]), None)
        if o is not None and x.amount is not None and Fraction(x.amount) != o.price and not re.search(r"(?i)\b(?:fee|charge|budget|cap)\b", x.text[:40]):
            rec.notes.append(f"{o.name} at {rec.cur}{_money(Fraction(x.amount))} instead of {rec.cur}{_money(o.price)}")
            o.price = Fraction(x.amount)
    for o in rec.offers:
        m = re.search(rf"(?i)\b{re.escape(o.key)}\b(?:'s)?[^.?!£$€]{{0,45}}?\b(?:to|now|is|was|are|were|of|at|for|quoted?|charges?|costs?|actually|be)\s+(?:now\s+|actually\s+|only\s+|just\s+)?"
                      + MONEY + r"(?P<after>[^.?!]{0,30})", t)
        if not m:
            continue
        amt = _n(m[1])
        after = m['after'].casefold()
        if re.match(r"\s*(?:a|an|per|/)\s*(?:day|night|week|month|year)\b", after) and o.per not in PERIODS:
            continue
        if re.match(r"\s*(?:[a-z]+\s+){0,2}(?:fee|charge|surcharge|deposit)\b|\s*(?:on\s+top|extra|more)\b", after) or \
                re.search(r"(?i)\b(?:added|adds?|adding|plus|extra)\b[^£$€]{0,25}$", t[:m.start(1)]):
            lab = re.match(r"\s*((?:[a-z]+\s+){0,2}(?:fee|charge|surcharge|deposit))", after)
            o.fees.append([lab[1].strip() if lab else 'extra charge', amt, 'once'])
            rec.notes.append(f"{o.name}'s {lab[1].strip() if lab else 'extra charge'} of {rec.cur}{_money(amt)}")
            continue
        if amt != o.price and not any(n.startswith(f"{o.name} at ") for n in rec.notes):
            rec.notes.append(f"{o.name} at {rec.cur}{_money(amt)} instead of {rec.cur}{_money(o.price)}")
            o.price = amt
    for o in rec.offers:
        m = re.search(rf"(?i)\b{re.escape(o.key)}\b[^.?!]{{0,30}}?\b(?:knock(?:s|ed)?|took|takes?|tak(?:en|ing)|cut|dropp?(?:ed|s)?|reduced?)\s+(?:it\s+by\s+|the\s+price\s+by\s+)?" + MONEY + r"\s*(?:off)?|"
                      rf"\b{re.escape(o.key)}\b[^.?!]{{0,30}}?\b(?:went|gone|go(?:es)?|put|raised|increased|added)\s+(?:up\s+)?(?:it\s+|the\s+price\s+)?(?:by\s+)?(?P<up>[£$€]\s?\d[\d,]*(?:\.\d+)?)\b", t)
        if m and (m[1] or m['up']):
            if m[1]:
                amt = _n(m[1])
                rec.notes.append(f"{rec.cur}{_money(amt)} off {o.name}")
                o.price = o.price - amt
            elif re.search(r"(?i)\b(?:up|raised|increased|added)\b", m[0]) and re.search(r"(?i)\bby\b|\bup\b", m[0]):
                amt = _n(re.sub(r"[£$€\s,]", '', m['up']))
                rec.notes.append(f"{rec.cur}{_money(amt)} more for {o.name}")
                o.price = o.price + amt
        m = re.search(rf"(?i)\b{re.escape(o.key)}\b[^.?!]{{0,40}}?\b(?:take|takes|need|needs|be|'ll\s+take|will\s+take)\s+(?:them\s+|him\s+|her\s+)?(?:about\s+|around\s+)?(?P<n>" + NUM + r"(?:\.\d+)?)\s+(?P<u>hours?|hrs?|days?|sessions?)\b", t)
        if m and o.qty is not None:
            new = (_n(m['n']), {'hrs': 'hour', 'hr': 'hour'}.get(m['u'].casefold(), m['u'].casefold().rstrip('s')))
            if new != o.qty:
                rec.notes.append(f"{o.name} taking {float(new[0]):g} {new[1]}s instead of {float(o.qty[0]):g}")
                o.qty = new
    if re.search(r"(?i)\b(?:discount|code|voucher|offer|promo(?:tion)?)\b[^.?!]{0,25}\b(?:expired|ended|gone|finished|over|doesn'?t\s+work|didn'?t\s+work|isn'?t\s+valid|invalid|no\s+longer)\b|\bno\s+(?:more\s+)?discount\b", t):
        for o in (named or rec.offers):
            if o.discount:
                rec.notes.append(f"no discount for {o.name}")
                o.discount = Fraction(0)
    # new opening hours: "Peak is now open until midnight", "Flex shuts at 8 these days", "Flex opens at 5am now"
    keys = [o.key for o in rec.offers]
    for o in rec.offers:
        for m in re.finditer(rf"(?i)\b{re.escape(o.key)}\b(?P<rest>[^.?!;]*)", t):
            rest = m['rest']
            cut = min([x.start() for k in keys if k != o.key for x in [re.search(rf"(?i)\b{re.escape(k)}\b", rest)] if x] or [len(rest)])
            rest = rest[:cut]
            new = _open_hours(rest)
            if new and new[0] is None:
                new = (o.hours[0] if o.hours and o.hours != (0, 24 * 60) else None, new[1])
            first = None if new else re.search(r"(?i)\bopens?\s+(?:at|from)\s+(?P<t>\d{1,2}(?::\d{2})?\s*(?:am|pm)?)", rest)
            if first:
                a = _clock(first['t'])
                new = (a, o.hours[1]) if o.hours and o.hours != (0, 24 * 60) else None
                if o.time is not None and o.time_verb.startswith('open'):
                    o.time = a
            if new and new != o.hours:
                o.hours = new
                if new[0] is not None and o.time is not None and o.time_verb.startswith('open'):
                    o.time = new[0]
                rec.notes.append(f"{o.name} open " + ('24 hours' if new == (0, 24 * 60) else
                                 (f"{_show_clock(new[0])} to " if new[0] is not None else 'until ') +
                                 ('midnight' if new[1] == 24 * 60 else _show_clock(new[1] % (24 * 60)))))
    # an option gone: "Hall B is booked", "Zip has sold out", "Sprig told me they're fully booked"
    for o in list(rec.offers):
        if re.search(rf"(?i)\b{re.escape(o.key)}\b[^.?!]{{0,40}}\b(?:(?:is|'s|has|have|are|'re|were|was)\s+(?:now\s+|just\s+|already\s+)?(?:fully\s+)?(?:booked(?:\s+up)?|sold\s+out|gone|full|unavailable|not\s+available|out|closed|no\s+longer\s+available)|"
                     rf"(?:isn'?t|aren'?t|is\s+not|are\s+not|wasn'?t)\s+(?:available|an\s+option|possible|on\s+offer|doing\s+it)|(?:can'?t|cannot|won'?t)\s+(?:do|make|take)\s+(?:it|us|me|that\s+day))\b", t):
            rec.offers.remove(o)
            rec.notes.append(f"{o.name} no longer available")
    for o in rec.offers:
        m = re.search(rf"(?i)\b{re.escape(o.key)}\b[^.?!]{{0,20}}\b(?:can\s+)?only\s+(?:do(?:es)?|works?|is\s+(?:free|available|open)|opens?)\s+(?P<d>[^.?!]+)", t)
        if m and _days_said(m['d']):
            o.days = _days_said(m['d'])
            rec.notes.append(f"{o.name} only {m['d'].split(' and ')[0].strip()}")
    m = re.search(r"(?i)\b(?:i|we)\s+(?:only\s+)?(?:need|want)\s+(?:it\s+(?:on\s+)?)?(?P<d>weekdays?|weekends?|(?:mon|tues|wednes|thurs|fri|satur|sun)days?)\b", t)
    if m:
        rec.days = _days_said(m['d'])
    # a limit lifted: "I don't drive" ... "my friend can drive me now"
    if rec.earliest and re.search(r"(?i)\b(?:can|could|will|'ll)\s+(?:now\s+)?(?:drive|take|give\s+(?:me|us)\s+a\s+lift|run)\s+(?:me|us)\b|\b(?:get|got|getting)\s+a\s+lift\b|"
                                  r"\b(?:i|we)\s+(?:can|could)\s+(?:now\s+)?(?:drive|get\s+there|make\s+it)\b|\btaxi\s+(?:is|'s)\s+(?:fine|ok|booked)\b", t):
        rec.notes.append(f"a way to get there before {_show_clock(rec.earliest[0])}")
        rec.earliest = None


# ----------------------------------------------------------------------------------------------------- solving

def _need_status(o, need):
    """True (meets), False (fails) or None (the option doesn't say)."""
    if need[0] == 'min':
        _, v, u, q, _said = need
        vals = [x for x in o.nums if x[1] == u and (not q or not x[2] or x[2] == q)]
        if u == 'seats' and not vals and o.capacity is not None:
            return o.capacity >= v
        if not vals:
            return None
        if q:
            exact = [x for x in vals if x[2] == q]
            vals = exact or vals
        elif len(vals) > 1:
            plain = [x for x in vals if not x[2] or x[2] in ('storage', 'memory')]
            vals = plain or vals
        return max(x[0] for x in vals) >= v
    words = need[1]
    hit = lambda fs: any(all(any(w[:5] in g for g in re.findall(r"[a-z]+", f)) for w in words[:2]) or
                         (len(words) >= 1 and any(w in f for w in words if len(w) > 4)) for f in fs)
    if hit(o.lacks):
        return False
    if hit(o.has):
        return True
    return None


def _units_in(h_n, h_u, per):
    """How many of `per` the horizon covers; a part used is paid in full for day, week and month hire."""
    days = h_n * DAYS_IN[h_u]
    if h_u in ('month', 'year') and per in ('day', 'night', 'week', 'fortnight'):
        return h_n * (12 if h_u == 'year' else 1) * PER_YEAR[per] / 12
    if per in ('day', 'night'):
        return Fraction(math.ceil(days)) if h_u in ('day', 'night', 'week', 'fortnight') else days
    if per in ('week', 'fortnight'):
        k = days / DAYS_IN[per]
        return Fraction(math.ceil(k - Fraction(1, 1000))) if h_u in ('day', 'night', 'week', 'fortnight') else k
    if per == 'month':
        if h_u == 'month':
            return h_n
        if h_u == 'year':
            return h_n * 12
        return Fraction(math.ceil(days / DAYS_IN['month'] - Fraction(1, 1000)))
    if per == 'year':
        return h_n / 12 if h_u == 'month' else days / 365
    return None


def _cost(rec, o, horizon=None, target=None):
    """(cost, working, basis label) for an option, or None when the facts given don't price it. With a horizon the
    whole stretch is costed; without one, rates over time are put on one period (`target`)."""
    cur = rec.cur
    h = horizon or rec.horizon
    parts = []
    per = o.per
    total = Fraction(0)
    label = 'in total'
    price = o.price * (1 - o.discount / 100) if o.discount else o.price
    disc = f" − {float(o.discount):g}% ({cur}{_money(o.price - price)})" if o.discount else ''
    if o.pack and not h:
        size, unit = o.pack
        if rec.need_units:
            k = math.ceil(Fraction(rec.need_units[0]) / size)
            return (price * k, f"{cur}{_money(price)}{disc} × {k} packs ({k * size} {unit}es)" if unit.endswith('sh') else f"{cur}{_money(price)}{disc} × {k} packs ({k * size} {unit}s)",
                    f"for {rec.need_units[0]} {unit}{'es' if unit.endswith('sh') else 's'}")
        return (price / size, f"{cur}{_money(price)}{disc} ÷ {size}", f"a {unit}")
    if per in ('kwh', 'unit', 'litre', 'gallon', 'm3', 'gb', 'mb', 'mile', 'km', 'kg', 'wash', 'load') and rec.usage and rec.usage[1] in (per, 'unit', 'kwh') :
        n_, u_, p_ = rec.usage
        if h:
            k = _units_in(h[0], h[1], p_) if p_ in PERIODS else None
            if k is None:
                return None
            label = f"over {_say_amount(h)}"
        else:
            k, label = Fraction(1), f"a {p_}"
        total = price * n_ * k
        parts.append(f"{cur}{_money(price)} × {float(n_):g} {'kWh' if per == 'kwh' else per} a {p_}" + (f" × {float(k):.4g}" if k != 1 else ''))
        for lab, amt, p in o.extras:
            m_ = _units_in(h[0], h[1], p) if h else PER_YEAR[p] / PER_YEAR[p_]
            total += amt * m_
            parts.append(f"{cur}{_money(amt)} {lab}" + (f" × {float(m_):.4g}" if m_ != 1 else ''))
        return (total, ' + '.join(parts), label)
    hours = o.qty[0] if o.qty and o.qty[1] == per else (Fraction(rec.window[1] - rec.window[0], 60) if per == 'hour' and rec.window else None)
    if hours is not None and per in ('hour', 'day', 'session', 'visit') and not o.times:
        job = price * hours
        how = f"{cur}{_money(price)}{disc} × {float(hours):g} {per}s"
        if rec.freq and rec.freq[1] in ('visit', 'time') and (h or rec.freq):
            k, _, p = rec.freq
            n = Fraction(round(k * _units_in(h[0], h[1], p))) if h else k
            return (job * n, how + f" × {float(n):.4g} visits", f"over {_say_amount(h)}" if h else f"a {p}")
        return (job, how, 'in total')
    if per == '' and rec.freq and rec.freq[1] in ('visit', 'time') and not o.times and h:
        k, _, p = rec.freq
        n = Fraction(round(k * _units_in(h[0], h[1], p)))
        return (price * n, f"{cur}{_money(price)}{disc} × {float(n):.4g} visits", f"over {_say_amount(h)}")
    if o.discount and per == '' and not o.times:
        total = price
        parts.append(f"{cur}{_money(o.price)}{disc}")
        for lab, amt, kind in o.fees:
            if kind == 'once':
                total += amt
                parts.append(f"{cur}{_money(amt)} {lab}")
        return (total, ' + '.join(parts), 'in total')
    if per == 'person' or (per in HEAD_UNITS):
        if rec.heads is None:
            return None
        total = o.price * rec.heads
        parts.append(f"{cur}{_money(o.price)} × {float(rec.heads):g} people")
        if rec.freq and rec.freq[1] in ('visit', 'time') and (h or target) and any(x.per not in ('person',) + HEAD_UNITS + ('',) for x in rec.offers):
            k, _, p = rec.freq
            n = Fraction(round(k * _units_in(h[0], h[1], p))) if h else k * PER_YEAR[p] / PER_YEAR[target]
            total = total * n
            if n != 1:
                parts[-1] += f" × {float(n):.4g}"
            label = f"over {_say_amount(h)}" if h else f"a {target}"
    elif per == '' and not o.times:
        total = o.price
        parts.append(f"{cur}{_money(o.price)}")
    elif h:
        label = f"over {_say_amount(h)}"
        if o.times:
            k, p = o.times
            n = _units_in(h[0], h[1], p)
            total = o.price * k * n
            parts.append(f"{cur}{_money(o.price)} × {float(k * n):.4g} visits")
        elif rec.freq and per in ('day', 'night', 'session', 'visit', 'hour') and rec.freq[1] in ('day', 'night', 'session', 'visit', 'hour', 'time'):
            k, u, p = rec.freq
            n = _units_in(h[0], h[1], p)
            total = o.price * k * n
            parts.append(f"{cur}{_money(o.price)} × {float(k):g} {u}s a {p} × {float(n):.4g}" if k >= 1 or (1 / k) != int(1 / k) else
                         f"{cur}{_money(o.price)} × {float(k * n):.3g} {u}s (every {int(1 / k)} {p}s)")
        elif per in PERIODS:
            n = _units_in(h[0], h[1], per)
            total = o.price * n
            parts.append(f"{cur}{_money(o.price)} a {per} × {float(n):.4g}")
        else:
            return None
    else:
        if not target:
            return None
        if o.contract and per == 'month' and getattr(rec, 'overall', False):
            target = 'month'
        label = f"a {target}"
        if o.times:
            k, p = o.times
            n = k * PER_YEAR[p] / PER_YEAR[target]
            total = o.price * n
            parts.append(f"{cur}{_money(o.price)} × {float(k):g} a {p}" + (f" × {float(PER_YEAR[p] / PER_YEAR[target]):.4g}" if p != target else ''))
        elif rec.freq and per in ('day', 'night', 'session', 'visit', 'hour') and rec.freq[1] in ('day', 'night', 'session', 'visit', 'hour', 'time'):
            k, u, p = rec.freq
            n = k * PER_YEAR[p] / PER_YEAR[target]
            total = o.price * n
            parts.append((f"{cur}{_money(o.price)} a {per if per != 'visit' else 'time'}, once a {p}" if k == 1 else f"{cur}{_money(o.price)} × {float(k):g} {u}s a {p}")
                         + (f" × {float(PER_YEAR[p] / PER_YEAR[target]):.4g}" if p != target else ''))
        elif per in PERIODS:
            n = PER_YEAR[per] / PER_YEAR[target]
            total = o.price * n
            parts.append(f"{cur}{_money(o.price)} a {per}" + (f" × {float(n):.4g}" if per != target else ''))
        else:
            return None
    if o.contract and per == 'month' and not o.times:
        if h:
            months = h[0] * DAYS_IN[h[1]] / DAYS_IN['month']
            exit_said = any(f[2] == 'exit' for x in rec.offers for f in x.fees)
            fixed_price = re.search(r"(?i)\bfixed\b", o.text) and not re.search(r"(?i)\bcontract|tied\s+in|minimum\s+term|tie-?in\b", o.text)
            if months < o.contract - Fraction(1, 100) and not exit_said and not fixed_price:
                total = o.price * o.contract
                parts = [f"{cur}{_money(o.price)} a month × {float(o.contract):g} (you're tied in for the whole {float(o.contract):g}-month contract)"]
        elif getattr(rec, 'overall', False):
            total = o.price * o.contract
            parts = [f"{cur}{_money(o.price)} × {float(o.contract):g} months"]
            label = 'over the contract'
    for lab, amt, kind in o.fees:
        if kind == 'once':
            if not h and label not in ('in total', 'over the contract'):
                if per in PERIODS and not h and target:
                    continue                          # a one-off fee beside a rate, with no stretch of time: left out of the rate
                return None
            total += amt
            parts.append(f"{cur}{_money(amt)} {lab}")
        elif kind == 'exit' and h and o.contract:
            months = h[0] * DAYS_IN[h[1]] / DAYS_IN['month']
            if months < o.contract - Fraction(1, 100):
                total += amt
                parts.append(f"{cur}{_money(amt)} to leave early (the contract is {float(o.contract):g} months)")
    for lab, amt, p in o.extras:
        if h:
            n = _units_in(h[0], h[1], p)
            total += amt * n
            parts.append(f"{cur}{_money(amt)} {lab} a {p} × {float(n):.4g}" if n != 1 else f"{cur}{_money(amt)} {lab}")
        elif target:
            n = PER_YEAR[p] / PER_YEAR[target]
            total += amt * n
            parts.append(f"{cur}{_money(amt)} {lab}" + (f" × {float(n):.4g}" if n != 1 else ''))
        else:
            return None
    return (total, ' + '.join(parts), label)


def _target(rec, offers):
    """The one period rates are put on when no horizon is given: the period of how often, else the longest
    period any price is quoted per (a week for day and week rates, a month for monthly ones)."""
    if rec.freq:
        return rec.freq[2]
    pers = [o.times[1] if o.times else o.per for o in offers if o.per in PERIODS or o.times]
    if not pers:
        return None
    order = ['day', 'night', 'week', 'fortnight', 'month', 'year']
    if len(set(pers)) == 1:
        return pers[0]
    top = max(pers, key=order.index)
    return 'week' if top in ('day', 'night', 'fortnight') and 'month' not in pers else top


def _all_costs(rec, offers, horizon=None):
    h = horizon or rec.horizon
    target = None if h else _target(rec, offers)
    got = [_cost(rec, o, h, target) for o in offers]
    if any(g is None for g in got):
        pers = {o.per for o in offers}
        if len(pers) == 1 and next(iter(pers)) not in PERIODS + ('', 'person', 'head') + tuple(HEAD_UNITS) \
                and not any(o.fees or o.extras or o.times for o in offers):
            # all priced per the same unit (an hour, a session): as many units either way, so the rate decides
            per = next(iter(pers))
            return [(o.price, f"{rec.cur}{_money(o.price)} an {per}" if per[0] in 'aeiou' or per == 'hour' else f"{rec.cur}{_money(o.price)} a {per}",
                     f"an {per}" if per[0] in 'aeiou' or per == 'hour' else f"a {per}") for o in offers]
        return None
    labels = {g[2] for g in got}
    if getattr(rec, 'overall', False) and 'over the contract' in labels and not h:
        if all(o.contract or o.per == '' for o in offers):
            return got
        return None
    if len(labels) > 1 and not h:
        return None                                   # a flat price against a rate, and no stretch of time to cost it over
    return got


@dataclass
class Result:
    rec: Record
    rows: list            # (offer, cost or None, working, label, reasons out)
    pick: Offer = None
    label: str = ''
    ask: str = ''
    reply: str = ''


def solve_record(rec):
    offers = rec.offers
    rows = []
    if rec.unknown_need:
        return None                                       # a need none of the options speaks to: the record can't judge it
    if any(re.search(r"(?i)" + MONEY + r"\s+for\s+(?:" + NUM + r"|a|an)\s+(?:hours?|sessions?|lessons?|classes|walks?|visits?|days?|nights?)\b", o.text) for o in offers):
        return None                                       # a price for a block of units: left to the reply in hand
    caps = [o.capacity for o in offers]
    if rec.heads is None and all(c is not None for c in caps) and len(set(caps)) > 1:
        return None                                       # sizes differ and how many isn't said: the reply asks
    opens = [o.time for o in offers if o.time_verb.startswith('open')]
    if len(opens) == len(offers) and len(set(opens)) > 1 and not rec.open_by and not rec.earliest:
        return None                                       # opening times differ and when the user goes isn't said
    costs = _all_costs(rec, offers)
    if costs is None:
        # the horizon or the head count is missing: ask only if it changes the pick
        if any(o.per in ('person',) for o in offers) and rec.heads is None:
            res = Result(rec=rec, rows=[], ask='how many people')
            res.reply = _ask_reply(rec, res.ask)
            return res
        picks = []
        for h in ((Fraction(1), 'month'), (Fraction(6), 'month'), (Fraction(24), 'month')):
            got = _all_costs(rec, offers, h)
            if got is None:
                picks = None
                break
            picks.append(min(range(len(offers)), key=lambda i: got[i][0]))
        if picks is None or not any(o.fees or o.extras or o.per in PERIODS or o.times for o in offers):
            return None                                   # what's missing is not how long (a count of units): left to the reply in hand
        if picks and len(set(picks)) == 1:
            costs = _all_costs(rec, offers, (Fraction(12), 'month'))
            rec.tail.append("You didn't say how long you'll keep it; I've worked it over a year, and the same one wins over a month or two years too.")
        else:
            res = Result(rec=rec, rows=[], ask='how long you need it for')
            res.reply = _ask_reply(rec, res.ask)
            return res
    for o, c in zip(offers, costs):
        out = []
        for nd in rec.needs:
            s = _need_status(o, nd)
            if s is False:
                out.append(_need_reason(o, nd))
        if o.capacity is not None and rec.heads is not None and o.capacity < rec.heads:
            out.append(f"it holds {o.capacity}, fewer than your {float(rec.heads):g} {rec.head_noun}")
        if rec.earliest and o.time is not None and o.time < rec.earliest[0]:
            out.append(f"it {o.time_verb} at {_show_clock(o.time)}, and you said {_you(rec.earliest[1])}")
        if getattr(rec, 'open_by', None) and o.time is not None and o.time_verb.startswith('open') and o.time > rec.open_by[0] and not o.hours:
            out.append(f"it opens at {_show_clock(o.time)}, after {_show_clock(rec.open_by[0])} when you want to be there")
        if getattr(rec, 'open_by', None) and o.hours and _shut_when(o.hours, rec.open_by):
            out.append(_shut_reason(o.hours, rec.open_by[0], rec.open_by[1]))
        elif rec.earliest and o.hours and o.hours[1] is not None and _open_at(o.hours, rec.earliest[0]) is False:
            out.append(f"it closes at {_show_clock(o.hours[1] % (24 * 60))}, and you said {_you(rec.earliest[1])}")
        if rec.window and o.until is not None and o.until < rec.window[1]:
            out.append(f"they can only stay until {_show_clock(o.until)}, and you need someone until {_show_clock(rec.window[1])}")
        if rec.by_day and o.avail and o.avail[0] > rec.by_day[0]:
            out.append(f"{_they(o)} {_you(o.avail[1])}, and you need it done {rec.by_day[1]}")
        if getattr(rec, 'days', None) and getattr(o, 'days', None) and not (o.days & rec.days):
            out.append(f"it's only {', '.join(d.title() for d in DAYNAMES if d in o.days)}, and you can only go {', '.join(d.title() for d in DAYNAMES if d in rec.days)}")
        if rec.cap:
            amt, per = rec.cap
            cost = c[0]
            if o.per in PERIODS and (not per or per == o.per):
                each = o.price + sum(x[1] * DAYS_IN[o.per] / DAYS_IN[x[2]] for x in o.extras)
                if each > amt:
                    out.append(f"{rec.cur}{_money(each)} a {o.per} is over your {rec.cur}{_money(amt)}" + (f" a {per}" if per else '') + " budget")
            elif (not per and c[2] in ('in total',) or (per and c[2] == f"a {per}")) or (not per and c[2].startswith('over')):
                if cost > amt:
                    out.append(f"{rec.cur}{_money(cost)} is over your {rec.cur}{_money(amt)} budget")
            elif not per and o.per == '' and o.price > amt:
                out.append(f"{rec.cur}{_money(o.price)} is over your {rec.cur}{_money(amt)} budget")
        rows.append((o, c[0], c[1], c[2], out))
    fit = [r for r in rows if not r[4]]
    res = Result(rec=rec, rows=rows, label=rows[0][3] if rows else '')
    if fit:
        fit.sort(key=lambda r: r[1])
        best = fit[0]
        if len(fit) > 1 and rec.prefs:
            liked = [r for r in fit if any(r[0].key.startswith(p[:4]) or p.startswith(r[0].key[:4]) for p in rec.prefs)]
            if liked and liked[0] is not best:
                best = liked[0]
        res.pick = best[0]
    res.reply = _reply(res)
    return res


def _they(o):
    return 'they'


def _need_reason(o, nd):
    if nd[0] == 'min':
        _, v, u, q, said = nd
        vals = [x for x in o.nums if x[1] == u]
        best = max(vals, key=lambda x: x[0]) if vals else None
        unit = u.upper() if u in ('gb', 'tb', 'mb', 'mp') else f" {u}"
        qual = (' ' + (q or best[2]).upper() if (q or best[2]) in ('ram',) else (' ' + (q or best[2])) if (q or best[2]) else '') if best else ''
        return f"it has only {float(best[0]):g}{unit}{qual}, and you need at least {float(v):g}{unit}"
    words = nd[1]
    lack = next((f for f in o.lacks if any(w[:5] in f for w in words)), ' '.join(words))
    said = nd[2]
    if re.search(r"(?i)\b(?:need|must|require)", said) or said == ' '.join(words):
        return f"it has no {lack}, which you need"
    return f"it has no {lack}, and you said {_you(said)}"


def _you(text):
    swap = {'i': 'you', 'we': 'you', 'my': 'your', 'our': 'your', "i'm": "you're", "we're": "you're", 'me': 'you', 'us': 'you', 'am': 'are'}
    return re.sub(r"(?i)\b(?:i'm|we're|i|we|my|our|me|us|am)\b", lambda m: swap[m[0].casefold()], text.strip(' .'))


def _ask_reply(rec, missing):
    names = ', '.join(o.name for o in rec.offers)
    if missing == 'how many people':
        pp = ', '.join(o.name for o in rec.offers if o.per in ('person',) + HEAD_UNITS) or names
        return f"How many people is it for? {pp} {'is' if ',' not in pp else 'are'} priced per person, so the head count decides which is cheaper."
    return (f"How long will you need it for? The one-off costs mean the answer changes with the time: {names} come out "
            f"in a different order over a month than over two years.")


def _reply(res):
    rec = res.rec
    cur = rec.cur
    lines = []
    for o, cost, how, label, out in res.rows:
        line = f"- {o.name}: " + (f"{how} = " if how != f"{cur}{_money(cost)}" else '') + f"{cur}{_money(cost)}" + (f" {label}" if label and label != 'in total' else '')
        if out:
            line += " — ruled out: " + '; '.join(out)
        lines.append(line)
    head = ''
    if rec.notes:
        head = 'With ' + '; '.join(dict.fromkeys(('a visit ' if n.startswith('every ') else '') + re.sub(r"\s+instead\s+of\s+.*$", '', n) for n in rec.notes)) + ':\n'
    fit = [r for r in res.rows if not r[4]]
    if res.pick is None:
        if not res.rows:
            return head + _ask_reply(rec, res.ask)
        money_only = lambda r: all('budget' in x for x in r[4])
        near = min(res.rows, key=lambda r: (not money_only(r), len(r[4]), r[1]))
        ways = []
        if re.search(r"(?i)\boptions?\b|\balternatives?\b|\bwhat\s+(?:can|could|should|do)\s+(?:we|i)\s+do\b|\bwhat\s+now\b|\bany\s+way\b", rec.turns[-1]):
            for r in sorted(res.rows, key=lambda r: (len(r[4]), r[1])):
                if len(r[4]) != 1:
                    continue
                why = r[4][0]
                cm = re.match(r"(?i)it holds (\d+), fewer than your (\d+) (\w+)", why)
                if 'budget' in why:
                    ways.append(f"- {r[0].name}: raise the budget to {cur}{_money(r[1])} ({cur}{_money(r[1] - rec.cap[0])} more)" if rec.cap else f"- {r[0].name}: {why}")
                elif cm:
                    ways.append(f"- {r[0].name}: cut the list to {cm[1]} {cm[3]} ({int(cm[2]) - int(cm[1])} fewer), at {cur}{_money(r[1])}")
                else:
                    ways.append(f"- {r[0].name}: only if you can work around this: {why}")
        extra = ("\nYour options:\n" + '\n'.join(ways) + "\nOr look for another place that fits everything.") if ways else ''
        return (head + f"None of them fits everything you said. The closest is **{near[0].name}** ({cur}{_money(near[1])}), "
                f"but {'; '.join(near[4])}.\n" + '\n'.join(lines) + extra + _tail(rec))
    best = next(r for r in res.rows if r[0] is res.pick)
    others = [r for r in fit if r is not best]
    if len(fit) == 1 and len(res.rows) > 1:
        why = "it's the only one that meets everything you need"
    elif others and min(r[1] for r in others) < best[1]:
        cheaper = min(others, key=lambda r: r[1])
        why = f"both fit, and you said you prefer it, though it costs {cur}{_money(best[1] - cheaper[1])} more than {cheaper[0].name}"
    elif others and min(r[1] for r in others) == best[1]:
        why = "they cost the same, so either works"
    elif others:
        nxt = min(others, key=lambda r: r[1])
        checked = rec.needs or rec.cap or rec.earliest or any(r[4] for r in res.rows)
        why = (f"it's the cheapest that fits, {cur}{_money(nxt[1] - best[1])} less than {nxt[0].name}" if checked
               else f"it's cheaper, by {cur}{_money(nxt[1] - best[1])}" + (f" {best[3]}" if best[3] != 'in total' else ''))
    else:
        why = "it's the only option"
    met = []
    for nd in rec.needs:
        if _need_status(res.pick, nd) is True:
            met.append(nd[2] if nd[0] == 'feature' else f"{nd[1]:g}{nd[2].upper() if nd[2] in ('gb', 'tb') else ' ' + nd[2]}+")
    unknown = [nd for nd in rec.needs if _need_status(res.pick, nd) is None]
    if res.pick.capacity is not None and rec.heads is not None:
        met.append(f"holds {res.pick.capacity}, enough for {float(rec.heads):g}")
    if rec.cap:
        met.append(f"within your {cur}{_money(rec.cap[0])} budget")
    tail = ''
    if met:
        tail += f"\nIt meets what you said: {'; '.join(_you(m) for m in met)}."
    if unknown:
        tail += f"\nYou didn't say whether {res.pick.name} has {', '.join(dict.fromkeys(_feature_name(rec, nd) for nd in unknown))}, so check that before you book."
    for nm, cond in rec.free:
        nm_ = nm[:1].upper() + nm[1:]
        tail += (f"\n{nm_} is free, but {_you(cond)}: it only works out cheaper if that comes to less than {cur}{_money(best[1])}" + (f" {best[3]}" if best[3] != 'in total' else '') + "."
                 if cond else f"\n{nm_} is free, so if it suits you it beats both.")
    if rec.split and rec.heads:
        tail += f"\nSplit evenly between {float(rec.heads):g}, that's {cur}{_money(Fraction(round(best[1] / rec.heads * 100), 100))} each."
    return head + f"I'd choose {res.pick.name} ({cur}{_money(best[1])}{'' if best[3] == 'in total' else ' ' + best[3]}): {why}.\n" + '\n'.join(lines) + tail + _tail(rec)


def _tail(rec):
    return ('\n' + ' '.join(rec.tail)) if rec.tail else ''


def _feature_name(rec, nd):
    """The feature a need asks for, as the options name it: "wheelchair" -> "wheelchair access"."""
    for o in rec.offers:
        for f in o.has + o.lacks:
            if any(w[:5] in f for w in nd[1]):
                return f
    return ' '.join(nd[1])


# --------------------------------------------------------------------------------------- questions on the choice

def _why_reply(res, latest):
    """ "why not Hall A?", "explain why the other two are out", "what about Core?": answered from the same record."""
    low = latest.casefold()
    asked = [r for r in res.rows if re.search(rf"\b{re.escape(r[0].key)}\b", low)]
    if not asked and re.search(r"(?i)\b(?:others?|the\s+rest|other\s+(?:one|two|three|ones|options)|them)\b", latest):
        asked = [r for r in res.rows if r[0] is not res.pick]
    if not asked:
        return None
    cur = res.rec.cur
    out = []
    for o, cost, how, label, why in asked:
        if o is res.pick:
            out.append(f"{o.name} is the one I'd choose: {how} = {cur}{_money(cost)}.")
        elif why:
            out.append(f"{o.name} is out because {'; and '.join(why)}.")
        else:
            best = next(r for r in res.rows if r[0] is res.pick) if res.pick else None
            diff = (cost - best[1]) if best else None
            out.append(f"{o.name} fits, but it costs {cur}{_money(cost)} ({how})" + (f", {cur}{_money(diff)} more than {res.pick.name}." if diff and diff > 0 else '.'))
    if res.pick is not None and not any(r[0] is res.pick for r in asked):
        best = next(r for r in res.rows if r[0] is res.pick)
        out.append(f"That leaves **{res.pick.name}** ({cur}{_money(best[1])}) as the pick.")
    return '\n'.join(out)


def solve(messages):
    """dict(route, response, pick) for the latest turn of a comparison, or None."""
    try:
        rec = read(messages)
    except Exception:
        return None
    if rec is None:
        return None
    res = solve_record(rec)
    if res is None or not getattr(res, 'reply', None):
        return None
    latest = rec.turns[-1]
    text = res.reply
    fq = re.search(r"(?i)\b(?:is|are)\s+(?:the|that|their|its)\s+(?P<f>[\w -]{2,25}?)\s+(?:fee\s+|charge\s+|cost\s+)?(?:only\s+)?(?:once|one-?off|a\s+one-?off|paid\s+once|monthly|every\s+(?:month|year)|yearly|annual|each\s+(?:month|year)|refundable)\b", latest)
    if fq and len(rec.turns) > 1:
        word = re.sub(r"(?i)\s*(?:fee|charge)$", '', fq['f'].strip()).casefold()
        hit = [(o, f) for o in rec.offers for f in o.fees if word.split()[-1] in f[0].casefold()]
        if hit:
            o, f = hit[0]
            said_once = re.search(r"(?i)\b(?:one-?off|once|upfront|up\s+front|to\s+join)\b", o.text)
            lab = f[0] if f[0] not in ('extra', 'upfront') else 'fee'
            lab = lab if re.search(r"(?i)\b(?:fee|charge|deposit|cost)\b", lab) else lab + ' fee'
            text = (f"{'Yes: ' if said_once else ''}{o.name}'s {lab} of {rec.cur}{_money(f[1])} is "
                    + ("paid once, at the start" if said_once else "normally paid once, when you join; you didn't say it repeats")
                    + ", so I've counted it once in the totals." + ("" if said_once else " Check with them that it isn't charged again each year.")
                    + "\n\n" + res.reply)
    if len(rec.turns) > 1 and re.search(r"(?i)^\s*(?:and\s+|but\s+|so\s+)?(?:why|how\s+come|explain|what\s+about|what'?s\s+wrong\s+with)\b|\bwhy\s+(?:not|is|are|did)\b|\bexplain\b", latest):
        why = _why_reply(res, latest)
        if why:
            text = why
    known = {o.price for o in rec.offers} | {f[1] for o in rec.offers for f in o.fees} | {x[1] for o in rec.offers for x in o.extras}
    if rec.cap:
        known.add(rec.cap[0])
    noted = ' '.join(rec.notes)
    stale = [a_ for a_ in (_n(x) for x in re.findall(MONEY, latest)) if a_ not in known and _money(a_) not in noted and
             not re.search(r"(?i)\bnot\s+[£$€]\s?" + re.escape(_money(a_)).replace(r'\.00', ''), latest)]
    worked = bool(rec.horizon or rec.freq or rec.heads is not None or any(o.fees or o.extras or o.times or o.per not in ('',) for o in rec.offers))
    return dict(route='chat/offer-solver', response=text, pick=res.pick.name if res.pick else None,
                ruled_out={r[0].name: r[4] for r in res.rows if r[4]}, sources=[], asked=res.ask, worked=worked,
                changed=bool(rec.notes), cap=rec.cap, stale=bool(stale), days=bool(rec.by_day and any(o.avail for o in rec.offers)))
