"""Look up attributable topic cards in the locally installed, disk-backed packs."""

from contextlib import closing
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import sqlite3
from time import monotonic
from urllib.parse import quote, urlsplit

from .topic_pack_rules import PACK_DIR, SCHEMA, evidence_allowed, key, restricted, title_allowed


SHARD = re.compile(r'(?:simplewiki|enwiki|wikibooks|wikivoyage|wiktionary|stackexchange-[1-5]|'
                   r'conceptnet|govuk|medlineplus|usda|dialogue)\.sqlite')
WEAK = re.compile(r'^chat/(?:guard-unsure|talk-unsure|talk-converse|team-last-resort|core-open|'
                  r'followup-noted|general(?:-answer[\w-]*)?|local-howto|context-memory|'
                  r'local-smalltalk|open-retrieval|web-not-found|reader|explain[\w-]*|thinking[\w-]*)$')
DEFINITION = re.compile(r'^(?:what (?:is|are|was|were)|what[’\']s|who (?:is|was)|tell me about|'
                        r'give me an overview of) (.+)$', re.I)
WORD_REQUEST = re.compile(r'^(?:define|definition of|meaning of) (.+)$|^what does (.+) mean$', re.I)
PLACE = re.compile(r'^where (?:is|are|was) (.+)$', re.I)
EXPLANATION = re.compile(r'^(?:why|how) (?:does|do|is|are|did|can|could|will|would) (.+)$', re.I)
FOOD = re.compile(r'^(?:what (?:is|are) the (?:nutrients|nutrition facts|nutritional values) (?:for|of|in)|'
                  r'how (?:much|many) (.+?) (?:is|are) (?:there )?in|nutrition facts for) (.+)$', re.I)
WORKFLOW = re.compile(r'^(?:what (?:information|details) (?:is|are) (?:needed|required) (?:for|to)|'
                      r'what information do (?:you|i) need to|what does the conversation schema say about) (.+)$', re.I)
PERSONAL = re.compile(r'\b(?:i|i’m|i\'m|i’ve|ive|we|me|my|mine|our|ours|your|yours)\b', re.I)
UNSTABLE = re.compile(r'\b(?:today|tonight|tomorrow|currently|current price|latest|right now|forecast|'
                      r'updates? this|live results|newest|recently|breaking news)\b', re.I)
HIGH_STAKES = re.compile(r'\b(?:diagnos\w*|prescri\w*|dosage|dose|emergency|legal advice|'
                         r'medical advice|which treatment|sue|am i eligible|should i take|how do i treat)\b', re.I)
POLYSEME = {'bank', 'station', 'trip', 'cold', 'tablet', 'cover', 'deposit', 'nail', 'hinge', 'set', 'it', 'that',
            'this', 'here', 'there', 'them', 'they', 'he', 'she', 'you', 'us', 'we', 'i', 'what', 'who'}
STOP = set('a an and are as at be by can could definition did do does for from give had has have he how i in into '
           'is it its known like me more now of on or should so some than that the their them then there these '
           'they this those to use was were what when where which who why will with would works work happen '
           'happens cause causes different difference about much many really actually represent used kind '
           'information details needed required book booking assistance mean means'.split())
WORDS = re.compile(r'[^\W_]+', re.U)
EXPLAINS = re.compile(r'\b(?:because|therefore|due to|allows?|reduces?|produce[sd]?|formed|creates?|depends on|'
                     r'gives? rise|prevents?|leads? to|so that|by [a-z]+ing)\b', re.I)
ANECDOTE = re.compile(r'^(?:i(?:\b|[’\'])|my\b|we\b|our\b|in my experience\b)', re.I)
CONCEPT_DEFINITION = re.compile(r'^ConceptNet (?:records .+ as a kind of |gives .+ as a definition of )')
NUTRIENT_TERMS = {'calorie': 'energy', 'calories': 'energy', 'fibre': 'fiber', 'carbs': 'carbohydrate'}
LANGUAGES = {'english': 'en', 'spanish': 'es', 'french': 'fr', 'german': 'de', 'italian': 'it', 'hebrew': 'he',
             'arabic': 'ar', 'japanese': 'ja', 'chinese': 'zh', 'portuguese': 'pt', 'russian': 'ru',
             'korean': 'ko', 'dutch': 'nl', 'hindi': 'hi', 'swedish': 'sv', 'polish': 'pl'}
