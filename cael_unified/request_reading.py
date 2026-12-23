"""One general reading of a chat request (9 December 2026).

The chat had many small readers, each written for one kind of request (rent or buy, gift ideas, meal choices, things to
do without). Each worked on the requests it was written from and missed the next one worded differently. This module
reads ANY request into the same few parts, from sentence shape and word meanings only (dictionary.py), so a request
with words or a topic never seen before is still read:

    act      the kind of answer wanted: choose (between options), decide (yes or no on one step), wording (what to
             say or write), name (names for something), how (a way to do or stop something), ideas (things to
             pick from), fact (a piece of knowledge), share (no question: news, a feeling, a remark)
    goal     what the person wants done, in their words ("keep my teenager busy during the summer holidays")
    focus    the goal's most telling words, rarest first ("teenager", "summer", "busy")
    options  for a choice, the options ("a kayak", "a canoe")
    people   who the request is for or about, with he/she/they from the word's meaning, and what each likes and
             dislikes, read from the meaning of the verb ("adores", "dreads", "is scared of" need no list)
    limits   what the answer must keep to: things ruled out, and kinds of limit (money, time, space, effort) read from
             the meaning of the limited word
    facts    the situation, in the person's words: other sentences and the clauses around the question

`fits(reading, reply)` says what a reply misses against the reading (wrong kind of answer, off the goal, not for the
person, ignores what they like, nothing from their situation for a choice); `restate(reading)` gives the plain request
to answer again when a reply misses. No word lists copied from failing rows: the closed lists below are the grammar of
asking (question words, modal verbs, the nouns people use for "ideas"), not topics.
"""
import re
from dataclasses import dataclass, field
from functools import lru_cache

WORD = re.compile(r"[A-Za-z][A-Za-z'’-]*")
SENT = re.compile(r"(?<=[.!?])\s+")

# the grammar of asking: these words carry the request, not its subject
META = set('''idea ideas tip tips advice suggestion suggestions way ways option options recommendation recommendations thought
thoughts help something anything thing things stuff kind kinds sort sorts lot lots bit way good best better nice great easy
easier simple quick cheap cheapest smart smarter wise polite fair fairly useful really actually maybe please also just'''.split())
STOP = set('''a an the and or but if so to of in on at for with about from by as into onto over under than then there here this
that these those it its is are was were be been being am do does did done have has had having can could should would will
shall may might must i me my mine we us our you your he him his she her they them their who whom whose which what when where
why how not no nor very too more most much many some any all each every one two three four five six ten get got make made
let want need like know think go going without until while after before since during instead rather unless though
although whether either neither nor yet also'''.split())
PRONOUN_PEOPLE = {'he': ('he', 'him'), 'him': ('he', 'him'), 'his': ('he', 'him'), 'she': ('she', 'her'), 'her': ('she', 'her')}
SELF = {'i', 'me', 'we', 'us', 'myself', 'ourselves', 'you', 'people', 'person', 'someone', 'somebody', 'anyone', 'everyone',
        'one', 'yourself', 'folks', 'guys', 'mates', 'nobody', 'noone', 'everybody', 'anybody', 'others'}

ASK_HOW = re.compile(r"(?i)\bhow (?:do|can|could|should|would|might|will|to)\b|\bhow (?:do|can|could|should) (?:i|we|you|one)\b|"
                     r"\b(?:any |some )?(?:tips|advice|pointers)\b|\bwhat (?:helps|works|can (?:i|we) do|could (?:i|we) do|"
                     r"should (?:i|we) do|are my options)\b")
ASK_IDEAS = re.compile(r"(?i)\b(?:ideas?|suggest\w*|recommend\w*|think of|come up with)\b|\bwhat (?:could|should|can|might|would) "
                       r"(?:i|we) (?!do\b)(?P<verb>[a-z]+)\b|\bwhat(?:'s| is| are)? (?:a |an |some )?(?:\w+ ){0,2}?(?:way|ways|"
                       r"thing|things|present|gift)\b")
ASK_DECIDE = re.compile(r"(?i)^\s*(?:so\s+|and\s+|but\s+)?(?:should (?:i|we)|shall (?:i|we)|is it (?:a good idea|worth|wise|"
                        r"smart\w*|sensible|better|ok|okay|silly|bad)|would it be (?:a good idea|worth|wise|smart\w*|better)|"
                        r"do you think (?:i|we) should|am i (?:wrong|right|silly|crazy) to|is (?:\w+ ){0,3}worth)\b")
ASK_FACT = re.compile(r"(?i)^\s*(?:what|who|when|where|which|why|how (?:much|many|long|often|far|big|old))\b")
ASK_ANY = re.compile(r"(?i)\?\s*$|^\s*(?:please\s+)?(?:can you|could you|would you|help me|tell me|give me|show me|suggest|"
                     r"recommend|list|name|think of|plan|i(?:'d| would) like|i want|i need|i'm looking for|any)\b")
# a request that names a problem but asks only "What can we do?", "Ideas?", "What helps?": the goal is the problem
BARE_ASK = re.compile(r"(?i)^\s*(?:so\s+|and\s+)?(?:any\s+)?(?:ideas|tips|advice|suggestions|thoughts|help)\??\s*$|"
                      r"^\s*what (?:can|could|should) (?:i|we) do(?: about (?:it|this|that))?\??\s*$|"
                      r"^\s*what helps\??\s*$|^\s*(?:how|what) (?:now|then)\??\s*$|^\s*any advice\??\s*$")
TROUBLE = re.compile(r"(?i)\b(?:keeps?|kept|always|never|constantly|won't|doesn't|don't|can't|isn't|aren't|struggle\w*|"
                     r"forget\w*|scared|afraid|nervous|worried|hate|hates)\b")
LIMIT_HEAD = re.compile(r"(?i)\b(?:without|with no|no|not|n't|never|instead of|rather than|other than|except|only|"
                        r"cheap\w*|on a budget|little|less|don't want to|doesn't want to)\b")


@dataclass
class Reading:
    local_contract: object = None
    decision: object = None
    decision_facts: dict = field(default_factory=dict)
    draft_record: object = None
    choice_sources: dict = field(default_factory=dict)
    choice_frame: object = None
    tasks: tuple = ()
    action: str = 'listen'
    object: str = ''
    deliverable: str = 'acknowledgement'
    hard_constraints: dict = field(default_factory=dict)
    sourced_facts: list = field(default_factory=list)
    act: str = 'share'
    ask: str = ''
    goal: str = ''
    focus: list = field(default_factory=list)
    options: list = field(default_factory=list)
    people: dict = field(default_factory=dict)        # word -> dict(pronoun=(he, him), likes=[...], dislikes=[...])
    limits: list = field(default_factory=list)        # (word, kind)
    ruled_out: list = field(default_factory=list)
    facts: list = field(default_factory=list)
    # kept apart from the goal, which stays the request as asked (a goal like "tell for: <story>" is a label, not a
    # sentence, and asking it again gave a question nobody asked; retest trace, 10 December 2026)
    about: str = ''                                   # the situation a short ask is about ("What should I tell her?")
    thing: str = ''                                   # what "it"/"them" in the ask stands for ("bring it up": parking)


@lru_cache(maxsize=20000)
def _senses(word, pos=None, n=3):
    try:
        from . import dictionary
        return tuple(dictionary.senses(word.lower(), pos)[0][:n])
    except Exception:
        return ()


@lru_cache(maxsize=20000)
def pos(word):
    s = _senses(word, None, 1)
    return s[0][0] if s else ''


@lru_cache(maxsize=1)
def _rank():
    try:
        from . import dictionary
        return {w: i for i, w in enumerate(dictionary.frequent())}
    except Exception:
        return {}


def rarity(word):
    return _rank().get(word.lower(), 60000)


@lru_cache(maxsize=50000)
def stem(word):
    """One form for a word's inflections, the same whichever form is given ('names'/'name', 'barks'/'barking')."""
    w = word.lower().strip("'’")
    for end in ('ies', 'ing', 'ed', 'es', 's'):
        if len(w) > len(end) + 2 and w.endswith(end) and not w.endswith('ss'):
            w = w[:-len(end)] + ('y' if end == 'ies' else '')
            break
    if len(w) > 4 and w[-1] == w[-2] and w[-1] not in 'aeiouls':
        w = w[:-1]                                     # "shopping" -> "shopp" -> "shop"
    return w.rstrip('e') if len(w) > 3 else w


