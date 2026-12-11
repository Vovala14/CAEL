"""Check practical requests by action, subject and constraints in normal chat."""
from dataclasses import dataclass, replace
import os
import re

from . import answer_guard, chat_compose, chat_social, output_contract, practical_actions, word_senses


_NUMBER = dict(zip('one two three four five six seven eight nine ten eleven twelve'.split(), range(1, 13)))
_N = r'\d+|' + '|'.join(_NUMBER)
_COUNT = re.compile(
    rf"\b(?:exactly|(?:give me|suggest|list|recommend|come up with|what are|propose|name)"
    rf"(?: exactly)?) (?P<number>{_N})\b", re.I)
_MINUTES = re.compile(
    rf"\b(?:(?P<bound>under|within|less than|no more than|at most|in)|(?:i|we) (?:have|can spare)) "
    rf"(?P<number>{_N}) minutes?\b", re.I)
_ACT = re.compile(
    r"(?:^|(?<=[.!?;]) )(?:(?:please|can you|could you) )?(?:"
    r"suggest|list|give me|recommend|come up with|draft|write|what (?:can|could|should) (?:i|we)|"
    r"what are|how (?:can|do|could|should) (?:i|we))\b", re.I)
_EDIT = re.compile(rf"(?:(?:actually|instead),?\s*)?make (?:it|that) (?P<count>{_N})"
                   rf"(?: and keep (?:it|each) (?P<cap>.+))?[.?!]*", re.I)
_UNSUPPORTED = re.compile(
    r"\b(?:diagnos\w*|prescription|medication|allerg\w*|depression|therapy|"
    r"legal(?:ly)?|tax advice|raw meat|raw chicken|frozen meat|without any water)\b", re.I)
_EXCLUSIVE = re.compile(
    r"\b(?:(?:using|with|have|use) (?:just|only|nothing but)|(?:i|we) (?:only have|can only use)|"
    r"the only (?:appliances|equipment|tools|ingredients) (?:i have|we have) are|only available:?|and only) ([^.!?]+)",
    re.I)
_EXPLICIT_HAVE = re.compile(r"(?:^|(?<=[.!?]) )(?:i|we) (?:have|have on hand) ([^.!?]+)", re.I)
_EXCLUSION = re.compile(r"\b(?:without|no|avoid) ([^.!?]+)", re.I)
_FOOD_WORD = r"[a-z]+(?:\s+(?!(?:for|to|in|on|at|that|which|i|we|so|and|or|but|tonight|today|only|please)\b)[a-z]+)?"
_NAMED_FOODS = re.compile(rf"\b(?:with|using|from|out of)\s+((?:(?:some|a few|a bit of|leftover|the)\s+)?{_FOOD_WORD}"
                          rf"(?:(?:,\s*|\s+and\s+|\s+or\s+)(?:some\s+)?{_FOOD_WORD}){{0,4}})\b", re.I)
_TAIL = re.compile(r",?\s+(?:in under|in no more than|within|under|each in|and without|and no|"
                   r"and only|and (?:i|we) (?:have|want|need)|so (?:i|we|they|it)|(?:for|in) \d+ minutes?)\b", re.I)
_TOOL = {
    'kettle': r'(?:electric )?kettle',
    'microwave': r'microwave(?: oven)?',
    'oven': r'(?:conventional )?oven',
    'stove': r'stove(?:top)?|hob|cooktop|hot plate',
    'toaster': r'toaster',
    'pan': r'(?:frying |sauce)?pan|pots? and pans?',
    'fan': r'(?:desk |table |box )?fan',
    'dryer': r'(?:hair |clothes |tumble )?dry(?:er|er machine)',
    'towel': r'(?:clean |dry )?towels?',
    'paper': r'(?:scrap |plain |reused )?papers?|notebooks?|(?:scrap )?paper scraps?',
    'pen': r'pens?|pencils?',
    'cardboard': r'(?:empty )?cardboard (?:tubes?|boxes?)|(?:empty )?boxes?',
    'phone': r'(?:smart)?phones?|computer|laptop|digital device',
}
_LABEL = {'stove': 'stovetop', 'phone': 'a phone or computer', 'screens': 'screens',
          'buying': 'buying anything', 'blame': 'blaming them', 'new date': 'offering another date',
          'internet': 'internet access', 'writing': 'writing', 'moving': 'moving around', 'speaking': 'speaking',
          'listening': 'listening'}
