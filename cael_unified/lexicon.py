"""Unseen words read through the shipped dictionary, so the general chat matchers see a word they know.

A word the matchers have no entry for ("kayak", "peckish", "dogsitter", "dissapointed") is read through Princeton
WordNet 3.0 (dictionary.py) and plain word-building rules, never a model:

- the word's senses, the sense picked by the part of speech its place in the sentence needs and by how many of the
  sentence's own words its gloss shares (Lesk), then its synonyms, "similar" links (adjectives), broader terms one to
  three levels up (nouns) and the content words of its gloss;
- a word WordNet lacks: a common word one or two edits away (only a common word, only a clear winner), a prefix
  stripped (re-, un-, over-, de-, mis-, pre-), or a compound split into two known words, the last one the head.

`expand(word, sentence)` gives every reading with a weight and how it was found; `reading()` the first one the
matchers know; `rewrite(text)` the message with each rare or unknown word read that way, plus the readings used, so
a reply can say what it assumed. Capitalised words (names) are left alone here (see names()).
"""
from functools import lru_cache
import functools
import re

from . import dictionary, understand

DETERMINERS = r"(?:my|your|our|their|his|her|its|the|a|an|this|that|these|those|new|old|some|any)"
INTENSIFIERS = r"(?:i'?m|i\s+am|we'?re|feel(?:ing)?|felt|so|very|really|absolutely|completely|totally|well|a\s+bit|bit|quite|pretty|getting|gets?|got|be|been|is|was|are|were)"
PREFIXES = ('re', 'un', 'over', 'under', 'de', 'mis', 'pre', 'out')
PLAIN = set('''thing things stuff something someone person people way kind sort part piece being act state quality
having make made making used use using form forms especially usually often very somewhat one ones small large
whole entity object physical abstraction matter group relation attribute artifact artefact instrumentality'''.split())


@lru_cache(maxsize=1)
def vocab():
    """The words the shared matchers know: card needs and avoids, everyday methods and mechanisms, topic cards."""
    from . import cards
    words = set()

    def literal(pattern):
        return re.findall(r"[a-z]{3,}", re.sub(r"\\[wbsdWBSD]", ' ', str(pattern).lower()))
    for c in cards.deck():
        for p in list(c.raw_needs):
            words.update(literal(p))
    try:
        from .everyday_methods import METHODS
        from .everyday_mechanisms import MECHANISMS
        for r in METHODS:
            for p in r.cues:
                words.update(literal(p))
        for a, b, _, _ in MECHANISMS:
            words.update(literal(a) + literal(b))
    except Exception:
        pass
    try:
        from . import topic_cards
        for t in topic_cards.topics():
            words.update(literal(' '.join(str(x) for x in (getattr(t, 'cues', None) or getattr(t, 'needs', None) or []))))
    except Exception:
        pass
    return frozenset(words | {understand.stem(w) for w in words})


@lru_cache(maxsize=1)
def _rank():
    return {w: i for i, w in enumerate(dictionary.frequent())}


def rank(word):
    return _rank().get(word.lower(), 10 ** 6)


def knows(word):
    w = word.lower()
    return w in vocab() or understand.stem(w) in vocab()


def rare(word):
    """A word worth reading through the dictionary: the matchers don't know it and it is not everyday English (in
    any of its forms: "afternoons" is as common as "afternoon")."""
    w = word.lower()
    if len(w) < 4 or w in understand.STOP or knows(w):
        return False
    return min([rank(w)] + [rank(b) for b in dictionary.bases(w)[1:] if len(b) >= 3]) > 12000


def distance(a, b):
    """Edits between two words, a swap of neighbouring letters counting as one ("recieve" -> "receive")."""
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


def _common_word(w):
    """In the dictionary as an ordinary word (not only a name like "Madeline")."""
    found = dictionary.senses(w)[0]
    return any(any(x == x.lower() for x in s[3]) for s in found)


