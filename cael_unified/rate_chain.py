"""Everyday calculations read as quantities with units, then chained by units (non-neural, exact arithmetic).

"I drive 34 miles a day, 5 days a week; the car does 45 miles per gallon and fuel is £6.80 a gallon. What's that a
week?" holds four quantities: mile/day, day/week, mile/gallon and money/gallon. The asked unit is money/week. Every
way of multiplying or dividing all the quantities is tried, and the one whose units cancel to the asked unit is the
answer. If two different ways give different numbers, nothing is answered: the reading is not certain.

The same reading covers:
- splitting a bill N ways with a tip;
- scaling a recipe, and the most a short ingredient allows;
- totals over a contract term ("£28 a month for 18 months").
Nothing here looks a phrase up: the units decide.
"""
from fractions import Fraction
from itertools import product
import math
import re

WORDS = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
         'eleven': 11, 'twelve': 12, 'a couple of': 2, 'half': Fraction(1, 2), 'twice': 2}
NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|" + '|'.join(sorted((w for w in WORDS if w != 'twice'), key=len, reverse=True))
MONEY = r"[£$€]"

# unit words to one name; a measure keeps its own name, anything else is a counted noun (singular)
ALIAS = {
    'mile': 'mile', 'miles': 'mile', 'mi': 'mile', 'km': 'km', 'kms': 'km', 'kilometre': 'km', 'kilometres': 'km',
    'kilometer': 'km', 'kilometers': 'km', 'm': 'm', 'metre': 'm', 'metres': 'm', 'meter': 'm', 'meters': 'm',
    'cm': 'cm', 'ft': 'ft', 'foot': 'ft', 'feet': 'ft', 'gallon': 'gallon', 'gallons': 'gallon', 'litre': 'litre',
    'litres': 'litre', 'liter': 'litre', 'liters': 'litre', 'l': 'litre', 'g': 'g', 'gram': 'g', 'grams': 'g',
    'kg': 'kg', 'kilo': 'kg', 'kilos': 'kg', 'ml': 'ml', 'hour': 'hour', 'hours': 'hour', 'hr': 'hour', 'hrs': 'hour',
    'minute': 'minute', 'minutes': 'minute', 'min': 'minute', 'mins': 'minute', 'day': 'day', 'days': 'day',
    'week': 'week', 'weeks': 'week', 'month': 'month', 'months': 'month', 'year': 'year', 'years': 'year',
    'night': 'night', 'nights': 'night', 'mpg': None, 'kwh': 'kwh',
}
MEASURES = {'mile', 'km', 'm', 'cm', 'ft', 'gallon', 'litre', 'g', 'kg', 'ml', 'hour', 'minute', 'day', 'week',
            'month', 'year', 'night', 'kwh', 'money', 'm2'}
WHOLE = re.compile(r"^(?:tin|can|pot|pack|packet|bag|box|roll|bottle|jar|sheet|tile|plank|panel|bus|coach|car|trip|"
                   r"table|tray|batch|load|carton|tub|sack|pallet|ticket|pizza|cake)$")
CALENDAR = [('week', 'day', 7), ('year', 'day', 365), ('year', 'month', 12), ('year', 'week', 52), ('month', 'week', Fraction(52, 12)),
            ('day', 'hour', 24), ('month', 'day', 30)]
CONVERT = [('litre', 'ml', 1000), ('kg', 'g', 1000), ('m', 'cm', 100), ('km', 'm', 1000), ('hour', 'minute', 60),
           ('gallon', 'litre', Fraction(454609, 100000)), ('mile', 'km', Fraction(1609344, 1000000))]   # a UK gallon; a mile
TIME_PER = {'week': {'day': 7}, 'month': {'week': Fraction(52, 12), 'day': Fraction(365, 12)}, 'year': {'month': 12, 'week': 52, 'day': 365}}


def number(text):
    t = text.lower().strip()
    if t in WORDS:
        return Fraction(WORDS[t])
    return Fraction(t.replace(',', ''))


def unit_name(word):
    w = word.lower().strip('. ')
    if w in ALIAS:
        return ALIAS[w]
    if w.endswith('ies') and len(w) > 4:
        return w[:-3] + 'y'
    if re.search(r"(?:ches|shes|sses|xes)$", w):
        return w[:-2]
    if w.endswith('s') and not w.endswith('ss') and len(w) > 3:
        return w[:-1]
    return w


class Q:
    """A quantity: value with units {name: power}, and the words it came from."""
    def __init__(self, value, units, text, start):
        self.value, self.units, self.text, self.start = Fraction(value), dict(units), text, start

    def __repr__(self):
        return f"Q({float(self.value):g} {self.units} '{self.text}')"


_UNIT = r"(?:square\s+(?:metres?|meters?|feet|foot)|sq\.?\s*m|m2|m²|[a-z]+(?:\s+of\s+[a-z]+)?)"
_PER = r"(?:(?:\s+(?:a|an|per|each|every)\s+|\s*/\s*)(?P<den>[a-z]+)\b)?"


