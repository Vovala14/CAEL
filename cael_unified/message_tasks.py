"""Read and satisfy explicit choice and message requests using user-provided facts."""
from dataclasses import dataclass, replace
from decimal import Decimal
import re

DRAFT = re.compile(r"\b(?:write|rewrite|revise|draft|compose)\s+(?:(?:me|a|an|the|short|brief|quick|polite)\s+)*(?:message|text|note|email|invite|invitation)\b", re.I)
CHOOSE = re.compile(r"\b(?:pick(?!\s+(?:[\w']+\s+){0,3}?up\b)(?!\s+up\b)|choose|select)\s+(?:between\s+)?([^.!?;\n]+)", re.I)   # "pick him up" is collecting, not choosing
SHOP_CHOICE = re.compile(
    r"\bwhich\s+(?:[\w-]+\s+){0,5}(?:should|would|can)\s+(?:I|we)\s+(?:buy|order|get|pick|choose)\b"
    r"|\bwhich\s+(?:one|option|[\w-]+)\s+fits?\s+(?:my|our|the)\s+budget\b", re.I)
DOLLAR_AMOUNT = r"\$\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)"
PRICED_OPTION = re.compile(
    rf"(?P<name>[\w][\w &'+-]{{0,69}}?)\s*(?:\(\s*{DOLLAR_AMOUNT}\s*\)|"
    rf"(?:\s+(?:costs?|is|for)\s+|\s*:\s*){DOLLAR_AMOUNT})$", re.I)
MESSAGE = re.compile(
    r"\b(?:(?:text|tell|email|message|notify)\s+|(?:write|draft|compose)\s+(?:a|an|the)\s+(?:message|text|note|email)\s+to\s+)"
    r"([\w'-]+)\s+(?:that|saying)\s+([^;\n]+)", re.I)
_IMPLICIT_MESSAGE = re.compile(
    r"^(?:please\s+)?(?:tell|text|email|message|notify)\s+"
    r"(?!me\b|us\b|you\b|everyone\b)((?-i:[A-Z][\w'-]*))\s+"
    r"(?=(?:I|we|you|he|she|they|it|my|our|the)\b)([^;\n]+)", re.I)
_DRAFT_REFERENCE = re.compile(r'(?i)^(?:for|in)\s+(?:the|that|my|our)\s+(?:draft|message|email|note|text)[,:\s]+'
                              r'|\s+(?:for|in)\s+(?:the|that|my|our)\s+(?:draft|message|email|note|text)[.!?]*$')
_DRAFT_CONTINUATION = re.compile(r'(?i)\b(?:write|rewrite|revise|draft|compose|put (?:that|it|this) in)\s+'
                                 r'(?:a|the|that|this)\s+(?:draft|message|email|note|text)[.!?]*$')
_FIELD_EDIT = re.compile(r'(?i)^(?:make it|set it to|use)\s+')
_MESSAGE_ADDITION = re.compile(r"(?i)^(?:and\s+)?also\s+(?:(?:say|mention|add)\s+|tell\s+(?P<recipient>[\w'-]+)\s+)(?:that\s+)?(?P<body>.+)$")
_PRESENTATION = re.compile(r'(?i)^(?:please\s+)?(?:keep|make)\s+(?:it|(?:the|this|your)\s+(?:draft|message|reply|text|email|wording))\s+'
                           r'(?P<style>short|brief|concise|polite|friendly|formal|casual|direct)[.!?]*$')
_ONLY_TEXT = re.compile(r'(?i)^(?:just|only)\s+(?:the\s+)?(?:draft|message|reply|text|wording)[.!?]*$|'
                        r'^(?:no|without)\s+(?:extra\s+)?(?:commentary|explanation)[.!?]*$')
INDIRECT_MESSAGE = re.compile(
    r"^(?:(?:I|we) (?:would like|want|need)|I'd like|We'd like)\s+([\w'-]+)\s+to know\s+that\s+([^;\n]+)", re.I)
DAY = r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b"
TIME = (r"\b(?:\d{1,2}(?::[0-5]\d)?\s*(?:a\.?m\.?|p\.?m\.?)|noon|midnight)(?!\w)"
        r"|\b(?:[01]?\d|2[0-3]):[0-5]\d\b|(?i:(?<=at ))\b(?:[01]?\d|2[0-3])\b(?![:.]?\d)")
REVISION = re.compile(
    r"^(?:(?:actually|correction|I meant|make that|instead)\b[,:\s]*(?:(?:make it|move it to|change it to)\s+)?"
    r"|(?:(?:can|could|would) you\s+)?(?:move it to|change it to|reschedule it for)\s+"
    r"|the (?:time|day|date)\s+(?:should|must|needs to)\s+(?:move|change|shift)\s+to\s+"
    r"|(?:the (?:correct|new|confirmed) (?:slot|pickup|appointment|time|date)\s+is\s+))", re.I)
LISTEN = re.compile(r"(?:^|[.!?;]\s*|,\s*)(?:please\s+)?(?:just listen|I just want to vent|no advice|don't give me advice)\b", re.I)
ASK_REASON = re.compile(r"\b(?:why|justify(?:\s+(?:it|your choice|your decision))?|explain (?:your|the) (?:choice|decision)|give (?:me )?(?:a|the) reason)\b", re.I)
SENTENCE_BREAK = re.compile(r"(?<![AaPp]\.[Mm]\.)(?<=[.!?])\s+|(?<=[AaPp]\.[Mm]\.)\s+(?=[A-Z])")


@dataclass(frozen=True)
class Task:
    action: str
    object: str
    outputs: tuple
    options: tuple = ()
    requires: tuple = ()
    depends_on: tuple = ()
    span: tuple = ()
    plan: object = None


@dataclass(frozen=True)
class DecisionOption:
    name: str
    cost: Decimal | None = None
    seats: int | None = None
    arrival: str | None = None
    wheelchair: bool | None = None
    step_free: bool | None = None
    # minutes after midnight the option stops being available ("open until 10pm" = 1320; open all day = ALL_DAY)
    open_until: int | None = None
    # minutes after midnight the option starts being available ("opens at 6am" = 360)
    open_from: int | None = None


ALL_DAY = 24 * 60 * 7


def clock_words(minutes):
    """1320 -> "10 pm", 1440 -> "midnight"."""
    if minutes >= ALL_DAY:
        return 'all day and night'
    if minutes % 1440 == 0:
        return 'midnight'
    h, m = divmod(minutes % 1440, 60)
    if (h, m) == (12, 0):
        return 'noon'
    half = 'am' if h < 12 else 'pm'
    h = h % 12 or 12
    return f"{h}:{m:02d} {half}" if m else f"{h} {half}"


@dataclass(frozen=True)
class DecisionRequest:
    options: tuple[DecisionOption, ...]
    limits: dict
    preference: str | None = None
    # A quality the user compares on that no option fact measures ("more data", "comfier").
    unmeasured: str = ''
    # Per-option amounts of that quality in one shared unit, signed so larger is better.
    quality_scores: tuple = ()
    # The option the user themselves said has more of the compared quality ("Haven is much comfier").
    user_rated: str = ''


@dataclass(frozen=True)
class Message:
    recipient: str = ''
    body: str = ''
    blocker: str = ''
    turn: int = -1
    schedule: tuple = ()
    source_body: str = ''
    updated_turn: int = -1
    presentation: tuple[str, ...] = ()
    pending_schedule: tuple[str, int] | None = None


@dataclass(frozen=True)
class ScheduleFact:
    field: str
    value: str
    turn: int


SCHEDULE_PATTERNS = {'day': DAY, 'time': TIME}


def option_prices(facts):
    """Read complete priced entries in sentences, comma lists, and bullet lists."""
    prices = {}
    for fact in facts:
        if fact['status'] != 'current':
            continue
        text = re.sub(r"(?i)^\s*(?:(?:options?|choices|prices)\s*:\s*|[-*•]\s+)", '', fact['text']).strip(' .!?')
        for entry in re.split(r",\s+(?=(?:(?:and|or)\s+)?[\w])", text):
            entry = re.sub(r"(?i)^(?:and|or)\s+", '', entry.strip())
            match = PRICED_OPTION.fullmatch(entry)
            if match:
                name = match['name'].strip()
                if re.search(r"(?i)\b(?:budget|spend|total|shipping|tax)\b", name):
                    continue
                prices[name.casefold()] = (name, (match[2] or match[3]).replace(',', ''), fact['turn'])
    return prices


_LABEL_FILLER = {'the', 'a', 'an', 'option', 'one', 'for', 'me', 'us', 'please'}