def content(text):
    """The words of a phrase that carry its meaning: not grammar, not the words of asking."""
    out = []
    for w in WORD.findall(text or ''):
        low = re.sub(r"['’]s$", '', w.lower().strip("'’"))
        if low in STOP or low in META or len(low) < 3 or re.search(r"['’]", low):
            continue                                   # "can't", "i'm": grammar
        if pos(low) == 'adverb' or attitude(low):
            continue                                   # "loves", "hates": the feeling, read separately
        out.append(low)
    return out


@lru_cache(maxsize=8192)
def _chain(word, pos_='noun', depth=4):
    """The word's first sense's hypernyms, up to `depth` levels."""
    layer = [h for s in _senses(word, pos_, 1) for h in s[5]]
    out = list(layer)
    for _ in range(depth - 1):
        layer = [h2 for h in layer for s in _senses(h, pos_, 1) for h2 in s[5]]
        out += layer
    return tuple(out)


@lru_cache(maxsize=8192)
def is_person(word, noun_here=False):
    """A person word, from its meaning ('flatmate', 'colleague', 'grandmother', 'toddler', 'mum').

    Read from the word's main use, not any meaning it can have (retest trace, 10 December 2026): "has" is a form of
    "have" (a verb), though "the haves" makes it a noun for wealthy people; "enough" is not a person because its
    meaning sits under "relative quantity" (the old test matched the word "relative" inside that phrase); "mum" after
    "my" is a noun even though "keep mum" is its commonest use, and one of its noun meanings is a mother.
    `noun_here`: the sentence already shows the word is a noun ("my mum", "the host")."""
    low = word.lower()
    if low in SELF or len(low) < 3:
        return False
    lemma = main_lemma(low)
    if not noun_here and main_pos(low) not in ('noun', ''):
        return False
    for k, s in enumerate(_senses(lemma, 'noun', 4)[:4]):
        if s[0] != 'noun':
            continue
        if k and not re.match(r"(?i)(?:informal terms? for )?(?:a |an )?(?:someone|somebody|person|mother|father|parent)\b", s[1]):
            continue                                   # a later meaning counts only when its definition says a person
        # the definition's head is a person ("a young person who ..."), not a word after "for"/"of" ("a seat for one
        # person" is a chair)
        if re.match(r"(?i)(?:informal terms? for |a )?(?:someone|somebody|a person|an? (?:(?!for |of |with |to |by |from )"
                    r"[\w-]+ ){0,3}(?:person|child|man|"
                    r"woman|girl|boy|human|mother|father|parent)\b|(?:a |an )?(?:mother|father|parent)\b)", s[1]):
            return True
        if _person_kind(s[5]):
            return True
        if not noun_here:
            break                                      # without a noun context, only the main meaning counts
    return False


PERSON_KINDS = {'person', 'individual', 'someone', 'somebody', 'relative', 'relation', 'juvenile', 'parent', 'spouse',
                'adult', 'associate', 'offspring', 'woman', 'man', 'child', 'worker', 'friend', 'peer', 'visitor',
                'companion', 'lover', 'kinsman', 'kinswoman', 'family', 'household', 'grandparent', 'mother', 'father',
                'female', 'male', 'adolescent', 'craftsman', 'professional', 'expert', 'skilled worker', 'participant',
                'owner', 'landowner', 'neighbor', 'neighbour', 'user', 'guest', 'host', 'employee', 'leader'}


def _person_kind(hypernyms, depth=4):
    """True when a chain of whole hypernym names reaches a kind of person (exact names, not words inside them)."""
    layer = list(hypernyms)
    for _ in range(depth):
        if any(h.lower() in PERSON_KINDS for h in layer):
            return True
        layer = [h2 for h in layer for s in _senses(h, 'noun', 1) for h2 in s[5]]
    return False


@lru_cache(maxsize=20000)
def main_lemma(word):
    """The dictionary word a form belongs to, by use: 'has' -> 'have', 'parks' -> 'park', 'teenager' -> 'teenager'."""
    try:
        from . import dictionary
        con = dictionary.db()
        best, best_use = word, -1
        # inflections only ("has" -> "have", "parks" -> "park"); "-er" is a comparative, not a doer: "user" is not "use"
        for b in [x for x in dictionary.bases(word) if x == word or not word.endswith(('er', 'est', 'ers'))]:
            use = con.execute('SELECT MAX(tagged), COUNT(*) FROM lemma WHERE word=?', (b,)).fetchone() if con else None
            if use and use[1]:
                score = (use[0] or 0) * 10 + min(use[1], 9)
                if score > best_use:
                    best, best_use = b, score
        return best
    except Exception:
        return word


@lru_cache(maxsize=20000)
def verb_base(word):
    """The dictionary verb a form comes from, or '' when it is no verb form: 'started' -> 'start', 'using' -> 'use',
    'has' -> 'have', 'parks' -> 'park'. Through the dictionary's base forms (WordNet morphy), not cut endings."""
    try:
        from . import dictionary
        con = dictionary.db()
        for b in dictionary.bases(word.lower()):
            # the base itself must be a dictionary verb (senses() would also accept 'washes' through its own bases)
            if con and con.execute("SELECT 1 FROM lemma WHERE word=? AND pos='verb' LIMIT 1", (b,)).fetchone():
                return b
    except Exception:
        pass
    return ''


def ing(word):
    """The -ing form of a verb, from its base: 'started' -> 'starting', 'use' -> 'using', 'tie' -> 'tying'."""
    v = verb_base(word) or word.lower()
    try:                                               # the dictionary's own listed forms first ("beginning", "admitting")
        from . import dictionary
        con = dictionary.db()
        row = con.execute("SELECT form FROM form WHERE base=? AND form LIKE '%ing' ORDER BY length(form) LIMIT 1",
                          (v,)).fetchone() if con else None
        if row:
            return row[0]
    except Exception:
        pass
    if v.endswith('ie'):
        return v[:-2] + 'ying'
    if v.endswith('e') and not v.endswith(('ee', 'ye', 'oe')):
        return v[:-1] + 'ing'
    # one syllable ending consonant-vowel-consonant doubles ("plan" -> "planning", "quit": the u after q is no vowel);
    # "open", "visit" do not
    if re.search(r"(?:^|[^aeiou]|qu)[aeiou][bdgmnprt]$", v) and len(re.findall(r"[aeiouy]+", v.replace('qu', 'q'))) == 1:
        return v + v[-1] + 'ing'
    return v + 'ing'


@lru_cache(maxsize=20000)
def main_pos(word):
    """The part of speech a word is mostly used as, through its main dictionary word ('has' -> verb)."""
    return pos(main_lemma(word.lower()))


def pronoun(word):
    s = _senses(word, 'noun', 1) or _senses(word.rstrip('s'), 'noun', 1)
    text = ' '.join(' '.join(x[5]) + ' ' + x[1] for x in s)
    if word.endswith('s') and not word.endswith('ss') and not _senses(word, 'noun', 1):
        return 'they', 'them'
    she = re.search(r"(?i)\b(?:female|woman|mother|daughter|sister|wife|girl|aunt|niece|grandmother)\b", text)
    he = re.search(r"(?i)\b(?:male|man|father|son|brother|husband|boy|uncle|nephew|grandfather)\b", text)
    if she or he:
        return ('she', 'her') if she and (not he or she.start() < he.start()) else ('he', 'him')
    return 'they', 'them'


