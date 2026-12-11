"""Build bounded choices, forecasts and creative pieces from the actual request."""

from dataclasses import dataclass
import re

from . import chat_compose, confidence, general_chat_frames, open_ended_chat, shared_fallback
from .discussion import _allowed
from .everyday_options import GOALS, OPTIONS


_CHOICE = re.compile(
    r'(?:(?:would you rather|would you choose to|is it (?:usually )?better to|'
    r'which is better[:,]?|should (?:i|we|you)|do you think (?:i|we) should) )'
    r'(?P<first>.+?) (?:or|versus) (?P<second>.+)', re.I)
_PURPOSE = re.compile(
    r'(?P<second>.+?) (?:if the (?:main )?(?:goal|priority) (?:is|was|were)|'
    r'when (?:you care most about|the priority is)|to prioritize) (?P<goal>.+)', re.I)
_TRAIL = re.compile(r'[,.]?\s+and (?:why|what makes you say that)$', re.I)
_AFFORDANCES = tuple((re.compile(option.pattern, re.I), option) for option in OPTIONS)
_GOAL_CUES = {name: re.compile(pattern, re.I) for name, pattern in GOALS.items()}
_UNREAD = re.compile(
    r'\b(?:if|when|while|unless|without|except|only|must|never|always|than|instead|'
    r'no|not|cannot|but|and|or|versus|please|using|under|at least|at most)\b|n[’\x27]t\b|\d', re.I)
_EXTRA_TERMS = re.compile(r'\b(?:legal(?:ly)?|medical|health advice|interest rate|'
                          r'tax(?:es)?|employees? salaries|clinical|portray|graphic)\b', re.I)
_MORE = re.compile(
    r"(?:(?:what is|what's) the (?:catch|downside|drawback|trade[ -]?off)|"
    r"any (?:downsides?|drawbacks?)|why (?:that one|that choice)|what would change your mind)", re.I)
_QUESTION_BOUNDS = re.compile(r'^(?:in (?:this|our) chat,?\s*)?(?:please )?(?:only use|use only|'
                              r'do not mention|don.t mention|answer in|keep (?:it|all replies) (?:under|to))\b', re.I)
_ADDED = re.compile(r'\b(?:add(?:s|ed|ing)?|start(?:s|ed|ing)?|open(?:s|ed)?|'
                    r'introduc\w*|allow\w*|offer\w*|expand\w*|increas\w*|connect\w*|link(?:ed|ing)?|'
                    r'provided|made available|lent)\b', re.I)
_REMOVED = re.compile(r'\b(?:remov\w*|reduc\w*|eliminat\w*|stopp\w*|disappear\w*|lost|closed|'
                      r'abolish\w*|took away|shorten\w*|cut|ban(?:s|ned|ning)?)\b', re.I)
_MOVED = re.compile(r'\b(?:mov\w*|shift\w*|chang\w*|switche\w*)\b', re.I)
_PEAK_TIME = re.compile(r'\b(?:arriv\w*|visit\w*|book\w*|use|used) .{0,40}\b(?:at once|at the same time|on the same day)\b|'
                        r'\b(?:everyone|everybody|all of us) (?:had|took|got) the same day off\b', re.I)
_PEAK_OUTCOME = re.compile(r'\b(?:waiting|queues?|crowd\w*|demand|use of|public places?|public spaces?|'
                           r'shared (?:facilities|spaces?)|availability|busy)\b', re.I)
_PRIVATE_VOTE = re.compile(r'\b(?:switch\w* to|mov\w* to|vot\w* by|decid\w* .{1,35} by|us\w*) '
                           r'(?:a |an )?(?:secret ballot|anonymous vot\w*|private vot\w*)\b', re.I)
_VOTE_OUTCOME = re.compile(r'\b(?:conversation\w*|discussion\w*|candi[dr]\w*|candor|speak\w*|'
                           r'pressure|disagree\w*|vote\w*|choice\w*|participants?)\b', re.I)