_FOOD = {
    'instant couscous': r'(?:instant|quick) couscous|couscous',
    'canned chickpeas': r'(?:canned|tinned) chickpeas|chickpeas in a can',
    'canned beans': r'(?:canned|tinned) (?:black |white |kidney |pinto )?beans',
    'cooked rice': r'cooked rice|(?:leftover|ready[- ]cooked) rice',
    'quick oats': r'(?:(?:quick|instant|rolled|porridge) )?oats',
    'canned tomatoes': r'(?:canned|tinned) (?:diced |chopped )?tomatoes',
    'bread': r'bread|sliced bread',
    'raw egg': r'raw eggs?|eggs?',
    'water': r'water',
}
_NO = {
    'screens': r'(?:looking at |using )?(?:a |any )?(?:screens?|phones?|social media)',
    'internet': r'(?:the )?(?:internet|wifi|wi-fi)|(?:looking|searching) anything up|going online|online access|connection',
    'buying': r'buying (?:anything|anything new|new supplies|new materials|new tools)|spending (?:any )?money|purchases?',
    'oven': _TOOL['oven'], 'stove': _TOOL['stove'], 'kettle': _TOOL['kettle'],
    'microwave': _TOOL['microwave'], 'pan': _TOOL['pan'], 'toaster': _TOOL['toaster'],
    'moving': r'moving(?: around)?|walking|standing up|leaving my (?:seat|chair)',
    'writing': r'writing|drawing|taking notes|pen or paper',
    'listening': r'listening|sound|audio',
    'speaking': r'speaking|talking|saying anything',
    'blame': r'blaming (?:them|anyone)|sounding accusatory',
    'new date': r'offering (?:an? )?(?:another|new|different) (?:date|time)|rescheduling',
    'appliances': r'(?:any )?(?:cooking equipment|kitchen appliances|cooking appliances|heat source)',
}
_TRAITS = {
    'screens': r'\bscreen[- ]free\b',
    'internet': r'\boffline\b',
    'buying': r'\b(?:free of charge|at no cost|zero budget|no[- ]cost)\b',
    'moving': r'\b(?:stay seated|while seated|from my chair)\b',
}
_TASK = (
    # a meal word naming a time ("on a lunch break", "after dinner", "lunchtime") is not a request for food
    ('meal', re.compile(r"(?<!after )(?<!before )(?<!at )(?<!over )\b(?:lunch|dinners?|meals?|breakfast|something to eat|"
                        r"things to eat)\b(?!\s*(?:break|hour|time|meeting|shift|rush|queue))", re.I)),
    ('break', re.compile(r"\b(?:short breaks?|quick breaks?|ideas for a break|want a break|study break|work break|"
                         r"break ideas|brief pause|brain break)\b", re.I)),
    ('study', re.compile(r"\b(?:practice material|revise my notes|revise for|review (?:what|my|notes|class material)|"
                         r"practi[cs]e what|study methods?|study (?:a|my|the) (?:chapter|topic|notes)|revis(?:ion|ing) ideas)\b", re.I)),
    ('documents', re.compile(r"\b(?:organi[sz]e|keep track of|sort|file|group)\b[^.!?]*\b(?:receipts|manuals|documents|paperwork|warranties)\b", re.I)),
    ('cables', re.compile(r"\b(?:organi[sz]e|untangle|sort|separate|store)\b[^.!?]*\b(?:cables|cords|chargers|wires)\b", re.I)),
)
_INTERVIEW = re.compile(
    r"\b(?:prepare|get ready|rehearse|practi[cs]e)\b.+?\b(recruiter screening call|screening call|"
    r"phone screen interview|phone interview|interview by phone|interview|phone screen|recruiter call)\b", re.I)
_WRITE = re.compile(
    r"\b(?:draft|write|help me write|what can i say|what could i say|how (?:can|do) i (?:politely )?"
    r"(?:remind|follow up|decline|turn down|reschedule|thank))\b", re.I)
