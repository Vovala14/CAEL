"""Read everyday conversation acts, then build a reply with the user's roles filled in."""
from dataclasses import dataclass
import re

from . import confidence, scenario_reasoning, understand
from .discussion import _allowed
from .general_chat_material import ACTIVITIES, DEFAULT_SCENE, SCENES, SIGNALS


_REASON = r'(?:what makes (?:that|your choice) (?:interesting|appealing)|(?:can you )?explain why|why)'
_REASON_END = re.compile(rf"(?:[,;.]? and why|[?.]\s*{_REASON})[?.!]*$", re.I)
_EXAMPLE_END = re.compile(r'[?.]\s*(?:could you |can you )?(?:give|show) (?:me )?(?:one |an )?example[?.!]*$', re.I)
_CHOICE = re.compile(r"(?:would you rather|which would you (?:rather do|prefer|pick|choose|try))[,:]? (.+?) (?:or|versus) (.+)", re.I)
_TOKEN = r"[a-z][a-z'’-]*"
_NP = rf"{_TOKEN}(?: {_TOKEN}){{0,13}}"
_PLAIN = re.compile(_NP, re.I)
_GUARD = re.compile(r"\b(?:only|without|unless|except|must|at least|at most|exactly|all but|no more|"
                    r"according to|cite|sourc(?:e|es|ed)|under \d+|answer in|also|and then|never)\b", re.I)
_OPTION_GUARD = re.compile(r"\b(?:or|and|but|versus|if|than|when|before|after|despite|with|without|"
                           r"instead|which|what|who|why|how|i|you|we|our|your)\b", re.I)
_PLACE_GUARD = re.compile(r"\b(?:or|and|but|if|than|when|before|after|despite|which|what|who|why|how)\b", re.I)
_PRIOR_LIMIT = re.compile(r"^(?:for this (?:chat|conversation)[,:] )?(?:please )?(?:use only|we only have|"
                          r"i only have|don't |do not |answer in|no (?:advice|questions|screens))\b", re.I)
_QUALITY = {
    'routine': ('real', 'realistic', 'believable', 'lived-in', 'lived in', 'authentic', 'like a real place'),
    'tension': ('tense', 'uneasy', 'unsettling', 'eerie', 'ominous', 'suspenseful', 'mysterious'),
    'welcome': ('friendly', 'welcoming', 'inviting', 'warm', 'more welcoming'),
}
_QUALITIES = {term: kind for kind, terms in _QUALITY.items() for term in terms}
_Q = '|'.join(sorted(map(re.escape, _QUALITIES), key=len, reverse=True))
_DETAIL = tuple(re.compile(pattern, re.I) for pattern in (
    rf"(?:what (?:is |would be )?(?:(?:one|a|the) )?(?:(?:small|little|tiny|concrete|ordinary|visual) )?"
    rf"(?:detail|touch|choice|thing) (?:that )?(?:would make|makes?)|what (?:makes?|would make)) "
    rf"(?P<place>.+?) (?:(?:feel|seem|look|sound) )?(?P<quality>{_Q})",
    rf"(?:how (?:would|could|can) you (?:show|make)) (?P<place>.+?) (?:is|feels?|look|feel|seem) (?P<quality>{_Q})",
    rf"(?:give me|suggest) (?:a |one )?(?:(?:little|small|visual|concrete) )?detail (?:that )?"
    rf"(?:makes?|to make|to show) (?P<place>.+?) (?:(?:is|feels?|feel|look|seem) )?(?P<quality>{_Q})",
))
_TRACE = re.compile(
    r"(?:what|which) (?P<count>two|three|four|[234]) (?:ordinary |everyday |small )?(?:objects|items|things) "
    r"(?:would |could |should )?(?:best )?(?:show|capture|represent|tell (?:the story of|someone about)|sum up) "
    r"(?P<place>.+)", re.I)