def quantities(text):
    """Every quantity in the text with its units."""
    out, used = [], []
    low = text.lower()

    def taken(a, b):
        return any(a < e and b > s for s, e in used)

    # "4m by 2.5m (each)": an area
    for m in re.finditer(rf"\b(?P<a>{NUM})\s*(?P<u1>m|metres?|meters?|ft|feet|cm)\s*(?:by|x|×)\s*(?P<b>{NUM})\s*(?P<u2>m|metres?|meters?|ft|feet|cm)\b(?P<each>\s+each)?", low):
        u = unit_name(m['u1'])
        units = {u: 2}
        if m['each']:
            units['each'] = -1
        out.append(Q(number(m['a']) * number(m['b']), units, m[0], m.start()))
        used.append(m.span())
    # "one tin covers 12 square metres", "a tank does 400 miles": so much per one thing
    for m in re.finditer(rf"\b(?:one|a|an|each|every|1)\s+(?P<thing>[a-z]+)(?:\s+of\s+[a-z]+)?\s+(?:covers|does|makes|serves|lasts|holds|feeds|fills|gives|gets\s+you)\s+"
                         rf"(?:about\s+|around\s+|roughly\s+)?(?P<n>{NUM})\s*(?P<u>{_UNIT})", low):
        u = 'm2' if re.match(r"square|sq|m2|m²", m['u']) else unit_name(m['u'].split()[0])
        units = {'m': 2} if u == 'm2' else {u: 1}
        units[unit_name(m['thing'])] = units.get(unit_name(m['thing']), 0) - 1
        out.append(Q(number(m['n']), units, m[0], m.start()))
        used.append(m.span())
    # "each panel is 1.8 metres wide": a size per thing
    for m in re.finditer(rf"\b(?:each|every|one|a)\s+(?P<thing>[a-z]+)\s+(?:is|measures|covers|weighs|holds)\s+(?:about\s+)?(?P<n>{NUM})\s*(?P<u>[a-z]+)\b", low):
        if taken(*m.span()) or unit_name(m['u']) not in MEASURES:
            continue
        out.append(Q(number(m['n']), {unit_name(m['u']): 1, unit_name(m['thing']): -1}, m[0], m.start()))
        used.append(m.span())
    # "each panel needs 0.5 litres of stain": an amount per counted thing
    for m in re.finditer(rf"\beach\s+(?P<thing>[a-z]+)\s+(?:needs|takes|uses|requires|gets|holds|is|weighs|contains|has)\s+(?:about\s+|around\s+)?(?P<n>{NUM})\s*"
                         rf"(?P<u>litres?|liters?|l|ml|kg|g|m|metres?|meters?|rolls?|tins?|bags?|coats?|hours?|minutes?)\b", low):
        if taken(*m.span()):
            continue
        out.append(Q(number(m['n']), {unit_name(m['u']): 1, unit_name(m['thing']): -1}, m[0], m.start()))
        used.append(m.span())
    # "a 2.5 litre tin is £19": what one container holds, and its price
    for m in re.finditer(rf"\b(?:a|one|each)\s+(?P<n>{NUM})\s*(?P<u>litres?|liters?|l|ml|kg|g|m|metres?|meters?)\s+(?P<c>tin|tub|bag|pot|can|bottle|roll|box|pack|sack|tube|carton)s?\b"
                         rf"(?:\s+(?:is|costs|=|at|for)\s+(?P<cur>[£$€])\s?(?P<p>\d[\d,]*(?:\.\d+)?))?", low):
        if taken(*m.span()):
            continue
        out.append(Q(number(m['n']), {unit_name(m['u']): 1, unit_name(m['c']): -1}, f"a {m['n']} {m['u']} {m['c']}", m.start()))
        if m['p']:
            out.append(Q(number(m['p']), {'money': 1, unit_name(m['c']): -1}, f"{m['cur']}{m['p']} a {m['c']}", m.start('cur')))
        used.append(m.span())
    # "5 bottles a day of 150ml each": the size of each counted thing, said after it
    for m in re.finditer(rf"\b(?P<k>{NUM})\s+(?P<thing>[a-z]+)\s+(?:a|per|each|every)\s+(?P<per>day|week|month)\s+of\s+(?P<n>{NUM})\s*(?P<u>ml|l|litres?|g|kg|oz)\s+each\b", low):
        out.append(Q(number(m['n']), {unit_name(m['u']): 1, unit_name(m['thing']): -1}, f"{m['n']}{m['u']} each {unit_name(m['thing'])}", m.start('n')))
        used.append((m.start('n'), m.end()))
    # "panels are £32 each", "tickets cost £12 each": a price per thing
    for m in re.finditer(rf"\b(?P<thing>[a-z]+)\s+(?:are|is|cost|costs|at)\s+(?P<cur>{MONEY})\s?(?P<n>\d[\d,]*(?:\.\d+)?)\s+(?:each|apiece|a\s+piece)\b(?!\s+(?!and\b|but\b|or\b|so\b|for\b|if\b|with\b|plus\b)[a-z])", text, re.I):
        if taken(*m.span()):
            continue
        out.append(Q(number(m['n']), {'money': 1, unit_name(m['thing'].lower()): -1}, m[0], m.start()))
        used.append(m.span())
        k = re.search(rf"\b(?P<k>{NUM})\s+$", text[:m.start()], re.I)
        if k and not taken(k.start(), m.start()):
            out.append(Q(number(k['k']), {unit_name(m['thing'].lower()): 1}, f"{k['k']} {m['thing']}", k.start()))
            used.append((k.start(), m.start()))
    # a price said with how often: "a £3.40 coffee every weekday", "£6 on lunch every workday", "£2 a day"
    for m in re.finditer(rf"(?P<cur>{MONEY})\s?(?P<n>\d[\d,]*(?:\.\d+)?)\b(?:\s+(?:on\s+)?[a-z]+){{0,4}}?\s+(?:every|each)\s+"
                         rf"(?P<p>weekday|workday|working\s+day|school\s+day|day|morning|night|evening|week|month|year)\b", text, re.I):
        if taken(*m.span()):
            continue
        p = m['p'].lower()
        per = 'day' if p in ('weekday', 'workday', 'working day', 'school day', 'morning', 'night', 'evening') else p
        out.append(Q(number(m['n']), {'money': 1, per: -1}, m[0], m.start()))
        used.append(m.span())
        if p in ('weekday', 'workday', 'working day'):
            out.append(Q(5, {'day': 1, 'week': -1}, f"5 {p}s a week", m.end()))
        elif p == 'school day':
            out.append(Q(190, {'day': 1, 'year': -1}, "190 school days a year", m.end()))
    # money: "£6.80 a gallon", "£148"
    for m in re.finditer(rf"(?P<cur>{MONEY})\s?(?P<n>\d[\d,]*(?:\.\d+)?){_PER}", text, re.I):
        if taken(*m.span()):
            continue
        units = {'money': 1}
        den = m['den'] and unit_name(m['den'])
        if den and den not in ('the', 'and', 'or', 'for', 'with', 'tip', 'in', 'on', 'to', 'which', 'but'):
            units[den] = -1
            span = m.span()
        else:
            span = (m.start(), m.end('n'))
        out.append(Q(number(m['n']), units, text[span[0]:span[1]], m.start()))
        used.append(span)
    # "34 miles a day", "45 miles per gallon", "5 days a week", "4 walls", "18 months"
    for m in re.finditer(rf"\b(?P<n>{NUM})\s*(?P<u>square\s+(?:metres?|meters?)|sq\.?\s*m\b|m2\b|m²|mpg\b|[a-z]+)(?:\s+of\s+(?P<of>[a-z]+))?{_PER}", low):
        if taken(*m.span()) or (m.start() > 0 and low[m.start() - 1] in '£$€.'):
            continue
        raw = m['u']
        if raw in ('and', 'or', 'of', 'to', 'for', 'the', 'a', 'an', 'in', 'on', 'at', 'is', 'are', 'pm', 'am', 'percent', 'people', 'us', 'more', 'each', 'per', 'by', 'x', 'p'):
            continue
        if raw == 'mpg':
            units = {'mile': 1, 'gallon': -1}
        elif re.match(r"square|sq|m2|m²", raw):
            units = {'m': 2}
        else:
            units = {unit_name(raw): 1}
        den = m['den'] and unit_name(m['den'])
        if den and den not in ('the', 'and', 'or', 'for', 'with', 'in', 'on', 'to', 'which', 'but', 'so', 'week' if raw == 'mpg' else '#'):
            if den in units:
                continue
            units[den] = units.get(den, 0) - 1
        elif raw == 'mpg':
            pass
        out.append(Q(number(m['n']), units, m[0].strip(), m.start()))
        used.append(m.span())
    # pence: "28p per kWh"
    for m in re.finditer(rf"\b(?P<n>\d+(?:\.\d+)?)p\b{_PER}", low):
        if taken(*m.span()):
            continue
        units = {'money': 1}
        if m['den']:
            units[unit_name(m['den'])] = -1
        out.append(Q(number(m['n']) / 100, units, m[0], m.start()))
        used.append(m.span())
    out = [q for q in out if not (len(q.units) == 1 and list(q.units)[0] in ('need', 'p'))]
    if re.search(r"\beach\s+way\b", low) and re.search(r"\b(?:return|round)\s+trip\b|\bthere\s+and\s+back\b|\bboth\s+ways\b", low):
        out.append(Q(2, {'way': 1}, 'there and back = 2 ways', 10 ** 6 - 1))   # "240 miles each way", a return trip
    out.sort(key=lambda q: q.start)
    for q in out:
        _text_before[id(q)] = low[:q.start]
    return out


