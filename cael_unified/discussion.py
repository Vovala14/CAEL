"""Compose bounded answers about evidence and explicit competing priorities."""

from dataclasses import dataclass
import re

from . import confidence, conversation_cards as dialogue, topic_pack
from .topic_pack_rules import restricted


_DRAFT = re.compile(r'^chat/(?:general(?:-answer-[\w-]+)?|advice-schema|plus-view|reader|'
                    r'open-retrieval|core-open|core-knowledge|topic-card|conversation-card-clarify|'
                    r'about-how|local-(?:ident|smalltalk|other)|dialogue-(?:advice|slot)|problem-ask)$')
_FORM = re.compile(r'\b(?:according to|cite (?:a|your|the)|with citations?|'
                   r'in (?:exactly |at most |at least )?(?:\d+|one|two|three) (?:words?|sentences?|lines?)|'
                   r'answer in|provide (?:sources|citations))\b|[{}\x60]', re.I)
_COMPOUND = re.compile(r'\b(?:and|or|but|unless|if|while|because|except|instead of|rather than|'
                      r'not|never|neither|without|cannot|\w+n[\'’]t)\b', re.I)
_PLACEHOLDER = re.compile(r'^(?:it|that|this|they|them|he|she|the former|the latter)$', re.I)
_TEST = re.compile(r'^(?:how (?:could|can|would|do|should) (?:you|we|i|someone) '
                   r'(?:test|check|tell|find out|know|see|evaluate) (?:whether|if|that)|'
                   r'what (?:evidence|data|results?|observations?) (?:would|could) '
                   r'(?:show|suggest|demonstrate|support|indicate|confirm)(?: that)?) (?P<claim>.+)$', re.I)
_INFERENCE = re.compile(r'^(?:does (?:that|this|the timing|the observation) '
                        r'(?:prove|show|establish|mean)(?: that)?|(?:is|would) (?:that|this) '
                        r'(?:be )?enough to (?:say|conclude|show|prove)(?: that)?|'
                        r'can we (?:say|conclude) that) (?P<claim>.+)$', re.I)
_LINK = re.compile(r'^(?P<factor>.+?) (?:actually )?(?:(?P<up>increas(?:e[sd]?)|rais(?:e[sd]?)|boost(?:s|ed)?)|'
                   r'(?P<down>(?:reduc|decreas)(?:e[sd]?)|cut[s]?|lower(?:s|ed)?)|'
                   r'caus(?:e[sd]?|ing)|affect(?:s|ed)?|(?:leads?|led) to|results? in|resulted in|'
                   r'help(?:s|ed)?|makes?|made|improv(?:e[sd]?)) (?P<outcome>.+)$', re.I)
_DOUBT = re.compile(r'^what (?:(?:result|finding|evidence) )?would '
                    r'(?:weaken|undermine|count against|make you doubt) '
                    r'(?:that(?: claim| hypothesis| explanation)?|it)$', re.I)
_ACHIEVEMENT = re.compile(r'^(?P<actors>[\w’\' -]+?) (?P<action>find|reach|complete|finish|remember) '
                          r'(?P<goal>[\w’\' -]+)$', re.I)
_TIME = re.compile(r'\b(?:wait(?:s|ing)?|times?|duration|delay[s]?|minutes?)\b', re.I)
_EVENT = re.compile(r'\b(?:visits?|returns?|turns?|errors?|mistakes?|bookings?|cancellations?|'
                    r'complaints?|requests?|dropouts?|no-shows?|completions?|submissions?)\b', re.I)
_WASTE = re.compile(r'\b(?:litter|waste|discarded items)\b', re.I)
_SCORE = re.compile(r'\b(?:scores?|ratings?|grades?)\b', re.I)
_DIRECTION = {'more': 'up', 'higher': 'up', 'fewer': 'down', 'less': 'down', 'lower': 'down'}
_ACTOR_PRONOUNS = {'i', 'you', 'we', 'they', 'he', 'she'}


@dataclass(frozen=True)
class Hypothesis:
    factor: str
    outcome: str
    direction: str
    inference: bool


@dataclass(frozen=True)
class Priority:
    reason: str
    step: str
    minimum: bool = False