def _pos_here(sentence, word):
    """The part of speech the word's place asks for: a noun after a determiner, an adjective after "I'm / so /
    feeling", a verb after a subject pronoun; None when the place says nothing."""
    m = re.search(rf"(?i)(\b[\w']+\s+)?\b{re.escape(word)}\b", sentence)
    before = (m[1] or '').strip().lower() if m else ''
    if m and not m[1] and re.search(r"(?:^|[.!?:;]\s*)$", sentence[:m.start()]) and \
            any(s[0] == 'verb' for s in dictionary.senses(word.lower(), 'verb')[0][:1]):
        return 'verb'                             # "Rinse trays first.": an instruction starts with its verb
    if re.fullmatch(DETERMINERS, before) or re.search(rf"(?i)\b{DETERMINERS}\s+(?:\w+\s+)?{re.escape(word)}\b", sentence):
        return 'noun'
    if re.fullmatch(INTENSIFIERS, before) or re.search(rf"(?i)\b(?:i'?m|i\s+am|we'?re|feel\w*)\s+(?:\w+\s+){{0,2}}{re.escape(word)}\b", sentence):
        return 'adjective'
    if re.fullmatch(r"(?:i|we|they|you|he|she|keeps?|kept|been|started?|stop(?:ped)?)", before):
        return 'verb'
    return None


def _content(text):
    return [w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in understand.STOP and w not in PLAIN]


def _senses(word, sentence):
    """WordNet senses of the word, the ones its place in the sentence allows first, then by gloss overlap."""
    found, base = dictionary.senses(word.lower())
    # a lowercase word is not the name it shares a spelling with ("ottoman" the footstool, not the Ottoman Turks)
    found = [s for s in found if any(x == x.lower() for x in s[3])]
    if not found:
        return [], base
    want = _pos_here(sentence, word)
    context = {understand.stem(w) for w in _content(sentence) if w != word.lower()}

    def score(item):
        k, s = item
        overlap = len(context & {understand.stem(w) for w in _content(s[1] + ' ' + ' '.join(s[3]) + ' ' + ' '.join(s[5]))})
        return (0 if want is None or s[0] == want else 1, -overlap, k)
    ranked = [s for _, s in sorted(enumerate(found), key=score)]
    if want and any(s[0] == want for s in found):
        ranked = [s for s in ranked if s[0] == want]
    elif want and base != word.lower():
        return [], base                               # "I'm gutted": no adjective sense, and "gut" the noun is not it
    return ranked, base


def _from_senses(senses, weight=1.0, how='', depth=3, sentence=''):
    out = []
    context = {understand.stem(w) for w in _content(sentence)}
    for k, s in enumerate(senses[:3]):
        w = weight / (1 + k)
        for syn in s[3]:
            if ' ' not in syn:
                out.append((syn.lower(), w, how or 'same meaning'))
        for sim in s[6]:
            out.append((sim.lower(), w * 0.9, 'close in meaning'))
        level, hyps = 1, list(s[5])
        while hyps and level <= depth:
            nxt = []
            for h in hyps:
                for part in [h.lower()] + h.lower().split()[-1:]:
                    out.append((part, w * (0.8 ** level), 'a kind of ' + h.lower()))
                more = dictionary.senses(h.lower(), 'noun')[0]
                if more:
                    nxt.extend(more[0][5][:1])
            hyps, level = nxt, level + 1
        gloss = _content(s[1])
        # the gloss's own words only when the sense is the word's only one or shares a word with the sentence
        if len(senses) == 1 or context & {understand.stem(g) for g in gloss}:
            for g in gloss[:4]:
                out.append((g, w * 0.6, 'from its meaning: ' + s[1].split(';')[0]))
    return out


def correction(word):
    """A common word one or two edits away, when exactly one such word is clearly more common than the rest."""
    w = word.lower()
    if rank(w) < 10 ** 6 or dictionary.senses(w)[0] or not re.fullmatch(r"[a-z]{4,}", w):
        return None
    near = []
    for cand, r in _rank().items():
        if r > 15000:
            continue
        if abs(len(cand) - len(w)) > 2 or cand[:1] != w[:1]:
            continue
        d = distance(w, cand)
        if d <= (1 if len(w) <= 6 else 2) and _common_word(cand):
            near.append((d, r, cand))
    if not near:
        return None
    near.sort()
    best = near[0]
    if len(near) > 1 and near[1][0] == best[0] and near[1][1] < best[1] * 3:
        return None                                   # two near words, neither clearly the one meant
    return best[2]