_N = {'two': 2, 'three': 3, 'four': 4, '2': 2, '3': 3, '4': 4}
_SIGNAL_TERMS = {
    'feedback': ('feedback', 'criticism', 'critique', 'a critique', 'comments on your work'),
    'listening': ('a listener', 'a good listener', 'someone listening', 'listening', 'someone actually listening'),
    'apology': ('an apology', 'a public apology', 'saying sorry', 'an expression of regret'),
    'help': ('help', 'a favor', 'a favour', 'an offer of help', 'a helpful gesture', 'a gift'),
    'practice': ('practice', 'rehearsal', 'practising', 'practicing', 'repeated practice', 'a practice session'),
    'confidence': ('confidence', 'someone', 'a speaker', 'a leader'),
    'trust': ('a teammate', 'a colleague', 'a partner', 'a commitment', 'someone'),
    'learning': ('an explanation', 'a demonstration', 'a lesson', 'a class', 'an example'),
}
_SIGNAL_QUALITIES = {
    'feedback': r'useful|helpful|constructive|actionable|fair',
    'listening': r'genuine|effective|thoughtful|attentive|good|really paying attention',
    'apology': r'sincere|genuine|believable|meaningful|convincing',
    'help': r'kind|generous|helpful|considerate|welcome|respectful',
    'practice': r'useful|helpful|effective|productive|easier',
    'confidence': r'confident|genuinely confident|quietly confident',
    'trust': r'reliable|trustworthy|dependable',
    'learning': r'clear|memorable|understandable|effective|useful|easy to follow',
}
_SIGNAL_START = re.compile(r'^(?:what makes?|what would make|how (?:can|could|do|would) (?:you|we) '
                           r'(?:tell|know) (?:if|whether|when)) ', re.I)
_SIGNAL_LINK = r'(?:(?:feel|sound|seem|look|is|are|seems|sounds|looks) )?'
_SIGNAL_CONTRAST = {
    'apology': r'rehearsed|performative|scripted|just words',
    'help': r'obligatory|intrusive|like a favor you have to repay|like an obligation',
    'confidence': r'loud|overconfident|showy',
    'feedback': r'personal|vague|dismissive',
    'listening': r'performative|distracted|superficial',
}
_GOALS = {
    'hands-on': ('hands-on experience', 'working with my hands', 'making something useful'),
    'feedback': ('quick feedback', 'seeing progress', 'learning by doing'),
    'reflection': ('reflection', 'time to think', 'thinking things through'),
    'observation': ('noticing details', 'a better eye for detail', 'paying attention'),
    'record': ('a record to keep', 'leaving a record', 'something to look back on'),
    'people': ('meeting people', 'learning from others', 'getting to know people'),
    'create': ('making something new', 'creative control', 'creating something'),
    'reuse': ('reusing things', 'keeping things in use', 'repair skills'),
    'surprise': ('surprise', 'discovering something unexpected', 'spontaneity'),
    'experiment': ('experimenting', 'making small changes', 'trying different approaches'),
}
_GOAL_TERMS = {term: key for key, terms in _GOALS.items() for term in terms}
_GOAL = re.compile(r'(?P<opt>.+?) (?:(?:mainly )?for|if the goal (?:was|is)) (?P<goal>.+)', re.I)
_FOCUS = re.compile(r"\b(?:participation|social life|community|attendance|people|members|students|"
                    r"visitors|audience|customers|conversation|discussion|meetings?|classes?|work|habits?|"
                    r"daily life|routines?|access|experience|visits?|sharing|workflow|clubs?|events?|"
                    r"neighbou?rhood|shops?|services?|school|library|families|team|group|adapt)\b", re.I)
_UNHANDLED_FOCUS = re.compile(r'\b(?:revenue|profit|tax|law|prices?|costs?|jobs?|emissions?|medical|'
                              r'identit(?:y|ies)|election|energy|safety|accuracy|career|health|crime|weights?)\b', re.I)
_STATED_CHANGE = re.compile(
    r"(?P<actor>.+?) (?P<action>(?:could|got to|were allowed to|were able to) "
    r"(?:borrow|use|attend|visit|join|share|get|hire|rent|take part in)|"
    r"(?:started|began) (?:borrowing|using|attending|visiting|meeting|sharing|reading|watching|practi[sc]ing)|"
    r"(?:borrowed|used|attended|visited|joined|shared|read|watched|repeated|practi[sc]ed|met)) (?P<object>.+)", re.I)