def resolve_labels(labels, evidence):
    """Name each picked label by the option the reader already bound, so the solver finds its facts under one identity.

    "Coreflex ($45)", "the Brio for me" and "small" are pick text; the reader bound "Coreflex", "Brio", "small skillet".
    A label resolves when its words contain an option's words or are contained in them, and only one option fits.
    """
    known = [(set(re.findall(r"[\w'’-]+", key)) - _LABEL_FILLER, name) for key, (name, _) in evidence.options.items()]
    resolved = []
    for label in labels:
        words = set(re.findall(r"[\w'’-]+", label.casefold())) - _LABEL_FILLER
        exact = [name for key, name in known if key == words]
        hits = exact or [name for key, name in known if key and words and (key <= words or words <= key)]
        if len(hits) == 1:
            resolved.append(hits[0])
        elif known and not re.search(r"[A-Z]", label):
            continue                      # "for me", "450)": pick-text debris, not a name the reader missed
        else:
            resolved.append(label)
    if len(resolved) < 2:
        return tuple(labels)
    return tuple(resolved) if len({name.casefold() for name in resolved}) == len(resolved) else tuple(labels)


def read(messages, facts, options, primary, evidence=None, draft_record=None):
    from .decision_facts import CHOICE_CUE
    from .request_clauses import compile_evidence
    from .compound_tasks import ARITHMETIC_AND_DRAFT, RESULT, _ROOM_REQUEST, _TIME_REQUEST, calculation_expression

    from .turn_clauses import clauses

    last = messages[-1]['content']
    evidence = evidence if evidence is not None else compile_evidence(messages)
    if LISTEN.search(last) and not re.search(r"\b(?:actually|now)\b[^.!?]*\b(?:want|give me)\b[^.!?]*\badvice\b", last, re.I):
        return (Task('listen', primary.object, ('listening response',)),)
    tasks = []
    arithmetic = ARITHMETIC_AND_DRAFT.search(last)
    if arithmetic:
        tasks.append(Task('calculate', arithmetic[1], ('numeric result',), requires=('expression',)))
    if evidence.reported_choice and primary.action == 'decide':
        primary = Task('explain', primary.object, ('explanation',))
    from .turn_clauses import mask_quotes
    unquoted = mask_quotes(last)
    def addressed(match):
        return (bool(unquoted[match.start():match.start()+1].strip())
                and not any(start <= match.start() < end for start, end in evidence.reported_spans))

    pick = None if evidence.reported_choice else next(
        (match for match in CHOOSE.finditer(last) if addressed(match)), None)
    shopping = None if evidence.reported_choice else next(
        (match for pattern in (SHOP_CHOICE, CHOICE_CUE) for match in pattern.finditer(unquoted) if addressed(match)), None)
    grounded = bool(evidence.intent_span and len(evidence.options) >= 2 and
                    (evidence.limits or evidence.preference or evidence.blocker))
    labels = ()
    if pick:
        raw = re.split(r"(?:\s*,\s*(?:and\s+)?|\s+and\s+)(?=(?:why|tell|say|explain|justify|give|write|draft|compose)\b)",
                       pick[1], maxsplit=1, flags=re.I)[0]
        raw = re.sub(r"\s*\([^)]*\)", "", raw)      # "Northgate ($1,450)": the bracket is a fact, not part of the name
        named = tuple(label.strip() for label in re.split(r"(?<!\d),\s*(?:or\s+)?|,(?!\d{3})\s*(?:or\s+)?|\s+(?:or|and)\s+",
                                                          raw, flags=re.I) if label.strip())
        if 2 <= len(named) <= 8 and all(named):
            labels = resolve_labels(named, evidence)
    if not labels and (pick or shopping or grounded):
        recorded = tuple(name for name, _ in evidence.options.values())
        labels = recorded if len(recorded) >= 2 else tuple(options)
    if not labels and primary.action == 'decide':
        labels = tuple(options)
    if labels and (pick or shopping or grounded or primary.action == 'decide'):
        source = pick or shopping
        span = (len(messages)-1, source.start(), source.end()) if source else evidence.intent_span
        tasks.append(Task('decide', ' or '.join(labels), ('selected option', 'reason'), labels, span=span))
    elif shopping or (pick and DRAFT.search(last)):
        tasks.append(Task('decide', raw if pick else shopping[0], ('selected option', 'reason')))
    from . import plan_tasks
    plan = plan_tasks.read(last)
    if plan:
        # A clock interval supplies one constraint with two endpoints.
        # It is not a pair of competing options.
        if plan.window and not (pick or shopping or grounded):
            if plan_tasks._PLAN_ASK.search(last) and plan_tasks._DEADLINE.search(last) and not plan.problem:
                # Durations are tasks in a schedule, not competing options.
                tasks = [task for task in tasks if task.action != 'decide']
            window = plan_tasks._WINDOW.search(last)
            if window:
                clocks = {value.strip().casefold() for value in window.groups() if value}
                tasks = [task for task in tasks if not (
                    task.action == 'decide' and task.options and
                    all(any(clock in option.strip().casefold() for clock in clocks) for option in task.options)
                    and all(any(clock in option.strip().casefold() for option in task.options) for clock in clocks))]
        tasks.append(Task('plan', 'timed steps', ('ordered steps',), requires=('duration', 'steps'),
                          span=(len(messages)-1, 0, len(last)), plan=plan))
    draft = DRAFT.search(last)
    located = next(((segment, match) for segment in evidence.current
                    if (match := message_relation(segment.text))), None)
    message = located[1] if located else None
    if draft or message:
        subject = message[2] if message else ('invitation' if re.search(r'\binvit', draft[0], re.I) else primary.object)
        requires = ('message content',)
        if subject == 'invitation':
            requires = ('event',) + (('time',) if _TIME_REQUEST.search(last) else ())
        dependencies = (('calculate',) if arithmetic and RESULT.search(last) else
                        ('decide',) if _ROOM_REQUEST.search(last) else ())
        source = message or draft
        offset = located[0].start if located else 0
        tasks.append(Task('draft', subject, ('sendable text',), requires=requires, depends_on=dependencies,
                          span=(len(messages)-1, offset + source.start(), offset + source.end())))
    if not draft and not message and draft_record and draft_record.body:
        changed = any(fact.turn == len(messages)-1 for fact in draft_record.schedule)
        if draft_record.turn == len(messages)-1 or draft_record.updated_turn == len(messages)-1 or changed:
            tasks.append(Task('draft', draft_record.body, ('sendable text',)))
    if tasks and not arithmetic:
        for segment in clauses(last):
            expression = calculation_expression(segment.text)
            if expression:
                tasks.append(Task('calculate', expression, ('numeric result',), requires=('expression',),
                                  span=(len(messages)-1, segment.start, segment.end)))
                break
    return tuple(tasks) or (primary,)


def _clauses(messages):
    """Keep a dotted clock time with its trailing location or other detail."""
    from .turn_clauses import clauses

    for turn, message in enumerate(messages):
        if message['role'] == 'user':
            yield from ((turn, clause.text) for clause in clauses(message['content']))


def _schedule_fields(text):
    """Read only a complete day, clock time, or day and time together."""
    text = re.sub(r'(?i)^on\s+', '', text.strip().lstrip(','))
    # Preservation is metadata on the edit, never part of its replacement.
    suffix = re.search(r'(?i)(?:,\s*|\s+and\s+|\s+)(?:same (day|date|time)|'
                       r'(?:keep|leave) (?:the )?(day|date|time) (?:the same|unchanged)|'
                       r'(?:the )?(day|date|time) (?:stays? (?:the same|unchanged)|unchanged))$',text)
    preserved = next((v.casefold() for v in suffix.groups() if v), '') if suffix else ''
    if suffix:
        text = text[:suffix.start()].rstrip(' ,')
    day_first = re.fullmatch(rf"(?P<day>{DAY})(?:(?:\s*,\s*|\s+)(?:at\s+|and\s+)?(?P<time>{TIME}))?", text, re.I)
    time_first = re.fullmatch(rf"(?:at\s+)?(?P<time>{TIME})(?:\s+on\s+(?P<day>{DAY}))?", text, re.I)
    match = day_first or time_first
    fields = {field: value for field, value in match.groupdict().items() if value} if match else {}
    if preserved and ('day' if preserved=='date' else preserved) in fields:
        return {}
    return fields


def _clock_key(value):
    return re.sub(r"[.\s]", "", value.casefold())