@lru_cache(maxsize=8192)
def attitude(word):
    """+1 when the word means liking something, -1 when it means disliking, fearing or not standing it, 0 when it is
    not a word of feeling towards something. Read from the gloss: 'adore' is 'love intensely', 'dread' is 'be afraid
    or scared of', 'loathe' is 'find repugnant'."""
    low = word.lower().strip("'’")
    for base in dict.fromkeys((low, re.sub(r"(?:ies)$", 'y', low), re.sub(r"(?:es|s|d|ed)$", '', low), low[:-1])):
        for p in ('verb', 'adjective'):
            for s in _senses(base, p, 2):
                # the meaning must BE a feeling towards something (its first words, or its parent word): "walk a long
                # way, as for pleasure" mentions pleasure but is not a liking
                lead = ' '.join(s[1].split()[:4])
                parents = set(h.lower() for h in s[5])
                if parents & {'dislike', 'hate', 'fear', 'worry'} or re.match(
                        r"(?i)(?:\w+ ){0,2}(?:dislike|antipathy|aversion|repugnant|afraid|scared|frightened|fear|anxious|"
                        r"hate|detest|loathe|disgust)", lead):
                    return -1
                if parents & {'love', 'like', 'enjoy', 'prefer', 'desire'} and p == 'verb' or re.match(
                        r"(?i)(?:\w+ ){0,2}(?:like|liking|love|affection|fond|keen|devoted|enthusias\w*|delight|"
                        r"derive or receive pleasure|get pleasure|interest(?:ed)? in)", lead):
                    return 1
    return 0


def _sentences(text):
    return [s.strip() for s in SENT.split(text or '') if s.strip()]


def _is_ask(s):
    return bool(ASK_ANY.search(s) or ASK_HOW.search(s) or ASK_IDEAS.search(s) or ASK_DECIDE.match(s)
                or re.search(r"(?i)\b(?:choosing|deciding|torn|stuck|can't decide|cannot decide) between\b", s)
                or _imperative(s))


# words that only open a sentence ("Actually, ...", "Correction: ...", "OK so ...")
OPENERS = re.compile(r"(?i)^\s*(?:(?:actually|ok|okay|so|now|then|right|correction|update|also|and|please|just|instead)"
                     r"\s*[,:;-]?\s+)+")


@lru_cache(maxsize=4096)
def message_word(word):
    """A noun for something said or written to someone ('text', 'note', 'email', 'reply', 'letter'), from its meaning."""
    ss = _senses(word.lower(), 'noun', 2)
    told = ' '.join(s[1] for s in ss) + ' ' + ' '.join(h for s in ss for h in s[5])
    return bool(re.search(r"\b(?:written|words|message|communication|letter|statement)\b", told))


def _asks_message(ask, situation):
    """The thing to make is a message for someone: its object is a message word and there is someone to send it to."""
    t = OPENERS.sub('', ask)
    words = [w.lower() for w in WORD.findall(t)][1:6]
    noun = next((w for w in words if w not in STOP and pos(w) == 'noun'), '')
    if not noun or not message_word(noun):
        return False
    return bool(re.search(r"(?i)\b(?:send|to (?:my|our|the|him|her|them)|let (?:\w+ ){1,2}know|tell|inform|reply)\b",
                          ask + ' ' + situation))


def _imperative(s):
    """A sentence that tells CAEL to do something: it opens with a verb, followed by what to do it to ("Write a short
    text", "Pick one and tell me why", "Give us one activity", "Draft a quick text to my landlord"). Found from the
    dictionary (the first word is a verb) and the sentence shape (an object word follows), not from a verb list."""
    t = OPENERS.sub('', s)
    words = WORD.findall(t)
    if len(words) < 2 or not t[:1].isalpha():
        return False
    first, nxt = words[0].lower(), words[1].lower()
    if first in STOP or first in SELF or first in PRONOUN_PEOPLE or not _senses(first, 'verb', 1):
        return False
    # "Thanks a lot", "Turns out ...": a verb with -s is said about something, not to CAEL; "Love the idea": a feeling
    if first.endswith('s') and _senses(first[:-1], 'verb', 1) or attitude(first):
        return False
    if pos(first) != 'verb' and not _senses(first, 'verb', 1):
        return False
    return nxt in ('me', 'us', 'a', 'an', 'the', 'one', 'some', 'that', 'it', 'this', 'them', 'him', 'her', 'my', 'our',
                   'two', 'three', 'four', 'five', 'which', 'where', 'something', 'up', 'out', 'down', 'over') \
        or (pos(nxt) == 'noun' and pos(first) == 'verb' and nxt not in STOP)


def _after(rx, s):
    m = rx.search(s)
    return s[m.end():].strip(' ,:-?') if m else ''


def _options(ask):
    try:
        from . import choice_lean
        got = choice_lean.read(ask)
    except Exception:
        got = None
    if got:
        return [_option(got[0]), _option(got[1])]
    # "choosing between a job with higher pay and a long commute, or lower pay near home": the ", or" splits the options
    m = re.search(r"(?i)\b(?:between|choosing|deciding|torn)\b(?:\s+between)?\s+(?P<a>[^.?!]{2,90}?),\s+or\s+(?P<b>[^.?!]{2,90})", ask)
    if m:
        return [_option(m['a']), _option(m['b'])]
    # "Which is better for a beginner, a used DSLR or a new phone?": the pair after the last comma
    m = re.search(r"(?i)\bwhich (?:is|would be|one is|'s)? ?(?:better|best|wiser|smarter)\b[^?]*,\s*(?P<a>[^,?]{2,60}?) or (?P<b>[^,?]{2,60})\s*\?",
                  ask)
    if m:
        return [_option(m['a']), _option(m['b'])]
    # a bare pair at the start: "Stairs or lift every day ...?", "Train or car to visit ...?" (both read as nouns)
    m = re.match(r"(?i)\s*(?:a |an |the )?(?P<a>[a-z-]+(?: [a-z-]+)?) or (?:a |an |the )?(?P<b>[a-z-]+)\b", ask)
    if m and all(_senses(w.split()[-1].lower(), 'noun', 1) and pos(w.split()[-1].lower()) in ('noun', 'verb')
                 and w.split()[-1].lower() not in STOP | META for w in (m['a'], m['b'])):
        return [_option(m['a']), _option(m['b'])]
    # "pick between renting and buying a bike", "torn between X and Y", "choosing between X, or Y"
    m = re.search(r"(?i)\b(?:between|choose|choosing|pick|picking|decide|deciding|torn)\b(?:\s+between)?\s+(?P<a>[^,.?!]{2,60}?),?"
                  r"\s+(?:and|or)\s+(?P<b>[^.?!]{2,80}?)\s*(?:[.?!]|$)", ask)
    if m and re.search(r"(?i)\bbetween\b", m.group(0)) and not re.search(r"(?i)\bdifferences?\s+between\b", ask):
        return [_option(m['a']), _option(re.split(r"(?i),\s+|\s+(?:for|if|when|because|since)\s+", m['b'].strip())[0])]
    # "Should we ship on Friday or wait until Monday?": two steps joined by "or"
    m = re.match(r"(?i)\s*(?:should|shall) (?:i|we) (?P<a>[^?]{2,60}?) or (?P<b>[^?]{2,80}?)\s*\??$", ask)
    if m and not re.match(r"(?i)(?:not|so)\b", m['b']):
        return [_option(m['a']), _option(m['b'])]
    # "one is a bright studio up some steps, the other a dim workshop ...": the two things described in turn
    m = re.search(r"(?i)\bone(?: is| has|'s)? (?:a |an |the )?(?P<a>[a-z -]{2,40}?)(?:,|;| and)\s+the other(?: one)?"
                  r"(?: is| has|'s)? (?:a |an |the )?(?P<b>[a-z -]{2,40})", ask)
    if m:
        a, b = _phrase(m['a']), _phrase(m['b'])
        if a and b and a != b:
            return [a, b]
    # "in the bright studio or the dim workshop": two things named alike, each with its own article
    m = re.search(r"(?i)\b(?:the|a|an|my|our) (?P<a>[a-z-]+(?: [a-z-]+){0,2}?) or (?:the|a|an|my|our) (?P<b>[a-z-]+(?: [a-z-]+){0,2})",
                  ask)
    if m and re.search(r"(?i)\b(?:can|could|should|shall|either|choose|pick|between|decide|whether|which)\b", ask):
        a, b = _phrase(m['a']), _phrase(m['b'])
        if a and b and a != b and a.split()[-1] != b.split()[-1]:
            return [a, b]
    return []