_SECOND_PASS = re.compile(r"(.+?) (?:twice|a second time|again before (?:meeting|discussing)|every time they meet)", re.I)
_SCHEDULE = re.compile(r"(.+?) (?P<interval>once a (?:day|week|month)|every (?:day|week|month|[a-z]+day)|more often|each time)", re.I)
_OPEN = re.compile(r"(.+?) (?:for free|without paying|at no charge|to everyone|with (?:their |the )?neighbou?rs)", re.I)
_POLICY = re.compile(r"(?P<object>.+?) (?:(?:became|were made|was made|were|was) "
                     r"(?P<change>free to use|free|available to everyone|publicly available|shared among (?:the )?members))", re.I)
_MORE = re.compile(r"(?:what(?:'s| is) the (?:downside|drawback|trade[ -]?off)|any drawback|why (?:that|this)(?: one)?|"
                   r"(?:can you |could you )?(?:give|show) (?:me )?(?:an|another|one more) example)", re.I)
_SCENES = tuple((re.compile(scene.fits, re.I), scene) for scene in SCENES)
_VERBS = {verb: activity for activity in ACTIVITIES for verb in activity.verbs.split()}


@dataclass(frozen=True)
class Plan:
    act: str
    subject: str
    material: str
    data: tuple = ()


def _text(text):
    return ' '.join(text.strip().strip('?.! ').replace('’', "'").split())


def _activity(phrase):
    head = phrase.casefold().removeprefix('to ').split(' ', 1)[0]
    if head in _VERBS:
        return _VERBS[head]
    if head.endswith('ing'):
        stem = head[:-3]
        for form in (stem, stem + 'e', stem[:-1] if len(stem) > 2 and stem[-1] == stem[-2] else ''):
            if form in _VERBS:
                return _VERBS[form]


def _choice(text, wants_reason):
    matched = _CHOICE.fullmatch(text)
    if not matched:
        return None
    left, right = matched.groups()
    scope = _GOAL.fullmatch(right)
    goal = _GOAL_TERMS.get(scope['goal'].casefold()) if scope else None
    if scope and not goal:
        return None
    if scope:
        right = scope['opt']
    if (not all(_PLAIN.fullmatch(item) and not _OPTION_GUARD.search(item) for item in (left, right))
            or left.casefold() == right.casefold() or (not wants_reason and not scope)):
        return None
    options = [(item, profile) for item in (left, right) if (profile := _activity(item))]
    if not options or (goal and not any(goal in profile.qualities for _, profile in options)):
        return None
    if goal:
        options = [(item, profile) for item, profile in options if goal in profile.qualities]
    # If both are equally well supported, either is a defensible hypothetical preference.
    selected, profile = options[0]
    other = right if selected == left else left
    return Plan('choice', selected, profile.verbs.split()[0], (profile, other, scope['goal'] if scope else ''))


def _scene(place):
    matches = [(len(match.group()), scene) for pattern, scene in _SCENES for match in pattern.finditer(place)]
    return max(matches, default=(0, DEFAULT_SCENE), key=lambda match: match[0])[1]


def _sign(text):
    match = _SIGNAL_START.match(text)
    if not match:
        return None
    remainder = text[match.end():].casefold()
    for key, aliases in _SIGNAL_TERMS.items():
        for subject in aliases:
            if not remainder.startswith(subject + ' '):
                continue
            aside = remainder[len(subject) + 1:]
            contrast = _SIGNAL_CONTRAST.get(key)
            tail = rf'(?: (?:rather than|instead of) (?:{contrast}))?' if contrast else ''
            if re.fullmatch(rf'{_SIGNAL_LINK}(?:{_SIGNAL_QUALITIES[key]}){tail}', aside):
                return Plan('explanation', subject, key)


def _bounded_place(text):
    return _PLAIN.fullmatch(text) and not _PLACE_GUARD.search(text)


def _object(text):
    return _bounded_place(text) and not re.search(r'\b(?:no|not|both|each|during|from|under|over|with|using|through)\b', text, re.I)