def _revise_schedule(message, correction, turn):
    new, *old = re.split(r"\s*,?\s+(?:not|instead of|rather than)\s+", correction, maxsplit=1, flags=re.I)
    fields = _schedule_fields(new)
    if not fields:
        days = re.findall(DAY, new, re.I)
        stated_time = re.search(TIME, new, re.I)
        if len(days) > 1 or re.search(r'\b(?:next|this|following)\s+(?:weekend|week)\b', new, re.I):
            return replace(message, blocker='Which day should I put in the message?')
        if days and re.search(r'\b(?:next|this|following)\b', new, re.I):
            return replace(message, blocker='What date should I put in the message?')
        if stated_time and not days:
            return replace(message, blocker='Which day should I put in the message?')
        if days or re.search(r'\btime\b|\bat\b|\b(?:morning|afternoon|evening|usual)\b', new, re.I) or re.fullmatch(r'\d{1,2}', new):
            return replace(message, blocker='What time should I put in the message?')
        if stated_time or re.search(r'\b(?:day|week|weekend|date|tomorrow|later)\b', new, re.I):
            return replace(message, blocker='Which day should I put in the message?')
        return replace(message, blocker='What detail should I change in the message?')
    old_fields = _schedule_fields(old[0]) if old else {}
    if old and not old_fields:
        field = next(iter(fields)) if len(fields) == 1 else 'date and time'
        return replace(message, blocker=f"Which {field} in the message should I replace?")
    body = message.body
    schedule = list(message.schedule)
    edits, missing = {}, {}
    for field, pattern in SCHEDULE_PATTERNS.items():
        if field not in fields:
            continue
        spans = list(re.finditer(pattern, body, re.I))
        indices = [index for index, fact in enumerate(schedule) if fact.field == field]
        candidates = list(zip(indices, spans, strict=True))
        if field in old_fields:
            candidates = [(index, match) for index, match in candidates
                          if _clock_key(schedule[index].value) == _clock_key(old_fields[field])]
        if not candidates and field not in old_fields:
            missing[field] = fields[field]
        elif len(candidates) != 1:
            return replace(message, blocker=f"Which {field} in the message should change to {fields[field]}?")
        else:
            index, span = candidates[0]
            edits[span.span()] = fields[field]
            schedule[index] = ScheduleFact(field, fields[field], turn)
    if missing:
        sibling = TIME if 'day' in missing else DAY
        anchors = list(re.finditer(sibling, body, re.I))
        if len(anchors) != 1 or len(missing) != 1:
            return replace(message, blocker='Where should I put the updated schedule in the message?')
        anchor = anchors[0].span()
        value = edits.get(anchor, anchors[0][0])
        edits[anchor] = f"{value} on {missing['day']}" if 'day' in missing else f"{value} at {missing['time']}"
        schedule.extend(ScheduleFact(field, value, turn) for field, value in missing.items())
    for (start, end), value in sorted(edits.items(), reverse=True):
        body = body[:start] + value + body[end:]
    return replace(message, body=body, schedule=tuple(schedule), blocker='')


def _schedule_update(message, revised, turn):
    """Keep schedule provenance in its field records and remember blockers."""
    updated = turn if revised.blocker else (-1 if message.blocker else message.updated_turn)
    return replace(revised,updated_turn=updated,pending_schedule=None)


_NOTIFICATION = re.compile(r"^([\w'-]+)\s+(?:needs?|has)\s+to\s+(?:hear|know|be told)\s+that\s+(.+)", re.I)
_LET_KNOW = re.compile(
    r"^(?:(?:please|(?:can|could|would) you|help me|I (?:want|need) to)\s+)*"
    r"let\s+(?!me\b|us\b|you\b|myself\b)([\w'-]+)\s+know\s+(?:that\s+)?(.+)$", re.I)


def _shift(clause):
    """Read a signed duration only when it modifies the current schedule."""
    from .wordmath import WORD_NUMBERS
    text = re.sub(r'(?i)^(?:(?:please|(?:can|could|would) (?:we|you)|actually)[, ]+)*', '', clause).strip(' .!?')
    verb = re.match(r'(?i)^(move|push|bring|shift|make|delay|postpone)\s+(?:it|that|the (?:time|start|meeting|appointment|pickup))\s+', text)
    if verb:
        text = text[verb.end():]
    match = re.fullmatch(r'(?:(earlier|later|back|forward)\s+)?(?:by\s+)?'
                         r'(\d{1,3}|[a-z]+(?:[- ][a-z]+)?)\s+(?:of\s+)?(?:an?\s+)?'
                         r'(hours?|hrs?|minutes?|mins?|days?)(?:\s+(earlier|later|back|forward))?', text, re.I)
    if not match or (match[1] and match[4]):
        return
    direction = match[1] or match[4]
    if not direction and (not verb or verb[1].lower() not in ('delay','postpone')):
        return
    direction, amount, unit = (direction or 'later').lower(), match[2].lower(), match[3].lower()
    if amount in ('a','an'):
        count = 1
    elif amount in ('half','half an') and unit.startswith('h'):
        count,unit = 30,'minutes'
    elif amount.isdigit():
        count = int(amount)
    else:
        words = re.split('[- ]',amount)
        values = [WORD_NUMBERS.get(w,0) for w in words]
        if not all(values) or len(values)==2 and not (values[0]>=20 and 1<=values[1]<=9):
            return
        count = sum(values)
    if count:
        return count * (-1 if direction in ('forward','earlier') else 1), unit[0]


def _move_schedule(message, shift, turn):
    from .chat_record import _minutes
    amount, unit = shift
    days = amount if unit=='d' else 0
    clock = ''
    if unit!='d':
        times = [f.value for f in message.schedule if f.field=='time']
        if len(times)!=1:
            return replace(message,blocker='Which time should I move in the message?')
        value = _clock_key(times[0])
        if value in ('noon','midnight') or re.fullmatch(r'(?:0?[1-9]|1[012])(?::\d\d)?[ap]m',value):
            start = _minutes(value)%1440
        elif re.fullmatch(r'(?:00|1[3-9]|2[0-3]):\d\d',value):
            h,m = map(int,value.split(':'))
            start = 60*h+m
        else:
            return replace(message,blocker='What is the starting time, including am or pm?')
        days, minute = divmod(start + amount*(60 if unit=='h' else 1),1440)
        clock = clock_words(minute)
    day = ''
    if days:
        names = [f.value.lower() for f in message.schedule if f.field=='day']
        weekdays = 'Monday Tuesday Wednesday Thursday Friday Saturday Sunday'.split()
        if len(names)!=1 or names[0].title() not in weekdays or abs(days)>=7:
            return replace(message,blocker='Which day should I put in the updated message?')
        index = weekdays.index(names[0].title())
        day = weekdays[(index+days)%7]
    return _revise_schedule(message, ' '.join(filter(None,(day,clock))),turn)


def message_relation(clause):
    if re.match(r'(?i)^\s*(?:if|suppose|maybe|what if)\b', clause):
        return None
    from .turn_clauses import mask_quotes
    match = (_LET_KNOW.match(clause) or MESSAGE.search(clause) or _IMPLICIT_MESSAGE.match(clause)
             or INDIRECT_MESSAGE.search(clause) or _NOTIFICATION.search(clause))
    if match and mask_quotes(clause)[match.start():match.end(1)].strip():
        return match
    return None


_DRAFT_FROM_FACTS = re.compile(
    r"(?i)^(?:please\s+|(?:could|can|would) you\s+)?(?:write|draft|compose|prepare)\s+"
    r"(?:(?:me|a|an|the|short|brief|quick|polite|friendly)\s+)*"
    r"(?:message|text|note|email)\s+to\s+"
    r"(?P<recipient>[\w'’-]+(?:\s+[\w'’-]+){0,6}?)"
    r"(?:\s+(?P<purpose>(?:confirming|explaining|asking|requesting|about|regarding|letting)\b.+))?[.!?]*$"
)


def _from_sender(text, recipient, context=''):
    """Project the sender's asserted text into the recipient's perspective."""
    name = re.escape(recipient)
    if re.fullmatch(r"[\w'’-]+", recipient):
        subject = re.match(rf"(?i)^(?:(?:my|our)\s+[\w-]+\s+)?{name}\s+([\w'’-]+)\b", text)
        if subject:
            verb = subject[1]
            if verb.lower() in ('is', 'was', 'has', 'does'):
                verb = {'is': 'are', 'was': 'were', 'has': 'have', 'does': 'do'}[verb.lower()]
            elif verb.lower().endswith('s') and not verb.lower().endswith('ss'):
                from .request_reading import verb_base
                verb = verb_base(verb) or verb
            text = 'You ' + verb + text[subject.end():]
        text = re.sub(rf"(?i)\b{name}['’]s\b", 'your', text)
        text = re.sub(rf"(?i)\b{name}\b", 'you', text)
    # Resolve a third-person recipient only when no other person is
    # introduced in the message. In ambiguous third-party accounts preserve
    # the original reference rather than transferring ownership.
    from .deliverable import _third_party
    from .writer_agent import to_you
    if (re.search(r"(?i)\b(?:he|she|him|her|his)\b", text)
            and not re.search(r"(?i)\b(?:they|them|their)\b", text)
            and not _third_party(context + ' ' + text)):
        # A following calendar or time adjunct is not something owned by
        # the recipient ("meet her Friday", "call her later").
        text = re.sub(r"(?i)\bher(?=\s+(?:a|an|the|some|any|my|our|your|this|that|these|those|"
                      r"Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|"
                      r"later|soon|again|today|tomorrow|tonight|(?:this|next) (?:morning|evening|week|month|year|"
                      r"Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)|\d{1,2}(?::\d{2})?\s*(?:am|pm))\b)", "you", text)
        text = to_you(text)
    return text