_DESCRIBE = re.compile(
    r'(?:what (?:is |would be )?(?:(?:one|a) )?(?:(?:small|visual|ordinary|specific|concrete|little) )*'
    r'(?:detail|touch) (?:that )?(?:would make|makes?)|'
    r'what (?:is|would be) (?:one|a) way to make|how (?:would|could) you make) '
    r'(?P<setting>.+?) (?:feel|look|seem) (?P<mood>lived[ -]in|realistic|real|eerie|'
    r'ominous|unsettling|welcoming|inviting)', re.I)
_OPENING = re.compile(
    r'(?:(?:please|could you|can you) )?(?:give me|write|draft) (?:me )?(?:the )?'
    r'(?:opening (?P<before>two|three|2|3) sentences|(?P<after>two|three|2|3) opening sentences)'
    r' (?:of|for) (?:an? |the )?(?:(?P<mood>quiet|eerie|gentle|mysterious) )?(?:short )?(?:story|scene) '
    r'(?:set )?(?P<in>in|at|inside|outside|on) (?P<place>.+)', re.I)
_TITLES = re.compile(
    r'(?:give me|suggest|write|come up with) (?:one|a single|a) title for (?:an? |the )?'
    r'(?:short film|film|story|scene|novel|essay) about (?P<theme>.+)', re.I)
_TITLE_EVENT = re.compile(
    r'(?P<first>.+?) (?P<verb>finding|losing|returning|sharing|trading|swapping|saving|'
    r'keeping|hiding|collecting|leaving|repairing|building|making|remembering)'
    r' (?P<second>.+)', re.I)
_LOCATION_STEPS = {
    'public room': 'Someone had set out one more chair than the number on the list',
    'exchange place': 'Someone had left a wrapped parcel where the queue usually began',
    'work space': 'A strip of clean wood showed where a tool had just been taken away',
    'shared outdoors': 'A paper tag had caught on the edge of the nearest bench',
    'performance': 'A light still shone on the mark where the next person was supposed to stand',
    'unspecified place': 'A small brass key lay balanced on the sill beside the door',
}
_VACANT = re.compile(r'\b(?:empty|vacant|deserted|unoccupied|abandoned)\b', re.I)
_VACANT_DETAILS = {
    'routine': 'a worn arc on the floor traces the ordinary path of a door opening and closing',
    'tension': 'a narrow strip of light stops sharply in the middle of the bare floor, with nothing there to cast a shadow',
    'welcome': 'warm light reaches all the way to the threshold, making the way in easy to see',
}


@dataclass(frozen=True)
class Decision:
    first: str
    second: str
    goal: str


def _short(text, *, limit=15):
    return bool(2 <= len(text) <= 100 and chat_compose._PLAIN.fullmatch(text)
                and len(text.split()) <= limit and not _UNREAD.search(text))


def _option(text):
    options = [(match.end(), option) for pattern, option in _AFFORDANCES if (match := pattern.match(text))]
    if not options:
        return None
    longest = max(length for length, _ in options)
    best = [option for length, option in options if length == longest]
    return best[0] if len(best) == 1 else None


def _read_choice(text):
    if not _allowed(text) or _EXTRA_TERMS.search(text):
        return None
    parsed = _CHOICE.fullmatch(_TRAIL.sub('', chat_compose._clean(text)))
    if not parsed:
        return None
    first, second = (parsed[name].removeprefix('to ') for name in ('first', 'second'))
    purpose = _PURPOSE.fullmatch(second)
    goal = ''
    if purpose:
        second, goal = purpose['second'], purpose['goal']
        if not _short(goal):
            return None
    if (not _short(first) or not _short(second) or first.casefold() == second.casefold()):
        return None
    return Decision(first, second, goal)


def _choose(plan):
    pair = [(label, _option(label)) for label in (plan.first, plan.second)]
    if not all(option for _, option in pair) or pair[0][1] == pair[1][1]:
        return None
    criteria = {name for name, pattern in _GOAL_CUES.items() if pattern.search(plan.goal)}
    if plan.goal and not criteria:
        return None
    if criteria:
        matches = [item for item in pair if criteria <= item[1].goals]
        if len(matches) != 1:
            return None
        preferred, profile = matches[0]
        other, alternate = next(item for item in pair if item[0] != preferred)
        body = (f'Given that priority, I’d {_action(preferred)}, because {profile.advantage}. '
                f'The case for choosing to {_action(other)} is that {alternate.advantage}.')
    else:
        (preferred, profile), (other, alternate) = pair
        body = (f'The case for choosing to {_action(preferred)} is that {profile.advantage}. '
                f'If you {_action(other)}, {alternate.advantage}. '
                f'I’d go with the first if that benefit matters more. Its cost is that {profile.drawback}.')
    return body, profile, alternate