SOURCE_REQUEST = re.compile(r'^according to ([^,]{3,45}), (.+)$', re.I)
SOURCE_NAMES = {
    'wikipedia': 'enwiki', 'english wikipedia': 'enwiki', 'simple english wikipedia': 'simplewiki',
    'wiktionary': 'wiktionary', 'wikibooks': 'wikibooks', 'wikivoyage': 'wikivoyage',
    'stack exchange': 'stackexchange', 'stackexchange': 'stackexchange', 'conceptnet': 'conceptnet',
    'gov.uk': 'govuk', 'medlineplus': 'medlineplus', 'usda': 'usda', 'fooddata central': 'usda',
    'the dialogue archive': 'dialogue', 'schema-guided dialogue': 'dialogue',
}


@dataclass(frozen=True)
class Query:
    kind: str
    subject: str
    words: tuple
    language: str = ''
    focus: str = ''
    source: str = ''


def terms(text):
    return tuple(dict.fromkeys(token for token in WORDS.findall(key(text))
                               if len(token) >= 2 and any(c.isalpha() for c in token) and token not in STOP))


def read_question(text):
    if not isinstance(text, str) or len(text) > 360 or '\n' in text or restricted(text):
        return None
    if UNSTABLE.search(text) or HIGH_STAKES.search(text) or re.search(r'[<>{}`;]', text):
        return None
    question = ' '.join(text.replace('’', "'").split()).strip('?! .')
    question = re.sub(r'^(?:please |could you |can you )', '', question, flags=re.I)
    source = ''
    requested = SOURCE_REQUEST.fullmatch(question)
    if requested:
        source = SOURCE_NAMES.get(key(requested[1]), '')
        if not source:
            return None
        question = requested[2]
    for kind, pattern in (('food', FOOD), ('word', WORD_REQUEST), ('workflow', WORKFLOW), ('place', PLACE),
                          ('definition', DEFINITION), ('explanation', EXPLANATION)):
        match = pattern.fullmatch(question)
        if match is None:
            continue
        subject = next(group for group in reversed(match.groups()) if group)
        subject = re.sub(r'^(?:a|an|the) ', '', subject.strip('"“” '), flags=re.I)
        if kind == 'explanation':
            subject = re.sub(r' (?:work|works|form|forms|happen|happens)$', '', subject, flags=re.I)
        language = ''
        if kind == 'word':
            language_match = re.search(r' in ([a-z]+)$', subject, re.I)
            if language_match and language_match[1].lower() in LANGUAGES:
                language = language_match[1].lower()
                subject = subject[:language_match.start()].strip('"“” ')
        if (not title_allowed(subject) or PERSONAL.search(subject) or re.search(r'\b(?:vs\.?|versus|compared with)\b', subject, re.I)
                or re.search(r'\b(?:and|or) (?:why|how|what|which)\b', subject, re.I)):
            return None
        if kind == 'food' and re.search(r'\d|\b(?:servings?|cups?|ounces?|grams?|if|unless)\b', subject, re.I):
            return None
        words = terms(subject)
        if not words or (kind != 'word' and len(words) == 1 and words[0] in POLYSEME):
            return None
        if kind == 'workflow' and len(words) == 1:
            words = terms(question)
        focus = match[1] if kind == 'food' and match[1] else ''
        if kind == 'definition' and question.lower().startswith('who '):
            focus = 'person'
        return Query(kind, key(subject), words, language, focus, source)
    return None


def _shards():
    directory = Path(os.environ.get('CAEL_TOPIC_PACK_DIR') or PACK_DIR)
    if not directory.is_dir():
        return ()
    return tuple(sorted(path for path in directory.iterdir() if SHARD.fullmatch(path.name)))


def _candidate_shards(paths, query):
    names = {
        'word': ('wiktionary', 'conceptnet'),
        'food': ('usda',),
        'workflow': ('dialogue',),
        'place': ('wikivoyage', 'simplewiki', 'enwiki'),
        'definition': ('simplewiki', 'enwiki', 'wikibooks', 'govuk', 'medlineplus', 'wikivoyage', 'wiktionary', 'conceptnet'),
        'explanation': ('simplewiki', 'enwiki', 'wikibooks', 'govuk', 'medlineplus', 'stackexchange'),
    }[query.kind]
    if query.source:
        if query.source not in names:
            return []
        names = (query.source,)
    rank = {name: i for i, name in enumerate(names)}
    return sorted((path for path in paths if path.stem in rank or
                   ('stackexchange' in rank and path.stem.startswith('stackexchange-'))),
                  key=lambda path: rank.get(path.stem, rank.get('stackexchange', 0)))


_SELECT = '''SELECT c.title,c.topic_key,c.category,c.evidence,c.ref,c.revision,c.licence,c.url,s.info
             FROM cards AS c JOIN sources AS s ON s.id=c.source'''


