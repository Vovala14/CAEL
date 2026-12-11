"""What a long question is about: its doer, its action and the thing acted on (8 December 2026).

Fresh questions from the owner were long and specific ("How do home cooks make fresh paneer in thirty minutes with just
whole milk and lemon juice?"). The subject finders took the first noun phrase as the topic, so this question was read
as being about "home", "How do space probes catch comet dust" about "space", "How do project leads keep check-ins
short" about "project". The asked thing is often not the doer: when the doer is a person (cooks, engineers, artists,
organizers, you, people), the question is about what they act on, and it asks for a method.

The reader is plain rules over WordNet (dictionary.py): a noun phrase is read up to the first word that can only be the
main verb there (a base-form verb after "do/does/can"); a doer is a person when its noun's hypernyms reach "person".
"What's a good/polite/smart way to X" and "the secret to X" ask for a method. No neural model.
"""
import os
import re
from functools import lru_cache

DETERMINERS = {'some', 'the', 'a', 'an', 'your', 'my', 'our', 'their', 'his', 'her', 'its', 'most', 'many', 'certain', 'these',
               'those', 'this', 'that', 'all', 'any', 'old', 'which', 'what', 'how', 'out', 'up', 'off', 'just', 'really', 'even'}
PEOPLE = {'people', 'person', 'someone', 'somebody', 'anyone', 'you', 'we', 'i', 'they', 'folks', 'humans', 'kids', 'children',
          'adults', 'experts', 'professionals', 'pros', 'beginners', 'parents', 'teachers', 'students', 'workers'}
BREAK = {'to', 'in', 'on', 'at', 'for', 'with', 'so', 'that', 'without', 'from', 'into', 'across', 'while', 'when', 'before',
         'after', 'by', 'using', 'than', 'as', 'if', 'because', 'and', 'or', 'but', 'near', 'onto', 'over', 'under', 'through',
         'around', 'inside', 'during', 'until', 'like', 'right', 'back', 'away'}
SETTINGS = {'home', 'house', 'school', 'office', 'city', 'town', 'village', 'farm', 'world', 'team', 'project', 'senior',
            'junior', 'master', 'head', 'chief', 'top', 'pro', 'local', 'family', 'night', 'day', 'weekend', 'part', 'full',
            'amateur', 'expert', 'professional', 'beginner', 'hobby', 'everyday', 'modern', 'traditional', 'old', 'young'}
WAY = re.compile(r"(?i)^\s*what(?:'s|’s| is| are)\s+(?:a|an|the|some|your)\s+(?:[\w-]+\s+){0,3}?(?:way|ways|method|trick|tricks|"
                 r"secret|habit|habits|tip|tips|routine|approach)\s+(?:to|for|of|that)\s+(.*)$")
HOW_WHY = re.compile(r"(?i)^\s*(how|why)\s+(do|does|did|can|could|should|would|will|is|are|was|were)\s+(.*)$")


@lru_cache(maxsize=8192)
def _senses(word, pos=None):
    try:
        from . import dictionary
        return tuple(dictionary.senses(word, pos)[0])
    except Exception:
        return ()


def top_pos(word):
    s = _senses(word)
    return s[0][0] if s else ''


def can_be_verb(word):
    return any(x[0] == 'verb' for x in _senses(word))


@lru_cache(maxsize=4096)
def is_person(word):
    """True when the word's most common noun sense is a kind of person ("cooks", "engineers", "astronomers"); "dogs",
    "goats" and "stars" are not, though a rare sense of each is."""
    w = word.lower()
    if w in PEOPLE:
        return True
    first = _senses(w, 'noun')[:1]
    if not first:
        return bool(re.search(r"(?:phile|ist|ists|philes)$", w))   # "audiophiles", "florists" missing from the word list
    if re.match(r"(?i)(?:someone|somebody|a person|one|an? (?:[\w-]+ ){0,2}(?:who|whose))\b", first[0][1]):
        return True
    frontier, seen = list(first[0][5]), set()
    for _ in range(8):
        if not frontier:
            return False
        if any(h in ('person', 'individual', 'someone', 'worker', 'expert', 'professional', 'scientist', 'creator', 'leader')
               for h in frontier):
            return True
        nxt = []
        for h in frontier:
            if h not in seen:
                seen.add(h)
                s = _senses(h, 'noun')
                nxt += list(s[0][5]) if s else []
        frontier = nxt
    return False


def _words(text):
    return re.findall(r"[A-Za-z][A-Za-z'’-]*", text)


def _verb_at(tokens, i, aux):
    """The main verb of "how do <doer> <verb> ...": a base-form word that is mostly used as a verb, or one that can be a
    verb straight after a plural noun ("home cooks make")."""
    w = tokens[i].lower()
    if w in DETERMINERS or w in BREAK or w.endswith(('ing', "'s", '’s')) or not can_be_verb(w):
        return False
    if aux.lower() in ('is', 'are', 'was', 'were'):
        return False
    if w.endswith('s') and not w.endswith('ss'):
        return False                                       # "cooks", "leads": the plural noun of the doer
    prev = tokens[i - 1].lower()
    return top_pos(w) == 'verb' or (prev.endswith('s') and not prev.endswith('ss') and top_pos(prev) in ('noun', 'verb'))         or top_pos(prev) == 'adverb'                       # "comet tails always point"