def _action(label):
    return f'use {label}' if re.match(r'^(?:a|an|the) ', label, re.I) else label


def _creative(text):
    if not chat_compose._safe(text) or _EXTRA_TERMS.search(text):
        return None
    cleaned = chat_compose._clean(text)
    if ((opening := _OPENING.fullmatch(cleaned)) and _short(opening['place'])
            and not re.search(r'\b(?:before|after|until)\b', opening['place'], re.I)):
        place = opening['place']
        count = 2 if (opening['before'] or opening['after']).casefold() in ('two', '2') else 3
        scene = general_chat_frames._scene(place)
        lead = _LOCATION_STEPS[scene.label]
        first = f'{opening["in"].capitalize()} {place}, {lead[:1].lower() + lead[1:]}.'
        if opening['mood'] in ('eerie', 'mysterious'):
            second = 'Ren turned back toward the doorway and heard the latch lift.'
            third = 'From the far side came a second, much softer click.'
        else:
            second = 'Ren decided to leave it alone until someone came looking for it.'
            third = 'By closing time, Ren was the only one still waiting.'
        return 'opening', ' '.join((first, second, third)[:count])
    if (setting := _DESCRIBE.fullmatch(cleaned)) and _short(setting['setting']):
        mood = general_chat_frames._QUALITIES[setting['mood'].casefold()]
        place = setting['setting']
        if _VACANT.search(place):
            return 'detail', f'In {place}, {_VACANT_DETAILS[mood]}.'
        plan = general_chat_frames.Plan('example', place, mood)
        return 'detail', general_chat_frames._render(plan)
    if (title := _TITLES.fullmatch(cleaned)) and _short(title['theme']):
        event = _TITLE_EVENT.fullmatch(title['theme'])
        if not event or not (_short(event['first']) and _short(event['second'], limit=6)):
            return None
        obj = event['second']
        first, space, rest = obj.partition(' ')
        obj = rest if space and first.casefold() in ('a', 'an', 'the', 'their', 'his', 'her', 'some') else obj
        if event['verb'].casefold() in ('finding', 'losing', 'returning', 'leaving'):
            label = f'Where the {obj} went'
        elif event['verb'].casefold() in ('sharing', 'trading', 'swapping'):
            label = f'The {obj} between us'
        else:
            label = f'What became of the {obj}'
        return 'title', label[:1].upper() + label[1:]
    return None


def _forecast(turn):
    if _PEAK_TIME.search(turn.premise) and _PEAK_OUTCOME.search(turn.focus):
        return ('More people could want the same facilities at once. A place that normally has space over several hours '
                'could have a queue at its busiest moment, even if the total number of visits stays the same. '
                'Some people might switch to less busy places or times.', 'concurrent-demand')
    if _PRIVATE_VOTE.search(turn.premise) and _VOTE_OUTCOME.search(turn.focus):
        return ('People could vote against the apparent majority without having to defend their choice in public. '
                'The discussion before a vote might still be dominated by the same people. '
                'Privacy changes what people can see about the vote itself and gives the group less information about individual reasons.',
                'private-choice')
    bound = open_ended_chat._match(turn)
    if bound is None:
        return None
    card, _, effect = bound
    flags = (_ADDED.search(turn.premise), _REMOVED.search(turn.premise), _MOVED.search(turn.premise))
    if sum(bool(flag) for flag in flags) != 1 or re.search(r'\b(?:not|nobody|none|cannot)\b', turn.premise, re.I):
        return None
    if card.name == 'schedule-access':
        if flags[0]:
            begin = f'Keeping more times available could improve {effect} for people who could not make the old times.'
            if re.search(r'\b(?:evening|later|after work)\b', turn.premise, re.I):
                begin = 'A later time could bring in people who are at work or in class earlier in the day.'
            elif re.search(r'\b(?:weekends?|saturdays?|sundays?)\b', turn.premise, re.I):
                begin = 'Weekend hours could bring in people who cannot spare time on a weekday.'
        elif flags[1]:
            begin = f'{effect.capitalize()} could fall among people whose available times disappear. Some could switch times if another slot overlaps.'
        else:
            begin = f'{effect.capitalize()} would probably shift between groups. The people who gain a usable time can attend more easily, while others may lose their only slot.'
    elif card.name == 'habitat-continuity':
        begin = ('More usable links could give animals a route between patches without crossing as much exposed ground.'
                 if flags[0] else 'Losing a usable link could make some patches harder to reach, especially for animals that do not travel far.'
                 if flags[1] else '')
    elif card.name == 'shared-capacity':
        begin = ('People who cannot justify buying their own could use a shared supply. If demand overlaps, they might have to reserve it.'
                 if flags[0] else 'People relying on the shared supply would have to find another source, own their own, or do without.'
                 if flags[1] else '')
    elif card.name == 'local-wayfinding' and flags[1]:
        begin = ('First-time visitors could follow consistent landmarks or signs at each junction. '
                 'Without a cue where routes split, someone would have to remember directions from the entrance or ask for help.')
    else:
        return None
    return (f'{begin} {card.boundary}', card.name) if begin else None


