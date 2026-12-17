"""Compile explicit timed steps and precedence into a checked symbolic plan."""
from dataclasses import dataclass
import re

from .turn_clauses import clauses
from .word_math import NUMBER, value

_TOTAL = re.compile(
    r'\b(?:build|make|give|write|create|set up)\b[^.!?]{0,28}?\b(\d+)[ -]minute\s+(?:plan|schedule|agenda)\b'
    r'|\b(?:plan|schedule|agenda)\b[^.!?]{0,32}?\b(?:for|in|within)\s+(\d+)\s+minutes?\b'
    r'|\b(?:I|we)\s+have\s+(\d+)\s+minutes?\s+(?:total|in all)\b'
    r'|\b(?:plan|schedule)\s+(\d+)\s+minutes?(?=\s*:)'
    r'|\blay out\b[^.!?]{0,32}?\b(?:for|in|within)\s+(\d+)\s+minutes?\b', re.I)
_DURATION_VALUE = rf'{NUMBER}\s+(?:hours?|hrs?|minutes?|mins?)(?:(?:\s+and)?\s+{NUMBER}\s+(?:minutes?|mins?))?'
_FIXED = re.compile(rf'\b(?:spend|use|allow|allocate|set aside|reserve)\s+({_DURATION_VALUE})\s+(?:for|on|to)?\s*(.+)', re.I)
_REST = re.compile(r'\b(?:use|spend|save|reserve|leave|keep)\s+(?:the\s+)?(?:rest|remaining(?: time)?)\s+(?:for|on|to)\s+(.+)', re.I)
_EDGE = re.compile(r'(.+?)\s+(?:must\s+(?:come|happen|be done)\s+)?\bbefore\b\s+(.+)', re.I)
_DURATION = re.compile(rf'({_DURATION_VALUE})\s+(?:for|on|to)\s+(.+)', re.I)
_EFFORT = re.compile(rf'(.+?)\s+(?:(?:will\s+)?take[s]?|needs?|requires?)\s+({_DURATION_VALUE})', re.I)
_REMAINDER = re.compile(r'(.+?)\s+(?:gets?|takes?)\s+(?:whatever|the)\s+time\s+(?:is\s+)?left', re.I)
_REST_TARGET = re.compile(r'(?:put|use|leave|keep)\s+the rest\s+(?:towards?|for|on)\s+(.+)', re.I)
_AFTER = re.compile(r'(.+?)\s+(?:must\s+follow|(?:must\s+)?(?:comes?\s+|happens?\s+|go(?:es)?\s+)?after)\s+(.+)', re.I)
_LEADING_BEFORE = re.compile(r'before\s+(.+?),\s+(.+)', re.I)


def _number(token):
    pieces = list(re.finditer(rf'(?i)({NUMBER})\s+(hours?|hrs?|minutes?|mins?)', token))
    minutes = sum(value(piece[1]) * (60 if piece[2].lower().startswith(('h','hr')) else 1) for piece in pieces)
    return int(minutes) if pieces and minutes==int(minutes) and 0<minutes<=1440 else None
_REVISION = re.compile(r'(?i)^(?:actually[,:]?\s+)?(?:make it|change it to|use)\s+(\d+)\s*(?:minutes?|mins?)[.!]?$')
_STEM = re.compile(r'\w+')
_CLOCK = r'(?:noon|midnight|(?:0?[1-9]|1[0-2])(?::[0-5]\d)?\s*(?:am|pm)|(?:[01]\d|2[0-3]):[0-5]\d)'
_WINDOW = re.compile(rf'\b(?:from\s+({_CLOCK})\s+(?:to|until)\s+({_CLOCK})|between\s+({_CLOCK})\s+and\s+({_CLOCK}))\b', re.I)
_SPAN = re.compile(r'\b(\d+)[ -]minute\s+(?:slot|window|block|break|meeting|session|appointment|class|workshop)\b', re.I)
_PLAN_ASK = re.compile(r'\b(?:plan|schedule|agenda|timetable|itinerary|start(?: and end)? times?|work(?:ing)? backwards|'
                       r'when (?:should|must|do|can) (?:i|we) (?:start|begin|leave))\b', re.I)
