"""Choose a supported observation and its explanation from a named knowledge card."""
import re

from . import topic_cards
from .discussion import _allowed

_REQUEST = re.compile(
    r"(?:(?:(?:can|could|would) you )?(?:give me|tell me|pick|choose|share|show me)|what(?: is|'s)) "
    r"(?:one|an?) (?:(?:surprising|interesting|unexpected|concrete|good) )?"
    r"(?:fact|example|observation) (?:about|of|from) (?P<subject>[\w 'вЂ™-]+?)"
    r"(?:,? (?:and|then) (?:explain|tell me) why(?: (?:it|that|this) (?:happens|works|is true))?)?", re.I)
_TEACH = re.compile(
    r"(?:i(?: am|['вЂ™]m) (?:teaching|learning|explaining)|we(?: are|['вЂ™]re) discussing) "
    r"(?P<subject>[\w 'вЂ™-]+?)[.!?] (?:what|which) example (?:would|could) you "
    r"(?:use|give|choose)(?:,? and why)?", re.I)
_ANOTHER = re.compile(r"(?:(?:give me|show me|what about) )?(?:another|one more)(?: (?:example|fact|one))?", re.I)
_REASON = re.compile(r"\bbecause\b|, so |\b(?:caused|explained) by\b", re.I)


_PREDICATE = re.compile(r"\b(?:is|are|feel[s]?|use[s]?)\b", re.I)
_OPPOSITES = {'warmer': 'colder', 'colder': 'warmer', 'more': 'less', 'fewer': 'more',
              'less': 'more', 'denser': 'less dense'}


def _predicate(text):
    return ' '.join({'uses': 'use', 'feels': 'feel', 'are': 'is'}.get(w, w)
                    for w in text.casefold().split())


def _comparison(text):
    # A separator identifies where the property ends and the two choices begin.
    parts = re.fullmatch(r"(?:which(?: one)?|what) ([\w -]+?)[,:] (.+?) or (.+?)(?:,? and why)?",
                         text.strip(' .!?'), re.I)
    if not parts:
        return None
    trait, *labels = parts.groups()
    options = [re.sub(r'^(?:a|an|the) ', '', v.strip().casefold()) for v in labels]
    if (options[0] == options[1] or any(not re.fullmatch(r'[\w -]{1,60}', v) for v in options)
            or not _PREDICATE.match(trait)):
        return None
    wanted = _predicate(trait)
    answers = []
    for topic in topic_cards.topics():
        for fact in topic.facts:
            if ' than ' not in fact or not _REASON.search(fact):
                continue
            beginning, rest = fact.casefold().split(' than ', 1)
            beginning = re.sub(r'^(?:a|an|the) ', '', beginning)
            for index, name in enumerate(options):
                if not beginning.startswith(name + ' '):
                    continue
                other = re.escape(options[1-index])
                if not re.match(r'(?:a |an |the )?' + other + r'(?= because | at |, so )', rest):
                    continue
                observed = _predicate(beginning[len(name)+1:])
                inverse = ' '.join(_OPPOSITES.get(w, w) for w in wanted.split())
                if observed == wanted or observed == inverse:
                    chosen = labels[index if observed == wanted else 1-index].strip()
                    answers.append((chosen, fact, topic.id))
    if len(answers) == 1:
        choice, fact, tid = answers[0]
        return dict(route='chat/card-comparison', response=f"I'd pick {choice}. {fact}",
                    details=f"Compared the requested property using {tid}.")
    return None


def reply(messages):
    if not messages or messages[-1].get('role') != 'user':
        return None
    last = messages[-1]['content'].strip()
    if last.casefold().startswith(('which', 'what')) and _allowed(last):
        compared = _comparison(last)
        if compared:
            return compared
    index = len(messages) - 1
    used = []
    while _ANOTHER.fullmatch(messages[index]['content'].strip(' .!?')):
        if index < 2 or messages[index-1]['role'] != 'assistant' or messages[index-2]['role'] != 'user':
            return None
        used.append(messages[index-1]['content'])
        index -= 2
    request = messages[index]['content'].strip()
    sentence = request.strip(' .!?')
    match = _REQUEST.fullmatch(sentence) or _TEACH.fullmatch(sentence)
    if not match or not _allowed(request):
        return None
    subject = match['subject'].strip()
    if not 1 <= len(subject.split()) <= 12:
        return None
    topics = [t for t in topic_cards.topics()
              if t.topic.casefold() == subject.casefold() or t.rx.fullmatch(subject)]
    if len(topics) != 1:
        # The named subject can include a condition beyond the card's scope.
        if used:
            return None
        return dict(route='chat/card-example-unsure',
                    response=f"I don't have a supported example for {subject}.")
    topic = topics[0]
    facts = [f for f in topic.facts if _REASON.search(f) and
             not re.match(r"^(?:it|they|this|these|that|the former|the latter)\b", f, re.I)]
    # An overview supplies the principle only when the illustration shares a
    # content term beyond the card name. Preserve source wording and polarity.
    intro = topic.facts[0]
    if topic.rx.search(intro) and len(intro) < 180:
        links = topic.fact_stems[0] - topic.name_stems
        facts = [intro + ' ' + f if f != intro and links & topic_cards._fact_terms(f)
                 else f for f in facts]
    if any(previous not in facts for previous in used):
        return None
    fact = next((f for f in facts if f not in used), None)
    if fact is None:
        return dict(route='chat/card-example-unsure',
                    response=f"I don't have {'another' if used else 'a'} worked example about {subject}.")
    return dict(route='chat/card-example', response=fact,
                details=f"Observation and supporting explanation from {topic.id}.")