def _parts(word):
    """A compound split into two dictionary words, the head last: "dogsitter" -> ("dog", "sitter")."""
    w = word.lower()
    splits = []
    for i in range(3, len(w) - 2):
        a, b = w[:i], w[i:]
        rb = min([rank(b)] + [rank(x) for x in dictionary.bases(b)[1:]])
        if rank(a) < 20000 and rb < 20000 and _common_word(a) and _common_word(b):
            splits.append((max(rank(a), rb), a, b))
    return min(splits)[1:] if splits else None


def expand(word, sentence=''):
    """[(known word, weight, how it was read)] for an unseen word, best first."""
    w = word.lower()
    senses, base = _senses(w, sentence or w)
    out = []
    if base != w:
        out.append((base, 1.0, 'the word ' + base))
    if senses:
        out += _from_senses(senses, sentence=sentence)
    else:
        for p in PREFIXES:
            if w.startswith(p) and len(w) - len(p) >= 4:
                rest = w[len(p):]
                inner, inner_base = _senses(rest, sentence)
                if inner and p not in ('un', 'de', 'mis'):
                    # "regifting" -> "gifting": the same action, its form kept; un-/de-/mis- turn the meaning round
                    out.append((rest, 0.95, f'"{rest}" {"again" if p == "re" else "(" + p + "-)"}'))
                    break
                if inner:
                    return []
        parts = None if out else _parts(w)
        if parts:
            a, b = parts
            out.append((f'{a} {b}', 0.95, f'"{a} {b}"'))
        fixed = None if out else correction(w)
        if fixed:
            return [(fixed, 1.0, f'"{fixed}" (spelling)')]     # a slip of the keys: the word meant, as it is
    seen, ranked = set(), []
    for t, s, h in sorted(out, key=lambda x: -x[1]):
        if t and t != w and t not in seen and not re.search(r"[^a-z -]", t):
            seen.add(t)
            ranked.append((t, s, h))
    return ranked


def reading(word, sentence=''):
    """(known word, how) for the first reading the matchers know, else the first common reading, else None."""
    found = expand(word, sentence)
    if found and (h0 := found[0][2]).endswith('(spelling)') or found and found[0][2].startswith('"') and ' ' in found[0][0]:
        return found[0][0], found[0][2]               # a corrected spelling or a split compound is the reading itself
    if found and found[0][2].startswith('"') and found[0][1] >= 0.95:
        return found[0][0], found[0][2]
    for t, s, h in found:
        if all(knows(x) for x in t.split()) and t not in PLAIN:
            return t, h
    for t, s, h in found:
        if rank(t.split()[-1]) < 8000 and t not in PLAIN and ' ' in t:
            return t, h
    return None


def rewrite(text):
    """(text with each rare lowercase word replaced by its reading, [(word, reading, how)])."""
    used = []

    def one(m):
        word = m[0]
        if word[:1].isupper() and (m.start() > 0 or not _common_word(word.lower()) or rank(word.lower()) >= 20000) or not rare(word):
            return word                               # a name is read by names(), not replaced
        if (_pos_here(text, word) == 'verb' or re.search(r"(?:ing|ed)$", word.lower())) and dictionary.senses(word.lower(), 'verb')[0]:
            return word                               # a known verb is what the user is doing: kept as said
        got = reading(word, text)
        if not got:
            return word
        used.append((word, got[0], got[1]))
        return got[0] if not word[:1].isupper() else got[0][:1].upper() + got[0][1:]
    new = re.sub(r"[A-Za-z][a-z]{3,}", one, text)
    return new, used


def note(used):
    """One clause naming what was assumed: "I've read "kayak" as a kind of boat"."""
    bits = []
    for word, term, how in used[:2]:
        if how.startswith('a kind of'):
            bits.append(f'"{word}" as a kind of {term}')
        elif how.endswith('(spelling)') or how.startswith('"'):
            bits.append(f'"{word}" as {how.replace(" (spelling)", "")}')
        else:
            bits.append(f'"{word}" as "{term}"')
    return ("I've read " + ' and '.join(bits) + '.') if bits else ''