_DEADLINE = re.compile(rf'\b(?:before|by)\s+(?:my\s+|our\s+|the\s+)?({_CLOCK})(?:\s+(?:call|meeting|appointment|departure|class|shift))?\b|'
                       rf'\b(?:need to|must|have to)\s+(?:leave|finish|be done|depart)\s+(?:at|by)\s+({_CLOCK})\b|'
                       rf'\b(?:schedule|plan|agenda)\s+(?:ending|finishing|that (?:ends|finishes))\s+(?:at|by)\s+({_CLOCK})\b',re.I)
_AVAILABLE = re.compile(r'\b(?:i|we)\s+(?:have|need)\s+(\d+)\s+minutes?\s+(?:before|until)\b',re.I)
_REQUEST_ONLY = re.compile(r'(?i)^(?:please\s+|(?:can|could|would) you\s+)?(?:make|build|give|create|write|set up)\s+'
                           r'(?:a |the |me a |me the )?(?:plan|schedule|agenda|timetable|itinerary|order and start times?|start and end times?)'
                           r'(?:\s+(?:working backwards|(?:starting|beginning) as late as possible))?$')
_EVENT_TIME = re.compile(rf'(?i)(?:(?:my|our|the)\s+)?([\w -]{{1,45}})\s+(?:is|starts|begins|leaves|departs)\s+at\s+({_CLOCK})')
_STEP_CLOCK = re.compile(
    rf'(.+?)\s+(?:(?:must|should)\s+)?(?P<op>starts? at|begins? at|start at|begin at|'
    rf'finish(?:es)? by|end(?:s)? by|be done by|(?:cannot|can.t) start before|start after|starts after|start no earlier than)\s+({_CLOCK})',re.I)


@dataclass(frozen=True)
class Plan:
    minutes: int
    steps: tuple
    order: tuple
    problem: str = ''
    window: tuple[int, int] | None = None
    bounds: tuple = ()


