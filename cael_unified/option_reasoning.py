"""Compare named alternatives on the user's facts, requirements and priority."""
from dataclasses import dataclass, field
from fractions import Fraction
from operator import ge, gt, le, lt
import re

from .chat_046 import NUM_WORDS
from .discussion import _allowed
from .helper import UNITS, unit_key
from .quantity_graph import segments
from .topic_pack_rules import restricted

_PROPERTIES = {
    'cost': ('cost', 'costs', 'price', 'priced at', 'budget'),
    'time': ('time', 'takes', 'take', 'duration', 'lasts', 'last'),
    'capacity': ('capacity', 'seats', 'seat', 'holds', 'hold', 'accommodates', 'accommodate'),
    'weight': ('weight', 'weighs', 'weigh', 'mass'),
    'distance': ('distance', 'covers', 'cover', 'length'),
    'score': ('score', 'scores', 'rating'),
}
_FIELDS = {alias: name for name, aliases in _PROPERTIES.items() for alias in aliases}
_KEY = '|'.join(sorted(_FIELDS, key=len, reverse=True))
_LABEL = r'[a-z][a-z0-9_-]*(?: [a-z0-9][a-z0-9_-]*){0,4}'
_ROW = re.compile(rf'(?P<label>{_LABEL}?)(?:\s*:\s*| (?=(?:{_KEY})\b))(?P<body>.+)', re.I)
_ATTRIBUTE = re.compile(rf'(?P<key>{_KEY})(?: is| of)? (?P<amount>.+)', re.I)
_AMOUNT = re.compile(r'(?P<symbol>[$Р Р†РІР‚С™Р’В¬Р вЂ™Р в‚¬])?\s*(?P<number>\d{1,8}(?:\.\d{1,6})?)\s*(?P<unit>[a-z]+)?', re.I)
_CURRENCY = {'$': 'USD', 'usd': 'USD', 'dollar': 'USD', 'dollars': 'USD',
             'Р Р†РІР‚С™Р’В¬': 'EUR', 'eur': 'EUR', 'euro': 'EUR', 'euros': 'EUR',
             'Р вЂ™Р в‚¬': 'GBP', 'gbp': 'GBP', 'pound': 'GBP', 'pounds': 'GBP'}
_COUNT = {'seat', 'seats', 'person', 'people', 'guest', 'guests'}
_DIMENSION = {'time': 'time', 'weight': 'mass', 'distance': 'length'}
_READING = {
    'cheapest': ('cost', min), 'lowest cost': ('cost', min), 'least expensive': ('cost', min),
    'fastest': ('time', min), 'shortest time': ('time', min), 'least time': ('time', min),
    'longest duration': ('time', max), 'most seats': ('capacity', max),
    'highest capacity': ('capacity', max), 'lightest': ('weight', min),
    'lowest weight': ('weight', min), 'lowest score': ('score', min),
    'shortest distance': ('distance', min), 'highest score': ('score', max),
}
_RANK = '|'.join(sorted(_READING, key=len, reverse=True))
_BOUND_OPS = {'at most': ('upper', le), 'up to': ('upper', le), 'no more than': ('upper', le),
              'under': ('upper', lt), 'less than': ('upper', lt), 'below': ('upper', lt),
              'at least': ('lower', ge), 'no less than': ('lower', ge),
              'over': ('lower', gt), 'more than': ('lower', gt), 'above': ('lower', gt)}
_BOUND = re.compile(
    rf'(?:(?:a |the )?(?P<field>{_KEY})(?: of| is)? )?'
    rf'(?P<op>{"|".join(_BOUND_OPS)}) (?P<amount>.+)', re.I)
_GOAL = re.compile(
    rf'(?:which (?:one |option )?(?:is |has )?(?:the )?|(?:pick|choose|find|select) (?:the )?)'
    rf'(?P<rank>{_RANK})(?: (?:option )?(?P<tail>.+)| option)?', re.I)
_FIT = re.compile(r'which (?:ones|options|of these)(?: (?:fit|meet|satisfy)(?: (?:the )?(?:requirements|limits))?)? (.+)', re.I)
_AGAIN = re.compile(r'(?:which(?: one| option)?(?: would you (?:choose|pick))? now|'
                    r'(?:which|what) would you (?:choose|pick)|which(?: option| one)? is better|which (?:fits|qualifies) now)', re.I)
_SCENARIO = re.compile(r'what if (?:it |the option )?(?:must |needs to |we need it to )?(.+)', re.I)
_DELTA = re.compile(r'(?:actually|correction|update|now)[,:]\s*(.+)', re.I)
_INTRO = re.compile(
    r"(?:(?:i|we) have|here are) (?P<count>\d{1,2}|" + '|'.join(NUM_WORDS) + r") "
    r"(?:(?!\b(?:to|with|but|and|except|under|for|before)\b)[a-z]+ ?){1,4}", re.I)
_POSSIBLE_QUERY = re.compile(
    r"(?:(?:which|what) (?:is|are|has|would|should|one|option|options|of these)|"
    r"(?:pick|choose|select|find|rank|compare)\b).+", re.I)
