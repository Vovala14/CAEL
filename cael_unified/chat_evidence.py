"""Ground ordinary catch-all questions in explicit local evidence relations."""
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import sqlite3
from time import monotonic

from . import confidence, observation_chat, shared_fallback, topic_pack, understand
from .discussion import _allowed
from .evidence_relations import relations
from .quantity_graph import singular
from .topic_pack_rules import PACK_DIR, evidence_allowed, key, restricted
from .word_senses import readings

INDEX = PACK_DIR.parent / 'cael-chat-evidence-v1'
_SHARDS = ('simplewiki', 'wikibooks', 'enwiki')
_TOKEN = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?", re.UNICODE)
_RELATIVE = re.compile(r"\b(?:me|my|myself|i|our|ours|yours?|he|she|it|its|them|they|these|those|his|her|this|that)\b", re.I)
_LIMIT = re.compile(r"\b(?:unless|except|instead|ought|should|would|what if|without|only|the best|the worst|"
                    r"exactly|at most|at least|do not|please don't|personal|legally|legal|invest|medical)\b", re.I)
_SCOPE = re.compile(r"\b(?:if|when|while|before|after|during|although|despite|under|until|"
                    r"more than|less than|rather than|compared to)\b", re.I)
_NUMBERS = re.compile(r'\b\d+(?:[.,]\d+)?\b')
_NEGATION = re.compile(r"\b(?:no|not|never|cannot|lack(?:s|ing)?|without)\b|n['’]t\b", re.I)
_UNSTABLE = re.compile(r'\b(?:latest|current|today|tomorrow|present-day|nowadays|modern day|recent|upcoming|'
                       r'cheapest|retail price|best buy|safest|right now)\b', re.I)
_QUESTION_ROLE = (
    ('contrast', re.compile(r"(?:what (?:is the|are the) differences? between|what's the difference between) "
                            r"(?P<left>.+?) and (?P<right>.+)", re.I)),
    ('contrast', re.compile(r"how (?:does|do) (?P<left>.+?) differ (?:from|to) (?P<right>.+)", re.I)),
    ('use', re.compile(r"(?:what (?:is|are) (?P<left>.+?) (?:used for|useful for)|"
                       r"what (?:can|could) (?P<alt>.+?) be used for)", re.I)),
    ('example', re.compile(r"(?:give (?:me )?(?:one |an )?example of|what (?:is|would be) (?:one|an) example of|"
                           r"can you give (?:me )?(?:one |an )?example of) (?P<left>.+)", re.I)),
    ('reason', re.compile(r"(?:explain why|how come|why (?:do|does|did|is|are|was|were|can)) (?P<left>.+)", re.I)),
    ('reason', re.compile(r"(?:what (?:may |can )?(?:causes?|explains?|triggers?)|what leads to) (?P<left>.+)", re.I)),
    ('method', re.compile(r"(?:explain how|how (?:do|does|did|can|is|are)) (?P<left>.+)", re.I)),
)
_ARTICLE = re.compile(r'^(?:some |the |a |an )+', re.I)
_CONJ = re.compile(r'\b(?:and|or|versus|than|over|but)\b', re.I)
_PRONOUN_AT_START = re.compile(r'^(?:this|that|these|those|its|their|our|your)\b', re.I)
_FIRST_PERSON = re.compile(r"\b(?:i|we|my|mine|our|ours|me|myself|your|yours|us)\b", re.I)
_FACET = re.compile(r'(?P<term>.+?) (?:in terms of|with respect to|in how they) (?P<facet>.+)$', re.I)
_GENERIC = set(understand.STOP) | set(
    'explain causes explainers really tend actually often typically sometimes occurs happening thing things really '
    'does are were being appertaining usually capable become getting appear appears look looks seem seems '
    'happen occurs basic basics'.split())
_GENERATED = ('chat/request-', 'chat/open-reasoning-', 'chat/discussion-', 'chat/fact-composer', 'chat/scenario-effects',
              'chat/general-compose-', 'chat/compose-', 'chat/social-', 'chat/decision-method', 'chat/observation-method',
              'chat/card-cause', 'chat/card-example', 'chat/card-comparison', 'chat/memory-')