def _message_style(text):
    match = _PRESENTATION.fullmatch(text.strip())
    if match:
        return match['style'].casefold()
    return 'only message' if _ONLY_TEXT.fullmatch(text.strip()) else ''


def _message_payload(text):
    """A presentation instruction is a separate field, never payload."""
    from .turn_clauses import mask_quotes
    for sep in reversed(list(re.finditer(r'(?i),\s*(?:and\s+)?|\s+and\s+',mask_quotes(text)))):
        tail = text[sep.end():]
        style = _message_style(tail)
        if style and (',' in sep[0] or re.search(r'(?i)\b(?:please|(?:the|this|your)\s+(?:draft|message|reply|text|email|wording))\b',tail)):
            return text[:sep.start()].rstrip(' ,.'), (style,)
    return text.rstrip(' .!?'), ()


def _assertions(pieces):
    """Consecutive asserted clauses, including pronouns within their context."""
    from .turn_clauses import mask_quotes
    from .request_reading import _is_ask
    facts = []
    for piece in pieces:
        text = piece.strip(' .')
        stated_intent=re.match(r'(?i)^(?:i|we)\s+(?:need|want|would like)\s+(?!you\b|help\b|advice\b|(?:a|an|the)\s+(?:draft|message|plan|list|schedule|answer)\b)\w+',text)
        if (REVISION.match(text) or (_is_ask(text) and not stated_intent) or '?' in text or mask_quotes(text) != text
                or re.match(r'(?i)^(?:if|suppose|maybe|what if|imagine)\b', text)
                or re.search(r'(?i)\b(?:might|could be|reported|said|says|asked|draft|write|calculate|choose|summarize|instead)\b',text)):
            return ()
        subject = re.match(r'(?i)^(?:i\b|i[’\x27]m\b|we\b|we[’\x27]re\b|my\b|our\b|the\b|[A-Z][\w-]+\s+(?:is|has|was|will|needs?|[a-z]+ed)\b)',text)
        reference = facts and re.match(r"(?i)^(?:it|they|he|she|this|that)(?:['’](?:s|re|ve|ll|d)|\b)\s*",text)
        if not subject and not reference:
            return ()
        facts.append(text)
    if not any(re.search(r'\b(?:i|we|my|our)\b', p, re.I) for p in facts):
        return ()
    return tuple(facts)


def _fact_draft(turn, pieces, prior=()):
    """Compile a draft from declarative source clauses and its explicit purpose.

    Additional requested operations, questions, hypothetical or quoted facts
    are delegated to the existing compound reader.
    """
    commands = [(i, match) for i, p in enumerate(pieces) if (match := _DRAFT_FROM_FACTS.fullmatch(p))]
    generic = None
    if not commands:
        from . import deliverable
        options=[]
        for i,piece in enumerate(pieces):
            if re.match(r'(?i)^(?:please\s+|(?:can|could|would) you\s+)?(?:write|draft|compose|prepare)\b',piece):
                parsed=deliverable.parse_message(piece)
                if parsed:
                    options.append((i,parsed))
        if len(options)==1:
            i,generic=options[0]
            commands=[(i,None)]
    if len(commands) != 1:
        return
    index, command = commands[0]
    if generic:
        recipient=generic['name'] or ('the '+generic['role'] if generic['role'] else 'the recipient')
        purpose=generic['content']
        if re.fullmatch(r'(?i)in (?:one|two|three|\d+) (?:sentences?|lines?|words?)',purpose):
            purpose=''
    else:
        recipient, purpose = command['recipient'], command['purpose'] or ''
    purpose, presentation = _message_payload(purpose)
    if re.search(r'\b(?:and then|also|calculate|compare|choose|list|prices|quotes|options|sum|total)\b', purpose, re.I):
        return
    content_clauses=[]
    for i,piece in enumerate(pieces):
        if i==index:
            continue
        style=_message_style(piece)
        if style:
            presentation=(*presentation,style)
        else:
            content_clauses.append(piece)
    manner=[p for p in content_clauses if re.fullmatch(r'(?i)how (?:can|should|do) (?:i|we) .+?\s+(?:politely|tactfully|professionally|formally)[.!?]*',p)]
    if len(manner)==1 and not purpose:
        purpose='to '+re.fullmatch(r'(?i)how (?:can|should|do) (?:i|we) (.+?)\s+(?:politely|tactfully|professionally|formally)[.!?]*',manner[0])[1]
        content_clauses.remove(manner[0])
    source = [(turn,p) for p in _assertions(content_clauses)]
    if content_clauses and not source:
        return
    if not source and prior and (re.search(r'(?i)\b(?:this|that|it|the details|the situation)\b',purpose)
                                 or any(re.search(r'\b'+re.escape(recipient)+r'\b',p,re.I) for p in prior[1])):
        earlier, earlier_pieces = prior
        source = [(earlier,p) for p in _assertions(earlier_pieces)]
    if not source:
        return
    projected = [(at,_from_sender(p,recipient)) for at,p in source]
    content = [p for _,p in projected]
    # A sender's explicitly stated acceptance or refusal is the action of
    # the message. It should be expressed directly to its recipient.
    performed = False
    if not purpose:
        from .deliverable import _answer_verb
        acts = [(i,p) for i,sentence in enumerate(content)
                if (p := re.fullmatch(r"(?i)(?:I|We)\s+(?:need|want|would like)\s+to\s+([a-z]+(?: (?:down|up))?)\s+(.+?)(?:\s+because\s+(.+))?",sentence))
                and _answer_verb(p[1]) and re.search(r'(?i)\b(?:invitation|invite|offer|request)\b',p[2])]
        if len(acts)==1:
            performed = True
            i, perform = acts[0]
            sense=_answer_verb(perform[1])
            reason=(' because '+perform[3]) if perform[3] and not re.search(r'(?i)\b(?:that|this|it)\s*$',perform[3]) else ''
            content[i:i+1] = ['Thank you for thinking of me',"I'm sorry I can't accept"+reason if sense=='no' else "I'd be happy to accept"+reason]
            projected[i:i+1] = [(source[i][0],sentence) for sentence in content[i:i+2]]
    intent = re.fullmatch(r'(?i)(?:asking|requesting)(?:\s+(them|him|her|you))?\s+to\s+(.+)', purpose.strip(' .!?'))
    if intent:
        content.append(("Could you " if intent[1] else "I'd like to ") + intent[2] + ("?" if intent[1] else ""))
    elif (ask := re.fullmatch(r'(?i)(?:asking|requesting)(?:\s+(?:them|him|her|you))?\s+(for|if|whether|when|what|where|how)\s+(.+)',purpose.strip(' .!?'))):
        from .writer_agent import question
        content.append(question(ask[1]+' '+ask[2], 'neutral'))
    elif (ask := re.fullmatch(r'(?i)requesting\s+(.+)',purpose.strip(' .!?'))):
        from .writer_agent import question
        content.append(question('for '+ask[1],'neutral'))
    elif (ask := re.fullmatch(r'(?i)(?:thanking|apologi[sz]ing)(?:\s+(?:them|him|her|you))?\s+for\s+(.+)',purpose.strip(' .!?'))):
        content.append(("Thank you for " if purpose.lower().startswith('thank') else "I'm sorry for ") + ask[1])
    elif purpose.lower().startswith('to '):
        content.append("I'd like "+purpose)
    elif purpose and not re.fullmatch(r'(?i)(?:confirming|explaining|about|regarding|letting)\s+(?:that|this|(?:the |these |those |my |our )?[\w -]{1,45})', purpose.strip(' .!?')):
        return
    elif not purpose and not performed and content==[p for _,p in projected] and generic is None:
        return
    if generic and generic.get('purpose')=='apology' and not any(re.search(r'(?i)\bsorry\b|\bapologi',p) for p in content):
        content.append("I'm sorry for the inconvenience")
    body = '. '.join(content)
    if len(content)>len(projected):
        projected.extend((turn,p) for p in content[len(projected):])
    schedule = tuple(ScheduleFact(field,item[0],at) for field,pattern in SCHEDULE_PATTERNS.items()
                     for at,p in projected for item in re.finditer(pattern,p,re.I))
    return Message(recipient, body, turn=turn, schedule=schedule, source_body=body,presentation=presentation)