def _counterfactual(prompt):
    scenario = scenario_reasoning.parse(prompt)
    if not scenario or not _FOCUS.search(scenario.question) or _UNHANDLED_FOCUS.search(scenario.question):
        return None
    if re.search(r'\b(?:and|or|as well as|instead of)\b', scenario.question, re.I):
        return None
    if policy := _POLICY.fullmatch(scenario.premise):
        if not _object(policy['object']):
            return None
        change = 'cost' if policy['change'].casefold().startswith('free') else 'permission'
        return Plan('projection', policy['object'], change, ('', scenario.question))
    match = _STATED_CHANGE.fullmatch(scenario.premise)
    if not match or not _bounded_place(match['actor']):
        return None
    for outcome, rule in (('repeat', _SECOND_PASS), ('schedule', _SCHEDULE), ('open', _OPEN)):
        if detail := rule.fullmatch(match['object']):
            if not _object(detail[1]):
                return None
            if outcome == 'schedule':
                return Plan('projection', detail[1], outcome,
                            (match['actor'], scenario.question, match['action'], detail['interval']))
            if outcome == 'open':
                outcome = 'cost' if re.search(r'(?:for free|without paying|at no charge)$', match['object'], re.I) else 'permission'
            return Plan('projection', detail[1], outcome, (match['actor'], scenario.question))
    return None


def read(text):
    if (not isinstance(text, str) or '\n' in text
            or _GUARD.search(re.sub(r'\bwithout paying\b', 'for free', text, flags=re.I))):
        return None
    example = _EXAMPLE_END.search(text.strip())
    reason = _REASON_END.search(text.strip())
    the_question = text.strip()[:(example or reason).start()] if (example or reason) else text.strip()
    if not _allowed(the_question) or text.count('?') > (2 if example or reason else 1):
        return None
    if (example or reason) and not re.fullmatch(r'.{1,420}', text, flags=re.S):
        return None
    question = _text(the_question)
    if reason and (choice := _choice(question, True)):
        return choice
    if (choice := _choice(question, False)):
        return choice
    if (hypothesis := _counterfactual(the_question)):
        return hypothesis
    for pattern in _DETAIL:
        if (detail := pattern.fullmatch(question)) and _bounded_place(detail['place']):
            return Plan('example', detail['place'], _QUALITIES[detail['quality'].casefold()])
    if (traces := _TRACE.fullmatch(question)) and not (example or reason) and _bounded_place(traces['place']):
        return Plan('collection', traces['place'], 'traces', (_N[traces['count'].casefold()],))
    if signal := _sign(question):
        return signal
    return None


_EXAMPLE_LEADS = {
    'routine': 'Show a small habit that someone who knows the place would do without thinking.',
    'tension': 'Break an established pattern and let the people in the scene react to the break.',
    'welcome': 'Show someone making room for a newcomer before the newcomer has to ask.',
}
_EXAMPLE_RELATIONS = {
    'routine': 'That little routine implies the place had a life before the scene began.',
    'tension': 'The change gives the reader a reason to watch for what happens next.',
    'welcome': 'That makes welcome a visible action rather than a description of the place.',
}
_EXAMPLE_VARIANTS = {
    'routine': 'Someone moves a borrowed object back to its usual place, then shifts it slightly so the next person can find it.',
    'tension': 'Two people keep working as usual until one of them checks the same empty spot for a second time.',
    'welcome': 'Someone who knows the routine gives a newcomer a place to start and leaves them free to join at their own pace.',
}


def _projections(plan):
    actor, question, *schedule = plan.data
    subject = plan.subject
    social = bool(re.search(r'\b(?:social|community|conversations?|discussions?|groups?|relationships?|clubs?)\b', question, re.I))
    if plan.material == 'repeat':
        body = f'A second pass through {subject} can change what people notice. Once they know the basics, they have more room to pick up details they missed the first time.'
        if social:
            body += ' In a discussion, people could compare which details changed their first impression and see where their readings still differ.'
        limit = 'The pay-off depends on having time for another look. Repetition alone can also make people less curious.'
    elif plan.material == 'schedule':
        action, interval = schedule
        body = f'If {actor} {action} {subject} {interval}, they could build on what happened the time before.'
        if interval.casefold() not in ('more often', 'each time'):
            body += ' A regular time also makes it easier to plan who can take part.'
        if social:
            body += ' Repeated encounters give people more chances to recognize each other and keep a conversation going.'
        limit = 'The schedule only helps people who can make it. People with less predictable time may still be left out.'
    else:
        change = ('the price stops being a barrier' if plan.material == 'cost' else 'more people become eligible')
        body = f'More people could try {subject} when {change}. Some existing users might also use it more often.'
        if social:
            body += ' Regular encounters give people a reason to get to know others with similar interests, and groups could form around things they do together.'
        limit = 'The gain depends on having enough space, equipment and time. If demand exceeds capacity, queues or booking rules can become the new barrier.'
    return body, limit