def _phrase(text):
    """The thing a phrase names: its describing words and noun, up to the first word that is neither ('bright
    studio up some steps' -> 'bright studio')."""
    out = []
    for w in WORD.findall(text):
        lw = w.lower()
        if lw in STOP or (out and pos(lw) not in ('noun', 'adjective')):
            break
        if pos(lw) not in ('noun', 'adjective'):
            break
        out.append(w)
        if len(out) == 3:
            break
    while out and pos(out[-1].lower()) != 'noun':
        out.pop()
    return ' '.join(out)


def _option(text):
    """An option as it can be said back: no trailing question or story, said to the asker ('myself' -> 'yourself')."""
    o = re.split(r"[?!.;]|\s+(?:if|because|since|when|as|for (?:i|we)|i've|i have|i'm)\b", text.strip(), maxsplit=1)[0]
    o = re.sub(r"(?i),.*$", '', o).strip()
    return second_person(o)


def second_person(text):
    """The asker's words said back to them: 'my knees hurt' -> 'your knees hurt', 'I get' -> 'you get'."""
    swaps = {'i': 'you', 'me': 'you', 'my': 'your', 'mine': 'yours', 'myself': 'yourself', 'we': 'you', 'us': 'you',
             'our': 'your', 'ours': 'yours', 'ourselves': 'yourselves', "i'm": "you're", 'im': "you're", "i've": "you've",
             "i'd": "you'd", "i'll": "you'll", "we're": "you're", "we've": "you've", 'am': 'are', 'was': 'were'}

    def swap(m):
        w = m.group(0)
        low = w.lower().replace('’', "'")
        if low == 'was' and not re.search(r"(?i)\b(?:i|we)\s+$", text[max(0, m.start() - 4):m.start()]):
            return w
        return swaps.get(low, w)
    return re.sub(r"(?i)\b(?:i'm|i've|i'd|i'll|we're|we've|i|me|my|mine|myself|we|us|our|ours|ourselves|am|was)\b(?!['’]\w)", swap,
                  text)


def _people(users_text):
    found = {}
    tokens = WORD.findall(users_text)
    for i, w in enumerate(tokens):
        low = w.lower()
        # after "my", "the", "a" ... the word is a noun here, whatever its commonest use ("my mum", "the host")
        before = tokens[i - 1].lower() if i else ''
        noun_here = before in ('my', 'our', 'your', 'his', 'her', 'their', 'the', 'a', 'an', 'this', 'that')
        if low.endswith('ing') or not is_person(low, noun_here):
            continue                                   # "hosting" is something done, not a host
        prev = tokens[i - 1].lower() if i else ''
        if _senses(low.rstrip('s'), 'verb', 1) and (pos(prev) == 'adverb' or is_person(prev) or prev in (
                'he', 'she', 'they', 'it', 'who', 'i', 'we')):
            continue                                   # "my neighbour always parks": a verb after its doer
        said = pronoun(low)
        if said[0] == 'they' and not low.endswith('s'):
            # "my teenager ... He's into drawing": the text says which, when the word does not
            near = [t.lower() for t in tokens[i + 1:i + 16]]
            hit = next((t for t in near if t in ('he', "he's", 'him', 'his', 'she', "she's", 'her', 'hers')), None)
            if hit:
                said = ('he', 'him') if hit.startswith(('he', 'hi')) and not hit.startswith('her') else ('she', 'her')
        found.setdefault(low, dict(pronoun=said, likes=[], dislikes=[], at=i))
    return found


def _feelings(text, people):
    """What each person likes or dislikes: a word of feeling (by meaning) after the person or their pronoun, and
    the words after it up to the clause end. 'who loves old castles and hates long drives' gives both."""
    out = []
    clause_end = re.compile(r"(?i)[.,;?!]|\s(?:but|so|because|when|while|this|next|and|or|for (?:a|an|the|my|his|her|their|"
                            r"\w+day|christmas|\w+mas)|on|at|if|since|who|which|that)\b")
    for m in re.finditer(r"(?i)\b(?P<v>[a-z]+)\b(?=(?:\s+(?:of|about|with|by|on))?\s+(?P<rest>[^.?!;]{2,80}))", text):
        v = m['v'].lower()
        if v in STOP or v in ('feels', 'seems', 'gets'):
            continue
        sign = attitude(v)
        if not sign:
            continue
        # only where the word is used as a feeling: after its doer ("who loves", "she hates", "my son dreads") or
        # after a linking verb ("is scared of"); "a long drive" is not a longing
        before = WORD.findall(text[max(0, m.start() - 40):m.start()].lower())[-2:]
        prev = before[-1] if before else ''
        if not (prev in ('who', 'that', 'i', 'we', 'he', 'she', 'they', 'is', 'are', 'am', "he's", "she's", "they're",
                         "i'm", "we're", 'gets', 'get', 'feels', 'feel', 'really', 'absolutely', 'so', 'very', 'and',
                         'also', 'totally', 'still', 'always', 'genuinely', 'kind', 'bit')
                or is_person(prev) or (len(before) > 1 and before[-2] in ('is', 'are', 'am', "he's", "she's", "i'm"))):
            continue
        # the thing felt about: up to the clause end ("loves old castles | and hates ..."); "is scared of the dark"
        rest = m['rest']
        cut = clause_end.search(' ' + rest)
        x = (' ' + rest)[:cut.start()].strip() if cut else rest.strip()
        x = re.sub(r"(?i)^(?:(?:the|a|an|his|her|their|my|our|of|about|with|by|being|to)\s+)+", '', x)
        if not x or len(x.split()) > 4 or x.lower() in STOP:
            continue
        negated = re.search(r"(?i)\b(?:not|n't|never|no longer)\s+(?:\w+\s+)?$", text[max(0, m.start() - 20):m.start()])
        out.append((x, -sign if negated else sign, m.start()))
    for m in re.finditer(r"(?i)\b(?:is|are|he's|she's|they're|i'm|we're)\s+(?:really\s+|very\s+|so\s+)?into\s+(?P<x>[^.?!;]{2,60})",
                         text):
        cut = clause_end.search(' ' + m['x'])
        x = (' ' + m['x'])[:cut.start()].strip() if cut else m['x'].strip()
        if x and len(x.split()) <= 4:
            out.append((x, 1, m.start()))
    # a liking said about a whole sentence of theirs: "He's into drawing", "the host is a wine lover"
    for x in re.finditer(r"(?i)\b(?:a|an)\s+(?P<x>[a-z]+)\s+(?:lover|fan|enthusiast|buff|nut)\b", text):
        out.append((x['x'], 1, x.start()))
    return out


def _limits(text, people):
    """Things ruled out and the kinds of limit stated (money, time, space, effort), read from meanings."""
    from . import stated_limits
    words, _kinds = stated_limits.ruled_out([dict(role='user', content=text)])
    kinds = []
    low = text.lower()
    for m in re.finditer(r"(?i)\b(?:without|with no|no|not|n't|don't|doesn't|never|little|less|only|on a)\s+(?:\w+\s+){0,3}?"
                         r"(?P<w>[a-z]{3,})", text):
        w = m['w'].lower()
        kind = _limit_kind(w)
        if kind:
            kinds.append((w, kind))
    for w in WORD.findall(low):
        if re.match(r"(?:cheap\w*|budget|afford\w*|free|inexpensive|frugal)$", w):
            kinds.append((w, 'money'))
    # "under 20 dollars", "£30", "around 600", "15 minutes a day": an amount, and its unit's meaning gives the kind
    for m in re.finditer(r"(?i)(?P<cur>[£$€])\s?\d|\b\d[\d,.]*\s*(?P<unit>[a-z]+)", text):
        kind = 'money' if m['cur'] else _limit_kind(m['unit'].lower())
        if kind:
            kinds.append((m.group(0).strip(), kind))
    if re.search(r"(?i)\b(?:quick|quickly|fast|in \d+ minutes|minutes a day|busy|no time|short on time|long hours)\b", text):
        kinds.append(('time', 'time'))
    return [w for w in words], list(dict.fromkeys(kinds))