_MESSAGE = re.compile(r"\b(?:message|text|note|email|what (?:can|could) i say)\b", re.I)
_REMIND = re.compile(r"\b(?:remind|follow up with) (?P<who>.+?) (?:about|on) (?P<topic>.+?)(?=[.!?,]| without |$)", re.I)
_MOVE = re.compile(r"\b(?:reschedule|move|postpone) (?P<topic>.+?) (?:to|until) (?P<slot>[^.!?,]+)", re.I)
_DECLINE = re.compile(r"\b(?:decline|turn down) (?P<topic>.+?)(?=[.!?,]| without |$)", re.I)
_THANK = re.compile(r"\bthank (?P<who>.+?) for (?P<topic>.+?)(?=[.!?,]| without |$)", re.I)
_COMPARE = re.compile(
    r"^(?:would you (?:choose|pick|use)|which would you (?:choose|pick|use)) (.+?) or (.+?) "
    r"(?:for|if|when) (.+)", re.I)
_MID_CLAUSE = re.compile(r"\b(?:unless|except|provided that|as long as|must|at least|but only)\b", re.I)
_EXTRA_TASK = re.compile(r"\band (?:(?:also )?(?:compare|explain|show me|tell me|include|calculate|translate)\b[^.!?]*)", re.I)
_OTHER_LIMIT = re.compile(r"\b(?:with(?: a)? budget|maximum of|fewer than|less than|at least|under) (?:[$£€]|\d+ (?:dollars?|hours?|"
                          r"words?|items?|people))", re.I)
_NUMBERED = re.compile(r"(?m)^\s*(\d{1,2})[.)]\s+\S")
_UNSURE = re.compile(r"unsure|unsupported|last-resort|clarify|not-found|refus|evidence-missing")
_PROTECTED = ('helper/', 'chat/reason-expr', 'chat/reasoning-', 'chat/question-math-', 'chat/memory',
              'chat/code-', 'chat/python-', 'chat/world-', 'chat/schedule', 'chat/chess-', 'chat/astro-')
_EQUIPMENT_USE = re.compile(r"\b(?:(?:use|preheat|switch on|turn on|start|heat|put|place|plug in|transfer to)\b[^.!?\n]{0,80})", re.I)


@dataclass(frozen=True)
class Request:
    task: str
    subject: str
    text: str
    count: int | None = None
    minutes: int | None = None
    equipment: frozenset[str] | None = None
    foods: frozenset[str] | None = None
    exclude: frozenset[str] = frozenset()
    incomplete: tuple[str, ...] = ()
    values: tuple[str, ...] = ()
    shown: frozenset[str] = frozenset()


def _clean(text):
    return ' '.join(text.strip().replace('’', "'").split())


def _trim_list(body, n):
    """The reply with its numbered list cut to the first n items (each item keeps its continuation lines); the text
    before the list stays, and a closing line after the list stays if it is not part of an item. None if no list."""
    lines = body.split('\n')
    starts = [i for i, line in enumerate(lines) if _NUMBERED.match(line)]
    if len(starts) <= n:
        return None
    end = starts[n]
    # the closing paragraph after the last item (a blank line, then text that is not indented) is kept
    tail_at = next((i for i in range(starts[-1] + 1, len(lines)) if not lines[i].strip()), None)
    tail = lines[tail_at:] if tail_at is not None else []
    kept = lines[:end]
    while kept and not kept[-1].strip():
        kept.pop()
    return '\n'.join(kept + tail).rstrip()


def _count(value):
    return int(value) if value.isdecimal() else _NUMBER[value.casefold()]


def _clock(text):
    matches = [(max(0, _count(m['number']) - (m['bound'] or '').casefold().startswith(('under', 'less than'))))
               for m in _MINUTES.finditer(text)]
    return min(matches) if matches else None


def _name(text):
    return re.sub(r"^(?:a |an |the |my |our |some |any |one )", '', text.strip(' ,').casefold())


def _split(raw):
    # Strip a different clause without consuming its operator. The caller reads that clause separately.
    return [part.strip() for part in re.split(r"\s*,\s*(?:and |or )?|\s+(?:and|or)\s+",
                                             _TAIL.split(raw, maxsplit=1)[0]) if part.strip()]


def _identify(raw, options):
    name = _name(raw)
    return next((key for key, pattern in options.items() if re.fullmatch(pattern, name)), None)


