"""Compose scoped explanations, qualitative comparisons and counterfactuals.

The existing topic deck supplies explicit causal statements. A small feature deck
supplies directional effects with conditions. The parser binds the requested
effect or comparison dimension before the composer selects evidence.
"""
from dataclasses import dataclass, replace
from functools import lru_cache
import os
import re

from . import causal_cards, confidence, topic_cards, understand, word_senses
from .discussion import _allowed
from .reasoning_factors import DIMENSIONS, FEATURES
from .topic_pack_rules import evidence_allowed

_MODAL = r'(?:would|could|might|will|does|do|did|can)'
_COMPARE = tuple(re.compile(pattern) for pattern in (
    r'(?:(?:can|could|would) you )?compare (?P<first>.+?) (?:with|and|versus|vs\.?|to) (?P<second>.+)',
    rf'(?:how {_MODAL} )(?P<first>.+?) compare (?:with|to|against) (?P<second>.+)',
    r'what(?: is the|\'s the) difference between (?P<first>.+?) and (?P<second>.+)',
    r'(?:(?:which|what) (?:is|would be|works) (?:a )?better|which would you (?:pick|choose|use))'
    r'(?:(?: for| in terms of| when it comes to) (?P<metric>.+?))?[:,]? (?P<first>.+?) (?:or|versus) (?P<second>.+)',
    r'is (?P<first>.+?) better than (?P<second>.+)',
))
_IMPACT = tuple(re.compile(pattern) for pattern in (
    rf'(?:how|why) {_MODAL} (?P<action>.+?) (?P<verb>affect|change|influence|improve|ease|reduce|increase|cut|help(?: with)?) (?P<tail>.+)',
    rf'what (?:effect|impact) {_MODAL} (?P<action>.+?) have on (?P<tail>.+)',
))
_HYPOTHESIS = tuple(re.compile(pattern) for pattern in (
    rf'what (?:(?:would |could |might |will )?(?:happen|change)|happens|changes)(?: to (?P<tail>.+?))? (?:if|when) (?P<action>.+)',
    rf'if (?P<action>.+?), (?:what (?:{_MODAL} (?:happen|change)|happens|changes)(?: to (?P<tail>.+))?|'
    rf'how {_MODAL} (?P<metric>.+?) (?:change|be affected))',
))
_SWAP = re.compile(r'(?:(?:a |the )?[a-z][a-z -]{0,45} )?(?:replaced?|swapped?|switched? from|switch(?:ed)? from) (.+?) (?:with|for|to) (.+)')
_CHANGE = re.compile(r'(?:(?:[a-z][a-z -]{0,42}?) )?(adds?|added|introduces?|introduced|uses?|used|'
                     r'installs?|installed|removes?|removed|drops?|dropped|takes? away|took away|stops? using|stopped using) (.+)')
_ACTION_PREFIX = re.compile(r'^(adding|using|introducing|installing|removing|dropping) ')
_WHY = re.compile(rf'(?:explain why|how come|why) (?:{_MODAL} )?(.+)')
_OBSERVATION = re.compile(r'(.+?)[.!] (?:why is that|why does that happen|what explains that)')
_TRIGGER = re.compile(r'\b(?:forms?|builds?(?: up)?|occurs?|develops?|appears?|results?) (?:up )?when\b', re.I)
_NEGATION = re.compile(r"\b(?:no|not|never|without|hardly|less|cannot)\b|n['’]t\b", re.I)
_EXTRA = re.compile(r"\b(?:except|unless|without|despite|although|but only|only if|provided|whereas|"
                    r"rather than|compared with|under \d|at (?:most|least)|with a budget|"
                    r"and (?:explain|mention|give|include|tell|compare|calculate|why|how|what))\b", re.I)
_CONTEXT = re.compile(r'(?P<body>.+?) (?P<link>in terms of|when it comes to|with respect to|for|with|at|in) (?P<tail>.+)')
_FOLLOWUP = re.compile(r'(?:and (?:for|on|what about)|how about|what about) (.+)')
_EARLIER_LIMIT = re.compile(r"^(?:for (?:this|the) (?:conversation|comparison)[,:] )?(?:"
                            r"(?:please )?(?:use only|keep it|do not|don't|no |without |answer in)|"
                            r"(?:we|i) (?:only have|have only|don't have|do not have))\b", re.I)
_CASUAL = re.compile(r'\b(?:here|me|my|mine|our|your|yours|them|hers|his|its|it|this|that|these|those|'
                     r'exactly|today|yesterday|tomorrow|now|always)\b', re.I)