# what a name is, read from what the sentence does with it (verbs and nouns around it), not from the name
ROLE_CUES = (
    ('app', r"\blog(?:s|ged|ging)?\s+(?:me\s+)?(?:in|out|on)\b|\bcrash\w*|\bwon'?t\s+(?:load|open|update|sync)\b|\bpassword\b|\blog-?in\b|"
            r"\bnotification\w*|\binstall\w*|\bupdate\w*\b|\bsign(?:ed|ing)?\s+(?:me\s+)?(?:in|out|up)\b|\bglitch\w*|\bfreez\w*|\bscreen\b|\bapp\b"),
    ('company', r"\bsent\s+(?:me|us)\b|\bdeliver\w*|\border(?:ed|s)?\b|\brefund\w*|\bcharg(?:ed|ing|es)\b|\bcancel(?:l?ed)?\s+(?:my|our)\b|"
                r"\bcustomer\s+service\b|\bemails?\b|\bparcel\b|\binvoice\b|\bsubscription\b|\bbill(?:ed)?\b|\bfee\b"),
    ('place', r"\bbooked\b|\bstay(?:ing|ed)?\s+at\b|\bdeposit\b|\bcheck(?:ing)?[- ]in\b|\broom\b|\bnights?\b"),
    ('person', r"\btell\b|\btold\b|\btext(?:s|ed)?\b|\bhas(?:n'?t)?\s+(?:replied|called|texted|answered)\b|\bcall(?:ed)?\b|\binvit\w*|"
               r"\bsaid\b|\bshe\b|\bhe\b|\bhim\b|\bher\b|\bfriend\b|\bmate\b|\bbirthday\b|\bdate\b|\bwedding\b|\bboyfriend\b|\bgirlfriend\b"),
)
ROLE_NOUN = {'app': 'the app', 'company': 'the company', 'place': 'the place we booked', 'person': 'my friend'}
NOT_NAMES = set('''i i'm i've i'd i'll monday tuesday wednesday thursday friday saturday sunday january february march april
may june july august september october november december christmas easter english hi hello hey dear thanks thank
ok okay yes no please sorry'''.split())