def _limits(text, task):
    counts = {_count(m['number']) for m in _COUNT.finditer(text)}
    count = next(iter(counts)) if len(counts) == 1 else None
    incomplete = ['conflicting item counts'] if len(counts) > 1 else []
    if count is not None and (count < 1 or count > 6):
        incomplete.append(f'{count} requested items')
    for unresolved in (*_MID_CLAUSE.findall(text), *_OTHER_LIMIT.findall(text)):
        incomplete.append(unresolved)
    incomplete.extend(_EXTRA_TASK.findall(text))
    excluded = {key for key, pattern in _TRAITS.items() if re.search(pattern, text, re.I)}
    clauses = re.split(r"\s+(?:and|or)\s+(?=(?:without|no|avoid)\b)", _MINUTES.sub('', text), flags=re.I)
    for clause in clauses:
        for match in _EXCLUSION.finditer(clause):
            for part in _split(match[1]):
                if key := _identify(part, _NO):
                    excluded.add(key)
                else:
                    incomplete.append(part[:100])
    equipment = foods = None
    strict = list(_EXCLUSIVE.finditer(text))
    supplied = list(_EXPLICIT_HAVE.finditer(text)) if task == 'meal' else []
    for match in (*strict, *supplied):
        items = _split(match[1])
        tools = set()
        ingredients = set()
        for item in items:
            if key := _identify(item, _TOOL):
                tools.add(key)
            elif task == 'meal' and (key := _identify(item, _FOOD)):
                ingredients.add(key)
            else:
                incomplete.append(item[:100])
        if match in strict and tools:
            equipment = tools if equipment is None else equipment & tools
        if ingredients:
            foods = ingredients if foods is None else foods & ingredients
    if task == 'meal':
        # "What can I make with oats and banana?": the foods named anywhere in the request are what the dish must use.
        # A food the catalog has no dish for is an unmet need, not something to drop silently.
        from .conversation_memory import is_food, kinds

        def edible(word):                              # WordNet files courgettes and lentils under plants first
            return is_food(word) or bool(kinds(word) & {'legume', 'squash', 'root vegetable', 'edible nut', 'cereal',
                                                         'grain', 'herb', 'vegetable', 'edible fruit'})
        named = _NAMED_FOODS.search(text)
        for item in _split(named[1]) if named else ():
            # known foods stay a wish, not a limit ("with" is not "only with"), but some dish has to use one of them;
            # unknown ones can't be honoured
            known = _identify(item, _FOOD)
            if known and not any(known in action.foods for action in practical_actions.MEALS):
                incomplete.append(f'a dish with {item.strip()}')
            elif not known and any(len(w) > 2 and edible(w) for w in re.findall(r"[a-z]+", item.lower())):
                incomplete.append(f'a dish with {item.strip()}')
    if 'appliances' in excluded:
        equipment = set()
    return dict(count=count, minutes=_clock(text), equipment=None if equipment is None else frozenset(equipment),
                foods=None if foods is None else frozenset(foods), exclude=frozenset(excluded),
                incomplete=tuple(dict.fromkeys(incomplete)))


def _topic(text):
    return text.strip(' .?!,')[:110]


def _recipient(text):
    return re.sub(r"^(?:my |our |the |a |an )", '', text.strip(), flags=re.I)


def _writing(text):
    if not (_WRITE.search(text) and (_MESSAGE.search(text) or re.match(r'how ', text, re.I))):
        return None
    for mode, pattern in (('reminder', _REMIND), ('move', _MOVE), ('decline', _DECLINE), ('thanks', _THANK)):
        match = pattern.search(text)
        if not match:
            continue
        values = match.groupdict()
        topic = _topic(values['topic'])
        if not chat_compose._plain(topic, relative=True):
            continue
        parameter = _topic(values.get('slot', values.get('who', '')))
        if parameter and not chat_compose._plain(parameter, relative=True):
            continue
        return Request('message', topic, text, values=(mode, parameter), **_limits(text, 'message'))
    return None


def read(text):
    """Return structured fields only for a request with a recognizable action."""
    if not chat_compose._safe(text) or _UNSUPPORTED.search(text) or output_contract.read(text):
        return None
    text = _clean(text)
    if choice := _COMPARE.fullmatch(text.rstrip('?.!')):
        options = choice[1], choice[2]
        if all(chat_compose._plain(label) and chat_compose._option(label) for label in options):
            return Request('comparison', choice[3], text, values=options, **_limits(text, 'comparison'))
    if not _ACT.search(text):
        return None
    if writing := _writing(text):
        return writing
    if re.match(r"^(?:(?:please|could you|can you) )?(?:write|draft|edit|translate|rewrite)\b", text, re.I):
        return None
    if interview := _INTERVIEW.search(text):
        return Request('interview', interview[1], text, **_limits(text, 'interview'))
    for task, pattern in _TASK:
        if match := pattern.search(text):
            # "We're hosting six for dinner. What should we do on Friday to get ready?" asks for a plan, not a dish
            if task == 'meal' and re.search(r"\b(?:host\w*|guests|get ready|prepare|organi[sz]e|what (?:should|do|can) "
                                            r"(?:i|we) do)\b", text, re.I) and not re.search(
                    r"\b(?:make|cook|eat|serve|recipes?|menu|dish\w*|main(?: course)?|starters?|desserts?|puddings?|"
                    r"vegetarian|vegan|food|feed)\b", text, re.I):
                continue
            return Request(task, match[0], text, **_limits(text, task))
    return None


