"""Compose everyday answers by binding an action, outcome and reply type."""

from dataclasses import dataclass
import re

from . import confidence, shared_fallback
from .conversation_mechanisms import MECHANISMS
from .discussion import _allowed
from .word_senses import readings


_SOFT_ROUTES = re.compile(
    r'^chat/(?:general-answer-[\w-]+|general-(?:how|why|question)|advice(?:-[\w-]+)?|'
    r'conversation-card-[\w-]+|talk-[\w-]+|local-[\w-]+|core-(?:open|knowledge|fallback)|'
    r'plus-(?:view|follow-up)|dialogue-(?:advice|slot|topic)|reader|topic-card|topic-pack|open-retrieval|'
    r'evidence-missing|cause-uncertain|cannot-answer|guard-[\w-]+|memory-talk-noted|'
    r'problem-ask|about-how|complete-unknown|team-last-resort|scenario-clarify|relation-unsure)$'
)
_EXPLAIN = re.compile(r'^(?:why|how come|what explains|how (?:does|do|did|can)(?! (?:i|we|you)\b)) (?P<focus>.+)$', re.I)
_PROJECT = re.compile(
    r'^(?:(?:if|suppose|imagine) (?P<before>[^,]+),\s*(?P<ask>(?:what|how)\b.+)|'
    r'(?P<first>(?:what|how)\b.+?) if (?P<after>.+))$', re.I)
_PROJECT_ASK = re.compile(r'^(?:what (?:would|could|might) (?:happen|change|be the (?:effect|impact))|'
                          r'how (?:would|could|might))\b', re.I)
_DESIGN = re.compile(r'^(?:how (?:could|can|would) (?:we|i|you)|what(?: is|[’\x27]s) one way to)'
                     r' (?:change|design|redesign|arrange|adapt|organize|organise) (?P<target>.+?) '
                     r'(?:so (?:that )?|to )(?P<goal>.+)$', re.I)
_OTHER = re.compile(r'\b(?:tell me how|show me how|the (?:most|best|worst)|'
                    r'according to|recent(?:ly)?|today|this year|in my area|'
                    r'how (?:many|much|long)|and (?:what|how|why|which|who|where|when)|'
                    r'what (?:date|price|number|score)|can you (?:prove|calculate)|'
                    r'exact(?:ly)?|a true story|your (?:real|own|personal) experience)\b', re.I)
_UNSUPPORTED = re.compile(r'\b(?:only|unless|except|without|always|never|at (?:least|most)|'
                          r'no (?:more|less)|instead of|rather than|even if|preferably)\b', re.I)
_MULTI_CHANGE = re.compile(r'\b(?:and|but|or|then|because|although)\b', re.I)
_REFERENCE = re.compile(r'^(?:they|this|that|it|these|those|them|he|she)\b', re.I)
_QUALIFIED = re.compile(r'\b(?:because|although|however|whereas|but|not|cannot|no longer)\b|n[’\x27]t\b', re.I)
_FOLLOW = {
    'example': re.compile(r'^(?:(?:can|could|would) you )?(?:give|show) (?:me )?(?:a concrete|an|one) example$', re.I),
    'limit': re.compile(r'^(?:what(?: is|[’\x27]s) the (?:catch|downside|trade[ -]?off)|any (?:drawback|downside)s?)$', re.I),
}
_AGAINST = {
    'divided-attention': re.compile(r'\b(?:improv\w*|help\w*|boost\w*|increas\w*) (?:your |our )?(?:focus|attention|concentrat\w*)\b', re.I),
    'routine-compression': re.compile(r'\b(?:improv\w*|strengthen\w*|sharpen\w*) (?:the |your )?(?:recall|memory)\b', re.I),
}
_BANK = tuple((card, re.compile(card.cause, re.I), re.compile(card.effect, re.I)) for card in MECHANISMS)


@dataclass(frozen=True)
class Turn:
    kind: str
    focus: str
    premise: str = ''
    target: str = ''


def _read(text):
    if not _allowed(text) or _OTHER.search(text) or '\n' in text or re.search(r'["“”<>]', text):
        return None
    text = text.strip().rstrip('?.!')
    if conditional := _PROJECT.fullmatch(text):
        ask = conditional['ask'] or conditional['first']
        premise = conditional['before'] or conditional['after']
        if (_PROJECT_ASK.match(ask) and not (_UNSUPPORTED.search(text) or _MULTI_CHANGE.search(premise))
                and len(shared_fallback._terms(premise)) >= 2):
            return Turn('consequence', ask, premise)
        return None
    if question := _EXPLAIN.fullmatch(text):
        focus = question['focus']
        if (not _REFERENCE.match(focus) and not _UNSUPPORTED.search(focus) and not _QUALIFIED.search(focus)
                and len(shared_fallback._terms(focus)) >= 2):
            return Turn('explanation', focus)
        return None
    design = _DESIGN.fullmatch(text)
    request = shared_fallback._request(text) if not design else None
    if design or (request and request.kind == 'proposal' and request.target):
        target, goal = (design['target'], design['goal']) if design else (request.target, request.focus)
        if (not _UNSUPPORTED.search(text) and not _MULTI_CHANGE.search(goal) and len(target.split()) <= 14
                and not _REFERENCE.match(target)):
            return Turn('proposal', goal, target=target)
    return None