_PRIORITIES = {
    'speed': Priority('a delay blocks someone or misses a real deadline',
                      'Set a turnaround target for urgent work and remove a step that adds waiting'),
    'accuracy': Priority('mistakes mislead people or take substantial work to correct',
                         'Identify what must be correct and give those details a second check', True),
    'reliability': Priority('people need to make plans around what you promise',
                            'Write down what people can count on, then check how often you deliver it', True),
    'flexibility': Priority('needs vary and a fixed arrangement leaves some cases unserved',
                            'Reserve room for exceptions and decide in advance who can approve a change'),
    'privacy': Priority('people would need to reveal details that are unrelated to the service',
                        'Keep only the information needed to deliver the service and set a deletion date', True),
    'convenience': Priority('extra steps cause people to give up on something useful',
                            'Remove one repeated step and see whether more people complete the process'),
    'cost': Priority('spending on one option would make another important activity unaffordable',
                     'Set a spending ceiling and compare what the options cost to run over time'),
    'access': Priority('asking everyone to meet the same condition would leave some people out',
                       'Identify who is unable to take part and remove the largest barrier you can afford to change', True),
    'simplicity': Priority('people skip a process because they cannot remember or follow all its rules',
                           'Keep the common path short and handle unusual cases separately'),
    'accountability': Priority('people need to know who can act or correct a mistake',
                               'Give each decision one named owner and keep the reason visible', True),
    'consistency': Priority('the same situation should get the same treatment each time',
                            'Agree on a rule for the common cases and make exceptions explicit', True),
    'choice': Priority('people have needs or preferences that one option cannot meet',
                       'Offer a small set of meaningfully different options with a clear default'),
    'durability': Priority('repeated replacement costs more effort than getting it right once',
                           'Check how the option performs over repeated use before choosing'),
}
_ALIASES = {
    'speed': ('fast turnaround', 'quick turnaround', 'turnaround time', 'a quick response'),
    'accuracy': ('precision', 'correctness'),
    'reliability': ('dependability', 'long-term reliability', 'predictability'),
    'flexibility': ('adaptability', 'room to adapt'),
    'privacy': ('data privacy', 'personal privacy'),
    'convenience': ('ease of use', 'less friction'),
    'cost': ('low cost', 'lower cost', 'affordability', 'keeping costs down'),
    'access': ('equal access', 'accessibility', 'wider access', 'inclusion'),
    'simplicity': ('fewer rules', 'less complexity'),
    'accountability': ('clear ownership', 'clearer responsibilities', 'clear responsibilities'),
    'consistency': ('uniformity', 'consistent treatment'),
    'choice': ('autonomy', 'freedom to choose'),
    'durability': ('longevity', 'longer life'),
}
_VALUE = {label: name for name, aliases in _ALIASES.items() for label in (name, *aliases)}
_VALUES = '|'.join(re.escape(label) for label in sorted(_VALUE, key=lambda label: (-len(label), label)))
_PAIR = rf'(?P<left>{_VALUES})\s+(?:or|and|over|against|versus)\s+(?P<right>{_VALUES})'
_CONTEXT = r'(?:(?:for|in|with|when) (?P<context>[^,:?]+)[,:] )?'
_TAIL = r'(?: (?:for|in|when) (?P<tail>[^,:?]+))?'
_CHOICE = tuple(re.compile(frame, re.I) for frame in (
    _CONTEXT + r'(?:what matters more|which (?:matters more|should come first|is better)|what is more important)'
    r'(?: (?:for|in|when) (?P<scope>[^,:?]+))?[,:]? ' + _PAIR,
    r'how (?:would|should|could|can|do) (?:you|we|i) (?:weigh|balance|trade off|compare) ' + _PAIR + _TAIL,
    r'should (?P<actor>[^,:?]+?) (?:prioriti[sz]e|choose|value|emphasize) ' + _PAIR + _TAIL,
    r'is (?P<left>' + _VALUES + r') more important than (?P<right>' + _VALUES + r')' + _TAIL,
))
_PREFERENCE = re.compile(rf'^(?P<value>{_VALUES}) (?:is the priority|matters most|comes first)[.!]\s+'
                         r'what (?:would|should|could) (?:you|we|i) do first\??$', re.I)

