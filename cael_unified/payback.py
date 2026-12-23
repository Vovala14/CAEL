"""Pay-back and break-even sums over a whole thread (Pass 50, 21 December 2026).

Two shapes, read from what the user says, in any order and over any number of turns:

    fuel    two things bought, each with a price and a fuel economy ("costs £17,000 and does 65 mpg"), the distance a
            year and the fuel price: how long until the dearer one pays for itself, or which costs less over N years
    meter   a fixed charge ("our bill is £420 a year") against a metered one ("£1.90 per cubic metre plus £35 a
            year") and the usage: whether to switch, and the most that can be used before the metered one costs more

A later turn that changes a figure ("I'll drive 12,000 miles a year now", "maybe 180 cubic metres") is taken in and the
question asked last is answered again with the new figure, said at the top. Nothing is guessed: a figure the sum needs
and the thread never gives is asked for.
"""
from __future__ import annotations

import re
from fractions import Fraction

MONEY = r"(?P<cur>[£$€])\s?(?P<amt>\d[\d,]*(?:\.\d+)?)(?P<k>k\b)?"
UK_GALLON, US_GALLON = Fraction(4546, 1000), Fraction(3785, 1000)
UNIT = r"(?:cubic\s+met(?:re|er)s?|m3|m³|kwh|units?|litres?|liters?|gallons?)"


def _amt(m):
    v = Fraction(m['amt'].replace(',', ''))
    return v * 1000 if m['k'] else v


def _money(v):
    v = float(v)
    return f"{v:,.0f}" if abs(v - round(v)) < 0.005 else f"{v:,.2f}"


def _num(v, nd=1):
    v = float(v)
    return f"{v:,.0f}" if abs(v - round(v)) < 1e-9 else f"{v:,.{nd}f}"


def _unit_name(u):
    u = u.casefold()
    if re.match(r"cubic|m3|m³", u):
        return 'cubic metres'
    if u.startswith('kwh'):
        return 'kWh'
    if u.startswith(('litre', 'liter')):
        return 'litres'
    if u.startswith('gallon'):
        return 'gallons'
    return 'units'


def _users(messages):
    return [m.get('content') or '' for m in messages if isinstance(m, dict) and m.get('role') == 'user']


def _name(raw):
    raw = re.sub(r"(?i)^(?:and|or|but|while|whereas|then|the|a|an|our|my|your|their)\s+", '', raw.strip(' ,;:.'))
    raw = re.sub(r"(?i)^(?:the|a|an)\s+", '', raw)
    return raw.strip()


# --------------------------------------------------------------------------------------------------- fuel

def _fuel_options(text):
    out = []
    for m in re.finditer(r"(?i)(?P<name>[A-Za-z][\w'-]*(?:\s+[A-Za-z][\w'-]*){0,3}?)\s+(?:costs?|is|for|at|priced\s+at)\s+" + MONEY +
                         r"[^.;]{0,25}?\b(?:and|,|but|with)?\s*(?:does|gets|averages|returns|doing|getting|manages|at)\s+(?:about\s+|around\s+)?(?P<mpg>\d+(?:\.\d+)?)\s*mpg\b", text):
        out.append(dict(name=_name(m['name']), price=_amt(m), mpg=Fraction(m['mpg']), cur=m['cur']))
    return out


def _miles(text):
    m = None
    for m in re.finditer(r"(?i)\b(?P<n>\d[\d,]*(?:\.\d+)?)(?P<k>k)?\s*(?:miles|mi)\s+(?:a|per|each|every)\s+year\b", text):
        pass
    if not m:
        return None
    v = Fraction(m['n'].replace(',', ''))
    return v * 1000 if m['k'] else v