_QUALIFIER = re.compile(r'\b(?:if|as soon as|when|before|after|while|even|because|once|during)\b', re.I)
_EXPLANATION_STOP = {'explain', 'cause', 'happen', 'actually', 'really', 'sometimes', 'does', 'did', 'make',
                     'often', 'tend', 'typical'}
_PROTECTED = ('helper/', 'chat/request-', 'chat/compose-', 'chat/social-', 'chat/memory-', 'chat/fact-composer',
              'chat/topic-pack', 'chat/discussion-', 'chat/option-', 'chat/cause-uncertain', 'chat/card-cause')
_DISPLAY_AXES = {
    'waiting': 'waiting time', 'delay': 'response time', 'discoverability': 'finding things',
    'revision': 'keeping information current', 'recovery': 'recovering from a breakdown',
}
_CHANGE_WORDS = {
    'discoverability': ('make things harder to find', 'make things easier to find'),
    'revision': ('make updates harder to distribute', 'make updates easier to distribute'),
    'recovery': ('make recovery harder', 'make recovery easier'),
}
_DIRECTIONS = {
    'reduce': -1, 'cut': -1, 'increase': 1, 'ease': 1, 'improve': 1, 'help': 1, 'help with': 1,
}
# The named metric increases when the underlying dimension decreases.
_INVERSE = {'speed', 'distractions'}
_FAVOUR_LOWER = {'waiting', 'delay'}
_CAP = 10


@dataclass(frozen=True)
class Query:
    kind: str
    features: tuple[str, ...] = ()
    metric: str = ''
    setting: str = ''
    sign: int = 1
    expected: int = 0
    observed: str = ''


def _normal(text):
    return ' '.join(text.casefold().replace('’', "'").replace('–', '-').split())


def _label(text):
    return re.sub(r'^(?:a|an|the) ', '', _normal(text).strip(' ?!.,:'))


_FEATURES = {feature.name: feature for feature in FEATURES}
_NAMES = {_label(name): feature.name for feature in FEATURES for name in (feature.name, *feature.aliases)}
_METRICS = {_label(name): dimension for dimension, aliases in DIMENSIONS.items() for name in (dimension, *aliases)}


def _tail(text):
    """Accept a known dimension and at most one explicitly named setting."""
    plain = _label(text)
    if plain in _METRICS:
        return _METRICS[plain], '', plain
    context = _CONTEXT.fullmatch(text)
    if context and context['link'] in ('in', 'at') and (metric := _METRICS.get(_label(context['body']))):
        return (metric, context['tail'], _label(context['body'])) if _setting(context['tail']) else None
    return None


def _setting(text):
    # Settings locate the comparison. An approximated condition must not become a plain location.
    return (1 < len(text) <= 66 and len(text.split()) <= _CAP
            and re.fullmatch(r"[a-z][a-z' -]+", text) and not (_CASUAL.search(text) or _QUALIFIER.search(text)
                or _EXTRA.search(text) or re.search(r'\b(?:or|versus|and|with|only|no|must|needs?|for|than)\b', text)))


def _feature(raw):
    return _NAMES.get(_label(raw))


def _comparison(text):
    for pattern in _COMPARE:
        match = pattern.fullmatch(text)
        if not match or not (first := _feature(match['first'])):
            continue
        ask = match.groupdict().get('metric')
        data = _tail(ask) if ask else ('', '', '')
        if data is None:
            continue
        metric, setting, _ = data
        right = match['second']
        second = _feature(right)
        if not second and (context := _CONTEXT.fullmatch(right)):
            second = _feature(context['body'])
            part = _tail(context['tail'])
            if part and not metric:
                metric, setting, _ = part
            elif not part and context['link'] in ('in', 'at') and not setting and _setting(context['tail']):
                setting = context['tail']
            else:
                continue
        if second and first != second:
            return Query('comparison', (first, second), metric, setting)
    return None


def _intervention(text):
    if feature := _feature(text):
        return (feature,), 1
    if match := _ACTION_PREFIX.match(text):
        if feature := _feature(text[match.end():]):
            return (feature,), -1 if match[1] in ('removing', 'dropping') else 1
    if match := _CHANGE.fullmatch(text):
        if feature := _feature(match[2]):
            return (feature,), -1 if match[1].startswith(('remov', 'drop', 'tak', 'took', 'stop')) else 1
    if match := _SWAP.fullmatch(text):
        before, after = _feature(match[1]), _feature(match[2])
        if before and after and before != after:
            return (before, after), 1
    return None