def _fetch(path, q, *, exact_only=False):
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro&immutable=1', uri=True, timeout=0.15)) as db:
        db.row_factory = sqlite3.Row
        state = dict(db.execute("SELECT name,value FROM meta WHERE name IN ('schema','state')"))
        if state.get('schema') != json.dumps(SCHEMA) or state.get('state') != '"complete"':
            return []
        # An unexpectedly broad full-text query must not tie up the chat path.
        deadline = monotonic() + 0.09
        db.set_progress_handler(lambda: int(monotonic() > deadline), 1000)
        if q.kind == 'word' and q.language:
            like = q.language + ' %' if path.stem == 'wiktionary' else '% · ' + LANGUAGES[q.language]
            exact = db.execute(_SELECT + ' WHERE c.topic_key=? AND lower(c.category) LIKE ? LIMIT 32',
                               (q.subject, like)).fetchall()
        else:
            exact = db.execute(_SELECT + ' WHERE c.topic_key=? LIMIT 32', (q.subject,)).fetchall()
        if exact:
            return [(row, True) for row in exact]
        via_alias = db.execute(_SELECT + ' JOIN aliases AS a ON a.target=c.topic_key WHERE a.alias=? LIMIT 12',
                               (q.subject,)).fetchall()
        if via_alias:
            return [(row, True) for row in via_alias]
        if exact_only or len(q.words) < 2 or len(q.words) > 9 or q.kind == 'word':
            return []
        expression = 'title : (' + ' AND '.join('"' + word + '"' for word in q.words) + ')'
        matches = db.execute(_SELECT + ' JOIN card_titles ON c.id=card_titles.rowid '
                             'WHERE card_titles MATCH ? ORDER BY rank LIMIT 8', (expression,)).fetchall()
        return [(row, False) for row in matches]


def _source(row, info):
    kind = info.get('kind', '')
    origin = info.get('base_url', '')
    title = row['title']
    url = row['url']
    if not url:
        if kind == 'stackexchange' and row['ref'].isdigit():
            url = origin + '/a/' + row['ref']
        elif kind == 'conceptnet' and row['ref'].startswith('/c/'):
            url = origin + quote(row['ref'], safe='/')
        elif row['revision'].isdigit():
            url = origin + '/wiki/' + quote(title.replace(' ', '_'), safe='/()') + '?oldid=' + row['revision']
    parsed, provider = urlsplit(url), urlsplit(origin)
    if (parsed.scheme != 'https' or parsed.netloc != provider.netloc or not parsed.netloc
            or not isinstance(info.get('provider'), str) or not info.get('licence_url')):
        return None
    licence = row['licence'] or info.get('licence', '')
    site_licence = info['licence_url']
    cc = re.fullmatch(r'CC (BY(?:-SA)?) (\d\.\d)', licence)
    if cc:
        site_licence = f'https://creativecommons.org/licenses/{cc[1].lower()}/{cc[2]}/'
    return {'title': title, 'url': url, 'attribution': info['provider'],
            'licence': licence, 'licence_url': site_licence,
            'source_record': row['ref'], 'revision': row['revision'], 'topic_group': row['category']}


def _match(q, row, exact):
    info = json.loads(row['info'])
    kind = info.get('kind')
    title = row['title']
    if not title_allowed(title) or restricted(q.subject + ' ' + row['evidence']):
        return None
    word_set = set(q.words)
    title_words = set(terms(title))
    category = row['category'].casefold()
    if q.kind == 'word' and ((q.language and not (category.startswith(q.language + ' ') or
               category.endswith(' · ' + LANGUAGES[q.language]))) or
            (not q.language and not (category.startswith('english ') or category.endswith(' · en')))):
        return None
    if q.kind == 'definition' and kind in ('wiktionary', 'conceptnet') and not (
            category.startswith('english ') or category.endswith(' · en')):
        return None
    if not exact and (len(word_set & title_words) < 2 or len(title_words - word_set) > 5):
        return None
    if not exact and q.kind == 'definition' and title_words - word_set:
        return None
    sentences = [line for line in row['evidence'].splitlines() if evidence_allowed(line)]
    if kind == 'stackexchange':
        sentences = [line for line in sentences if not ANECDOTE.match(line)]
    if q.kind == 'place':
        sentences = sentences[:1]
    person = kind == 'conceptnet' and 'person' in row['ref'].split('/')[4:]
    if kind == 'conceptnet' and q.kind == 'definition':
        if q.focus == 'person':
            if not person:
                return None
        else:
            definitions = [line for line in sentences if CONCEPT_DEFINITION.match(line)]
            if not definitions or person:
                return None
            context = [line for line in sentences if line.startswith('ConceptNet records ') and ' as a part of ' in line]
            sentences = definitions + context
    if not sentences:
        return None
    extra = word_set - title_words
    evidence_terms = set().union(*(set(terms(line)) for line in sentences))
    if q.kind == 'explanation' and (not any(EXPLAINS.search(line) for line in sentences)
                                   or extra and not (extra & evidence_terms)):
        return None
    if q.kind == 'food' and q.focus:
        wanted = {NUTRIENT_TERMS.get(word, word) for word in terms(q.focus)}
        sentences = [line for line in sentences if wanted and wanted <= set(terms(line.split(':', 1)[0]))]
        if not sentences:
            return None
    if q.kind == 'workflow' and not any(line.startswith('The associated fields include ') for line in sentences):
        return None
    source = _source(row, info)
    if source is None:
        return None
    priority = 10 if exact else 0
    priority += len(word_set & title_words) - min(6, len(title_words - word_set)) * 0.5
    priority += len(extra & evidence_terms) * 0.5
    if kind == 'conceptnet':
        priority += (-5 if person and q.focus != 'person' else 0) + min(3, len(sentences)) * 0.5
    if q.kind == 'word' and kind == 'wiktionary':
        priority += 3
    if q.kind == 'definition' and kind in ('simplewiki', 'enwiki'):
        priority += 2
    if q.kind == 'place' and kind == 'wikivoyage':
        priority += 1
    if q.kind == 'explanation' and kind == 'stackexchange':
        priority += 1
    if q.kind == 'workflow' and exact:
        priority += 1
    return priority, ' '.join(sentences[:5]), source, row['topic_key']