def _replaces_prerequisite(request, action):
    if set(action.needs) & request.exclude or set(action.uses) & request.exclude:
        return False
    if request.equipment is not None and set(action.needs) - request.equipment:
        return False
    if request.foods is not None and set(action.foods) - request.foods:
        return False
    return request.minutes is None or action.minutes <= request.minutes


def _items_fit(request, items, *, sequential=False):
    wanted = request.count or (len(items) if sequential else 1)
    return (len(items) == wanted and len({item.label for item in items}) == wanted
            and all(_replaces_prerequisite(request, item) for item in items)
            and (not sequential or request.minutes is None or
                 sum(item.minutes for item in items) <= request.minutes))


def _result(request, body, *, current='checked-plan', items=()):
    details = dict(action=request.task, subject=request.subject, count=request.count,
                   minutes=request.minutes, exclusions=sorted(request.exclude), state=current)
    if request.equipment is not None:
        details['assumed_equipment_limit'] = sorted(request.equipment)
    if request.foods is not None:
        details['available_ingredients'] = sorted(request.foods)
    if items:
        details['items'] = [item.label for item in items]
    return dict(route=f"chat/request-{'clarify' if current != 'checked-plan' else request.task}",
                response=body, request_check=details,
                details='Checked the requested action and supported constraints against a structured plan.')


def _clarify(request, reason):
    return _result(request, reason, current='clarification')


def _unmet(request):
    if request.incomplete == ('conflicting item counts',):
        return _clarify(request, 'You gave two different item counts. Which count should I use?')
    if request.incomplete:
        unknown = ', '.join(request.incomplete)
        return _clarify(request, f'I need to clarify this part before I can honor it: {unknown}. '
                        'Which of those requirements has to stay?')
    if request.task == 'meal' and request.equipment is not None:
        return _clarify(request, 'I don’t have enough compatible meals using the equipment and ingredients given. '
                        'What ready-to-eat or canned ingredients are available?')
    if request.minutes is not None:
        return _clarify(request, f'I can’t fit enough suitable steps or ideas into {request.minutes} minutes '
                        'while keeping those limits. Would fewer items work for you?')
    if request.exclude:
        labels = ', '.join(_LABEL.get(term, term) for term in sorted(request.exclude))
        return _clarify(request, f'I can’t give enough usable ideas under those limits on {labels}. '
                        'Which requirement could change, if any?')
    return _clarify(request, 'I can’t give that many distinct options reliably for this request. Would fewer be useful?')


def _message(request):
    mode, value = request.values
    if request.count not in (None, 1) or request.minutes is not None or request.equipment is not None:
        return _unmet(request)
    if request.exclude - {'blame', 'new date', 'internet'} or (mode == 'move' and 'new date' in request.exclude):
        return _unmet(request)
    topic = request.subject
    if mode == 'reminder':
        body = f'Hi, just checking in about {topic}. Could you share an update when you have a chance? Thanks!'
    elif mode == 'move':
        body = f'Hi, could we move {topic} to {value}? Please let me know whether that works for you. Thanks!'
    elif mode == 'decline':
        event = re.sub(r"^(?:an? |the )?(?:invite|invitation) to | (?:invite|invitation)$", '', topic, flags=re.I)
        body = f"Thanks for inviting me to {event}. I won’t be able to make it, but I appreciate you thinking of me."
    else:
        body = f'Thank you for {topic}. I appreciate the time you put into it.'
    return _result(request, body)