def _clock_minutes(text):
    if re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', text):
        hour, minute = map(int, text.split(':'))
        return 60 * hour + minute
    from .plan_engine import minutes_of
    return minutes_of(text)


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
    window = None
    deadline = None
    from .turn_clauses import mask_quotes
    unquoted = mask_quotes(text)
    if _PLAN_ASK.search(unquoted):
        endpoints = [m for m in _DEADLINE.finditer(unquoted)]
        # A deadline is an end of the entire plan only when no separate
        # availability window has been supplied.
        ends = {_clock_minutes(next(c for c in match.groups() if c)) for match in endpoints}
        if len(ends)==1:
            deadline = ends.pop()
    windows = list(_WINDOW.finditer(unquoted))
    if len(windows) == 1 and _PLAN_ASK.search(text):
        raw = windows[0].groups()
        start, end = map(_clock_minutes, raw[:2] if raw[0] else raw[2:])
        if end > start:
            window = (start, end)
    total = _TOTAL.search(text)
    if not total:
        has_request = re.search(r'(?i)\b(?:plan|schedule|agenda|timetable)\b', text)
        total = (re.search(r'(?i)\b(?:I|we) have (\d+) minutes?\b', text) or _SPAN.search(text)) if has_request else None
    if deadline and not total:
        total = _AVAILABLE.search(unquoted)
    if not total and not window and deadline is None:
        return None
    minutes = int(next(value for value in total.groups() if value)) if total else window[1] - window[0] if window else None
    if window and minutes != window[1] - window[0]:
        return Plan(minutes, (), (), 'The stated duration and clock window differ. Which one should I use?', window)
    steps, rules, clocks = [], [], []
    segments = []
    for piece in clauses(text):
        clause = piece.text.rstrip('.!?')
        header = _TOTAL.search(clause)
        if header and clause[header.end():].lstrip().startswith(':'):
            clause = clause[header.end():].lstrip()[1:].strip()
        elif _SPAN.search(clause) and re.match(r'(?i)^(?:for|in|during)\b',clause) and ',' in clause:
            clause = clause.split(',',1)[1].strip()
        items = re.split(r',\s*and\s+|,\s*|\s+and\s+', clause, flags=re.I)
        if len(items) > 1 and all(_EFFORT.fullmatch(item) or _DURATION.fullmatch(item) for item in items):
            segments.extend(items)
        else:
            segments.append(clause)
    named_steps = []
    for clause in segments:
        effort = _EFFORT.fullmatch(clause)
        fixed = _FIXED.fullmatch(clause) or _DURATION.fullmatch(clause)
        if effort or fixed:
            named_steps.append(effort[1] if effort else fixed[2])
    for clause in segments:
        event = _EVENT_TIME.fullmatch(clause)
        if deadline is not None and event and _clock_minutes(event[2]) >= deadline and not any(
                _matches(event[1],label) for label in named_steps):
            # The event and the requested end refer to the same clock anchor.
            continue
        if deadline is not None and _DEADLINE.search(clause):
            # The whole-plan anchor is already stored; it is not a step
            # preceding another named step.
            if _AVAILABLE.search(clause) or re.match(r'(?i)^(?:i|we)\s+(?:need to|must|have to)\b',clause) or _PLAN_ASK.search(clause):
                continue
        clock = _STEP_CLOCK.fullmatch(clause) if window or deadline is not None else None
        if clock:
            label, operation, when = clock.groups()
            op = operation.casefold()
            kind = 'finish' if op.endswith('by') else 'exact' if op.endswith('at') else 'earliest'
            minute = _clock_minutes(when) + int(op in ('start after', 'starts after'))
            clocks.append((label, kind, minute))
            continue
        fixed = _FIXED.fullmatch(clause) or _DURATION.fullmatch(clause)
        effort = _EFFORT.fullmatch(clause)
        rest = _REST.fullmatch(clause) or _REMAINDER.fullmatch(clause) or _REST_TARGET.fullmatch(clause)
        reversed_edge = _AFTER.fullmatch(clause) or _LEADING_BEFORE.fullmatch(clause)
        edge = _EDGE.fullmatch(clause)
        if fixed or effort or rest:
            label = (fixed[2] if fixed else effort[1] if effort else rest[1]).strip()
            duration = _number(fixed[1] if fixed else effort[2]) if fixed or effort else None
            if (fixed or effort) and duration is None:
                return Plan(minutes or 0, (), (), 'What whole-minute duration should I use for this step?', window)
            if re.search(r'\b(?:unless|if|maybe|at least|at most| or |before|after)\b', label, re.I):
                return Plan(minutes, (), (), 'One step has a condition I cannot resolve.', window)
            steps.append((label[0].lower() + label[1:], duration))
        elif reversed_edge:
            rules.append((reversed_edge[2], reversed_edge[1]))
        elif edge and len(clause.split()) < 24:
            rules.append((edge[1], edge[2]))
        elif (window or deadline is not None) and not (_WINDOW.search(clause) or _DEADLINE.search(clause) or _REQUEST_ONLY.fullmatch(clause)):
            # A clock-window plan cannot silently discard an unhandled constraint.
            if re.match(r'(?i)^(?:i|we)\s+(?:might|may|am considering|are considering)\b', clause):
                continue
            from .compound_tasks import calculation_expression
            if calculation_expression(clause):
                continue
            return Plan(minutes or 0, (), (), f'How should “{clause}” constrain the schedule?', window)
    if not steps:
        return None
    if minutes is None:
        if any(duration is None for _,duration in steps):
            return Plan(0,tuple(steps),(),'How much time should I reserve for the flexible step?')
        minutes=sum(duration for _,duration in steps)
    if not window and deadline is not None:
        if deadline < minutes:
            return Plan(minutes,tuple(steps),(),'Does the schedule start on the previous day?')
        window=(deadline-minutes,deadline)
    order = []
    for first, second in rules:
        left = [i for i, (label, _) in enumerate(steps) if _matches(first, label)]
        right = [i for i, (label, _) in enumerate(steps) if _matches(second, label)]
        if len(left) != 1 or len(right) != 1:
            return Plan(minutes, tuple(steps), (), f'Which listed steps should be ordered by “{first} before {second}”?', window)
        order.append((left[0], right[0]))
    bounds = []
    for label, kind, when in clocks:
        matches = [i for i, (name, _) in enumerate(steps) if _matches(label, name)]
        if len(matches) != 1:
            return Plan(minutes, tuple(steps), tuple(order), f'Which step does “{label}” refer to?', window)
        bounds.append((matches[0], kind, when))
    return Plan(minutes, tuple(steps), tuple(order), window=window, bounds=tuple(bounds))