_text_before = {}


def _resolve_each(qs):
    """"4m by 2.5m each" with "4 walls": each is a wall."""
    counts = [q for q in qs if len(q.units) == 1 and list(q.units.values())[0] == 1 and list(q.units)[0] not in MEASURES]
    for q in qs:
        if 'each' in q.units:
            if len(counts) > 1:
                # "walls are 4m by 2.5m each": the counted thing named before the size
                before = q.text and _text_before.get(id(q), '')
                named = [c for c in counts if re.search(rf"\b{re.escape(list(c.units)[0])}s?\b", before)]
                counts = named
            if len(counts) != 1:
                return None
            q.units[list(counts[0].units)[0]] = q.units.pop('each')
    return qs


def _combine(qs, powers):
    value, units = Fraction(1), {}
    for q, p in zip(qs, powers):
        if p == 0:
            continue
        value = value * (q.value if p > 0 else 1 / q.value)
        for u, k in q.units.items():
            units[u] = units.get(u, 0) + k * p
    return value, {u: k for u, k in units.items() if k}


def _repeat_noun(word):
    """A noun the dictionary defines as a layer or one more go ("coat": a thin layer; "time": an instance)."""
    try:
        from . import dictionary
        senses = dictionary.senses(word, 'noun')[0] or []
    except Exception:
        return False
    return any(re.match(r"(?:an?\s+)?(?:thin\s+|single\s+)?(?:layer|coating|instance|occasion|repetition|event\s+repeated)\b", s_[1].strip())
               for s_ in senses[:6])


def asked_units(text, qs):
    """The units the question asks for, or None."""
    low = text.lower()
    many = re.search(r"\bhow\s+many\s+(?P<u>[a-z]+)", low)
    target = {}
    if many:
        target[unit_name(many['u'])] = 1
    elif re.search(r"\b(?:cost|costs|spend|spending|how\s+much|price|total|pay|what'?s\s+that|what\s+is\s+that|work\s+out\s+at|come\s+to)\b", low) \
            and any('money' in q.units for q in qs):
        target['money'] = 1
    else:
        return None
    per = re.search(r"\b(?:a|per|each|every)\s+(?P<p>week|month|year|day)\b(?=[^.!?]*\?|[^.!?]*$)|\b(?P<ly>weekly|monthly|yearly|daily)\b", low[low.rfind('.', 0, max(low.rfind('?'), 0)) + 1:] if '?' in low else low)
    if per:
        p = per['p'] or {'weekly': 'week', 'monthly': 'month', 'yearly': 'year', 'daily': 'day'}[per['ly']]
        target[p] = -1
    return target


def chain(text):
    """(value, target units, working, quantities used) or None."""
    qs = quantities(text)
    if not qs or len(qs) > 7 or (len(qs) == 1 and not any(v < 0 for v in qs[0].units.values())):
        return None                                   # one bare amount is not a calculation
    qs = _resolve_each(qs)
    if not qs:
        return None
    target = asked_units(text, qs)
    if not target or not any(v < 0 for q in qs for v in q.units.values()):
        return None                                   # no rate anywhere: plain counting, not a chain of units
    if 'money' not in target:
        qs = [q for q in qs if 'money' not in q.units]     # a price takes no part in a count; the cost line uses it
        if not qs:
            return None
    # a count said once and nowhere else ("two coats") multiplies: it is a number of times, not a unit to cancel
    every = [u for q in qs for u in q.units]
    for q in qs:
        if len(q.units) == 1:
            (u, k), = q.units.items()
            if k == 1 and u not in MEASURES and every.count(u) == 1 and u not in target and _repeat_noun(u):
                q.units = {}
    found = {}
    for powers in (product((1, -1), repeat=len(qs)) if len(qs) > 1 else ()):
        if any(p < 0 and not q.units for q, p in zip(qs, powers)):
            continue                                  # a number of times multiplies, never divides
        value, units = _combine(qs, powers)
        if units == target:
            found.setdefault(value, powers)
    if not found:
        # one calendar step the user didn't say ("3 miles a day" -> a week): the calendar's own, and said as assumed
        steps = [Q(n, {small: 1, big: -1}, f"assuming {_fmt(n)} {small}s a {big}", 10 ** 6) for big, small, n in CALENDAR] + \
                [Q(n, {small: 1, big: -1}, f"{_fmt(n)} {small} = 1 {big}", 10 ** 6 + 1) for big, small, n in CONVERT]
        tries = [[e] for e in steps] + [[a, b] for i, a in enumerate(steps) for b in steps[i + 1:]
                                        if (a.start == 10 ** 6) != (b.start == 10 ** 6)]   # one calendar + one measure step
        for extra in tries:
            for powers in product((1, -1), repeat=len(qs) + len(extra)):
                if any(p < 0 and not q.units for q, p in zip(qs, powers)):
                    continue
                value, units = _combine(qs + extra, powers)
                if units == target:
                    found.setdefault(value, powers)
                    qs_ext = qs + extra
            if found:
                if len(found) != 1:
                    return None
                (value, powers), = found.items()
                return value, target, powers, qs_ext
    if len(found) != 1:
        return None
    (value, powers), = found.items()
    return value, target, powers, qs


def _plural_of(word, n):
    if n == 1 or re.fullmatch(r"(?:kg|g|mg|ml|l|km|m|cm|mm|mph|kwh|mpg|lb|oz|ft)", word, re.I):
        return word                                   # a unit symbol has no plural: "7.2 kg"
    if re.search(r"(?:s|x|z|ch|sh)$", word):
        return word + 'es'
    if re.search(r"[^aeiou]y$", word):
        return word[:-1] + 'ies'
    return word + 's'


def _fmt(x, money=False):
    if money:
        return f"£{float(x):,.2f}"
    f = float(x)
    return f"{f:,.0f}" if f == int(f) else f"{f:,.2f}".rstrip('0').rstrip('.')


def chain_reply(text):
    got = chain(text)
    if not got:
        return None
    value, target, powers, qs = got
    money = 'money' in target
    cur = (re.search(MONEY, text) or [None])[0] or '£'
    names = [u for u in target if u != 'money' and target[u] < 0]
    per = f" a {names[0]}" if names else ''
    steps = ' × '.join(_fmt(q.value) for q, p in zip(qs, powers) if p > 0)
    divs = ''.join(f" ÷ {_fmt(q.value)}" for q, p in zip(qs, powers) if p < 0)
    thing = next((u for u in target if target[u] > 0 and u != 'money'), None)
    shown = _fmt(value, money).replace('£', cur)
    note = ''
    cost_line = ''
    if thing and WHOLE.match(thing) and value != int(value):
        whole = math.ceil(value)
        note = f" ({_fmt(value)} worked out, rounded up because you can't buy part of a {thing})"
        shown = f"{whole} {_plural_of(thing, whole)}"
    elif thing:
        shown = f"{shown} {_plural_of(thing, value)}"
    if thing and re.search(r"(?i)\bhow\s+much\b|\bcost\b|\bprice\b", text):
        price = next((q for q in qs if q.units == {'money': 1, thing: -1}), None)
        if price is None:
            m = re.search(rf"(?i)\b(?:costs?|is|at|for)\s+(?P<cur>{MONEY})\s?(?P<p>\d[\d,]*(?:\.\d+)?)", text)
            price = Q(number(m['p']), {'money': 1, thing: -1}, m[0], 0) if m else None
        if price is not None:
            n = math.ceil(value) if WHOLE.match(thing) else value
            cost_line = f"\n\nCost: {_fmt(n)} × {cur}{float(price.value):,.2f} = **{cur}{float(n * price.value):,.2f}**."
    used = '; '.join(q.text for q in qs)
    return (f"**{shown}{per}**{note}.\n\nWorking: {steps}{divs} = {_fmt(value)}"
            f"\n(from {used}){cost_line}")