def _comparison(request):
    if request.count not in (None, 1) or request.minutes is not None or request.equipment is not None:
        return _unmet(request)
    if request.exclude - {'internet'}:
        return _unmet(request)
    wanted = {name for name, pattern, _ in chat_compose._PRIORITIES if re.search(pattern, request.subject, re.I)}
    if re.search(r"\b(?:check|consult|refer to|look up) (?:the )?(?:steps|instructions|details) later\b",
                 request.subject, re.I):
        wanted.add('record')
    if 'internet' in request.exclude:
        wanted.add('offline')
    options = [(name, chat_compose._option(name)) for name in request.values]
    if not wanted or any(entry is None for _, entry in options):
        return _clarify(request, f'What matters most between {request.values[0]} and {request.values[1]} for this use?')
    supported = [(name, features) for name, (features, _) in options if wanted <= set(features)]
    if len(supported) == 1:
        name, features = supported[0]
        return _result(request, f'I’d choose {name}. ' + ' '.join(
            f'It {features[criterion]}.' for criterion in sorted(wanted)))
    return _clarify(request, f'I can’t tell which option covers all of “{request.subject}”. '
                    'Who needs to use the information, and where?')


def _prefer_varied_meals(options, foods):
    if foods:
        options.sort(key=lambda item: -len(set(item.foods) & foods))
    primary, alternatives = [], []
    seen = set()
    for item in options:
        recipe = frozenset(item.foods)
        (alternatives if recipe in seen else primary).append(item)
        seen.add(recipe)
    return primary + alternatives


def _plan(request):
    if request.incomplete:
        return _unmet(request)
    if request.task == 'message':
        return _message(request)
    if request.task == 'comparison':
        return _comparison(request)
    sequential = request.task == 'interview'
    if sequential:
        selected = []
        elapsed = 0
        for item in practical_actions.INTERVIEW:
            if (_replaces_prerequisite(request, item) and
                    item.label not in request.shown and
                    (request.minutes is None or elapsed + item.minutes <= request.minutes)):
                selected.append(item)
                elapsed += item.minutes
                if len(selected) == request.count:
                    break
        items = tuple(selected)
    else:
        options = practical_actions.CATALOG[request.task]
        eligible = [item for item in options if item.label not in request.shown and _replaces_prerequisite(request, item)]
        if request.task == 'meal':
            eligible = _prefer_varied_meals(eligible, request.foods)
        items = tuple(eligible[:request.count or 1])
    if not items or not _items_fit(request, items, sequential=sequential):
        return _unmet(request)
    timed = request.minutes is not None and not sequential
    body = '\n'.join(f'{i}. **{item.label}**' + (f' (~{item.minutes} min)' if timed else '') + f'. {item.text}'
                     for i, item in enumerate(items, 1))
    if sequential:
        body = f'For the {request.subject}, focus on these steps.\n\n{body}'
    return _result(request, body, items=items)


def _revision(messages, current):
    if len(messages) < 3 or [item['role'] for item in messages[-3:]] != ['user', 'assistant', 'user']:
        return None
    edit = _EDIT.fullmatch(_clean(current))
    if not edit:
        return None
    before = read(messages[-3]['content'])
    if not before or before.task in ('comparison', 'message', 'interview'):
        return None
    prior = _plan(before)
    if prior['request_check']['state'] != 'checked-plan' or messages[-2]['content'].strip() != prior['response']:
        return None
    count = _count(edit['count'])
    cap = _clock(edit['cap'] or '')
    if (edit['cap'] and cap is None) or not 1 <= count <= 6:
        return None
    return replace(before, count=count, minutes=cap if cap is not None else before.minutes)


def reply(messages):
    current = messages[-1]['content']
    request = read(current) or _revision(messages, current)
    return _plan(request) if request else None


def _sense_conflict(user, body):
    if len(body) > 1500:
        return False
    wanted = {(event.family, event.sense) for event in word_senses.readings(user)}
    given = {(event.family, event.sense) for event in word_senses.readings(body)}
    return any(a == b and first != second and (a, first) not in given
               for a, first in wanted for b, second in given)


def _uses_unavailable_tools(text, body):
    limits = _limits(text, '')
    if limits['equipment'] is None or limits['incomplete']:
        return False
    for clause in _EQUIPMENT_USE.finditer(body):
        used = clause[0].casefold()
        if re.search(r"\b(?:avoid|without|don't|do not|never|no need)\b", used):
            continue
        # Match named phrases first so a microwave oven is a single appliance.
        for key, pattern in _TOOL.items():
            if key in limits['equipment']:
                used = re.sub(rf"\b(?:{pattern})\b", '', used)
        if any(re.search(rf"\b(?:{pattern})\b", used) for key, pattern in _TOOL.items()
               if key not in limits['equipment']):
            return True
    return False