def names(text):
    """[(name, role or None)] for capitalised words (and runs of them) that are not ordinary words: "Zorbly keeps
    logging me out" -> [("Zorbly", "app")]; "Harrowgate Lodge" -> [("Harrowgate Lodge", "lodge")]."""
    out = []
    for m in re.finditer(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b", text):
        words = m[0].split()
        while words and words[0].lower() in NOT_NAMES:
            words = words[1:]
        if not words or words[0].lower() in NOT_NAMES:
            continue
        name = ' '.join(words)
        proper = bool(dictionary.senses(name.lower())[0]) and not any(
            x == x.lower() for sense in dictionary.senses(name.lower())[0] for x in sense[3])
        plain = _common_word(name.lower()) or rank(name.lower()) < 1500   # an ordinary word, or a function word
        if len(words) == 1 and not proper and (rank(name.lower()) < 20000 and plain or m.start() > 0 and _common_word(name.lower()) and rank(name.lower()) < 40000):
            continue                                  # "Should", "Thanks": an ordinary word at the start ("Dominic" is only a name)
        head = words[-1].lower()
        if len(words) > 1 and _common_word(head):
            out.append((name, head))                  # the name says what it is: "... Lodge", "... Court"
            continue
        role = next((r for r, cue in ROLE_CUES if re.search(cue, text, re.I)), None)
        out.append((name, role))
    return out


def name_question(name):
    return f"What is {name}: an app or website, a shop or company, a place, or a person? I'll go from there."


WEAK_ROUTE = re.compile(r"chat/(?:completion-unavailable|guard-unsure|goal-remark|general)$")
WEAK_TEXT = re.compile(r"(?i)tell me a bit more|what would help most right now|is there something about it you'd like|"
                       r"were you just telling me|i couldn'?t (?:work this out|produce)|i'd rather not guess|"
                       r"how are you feeling about it|what options should i choose")


def weak(answer):
    """A reply that did not take the message on: a fallback route or a generic line."""
    if not isinstance(answer, dict):
        return True
    return bool(WEAK_ROUTE.search(str(answer.get('route', ''))) or WEAK_TEXT.search(str(answer.get('response', ''))))


def read_messages(messages):
    """(messages with rare words and names read for the matchers, [(word, reading, how)]) for general chat, or
    (None, []) when nothing in the last message needs reading."""
    if not messages or messages[-1].get('role') != 'user':
        return None, []
    used, out = [], []
    for k, m in enumerate(messages):
        if m.get('role') != 'user':
            out.append(m)
            continue
        text, got = rewrite(m.get('content', ''))
        if k == len(messages) - 1:
            for name, role in names(text):
                phrase = ROLE_NOUN.get(role) or (f'the {role}' if role else None)
                if phrase:
                    text = re.sub(rf"\b{re.escape(name)}\b", phrase, text)
                    got.append((name, phrase, 'name:' + (role or '')))
            used.extend(got)
        out.append(dict(m, content=text))
    return (out, used) if used else (None, [])


def restore(response, used):
    """Put the user's own words back where the reply echoed a reading of them ("your boat" -> "your kayak")."""
    for word, term, how in used:
        if how.startswith('name:'):
            you = re.sub(r"(?i)^my\b", 'your', term)
            response = re.sub(rf"(?i)\b{re.escape(you)}\b", word, response, count=2)
            response = re.sub(rf"(?i)\b{re.escape(term)}\b", word, response, count=2)
        elif how.startswith(('a kind of', 'close', 'same')):
            response = re.sub(rf"(?i)\b((?:your|my|the|a|an|this|that)\s+){re.escape(term)}\b", lambda m: m[1] + word, response)
    return response


def note_for(used):
    """The assumption, said once: I've read "kayak" as a kind of boat. Names: I've taken Zorbly to be an app."""
    plain = [u for u in used if not u[2].startswith('name:')]
    named = [u for u in used if u[2].startswith('name:')]
    bits = [note(plain)] if plain else []
    for name, phrase, how in named[:1]:
        role = how.split(':', 1)[1]
        what = {'app': 'an app or website', 'company': 'a shop or company', 'place': 'a place you booked',
                'person': 'a person you know'}.get(role, f'a {role}')
        bits.append(f"I've taken {name} to be {what}.")
    return ' '.join(b for b in bits if b)


@lru_cache(maxsize=1)
def _kinds():
    import json
    from pathlib import Path
    try:
        return json.loads((Path(__file__).resolve().parent / 'word_kinds.json').read_text(encoding='utf-8'))['words']
    except (OSError, ValueError, KeyError):
        return {}


NEGATED = re.compile(r"(?i)\b(?:not|never|no|isn'?t|wasn'?t|aren'?t|don'?t|didn'?t|doesn'?t|hardly|barely)\s+(?:\w+\s+)?$")


_REMOVAL_GLOSS = re.compile(r"(?i)\b(?:eliminat\w*|get\s+rid\s+of|paying\s+off|pay\s+off|discharge\s+a\s+debt|overcom\w*|"
                            r"get\s+over|recover\w*|defeat\w*|free\s+from|rid\s+of)\b")


@functools.lru_cache(maxsize=4096)
def _removes(verb, particle=''):
    """The dictionary says this verb (or verb + particle) ends or gets rid of something: "pay off", "clear", "beat"."""
    for lemma in ([b for b in dictionary.bases(verb)[1:]] or [verb])[:2]:
        names = [f"{lemma} {particle}"] if particle else []
        for name in names + [lemma]:
            for sense in [x for x in (dictionary.senses(name)[0] or []) if x[0] == 'verb'][:3]:
                if _REMOVAL_GLOSS.search(sense[1]):
                    return True
    return False


def _removed(text, start):
    """A trouble word that is what a removing verb just before it acted on ("paid off the loan", "beat the cancer")."""
    before = re.findall(r"[a-z']+", text[max(0, start - 40):start].lower())[-5:]
    for i, w in enumerate(before):
        nxt = before[i + 1] if i + 1 < len(before) else ''
        if re.fullmatch(r"[a-z]+(?:ed|id|ot|eat|ame|ought)", w) and _removes(w, nxt if nxt in ('off', 'up', 'out', 'over') else ''):
            rest = before[i + 1:]
            if all(x in ('off', 'up', 'out', 'over', 'the', 'my', 'our', 'a', 'an', 'that', 'this', 'his', 'her', 'their')
                   or dictionary.senses(x)[0] for x in rest):
                return True
    return False


def kind(text):
    """'good' (something good happened), 'trouble' (something is going wrong) or None, from the dictionary-derived word
    kinds (word_kinds.json) and the sentence's shape: a negated word counts the other way, a rare word by its reading."""
    table = _kinds()
    score = {'good': 0, 'trouble': 0}
    for m in re.finditer(r"[A-Za-z][a-z']+", text):
        w = m[0].lower()
        k = table.get(w) or next((table.get(b) for b in dictionary.bases(w)[1:] if table.get(b)), None)
        if k is None and rare(w):
            got = reading(w, text)
            k = table.get(got[0]) if got else None
        if k is None:
            continue
        if re.search(r"(?i)\bself[\s-]$", text[:m.start()]):
            k = 'trouble' if k == 'good' else k       # "self-conscious", "self-doubt": the compound, not the word alone
        if NEGATED.search(text[:m.start()]):
            k = 'trouble' if k == 'good' else 'good'
        elif k == 'trouble' and _removed(text, m.start()):
            k = 'good'                                # "paid off the car loan": the trouble is what was ended
        score[k] += 1
    if score['good'] > score['trouble']:
        return 'good'
    if score['trouble'] > score['good']:
        return 'trouble'
    return None


TROUBLE_SHAPE = re.compile(r"(?i)\b(?:can'?t|cannot|couldn'?t|won'?t|doesn'?t|isn'?t)\s+(?:\w+\s+)?\w+|\bkeeps?\s+(?:on\s+)?\w+ing\b|"
                           r"\b(?:again|any\s*more|anymore)\b[\s.!]*$|\balways\s+\w+(?:s|ing)\b|\bevery\s+(?:night|day|morning|evening|time|week)\b|"
                           r"\btoo\s+(?:much|many|often|long|late)\b|\bnever\s+\w+")


def troubled(text):
    """A problem said by the dictionary's word kinds or by the sentence's shape: something that can't or won't happen,
    keeps happening, happens again, every night, too much ("I keep overthinking every message", "can't sleep")."""
    k = kind(text)
    if k == 'good':
        return False
    return k == 'trouble' or bool(TROUBLE_SHAPE.search(text))


def content_overlap(reply, text):
    """How many of the message's content words (or their dictionary forms) the reply takes up."""
    said = {understand.stem(w) for w in _content(text)} | {understand.stem(b) for w in _content(text) for b in dictionary.bases(w)[1:]}
    got = {understand.stem(w) for w in _content(reply)}
    return len(said & got)


def weak_for(answer, text):
    """weak(), and also a short reaction that takes up nothing of a problem or a question ("That's the worst. Does it
    happen a lot?" to an app that keeps logging you out)."""
    if weak(answer):
        return True
    if not isinstance(answer, dict):
        return True
    route = str(answer.get('route', ''))
    reply = str(answer.get('response', ''))
    if re.search(r"tone-reaction|reader$", route) and len(reply) < 160 and content_overlap(reply, text) == 0:
        if kind(text) == 'good' and not text.rstrip().endswith('?'):
            # good news wants the news met: a congratulation, not a remark about "moments"
            return not re.search(r"(?i)congratulat|well done|great news|brilliant|amazing|fantastic|so pleased for you", reply)
        return True
    return False


# one question per kind of thing, the one whose answer changes what to do next
ROLE_ASK = {
    'app': "Does it happen on every device you use it on, or only one? If only one, updating or reinstalling it there "
           "and checking the phone's date and time settings usually fixes it; if everywhere, it's on their side, so "
           "their help page or support contact is the next step.",
    'company': "Have you contacted them in writing yet? Put what went wrong, what you want (a refund, a replacement) and "
               "a date to reply by in one email or message, and keep a copy; if they don't answer, your card provider "
               "or a consumer advice service can help.",
    'place': "What do the booking terms you agreed to say about it? If the charge isn't in them, ask them in writing to "
             "point to where it is before you pay anything.",
    'person': "How do you know them, and what would you like to happen?",
}


def name_reply(name, role, text):
    """A name the dictionary doesn't know: say what it was taken to be (from the sentence) and ask the one thing that
    matters for that kind of thing, or ask what it is."""
    if role in ROLE_ASK:
        what = {'app': 'an app or website', 'company': 'a shop or company', 'place': 'a place you booked',
                'person': 'someone you know'}[role]
        return f"I don't know {name} itself, so I've taken it to be {what} from what you said. {ROLE_ASK[role]}"
    if role:
        return (f"I don't know {name} itself; from the name I've taken it to be a {role}. "
                f"{ROLE_ASK['place'] if role in ('lodge', 'hotel', 'court', 'inn', 'house', 'cottage', 'hall') else 'What would you like to happen?'}")
    return name_question(name)