@lru_cache(maxsize=4096)
def _limit_kind(word):
    if word in STOP or word in META:
        return ''
    chain = ' '.join(_chain(word, 'noun', 5)) + ' ' + ' '.join(s[1] for s in _senses(word, None, 2))
    if re.search(r"(?i)\b(?:money|cost|price|expense|fund|currency|wealth|monetary|spend)\b", chain):
        return 'money'
    if re.search(r"(?i)\b(?:space|area|room|region|extent)\b", chain) and pos(word) == 'noun':
        return 'space'
    if re.search(r"(?i)\b(?:time period|time unit|duration|time)\b", chain) and pos(word) == 'noun':
        return 'time'
    if re.search(r"(?i)\b(?:effort|exertion|work|labor|labour|skill)\b", chain) and pos(word) == 'noun':
        return 'effort'
    return ''


def _resolve_it(ask, earlier):
    """'Should I take it?' after 'I've been offered a puppy': the thing 'it' stands for."""
    if not re.search(r"(?i)\b(?:it|them|this|that|one)\b", ask) or not earlier:
        return ''
    nouns = [w.lower() for w in WORD.findall(earlier) if pos(w.lower()) == 'noun' and w.lower() not in STOP
             and w.lower() not in META and not is_person(w.lower())]
    return nouns[0] if nouns else ''


DAY = re.compile(r'\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b', re.I)
DRAFT = re.compile(r'\b(?:draft|write|compose|send|text)\s+(?:(?:me|a|an|the|short|brief|polite|quick)\s+)*(?:message|text|note|reply|email|letter)\b', re.I)
DURATION = re.compile(r'\b(\d+)[ -]+(?:minute|min)s?\b', re.I)
CORRECT = re.compile(r'^(?:actually|correction|sorry[, ]+I meant|I meant|make that|instead)\b[:, ]*', re.I)
WEEKDAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
MONEY_LIMIT = re.compile(
    r"^(?:(?:(?:my|our|the)\s+)?budget(?:\s+(?:is|of)|\s*:)\s*|(?:i|we)\s+(?:can|could)\s+spend\s+(?:up to|at most|no more than)\s*|"
    r"(?:(?:i|we)\s+)?(?:can spend|spend|cost)\s+(?:at most|no more than)\s*|(?:nothing|no options?)\s+(?:over|above)\s*)"
    r"\$\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)$", re.I)
DEADLINE = re.compile(
    rf"^(?:(?:i|we)\s+need\s+(?:it|this|delivery)\s+by|(?:it|this)\s+(?:must|has to)\s+(?:arrive|be ready)\s+(?:by|no later than)"
    rf"|(?:the\s+)?deadline\s+is)\s+({'|'.join(WEEKDAYS)})$|^({'|'.join(WEEKDAYS)})\s+is\s+the\s+deadline$", re.I)
ACCESS = re.compile(
    r"^(?:(?:i|we)\s+(?:need|require)\s+(wheelchair access|step[- ]free access)"
    r"|(wheelchair access|step[- ]free access)\s+is\s+(?:required|essential|mandatory)"
    r"|(?:it|the venue)\s+must\s+be\s+(wheelchair accessible|step[- ]free))$", re.I)


def choice_constraints(facts):
    """Read asserted restrictions, including negative forms that express a hard bound."""
    limits = {}
    for fact in facts:
        if fact['status'] not in ('current', 'negated'):
            continue
        text = CORRECT.sub('', fact['text']).strip(' .!?')
        budget = MONEY_LIMIT.fullmatch(text)
        if budget:
            limits['budget'] = budget[1].replace(',', '')
        deadline = DEADLINE.fullmatch(text)
        if deadline:
            limits['deadline'] = (deadline[1] or deadline[2]).casefold()
        access = ACCESS.fullmatch(text)
        if access:
            requirement = next(group for group in access.groups() if group).casefold()
            kind = 'wheelchair' if requirement.startswith('wheelchair') else 'step_free'
            limits[kind] = True
    return limits


def _facts(messages):
    """Keep original assertions and their positions. Supersession changes status, never the source text."""
    from . import scope, followups
    from .turn_clauses import clauses
    history = []
    for turn, message in enumerate(messages):
        if message['role'] != 'user':
            continue
        content = message['content']
        for segment in clauses(content):
            offset = segment.start
            for clause in re.split(r'\s+(?:but|whereas)\s+|\s+and\s+(?=(?:I|my|she|he|they|we|the)\b)', segment.text, flags=re.I):
                if not clause.strip():
                    continue
                states = {row[3] for row in scope.read(clause)}
                status = ('hypothetical' if 'H' in states else 'attributed' if 'R' in states else
                          'resolved' if 'X' in states else 'negated' if 'N' in states else 'current')
                if re.search(r"\b(?:was|is|has been)\s+(?:fixed|resolved|repaired|cleared)\b|\bno longer\b",clause,re.I):
                    status = 'resolved'
                elif re.search(r"\b(?:cannot|can't|don't|didn't|doesn't)\s+(?:smell|see|hear|have|want)\b",clause,re.I):
                    status = 'negated'
                corrected = CORRECT.match(clause)
                if corrected:
                    status = 'current'
                    change = followups.correction_of(clause)
                    if change:
                        old, value, wording = change
                        for prior in reversed(history):
                            if prior['status'] != 'current':
                                continue
                            old_named = old and re.search(r'\b' + re.escape(old) + r'\b', prior['text'], re.I)
                            if old_named or (not old and followups.substitute(prior['text'], wording, value)):
                                prior['status'] = 'corrected'
                                break
                clause = clause.strip()
                start = content.find(clause, offset)
                end = start + len(clause) if start >= 0 else None
                if end is not None:
                    offset = end
                history.append(dict(turn=turn, text=clause, status=status, correction=bool(corrected),
                                    span=(start, end) if end is not None else None))
    return history


def _complete_reading(r, messages):
    last = messages[-1]['content']
    ask = r.ask or last
    r.sourced_facts = _facts(messages)
    r.action, r.deliverable = {
        'choose': ('decide','selected option and reason'), 'decide': ('decide','recommendation and reason'),
        'wording': ('draft','sendable text'), 'plan': ('plan','ordered steps'),
        'ideas': ('plan','suggestions'), 'name': ('draft','names'), 'how': ('troubleshoot','procedure'),
        'share': ('listen','acknowledgement'), 'fact': ('explain','answer')
    }.get(r.act, ('explain','answer'))
    if DRAFT.search(ask):
        r.action, r.deliverable = 'draft', 'sendable text'
    elif re.search(r'\b(?:how (?:do|can|should) (?:I|we)|how to)\s+(?:clean|fix|remove|repair|stop|restore|reset|clear|replace|unblock)\b',ask,re.I):
        r.action,r.deliverable = 'troubleshoot','procedure'
    elif r.act != 'choose' and re.search(r'\b(?:why|how come|what causes|explain|how did you get)\b', ask, re.I):
        r.action, r.deliverable = 'explain', 'explanation'
    elif re.search(r'\b(?:do you remember|did I (?:say|tell)|remind me|what was my)\b', ask, re.I):
        r.action, r.deliverable = 'recall', 'remembered fact'
    elif re.search(r'\b(?:just listen|just (?:want|need) to vent|hear me out)\b', last, re.I):
        r.action, r.deliverable = 'listen', 'listening response'
    r.object = r.thing or r.about or ' '.join(r.focus[:4]) or r.goal
    from .personal_facts import personal_question
    personal = personal_question(re.sub(r'(?i)^\s*(?:in|at|from) (?=what|which)', '', last))
    if personal:
        r.action, r.deliverable = 'recall', 'remembered fact'
        r.object = ' '.join(personal)
    advice_topic = re.search(r'\b(?:advice|tips|suggestions|help) (?:about|on|with) (.+?)[?!.]*$',last,re.I)
    if advice_topic:
        r.object = advice_topic[1]
    if r.options:
        r.object = ' or '.join(r.options)
    elif r.deliverable=='sendable text' and DRAFT.search(ask) and DRAFT.sub('',ask).strip(' .!?')=='':
        referent = next((f['text'] for f in reversed(r.sourced_facts) if not f['correction'] and
                         f['turn'] < len(messages)-1 and f['status'] in ('current','corrected')), '')
        r.object = referent or ''
    constraints = dict(excluded=list(r.ruled_out), limits=list(r.limits))
    duration = DURATION.search(ask)
    if duration and re.search(r'\b(?:plan|schedule|agenda|timetable|itinerary)\b', ask, re.I):
        r.action, r.deliverable = 'plan', 'ordered steps'
    if duration and r.deliverable == 'ordered steps':
        constraints['minutes'] = int(duration[1])
    from . import output_contract
    shape_contract = output_contract.read(last)
    if shape_contract:
        constraints['format'] = shape_contract['kind']
    from . import goal_frame
    count = goal_frame._requested(messages)
    if count:
        constraints['items'] = count
    if re.search(r'\b(?:one|single|1) sentence\b',last,re.I):
        constraints['sentences'] = 1
    if re.search(r'\b(?:no|without|do not ask|don.t ask) (?:any )?questions?\b', last,re.I):
        constraints['no_questions'] = True
    r.hard_constraints = constraints
    from .request_clauses import compile_evidence
    from .message_tasks import Task, decision_request, read as read_tasks, read_message
    evidence = compile_evidence(messages)
    r.choice_frame = evidence
    if evidence.reported_choice and r.action == 'decide':
        r.act, r.action, r.deliverable = 'fact', 'explain', 'explanation'
    r.draft_record = read_message(messages, evidence.clauses)
    r.tasks = read_tasks(messages, r.sourced_facts, r.options, Task(r.action, r.object, (r.deliverable,)),
                         evidence=evidence, draft_record=r.draft_record)
    if len(r.tasks) == 1 and r.tasks[0].plan is not None:
        r.action, r.deliverable = 'plan', 'ordered steps'
        r.object = r.tasks[0].object
        r.options = []
    if len(r.tasks) == 1 and r.tasks[0].action in ('plan', 'explain'):
        from dataclasses import replace
        required = ('goal', 'duration') if constraints.get('minutes') else ('subject',)
        r.tasks = (replace(r.tasks[0], requires=required),)
    if any(task.action == 'decide' for task in r.tasks):
        bounds = choice_constraints(r.sourced_facts)
        bounds.update(evidence.limits)
        r.choice_sources = evidence.sources
        r.hard_constraints['choice'] = bounds
        choice = next((task for task in r.tasks if task.action == 'decide' and task.options), None)
        if choice:
            if r.tasks[0] is choice:
                r.act, r.action, r.object = 'choose', 'decide', choice.object
                r.deliverable, r.options = 'selected option and reason', list(choice.options)
            r.decision_facts = {name: values for name, (_, values) in evidence.options.items()}
            r.decision = decision_request(choice, r)
            from dataclasses import replace
            needs = ('named options',) + tuple(field for field in r.decision.limits if not field.endswith('_exclusive'))
            r.tasks = tuple(replace(task, requires=needs) if task is choice else task for task in r.tasks)
    return r