def _render(plan):
    if plan.act == 'choice':
        profile, other, goal = plan.data
        bare = plan.subject.removeprefix('to ')
        lead = 'I’d ' if bare.split(' ', 1)[0].casefold() in _VERBS else 'I’d pick '
        body = f'{lead}{bare}' + (f' for {goal}.' if goal else '.') + f' {profile.benefit}'
        if other_profile := _activity(other):
            if other_profile != profile:
                body += f' The other option has its own appeal. {other_profile.benefit}'
        return body
    if plan.act == 'example':
        scene = _scene(plan.subject)
        illustration = getattr(scene, plan.material)
        return (f'{_EXAMPLE_LEADS[plan.material]} In {plan.subject}, for example, '
                f'{illustration[:1].lower() + illustration[1:]} '
                f'{_EXAMPLE_RELATIONS[plan.material]}')
    if plan.act == 'collection':
        scene = _scene(plan.subject)
        return (f'I’d choose ordinary traces of how people used {plan.subject}.\n'
                + '\n'.join(f'{i}. {trace[:1].upper() + trace[1:]}.' for i, trace in enumerate(scene.traces[:plan.data[0]], 1)))
    if plan.act == 'explanation':
        signal = SIGNALS[plan.material]
        illustration = signal.illustration
        return f'{signal.lead} {signal.because} For example, {illustration[:1].lower() + illustration[1:]}'
    return ' '.join(_projections(plan))


def _followup(messages):
    if len(messages) < 3 or [message['role'] for message in messages[-3:]] != ['user', 'assistant', 'user']:
        return None
    if not _MORE.fullmatch(followup := _text(messages[-1]['content'])):
        return None
    original = read(messages[-3]['content'])
    if not original or _render(original) != messages[-2]['content']:
        return None
    followup = followup.casefold()
    if 'example' in followup and original.act == 'example':
        body = f'Another detail for {original.subject}. {_EXAMPLE_VARIANTS[original.material]}'
    elif followup.startswith('why'):
        if original.act == 'choice':
            body = f'The appeal for me is the process. {original.data[0].benefit}'
        elif original.act == 'example':
            body = _EXAMPLE_RELATIONS[original.material]
        else:
            return None
    elif original.act == 'choice' and 'example' not in followup:
        body = original.data[0].limit
    elif original.act == 'explanation' and 'example' not in followup:
        body = SIGNALS[original.material].caution
    elif original.act == 'projection' and 'example' not in followup:
        body = _projections(original)[1]
    else:
        return None
    return original, body


_PROTECTED = ('helper/', 'chat/request-', 'chat/open-reasoning-', 'chat/discussion-', 'chat/topic-pack',
              'chat/compose-opening', 'chat/compose-game', 'chat/compose-listen', 'chat/fact-composer',
              'chat/observation-method', 'chat/decision-method', 'chat/memory-recall', 'chat/scenario-effects')


def reply(messages, draft):
    if (draft.get('exact') or confidence.label(draft) == 'verified'
            or any(_PRIOR_LIMIT.match(message['content'].strip()) for message in messages[:-1] if message['role'] == 'user')):
        return None
    if complete := _followup(messages):
        # A standalone lookup for "trade-off" or "example" has no bearing on this visible turn.
        plan, body = complete
        act = 'followup'
    elif str(draft.get('route', '')).startswith(_PROTECTED) or draft.get('sources') or draft.get('verification'):
        return None
    elif plan := read(messages[-1]['content']):
        body, act = _render(plan), plan.act
    else:
        return None
    return dict(route=f'chat/general-compose-{act}', response=body, replaced_route=draft.get('route', ''),
                general_chat=dict(act=act, subject=plan.subject, material=plan.material),
                details='Constructed the requested conversation act from reusable local examples and mechanisms.')