# ------------------------------------------------------------------ splitting a bill
_HEADS = re.compile(rf"\b(?P<n>{NUM})\s+(?:of\s+us|people|persons|friends|adults|ways)\b|\bbetween\s+(?P<b>{NUM})\b|\bsplit\s+(?P<w>{NUM})\s+ways\b", re.I)


def split_reply(text, asked=True):
    low = text.lower()
    if asked and not re.search(r"\b(?:each|per\s+person|a\s+head|per\s+head|apiece|each\s+person)\b", low):
        return None
    heads = _HEADS.search(low)
    money = [m for m in re.finditer(rf"{MONEY}\s?(\d[\d,]*(?:\.\d+)?)", text)]
    if not heads or len(money) != 1:
        return None
    n = number(heads['n'] or heads['b'] or heads['w'])
    total = number(money[0][1])
    tip = re.search(r"(\d+(?:\.\d+)?)\s*%\s*(?:tip|service|gratuity)?|\b(\d+(?:\.\d+)?)\s+per\s*cent\b", low)
    cur = money[0][0][0]
    if tip:
        rate = Fraction(tip[1] or tip[2]) / 100
        full = total * (1 + rate)
        each = full / n
        return dict(value=each, total=full, heads=n, cur=cur,
                    text=f"**{cur}{float(each):,.2f} each.**\n\nWorking: {cur}{float(total):,.2f} + {_fmt(rate * 100)}% tip "
                         f"({cur}{float(total * rate):,.2f}) = {cur}{float(full):,.2f}; ÷ {_fmt(n)} people = {cur}{float(each):,.2f} each.")
    each = total / n
    return dict(value=each, total=total, heads=n, cur=cur,
                text=f"**{cur}{float(each):,.2f} each.**\n\nWorking: {cur}{float(total):,.2f} ÷ {_fmt(n)} people = {cur}{float(each):,.2f} each.")


def split_followup(previous, text):
    """"one person had already paid £20 towards it": that person owes their share less what they paid. "two more
    friends want to come": the same total over more people."""
    got = split_reply(previous) or (split_reply(previous, asked=False)
                                    if re.search(r"(?i)\beach\b|\bper\s+(?:person|head)\b|\bsplit\b", text) else None)
    more = re.search(rf"\b(?P<n>{NUM})\s+(?:more|extra|other)\s+(?:people|friends|of\s+us|guests|adults)?|\b(?P<l>{NUM})\s+(?:people|friends|of\s+us)\s+(?:dropped|can'?t|aren'?t|pulled)", text, re.I)
    now = re.search(rf"\b(?:just|only|now|so)\s+(?P<k>{NUM})\s+(?:paying|of\s+us|people|left|splitting|sharing|now\b|(?=[,.;?!]|$))|\b(?P<j>{NUM})\s+(?:paying|splitting\s+it|sharing\s+it)\b", text, re.I)
    if got and now and not more:
        n = number(now['k'] or now['j'])          # "it's just 4 paying": the new head count itself
        each = got['total'] / n
        cur = got['cur']
        return (f"**{cur}{float(each):,.2f} each** with {_fmt(n)} paying (it was {cur}{float(got['value']):,.2f} with {_fmt(got['heads'])}).\n\n"
                f"Working: {cur}{float(got['total']):,.2f} ÷ {_fmt(n)} = {cur}{float(each):,.2f}.")
    if got and more:
        n = got['heads'] + number(more['n']) if more['n'] else got['heads'] - number(more['l'])
        if n > 0:
            each = got['total'] / n
            cur = got['cur']
            return (f"**{cur}{float(each):,.2f} each** with {_fmt(n)} people (it was {cur}{float(got['value']):,.2f} with {_fmt(got['heads'])}).\n\n"
                    f"Working: {cur}{float(got['total']):,.2f} ÷ {_fmt(n)} = {cur}{float(each):,.2f}.")
    paid = re.search(rf"\b(?P<who>one|1|a)\s+(?:person|of\s+us|friend)\s+(?:had\s+|has\s+)?(?:already\s+)?(?:paid|put\s+in|put|chipped\s+in|covered)\s+"
                     rf"{MONEY}\s?(?P<n>\d[\d,]*(?:\.\d+)?)", text, re.I)
    if not got or not paid:
        return None
    cur, each, n = got['cur'], got['value'], got['heads']
    p = number(paid['n'])
    left = got['total'] - p
    return (f"Everyone's share is still {cur}{float(each):,.2f}, so the person who already paid {cur}{float(p):,.2f} owes "
            f"**{cur}{float(each - p):,.2f}** more, and the other {_fmt(n - 1)} owe **{cur}{float(each):,.2f} each**.\n\n"
            f"Check: {cur}{float(each - p):,.2f} + {_fmt(n - 1)} × {cur}{float(each):,.2f} = {cur}{float(left):,.2f}, "
            f"the {cur}{float(got['total']):,.2f} total less the {cur}{float(p):,.2f} already paid.")


# ------------------------------------------------------------------ scaling a recipe
_SERVES = re.compile(rf"\b(?:recipe\s+(?:for|that\s+serves|serving)|serves|makes|for)\s+(?P<n>{NUM})\b(?:\s+(?:people|servings|portions))?", re.I)


def _ingredients(text):
    out = []
    for m in re.finditer(rf"\b(?P<n>{NUM})\s*(?P<u>g|kg|ml|l|grams?|kilos?|litres?|tbsp|tsp|cups?|tins?|cans?|eggs?|onions?|cloves?|"
                         rf"packs?|jars?|bags?|pinch(?:es)?|handfuls?)\b(?:\s+of)?(?:\s+(?P<what>(?!and\b|or\b|for\b|to\b)[a-z]+))?", text, re.I):
        out.append((number(m['n']), m['u'], (m['what'] or '').strip(), m[0]))
    return out