_DEFLECTED = (
    'chat/guard-', 'chat/talk-', 'chat/general-', 'chat/core-open', 'chat/core-fallback', 'chat/core-knowledge',
    'chat/topic-card', 'chat/team-last-resort', 'chat/local-', 'chat/conversation-card-', 'chat/plus-follow-up',
    'chat/web-', 'chat/followup-', 'chat/concept', 'chat/about-how', 'chat/reader', 'chat/evidence-missing',
    'chat/advice', 'chat/scenario-clarify', 'chat/topic-pack', 'chat/cause-uncertain', 'chat/fallback-',
)
_WRONG_ROUTES = ('chat/topic-card', 'chat/advice-', 'chat/open-retrieval', 'chat/general-answer-')
_ACCEPTS = {'reason': ('reason', 'condition', 'method'), 'method': ('method', 'reason', 'condition'),
            'use': ('use',), 'example': ('example',), 'contrast': ('contrast',)}
_PREFERRED = {'reason': {'reason': 25, 'method': 15, 'condition': 1},
              'method': {'method': 25, 'reason': 20, 'condition': 1}}
_SOURCE_SQL = topic_pack._SELECT + ' WHERE c.id=?'
_SCHEMA_VERSION = 1
_DEFINE = re.compile(r'\b(?:is|are|refers? to|consists? of)\b', re.I)
_EXAMPLE_LINE = re.compile(r'^(?:for example,|examples (?:include|are)|one example (?:is|of)|'
                           r'an example (?:is|of))(?=\s|$)', re.I)
_USAGE = re.compile(r'\b(?:used (?:for|to|in)|designed to|serves? (?:as|to)|(?:can|helps? to) '
                    r'(?:measure|separate|cut|hold|locate|detect|support|collect|record|stop|reduce|guide|transmit))\b', re.I)
_MECH = re.compile(r'\b(?:formed?|generated?|produced?|created?|caused?)\b[^.?!]{0,70}\b'
                   r'(?:when|as|by|through|due to|from)\b', re.I)
_CHEM = re.compile(r'\b(?:melts?|condenses?|solidifies?|freezes?|evaporates?|reacts?|'
                   r'expands?|contracts?|scatters?|absorbs?|reflects?|diffuses?)\b', re.I)
_PROCESS = re.compile(r'\b(?:form(?:s|ed|ation)?|develop(?:s|ment|ed)?|made|occur(?:s|red)?|work(?:s|ing)?)\b', re.I)
_UNKNOWN = re.compile(r'\b(?:disambiguation|may refer to|is a name for several)\b', re.I)
_BROKEN_TEXT = re.compile(r'\(\s*[,;:.]*\s*\)|'
                          r'\b(?:with|without|of|having) (?:a|an|the) [a-z]+ly used (?:to|for|in)\b|'
                          r'\b(?:where|when) (?:can|could|may|should) [a-z]+\b', re.I)
_CONTEXT_WORDS = {understand.stem(word) for word in
                  'area body class device form instrument kind measure name object part process refer similar simple '
                  'system term thing tool type use used common known general different feature version technique'.split()}


@dataclass(frozen=True)
class Request:
    kind: str
    left: str
    right: str = ''
    facet: str = ''


@dataclass(frozen=True)
class Match:
    kind: str
    title: str
    target: str
    support: str
    sentence: str
    shard: str
    card: int
    score: int


@dataclass(frozen=True)
class Passage:
    title: str
    sentences: tuple[str, ...]
    source: dict


def _words(text):
    return tuple(word.casefold().replace('’', "'") for word in _TOKEN.findall(text)
                 if len(word) > 1 and word.casefold() not in _GENERIC)


def _norm(text):
    return tuple(understand.stem(word) for word in _words(text))


def _phrase(text):
    return _ARTICLE.sub('', ' '.join(text.split()), count=1).strip()