from contextvars import ContextVar

# Restricted to the active response so rewritten proposals cannot change its request.
turn_reading = ContextVar('turn_reading', default=None)


def reading_key(messages):
    return tuple((m.get('role'), m.get('content')) for m in messages)


def read(messages):
    bound = turn_reading.get()
    if bound and bound[0] == reading_key(messages):
        return bound[1]
    users = [m['content'] for m in messages if m.get('role') == 'user' and isinstance(m.get('content'), str)]
    if not users:
        return Reading()
    last = users[-1].strip()
    earlier = ' '.join(users[-3:-1])
    r = Reading()
    sents = _sentences(last)
    asks = [s for s in sents if _is_ask(s)]
    ask = asks[-1] if asks else ''
    r.ask = ask
    # the earlier turn is part of the situation when this one is short or points back to it ("Pick one", "hold it")
    back = re.search(r"(?i)\b(?:it|that|this|them|those|these|one|both|either)\b", ask or '')
    r.facts = [s for s in sents if s is not ask] + ([earlier] if earlier and (len(last.split()) < 12 or back) else [])
    if not ask:
        r.act = 'share'
        r.goal = last
    else:
        # the options may sit in the sentence before the question: "I can't decide between X and Y. Thoughts?", or in
        # the turn before when this one only asks to choose ("Pick one and tell me why", "recommend where to hold it")
        pool = [ask] + [x for x in reversed(sents) if x is not ask]
        if earlier and re.search(r"(?i)\b(?:pick|choose|which|where|recommend|decide|go with|better|either|one)\b", ask):
            pool += list(reversed(_sentences(earlier)))
        for s in pool:
            opts = _options(s)
            if opts:
                r.act, r.options = 'choose', opts
                break
        if r.act == 'share':
            r.act = _act(ask)
            # "Write a short text I can send", "Draft a quick text to my landlord": a message for someone
            if r.act != 'decide' and _imperative(ask) and _asks_message(ask, last + ' ' + earlier):
                r.act = 'wording'
        r.goal = _goal(ask, r.act)
    # "Menu ideas?", "Any advice?" after the situation: the few words asked for, about the situation
    if ask and len(content(r.goal)) <= 1 and len(sents) > 1 and not BARE_ASK.match(ask):
        situation = ' '.join(s for s in sents if s is not ask)
        if content(r.goal):
            r.about = situation                        # "What should I tell her?": the goal stays, the story is apart
        else:
            r.goal = situation
    # "Ideas?", "What can we do?" after a problem: the goal is the problem
    if (not content(r.goal) or BARE_ASK.match(ask or '')) and len(sents) > 1:
        trouble = [s for s in sents if s is not ask and TROUBLE.search(s)] or [s for s in sents if s is not ask]
        r.goal = ' '.join(trouble[-2:])
        if r.act in ('fact', 'share'):
            r.act = 'how'
    if r.act == 'decide' and len(content(r.goal)) < 2:
        thing = _resolve_it(ask, earlier or ' '.join(sents[:-1]))
        if thing:
            r.thing = thing
            # "Should we take it?" about a puppy: "take the puppy", a sentence that can be asked again
            if re.search(r"(?i)\b(?:it|them|this|that)\b", r.goal):
                r.goal = re.sub(r"(?i)\b(?:it|them|this|that)\b", 'the ' + thing, r.goal, count=1)
    whole = ' '.join(users[-3:])
    r.people = _people(whole)
    for x, sign, at in _feelings(last + ' ' + earlier, r.people):
        # the feeling belongs to the nearest person named before it, else to the only person
        owner = None
        for p, info in r.people.items():
            idx = whole.lower().find(p)
            if idx != -1 and idx <= at + len(whole) - len(last + ' ' + earlier):
                owner = p
        owner = owner or (next(iter(r.people)) if r.people else 'you')
        info = r.people.setdefault(owner, dict(pronoun=('you', 'you'), likes=[], dislikes=[], at=-1))
        (info['likes'] if sign > 0 else info['dislikes']).append(x)
    r.ruled_out, r.limits = _limits(last + ' ' + earlier, r.people)
    r.ruled_out = [w for w in r.ruled_out if w.lower() not in STOP | META and len(w) > 2 and not w.lower().endswith('ing')]
    # "bring it up", "keep them short": the goal names its thing in the sentence before
    if re.search(r"(?i)\b(?:it|them|this|that)\b", r.goal) and r.facts:
        nouns = [w for w in content(r.facts[0]) if pos(w) == 'noun' and w not in r.people] or \
                [w for w in content(r.facts[0]) if w not in r.people]
        r.thing = r.thing or ' '.join(nouns[:3])
    # the goal's own words: not the people, not what is ruled out or disliked ("who hates mushrooms" is a limit on the
    # answer, not its subject), not verbs that only carry another verb ("keep procrastinating", "try to")
    try:
        from .understand import GENERIC_VERBS
    except Exception:
        GENERIC_VERBS = set()
    unwanted = {stem(w) for w in r.ruled_out} | {stem(w) for i in r.people.values() for d in i['dislikes'] for w in content(d)}
    goal_words = content(r.goal) + content(r.thing)
    if len(content(r.goal)) <= 2:
        goal_words += content(r.about)                 # a short ask is about its situation
    # a person word that describes another ("a vegetarian friend") says what the answer is about
    describers = {w for w, nxt in zip(goal_words, goal_words[1:]) if w in r.people and nxt in r.people}
    for d in describers:
        r.people.pop(d, None)
    focus = [w for w in goal_words if w not in r.people and stem(w) not in unwanted and w not in GENERIC_VERBS
             and (verb_base(w) or w) not in ('keep', 'get', 'bring', 'do', 'make', 'have', 'feel', 'plan', 'choose',
                                             'pick', 'find', 'decide', 'want', 'try', 'start', 'need', 'be', 'go')]
    seen = set()
    r.focus = [w for w in sorted(focus, key=lambda w: -rarity(w)) if not (stem(w) in seen or seen.add(stem(w)))]
    return _complete_reading(r, messages)