def _find(q):
    choices = []
    for path in _candidate_shards(_shards(), q):
        try:
            for card, exact in _fetch(path, q):
                hit = _match(q, card, exact)
                if hit is not None:
                    choices.append(hit)
        except (sqlite3.DatabaseError, OSError, ValueError, KeyError, TypeError):
            # A missing/corrupted optional pack is an abstention on that source.
            continue
    if not choices:
        return None
    choices.sort(key=lambda option: -option[0])
    score, text, source, title_key = choices[0]
    if score < 10 and any(second[3] != title_key and score - second[0] < 1.5 for second in choices[1:]):
        return None
    return text, source


def find(question):
    q = read_question(question)
    return None if q is None else _find(q)


def causal_passages(subject):
    """Return exact reference passages for a composer that independently checks each relation."""
    if not title_allowed(subject) or UNSTABLE.search(subject) or HIGH_STAKES.search(subject):
        return ()
    words = terms(subject)
    if not words or (len(words) == 1 and words[0] in POLYSEME):
        return ()
    query = Query('definition', key(subject), words)
    hits = []
    for path in _candidate_shards(_shards(), query):
        if path.stem not in ('simplewiki', 'enwiki', 'wikibooks'):
            continue
        try:
            for card, exact in _fetch(path, query, exact_only=True):
                result = _match(query, card, exact)
                if result:
                    _, text, source, _ = result
                    hits.append((text, source))
                if len(hits) >= 6:
                    return tuple(hits)
        except (sqlite3.DatabaseError, OSError, ValueError, KeyError, TypeError):
            continue
    return tuple(hits)


def _answer(result):
    if result is None:
        return None
    text, source = result
    return {'response': f"{text}\n\nSource: [{source['title']}]({source['url']})", 'route': 'chat/topic-pack',
            'sources': [source], 'details': f"Local topic card from {source['attribution']}. {source['licence']}."}


def explicit_reply(question):
    if os.environ.get('CAEL_TOPIC_CARDS', '1') == '0' or not isinstance(question, str):
        return None
    if not question.lower().startswith('according to '):
        return None
    parsed = read_question(question)
    return _answer(_find(parsed)) if parsed and parsed.source else None


def early_reply(question):
    if question.lower().startswith('according to '):
        return explicit_reply(question)
    if os.environ.get('CAEL_TOPIC_CARDS', '1') == '0' or not FOOD.match(question):
        return None
    parsed = read_question(question)
    return _answer(_find(parsed)) if parsed and parsed.kind == 'food' else None


def reply(question, previous=None):
    if os.environ.get('CAEL_TOPIC_CARDS', '1') == '0':
        return None
    if previous is None:
        return _answer(find(question))
    if not isinstance(previous, dict):
        return None
    route = str(previous.get('route', ''))
    if route == 'chat/topic-pack':
        return None
    parsed = read_question(question)
    if parsed is None or (previous.get('sources') and not parsed.source):
        return None
    if not parsed.source and not WEAK.fullmatch(route):
        if route not in ('chat/concept', 'chat/core-knowledge'):
            return None
        if set(parsed.words) & set(terms(str(previous.get('response', '')))):
            return None
        if parsed.kind not in ('definition', 'word', 'place'):
            return None
    return _answer(_find(parsed))