def read(text):
    if (not isinstance(text, str) or '\n' in text or not _allowed(text)
            or _UNSTABLE.search(text) or _LIMIT.search(text) or text.count('?') > 1):
        return None
    surface = re.sub(r'^please ', '', ' '.join(text.replace('’', "'").strip(' ?.').split()), count=1, flags=re.I)
    for kind, pattern in _QUESTION_ROLE:
        if not (found := pattern.fullmatch(surface)):
            continue
        right = found.groupdict().get('right') or ''
        left = _phrase(found['left'] or found.groupdict().get('alt') or '')
        facet = ''
        if right and (scope := _FACET.fullmatch(right)):
            right, facet = scope['term'], scope['facet']
        right = _phrase(right)
        phrases = (left, right, facet) if facet else (left, right) if right else (left,)
        if any(not 1 <= len(_words(part)) <= 9 or _PRONOUN_AT_START.search(part) or _FIRST_PERSON.search(part)
               or _CONJ.search(part) or not re.fullmatch(r"[\w' -]+", part) or restricted(part) for part in phrases):
            return None
        if len(_words(left)) < 2 and (kind == 'method' or left.casefold() in topic_pack.POLYSEME):
            return None
        if right and (not set(_norm(left)) - set(_norm(right)) or not set(_norm(right)) - set(_norm(left))):
            return None
        return Request(kind, left, right, facet)
    return None


def _compatible(asked, role, *, strict=True):
    wanted, found = _norm(asked), _norm(role)
    if not wanted or not set(wanted) <= set(found):
        return False
    if bool(_NEGATION.search(asked)) != bool(_NEGATION.search(role)):
        return False
    numbers = set(_NUMBERS.findall(asked))
    if numbers and numbers != set(_NUMBERS.findall(role)):
        return False
    if not {term.casefold() for term in _SCOPE.findall(asked)} <= {term.casefold() for term in _SCOPE.findall(role)}:
        return False
    if strict:
        present = iter(found)
        if not all(word in present for word in wanted):
            return False
    first = {(reading.family, reading.sense) for reading in readings(asked)}
    second = {(reading.family, reading.sense) for reading in readings(role)}
    return not any(family == other and meaning != value
                   for family, meaning in first for other, value in second)


def _check(request, kind, target, support, sentence):
    if kind not in _ACCEPTS[request.kind] or _BROKEN_TEXT.search(sentence):
        return False
    if kind == 'reason' and re.match(r'^(?:of|to|and|but|that|which)\b', target, re.I):
        # A prepositional phrase from the noun use of "cause" cannot
        # serve as the outcome of the forward verb rule.
        return False
    if request.kind == 'contrast':
        def names_subject(phrase, clause):
            words, mentioned = _norm(phrase), _norm(clause)
            # "He worked as a baritone, but later became a tenor" is about
            # someone's career. It does not explain the two voice types.
            return (_compatible(phrase, clause)
                    and any(mentioned[start:start + len(words)] == words for start in (0, 1)))

        covers = ((names_subject(request.left, target) and names_subject(request.right, support))
                  or (names_subject(request.right, target) and names_subject(request.left, support)))
        # Each side must introduce its own option, rather than repeating both labels in one clause.
        if not covers or (_compatible(request.left, target) and _compatible(request.right, target)
                          and _compatible(request.left, support) and _compatible(request.right, support)):
            return False
        return not request.facet or _compatible(request.facet, sentence, strict=False)
    # Words split between two different clauses can look like a match in FTS.
    # A mention of tornadoes in one clause cannot stand in for gustnadoes forming in the next.
    return any(_compatible(request.left, clause) for clause in re.split(r'[,;]\s*', target))


def _fts(field, text):
    return field + ' : (' + ' AND '.join('"' + word + '"' for word in dict.fromkeys(_words(text))) + ')'


def _expressions(request):
    first = _fts('target', request.left)
    if not request.right:
        return (first,)
    return (first + ' AND ' + _fts('support', request.right),
            _fts('target', request.right) + ' AND ' + _fts('support', request.left))


def _read_db(path):
    return sqlite3.connect(path.resolve().as_uri() + '?mode=ro&immutable=1', uri=True, timeout=.15)


