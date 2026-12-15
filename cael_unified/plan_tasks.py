"""Compile explicit timed steps and precedence into a checked symbolic plan."""
from dataclasses import dataclass
import re

from .turn_clauses import clauses
from .word_math import ONES

_TOTAL = re.compile(
    r'\b(?:build|make|give|write|create|set up)\b[^.!?]{0,28}?\b(\d+)[ -]minute\s+(?:plan|schedule|agenda)\b'
    r'|\b(?:plan|schedule|agenda)\b[^.!?]{0,32}?\b(?:for|in|within)\s+(\d+)\s+minutes?\b'
    r'|\b(?:I|we)\s+have\s+(\d+)\s+minutes?\s+(?:total|in all)\b'
    r'|\b(?:plan|schedule)\s+(\d+)\s+minutes?(?=\s*:)'
    r'|\blay out\b[^.!?]{0,32}?\b(?:for|in|within)\s+(\d+)\s+minutes?\b', re.I)
_FIXED = re.compile(r'\b(?:spend|use|allow|allocate|set aside|reserve)\s+(\d+)\s+minutes?\s+(?:for|on|to)?\s*(.+)', re.I)
_REST = re.compile(r'\b(?:use|spend|save|reserve|leave|keep)\s+(?:the\s+)?(?:rest|remaining(?: time)?)\s+(?:for|on|to)\s+(.+)', re.I)
_EDGE = re.compile(r'(.+?)\s+(?:must\s+(?:come|happen|be done)\s+)?\bbefore\b\s+(.+)', re.I)
_NUMBER = r'(?:\d+|' + '|'.join(ONES) + r')'
_DURATION = re.compile(rf'({_NUMBER})\s+minutes?\s+(?:for|on|to)\s+(.+)', re.I)
_EFFORT = re.compile(rf'(.+?)\s+(?:(?:will\s+)?take[s]?|needs?|requires?)\s+({_NUMBER})\s+minutes?', re.I)
_REMAINDER = re.compile(r'(.+?)\s+(?:gets?|takes?)\s+(?:whatever|the)\s+time\s+(?:is\s+)?left', re.I)
_REST_TARGET = re.compile(r'(?:put|use|leave|keep)\s+the rest\s+(?:towards?|for|on)\s+(.+)', re.I)
_AFTER = re.compile(r'(.+?)\s+(?:must\s+follow|(?:must\s+)?(?:comes?\s+|happens?\s+|go(?:es)?\s+)?after)\s+(.+)', re.I)
_LEADING_BEFORE = re.compile(r'before\s+(.+?),\s+(.+)', re.I)


def _number(token):
    return int(token) if token.isdecimal() else ONES[token.casefold()]
_REVISION = re.compile(r'(?i)^(?:actually[,:]?\s+)?(?:make it|change it to|use)\s+(\d+)\s*(?:minutes?|mins?)[.!]?$')
_STEM = re.compile(r'\w+')


@dataclass(frozen=True)
class Plan:
    minutes: int
    steps: tuple
    order: tuple
    problem: str = ''


def _label(text):
    return re.sub(r'(?i)\b(?:the|a|an)\s+', '', text.strip(' ,.')).casefold()


def _matches(text, label):
    words = _STEM.findall(_label(text))
    expected = _STEM.findall(_label(label))
    def stem(word):
        root = word.removesuffix('ing').removesuffix('e')
        return root[:-1] if word.endswith('ing') and len(root) > 2 and root[-1] == root[-2] else root

    return len(words) == len(expected) and all(
        x == y or (min(len(x), len(y)) >= 3 and
                  (stem(x) == stem(y)))
        for x, y in zip(words, expected))


