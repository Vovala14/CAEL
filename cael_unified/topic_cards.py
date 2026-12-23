"""Topic (knowledge) cards: what CAEL knows about a topic, for questions about how or why things work.

Advice cards (cards.py) are for someone's own situation. A knowledge card holds a few names and facts for one
topic. A question can name the topic or match several clues within a fact. Only explicit overview requests can
use the card's introductory facts when it has no evidence for the requested detail.

cael_unified/topic_cards/*.json: [{"id": "know.umbrellas", "topic": "Umbrellas", "words": ["umbrella", "brolly",
"canopy"], "facts": ["...", "..."]}]
A fixed table read by plain word matching: no learning, no neural model.
"""
import json
import math
import re
from functools import lru_cache
from pathlib import Path

from . import scope, understand, word_senses

DIR = Path(__file__).resolve().parent / 'topic_cards'
GENERIC = {understand.stem(w) for w in '''why how what which when where who whose would could might should does did do can
make made use used work works working way ways thing things different difference change changes help helps need needs
good better best bad more less most least much many often usually tell show shows give gives keep keeps find look
something someone part parts kind kinds type types example compare compared mean means between same first new old
one two three person people somebody anybody anyone away'''.split()}
NUMBER = re.compile(r'\b\d+(?:\.\d+)?\b')
OVERVIEW = re.compile(r"^(?:(?:please )?(?:what (?:is|are)|what's|tell me about|define|explain|describe|"
                      r"give me an overview of)\s+)?(?:(?:a|an|the)\s+)?", re.I)
HOW_WORKS = re.compile(r'^(?:how (?:does|do))\s+(?:(?:a|an|the)\s+)?(.+?)\s+work$', re.I)
_PROCEDURE = re.compile(
    r'^(?:please\s+)?how (?:do|can|could|should) (?:i|we) '
    r'(?:safely |best )?(repair|restore|remove|replace|clean|wash|dry|build|make|install|attach|'
    r'fold|open|close|pack|store|align|adjust|measure|record|photograph|untangle|separate|prevent)\b', re.I)


def missing_procedure(question, body):
    """A descriptive passage needs a usable operation to answer a personal how-to."""
    if not _PROCEDURE.match(question.strip()):
        return False
    from .general_answer import ADVICE_START, ADVICE_MARK
    for sentence in re.split(r'[.!?\n]+\s*', body):
        sentence = sentence.strip(' -*')
        if (ADVICE_START.match(sentence) or ADVICE_MARK.search(sentence) or
                re.search(r'\bby\s+\w+ing\b|^to\s+.+?,\s*\w+|'
                          r'^(?:press|push|pull|fold|squeeze|twist|rotate|slide|lift)\b|'
                          r'\b(?:pressing|pushing|pulling|folding|squeezing|twisting|rotating|sliding|lifting|turning)\b',
                          sentence, re.I)):
            return False
    return True


class Topic:
    __slots__ = ('id', 'topic', 'words', 'rx', 'facts', 'fact_stems', 'name_stems', 'vocab')

    def __init__(self, d):
        self.id = d['id']
        self.topic = d['topic']
        self.words = [w.lower() for w in d['words']]
        alts = sorted({re.escape(w) for w in self.words}, key=len, reverse=True)
        self.rx = re.compile(r"(?i)\b(?:" + '|'.join(alts) + r")(?:s|es)?\b")
        self.facts = list(d['facts'])
        self.fact_stems = [_fact_terms(f) for f in self.facts]
        self.name_stems = stems(' '.join(self.words) + ' ' + self.topic) - GENERIC
        self.vocab = (set().union(*self.fact_stems) if self.facts else set()) | stems(d.get('terms', ''))
        self.vocab -= GENERIC


def stems(text):
    return {understand.stem(w) for w in understand.content(text)}


def _fact_terms(text):
    return (stems(text) - GENERIC) | set(NUMBER.findall(text))


@lru_cache(maxsize=1)
def _terms():
    """Each topic's everyday vocabulary (topic_cards/terms_*.json: {id: "word word ..."}): the words people use when
    talking about it, so a question is recognised even when it names none of the facts' words."""
    out = {}
    if DIR.is_dir():
        for path in sorted(DIR.glob('terms_*.json')):
            out.update(json.loads(path.read_text(encoding='utf-8')))
    return out


@lru_cache(maxsize=1)
def topics():
    out, seen = [], set()
    terms = _terms()
    if DIR.is_dir():
        for path in sorted(p for p in DIR.glob('*.json') if not p.name.startswith('terms_')):
            for d in json.loads(path.read_text(encoding='utf-8')):
                d = dict(d, terms=terms.get(d['id'], ''))
                if d['id'] in seen:
                    raise ValueError(f'duplicate knowledge id {d["id"]} in {path.name}')
                seen.add(d['id'])
                out.append(Topic(d))
    return out


@lru_cache(maxsize=1)
def _by_id():
    return {topic.id: topic for topic in topics()}


def by_id(topic_id):
    return _by_id().get(topic_id)


@lru_cache(maxsize=1)
def _idf():
    ts = topics()
    df = {}
    for t in ts:
        for w in set().union(*t.fact_stems) | stems(' '.join(t.words)):
            df[w] = df.get(w, 0) + 1
    n = max(len(ts), 1)
    return {w: math.log((n + 1) / (k + 0.5)) for w, k in df.items()}, n


FIND_MIN = 4.0      # summed rarity of the question's words found in a card (its name counts double)
FIND_RARE = 2.5     # at least one shared word this rare
FIND_MARGIN = 3.0   # ahead of the next card by this much, unless the topic's own name was used