_ARTIFACT_ROUTES = ('chat/story-unsupported', 'chat/request-clarify', 'chat/followup-noted',
                    'chat/open-ended-unsure', 'chat/memory-talk-noted', 'chat/everyday-suggest')
_CHOICE_ROUTES = ('chat/plus-hypothetical', 'chat/core-decision', 'chat/compose-choice-clarify',
                  'chat/general-compose-choice', 'chat/social-preference', 'chat/social-choice-clarify',
                  'chat/open-ended-unsure')


def reply(messages, draft):
    route = draft.get('route', '')
    verification = draft.get('verification')
    if (draft.get('exact') or confidence.label(draft) == 'verified'
            or (verification and (not isinstance(verification, dict) or verification.get('status') != 'unchecked'))
            or any(_QUESTION_BOUNDS.match(msg['content'].strip()) for msg in messages[:-1] if msg['role'] == 'user')):
        return None
    allowed = bool(open_ended_chat._SOFT_ROUTES.fullmatch(route))
    text = messages[-1]['content']
    if len(messages) >= 3 and _MORE.fullmatch(chat_compose._clean(text)) and (allowed or route in _CHOICE_ROUTES):
        question, answer = messages[-3:-1]
        if question['role'] == 'user' and answer['role'] == 'assistant':
            decision = _read_choice(question['content'])
            choice = _choose(decision) if decision else None
            if choice and answer['content'] == choice[0]:
                _, preferred, alternate = choice
                response = (f'I’d reconsider if the other advantage matters more: {alternate.advantage}.'
                            if text.casefold().startswith('what would change') else
                            f'The trade-off is that {preferred.drawback}.')
                if text.casefold().startswith('why'):
                    response = f'The deciding factor is that {preferred.advantage}.'
                return dict(route='chat/everyday-compose-followup', response=response)
    if draft.get('sources'):
        return None
    scene = draft.get('general_chat') or {}
    vacant_example = route == 'chat/general-compose-example' and _VACANT.search(scene.get('subject', ''))
    if (allowed or route in _ARTIFACT_ROUTES or vacant_example) and (piece := _creative(text)):
        kind, body = piece
        return dict(route=f'chat/everyday-compose-{kind}', response=body, everyday_compose={'act': kind})
    if (allowed or route in _CHOICE_ROUTES) and (decision := _read_choice(text)):
        if result := _choose(decision):
            return dict(route='chat/everyday-compose-decision', response=result[0],
                        everyday_compose=dict(act='decision', options=[decision.first, decision.second], goal=decision.goal))
    if allowed or route == 'chat/open-ended-consequence':
        if (turn := open_ended_chat._read(text)) and turn.kind == 'consequence':
            if result := _forecast(turn):
                return dict(route='chat/everyday-compose-forecast', response=result[0],
                            everyday_compose=dict(act='forecast', mechanism=result[1], premise=turn.premise, outcome=turn.focus))
    return None