def _literal_revision(message, clause, turn):
    """Apply an explicit replacement to one grounded span and keep every other fact."""
    text = clause.strip(' .!?')
    marker=REVISION.match(text)
    if marker and re.match(r'(?i)^(?:replace|change|swap)\b',text[marker.end():]):
        text=text[marker.end():]
    # A preservation command following the replacement governs the edit,
    # not the replacement value itself.
    text=re.split(r'(?i)(?:,\s*|\s+and\s+)(?:keep|leave|do not change|don.t change)\s+(?:everything else|the rest|the same|(?:the )?(?:day|time|date|location|recipient))\b',text,maxsplit=1)[0].strip()
    match = re.fullmatch(r"(?i)(?:please\s+)?(?:replace|change|swap)\s+(.+?)\s+(?:with|to|for)\s+(.+)",text)
    if match:
        old,new = match.groups()
    else:
        match = re.fullmatch(r"(?i)(?:actually[,\s]+|correction[,\s]+)?(.+?)\s+(?:instead of|rather than)\s+(.+)",text)
        if not match:
            return
        new,old = match.groups()
    old,new = old.strip(' "\u201c\u201d'),new.strip(' "\u201c\u201d')
    if not old or not new or len(old)>100 or len(new)>120 or re.search(r'\b(?:maybe|might|if|perhaps|could)\b',new,re.I):
        return
    if _schedule_fields(new) or _schedule_fields(old):
        return
    spans = list(re.finditer(r'(?<!\w)'+re.escape(old)+r'(?!\w)',message.body,re.I))
    recipient_match = message.recipient.casefold()==old.casefold()
    if len(spans)+recipient_match != 1:
        return replace(message,blocker=f"Which detail should I replace with {new}?",updated_turn=turn)
    if recipient_match:
        return replace(message,recipient=new,blocker='',updated_turn=turn)
    span=spans[0]
    body=message.body[:span.start()]+new+message.body[span.end():]
    schedule=[]
    for field,pattern in SCHEDULE_PATTERNS.items():
        previous = [f for f in message.schedule if f.field==field]
        for item in re.finditer(pattern,body,re.I):
            same=next((f for f in previous if _clock_key(f.value)==_clock_key(item[0])),None)
            schedule.append(same or ScheduleFact(field,item[0],turn))
    return replace(message,body=body,schedule=tuple(schedule),blocker='',updated_turn=turn)


def read_message(messages, segments=None):
    message = Message()
    from itertools import groupby
    ordered = list(_clauses(messages) if segments is None else segments)
    compiled = {}
    continuation_turns = set()
    prior = ()
    for turn, group in groupby(ordered, key=lambda item: item[0]):
        pieces = [part for _, part in group]
        if any(_DRAFT_CONTINUATION.search(part.strip()) for part in pieces):
            continuation_turns.add(turn)
        if not any(message_relation(part) for part in pieces):
            draft = _fact_draft(turn, pieces, prior)
            if draft:
                compiled[turn] = draft
        prior = (turn,pieces)
    previous_user = -1
    for turn, clause in ordered:
        if turn != previous_user:
            recent = previous_user in (message.turn,message.updated_turn) or any(f.turn==previous_user for f in message.schedule)
            previous_user = turn
        if turn in compiled:
            message = compiled[turn]
            continue
        if re.match(r"(?i)^\s*(?:if|suppose|maybe|what if)\b", clause):
            continue
        if message.body and message.turn==turn:
            style = _message_style(clause)
            if style:
                message = replace(message,presentation=(*message.presentation,style))
                continue
            addition = _MESSAGE_ADDITION.fullmatch(clause.rstrip(' .!?'))
            if addition and (not addition['recipient'] or addition['recipient'].casefold() in
                             (message.recipient.casefold(),'him','her','them')):
                body, presentation = _message_payload(addition['body'])
                # An explicitly appended statement belongs to the existing
                # recipient and the same source turn.
                projected = _from_sender(body,message.recipient,message.body)
                full = message.body.rstrip(' .!?') + '. ' + projected[:1].upper() + projected[1:]
                schedule = tuple(ScheduleFact(field,item[0],turn) for field,pattern in SCHEDULE_PATTERNS.items()
                                 for item in re.finditer(pattern,full,re.I))
                message = replace(message,body=full,source_body=full,schedule=schedule,
                                  presentation=(*message.presentation,*presentation))
                continue
        match = message_relation(clause)
        if match and not re.search(r'\b(?:could|might|maybe|says?|said)\b', clause[:match.start()], re.I):
            payload, presentation = _message_payload(match[2])
            body = _from_sender(payload, match[1])
            schedule = tuple(ScheduleFact(field, item[0], turn) for field, pattern in SCHEDULE_PATTERNS.items()
                             for item in re.finditer(pattern, body, re.I))
            message = Message(match[1], body, turn=turn, schedule=schedule, source_body=body,presentation=presentation)
            continue
        reference = _DRAFT_REFERENCE.search(clause)
        scoped = recent or message.turn == turn or bool(reference) or turn in continuation_turns
        if message.pending_schedule and recent:
            from .task_reply import affirmation
            correction, source_turn = message.pending_schedule
            asked = (source_turn+1 < len(messages) and messages[source_turn+1]['role']=='assistant'
                     and messages[source_turn+1]['content'].strip()==message.blocker)
            confirmation = _DRAFT_REFERENCE.sub('',clause).strip(' ,.!?') if reference else clause
            confirmed = affirmation(confirmation) if confirmation else True if reference else None
            if asked and confirmed is True:
                message = replace(_revise_schedule(message,correction,source_turn),pending_schedule=None,updated_turn=turn)
                continue
            if asked and confirmed is False:
                message = replace(message,pending_schedule=None,blocker='',updated_turn=-1)
                continue
        if message.body and scoped:
            if reference:
                clause = _DRAFT_REFERENCE.sub('',clause).strip()
            literal = _literal_revision(message,clause,turn)
            if literal:
                message=literal
                continue
            shift = _shift(clause)
            if shift:
                message = _schedule_update(message,_move_schedule(message,shift,turn),turn)
                continue
            swap = re.fullmatch(rf"(?i)(?:scratch|replace|forget)\s+({DAY})\s*(?:,|with)\s*({DAY})(?: works better| instead)?[.!]?", clause)
            if swap:
                message = _schedule_update(message,_revise_schedule(message,f"{swap[2]} instead of {swap[1]}",turn),turn)
                continue
        if not scoped:
            fix = REVISION.match(clause) or _FIELD_EDIT.match(clause)
            correction = clause[fix.end():].strip(' .!') if fix else ''
            if message.body and message.schedule and correction and _schedule_fields(correction):
                # A date/time edit after an intervening task has a plausible
                # prior owner, but the user has not identified it.
                message = replace(message,blocker=f"Is this change for the message to {message.recipient}?",
                                  pending_schedule=(correction,turn),updated_turn=turn)
            continue
        fix = REVISION.match(clause)
        if not fix:
            fix = _FIELD_EDIT.match(clause)
        replacement = re.split(r'\s+(?:instead of|rather than)\s+', clause, maxsplit=1, flags=re.I)
        explicit_pair = len(replacement) == 2 and _schedule_fields(replacement[0])
        bare_fields = bool(_schedule_fields(clause.strip(' .!'))) and (recent or bool(reference)) and bool(message.schedule or message.blocker)
        if not message.body or not (fix or explicit_pair or bare_fields):
            continue
        body = clause[fix.end():] if fix else clause
        if re.search(r'\b(?:if|might|could|maybe|would|perhaps|not sure)\b', body, re.I):
            continue
        correction = re.split(r"\s*(?:[,;]|\band\b)\s*(?=(?:write|draft|compose)\b)", body, maxsplit=1, flags=re.I)[0]
        correction = correction.strip().rstrip('!?')
        if not re.search(r"(?i)[ap]\.m\.$", correction):
            correction = correction.rstrip('.')
        if not _schedule_fields(correction) and not re.search(
                rf"(?i){DAY}|{TIME}|\b(?:time|day|date|week|weekend|tomorrow|tonight|today|morning|afternoon|evening|later|earlier)\b",
                correction):
            # "make it 25 minutes", "change it to 30 cupcakes": not the schedule; the message reviser takes it
            continue
        message = _schedule_update(message,_revise_schedule(message, re.sub(r'(?i)\s+instead$', '', correction), turn),turn)
    return message


def _option_fact(option, facts, pattern, allowed=('current',)):
    for fact in reversed(facts):
        if fact['status'] not in allowed:
            continue
        match = re.fullmatch(rf"{re.escape(option)}\s+{pattern}", fact['text'].strip(' .!?'), re.I)
        if match:
            return match
    return None


_ACCESS_PATTERNS = {
    'wheelchair': r"(?:is\s+(?P<neg>not\s+)?wheelchair accessible|(?P<no>has no|lacks)\s+wheelchair access|has wheelchair access)",
    'step_free': r"(?:is\s+(?P<neg>not\s+)?step[- ]free|(?P<no>has no|lacks)\s+step[- ]free access|has step[- ]free access|(?P<steps>has steps only))",
}