# For a causal question, clues in the predicate cannot stand in for its subject.
_SUBJECT = re.compile(r"^(?:what (?:makes?|causes?)|why (?:does|do|did|would|might|can)) (?:an? |the |some )?([\w -]+?) "
                      r"(?:to |feels? |seems? |becomes? |looks? |sounds? |ages? |lasts? |stays? |behaves? )", re.I)


def _match(question):
    q = stems(question) - GENERIC
    if not q:
        return None
    idf, n = _idf()
    scored = []
    sense_enabled = word_senses.enabled()
    evidence = word_senses.readings(question)
    vocabulary = {question: q}
    numbers = set(NUMBER.findall(question))
    subject = _SUBJECT.match(question.strip())
    subject_terms = stems(subject[1]) - GENERIC if subject else set()
    if not subject_terms:                              # any causal verb, not only a fixed list ("make", "turn", "ice")
        from .goal_frame import subject as causal_subject
        subject_terms = stems(' '.join(causal_subject(question.strip())[-1:])) - GENERIC   # its head: "cut apples" -> apples
    scopes = {}
    for t in topics():
        name = t.name_stems
        visible = question
        if evidence and q & (t.vocab | name) & word_senses.AMBIGUOUS_STEMS:
            expected = word_senses.TOPIC_SENSES.get(t.id, {})
            visible = word_senses.mask_incompatible(question, evidence, expected, suppress_unassigned=True)
        if visible not in vocabulary:
            vocabulary[visible] = stems(visible) - GENERIC
        query = vocabulary[visible]
        shared = query & (t.vocab | name)
        if not shared:
            continue
        if subject_terms and not subject_terms.intersection(t.name_stems | t.vocab):
            continue
        mentions = list(t.rx.finditer(visible))
        names = set()
        if mentions:
            if visible not in scopes:
                scopes[visible] = scope.read(visible)
            for match in mentions:
                if scope.asserted(scopes[visible], match.start(), question=True):
                    names.update(stems(match[0]) - GENERIC)
            if not names:
                continue
        else:
            # the topic isn't named: one fact must share three of the question's words. Two let one word in another
            # sense through ("silver rings ... white" -> archery's rings; "freezing tofu ... thawing" -> maple sap):
            # batch 5 of the owner's chat set, 17 of 17 unnamed picks off topic (8 December 2026)
            clues = query | numbers
            # (a number, or the subject of a causal question, counts as a strong clue: "a treble 19" is darts, "what
            # causes a canopy to behave differently in gusts" is umbrellas)
            # (only a one-word subject: "sunsets turn deep red while noon skies" is a whole clause, not a subject)
            strong = numbers | (subject_terms if len(subject_terms) == 1 else set())
            if not any(len(fact & clues) >= (2 if fact & strong else 3) and fact & query for fact in t.fact_stems):
                continue
        s = sum(idf.get(w, math.log(n + 1)) * (2 if w in name else 1) for w in shared)
        if sense_enabled and word_senses.context_is_required(shared) and not names:
            continue
        if names:
            s += 3.0
        if max(idf.get(w, math.log(n + 1)) for w in shared) < FIND_RARE and not names:
            continue
        scored.append((s, names, t, visible))
    if not scored:
        return None
    scored.sort(key=lambda x: (bool(x[1]), x[0]), reverse=True)
    s, names, t, visible = scored[0]
    if s < FIND_MIN:
        return None
    if len(scored) > 1 and s - scored[1][0] < FIND_MARGIN and not names:
        return None                                    # two topics fit about equally: not sure which one is meant
    other_topics = tuple(other - names for _, other, _, _ in scored[1:] if other - names)
    return t, names, visible, other_topics


def find(question):
    """Find a named topic or one supported by multiple clues in the same fact."""
    match = _match(question)
    return match[0] if match else None


def relevant(topic, question, k=3, *, minimum_clues=1, other_topics=()):
    """The facts closest to what was asked: shared rare words beyond the topic's own name. When none share anything,
    the first two facts give an overview."""
    idf, n = _idf()
    name = stems(topic.topic)                          # only the title: 'treble' still counts in a darts question
    clues = _fact_terms(question)
    q = clues - name
    scored = []
    for i, fs in enumerate(topic.fact_stems):
        if len(clues & fs) < minimum_clues or any(not (fs & other) for other in other_topics):
            continue
        s = sum(idf.get(w, math.log(n + 1)) for w in q & fs)
        scored.append((s, -i, topic.facts[i]))
    scored.sort(reverse=True)
    top = [f for s, _, f in scored if s > 0][:k]
    if not top:
        return topic.facts[:2], False
    # keep the second and third only when they are nearly as relevant as the first
    first = scored[0][0]
    keep = [f for s, _, f in scored[:k] if s > 0 and s >= 0.5 * first]
    return keep, True


def answer(question, *, context=''):
    """Answer a supported question. Context may supply the topic of a genuine follow-up."""
    match = _match(question)
    if match:
        t, names, visible, other_topics = match
        facts, specific = relevant(t, visible, minimum_clues=1 if names else 2, other_topics=other_topics)
    else:
        t = find(context) if context else None
        if t is None:
            return None, None
        facts, specific = relevant(t, question)
    if specific:
        text = ' '.join(facts)
    elif match and _asks_for_overview(t, question):
        text = f"Here's what I know about {t.topic.lower()}: " + ' '.join(facts)
    else:
        return None, None
    return (None, None) if missing_procedure(question, text) else (text, t.id)


def _asks_for_overview(topic, question):
    question = question.strip('?.! ')
    works = HOW_WORKS.fullmatch(question)
    subject = works[1] if works else OVERVIEW.sub('', question, count=1)
    return bool(topic.rx.fullmatch(subject))
