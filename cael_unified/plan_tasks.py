"""Compile explicit timed steps and precedence into a checked symbolic plan."""
from dataclasses import dataclass
import re

_TOTAL = re.compile(
    r'\b(?:build|make|give|write|create|set up)\b[^.!?]{0,28}?\b(\d+)[ -]minute\s+(?:plan|schedule|agenda)\b'
    r'|\b(?:plan|schedule|agenda)\b[^.!?]{0,32}?\b(?:for|in|within)\s+(\d+)\s+minutes?\b'
    r'|\b(?:I|we)\s+have\s+(\d+)\s+minutes?\s+(?:total|in all)\b', re.I)
_FIXED = re.compile(r'\b(?:spend|use|allow|allocate|set aside|reserve)\s+(\d+)\s+minutes?\s+(?:for|on|to)?\s*(.+)', re.I)
_REST = re.compile(r'\b(?:use|spend|save|reserve|leave|keep)\s+(?:the\s+)?(?:rest|remaining(?: time)?)\s+(?:for|on|to)\s+(.+)', re.I)
_EDGE = re.compile(r'(.+?)\s+(?:must\s+(?:come|happen|be done)\s+)?\bbefore\b\s+(.+)', re.I)
_CLAUSE = re.compile(r'[^.!?;\n]+')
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
    return len(words) == len(expected) and all(
        x == y or (min(len(x), len(y)) >= 3 and
                  (x.removesuffix('ing').removesuffix('e') == y.removesuffix('ing').removesuffix('e')))
        for x, y in zip(words, expected))


def read(text):
    total = _TOTAL.search(text)
    if not total:
        return None
    steps, rules = [], []
    for piece in _CLAUSE.finditer(text):
        clause = piece[0].strip()
        fixed = _FIXED.fullmatch(clause)
        rest = _REST.fullmatch(clause)
        edge = _EDGE.fullmatch(clause)
        if fixed or rest:
            label = (fixed[2] if fixed else rest[1]).strip()
            if re.search(r'\b(?:unless|if|maybe|at least|at most| or |before|after)\b', label, re.I):
                return Plan(int(next(v for v in total.groups() if v)), (), (), 'One step has a condition I cannot resolve.')
            steps.append((label, int(fixed[1]) if fixed else None))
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


def update(state, last, turn):
    revision = _REVISION.fullmatch(last.strip())
    if not revision:
        return None
    minutes = int(revision[1])
    plan = Plan(state['minutes'], state['fixed_steps'], state['order'], state['problem'])
    text, complete = build(plan, minutes)
    state.update(minutes=minutes, turn=turn, status={**state['status'], 'plan': 'complete' if complete else 'blocked'})
    return text


def validate(text, state):
    plan = Plan(state['minutes'], state['fixed_steps'], state['order'], state['problem'])
    return text == build(plan)[0]