@lru_cache(maxsize=1)
def _parser_sha():
    path = Path(__file__).with_name('evidence_relations.py')
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def _matches(path, source, request):
    with closing(_read_db(path)) as db:
        meta = {name: json.loads(value) for name, value in db.execute('SELECT name,value FROM meta')}
        stat = source.stat()
        if (meta.get('schema') != _SCHEMA_VERSION or meta.get('state') != 'complete'
                or meta.get('parser_sha256') != _parser_sha()
                or meta.get('shard') != path.stem or meta['source']['bytes'] != stat.st_size
                or meta['source']['mtime_ns'] != stat.st_mtime_ns):
            return []
        expires = monotonic() + .12
        db.set_progress_handler(lambda: int(monotonic() > expires), 1000)
        accepted = _ACCEPTS[request.kind]
        slots = ','.join('?' for _ in accepted)
        candidates = []
        for expression in _expressions(request):
            for title, left, right, kind, sentence, shard, card in db.execute(
                    f'SELECT title,target,support,kind,sentence,shard,card FROM evidence WHERE evidence MATCH ? '
                    f'AND kind IN ({slots}) ORDER BY rank LIMIT 24', (expression, *accepted)):
                if shard != path.stem or not _check(request, kind, left, right, sentence):
                    continue
                words = set(_norm(request.left)) | set(_norm(request.right))
                title_words = set(_norm(title))
                # A bare use question must name the reference's topic. For example,
                # the use of a fluid flywheel must not become the use of any flywheel.
                if (request.kind in ('use', 'example') and len(words) == 1 and title_words != words):
                    continue
                extra = set(_norm(left)) | (set(_norm(right)) if request.right else set())
                weight = _PREFERRED.get(request.kind, {}).get(kind, 20)
                score = weight + 2 * len(title_words & words) - min(16, len(extra - words))
                candidates.append(Match(kind, title, left, right, sentence, shard, card, score))
        return candidates