def _fuel_price(text):
    m = None
    for m in re.finditer(r"(?i)(?:fuel|petrol|diesel|gas|gasoline)\b[^.;£$€\d]{0,20}?(?:" + MONEY + r"|(?P<p>\d+(?:\.\d+)?)\s*p)\s*(?:a|per|/)\s*(?P<u>litre|liter|l|gallon)\b|"
                         r"(?:" + MONEY.replace('cur', 'cur2').replace('amt', 'amt2').replace('<k>', '<k2>') + r"|(?P<p2>\d+(?:\.\d+)?)\s*p)\s*(?:a|per|/)\s*(?P<u2>litre|liter|gallon)\b", text):
        pass
    if not m:
        return None
    if m['u']:
        v = _amt(m) if m['amt'] else Fraction(m['p']) / 100
        return v, m['u'].casefold()
    v = Fraction(m['amt2'].replace(',', '')) if m['amt2'] else Fraction(m['p2']) / 100
    return v, m['u2'].casefold()


def _fuel_cost(o, miles, price, unit, cur):
    gallons = miles / o['mpg']
    if unit.startswith('gal'):
        return gallons * price, f"{_num(miles)} ÷ {_num(o['mpg'])} mpg = {_num(gallons)} gallons × {cur}{_money(price)}"
    per = US_GALLON if cur == '$' else UK_GALLON
    litres = gallons * per
    return litres * price, f"{_num(miles)} ÷ {_num(o['mpg'])} mpg = {_num(gallons)} gallons = {_num(litres)} litres × {cur}{_money(price)}"


def _years(y):
    y = float(y)
    whole, months = int(y), round((y - int(y)) * 12)
    if months == 12:
        whole, months = whole + 1, 0
    parts = ([f"{whole} year{'s' if whole != 1 else ''}"] if whole else []) + ([f"{months} month{'s' if months != 1 else ''}"] if months else [])
    return ' '.join(parts) or 'under a month'


def _fuel_answer(users):
    first = next((i for i, u in enumerate(users) if len(_fuel_options(u)) >= 2), None)
    if first is None:
        return None
    opts = _fuel_options(users[first])
    cur = opts[0]['cur']
    notes, miles, fp = [], None, None
    for i, u in enumerate(users[first:]):
        for o in _fuel_options(u) if i else []:
            old = next((x for x in opts if x['name'].casefold() == o['name'].casefold()), None)
            if old and (old['price'], old['mpg']) != (o['price'], o['mpg']):
                notes.append(f"{o['name']} at {cur}{_money(o['price'])} and {_num(o['mpg'])} mpg")
                old.update(o)
        m2 = _miles(u)
        if m2 is not None:
            if i and miles is not None and m2 != miles:
                notes.append(f"{_num(m2)} miles a year")
            miles = m2
        f2 = _fuel_price(u)
        if f2:
            if i and fp and f2 != fp:
                notes.append(f"fuel at {cur}{_money(f2[0])} a {f2[1]}")
            fp = f2
    if miles is None:
        return "How many miles a year do you drive? The pay-back time rests on it."
    if fp is None:
        return "What does fuel cost where you are (per litre or per gallon)? The pay-back time rests on it."
    a, b = sorted(opts[:2], key=lambda o: o['price'])
    ca, wa = _fuel_cost(a, miles, fp[0], fp[1], cur)
    cb, wb = _fuel_cost(b, miles, fp[0], fp[1], cur)
    extra = b['price'] - a['price']
    saving = ca - cb
    head = ('With ' + '; '.join(dict.fromkeys(notes)) + ':\n') if notes else ''
    lines = [f"- Extra cost up front: {cur}{_money(b['price'])} − {cur}{_money(a['price'])} = {cur}{_money(extra)}",
             f"- {a['name'][:1].upper() + a['name'][1:]} fuel: {wa} = {cur}{_money(ca)} a year",
             f"- {b['name'][:1].upper() + b['name'][1:]} fuel: {wb} = {cur}{_money(cb)} a year"]
    if saving <= 0:
        return head + f"The {b['name']} never pays for itself on fuel: it costs more up front and doesn't use less fuel.\n" + '\n'.join(lines)
    yrs = extra / saving
    lines.append(f"- Fuel saved: {cur}{_money(ca)} − {cur}{_money(cb)} = {cur}{_money(saving)} a year, so {cur}{_money(extra)} ÷ {cur}{_money(saving)} = {float(yrs):.1f} years")
    return (head + f"The {b['name']} pays for itself in about {float(yrs):.1f} years ({_years(yrs)}), on fuel alone.\n" + '\n'.join(lines) +
            "\nInsurance, tax, servicing and what each is worth when you sell it can move this either way.")