_ROW_SPLIT = re.compile(r',\s*|\s+and\s+', re.I)


@dataclass(frozen=True)
class Measure:
    amount: Fraction
    unit: str
    text: str


@dataclass(frozen=True)
class Limit:
    name: str
    op: str
    value: Measure

    @property
    def key(self):
        return self.name, _BOUND_OPS[self.op][0]


@dataclass
class Plan:
    options: dict[str, tuple[str, dict[str, Measure]]] = field(default_factory=dict)
    limits: tuple[Limit, ...] = ()
    priority: str | None = None


def _amount(text, name=None):
    parsed = _AMOUNT.fullmatch(text)
    if not parsed:
        return None
    symbol, number, raw_unit = parsed.groups()
    raw_unit = (raw_unit or '').lower()
    amount = Fraction(number)
    if symbol and raw_unit:
        return None
    currency = _CURRENCY.get(symbol or raw_unit)
    if currency and name in (None, 'cost'):
        return 'cost', Measure(amount, currency, text)
    if raw_unit in _COUNT or (not raw_unit and name == 'capacity' and not symbol):
        if name in (None, 'capacity') and amount.denominator == 1:
            return 'capacity', Measure(amount, 'seats', text if raw_unit else f'{text} seats')
        return None
    if not raw_unit and not symbol and name == 'score':
        return 'score', Measure(amount, 'points', text)
    unit = unit_key(raw_unit)
    if not unit:
        return None
    dimension, scale = UNITS[unit]
    for prop, expected in _DIMENSION.items():
        if dimension == expected and name in (None, prop):
            return prop, Measure(amount * scale, dimension, text)
    return None


def _row(text):
    row = _ROW.fullmatch(text)
    if not row or row['label'].casefold() in ('it', 'they', 'we', 'he', 'she', 'which', 'what'):
        return None
    fields = {}
    for clause in _ROW_SPLIT.split(row['body']):
        match = _ATTRIBUTE.fullmatch(clause)
        if not match:
            return None
        name = _FIELDS[match['key'].lower()]
        value = _amount(match['amount'], name)
        if name in fields or not value:
            return None
        fields[name] = value[1]
    return row['label'], fields


def _limits(text):
    text = re.sub(r'^(?:that (?:is |are |must )?|with |if |while )', '', text, flags=re.I)
    result = []
    for clause in _ROW_SPLIT.split(text):
        match = _BOUND.fullmatch(clause)
        if not match:
            return None
        name = _FIELDS[match['field'].lower()] if match['field'] else None
        value = _amount(match['amount'], name)
        if not value:
            return None
        result.append(Limit(value[0], match['op'].lower(), value[1]))
    return tuple(result)


def _question(text):
    rank = _GOAL.fullmatch(re.sub(r' now$', '', text, flags=re.I))
    if rank:
        limits = _limits(rank['tail']) if rank['tail'] else ()
        return (rank['rank'].lower(), limits) if limits is not None else None
    fit = _FIT.fullmatch(text)
    limits = _limits(fit[1]) if fit else None
    return (None, limits) if limits else None


def _start(parts):
    plan = Plan()
    query = _question(parts[-1])
    if query or _AGAIN.fullmatch(parts[-1]):
        parts = parts[:-1]
    if not parts:
        return None
    intro = _INTRO.fullmatch(parts[0])
    if intro:
        count = intro['count'].lower()
        count = int(count) if count.isdecimal() else NUM_WORDS[count]
        parts = parts[1:]
        if len(parts) != count:
            return None
    if not 2 <= len(parts) <= 12:
        return None
    for part in parts:
        result = _row(part)
        if not result or result[0].casefold() in plan.options:
            return None
        label, values = result
        plan.options[label.casefold()] = (label, values)
    if query:
        plan.priority, plan.limits = query
    return plan


def _with_limits(current, added):
    keys = {limit.key for limit in added}
    return tuple(limit for limit in current if limit.key not in keys) + added


def _update(plan, parts):
    """Return the active plan and the view for this turn. Hypotheticals only change the view."""
    if len(parts) == 1:
        hypothetical = _SCENARIO.fullmatch(parts[0])
        replacement = _limits(hypothetical[1]) if hypothetical else None
        if replacement:
            return plan, Plan(plan.options, _with_limits(plan.limits, replacement), plan.priority)
    query = _question(parts[-1])
    again = _AGAIN.fullmatch(parts[-1])
    edits = parts[:-1] if query or again else parts
    options = dict(plan.options)
    for part in edits:
        delta = _DELTA.fullmatch(part)
        row = _row(delta[1]) if delta else None
        if not row or row[0].casefold() not in options:
            return None
        key = row[0].casefold()
        label, values = options[key]
        options[key] = (label, {**values, **row[1]})
    priority, added = query if query else (plan.priority, ())
    active = Plan(options, _with_limits(plan.limits, added), priority)
    return active, active