def read(text):
    # The established metric phrase is one concept, not an extra requirement to discard.
    if not _allowed(text) or _EXTRA.search(re.sub(r'\breliability without power\b', 'outage resilience', text, flags=re.I)):
        return None
    text = re.sub(r'^please ', '', _normal(text).strip('?.! '), count=1)
    if query := _comparison(text):
        return query
    for kind, patterns in (('effect', _IMPACT), ('hypothesis', _HYPOTHESIS)):
        for pattern in patterns:
            if not (match := pattern.fullmatch(text)):
                continue
            action = _intervention(match['action'])
            raw = match.groupdict().get('tail') or match.groupdict().get('metric')
            data = _tail(raw) if raw else ('', '', '')
            if not action or data is None:
                continue
            metric, setting, alias = data
            verb = match.groupdict().get('verb')
            expected = _DIRECTIONS.get(verb, 0)
            if verb in ('improve', 'ease', 'help', 'help with'):
                if metric in _FAVOUR_LOWER:
                    expected = -1
            elif alias in _INVERSE:
                expected *= -1
            return Query(kind, action[0], metric, setting, action[1], expected)
    match = _WHY.fullmatch(text) or _OBSERVATION.fullmatch(text)
    if match and not (_CASUAL.search(match[1]) or _QUALIFIER.search(match[1])):
        return Query('explanation', observed=match[1])
    return None


def _terms(text):
    return tuple(stem for word in understand.content(text)
                 if (stem := understand.stem(word)) not in topic_cards.GENERIC
                 and word not in _EXPLANATION_STOP)


@lru_cache(maxsize=1)
def _causes():
    index = {}
    facts = list(causal_cards.relations())
    for card in topic_cards.topics():
        for sentence in card.facts:
            marker = _TRIGGER.search(sentence)
            if marker and card.rx.match(sentence):
                facts.append((card.id, sentence, sentence[:marker.end() - len(' when')], ()))
    for card, sentence, effect, _ in facts:
        if not evidence_allowed(sentence):
            continue
        words = _terms(effect)
        if len(words) >= 2:
            for word in set(words):
                index.setdefault(word, []).append((card, sentence, effect, words))
    return index


def _explain(observed):
    requested = _terms(observed)
    if len(requested) < 2 or len(requested) > _CAP:
        return None
    index = _causes()
    shortlist = min((index.get(word, ()) for word in set(requested)), key=len)
    clues = set(requested)
    numbers = set(topic_cards.NUMBER.findall(observed))
    asked_senses = {(read.family, read.sense) for read in word_senses.readings(observed)}
    candidates = {}
    for card, sentence, effect, words in shortlist:
        if (tuple(word for word in words if word in clues) != requested
                or len(requested) / len(words) < .70
                or bool(_NEGATION.search(effect)) != bool(_NEGATION.search(observed))
                or numbers != set(topic_cards.NUMBER.findall(effect))):
            continue
        if asked_senses:
            senses = {(found.family, found.sense) for found in word_senses.readings(sentence)}
            if any(family == other and sense != value
                   for family, sense in asked_senses for other, value in senses):
                continue
        candidates[card, sentence] = len(requested) / len(words)
    if len({card for card, _ in candidates}) != 1:
        return None
    (card, sentence), _ = max(candidates.items(), key=lambda item: item[1])
    return sentence, [dict(card=card, role='cause and observed effect', text=sentence)]


def _axis(metric):
    return _DISPLAY_AXES.get(metric, metric)


def _change_words(metric, direction):
    if metric in _CHANGE_WORDS:
        return _CHANGE_WORDS[metric][direction > 0]
    verb = 'reduce' if direction < 0 else 'increase'
    return f'{verb} {_axis(metric)}'


def _effects(name):
    return {effect.dimension: effect for effect in _FEATURES[name].effects}


def _proof(feature, effect):
    return dict(feature=feature, dimension=effect.dimension, direction=effect.direction, text=effect.explanation)