def decision_request(task, reading):
    """Translate the shared reading into inputs that the decision solver can use directly."""
    from .request_reading import WEEKDAYS

    facts = reading.sourced_facts
    clauses = '\n'.join(fact['text'] for fact in facts if fact['status'] == 'current')
    limits = dict(reading.hard_constraints.get('choice', {}))
    if 'budget' in limits:
        limits['cost'] = Decimal(limits.pop('budget'))
    seats = list(re.finditer(r"\b(?:need|require|must have)\s+at least\s+(\d+)\s+(?:seats|places)", clauses, re.I))
    if seats:
        limits['seats'] = int(seats[-1][1])
    prices = option_prices(facts)
    frame = reading.choice_frame
    options = []
    for name in task.options:
        price = prices.get(name.casefold())
        capacity = _option_fact(name, facts, r"(?:seats|holds|fits)\s+(\d+)")
        arrival = _option_fact(name, facts, rf"(?:arrives?|will arrive|is ready)\s+(?:on\s+)?({'|'.join(WEEKDAYS)})")
        access = {}
        for field, pattern in _ACCESS_PATTERNS.items():
            match = _option_fact(name, facts, pattern, ('current', 'negated'))
            access[field] = not any(match.groupdict().values()) if match else None
        known = dict(cost=Decimal(price[1]) if price else None, seats=int(capacity[1]) if capacity else None,
                     arrival=arrival[1].casefold() if arrival else None, **access)
        known.update(reading.decision_facts.get(name.casefold(), {}))
        if frame and frame.currency and known['cost'] is not None:
            unit = frame.currencies.get(name.casefold(), '$')
            if unit != frame.currency:
                known['cost'] = None
        options.append(DecisionOption(name=name, **known))
    preference = frame.preference if frame else _comparison_priority(clauses)
    # When several shipping requirements are satisfied, compare verified prices.
    # A budget alone only establishes eligibility, as in an explicit bare choice.
    if not preference and {'cost', 'deadline'} <= limits.keys() and all(option.cost is not None for option in options):
        preference = 'cost'
    unmeasured = '' if preference else _unmeasured_quality(clauses)
    names = [option.name for option in options]
    scores, rated = ((), '')
    if unmeasured:
        scores = _quality_scores(names, clauses)
        rated = _user_rated(names, clauses)
    return DecisionRequest(tuple(options), limits, preference, unmeasured, scores, rated)


def _compare_option(option, limits, preference):
    from .decision_facts import date_key

    reasons, missing, violations, measured = [], [], [], {}
    for name in ('cost', 'seats'):
        threshold = limits.get(name)
        if threshold is None and name != preference:
            continue
        label = 'budget' if name == 'cost' else 'minimum seating'
        value = getattr(option, name)
        if value is None:
            missing.append('price' if name == 'cost' else 'capacity')
            continue
        measured[name] = value
        if threshold is None:
            continue
        text = f'it costs ${value:,}' if name == 'cost' else f'it seats {value}'
        bound = f'the {label} of ' + (f'${threshold:,}' if name == 'cost' else str(threshold))
        over = value > threshold or (value == threshold and limits.get('cost_exclusive'))
        if (over if name == 'cost' else value < threshold):
            violations.append(f'{text}, outside {bound}')
        else:
            reasons.append(f'{text}, which meets {bound}')
    deadline = limits.get('deadline')
    if deadline or preference == 'arrival':
        arrival, required = date_key(option.arrival), date_key(deadline)
        strict = limits.get('deadline_exclusive')
        if not arrival or (deadline and (not required or arrival[0] != required[0])):
            missing.append('arrival day')
        else:
            measured['arrival'] = arrival
            if deadline:
                edge = 'before' if strict else 'by'
                if arrival[1] > required[1] or (strict and arrival[1] == required[1]):
                    violations.append(f'it arrives {arrival[2]}, failing the requirement to arrive {edge} {required[2]}')
                else:
                    reasons.append(re.sub(r'\bthe the\b', 'the', f'it arrives {arrival[2]}, {edge} the {required[2]} deadline'))
    use_at = limits.get('use_at')
    if use_at is not None:                 # "I train at 11pm": the option must still be open then
        shut, opens = option.open_until, option.open_from
        at = use_at % 1440 if opens is not None and (shut is None or shut <= 1440) else use_at
        if shut is None and opens is None:
            missing.append('opening hours')
        elif opens is not None and at < opens:
            violations.append(f'it opens at {clock_words(opens)}, after {clock_words(at)} when you need it')
        elif shut is not None and shut < at:
            violations.append(f'it closes at {clock_words(shut)}, before {clock_words(at)} when you need it')
        else:
            reasons.append(f'it is open at {clock_words(at)}')
    for name, label in (('wheelchair', 'wheelchair access'), ('step_free', 'step-free access')):
        if not limits.get(name):
            continue
        supported = getattr(option, name)
        if supported is None and name == 'wheelchair' and option.step_free is False:
            violations.append('it has steps and no step-free way in')   # steps with no ramp also shut out a wheelchair
        elif supported is None:
            missing.append(label)
        elif not supported:
            violations.append(f'it lacks {label}')
        else:
            reasons.append(f'it has {label}')
    return reasons, missing, violations, measured


def solve_decision(request):
    """Compare typed option facts against the same bounds for each option."""
    limits, preference = request.limits, request.preference
    if not limits and not preference and not (request.unmeasured and getattr(request, 'quality_scores', ())):
        return None                               # a measured preference ("I carry it every day") is enough to decide
    viable, unknown, rejected = {}, {}, {}
    for option in request.options:
        reasons, missing, violations, measured = _compare_option(option, limits, preference)
        if violations:
            rejected[option.name] = ' and '.join(violations)
        elif missing:
            unknown[option.name] = missing
        else:
            viable[option.name] = reasons, measured
    if len(viable) == 1 and viable[next(iter(viable))][0] and not unknown:
        picked, (reasons, _) = next(iter(viable.items()))
        comparisons = [f"I ruled out {option} because {reason}" for option, reason in rejected.items()]
        comparisons += [f"I couldn't verify {' and '.join(missing)} for {option}" for option, missing in unknown.items()]
        rationale = ' and '.join(reasons)
        return picked, rationale, comparisons
    if unknown:
        fields = ', '.join(f"{option}: {' and '.join(missing)}" for option, missing in unknown.items())
        return None, f"I need these details to check the options: {fields}.", []
    if viable:
        if preference and all(preference in details[1] for details in viable.values()):
            values = {option: details[1][preference] for option, details in viable.items()}
            if preference == 'arrival':
                if len({value[0] for value in values.values()}) != 1:
                    return None, "I need the arrival dates on the same calendar to compare them.", []
                picked = min(values, key=values.get)
                if sum(value == values[picked] for value in values.values()) == 1:
                    comparisons = [f"{option} arrives {value[2]}" for option, value in values.items() if option != picked]
                    comparisons += [f"I ruled out {option} because {reason}" for option, reason in rejected.items()]
                    return picked, f"it arrives earliest, on {values[picked][2]}", comparisons
                return None, f"The earliest qualifying options tie on {values[picked][2]}.", []
            best = (min if preference == 'cost' else max)(values.values())
            leads = [option for option, value in values.items() if value == best]
            if len(leads) == 1:
                picked = leads[0]
                unit = '$' if preference == 'cost' else ''
                suffix = '' if preference == 'cost' else ' seats'
                others = ', '.join(f"{unit}{value:,}{suffix} for {option}" for option, value in values.items() if option != picked)
                verb = 'costs' if preference == 'cost' else 'has'
                meets = 'meets the requirements and ' if viable[picked][0] else ''
                contrast = [f"I ruled out {option} because {reason}" for option, reason in rejected.items()]
                rationale = f"it {meets}{verb} {unit}{best:,}{suffix}"
                return picked, rationale, [f"Compared with {others}", *contrast]
        names = ' and '.join(viable)
        group = 'both' if len(viable) == 2 else 'all'
        if request.unmeasured and len(viable) >= 2:
            fit = (f"{group} fit the ${limits['cost']:,} budget" if limits.get('cost') is not None
                   else f"{group} meet the requirements")
            scores = {name: (score, shown) for name, score, shown in request.quality_scores if name in viable}
            if len(scores) == len(viable):
                best = max(score for score, _ in scores.values())
                leads = [name for name, (score, _) in scores.items() if score == best]
                if len(leads) == 1:
                    picked = leads[0]
                    others = ', '.join(f"{shown} for {name}" for name, (_, shown) in scores.items() if name != picked)
                    contrast = [f"I ruled out {option} because {reason}" for option, reason in rejected.items()]
                    quality = request.unmeasured.replace('which one is ', '')
                    lower = best <= 0 and all(score <= 0 for score, _ in scores.values())
                    said = ('it is lighter' if quality == 'weight' and lower else f"it has less {quality}" if lower
                            else f"it has more {quality}")
                    return (picked, f"{fit} and {said} ({scores[picked][1]} against {others.replace(' for ', ' for the ')})",
                            [f"Compared with {others}", *contrast])
            if request.user_rated in viable:
                quality = request.unmeasured.replace('which one is ', '')
                return (request.user_rated, f"{fit} and you said it is {quality}",
                        [f"If {quality} is not what you care about most, tell me what is"])
            return None, f"{names} {group} meet the requirements, so the choice comes down to {request.unmeasured}.", [
                "I can't weigh that from what you've told me yet; tell me how they differ on it"]
        if preference and all(preference in details[1] for details in viable.values()):
            value = next(iter(viable.values()))[1][preference]
            shared = f'cost ${value:,}' if preference == 'cost' else f'have {value} seats'
            return None, f"{names} {group} remain tied.", [f"They {shared}"]
        return None, f"{names} {group} remain tied.", ['The stated requirements do not distinguish them']
    bound_labels = {
        'cost': 'budget of $', 'seats': 'minimum seating of ', 'deadline': 'deadline of ',
        'wheelchair': 'wheelchair access requirement', 'step_free': 'step-free access requirement',
    }
    bounds = ' and '.join(bound_labels[name] + ('' if value is True else f'{value:,}' if name == 'cost' else str(value))
                          for name, value in limits.items() if name in bound_labels)
    if limits.get('use_at') is not None:                     # shut when the user goes: a limit with no label above
        bounds += (' and ' if bounds else '') + 'opening hours you need'
    bounds = bounds or 'requirements you gave'
    none = 'Neither option' if len(request.options) == 2 else 'No option'
    return None, f"{none} meets the {bounds}.", [f"{option}: {reason}" for option, reason in rejected.items()]