def recipe_reply(text, previous=None):
    """Scale a recipe for N to M, or the most a short ingredient allows."""
    base_text = previous or text
    serves = _SERVES.search(base_text)
    items = _ingredients(base_text.replace(serves[0], ' ') if serves else base_text)
    if not serves or not items or not re.search(r"\brecipe\b|\bserves\b|\bmakes\b", base_text, re.I):
        return None
    base = number(serves['n'])
    if previous:
        short = re.search(rf"\bonly\s+(?:have|got)\s+(?P<n>{NUM})\s*(?P<u>[a-z]+)", text, re.I)
        if not short:
            return None
        have = number(short['n'])
        hit = next((it for it in items if unit_name(it[1]) == unit_name(short['u']) or unit_name(it[2].split()[0] if it[2] else '') == unit_name(short['u'])), None)
        if not hit or hit[0] <= have:
            return None
        factor = have / hit[0]
        lines = [f"- {_fmt(n * factor)}{'' if u.lower() in ('g', 'kg', 'ml', 'l') else ' '}{u if n * factor > 1 or u.lower() in ('g','kg','ml','l') else unit_name(u)} {('of ' + w) if w and u.lower() not in ('eggs', 'egg', 'onions', 'onion') else w}".rstrip()
                 for n, u, w, _ in items]
        return (f"With {_fmt(have)} {short['u']} you can make it for **{_fmt(base * factor)}** (the {hit[3]} is what limits it), "
                f"so scale everything by {_fmt(factor)}:\n" + '\n'.join(lines))
    want = re.search(rf"\b(?:for|feed|serve|make\s+it\s+for|need|want|make|making)\s+(?P<n>{NUM})\b(?![^?]*\brecipe\b)", text[serves.end():], re.I)
    if not want or not re.search(r"\bhow\s+much|\bhow\s+many|\bscale|\bwhat\s+(?:do|would)\s+i\s+need|\bof\s+each\b", text, re.I):
        return None
    m = number(want['n'])
    if m == base:
        return None
    factor = m / base
    lines = []
    for n, u, w, _ in items:
        v = n * factor
        unit = u if u.lower() in ('g', 'kg', 'ml', 'l') else (u if v > 1 else unit_name(u))
        sep = '' if u.lower() in ('g', 'kg', 'ml', 'l') else ' '
        tail = f" of {w}" if w and not re.match(r"eggs?|onions?", u, re.I) else (f" {w}" if w else '')
        lines.append(f"- {_fmt(v)}{sep}{unit}{tail}")
    return (f"For {_fmt(m)} instead of {_fmt(base)}, multiply everything by {_fmt(factor)}:\n" + '\n'.join(lines))


def save_reply(text):
    """"£35 a month or £360 for the year. How much do I save paying yearly?": both over the longer period."""
    if not re.search(r"(?i)\bsav(?:e|ing)\b|\bcheaper\b|\bworth\s+it\b|\bbetter\b", text):
        return None
    rate = re.search(rf"(?P<cur>{MONEY})\s?(?P<p>\d[\d,]*(?:\.\d+)?)\s*(?:a|an|per|each)\s+(?P<u>week|month)\b", text, re.I)
    whole = re.search(rf"(?P<cur>{MONEY})\s?(?P<p>\d[\d,]*(?:\.\d+)?)\s*(?:(?:for\s+(?:the|a|the\s+whole)|a|per|each)\s+(?P<u>year|month)\b|"
                      rf"(?:paid\s+)?(?:in\s+one\s+go|all\s+at\s+once|up\s*front|in\s+full|annually|yearly|as\s+a\s+lump\s+sum))", text[rate.end():] if rate else '', re.I) \
        or (re.search(rf"(?P<cur>{MONEY})\s?(?P<p>\d[\d,]*(?:\.\d+)?)\s*(?:for\s+(?:the|a|the\s+whole)|a|per|each)\s+(?P<u>year|month)\b", text[:rate.start()], re.I) if rate else None)
    if not rate or not whole or not re.search(r"(?i)\bor\b", text):
        return None
    small, big = rate['u'].lower(), (whole['u'] or ('year' if rate['u'].lower() in ('month', 'week') else 'month')).lower()
    n = TIME_PER.get(big, {}).get(small)
    if not n:
        return None
    a, b = number(rate['p']) * n, number(whole['p'])
    cur = rate['cur']
    cheaper = f"paying for the {big} up front" if b < a else f"paying by the {small}"
    return (f"**{cur}{float(abs(a - b)):,.2f} a {big}** saved by {cheaper}.\n\n"
            f"Working: {cur}{rate['p']} × {_fmt(n)} = {cur}{float(a):,.2f} a {big}, against {cur}{float(b):,.2f} "
            f"paid once; {cur}{float(max(a, b)):,.2f} − {cur}{float(min(a, b)):,.2f} = {cur}{float(abs(a - b)):,.2f}.")


# ------------------------------------------------------------------ an option's cost over time: upfront + recurring + fees
_AMT = rf"(?P<cur>{MONEY})\s?(?P<p>\d[\d,]*(?:\.\d+)?)"


def _option_parts(part):
    """{'up': upfront, 'rate': per-period price, 'per': period, 'term': periods, 'fee': exit fee} from one option's words."""
    o = dict(up=Fraction(0), rate=None, per=None, term=None, fee=Fraction(0), cur=None)
    for m in re.finditer(_AMT + r"\s*(?P<what>up\s*front|upfront|now|deposit|one[-\s]off|to\s+start|(?:to\s+buy\s+)?outright|in\s+one\s+go|in\s+full|set[-\s]?up(?:\s+fee)?|"
                         r"(?:exit|cancellation|early\s+(?:exit|termination))\s+fee|(?:joining|joiner'?s|activation|admin|membership|installation|delivery)\s+fee|"
                         r"(?:a|per|/|each)\s*(?:month|week|year))?", part, re.I):
        v, what = number(m['p']), (m['what'] or '').lower()
        o['cur'] = o['cur'] or m['cur']
        if re.search(r"exit|cancellation|termination", what):
            o['fee'] += v
        elif re.search(r"month|week|year", what):
            if o['rate'] is not None:
                return None                                  # two running prices in one option: not read
            o['rate'], o['per'] = v, unit_name(what.split()[-1].lstrip('/'))
        elif what or re.search(r"(?i)\bplus\b", part[m.end():m.end() + 8]):
            o['up'] += v
        else:
            return None                                      # an amount with no role
    fee = re.search(r"(?i)\b(?:an?\s+)?(?:exit|cancellation|early\s+(?:exit|termination))\s+fee\s+(?:of\s+)?" + _AMT, part)
    if fee:
        o['fee'] += number(fee['p'])
    term = re.search(rf"(?i)\b(?:for|over|on\s+an?|on)\s+(?P<n>{NUM})[-\s](?P<u>months?|weeks?|years?)\b", part)
    if term:
        o['term'] = number(term['n']) * (TIME_PER.get(unit_name(term['u']), {}).get(o['per'] or '', 1) if o['per'] and unit_name(term['u']) != o['per'] else 1)
    if o['rate'] is None and not o['up']:
        return None
    return o


_EVERY = {'week': 52, 'fortnight': 26, 'month': 12, 'year': 1, 'day': 365, 'quarter': 4}


