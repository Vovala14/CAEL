"""Match a why-question to the effect side of an explicitly causal local fact."""
from functools import lru_cache
import re

from . import topic_cards
from .discussion import _allowed

_DIRECT = re.compile(r"^(?:please )?(?:explain why|why) (.+?)[?.!]*$", re.I)
_BACK = re.compile(r"(.+?)[.!] (?:why is that|why does that happen|what explains that)[?.!]*$", re.I)
_DIRECTION = re.compile(r"\s+(because(?: of)?|is caused by|are caused by|is due to|are due to)\s+|,\s*(so)\s+", re.I)
_IGNORE = topic_cards.stems('why explain did does do can could would may might really sometimes actually happen happens fact know notice causes caused')
_NEG = re.compile(r"\b(?:not|never|no|cannot|without)\b|n['РІР‚в„ў]t\b", re.I)
_QUALIFIER = re.compile(r"\b(?:when|while|after|before|unless|if|despite|but|instead|except|only)\b", re.I)
_ADVICE = re.compile(r"(?im)(?:^|\n)\s*(?:\d+[.)]|[-*])\s|\b(?:you should|you could try|tips|first step|what tends to help|things that (?:tend to|can) help)\b")
_WEAK = re.compile(r'(?:unsure|last-resort|clarify|not-found)$')


def _terms(text):
    return topic_cards._fact_terms(text) - _IGNORE


@lru_cache(maxsize=1)
def relations():
    rows = []
    for card in topic_cards.topics():
        for fact in card.facts:
            # A new clause after a semicolon can contain a separate claim or advice.
            for clause in fact.split(';'):
                link = _DIRECTION.search(clause)
                if not link:
                    continue
                effect = clause[link.end():] if link[2] else clause[:link.start()]
                if re.match(r"^(?:it|they|this|that|these|those)\b", effect.strip(), re.I):
                    continue
                rows.append((card.id, clause.strip().rstrip('.') + '.', effect, _terms(effect)))
    return rows


def _order(text, keys):
    # Keep argument order: "A follows B" cannot establish that B follows A.
    from . import understand
    return [w for token in understand.content(text) if (w := understand.stem(token)) in keys]


def _evidence(proposition):
    wanted = _terms(proposition)
    if len(wanted) < 2 or _QUALIFIER.search(proposition):
        return None
    candidates = []
    for card, fact, effect, terms in relations():
        shared = wanted & terms
        if (len(shared) < 2 or shared != wanted
                or _order(effect, shared) != _order(proposition, shared)
                or len(shared) / len(terms) < .55
                or bool(_NEG.search(effect)) != bool(_NEG.search(proposition))):
            continue
        # Returning a cause for a changed number or a different named subject is misleading.
        if set(topic_cards.NUMBER.findall(proposition)) - set(topic_cards.NUMBER.findall(effect)):
            continue
        candidates.append((len(shared) / len(wanted | terms), fact, card))
    candidates.sort(reverse=True)
    if not candidates or (len(candidates) > 1 and candidates[0][0] - candidates[1][0] < .12):
        return None
    return candidates[0][1:]


def _wrong_subject(proposition, effect):
    asked = _terms(proposition)
    known = _terms(effect)
    shared = asked & known
    if len(shared) < 2:
        return False
    left = _order(proposition, asked)
    right = _order(effect, known)
    if not left or not right:
        return False
    if asked == known and left != right:
        # In English polar questions the auxiliary can move, but reversing the
        # two argument spans around the same verb changes who did what.
        return left == right[::-1] or (left[0] == right[-1] and left[-1] == right[0])
    return (left[0] not in known and right[0] not in asked
            and len(left) == len(right) and left[1:] == right[1:])


def reply(text, draft):
    text = text.strip()
    if not _allowed(text):
        return None
    request = _BACK.fullmatch(text) or _DIRECT.fullmatch(text)
    if not request or re.search(r'\b(?:should|shouldn.t|recommend|and how|and what|do you think i)\b', text, re.I):
        return None
    proposition = request[1].strip()
    if proposition.casefold() in ('is that', 'is this', 'does it', 'not') or '?' in proposition:
        return None
    body = draft.get('response', '')
    if draft.get('route') == 'chat/topic-card' and not draft.get('sources'):
        for _, fact, effect, _ in relations():
            if fact.rstrip('.') in body and _wrong_subject(proposition, effect):
                return dict(route='chat/cause-uncertain',
                            response="The example I found involves a different subject. I don't have evidence that the same explanation applies here.",
                            details='The retrieved fact changes the subject or reverses participants.')
    advice = _ADVICE.search(body) or draft.get('route', '') in ('chat/advice-schema', 'chat/advice-pattern')
    route = draft.get('route', '')
    knowledge = route in ('chat/local-knowledge', 'chat/core-knowledge', 'chat/topic-card', 'chat/core-open')
    if not advice and not knowledge and not _WEAK.search(route):
        return None
    if draft.get('verification') and not knowledge:
        return None
    evidence = _evidence(proposition)
    if evidence and (knowledge or not draft.get('sources')):
        fact, card = evidence
        if fact.rstrip('.') in body:
            return None
        return dict(route='chat/card-cause', response=fact, details=f'Matched the observed effect to its cause on {card}.')
    if not advice or draft.get('sources') or _DIRECTION.search(body):
        return None
    sequence = re.fullmatch(r"(.+?) after (.+)", proposition, re.I)
    if sequence:
        return dict(route='chat/cause-uncertain',
                    response=f"The timing alone doesn't establish the cause. Does the same thing happen "
                             f"on occasions when that earlier event doesn't occur?",
                    details='The user described a sequence and the evidence does not establish causation.')
    if re.search(r'\b(?:different|differently|difference)\b', proposition, re.I):
        return dict(route='chat/cause-uncertain',
                    response=f'What difference did you notice, and were you comparing them under the same conditions?',
                    details='Asked for the missing comparison before proposing a cause.')
    return dict(route='chat/cause-uncertain',
                response="I don't have enough evidence to explain why. Can you give one instance when it happens and one when it doesn't? That would help narrow down what differs.",
                details='The available draft offered instructions without an explanation.')