def _match(turn):
    candidates = []
    for card, cause, effect in _BANK:
        if turn.kind == 'consequence':
            a, b = cause.search(turn.premise), effect.search(turn.focus)
        elif turn.kind == 'proposal':
            a, b = cause.search(turn.target), effect.search(turn.focus)
            if not card.intervention:
                continue
        else:
            a, b = cause.search(turn.focus), effect.search(turn.focus)
            contrary = _AGAINST.get(card.name)
            if contrary and contrary.search(turn.focus):
                continue
            if a and b and a.start() < b.end() and b.start() < a.end():
                # The same cue cannot establish both roles.
                continue
        if a and b:
            candidates.append((card, a[0], b[0]))
    return candidates[0] if len(candidates) == 1 else None


def _response(turn, card):
    if turn.kind == 'proposal':
        return f'For {turn.target}, I’d start here. {card.intervention} {card.boundary}'
    if turn.kind == 'consequence':
        return f'{card.explanation} {card.boundary}'
    return f'{card.explanation} {card.example}'


def _followup(messages, last):
    kind = next((name for name, pattern in _FOLLOW.items() if pattern.fullmatch(last.rstrip('?.! '))), None)
    if kind is None or len(messages) < 3:
        return None
    previous, answer = messages[-3:-1]
    if previous['role'] != 'user' or answer['role'] != 'assistant':
        return None
    if (turn := _read(previous['content'])) and (bound := _match(turn)):
        card, first, second = bound
        if answer['content'] == _response(turn, card):
            return dict(route='chat/open-ended-followup',
                        response=card.example if kind == 'example' else card.boundary,
                        open_ended=dict(act=kind, mechanism=card.name, roles=[first, second]))
    return None


def _wrong_sense(focus, body):
    asked = {(reading.family, reading.sense) for reading in readings(focus)}
    return any(family == reading.family and sense != reading.sense
               for reading in readings(body) for family, sense in asked)


def reply(messages, draft):
    """Handle low-confidence general chat while preserving specialist replies."""
    route = draft.get('route', '')
    verification = draft.get('verification')
    if (not messages or messages[-1]['role'] != 'user' or draft.get('exact')
            or confidence.label(draft) == 'verified' or not _SOFT_ROUTES.fullmatch(route)):
        return None
    text = ' '.join(messages[-1]['content'].strip().split())
    # An exact replay of the previous composed answer establishes the subject.
    # The team can label a single-word dictionary lookup unchecked.
    dictionary = (route == 'chat/topic-pack' and
                  (not verification or isinstance(verification, dict) and verification.get('status') == 'unchecked'))
    if dictionary or not (draft.get('sources') or verification):
        if result := _followup(messages, text):
            return result
    if draft.get('sources') or verification:
        return None
    if not (turn := _read(messages[-1]['content'])):
        return None
    # Reuse the existing body extractor and intent checker when a legacy
    # answer is on topic. Topic words in a heading alone do not count.
    request = shared_fallback.Request(turn.kind, turn.focus, text, turn.premise, turn.target)
    body = shared_fallback._evidence_body(str(draft.get('response', '')), request)
    crossed = _wrong_sense(turn.premise or turn.target or turn.focus, body)
    supported, _ = shared_fallback._judge(draft, request, False)
    if supported and not crossed:
        return None
    if bound := _match(turn):
        card, first, second = bound
        return dict(route=f'chat/open-ended-{turn.kind}', response=_response(turn, card),
                    open_ended=dict(act=turn.kind, mechanism=card.name, roles=[first, second],
                                    premise=turn.premise, target=turn.target))
    subject = shared_fallback._terms(turn.premise or turn.target or turn.focus)
    if crossed or (len(subject) >= 2 and not subject & shared_fallback._terms(body)
                   and confidence.label(draft) not in ('not answered', 'sourced')):
        content = {
            'explanation': 'I don’t have a reliable explanation for that.',
            'consequence': 'I haven’t worked out what would change in that scenario.',
            'proposal': 'I haven’t found a concrete suggestion that fits this situation.',
        }[turn.kind]
        return dict(route='chat/open-ended-unsure', response=content,
                    open_ended=dict(act=turn.kind, replaced_route=draft['route']))
    return None