def _act(ask):
    low = ask.lower()
    if ASK_DECIDE.match(ask):
        return 'decide'
    verb = _goal_verb(ask)
    # "Help me plan a day out for my parents": the thing to make is a plan (its steps fit the people), not ideas
    # about what they like (dev diff, 10 December 2026: a day out got gift ideas built around museums)
    if verb and verb_base(verb) in ('plan', 'organize', 'organise', 'arrange', 'schedule') or \
            re.search(r"(?i)^\s*(?:please\s+)?(?:plan|organi[sz]e|arrange)\b|\b(?:a|the) plan for\b", ask):
        return 'plan'
    if re.search(r"(?i)\b(?:name|names|title|slogan|caption)\s+for\b", low) or re.search(r"(?i)\bthink of a (?:name|title)\b", low):
        return 'name'
    if re.search(r"(?i)\bwhat (?:should|could|can|do) (?:i|we) (?:say|write|text|put|tell)\b|\b(?:polite|nice|kind|gentle|tactful|"
                 r"good|best) way to (?:say|tell|ask|decline|refuse|turn down|bring|raise|reply|respond|thank|apologi[sz]e|"
                 r"let)\b", low) or (verb and speech(verb) and re.search(r"(?i)\bhow (?:do|can|should|could) (?:i|we)\b|\bway to\b", low)):
        return 'wording'
    said = re.search(r"(?i)\b(?:thing|things|something|words?|line|message)\s+to\s+(?P<v>[a-z]+)\b", low)
    if said and speech(said['v']):
        return 'wording'                               # "a nice thing to write in a card", "something to say at ..."
    if ASK_HOW.search(ask):
        return 'how'
    if ASK_IDEAS.search(ask) or re.search(r"(?i)^\s*what (?:would|could|might|will) (?:make|be) (?:a|an|some|the|good)\b", ask):
        return 'ideas'
    if re.search(r"(?i)^\s*(?:i(?:'d| would) like to|i want to|i need to|i'm trying to|i am trying to)\b", ask):
        return 'how'
    if re.search(r"(?i)^\s*(?:i need|i want|i'm looking for|looking for)\s+(?:a|an|some|the)\b", ask):
        return 'ideas'
    if re.search(r"(?i)^\s*(?:help me|can you help me|could you help me)\b", ask):
        return 'ideas' if re.search(r"(?i)\b(?:plan|think of|pick|choose|find|come up)\b", low) else 'how'
    if TROUBLE.search(ask) or re.search(r"(?i)\bwhat am i doing wrong\b|\bwhat(?:'s| is) wrong\b", ask):
        return 'how'                                   # "My plants keep dying, what am I doing wrong?": a problem to sort
    if ASK_FACT.match(ask):
        return 'fact'
    return 'how' if ask.endswith('?') and re.match(r"(?i)\s*(?:can|could|would|will) you\b", ask) else 'ideas'


def _goal_verb(ask):
    m = re.search(r"(?i)\b(?:how (?:do|can|could|should|would|might) (?:i|we|you|one)|how to|way to|ways to|help me|"
                  r"want to|like to|need to|trying to|try to)\s+(?:\w+ly\s+)?(?P<v>[a-z]+)", ask)
    return m['v'].lower() if m else ''


@lru_cache(maxsize=4096)
def speech(verb):
    """True when the verb is a way of saying something to someone ('tell', 'thank', 'decline', 'bring it up'), from
    its meaning: its hypernyms reach communicate / express / convey / state / request."""
    for s in _senses(verb, 'verb', 3):
        layer, chain = list(s[5]), list(s[5])
        for _ in range(3):
            layer = [h2 for h in layer for x in _senses(h, 'verb', 1) for h2 in x[5]]
            chain += layer
        if any(re.match(r"(?:communicate|express|convey|state|inform|request|tell|say|refuse|thank|ask|reply)$", h)
               for h in chain):
            return True
        if re.search(r"(?i)\b(?:in words|express|say|tell|give thanks|turn down|refuse|show unwillingness)\b", s[1]):
            return True
    return False


def _goal(ask, act):
    """The thing asked for, in the person's words: what follows the asking words."""
    s = re.sub(r"(?i)^\s*(?:so|and|but|ok|okay|well|hi|hey)[, ]+", '', ask).rstrip(' ?!.')
    for rx in (r"(?i)\bhow (?:do|can|could|should|would|might|will) (?:i|we|you|one)\s+", r"(?i)\bhow to\s+",
               r"(?i)\b(?:what(?:'s| is| are)? (?:a |an |the |some )?(?:\w+ ){0,2}?(?:way|ways) to)\s+",
               r"(?i)\b(?:ideas|suggestions|tips|advice)\s+(?:for|on|about)\s+",
               r"(?i)\bgive me (?:a |an |some )?(?:\w+ )?(?:plan|list|idea|ideas|way|routine|schedule) (?:to|for)\s+",
               r"(?i)\b(?:what(?:'s| is| are)? )?(?:a |an |some )?(?:\w+ )?(?:thing|things|something) to\s+",
               r"(?i)\b(?:suggest|recommend|think of|come up with)\s+", r"(?i)\bhelp me\s+",
               r"(?i)\bwhat (?:could|should|can|might|would) (?:i|we)\s+",
               r"(?i)\b(?:i(?:'d| would) like to|i want to|i need to|i'm trying to|i need|i want|looking for)\s+",
               r"(?i)^\s*(?:should|shall) (?:i|we)\s+", r"(?i)^\s*is it (?:a good idea|worth|wise|smart\w*|sensible|better|ok|okay)\s+(?:to\s+)?",
               r"(?i)^\s*(?:can|could|would) you\s+(?:help me\s+|suggest\s+|recommend\s+|give me\s+)?"):
        m = re.search(rx, s)
        if m:
            return s[m.end():]
    return s


def restate(r):
    """The plain request, without the story around it: what to answer again when the first reply missed."""
    goal = r.goal.strip().rstrip('?.!')                # the people stay in: "my kids" is what the advice must fit
    # only a goal that stands as a sentence on its own can be asked again: "tell her" needs its story, and an "it"
    # nothing resolved points at nothing once the story is gone
    if len(content(goal)) <= 1 or r.about or (re.search(r"(?i)\b(?:it|them|this|that)\b", goal) and r.act != 'choose'):
        return ''
    first = (WORD.findall(goal) or [''])[0].lower()
    if r.act in ('ideas', 'name') and first and pos(first) == 'verb' and first not in ('name',):
        return f"How can I {goal}?"                    # "plan a budget for a wedding": a task, not a thing to suggest
    if r.act == 'choose' and r.options:
        return f"Which is better, {r.options[0]} or {r.options[1]}?"
    if r.act == 'decide':
        return f"Is it a good idea to {goal}?"
    if r.act in ('how', 'wording'):
        return f"How can I {goal}?"
    if r.act == 'plan':
        return f"Help me {goal}." if pos(first) == 'verb' else f"Help me plan {goal}."
    if r.act == 'name':
        return f"Suggest a name for {goal}."
    return f"Suggest {goal}." if goal else ''


def _near(word, text_words, text_stems):
    s = stem(word)
    if word in text_words or s in text_stems:
        return True
    if len(word) >= 6 and any(t[:5] == word[:5] for t in text_words if len(t) >= 5):
        return True
    for sense in _senses(word, None, 2):           # a synonym or the word's kind ("canine" for "dog", "pup" for "puppy")
        for x in list(sense[3]) + list(sense[5]):
            if ' ' not in x and len(x) > 2 and (x.lower() in text_words or stem(x) in text_stems):
                return True
    return False