def _compare(query):
    first, second = query.features
    left, right = _effects(first), _effects(second)
    axes = [query.metric] if query.metric else [axis for axis in left if axis in right]
    if not axes:
        return None
    if axes[0] not in left or axes[0] not in right:
        metric = axes[0]
        known, missing, effect = ((first, second, left[metric]) if metric in left
                                  else (second, first, right.get(metric)))
        if effect is None:
            return None
        return (f'{known.capitalize()} could {_change_words(metric, effect.direction)}. {effect.explanation} '
                f'I don’t have enough information about {missing} to compare the two on {_axis(metric)}.',
                [_proof(known, effect)])
    where = f' in {query.setting}' if query.setting else ''
    parts, proof = [], []
    for metric in axes[:2]:
        a, b = left[metric], right[metric]
        head = f'For {_axis(metric)}{where}, '
        if a.direction == b.direction:
            lead = f'{head}the two approaches work in different ways.'
        else:
            favourable = -1 if metric in _FAVOUR_LOWER else 1
            winner = first if a.direction == favourable else second
            lead = f'{head}{winner} can have the advantage.'
        parts.append(f'{lead} {a.explanation} {b.explanation}')
        proof.extend((_proof(first, a), _proof(second, b)))
    return ' '.join(parts), proof


def _project(query):
    name = query.features[-1]
    right = _effects(name)
    metrics = [query.metric] if query.metric else list(right)
    place = f' in {query.setting}' if query.setting else ''
    if len(query.features) == 2:
        left = _effects(query.features[0])
        metrics = [metric for metric in metrics if metric in left and metric in right]
        if not metrics:
            return None
        parts, proof = [], []
        for metric in metrics[:2]:
            a, b = left[metric], right[metric]
            if a.direction == b.direction:
                lead = f'The change in {_axis(metric)}{place} depends on which mechanism matters here.'
            else:
                lead = f'The switch could {_change_words(metric, b.direction)}{place}.'
            parts.append(f'{lead} {a.explanation} {b.explanation}')
            proof.extend((_proof(query.features[0], a), _proof(name, b)))
        return ' '.join(parts), proof
    if not metrics or any(metric not in right for metric in metrics):
        return None
    parts, proof = [], []
    for metric in metrics[:2]:
        effect = right[metric]
        if query.sign < 0:
            lead = f'Removing {name} would take away one factor that can {_change_words(metric, effect.direction)}{place}.'
        else:
            lead = f'{name.capitalize()} could {_change_words(metric, effect.direction)}{place}.'
        if query.expected and query.expected != query.sign * effect.direction:
            lead = f'The mechanism I have points the other way. {lead}'
        parts.append(f'{lead} {effect.explanation}')
        proof.append(_proof(name, effect))
    return ' '.join(parts), proof


def _answer(query):
    outcome = (_explain(query.observed) if query.kind == 'explanation'
               else _compare(query) if query.kind == 'comparison' else _project(query))
    if not outcome:
        return None
    response, proof = outcome
    missing = set(query.features) - {item.get('feature') for item in proof}
    # A one-sided comparison states the missing option explicitly in the answer.
    if missing and not (query.kind == 'comparison' and len(missing) == 1 and query.metric):
        return None
    if query.metric and {item['dimension'] for item in proof} != {query.metric}:
        return None
    kind = 'partial' if missing else query.kind
    return dict(route=f'chat/open-reasoning-{kind}', response=response,
                open_reasoning=dict(kind=query.kind, features=list(query.features), dimension=query.metric,
                                    setting=query.setting, change=query.sign, observed=query.observed, evidence=proof,
                                    missing=sorted(missing)),
                details='Composed from local mechanisms matched to the requested relation. Qualitative, conditional inference.')


def _followup(messages):
    if len(messages) < 3 or [m['role'] for m in messages[-3:]] != ['user', 'assistant', 'user']:
        return None
    current = messages[-1]['content']
    if not _allowed(current) or not (match := _FOLLOWUP.fullmatch(_normal(current).strip('?.! '))):
        return None
    prior = read(messages[-3]['content'])
    data = _tail(match[1])
    if not prior or prior.kind != 'comparison' or not data or data[1] or data[0] == prior.metric:
        return None
    previous = _answer(prior)
    if previous and previous['response'] == messages[-2]['content']:
        return replace(prior, metric=data[0])
    return None


def reply(messages, draft):
    """Offer the checked composition in ordinary chat when older routes lack a protected result."""
    route = str(draft.get('route', ''))
    protected_route = route.startswith(_PROTECTED) and route != 'chat/memory-talk-noted'
    if (os.environ.get('CAEL_TOPIC_CARDS', '1') == '0'
            or protected_route or draft.get('exact') or draft.get('verification')
            or draft.get('sources') or confidence.label(draft) == 'verified'
            or any(_EARLIER_LIMIT.search(m['content'].strip()) for m in messages[:-1] if m['role'] == 'user')):
        return None
    query = _followup(messages) or read(messages[-1]['content'])
    if query and (answer := _answer(query)):
        return dict(answer, replaced_route=route)
    return None