# A setting contributes concrete ways to act on a priority. The same actions can be used with different pairs.
_SETTINGS = tuple((re.compile(pattern, re.I), actions) for pattern, actions in (
    (r'\b(?:timetable|schedules?|calendar|appointments?|opening hours|shifts?|sessions?)\b', {
        'reliability': 'Publish the usual slots and decide how much advance notice a change needs',
        'flexibility': 'Keep a few slots free for changes and use them before moving a promised slot',
        'accountability': 'Name who can change each entry and who needs to be told when it moves',
        'simplicity': 'Use one shared calendar and one way to request a change',
    }),
    (r'\b(?:translations?|translat\w*|reports?|documents?|messag\w*|publications?|instructions?)\b', {
        'accuracy': 'Give names, numbers and passages where wording changes the meaning a second review',
        'speed': 'Set a turnaround target and send routine work through a shorter review path',
    }),
    (r'\b(?:librar(?:y|ies)|lending|loans?|memberships?|rentals?|checkouts?|registrations?)\b', {
        'convenience': 'Use one short sign-up and reuse the same member ID at checkout',
        'privacy': 'Use a member ID and a due date for a loan, and remove borrowing details once they are no longer needed',
    }),
    (r'\b(?:lessons?|classes?|workshops?|tutor\w*|training|courses?|events?|clubs?)\b', {
        'access': 'Check who cannot attend at the proposed fee, location or time and remove the main barrier',
        'cost': 'Set a cost per participant and share materials or space before reducing places',
    }),
    (r'\b(?:repairs?|mainten\w*|fixes|servicing)\b', {
        'reliability': 'Verify that the original problem is gone before closing a repair and record repeat faults',
        'speed': 'Acknowledge new requests quickly and group similar repairs into the same session',
        'durability': 'Check whether faults return after repeated use',
    }),
))


@dataclass(frozen=True)
class Choice:
    first: str
    second: str
    setting: str


def _allowed(text):
    return (len(text) <= 420 and text.count('?') <= 1 and not restricted(text)
            and not any(pattern.search(text) for pattern in (
                dialogue.CRISIS, dialogue.LIMITED, dialogue.LIMITS, dialogue.EXACT_FORMAT,
                topic_pack.HIGH_STAKES, _FORM,
            )))


def _phrase(text):
    return (3 <= len(text) <= 130 and re.fullmatch(r"[\w’' -]+", text) is not None
            and not (_COMPOUND.search(text) or _PLACEHOLDER.fullmatch(text)))


def _hypothesis(question):
    request = _TEST.fullmatch(question) or _INFERENCE.fullmatch(question)
    link = _LINK.fullmatch(request['claim']) if request else None
    if link and _phrase(link['factor']) and _phrase(link['outcome']):
        outcome = link['outcome']
        head, _, rest = outcome.partition(' ')
        direction = next((name for name in ('up', 'down') if link[name]), '')
        if not direction and rest and head.casefold() in _DIRECTION:
            direction, outcome = _DIRECTION[head.casefold()], rest
        return Hypothesis(link['factor'], outcome, direction, request.re is _INFERENCE)
    return None


def _choice(question):
    for form in _CHOICE:
        match = form.fullmatch(question)
        if match is None:
            continue
        fields = match.groupdict()
        first, second = (_VALUE[match[key].casefold()] for key in ('left', 'right'))
        context, scope, tail, actor = (fields.get(key) or '' for key in ('context', 'scope', 'tail', 'actor'))
        if actor.casefold() in _ACTOR_PRONOUNS:
            actor = ''
        if any(not _phrase(text) for text in (context, scope, tail, actor) if text) or (context and scope):
            return None
        setting = context or scope or tail or actor
        if actor and re.match(r'^(?:its|their) ', tail, re.I):
            setting = f'{actor}’s {tail.split(" ", 1)[1]}'
        return Choice(first, second, setting) if first != second else None
    return None


def _request(text):
    last = re.split(r'(?<=[.!?])\s+', text)[-1]
    return ' '.join(last.strip(' ?.').split())


def _previous(messages):
    for message in reversed(messages[-9:-1]):
        if message['role'] != 'user':
            continue
        text = message['content'].strip()
        if dialogue.ACK.fullmatch(text):
            continue
        if _allowed(text):
            return _request(dialogue._split_topic(text)[0])
        break
    return ''


def _measure(outcome):
    achievement = _ACHIEVEMENT.fullmatch(outcome)
    if achievement and not achievement['actors'].lower().startswith(('a ', 'an ', 'the way ')):
        action, goal = achievement['action'].lower(), achievement['goal']
        actors = re.sub(r'^(?:the|some|more) ', '', achievement['actors'], flags=re.I)
        return (f'Record the share of {actors} who {action} {goal} without extra help',
                'differences in prior experience')
    if _TIME.search(outcome):
        return (f'For “{outcome}”, start and stop the clock at the same points and compare typical times',
                'changes in workload or in who turns up')
    if _EVENT.search(outcome):
        return (f'Count “{outcome}” per comparable set of opportunities, using the same time window',
                'changes in the number or mix of participants')
    if _WASTE.search(outcome):
        return (f'Measure “{outcome}” over the same area or workload and the same length of time',
                'changes in how heavily the area or service is used')
    if _SCORE.search(outcome):
        return (f'Compare “{outcome}” using the same scoring rule and starting level',
                'differences in who chose to take part')
    return (f'Decide before the comparison how you will measure “{outcome}”, and use that same measure for both groups',
            'a change in the group or the timing')