def read(text):
    total = _TOTAL.search(text)
    if not total:
        has_request = re.search(r'(?i)\b(?:plan|schedule|agenda|timetable)\b', text)
        total = re.search(r'(?i)\b(?:I|we) have (\d+) minutes?\b', text) if has_request else None
    if not total:
        return None
    steps, rules = [], []
    segments = []
    for piece in clauses(text):
        clause = piece.text.rstrip('.!?')
        header = _TOTAL.search(clause)
        if header and clause[header.end():].lstrip().startswith(':'):
            clause = clause[header.end():].lstrip()[1:].strip()
        items = re.split(r',\s*and\s+|,\s*|\s+and\s+', clause, flags=re.I)
        if len(items) > 1 and all(_EFFORT.fullmatch(item) or _DURATION.fullmatch(item) for item in items):
            segments.extend(items)
        else:
            segments.append(clause)
    for clause in segments:
        fixed = _FIXED.fullmatch(clause) or _DURATION.fullmatch(clause)
        effort = _EFFORT.fullmatch(clause)
        rest = _REST.fullmatch(clause) or _REMAINDER.fullmatch(clause) or _REST_TARGET.fullmatch(clause)
        reversed_edge = _AFTER.fullmatch(clause) or _LEADING_BEFORE.fullmatch(clause)
        edge = _EDGE.fullmatch(clause)
        if fixed or effort or rest:
            label = (fixed[2] if fixed else effort[1] if effort else rest[1]).strip()
            duration = _number(fixed[1] if fixed else effort[2]) if fixed or effort else None
            if re.search(r'\b(?:unless|if|maybe|at least|at most| or |before|after)\b', label, re.I):
                return Plan(int(next(v for v in total.groups() if v)), (), (), 'One step has a condition I cannot resolve.')
            steps.append((label[0].lower() + label[1:], duration))
        elif reversed_edge:
            rules.append((reversed_edge[2], reversed_edge[1]))
        elif edge and len(clause.split()) < 24:
            rules.append((edge[1], edge[2]))
    if not steps:
        return None
    minutes = int(next(value for value in total.groups() if value))
    order = []
    for first, second in rules:
        left = [i for i, (label, _) in enumerate(steps) if _matches(first, label)]
        right = [i for i, (label, _) in enumerate(steps) if _matches(second, label)]
        if len(left) != 1 or len(right) != 1:
            return Plan(minutes, tuple(steps), (), f'Which listed steps should be ordered by “{first} before {second}”?')
        order.append((left[0], right[0]))
    return Plan(minutes, tuple(steps), tuple(order))


def build(plan, minutes=None):
    total = plan.minutes if minutes is None else minutes
    if plan.problem:
        return plan.problem, False
    fixed = sum(duration for _, duration in plan.steps if duration is not None)
    flexible = sum(duration is None for _, duration in plan.steps)
    if fixed > total or (flexible and fixed == total):
        return f'The fixed steps need {fixed} minutes, leaving too little time for this {total}-minute plan.', False
    if flexible > 1:
        return 'How should I split the remaining time between those steps?', False
    remaining = list(range(len(plan.steps)))
    ordered = []
    while remaining:
        step = next((index for index in remaining if all(
            first not in remaining for first, second in plan.order if second == index)), None)
        if step is None:
            return 'The stated ordering rules conflict, so I cannot schedule those steps.', False
        ordered.append(step)
        remaining.remove(step)
    lines = []
    for index, step in enumerate(ordered, 1):
        label, duration = plan.steps[step]
        lines.append(f'{index}. {total-fixed if duration is None else duration} minutes: {label}')
    if not flexible and fixed < total:
        lines.append(f'{len(lines)+1}. {total-fixed} minutes: unallocated buffer')
    return '\n'.join(lines), True


_STEP_EDIT = re.compile(
    r'(?i)^(?:actually[,:]?\s+)?(?:(?:change|set|adjust|reduce|increase|cut|make)\s+'
    r'(?P<target>.+?)\s+(?:to\s+)?(?P<duration>\d+)\s*(?:minutes?|mins?)'
    r'|(?:spend|allow|reserve|allocate)\s+(?P<amount>\d+)\s*(?:minutes?|mins?)\s+(?:on|for)\s+(?P<label>.+?))[.!]?$')


def update(state, last, turn):
    revision = _REVISION.fullmatch(last.strip())
    if revision:
        minutes = int(revision[1])
        state['budget_turn'] = turn
    else:
        change = _STEP_EDIT.fullmatch(last.strip())
        if not change:
            return None
        label = change['target'] or change['label']
        amount = int(change['duration'] or change['amount'])
        steps = list(state['fixed_steps'])
        found = [i for i, (name, _) in enumerate(steps) if _matches(label, name)]
        if len(found) != 1 or not amount:
            return None
        index = found[0]
        steps[index] = (steps[index][0], amount)
        state['fixed_steps'] = tuple(steps)
        state.setdefault('budget_turn', state['turn'])
        state['step_turns'] = {**state.get('step_turns', {}), index: turn}
        minutes = state['minutes']
    plan = Plan(state['minutes'], state['fixed_steps'], state['order'], state['problem'])
    text, complete = build(plan, minutes)
    state.update(minutes=minutes, turn=turn, status={**state['status'], 'plan': 'complete' if complete else 'blocked'})
    return text


def validate(text, state):
    plan = Plan(state['minutes'], state['fixed_steps'], state['order'], state['problem'])
    return text == build(plan)[0]