def _yearly(span):
    """What one option costs over a year, from how its price is said: "£90 a year flat", "£8 a visit and come every 4
    weeks", "£25 a month", "£15 a clean, 6 times a year". (total, working) or None."""
    m = re.search(r"(?i)(?P<cur>[£$€])\s?(?P<p>\d[\d,]*(?:\.\d+)?)\s*(?:a|per|each)\s+(?P<u>[a-z]+)", span)
    if not m:
        return None
    p, u, cur = number(m['p']), m['u'].lower(), m['cur']
    if u in _EVERY:
        n = _EVERY[u]
        return (p * n, f"{cur}{p:,.2f} × {n}" if n > 1 else f"{cur}{p:,.2f}")
    # a price per visit, clean, session or delivery: how often it happens
    often = re.search(r"(?i)\bevery\s+(?:(?P<n>\d+|two|three|four|six|eight)\s+)?(?P<u>week|fortnight|month|day|quarter)s?\b", span)
    times = re.search(r"(?i)\b(?P<n>\d+|once|twice|two|three|four|six|ten|twelve)\s*(?:times\s+)?(?:a|per)\s+(?P<u>year|month|week)\b", span)
    words = {'two': 2, 'three': 3, 'four': 4, 'six': 6, 'eight': 8, 'ten': 10, 'twelve': 12, 'once': 1, 'twice': 2}
    if often:
        k = int(words.get((often['n'] or '1').lower(), often['n'] or 1))
        n = _EVERY[often['u'].lower()] / k
    elif times:
        k = int(words.get(times['n'].lower(), times['n']))
        n = k * _EVERY[times['u'].lower()]
    else:
        return None
    n = round(n, 2)
    return (p * n, f"{cur}{p:,.2f} × {n:g} {u}s")


def yearly_reply(text):
    """"Shine charge £8 a visit and come every 4 weeks, Clear charge £90 a year flat. Which is cheaper over a year?":
    each option's cost over a year, said the way its price was said."""
    if not re.search(r"(?i)\b(?:cheaper|cheapest|better\s+value|best\s+value|which)\b", text) or not re.search(r"(?i)\b(?:a|per|over\s+a|in\s+a|each)\s+year\b|\byearly\b|\bannual", text):
        return None
    named = list(re.finditer(r"(?:^|[.,;:]\s+|\band\s+|\bor\s+)(?P<name>(?-i:[A-Z])[a-z][\w-]*)\s+(?:is|are|costs?|charges?|charge|at|do|does)\s+(?=[£$€]|(?:it\s+)?for\s+[£$€])", text))
    if len(named) < 2:
        return None
    rows = []
    for i, m in enumerate(named):
        end = named[i + 1].start('name') if i + 1 < len(named) else len(text)
        span = re.split(r"[?]", text[m.start('name'):end])[0]
        got = _yearly(span)
        if not got:
            return None
        rows.append((m['name'], got[0], got[1]))
    if len({r[2].split('×')[-1] for r in rows}) == 1 and all('×' in r[2] for r in rows):
        return None                                  # all priced the same way: the plain rate chain says it
    rows.sort(key=lambda r: r[1])
    cur = re.search(r"[£$€]", text)[0]
    best, nxt = rows[0], rows[1]
    lines = [f"- {n}: {w} = {cur}{t:,.2f} a year" if '×' in w else f"- {n}: {cur}{t:,.2f} a year" for n, t, w in rows]
    if abs(best[1] - nxt[1]) < 0.005:
        return "They come to the same over a year:\n" + '\n'.join(lines)
    return f"**{best[0]}** is cheaper over a year, by {cur}{nxt[1] - best[1]:,.2f}.\n" + '\n'.join(lines)


def over_time_reply(text):
    """"Bright is £95 a month fixed for 12 months, Volt is £88 a month but has a £60 exit fee. We might move in 6
    months." / "£30 a month for 24 months, or £600 upfront plus £10 a month for 24 months": each option's real cost."""
    if not re.search(r"(?i)\b(?:cheaper|cheapest|better|best|overall|worth|which|save)\b", text):
        return None
    if not re.search(r"(?i)\bup\s*front\b|\bupfront\b|\boutright\b|\bexit\s+fee\b|\bcancellation\s+fee\b|\bset[-\s]?up\s+fee\b|"
                     r"\b(?:might|may|could|will|going\s+to|plan\s+to)\s+(?:move|leave|switch|cancel)\b|\bonly\s+need\s+it\s+for\b", text):
        return None
    named = list(re.finditer(r"(?:^|[.,;:]\s+|\band\s+|\bor\s+)(?P<name>(?-i:[A-Z])[a-z][\w-]*)\s+(?:is|are|costs?|charges?|at)\s+(?=[£$€])", text))
    if len(named) >= 2:
        spans = [(m['name'], m.start('name'), named[i + 1].start('name') if i + 1 < len(named) else len(text)) for i, m in enumerate(named)]
    else:
        pieces = re.split(r"(?i),?\s+\bor\b\s+", re.split(r"[?]", text)[0])
        if len(pieces) != 2:
            return None
        start = 0
        spans = []
        for k, piece in enumerate(pieces):
            i = text.find(piece, start)
            spans.append((None, i, i + len(piece)))
            start = i + len(piece)
    # what the user expects: "we might move in 6 months", "I only need it for 8 months"
    horizon = re.search(rf"(?i)\b(?:(?:might|may|could|will|going\s+to|plan\s+to|planning\s+to)\s+(?:move|leave|switch|cancel)|(?:moving|leaving|switching|emigrating|relocating))"
                        rf"\s+(?:out\s+|house\s+|away\s+|the\s+(?:area|country|city|town|flat|house|job|uk)\s+|here\s+)?(?:in|after|within)\s+(?P<n>{NUM})\s+(?P<u>months?|weeks?|years?)|"
                        rf"\bonly\s+need\s+it\s+for\s+(?P<n2>{NUM})\s+(?P<u2>months?|weeks?|years?)|"
                        rf"\b(?:over|across|for)\s+(?:the\s+)?(?:next\s+)?(?P<n3>{NUM})\s+(?P<u3>months?|years?)\s*\??\s*$", text)
    trailing = False
    if not horizon and spans:
        # a sentence after the options with a time span but no price ("I'm off to uni in 5 months"): how long the
        # user needs it, never one option's term
        name, a0, a1 = spans[-1]
        tail = re.search(rf"[.!]\s+(?P<s>[^.!?£$€]*?\b(?P<n3>{NUM})\s+(?P<u3>months?|years?|weeks?)\b[^.!?£$€]*)", text[a0:a1])
        if tail and not re.search(r"(?i)\b(?:contract|fixed|term|deal|minimum|tie[- ]?in)\b", tail['s']):
            horizon, trailing = tail, True
            horizon_start = a0 + tail.start()
            spans[-1] = (name, a0, horizon_start)
    opts = []
    for name, a0, a1 in spans:
        part = text[a0:a1]
        if horizon and not trailing and a0 <= horizon.start() < a1:
            part = text[a0:horizon.start()]
        o = _option_parts(part)
        if not o:
            return None
        o['name'] = name
        o['desc'] = ' + '.join(x for x in [f"{o['cur']}{_fmt(o['up'])} up front" if o['up'] else '',
                                           f"{o['cur']}{_fmt(o['rate'])} a {o['per']}" if o['rate'] is not None else ''] if x)
        opts.append(o)
    if len(opts) != 2 or len({o['cur'] for o in opts}) != 1:
        return None
    if horizon:
        g = horizon.groupdict()
        hn, hu = number(g.get('n') or g.get('n2') or g.get('n3')), unit_name(g.get('u') or g.get('u2') or g.get('u3'))
    rows = []
    for o in opts:
        periods = o['term']
        note = ''
        if horizon and o['rate'] is not None:
            h = hn * (TIME_PER.get(hu, {}).get(o['per'], 1) if hu != o['per'] else 1)
            if periods is None or h < periods:
                note = f" for the {_fmt(h)} {o['per']}s you expect"
                fee = o['fee'] if o['fee'] else 0
                periods = h
            else:
                fee = 0
        else:
            fee = 0
        if o['rate'] is not None and periods is None:
            return None
        total = o['up'] + (o['rate'] or 0) * (periods or 0) + fee
        working = ' + '.join(x for x in [f"{o['cur']}{_fmt(o['up'])}" if o['up'] else '',
                                         f"{o['cur']}{_fmt(o['rate'])} × {_fmt(periods)}" if o['rate'] is not None else '',
                                         f"{o['cur']}{_fmt(fee)} exit fee" if fee else ''] if x)
        rows.append((o, total, f"{working} = {o['cur']}{float(total):,.2f}{note}"))
    cur = opts[0]['cur']
    label = lambda o: o['name'] or o['desc']
    lines = '\n'.join(f"- {label(o)}: {w}" for o, t, w in rows)
    if rows[0][1] == rows[1][1]:
        return "They come to the same:\n" + lines
    best, other = sorted(rows, key=lambda r: r[1])
    if best[0]['name']:
        return f"I'd choose {best[0]['name']}: it's cheaper, by {cur}{float(other[1] - best[1]):,.2f}{' over the time you expect' if horizon else ' overall'}.\n{lines}"
    return f"**{best[0]['desc']}** works out cheaper, by {cur}{float(other[1] - best[1]):,.2f}{' over the time you expect' if horizon else ' overall'}.\n{lines}"