def choice_text(picked, rationale, ask, lead="I'd choose", grounded=False):
    from .decision_facts import CHOICE_CUE
    if not picked:
        return rationale
    # Explicit legacy picks keep their existing output contract.
    # A bare "Pick X or Y." keeps its bare answer; asking for help to decide asks for the deciding reason too.
    helped = re.search(r"(?i)\bhelp\s+(?:me|us)\b", ask)
    wants_rationale = ASK_REASON.search(ask) or (not DRAFT.search(ask) and
                      (CHOICE_CUE.search(ask) or (grounded and (helped or not CHOOSE.search(ask)) and bool(rationale))))
    explanation = f" because {rationale}" if wants_rationale else ''
    return f"{lead} {picked}{explanation}."


def choice_contrast(alternatives, ask):
    if not ASK_REASON.search(ask):
        return ''
    contrast = next((item.removeprefix('Compared with ') for item in alternatives
                     if item.startswith('Compared with ')), '')
    return f' The comparison was with {contrast.rstrip(".")}.' if contrast else ''


# A comparative over a quality ("more data", "better battery", "comfier") states what the user
# wants more of; bounds ("no more than", "less than $40") and price words are not qualities.
_QUALITY = re.compile(r"(?i)(?<!no )\b(?:more|fewer|less|better|most)\s+(?!than\b|expensive\b|costly\b|money\b|cash\b|of\b|to\b)([a-z]{3,})"
                      r"|(?:\b(?:is|are|was|feels?|seems?|looks?|sounds?|much|way|far|lot|bit|slightly|even)\s+)([a-z]{3,}ier)\b"
                      r"|\b([a-z]{3,}ier)(?=\s+than\b)")


def _unmeasured_quality(clauses):
    match = _QUALITY.search(clauses)
    quality = (match[1] or match[2] or match[3]).casefold() if match else ''
    if not quality or quality in {'earlier', 'seats', 'seating'}:
        return ''                                                       # measured by option facts
    return quality if match[1] else f"which one is {quality}"


_FEWER = re.compile(r"(?i)\b(?:less|fewer|smaller|lower|shorter|least|fewest)\s+[a-z]")
_HAS_AMOUNT = r"(?:has|have|gives?|offers?|includes?|comes\s+with|gets?|holds?|lasts?|with|is|runs?)"


def _option_spans(names, text):
    """Each option's own stretch of text: from its name to the next option name or sentence end."""
    aliases = {name.casefold(): name for name in names}
    tails = {name.split()[-1].casefold() for name in names if len(name.split()) > 1}
    if len(tails) == 1 and all(len(name.split()) > 1 for name in names):
        # "Haven sofa" and "Loft sofa" share their head noun, so "Haven" alone names the option.
        aliases.update({name.rsplit(' ', 1)[0].casefold(): name for name in names})
    pattern = '|'.join(re.escape(alias) for alias in sorted(aliases, key=len, reverse=True))
    marks = list(re.finditer(rf"(?i)\b(?:{pattern})\b|[.?!;]", text))
    for mark, following in zip(marks, marks[1:] + [None]):
        if mark[0] in '.?!;':
            continue
        owner = aliases[mark[0].casefold()]
        yield owner, text[mark.end():following.start() if following else len(text)]


def _quality_scores(names, clauses):
    """"Brightnet has 20GB and Tello Plus has 8GB": one number in one shared unit per option."""
    found = {}
    for owner, span in _option_spans(names, clauses):
        amount = re.match(rf"(?i)\s*['’]?s?\s*{_HAS_AMOUNT}\s+(?:about\s+|around\s+|up\s+to\s+|only\s+|just\s+)?"
                          r"(\d+(?:\.\d+)?)\s*([a-z]{1,12})\b", span)
        if amount and amount[2].casefold() not in {'a', 'an', 'the', 'and', 'or', 'per', 'for'}:
            found[owner] = (Decimal(amount[1]), amount[2])
    if len(found) != len(names) or len({unit.casefold() for _, unit in found.values()}) != 1:
        return ()
    sign = -1 if _FEWER.search(clauses) else 1
    return tuple((name, sign * value, f"{value:g}{unit if len(unit) <= 3 else ' ' + unit}")
                 for name, (value, unit) in found.items())


def _user_rated(names, clauses):
    """The single option the user called more-something: "Haven is much comfier"."""
    rated = {owner for owner, span in _option_spans(names, clauses)
             if re.match(r"(?i)\s*(?:sofa\s+|one\s+)?(?:is|feels|seems|looks|sounds)\s+(?:much\s+|a\s+lot\s+|way\s+|far\s+|"
                         r"a\s+bit\s+|slightly\s+|definitely\s+)?(?:[a-z]{3,}ier|more\s+[a-z]{3,}|better)\b", span)}
    return rated.pop() if len(rated) == 1 else ''


def _comparison_priority(clauses):
    """Only rank verified options on a preference the user actually stated."""
    cost = re.search(r"\b(?:prefer|prioriti[sz]e|want)\s+(?:the\s+)?(?:cheaper|cheapest|lowest cost|lower cost)\b", clauses, re.I)
    seats = re.search(r"\b(?:prefer|prioriti[sz]e|want)\s+(?:the\s+)?(?:more seats|most seats|more seating|most seating)\b", clauses, re.I)
    arrival = re.search(r'\bearliest (?:arrival|delivery|pickup)\b|\b(?:arrives|delivers) (?:first|soonest)\b', clauses, re.I)
    priorities = [field for field, match in [('cost', cost), ('seats', seats), ('arrival', arrival)] if match]
    return priorities[0] if len(priorities) == 1 else None


def _choice_outcome(reading, request, ask, dependent, questions):
    from .compound_tasks import choice_reply
    frame = reading.choice_frame
    if frame and frame.blocker:
        reason = frame.blocker if questions else frame.blocker.rstrip('?') + '.'
        return (None, reason, []), reason
    if frame and frame.option_conflicts:
        relevant = set(request.limits)
        if request.preference:
            relevant.add(request.preference)
        if 'deadline' in relevant:
            relevant.add('arrival')
        if 'cost' in relevant:
            relevant.add('currency')
        for option in request.options:
            for (name, field), (first, second) in frame.option_conflicts.items():
                if name == option.name.casefold() and field in relevant:
                    label = {'cost':'price','seats':'capacity','arrival':'ready date',
                             'currency':'currency','wheelchair':'wheelchair access','step_free':'step-free access'}[field]
                    message = f'I have conflicting values for {option.name} ({first} and {second}).'
                    if questions:
                        message += f' What is the confirmed {label}?'
                    return (None, message, []), message
    if frame and request.preference == 'cost' and not frame.currency:
        currencies = {frame.currencies.get(option.name.casefold(), '$')
                      for option in request.options if option.cost is not None}
        if len(currencies) > 1:
            text = 'The prices use different currencies. What are the prices in a single currency?' if questions else \
                   'The prices use different currencies, so I cannot compare them directly.'
            return (None, text, []), text
    outcome = solve_decision(request)
    if not outcome:
        return None, None
    selected, reason, alternatives = outcome
    visible = choice_reply(selected, reason, ask, dependent, questions)
    if selected:
        visible += choice_contrast(alternatives, ask)
    if frame and not selected and frame.currency and reason.startswith('I need these details'):
        mismatched = [option.name for option in request.options if option.cost is None
                      and frame.currencies.get(option.name.casefold())
                      and frame.currencies[option.name.casefold()] != frame.currency
                      and f'{option.name}: price' in reason]
        if mismatched and questions:
            names = ' and '.join(mismatched)
            visible = f'What is the price in {frame.currency} for {names}?'
    if visible.startswith(('Neither option', 'No option')) and alternatives:
        visible += ' ' + '. '.join(alternatives) + '.'
    currency = frame.currency if frame else ''
    if not currency and frame:
        currencies = {frame.currencies.get(option.name.casefold(), '$')
                      for option in request.options if option.cost is not None}
        if len(currencies) == 1:
            currency = next(iter(currencies))
    if currency and currency != '$':
        if len(currency) == 1:                    # a symbol stands before the figure: "£540"
            visible = re.sub(r'\$(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)', lambda m: currency + m[1], visible)
        else:
            visible = re.sub(r'\$(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)', lambda m: f'{m[1]} {currency}', visible)
    return outcome, visible