# --------------------------------------------------------------------------------------------------- meter

def _fixed(text):
    m = None
    for m in re.finditer(r"(?i)(?P<what>(?:our|my|the|your|current)?\s*[\w-]*\s*(?:bill|charge|tariff|plan|rate|contract))\s+(?:is|costs?|comes\s+to|of)\s+(?:about\s+|around\s+)?" + MONEY +
                         r"\s*(?:a|per|each|every|/)\s*(?P<p>year|month|quarter)\b", text):
        pass
    if not m:
        return None
    v = _amt(m) * {'year': 1, 'month': 12, 'quarter': 4}[m['p'].casefold()]
    return _name(m['what']) or 'current bill', v, m['cur'], m['p'].casefold()


def _metered(text):
    m = re.search(r"(?i)(?P<what>[\w -]{0,30}?)\s*(?:would|will|could)?\s*(?:charge|charges|cost|costs|is|be)\s+(?:" + MONEY + r"|(?P<pence>\d+(?:\.\d+)?)p)\s*(?:a|per|each|/)\s*(?P<u>" + UNIT + r")"
                  r"(?:\s*(?:,|plus|and|\+|with)\s*(?:a\s+)?" + MONEY.replace('cur', 'c2').replace('amt', 'a2').replace('<k>', '<k2>') +
                  r"\s*(?:a|per|each|/)\s*(?P<p>year|month|quarter|day)\b(?:\s+(?:standing\s+charge|fee|charge))?)?", text)
    if not m:
        return None
    rate = _amt(m) if m['amt'] else Fraction(m['pence']) / 100
    standing = Fraction(m['a2'].replace(',', '')) * {'year': 1, 'month': 12, 'quarter': 4, 'day': 365}[m['p'].casefold()] if m['a2'] else Fraction(0)
    name = _name(re.split(r"(?i)\b(?:a|an)\s+(?=[\w-]+\s*$)", m['what'])[-1]) or 'the meter'
    return name, rate, _unit_name(m['u']), standing, m['cur'] or m['c2'] or '£'


def _usage(text, unit):
    m = None
    for m in re.finditer(r"(?i)\b(?P<n>\d[\d,]*(?:\.\d+)?)\s*(?P<u>" + UNIT + r")(?!\s*(?:a|per)\s+(?:month|day))", text):
        if re.search(r"(?i)(?:[£$€]\s?[\d.,]+|\d+p)\s*(?:a|per|each|/)\s*$", text[:m.start()][-20:]) or \
                re.search(r"(?i)^\s*(?:a|per|each|/)", text[m.start():m.start()]):
            continue
        if re.search(r"(?i)[£$€]\s?$", text[:m.start()]):
            continue
    ms = [x for x in re.finditer(r"(?i)\b(?P<n>\d[\d,]*(?:\.\d+)?)\s*(?P<u>" + UNIT + r")", text)
          if not re.search(r"(?i)[£$€]\s?$|\bper\s+$", text[:x.start()]) and _unit_name(x['u']) == unit]
    return Fraction(ms[-1]['n'].replace(',', '')) if ms else None