def _noun_phrase(tokens, start, limit=4):
    out = []
    for t in tokens[start:]:
        w = t.lower()
        if w in BREAK or (out and w in DETERMINERS):
            break
        if not out and w in DETERMINERS:
            continue
        if w == 'of':
            continue                                       # "tiny grains of comet dust", "dispose of expired pills"
        if w in ('enough', 'too'):
            if out:
                out.pop()                                  # "chambers quiet enough to hear ...": the degree is not the thing
            break
        out.append(w)
        if len(out) >= limit:
            break
    while out and top_pos(out[-1]) in ('adverb', 'adjective') and len(out) > 1:
        out.pop()                                          # "lift accidental paint blobs cleanly" -> "accidental paint blobs"
    return out


def read(question):
    """dict(kind, topic, doer, verb, thing) for a how/why/way question, or None. `kind` is set only when the reading
    changes it: 'howto' for a way-question or a method done by people. CAEL_ASK_PARTS=0 turns the reader off (for
    before/after measurements on the same recorded searches)."""
    if os.environ.get('CAEL_ASK_PARTS', '1') == '0':
        return None
    t = re.sub(r"\s+", " ", question.strip().rstrip('?').replace('—', ' - '))
    m = WAY.match(t)
    if m:
        tokens = _words(m[1])
        if not tokens:
            return None
        verb = tokens[0].lower()
        if verb in ('help', 'get', 'make', 'let') and len(tokens) > 2:
            pass
        thing = _noun_phrase(tokens, 1)
        return dict(kind='howto', topic=thing or tokens[:1], doer=[], verb=verb, thing=thing)
    m = HOW_WHY.match(t)
    if not m:
        return None
    ask, aux, rest = m[1].lower(), m[2], m[3]
    tokens = _words(rest)
    i = 0
    while i < len(tokens) and tokens[i].lower() in DETERMINERS:
        i += 1
    start = i
    verb_at = None
    for j in range(start + 1, min(len(tokens), start + 15)):
        if _verb_at(tokens, j, aux):
            verb_at = j
            break
    if verb_at is None:
        return None
    doer = []
    for w in tokens[start:verb_at]:
        if w.lower() in BREAK:
            break                                          # "taping watercolor paper flat | to a board"
        if w.lower() not in DETERMINERS:
            doer.append(w.lower())
    while len(doer) > 1 and (top_pos(doer[-1]) == 'adverb' or top_pos(doer[-1]) == 'adjective' and not doer[-1].endswith('s')):
        doer.pop()                                         # "watercolor paper flat" -> "watercolor paper"
    if not doer:
        return None
    verb = tokens[verb_at].lower()
    thing = _noun_phrase(tokens, verb_at + 1)
    person = doer[-1] in PEOPLE or (ask == 'how' and is_person(doer[-1]))
    if person and thing and not any(top_pos(w) == 'noun' for w in thing):
        # "people get intensely energized after decluttering a closet shelf": the thing is a state, and what it is about
        # follows the linking word ("after decluttering")
        state = [w for w in thing if top_pos(w) not in ('adverb', '')]
        k = verb_at + 1 + len(thing)
        while k < len(tokens) and tokens[k].lower() not in BREAK:
            k += 1
        cause = _noun_phrase(tokens, k + 1, limit=3) if k < len(tokens) else []
        thing = (state or thing) + [w for w in cause if w not in thing]
    out = dict(kind=None, topic=doer, doer=doer, verb=verb, thing=thing, person=person)
    if person and thing:
        # "home cooks make fresh paneer" is about paneer; "carillon players perform melodies" is about the carillon too:
        # a naming word before the person word is the field ("carillon", "eagle", "bonsai"), unless it is a setting or rank
        field = [w for w in doer[:-1] if w not in SETTINGS and top_pos(w) == 'noun']
        out['topic'] = field + [w for w in thing if w not in field]
        if ask == 'how':
            out['kind'] = 'howto'
    return out


def compact_query(question, parts=None):
    """A short search query for a long question: the asked words in order, without intensifiers, numbers spelled out,
    or describing words outside the topic ("why sea cucumbers shoot sticky threads crabs")."""
    from . import web_search
    if os.environ.get('CAEL_ASK_PARTS', '1') == '0':
        return ''
    parts = parts if parts is not None else read(question)
    keep = set(parts['topic']) | set(parts.get('thing') or []) | {parts.get('verb') or ''} if parts else set()
    out = []
    for w in _words(question):
        lw = w.lower()
        if lw in web_search.STOP or lw in DETERMINERS or lw in PEOPLE:
            continue
        if lw in keep or top_pos(lw) in ('noun', 'verb', ''):
            if lw not in out:
                out.append(lw)
        if len(out) >= 8:
            break
    lead = question.strip().split()[0].lower()
    return ' '.join(([lead] if lead in ('why', 'how') else []) + out)