def _schedule(plan, durations):
    """Schedule the full set within its clock window and per-step bounds."""
    start, end = plan.window
    if len(durations)>12:
        return None, 'Too many constrained steps for the bounded scheduler.'
    earliest, latest = [start]*len(durations), [end]*len(durations)
    for i, kind, time in plan.bounds:
        if kind in ('exact', 'earliest'):
            earliest[i] = max(earliest[i], time)
        if kind in ('exact', 'finish'):
            latest[i] = min(latest[i], time+durations[i] if kind=='exact' else time)
    visits = 0
    def visit(remaining, now):
        nonlocal visits
        visits += 1
        if visits > 50000:
            return None
        if not remaining:
            return []
        for i in sorted(remaining, key=lambda i: (latest[i], i)):
            if any(before in remaining for before, after in plan.order if after == i):
                continue
            at = max(now, earliest[i])
            finish = at + durations[i]
            if finish > latest[i]:
                continue
            rest = visit(remaining-{i}, finish)
            if rest is not None:
                return [(i, at, finish), *rest]
        return None
    slots = visit(set(range(len(durations))),start)
    if slots is None:
        message = ('The scheduler reached its search limit.' if visits>50000 else
                   'The steps, clock window and individual time constraints cannot all fit.')
        return None, message
    return slots, ''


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
    start = plan.window[0] if plan.window else None
    if plan.window and total != plan.window[1] - plan.window[0]:
        return 'The revised duration conflicts with the stated clock window. Which end time should I use?', False
    from .plan_engine import show
    def line(index, duration, label):
        nonlocal start
        suffix = ''
        if start is not None:
            suffix = f' ({show(start)}–{show(start + duration)})'
            start += duration
        return f'{index}. {duration} minutes: {label}{suffix}'
    if plan.bounds:
        durations = [total-fixed if duration is None else duration for _,duration in plan.steps]
        slots, problem = _schedule(plan,durations)
        if slots is None:
            return problem, False
        for i, at, finish in slots:
            if at > start:
                lines.append(line(len(lines)+1, at-start, 'unallocated buffer'))
            lines.append(line(len(lines)+1, finish-at, plan.steps[i][0]))
        if start < plan.window[1]:
            lines.append(line(len(lines)+1, plan.window[1]-start, 'unallocated buffer'))
        return '\n'.join(lines), True
    for index, step in enumerate(ordered, 1):
        label, duration = plan.steps[step]
        lines.append(line(index, total-fixed if duration is None else duration, label))
    if not flexible and fixed < total:
        lines.append(line(len(lines)+1, total-fixed, 'unallocated buffer'))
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
    plan = Plan(state['minutes'], state['fixed_steps'], state['order'], state['problem'], state.get('window'), state.get('bounds', ()))
    text, complete = build(plan, minutes)
    state.update(minutes=minutes, turn=turn, status={**state['status'], 'plan': 'complete' if complete else 'blocked'})
    return text


def validate(text, state):
    plan = Plan(state['minutes'], state['fixed_steps'], state['order'], state['problem'], state.get('window'), state.get('bounds', ()))
    return text == build(plan)[0]