def _meter_answer(users, latest):
    first = next((i for i, u in enumerate(users) if _fixed(u) and _metered(u)), None)
    if first is None:
        return None
    fx = _fixed(users[first])
    mt = _metered(users[first])
    cur = fx[2]
    notes, use = [], None
    for i, u in enumerate(users[first:]):
        u2 = _usage(u, mt[2])
        if u2 is not None:
            if i and use is not None and u2 != use:
                notes.append(f"{_num(u2)} {mt[2]} a year")
            use = u2
    head = ('With ' + '; '.join(dict.fromkeys(notes)) + ':\n') if notes else ''
    fname = fx[0][:1].upper() + fx[0][1:]
    mname = mt[0][:1].upper() + mt[0][1:]
    limit = (fx[1] - mt[3]) / mt[1] if mt[1] else None
    asked_limit = re.search(r"(?i)\b(?:most|maximum|max|how\s+much\s+(?:could|can)|break[- ]?even|before\s+(?:the\s+)?[\w ]{0,20}(?:costs?|is|gets?)\s+(?:more|dearer)|up\s+to\s+how\s+much|tipping\s+point)\b", latest)
    work_limit = f"({cur}{_money(fx[1])} − {cur}{_money(mt[3])}) ÷ {cur}{_money(mt[1])} = {_num(limit)} {mt[2]}" if limit is not None else ''
    if asked_limit and limit is not None:
        text = (f"You could use up to about {_num(limit)} {mt[2]} a year before the {mt[0].casefold()} costs more than the {cur}{_money(fx[1])} a year you pay now: "
                f"{work_limit}.")
        if use is not None:
            cost = use * mt[1] + mt[3]
            gap = fx[1] - cost
            text += (f"\nAt {_num(use)} {mt[2]} you'd be {_num(abs(limit - use))} {'under' if use < limit else 'over'} that, so the {mt[0].casefold()} "
                     + (f"still saves about {cur}{_money(gap)} a year." if gap > 0 else f"would cost about {cur}{_money(-gap)} a year more."))
        return head + text
    if use is None:
        return f"About how many {mt[2]} do you use a year? The answer turns on it: the {mt[0].casefold()} is cheaper below about {_num(limit)} {mt[2]}."
    cost = use * mt[1] + mt[3]
    gap = fx[1] - cost
    lines = [f"- {mname}: {_num(use)} {mt[2]} × {cur}{_money(mt[1])}" + (f" + {cur}{_money(mt[3])}" if mt[3] else '') + f" = {cur}{_money(cost)} a year",
             f"- {fname}: {cur}{_money(fx[1])} a year"]
    verdict = (f"Yes, switching looks worth it: the {mt[0].casefold()} would cost about {cur}{_money(cost)} a year, {cur}{_money(gap)} less than your {cur}{_money(fx[1])}."
               if gap > 0 else f"No, I'd stay as you are: the {mt[0].casefold()} would cost about {cur}{_money(cost)} a year, {cur}{_money(-gap)} more than your {cur}{_money(fx[1])}.")
    tail = f"\nIt stays cheaper up to about {_num(limit)} {mt[2]} a year ({work_limit})." if limit is not None else ''
    return head + verdict + '\n' + '\n'.join(lines) + tail


# --------------------------------------------------------------------------------------------------- entry

ACKS = re.compile(r"(?i)^\s*(?:ok(?:ay)?|cool|great|perfect|lovely|nice|brilliant|cheers|thanks?(?:\s+you)?|thank\s+you|ta|got\s+it|makes\s+sense|that'?s\s+(?:fine|great|perfect|helpful|it))\b[\s!.,]*(?:thanks?(?:\s+you)?|cheers)?[\s!.]*$")


def solve(messages):
    """{'response': ..., 'kind': 'fuel'|'meter'} when the thread is a pay-back or break-even sum, else None."""
    users = _users(messages)
    if not users or ACKS.match(users[-1]):
        return None
    latest = users[-1]
    got = _fuel_answer(users)
    if got:
        return dict(response=got, kind='fuel')
    got = _meter_answer(users, latest)
    if got:
        return dict(response=got, kind='meter')
    return None