def build(reading, messages, message=None):
    """Produce each supported deliverable independently, preserving useful partial replies."""
    from .reply_completion import supported_choice
    from . import compound_tasks, plan_tasks
    tasks = reading.tasks
    actions = {task.action for task in tasks}
    if not actions & {'draft', 'decide', 'plan'}:
        return None
    clauses = '\n'.join(f['text'] for f in reading.sourced_facts if f['status'] == 'current')
    choice = next((task for task in tasks if task.action == 'decide'), None)
    draft = next((task for task in tasks if task.action == 'draft'), None)
    calculation = next((task for task in tasks if task.action == 'calculate'), None)
    parts, selected, comparison = [], None, None
    plan_task = next((task for task in tasks if task.plan), None)
    state = None
    plan_status = None
    if plan_task:
        plan = plan_task.plan
        visible, plan_status = plan_tasks.build(plan)
        parts.append(('plan', visible))
    value = None
    decision_state = 'missing'
    ask = messages[-1]['content']
    questions = not reading.hard_constraints.get('no_questions')
    if calculation:
        value, answer = compound_tasks.arithmetic(calculation.object)
        parts.append(('calculate', answer))
    if choice and not choice.options:
        parts.append(('decide', 'What options should I choose between?'))
    elif choice:
        request = reading.decision or decision_request(choice, reading)
        result, decision_text = _choice_outcome(reading, request, ask,
                                                bool(draft and 'decide' in draft.depends_on), questions)
        if result:
            selected, rationale, alternatives = result
            parts.append(('decide', decision_text))
            decision_state = ('settled' if selected else 'impossible' if rationale.startswith(('No option', 'Neither option')) else 'missing')
            comparison = dict(selected=selected, rationale=rationale, alternatives=alternatives)
        elif draft or reading.decision_facts:
            from dataclasses import replace
            supported = supported_choice(replace(reading, options=list(choice.options)), ask)
            if supported:
                selected = supported['choice']
                comparison = supported['choice_comparison']
                parts.append(('decide', supported['response']))
            else:
                parts.append(('decide', 'What requirement should decide between ' + ' and '.join(choice.options) + '?'))
    if draft:
        message = message if message is not None else read_message(messages)
        if calculation and 'calculate' in draft.depends_on:
            message = compound_tasks.with_result(message, value)
        if message.blocker:
            parts.append(('draft', message.blocker))
        elif message.recipient and message.body:
            body = message.body
            if re.match(r"^(?:The|A|An|Please|Just|It|This|That|Here|There)\b", body):
                body = body[0].lower() + body[1:]
            ending = '' if body.endswith(('.', '?', '!')) else '.'
            label = 'Draft with placeholders\n' if calculation and 'calculate' in draft.depends_on and value is None else ''
            greeting = _message_greeting(message)
            separator = "\n\n" if greeting=="Hello," or greeting.startswith("Dear ") else " "
            if separator=="\n\n":
                body=body[:1].upper()+body[1:]
            parts.append(('draft', f"{label}{greeting}{separator}{body}{ending}"))
        elif draft.object == 'invitation':
            state = compound_tasks.invite_state(clauses, ask, selected, decision_state, len(messages)-1,
                                                choice.options if choice else ())
            if state:
                parts.append(('draft', compound_tasks.invitation(state, ask=questions)))
            elif choice:
                parts.append(('draft', 'What event should the invite be for?'))
        elif choice:
            parts.append(('draft', 'What should the message say?'))
    if not parts:
        return None
    result = dict(route='chat/structured-message-tasks', response='\n\n'.join(text for _, text in parts),
                  completed_tasks=dict(parts), sources=[])
    if comparison:
        result['choice_comparison'] = comparison
    status = {}
    for action, visible in parts:
        ready = {
            'decide': selected is not None, 'calculate': value is not None, 'plan': plan_status,
            'draft': (bool(message and message.recipient and message.body and not message.blocker)
                      or not visible.endswith('?')) and not visible.startswith('Draft with placeholders'),
        }
        status[action] = 'complete' if ready[action] else 'blocked'
    result['deliverable_status'] = status
    if plan_task:
        state = dict(kind='plan', minutes=plan.minutes, fixed_steps=plan.steps, order=plan.order,
                     problem=plan.problem, turn=len(messages)-1)
        if plan.window:
            state['window'] = plan.window
        if plan.bounds:
            state['bounds'] = plan.bounds
    if state:
        state['status'] = status
    if state:
        result['compound_state'] = state
    if calculation and value is not None:
        result['compound_calculation'] = dict(value=value, expression=calculation.object, working=dict(parts)['calculate'])
    return result


def _message_greeting(message):
    if message.recipient.lower().startswith("the "):
        return "Hello,"
    if 'formal' in message.presentation:
        return f"Dear {message.recipient},"
    return f"Hi {message.recipient},"


def verify(reading, messages, candidate, message=None):
    """Verify that each requested part produces its deliverable or names its blocker."""
    parts = candidate['completed_tasks']
    from . import compound_tasks, plan_tasks
    if candidate['response'] != '\n\n'.join(parts.values()):
        return ['visible reply differs from the checked parts']
    clauses = '\n'.join(f['text'] for f in reading.sourced_facts if f['status'] == 'current')
    calculation = next((task for task in reading.tasks if task.action == 'calculate'), None)
    value = compound_tasks.arithmetic(calculation.object)[0] if calculation else None
    for task in reading.tasks:
        text = parts.get(task.action, '')
        if not text:
            return ['missing ' + task.action]
        if task.plan and text != plan_tasks.build(task.plan)[0]:
            return ['plan changes the requested steps, order, or duration']
        if task.action == 'calculate' and text != compound_tasks.arithmetic(task.object)[1]:
            return ['calculation does not match the supplied expression']
        if task.action == 'decide':
            dependent = any('decide' in other.depends_on for other in reading.tasks)
            request = reading.decision or decision_request(task, reading)
            checked, decision_text = _choice_outcome(reading, request, messages[-1]['content'], dependent,
                                                    not reading.hard_constraints.get('no_questions')) if task.options else (None, None)
            if checked:
                if text != decision_text:
                    return ['choice does not match the stated bounds and comparison']
            elif not re.search(r"(?i)^I'd\b|^What (?:requirement should decide|options should I choose) ", text):
                return ['missing choice, reason, or specific blocker']
        if task.action == 'draft':
            message = message if message is not None else read_message(messages)
            if calculation and 'calculate' in task.depends_on:
                message = compound_tasks.with_result(message, value)
            if message.blocker:
                if text != message.blocker:
                    return ['schedule correction needs a specific clarification']
            elif message.recipient and message.body:
                if not schedule_matches(message, text):
                    return ['draft changes or omits the confirmed day or time']
                body = text.removeprefix('Draft with placeholders\n')
                greeting = _message_greeting(message)
                if not body.casefold().startswith(greeting.casefold()) or message.body.casefold() not in body.casefold():
                    return ['draft omits confirmed details']
            elif (candidate.get('compound_state') or {}).get('kind') == 'invite':
                selected = (candidate.get('choice_comparison') or {}).get('selected')
                option_task = next((other for other in reading.tasks if other.action == 'decide'), None)
                state = compound_tasks.invite_state(clauses, messages[-1]['content'], selected,
                                                    candidate['compound_state']['decision'], len(messages)-1,
                                                    option_task.options if option_task else ())
                observed = {key: value for key, value in candidate['compound_state'].items() if key != 'status'}
                if state != observed or text != compound_tasks.invitation(
                        state, ask=not reading.hard_constraints.get('no_questions')):
                    return ['invitation does not match the current facts']
            elif not re.match(r'(?i)(?:Hi |What event |What should the message say)', text):
                return ['missing sendable text']
    if reading.hard_constraints.get('sentences') and len(SENTENCE_BREAK.split(candidate['response'])) > 1:
        return ['sentence limit exceeded']
    if reading.hard_constraints.get('no_questions') and '?' in candidate['response']:
        return ['questions prohibited']
    return []


def schedule_matches(message, draft):
    """Check both fields, including stale values appended to an otherwise valid draft."""
    for field, pattern in SCHEDULE_PATTERNS.items():
        expected = sorted(_clock_key(fact.value) for fact in message.schedule if fact.field == field)
        actual = sorted(_clock_key(value) for value in re.findall(pattern, draft, re.I))
        if expected != actual:
            return False
    return True