def enforce(messages, draft):
    """Protect checked plans and detect strong mismatch signals in visible drafts."""
    text = messages[-1]['content']
    if not chat_compose._safe(text) or _UNSUPPORTED.search(text):
        return draft
    route = str(draft.get('route', ''))
    body = str(draft.get('response', ''))
    if (route.startswith(_PROTECTED) or draft.get('verification') or draft.get('exact')
            or text.casefold().startswith('according to ')):
        return draft
    request = read(text) or _revision(messages, text)
    if request:
        proposed = _plan(request)
        # Rebuild from validated parts instead of accepting a draft that may only echo the constraints.
        if body == proposed['response']:
            return proposed if not draft.get('request_check') else draft
        return dict(proposed, replaced_route=route)
    if (os.environ.get('CAEL_EVERYDAY_OPERATIONS', '1') == '1'
            and os.environ.get('CAEL_TOPIC_CARDS', '1') != '0' and sum(m['role'] == 'user' for m in messages) == 1
            and not (_COUNT.search(text) or _WRITE.search(text) or _MINUTES.search(text) or output_contract.read(text))):
        from . import everyday_similarity
        if matched := everyday_similarity.reply(text, draft):
            return dict(matched, replaced_route=route)
    if len([m for m in messages if m.get('role') == 'user']) == 1:
        from .chat_tasks import counted_catalog
        catalog = counted_catalog(text, messages)
        if catalog:
            return catalog
    if _UNSURE.search(route):
        if (os.environ.get('CAEL_EVERYDAY_OPERATIONS', '1') == '1' and os.environ.get('CAEL_TOPIC_CARDS', '1') != '0'
                and sum(m.get('role') == 'user' for m in messages) == 1):
            from . import everyday_passages
            if passage := everyday_passages.solution(text):
                return dict(passage, replaced_route=route)
        return draft
    if route in ('chat/core-knowledge', 'chat/topic-card'):
        from .topic_cards import missing_procedure
        if missing_procedure(text, body):
            return dict(response="I don’t have reliable steps for doing that.", route='chat/request-clarify',
                        replaced_route=route, details='The retrieved facts did not give a procedure.')
    task_text = _clean(text)
    if (route == 'chat/smalltalk-preferences' and chat_social._PREFERENCE.fullmatch(task_text.rstrip('?.!'))
            and re.search(r"\bor\b", text, re.I) and 'i like talking about' in body.casefold()):
        return dict(route='chat/request-clarify', response='Which quality matters most to you in that choice?',
                    replaced_route=route, details='The earlier reply echoed alternatives without choosing.')
    if not _ACT.search(task_text):
        return draft
    if _WRITE.search(task_text) and _MESSAGE.search(task_text):
        mismatch = answer_guard.fit(messages, draft)
        if mismatch:
            return mismatch
    want = {_count(found['number']) for found in _COUNT.finditer(task_text)}
    numbered = _NUMBERED.findall(body)
    numbered_list = [int(item) for item in numbered] == list(range(1, len(numbered) + 1))
    wrong_count = len(want) == 1 and bool(numbered) and numbered_list and len(numbered) != next(iter(want))
    if wrong_count and len(numbered) > next(iter(want)):
        # more items than asked for: keep the first ones (lists are ordered most useful first) instead of discarding a
        # good answer for a clarification ("three things to check before buying a used car" got a five-point card)
        trimmed = _trim_list(body, next(iter(want)))
        if trimmed:
            return dict(draft, response=trimmed, replaced_route=route, details=str(draft.get('details') or '') +
                        f' Trimmed to the {next(iter(want))} items asked for (request_checks.py).')
    bad_equipment = _EXCLUSIVE.search(task_text) and _uses_unavailable_tools(task_text, body)
    if wrong_count or bad_equipment or (not draft.get('sources') and _sense_conflict(text, body)):
        why = ('the requested number of alternatives' if wrong_count else
               'the available equipment' if bad_equipment else 'the meaning of the subject in your request')
        return dict(route='chat/request-clarify', response=f'I couldn’t produce a reply that fits {why}. '
                    'Which part would you like me to focus on first?', replaced_route=route,
                    details=f'Final request check found a mismatch in {why}.')
    return draft