# ------------------------------------------------------------------ totals over a contract term
def term_reply(text):
    """"Swift is £28 a month for 18 months, Beam is £24 a month for 24 months. Which is cheaper overall?\""""
    if not re.search(r"\b(?:overall|in\s+total|altogether|over\s+the\s+(?:whole|full)|total\s+cost|whole\s+contract)\b", text, re.I):
        return None
    opts = list(re.finditer(rf"\b(?P<name>(?-i:[A-Z])[\w-]+)\s+(?:is|costs|at|=|:|-)?\s*(?P<cur>{MONEY})\s?(?P<p>\d[\d,]*(?:\.\d+)?)\s*"
                            rf"(?:a|per|/)\s*(?P<per>month|week|year)\s+(?:for|over|on\s+a)\s+(?P<n>{NUM})[-\s](?P<u>months?|weeks?|years?)", text, re.I))
    if len(opts) < 2:
        return None
    rows = []
    for o in opts:
        per, u = unit_name(o['per']), unit_name(o['u'])
        n = number(o['n'])
        if per != u:
            conv = TIME_PER.get(u, {}).get(per)
            if not conv:
                return None
            n = n * conv
        rows.append((o['name'], number(o['p']), n, number(o['p']) * n, o['cur'], o['per'], o['n'], o['u']))
    rows.sort(key=lambda r: r[3])
    cur = rows[0][4]
    lines = [f"- {r[0]}: {cur}{float(r[1]):,.2f} × {r[6]} {r[7]} = {cur}{float(r[3]):,.2f}" for r in sorted(rows, key=lambda r: [o['name'] for o in opts].index(r[0]))]
    if rows[0][3] == rows[1][3]:
        return "They cost the same overall:\n" + '\n'.join(lines)
    cheap, other = rows[0], rows[1]
    month_note = ''
    if cheap[1] > other[1]:
        month_note = f" even though its monthly price is higher, because the {other[0]} contract runs longer"
    return (f"**{cheap[0]}** is cheaper overall, by {cur}{float(other[3] - cheap[3]):,.2f}{month_note}:\n" + '\n'.join(lines))


def job_reply(text):
    """"Sparkle charge £16 an hour and need 3 hours, Gleam charge £45 flat. Which is cheaper?": each option's total."""
    if not re.search(r"\b(?:cheaper|cheapest|less|best\s+value|which)\b", text, re.I):
        return None
    parts = re.split(r"(?<=[.;,])\s+(?=(?-i:[A-Z]))", text)
    rows = []
    for part in parts:
        name = re.match(r"\s*(?:[A-Za-z ]+:\s*)?(?P<n>(?-i:[A-Z])[\w-]+)", part)
        rate = re.search(rf"(?P<cur>{MONEY})\s?(?P<p>\d[\d,]*(?:\.\d+)?)\s*(?:an?|per)\s+(?P<u>[a-z]+)\b(?!\s+flat)", part, re.I)
        flat = re.search(rf"(?P<cur>{MONEY})\s?(?P<p>\d[\d,]*(?:\.\d+)?)\s*(?:(?:an?|per|for\s+the|for\s+a)\s+(?P<per>week|month|day|visit|job|weekend|fortnight)\s+)?"
                         rf"(?:flat|in\s+total|total|all\s+in|for\s+the\s+(?:job|lot|whole\s+thing))\b", part, re.I)
        if flat:
            rate = None
        if not name or not (rate or flat):
            continue
        if rate:
            hours = re.search(rf"\b(?P<h>{NUM})\s+(?P<w>{rate['u']}(?:s|es)?)\b(?:\s+(?:a|an|per|each)\s+(?P<per>week|month|day))?", text[text.find(part) + rate.end():], re.I)
            if not hours:
                return None
            total = number(rate['p']) * number(hours['h'])
            per = f" a {hours['per']}" if hours['per'] else ''
            rows.append((name['n'], total, f"{rate['cur']}{rate['p']} × {hours['h']} {hours['w']} = {rate['cur']}{float(total):,.2f}{per}"))
        else:
            per = f" a {flat['per']}" if flat['per'] else ''
            rows.append((name['n'], number(flat['p']), f"{flat['cur']}{float(number(flat['p'])):,.2f}{per} flat"))
    if len(rows) != 2 or not any('×' in r[2] for r in rows):
        return None
    rows_sorted = sorted(rows, key=lambda r: r[1])
    lines = '\n'.join(f"- {r[0]}: {r[2]}" for r in rows)
    if rows_sorted[0][1] == rows_sorted[1][1]:
        return f"They come to the same:\n{lines}"
    cur = (re.search(MONEY, text) or ['£'])[0]
    return f"I'd choose {rows_sorted[0][0]}: it's cheaper, by {cur}{float(rows_sorted[1][1] - rows_sorted[0][1]):,.2f}.\n{lines}"


_CLOCK = r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ap>am|pm)?"


def _minutes(h, m, ap, ref=None):
    h, m = int(h), int(m or 0)
    if ap:
        h = h % 12 + (12 if ap.lower() == 'pm' else 0)
    elif ref is not None and h < 12 and h * 60 + m < ref - 6 * 60:
        h += 12                                       # "by 1" after a 10:40 arrival: 1 pm
    return h * 60 + m


def _clock(mins):
    h, m = divmod(mins, 60)
    ap = 'pm' if h % 24 >= 12 else 'am'
    return (f"{(h - 1) % 12 + 1}:{m:02d}" if m else f"{(h - 1) % 12 + 1}") + ap