def shape(r, reply):
    """Is the reply the kind of answer asked for?"""
    text = reply or ''
    low = text.lower()
    items = len(re.findall(r"(?m)^\s*(?:\d{1,2}[.)]|[-*•])\s+", text))
    if r.act == 'choose' and r.options:
        named = [o for o in r.options if any(_near(w, set(WORD.findall(low)), {stem(x) for x in WORD.findall(low)})
                                             for w in content(o)[:2] or [o])]
        # asked to choose, the reply must choose (or name the one thing still deciding it): naming both options in a
        # checklist is not an answer (retest, 10 December 2026: "weigh three things" passed as a choice)
        # a pick is an option named as what the reply chooses: "I'd go with X", "I'd take X", "I'd X" (a step), "X is
        # the better", "go for X" -- the option itself after (or before) the choosing words, not the word "pick"
        # anywhere (dev diff, 10 December 2026: a checklist passed because it said "pick the other")
        picked = False
        for o in r.options:
            head = re.escape((content(o) or [o.split()[0]])[0])
            if re.search(rf"(?i)\b(?:i'd|i would|i'll|i recommend|my pick is|go for|go with)\s+(?:\w+\s+){{0,3}}(?:the\s+|a\s+|an\s+)?"
                         rf"(?:\w+\s+){{0,2}}{head}", text) or \
                    re.search(rf"(?i)\b{head}\w*\b[^.?!\n]{{0,30}}\b(?:is|would be) (?:the )?(?:better|best|safer|wiser)\b", text):
                picked = True
        # or the one thing still deciding it, named from what was said
        blocker = re.search(r"(?i)\bthe deciding thing is what you said\b", text)
        return bool(named) and (picked or bool(blocker))
    if r.act == 'decide':
        return bool(re.search(r"(?i)\b(?:yes|no|i'd|i would|i wouldn't|worth|not worth|go for it|hold off|wait|lean|"
                              r"better to|don't|do it|skip|probably not|not yet|only if|probably|it depends on)\b", text))
    if r.act == 'wording':
        return bool(re.search(r"(?m)[\"“‘]|^\s*>|\bsay(?:ing)? something like\b|\btry:", text))
    if r.act == 'name':
        return items >= 3 or text.count(',') >= 3
    if r.act in ('ideas', 'how', 'plan'):
        return items >= 2 or len(re.findall(r"[.!?](?:\s|$)", text)) >= 3
    return True


_SAME = {'my': 'POSS', 'your': 'POSS', 'our': 'POSS', 'i': 'PRON', 'you': 'PRON', 'we': 'PRON', 'me': 'PRON', 'us': 'PRON',
         "i'm": 'PRONBE', "you're": 'PRONBE', "we're": 'PRONBE'}


def unechoed(r, reply):
    """The reply with every stretch of four or more words that repeats the person's own words blanked out ("If you
    want to tell for: your teenager wants a part-time job but has exams in spring, ..."). Repeating the request is not
    answering it, so the checks below look only at what the reply adds (retest trace, 10 December 2026: a study-tips
    reply that opened by echoing the question scored as covering the teenager, the job and the exams)."""
    text = reply or ''
    # The question asked back is the echo; the person's facts and the options are what a real answer must quote
    # ("because you usually train after work", "I'd go with a cheap gym close to work"), so only the asking sentence,
    # without its options, counts, and only a run of five words or more (dev diff, 10 December 2026: cutting every
    # four-word repeat of the facts turned good built answers into misses).
    said = r.ask
    # A prefatory restatement followed by unrelated advice is not evidence.
    # Preserve genuine uses of the same facts in a choice's rationale.
    if re.match(r"(?i)^if you (?:want|need) to [^:]{1,90}:", text):
        said += ' | ' + ' | '.join(r.facts)
    for o in r.options:
        said = re.sub(re.escape(o), ' | ', said, flags=re.I)

    def norm(w):
        lw = w.lower()
        return _SAME.get(lw, stem(lw))
    n = 5
    grams = set()
    for part in said.split('|'):
        mine = [norm(w) for w in WORD.findall(part)]
        grams |= {tuple(mine[i:i + n]) for i in range(len(mine) - n + 1)}
    if not grams:
        return text
    spans = [(m.start(), m.end(), norm(m.group(0))) for m in WORD.finditer(text)]
    cut = [False] * len(spans)
    for i in range(len(spans) - n + 1):
        if tuple(s[2] for s in spans[i:i + n]) in grams:
            for j in range(i, i + n):
                cut[j] = True
    out, last = [], 0
    for (a, b, _), c in zip(spans, cut):
        if c:
            out.append(text[last:a])
            last = b
    out.append(text[last:])
    return ''.join(out)


def cover(r, reply):
    """How much of the request a reply is about: its goal words and people found in it (or another word for them),
    rarer words counting more, in what the reply adds (its echo of the request does not count). Used to keep a
    second reply only when it is about more of the request."""
    import math
    words = set(w.lower() for w in WORD.findall(unechoed(r, reply)))
    stems = {stem(w) for w in words}
    asked = r.focus[:6] + [p for p in r.people if r.people[p].get('at', 0) >= 0]
    return sum(math.log(1 + rarity(w)) for w in asked if _near(w, words, stems))


def fits(r, reply):
    """What the reply misses against the reading: a list of short reasons, empty when it fits."""
    misses = []
    text = reply or ''
    # the request quoted back ("Laminate or carpet for a bedroom with a toddler and a dog: it comes down to ...") is
    # not the reply using it: judge the reply without the copied words
    text = unechoed(r, text)                           # any four words or more repeated from the request, reworded too
    words = set(w.lower() for w in WORD.findall(text))
    stems = {stem(w) for w in words}
    if r.act == 'share' or not text.strip():
        return misses
    if not shape(r, text):
        misses.append('shape')
    focus = r.focus[:6]
    if focus and not any(_near(w, words, stems) for w in focus):
        misses.append('goal')
    for p, info in r.people.items():
        if info.get('at', 0) < 0:
            continue
        # the person the request is about must be named in the reply (or another word for them): "they" alone fits
        # advice written for anyone, and "your plate" is advice for the asker, not their kids
        # only a person the request is about changing, helping or doing something for ("get my kids to eat", "help my
        # son", "a present for my sister", "my mum keeps ..."), not one only mentioned ("visit my parents")
        p_ = re.escape(p)
        acted = re.search(rf"(?i)\b(?:get|help|make|teach|stop|convince|encourage|persuade|motivate|calm|support|cheer up|"
                          rf"keep|for|thank|tell|ask)\s+(?:my|our|his|her|their|a|the)\s+(?:\w+\s+)?{p_}\b|"
                          rf"\b(?:my|our)\s+(?:\w+\s+)?{p_}\s+(?:keeps?|won't|doesn't|don't|refuses?|never|always|is|are|"
                          rf"has|wants?)\b", ' '.join([r.ask, r.goal] + list(r.facts)))
        third = {'he', 'him', 'his', 'she', 'her', 'they', 'them', 'their'} & words
        # "your plate", "your desk": advice for the reader; "your son" still speaks of the person
        for_reader = any(not is_person(w) for w in re.findall(r"(?i)\byour\s+([a-z]+)", text))
        # "she'll", "for her": the person's own he/she pronoun speaks of them whatever else is addressed to the reader
        # ("your worry"); only "they" is too general to count on its own
        own = set(info['pronoun']) & words if info['pronoun'][0] in ('he', 'she') else set()
        if acted and not _near(p, words, stems) and not own and not (third and not for_reader):
            misses.append(f'person:{p}')
        for like in info['likes']:
            if not any(_near(w, words, stems) for w in content(like)[:2]):
                misses.append(f'likes:{like}')
    if r.act in ('choose', 'decide'):
        # what the person said about their situation (other sentences, and "if my knees hurt", "with my two kids")
        # has to count in a choice: a reply that uses none of it was written for anyone
        try:
            from .reading_answer import _fact_lines
            facts = _fact_lines(r)
        except Exception:
            facts = r.facts
        option_words = {x for o in r.options for x in content(o)}
        said = [w for f in facts for w in content(f) if w not in option_words and w not in r.people]
        if said and not any(_near(w, words, stems) for w in said if rarity(w) > 100):
            misses.append('situation')
    # a reply that only repeats the request back ("I can't do this one reliably. You asked: ...") answers nothing
    if re.search(r"(?i)\byou asked:|\bi can't do this one\b|\bi don't have a reliable\b|\bi won't guess\b", text):
        misses.append('empty')
    return misses