def _original(path, match):
    with closing(_read_db(path)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute(_SOURCE_SQL, (match.card,)).fetchone()
    if not row or row['title'] != match.title or match.sentence not in row['evidence'].splitlines():
        return None
    if not any((r.kind, r.target, r.support) == (match.kind, match.target, match.support)
               for r in relations(match.sentence)):
        return None
    return topic_pack._source(row, json.loads(row['info']))


def _display(match, source):
    quote = match.sentence
    if match.kind == 'condition':
        quote = f'The source describes the conditions under which this happens. {quote}'
    return dict(route='chat/relation-evidence', response=f"{quote}\n\nSource: [{source['title']}]({source['url']})",
                sources=[source], relation_evidence=dict(kind=match.kind, left=match.target, right=match.support,
                                                        sentence=match.sentence, shard=match.shard, card=match.card),
                details='Matched the requested relation to an exact, attributable sentence in the installed references.')


def _passages(subject):
    parts = subject.split()
    title_keys = dict.fromkeys((key(subject), key(' '.join((*parts[:-1], singular(parts[-1].lower()))))))
    for topic_name in _SHARDS:
        paths = tuple(path for path in topic_pack._shards() if path.stem == topic_name)
        for path in paths:
            candidates = []
            for title in title_keys:
                query = topic_pack.Query('definition', title, topic_pack.terms(title))
                try:
                    matches = topic_pack._fetch(path, query, exact_only=True)
                except (OSError, sqlite3.DatabaseError, ValueError):
                    continue
                for row, exact in matches:
                    try:
                        if exact and not _UNKNOWN.search(row['evidence']) and topic_pack._match(query, row, True):
                            if passage := _passage(row):
                                candidates.append(passage)
                    except (ValueError, TypeError, KeyError):
                        continue
                if candidates:
                    break
            if len({item.title.casefold() for item in candidates}) == 1:
                yield candidates[0]


def _passage(row):
    sentences = tuple(line.strip() for line in row['evidence'].splitlines()
                      if evidence_allowed(line.strip()) and '?' not in line and not _BROKEN_TEXT.search(line))
    source = topic_pack._source(row, json.loads(row['info']))
    if sentences and source:
        return Passage(row['title'], sentences, source)


def _definition(passage):
    title = set(_norm(passage.title))
    for line in passage.sentences[:2]:
        verb = _DEFINE.search(line)
        if verb and title & set(_norm(line[:verb.start()])) and len(_words(line[verb.end():])) >= 3:
            return line
    return None


def _as_source(passage, text):
    return dict(route='chat/relation-evidence', response=f"{text}\n\nSource: [{passage.title}]({passage.source['url']})",
                sources=[passage.source], relation_evidence=dict(kind='exact topic', sentence=text),
                details='Selected matching statements inside an exact reference topic.')


def _definition_context(line):
    verb = _DEFINE.search(line)
    body = line[verb.end():] if verb else line
    return set(_norm(body)) - _CONTEXT_WORDS


def _near_topics(subject, other):
    wanted = set(_norm(subject))
    if len(wanted) != 1:
        # Search nearby titles to resolve one ambiguous word. Substituting a
        # nearby title for a more specific phrase can replace a class with an example.
        return
    anchor = sorted(set(_words(' '.join(other.sentences[:2]))) - _CONTEXT_WORDS, key=lambda word: (-len(word), word))[:10]
    quoted = ' OR '.join('"' + word + '"' for word in anchor)
    first = _fts('title', subject)
    for path in topic_pack._shards():
        if path.stem not in _SHARDS:
            continue
        try:
            with closing(_read_db(path)) as db:
                db.row_factory = sqlite3.Row
                until = monotonic() + .07
                db.set_progress_handler(lambda: int(monotonic() > until), 1000)
                select = (topic_pack._SELECT + ' JOIN card_titles ON c.id=card_titles.rowid '
                          'WHERE card_titles MATCH ? ORDER BY rank LIMIT 32')
                expressions = (first + f' AND title: ({quoted})', first) if quoted else (first,)
                found = set()
                for expression in expressions:
                    for row in db.execute(select, (expression,)):
                        topic = set(_norm(row['title']))
                        if (row['topic_key'] in found or not wanted <= topic or len(topic - wanted) > 4
                                or _UNKNOWN.search(row['evidence'])):
                            continue
                        found.add(row['topic_key'])
                        if passage := _passage(row):
                            definition = _definition(passage)
                            if not definition:
                                continue
                            # An article about a particular named structure is not
                            # a substitute for an unqualified request about its type.
                            title_stem = re.sub(r'\s*\(.*\)$', '', passage.title)
                            if (topic - wanted and re.match(r'^The\b', definition)
                                    and any(part[:1].isupper() for part in title_stem.split()[1:])):
                                continue
                            yield passage
        except (OSError, sqlite3.DatabaseError, ValueError, TypeError, KeyError):
            continue


def _best_pair(pairs, facet):
    ranked = []
    for a, b in pairs:
        first, second = _definition(a), _definition(b)
        if a.title.casefold() == b.title.casefold() or not first or not second or first == second:
            continue
        shared = _definition_context(first) & _definition_context(second)
        if not shared or not (set(_norm(first)) - set(_norm(second)) and set(_norm(second)) - set(_norm(first))):
            continue
        if facet and not all(_compatible(facet, item, strict=False) for item in (first, second)):
            continue
        ranked.append((len(shared), a, b, first, second))
    if ranked:
        return max(ranked, key=lambda item: item[0])[1:]
    return None


def _contrast_from_definitions(request):
    left, right = tuple(_passages(request.left)), tuple(_passages(request.right))
    exact = _best_pair(((a, b) for a in left for b in right), request.facet)
    if not exact:
        exact = _best_pair(((a, b) for a in left for b in _near_topics(request.right, a)), request.facet)
    if not exact:
        exact = _best_pair(((a, b) for b in right for a in _near_topics(request.left, b)), request.facet)
    if not exact:
        return None
    a, b, first, second = exact
    return dict(route='chat/relation-evidence', response=f'{a.title}: {first}\n\n{b.title}: {second}'
                f"\n\nSources: [{a.title}]({a.source['url']}), [{b.title}]({b.source['url']})",
                sources=[a.source, b.source], relation_evidence=dict(kind='two definitions', sentences=[first, second]),
                details='Compared two distinct reference definitions with shared subject matter.')


def _exact_topic(request):
    if request.right:
        return _contrast_from_definitions(request)
    if request.kind in ('example', 'use'):
        for passage in _passages(request.left):
            definition = _definition(passage)
            for line in passage.sentences:
                if request.kind == 'example':
                    if definition and _EXAMPLE_LINE.search(line):
                        return _as_source(passage, f'{definition} {line}')
                elif ((use := _USAGE.search(line)) and _compatible(request.left, line[:use.start()], strict=False)
                      and not _FIRST_PERSON.search(line)):
                    return _as_source(passage, line)
        return None
    # For an unqualified formation or how-it-works query, an exact topic may
    # have the process in a multi-clause sentence outside the indexed grammar.
    if _SCOPE.search(request.left) or _NEGATION.search(request.left) or _NUMBERS.search(request.left):
        return None
    cue = _PROCESS.search(request.left)
    if not cue or request.left[cue.end():].strip():
        return None
    subject = request.left[:cue.start()].strip()
    if not subject or not _words(subject):
        return None
    for passage in _passages(subject):
        for sentence in passage.sentences:
            process = _MECH.search(sentence)
            if not process or not _compatible(subject, sentence[:process.start()], strict=False):
                continue
            # "Sedimentary rock is formed from sediment" names a material,
            # but it does not describe a formation mechanism.
            tail = sentence[process.end():]
            if len(_words(tail)) >= 3 or _CHEM.search(tail):
                return _as_source(passage, sentence)
    return None


def find(request):
    index_home = Path(os.environ.get('CAEL_EVIDENCE_INDEX') or INDEX)
    pack = Path(os.environ.get('CAEL_TOPIC_PACK_DIR') or PACK_DIR)
    candidates = []
    for shard in _SHARDS:
        index_path, source = index_home / f'{shard}.sqlite', pack / f'{shard}.sqlite'
        if not index_path.is_file() or not source.is_file():
            continue
        try:
            candidates.extend(_matches(index_path, source, request))
        except (OSError, sqlite3.DatabaseError, KeyError, ValueError, TypeError):
            continue
    for match in sorted(candidates, key=lambda item: item.score, reverse=True):
        try:
            if original := _original(pack / f'{match.shard}.sqlite', match):
                return _display(match, original)
        except (OSError, sqlite3.DatabaseError, ValueError, TypeError, KeyError):
            continue
    return _exact_topic(request)


def _unsupported(request, draft):
    if not draft.get('response') or not str(draft.get('route', '')).startswith(_WRONG_ROUTES):
        return None
    wanted = set(_norm(request.left + ' ' + request.right))
    body = draft['response'].partition('\n\nSource')[0]
    actual = set(_norm(body))
    usable = wanted - {'cause', 'result', 'form', 'work', 'use', 'create', 'differ', 'example'}
    if request.kind == 'contrast':
        if set(_norm(request.left)) <= actual and set(_norm(request.right)) <= actual:
            return None
        text = f'I don’t have a supported distinction between {request.left} and {request.right}.'
    else:
        if len(usable) < 2 or usable & actual:
            return None
        text = f'I don’t have a supported answer for {request.left}.'
    return dict(route='chat/relation-unsure', response=text, details='The earlier draft lacked the requested subject or both comparison options.')


def _generic_drift(messages, draft):
    if (draft.get('route') != 'chat/general-answer-open' or draft.get('sources') or draft.get('verification')
            or sum(message['role'] == 'user' for message in messages) != 1):
        return None
    request = shared_fallback._request(messages[-1]['content'])
    if not request or request.kind not in ('example', 'proposal', 'explanation', 'consequence'):
        return None
    subject = shared_fallback._terms(request.target or request.premise or request.focus)
    body = shared_fallback._evidence_body(draft.get('response', ''), request)
    if len(subject) < 2 or subject & shared_fallback._terms(body):
        return None
    text = {'example': 'I don’t have a concrete example for that situation.',
            'proposal': 'I don’t have a suggestion that fits what you asked.',
            'explanation': 'I don’t have a reliable explanation for that.',
            'consequence': 'I haven’t worked out how that change would play out.'}
    return dict(route='chat/relation-unsure', response=text[request.kind], replaced_route=draft['route'],
                details='The generic fallback draft covered neither the named subject nor its setup.')


def reply(messages, draft):
    route = str(draft.get('route', ''))
    trusted = confidence.label(draft) == 'verified' or draft.get('exact')
    memory_echo = route in ('chat/memory-talk-noted', 'chat/memory-advice')
    if (trusted or (route.startswith(_GENERATED) and not memory_echo)
            or (not route.startswith(_DEFLECTED) and not memory_echo)):
        return None
    if not draft.get('sources') and not draft.get('verification'):
        if observation := observation_chat.reply(messages):
            return dict(observation, replaced_route=route)
    if not (request := read(messages[-1]['content'])):
        return _generic_drift(messages, draft)
    if draft.get('sources') and route != 'chat/topic-pack':
        return None
    # Permit replacement of a definition card only by a source that answers the actual relation.
    if found := find(request):
        return dict(found, replaced_route=route)
    if draft.get('sources'):
        return None
    return _unsupported(request, draft)