def deadline_reply(said):
    """"the 8:05 is £42 and gets in at 10:40, the 8:35 is £29 and gets in at 11:15. I need to be there by 11":
    the options that arrive (or finish, or are ready) in time, and the cheapest of those."""
    by = re.search(r"(?i)\b(?:need\s+to\s+be\s+(?:there|in|at\s+\w+)|have\s+to\s+be\s+(?:there|in)|must\s+(?:be\s+there|arrive)|arrive|"
                   r"get\s+there|be\s+there|be\s+in|"
                   # "we have to check in to the hotel by 1pm", "I need to collect the kids by 3"
                   r"(?:have|need|must|got)\s+to\s+(?:[a-z]+\s+){1,6}?)\s*(?:by|before)\s+" + _CLOCK + r"|"
                   # "I've got a meeting at 11", "my interview starts at 2": something fixed the option must arrive before
                   r"\b(?:i'?ve\s+got|i\s+have|there'?s)\s+(?:a|an|my)\s+[a-z]+\s+(?:at|starting\s+at)\s+(?P<h2>\d{1,2})(?::(?P<m2>\d{2}))?\s*(?P<ap2>am|pm)?|"
                   r"\b(?:my|the|our)\s+[a-z]+\s+(?:starts|begins|kicks\s+off|is)\s+at\s+(?P<h3>\d{1,2})(?::(?P<m3>\d{2}))?\s*(?P<ap3>am|pm)?", said)
    if not by:
        return None
    opts = list(re.finditer(r"(?i)\b(?:the\s+)?(?P<name>\d{1,2}[:.]\d{2}|(?-i:[A-Z])[\w-]+)\s+(?:is|costs|at|=)\s+(?P<cur>[£$€])\s?(?P<p>\d[\d,]*(?:\.\d+)?)"
                            r"[^.;]*?\b(?:gets\s+in|arrives|gets\s+there|lands|finishes|is\s+ready|delivers)\s+(?:at|by|around)?\s*" + _CLOCK, said))
    if len(opts) < 2:
        return None
    rows = []
    for o in opts:
        rows.append((o['name'], number(o['p']), o['cur'], o))
    first = _minutes(rows[0][3]['h'], rows[0][3]['m'], rows[0][3]['ap'])
    h, mm, ap = (by['h'], by['m'], by['ap']) if by['h'] else ((by['h2'], by['m2'], by['ap2']) if by['h2'] else (by['h3'], by['m3'], by['ap3']))
    limit = _minutes(h, mm, ap, ref=first)
    timed = [(name, price, cur, _minutes(o['h'], o['m'], o['ap'], ref=first)) for name, price, cur, o in rows]
    ok = [r for r in timed if r[3] <= limit]
    late = [r for r in timed if r[3] > limit]
    label = lambda n: f"the {n}" if re.match(r"\d", n) else n
    if not ok:
        best = min(timed, key=lambda r: r[3])
        return (f"None of them gets you there by {_clock(limit)}: the earliest is {label(best[0])}, in at {_clock(best[3])}. "
                f"Is there an earlier option, or can you be a little late?")
    pick = min(ok, key=lambda r: (r[1], r[3]))
    why = f"it gets in at {_clock(pick[3])}, before {_clock(limit)}"
    rest = [f"{label(r[0])} is {r[2]}{float(r[1]):,.2f} but gets in at {_clock(r[3])}, after {_clock(limit)}" for r in late]
    others_ok = [r for r in ok if r is not pick]
    rest += [f"{label(r[0])} also makes it but costs {r[2]}{float(r[1]):,.2f}" for r in others_ok]
    return f"I'd take **{label(pick[0])}** ({pick[2]}{float(pick[1]):,.2f}): {why}." + (" " + "; ".join(rest)[:1].upper() + "; ".join(rest)[1:] + "." if rest else '')


def sole_option_reply(users):
    """"Gyms: Pulse is £30 a month, Core is £24 a month." … "I need somewhere open 24 hours, and only Pulse is": the
    need rules the others out, so the one that meets it is the answer, whatever the price."""
    text = users[-1]
    only = re.search(r"(?i)\bonly\s+(?P<name>(?-i:[A-Z])[\w-]+)\s+(?:is|does|has|can|do|offers|will)\b|"
                     r"\b(?P<name2>(?-i:[A-Z])[\w-]+)\s+is\s+the\s+only\s+one\b", text)
    need = re.search(r"(?i)\b(?:need|needs|have\s+to\s+have|must\s+have|has\s+to\s+be|want)\s+(?:somewhere|something|one|a\s+place|it\s+to\s+be|it\s+to)?\s*"
                     r"(?P<what>[^,.;]+?)(?=,|\.|;|\s+and\s+only\b|\s+and\s+\w+\s+is\s+the\s+only\b|$)", text)
    if not only or not need:
        return None
    name = only['name'] or only['name2']
    said = ' '.join(users)
    opts = {m['name']: m for m in re.finditer(r"(?P<name>(?-i:[A-Z])[\w-]+)\s+(?:is|costs?|charges?|at)\s+(?P<cur>[£$€])\s?(?P<p>\d[\d,]*(?:\.\d+)?)"
                                              r"(?P<per>\s*(?:a|per|each)\s+[a-z]+)?", said)}
    if name not in opts or len(opts) < 2:
        return None
    pick = opts[name]
    what = need['what'].strip()
    others = [o for n, o in opts.items() if n != name]
    cheaper = [o for o in others if number(o['p']) < number(pick['p'])]
    price = lambda o: f"{o['cur']}{o['p']}{o['per'] or ''}"
    what = re.sub(r"(?i)^(?:that|which|who)\s+", '', what)
    verb = re.match(r"(?i)(?:does|has|have|can|offers|takes|lets|allows|delivers|includes|opens)\b", what)
    out = f"Then **{name}** ({price(pick)}): it's the only one that {what if verb else 'is ' + what}, and you need that."
    if cheaper:
        out += " " + ', '.join(f"{o['name']} is cheaper at {price(o)}" for o in cheaper) + ", but that doesn't help if it doesn't do what you need."
    return out


def reply(messages):
    """The whole calculation for the latest turn, or None."""
    users = [str(m.get('content', '')) for m in messages if isinstance(m, dict) and m.get('role') == 'user']
    if not users:
        return None
    text = users[-1]
    previous = users[-2] if len(users) > 1 else None
    if re.match(r"(?i)\s*(?:(?:please|can\s+you|could\s+you)\s+)?(?:write|draft|email|e-mail|message|text|send|reply|compose|tell|ask)\b", text):
        return None                                   # a message to write, not a sum to do
    out = sole_option_reply(users[-3:])
    if out:
        return dict(route='chat/rate-chain', response=out, sources=[], independent_checked=True)
    out = deadline_reply(' '.join(users[-3:]))
    if out and (re.search(r"(?i)\b(?:which|what|should|pick|choose|best|one)\b", text) or text.rstrip().endswith('?')
                or deadline_reply(text)):          # the options and the deadline in one message: which one is the question
        return dict(route='chat/rate-chain', response=out, sources=[], independent_checked=True)
    out = None
    if previous and re.match(r"(?i)\s*(?:and|but|what|ok|okay|actually|so)?\b", text) and len(text.split()) <= 25:
        out = split_followup(previous, text) or recipe_reply(text, previous)
        if out:
            return dict(route='chat/rate-chain', response=out, sources=[], independent_checked=True)
    for f in (over_time_reply, yearly_reply, save_reply, term_reply, job_reply, split_reply, recipe_reply, chain_reply):
        got = f(text)
        if isinstance(got, dict):
            got = got['text']
        if got:
            return dict(route='chat/rate-chain', response=got, sources=[], independent_checked=True)
    return None