def _evidence_answer(hypothesis, doubt=False):
    measure, alternative = _measure(hypothesis.outcome)
    factor = hypothesis.factor
    compare = f'Compare otherwise similar cases with and without {factor} over the same period.'
    direction = hypothesis.direction
    if doubt:
        result = f'doesn’t go {direction}' if direction else 'doesn’t change in the predicted way'
        return (f'{compare} {measure}. If that measure consistently {result} with {factor}, it weakens the claim. '
                'One small or noisy comparison may leave the question open.')
    opening = (f'I wouldn’t treat that alone as proof. {alternative.capitalize()} could also affect “{hypothesis.outcome}”. '
               if hypothesis.inference else '')
    expected = f'goes {direction}' if direction else 'changes in the predicted way'
    return (f'{opening}{compare} Where practical, assign cases to each condition at random. '
            f'{measure}. The claim gains support if that measure consistently {expected} in the group with {factor}.')


def _step(priority, setting):
    for pattern, actions in _SETTINGS:
        if priority in actions and pattern.search(setting):
            return actions[priority]
    return _PRIORITIES[priority].step


def _choice_answer(choice, selected=''):
    first, second = choice.first, choice.second
    setting = f'For {choice.setting}, ' if choice.setting else ''
    if selected:
        step = _step(selected, choice.setting)
        lead = f'{setting}start' if setting else 'Start'
        return (f'{lead} with one thing that protects {selected}. {step}. '
                f'After trying it, check what it does to {second if selected == first else first}.')
    if _PRIORITIES[second].minimum and not _PRIORITIES[first].minimum:
        first, second = second, first
    conditions = (f'{first} matters most when {_PRIORITIES[first].reason}. '
                  f'{second.capitalize()} matters most when {_PRIORITIES[second].reason}.')
    lead = setting + conditions if setting else conditions[0].upper() + conditions[1:]
    if _PRIORITIES[first].minimum == _PRIORITIES[second].minimum:
        proposal = f'My starting point would be to put two small checks in place. {_step(first, choice.setting)}. {_step(second, choice.setting)}.'
    else:
        proposal = (f'I’d protect a minimum level of {first} first. {_step(first, choice.setting)}. '
                    f'Once that is in place, improve {second}. {_step(second, choice.setting)}.')
    return f'{lead} {proposal}'


def reply(messages, previous):
    """Only replace a loose draft when an explicit discussion request is understood."""
    if (previous.get('verification') or previous.get('sources')
            or previous.get('confidence_label') in ('verified', 'sourced')
            or confidence.label(previous) in ('verified', 'sourced')):
        return None
    route = str(previous.get('route', ''))
    generic_decision = (route == 'chat/core-decision'
                        and str(previous.get('response', '')).startswith('Here is a simple way to compare '))
    if not (dialogue.WEAK.fullmatch(route) or _DRAFT.fullmatch(route) or generic_decision):
        return None
    text = messages[-1]['content'].strip()
    if not _allowed(text):
        return None
    current, switched = dialogue._split_topic(text)
    question = _request(current)
    hypothesis = _hypothesis(question)
    choice = _choice(question)
    doubt = False
    selected = ''
    if hypothesis is None and choice is None and not switched:
        doubt = bool(_DOUBT.fullmatch(question))
        preference = _PREFERENCE.fullmatch(current)
        if doubt:
            hypothesis = _hypothesis(_previous(messages))
        elif preference:
            choice = _choice(_previous(messages))
            selected = _VALUE[preference['value'].casefold()]
            if choice and selected not in (choice.first, choice.second):
                choice = None
    if hypothesis is not None:
        return {'route': 'chat/discussion-evidence', 'response': _evidence_answer(hypothesis, doubt),
                'details': 'Compared the stated hypothesis against an alternative explanation.'}
    if choice is not None:
        return {'route': 'chat/discussion-tradeoff', 'response': _choice_answer(choice, selected),
                'details': f'Applied decision criteria for {choice.first} and {choice.second}.'}
    return None