def _check(values, limits):
    issues = []
    missing = []
    for limit in limits:
        value = values.get(limit.name)
        want = f'{limit.name} {limit.op} {limit.value.text}'
        if not value:
            missing.append(f'{limit.name} is missing')
        elif value.unit != limit.value.unit:
            missing.append(f'{value.text} needs conversion to compare with {limit.value.text}')
        elif not _BOUND_OPS[limit.op][1](value.amount, limit.value.amount):
            issues.append(f'{value.text} fails {want}')
    return issues, missing


def _answer(plan, hypothetical):
    chosen = []
    uncertain = []
    excluded = []
    metric, select = _READING.get(plan.priority, (None, None))
    for label, data in plan.options.values():
        issues, missing = _check(data, plan.limits)
        if issues:
            excluded.append(f'{label}: {", ".join(issues)}')
        elif missing:
            uncertain.append(f'{label}: {", ".join(missing)}')
        else:
            chosen.append((label, data.get(metric)))
    prefix = 'Under that assumption, ' if hypothetical else ''
    lines = []
    if metric is None:
        if not plan.limits:
            rows = [f"{label}: {', '.join(f'{name} {value.text}' for name, value in data.items())}"
                    for label, data in plan.options.values()]
            response = '\n'.join(["Here are the trade-offs from the values you gave.", *rows,
                                  "What should I prioritize?"])
            return dict(route='chat/choice-clarify', response=response)
        if chosen:
            names = ', '.join(label for label, _ in chosen)
            lines.append(f'{prefix}the options that meet the stated requirements are {names}.' if prefix
                         else f'The options that meet the stated requirements are {names}.')
        elif plan.limits:
            lines.append(f'{prefix}none of the options with enough information meet the requirements.' if prefix
                         else 'None of the options with enough information meet the requirements.')
    elif chosen:
        known = [measure for _, measure in chosen if measure]
        units = {measure.unit for measure in known}
        if len(units) > 1:
            offered = ', '.join(f'{label} ({measure.text})' for label, measure in chosen if measure)
            uncertain.append(f'{offered} use different currencies. Give the amounts in a common currency')
        else:
            for label, measure in chosen:
                if measure is None:
                    uncertain.append(f'{label}: {metric} is missing')
            if known:
                best = select(measure.amount for measure in known)
                winners = ', '.join(f'{label} ({measure.text})' for label, measure in chosen
                                    if measure and measure.amount == best)
                count = sum(measure.amount == best for measure in known)
                if count > 1:
                    lead = f'{winners} tie for {plan.priority}'
                elif uncertain:
                    lead = f'{winners} is {plan.priority} among the options I can confirm'
                else:
                    lead = f'{winners} is {plan.priority} among the options that qualify'
                lines.append(f'{prefix}{lead}.')
    elif plan.limits:
        lines.append('None of the options with enough information meet the requirements.')
    if excluded:
        lines.append('Ruled out. ' + '. '.join(excluded) + '.')
    if uncertain:
        lines.append('Still unresolved. ' + '. '.join(uncertain) + '.')
    return dict(route='chat/choice-uncertain' if uncertain else 'chat/choice-comparison',
                response='\n'.join(lines),
                details='Compared the user-supplied option values against each requirement before ranking.')


def _clarify(parts):
    concerned = len(parts) >= 3 and _POSSIBLE_QUERY.fullmatch(parts[-1])
    if not concerned:
        return None
    rows = parts[:-1]
    intro = _INTRO.fullmatch(rows[0])
    if intro:
        rows = rows[1:]
    if len(rows) < 2 or not all(_row(row) for row in rows):
        return None
    if intro:
        count = intro['count'].lower()
        expected = int(count) if count.isdecimal() else NUM_WORDS[count]
        if expected != len(rows):
            return dict(route='chat/choice-clarify',
                        response=f"You mentioned {expected} options but gave {len(rows)}. Which should I include?")
    return dict(route='chat/choice-clarify',
                response="I can read the option values. I couldn't interpret the whole selection request. "
                         "Which requirements are mandatory, and which listed property should decide among the options that qualify?")


def reply(messages):
    """Build state from the current conversation only, using no assistant assertions."""
    turns = [message['content'] for message in messages if message['role'] == 'user'][-12:]
    if not turns or len(turns[-1]) > 1800:
        return None
    # Keep this disjoint from code, quoted material and restricted domains.
    if len(turns[-1]) <= 420 and not _allowed(turns[-1]):
        return None
    if any(marker in turns[-1] for marker in ('```', '"', '{', '}')) or restricted(turns[-1]):
        return None
    plan = None
    view = None
    for text in turns:
        parts = []
        if len(text) > 1800 or restricted(text) or any(mark in text for mark in ('```', '"', '{', '}')):
            plan = view = None
            continue
        parts = [clause for line in re.split(r'[;\n]+', text) for clause, _ in segments(line)]
        if not parts:
            plan = view = None
            continue
        fresh = _start(parts)
        if fresh:
            plan = view = fresh
        else:
            pair = _update(plan, parts) if plan else None
            plan, view = pair if pair else (None, None)
    return _answer(view, view is not plan) if view else _clarify(parts)
