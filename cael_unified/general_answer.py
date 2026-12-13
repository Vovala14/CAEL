"""A general answer for everyday questions no hand-written class covers (dev loop 31, after round 10).

Thirty loops of per-subject classes did not carry over to new subjects, so this module is one general method:

1. Read the conversation: the topic words of every user turn weighed by rarity (document frequency in the local
   Stack Exchange index), the people and things involved ("your dad", "the puppy"), numbers and places, and the
   kind of question the last turn asks (how to, is it normal, is it worth it, is it allowed, what to look for...).
2. Recall: the local discussions (models/cael-open-chat-v1) whose titles share the conversation's rarest words.
   A discussion counts only if its title holds one of the anchor words and enough of the topic.
3. Extract: advice sentences from their answers and the advice phrases extracted earlier
   (models/cael-thinking-v2), kept only when they read as general advice (no anecdotes, links or forum talk)
   and share topic words with the conversation; near-duplicates and points already given are dropped.
4. Write: a frame for the question type (a decision, a normality check, a purchase, a rule...) built from the
   conversation's own details, the extracted points, and a short domain note (when to see a doctor or vet,
   where to get advice).

It replaces only weak replies ("Got it: ...", "I can't do this reliably") and replies that share no topic word with
the conversation. No neural network: counts, string rules and SQLite full-text search.
"""
from functools import lru_cache
import math
import re
import sqlite3

from .bundle import ROOT

OPEN = ROOT / 'models' / 'cael-open-chat-v1' / 'open.sqlite'
FIELDED = ROOT / 'models' / 'cael-open-chat-v1' / 'fielded.sqlite'
THINK = ROOT / 'models' / 'cael-thinking-v2' / 'knowledge.sqlite'
DOCS = 284914

STOP = set('''a an the and or but if so to of in on at for with about from by as into onto over under than then there here this that
these those it its it's is are was were be been being am do does did done doing have has had having can could should would will
shall may might must not no yes i me my mine myself we us our ours you your yours he him his she her hers they them their theirs
what how why when where which who whom whose very really quite just also too more most much many some any all every each still
ever never always keep keeps kept start started starts get gets got getting want wants wanted think thinking thought best way
ways new old thing things lot bit time times good idea normal worth allowed instead help helps change look looking prepare
handle need needs say says said make makes made know let one two three four five six seven eight nine ten year years month months
week weeks day days ago lately recently been since around even though anything something everything nothing someone everyone
anyone okay ok well like go going went come coming tell told try trying use used able because while after before again first
last next other another same own such only now today tonight what's where's it's i'm i've i'd we're we've they're he's she's
don't can't won't isn't aren't doesn't didn't take takes took give gives gave put puts feel feels felt seem seems seemed lot
hard easy too much enough sure maybe probably actually right wrong yet ever back off out up down away'''.split())

# Question types, checked in order against the last user turn.
QTYPES = [
    ('feel_ok', r"\b(?:am i|is it) (?:wrong|silly|stupid|unreasonable|selfish|bad|normal|okay|ok) (?:to|for me to) (?:be|feel)\b|"
                r"\bis it (?:okay|ok|normal|fine) (?:to|that i) feel\b|\bshould i (?:be|feel) (?:hurt|upset|angry|sad)\b"),
    ('blame', r"\bdid (?:i|we) do (?:something|anything) wrong\b|\bis (?:it|this|that) my fault\b|\bam i (?:to blame|overreacting|being "
              r"(?:unreasonable|silly|too sensitive))\b|\bwas i (?:wrong|rude|out of line)\b|\bis it something i did\b"),
    ('allowed', r"\b(?:is|are) (?:that|this|it|they|he|she) (?:allowed|legal|lawful|ok(?:ay)? legally)\b|\bcan (?:they|he|she|my \w+) (?:legally|just) |\ballowed to\b|\bis (?:that|this|it) legal\b|"
                r"\bcan (?:they|he|she|my \w+) (?:do|ask|charge|make|put|raise|increase|keep|refuse|evict|stop) (?:that|this|it|me|us)\b"),
    ('worry', r"\bshould (?:i|we) (?:be )?(?:worr(?:y|ied)|concerned)\b|\bis (?:this|that|it) something to worry about\b|"
              r"\bis (?:this|that|it) (?:serious|dangerous|a worry|worrying)\b|\bdo (?:i|we) need to worry\b"),
    ('too_late', r"\bam i too old\b|\b(?:is it|it's) too late\b|\btoo old (?:for|to)\b|\bat my age\b"),
    ('practical', r"\bis (?:it|that|this) (?:practical|realistic|feasible|doable|sensible|workable)\b|\bwould (?:it|that) work\b"),
    ('safe', r"\b(?:is|are) (?:it|this|that|they|he|she) (?:still )?safe\b|\bsafe to (?:eat|drink|use|drive|take|leave|go)\b|"
             r"\bis it ok(?:ay)? to (?:eat|drink|drive)\b"),
    ('normal', r"\bis (?:this|that|it) (?:normal|common|usual|typical|ok|okay|fine)\b"),
    ('worth', r"\b(?:is|are) (?:it|that|this|they) (?:worth|a good investment)\b|\bworth it\b|\bworth (?:the|doing|getting|buying)\b"),
    ('too_much', r"\b(?:is|was) (?:that|this|it) too (?:much|far|long|many|often|big|expensive)\b|\btoo much\b"),
    ('too_hard', r"\b(?:is|was) (?:that|this|it) too (?:hard|difficult|ambitious)\b|\btoo (?:hard|difficult) for\b|\b(?:is|how) (?:it|that) (?:hard|difficult)\b|\bcan a beginner\b"),
    ('look_for', r"\bwhat (?:should|do) (?:i|we) look for\b|\bwhat to look for\b|\bwhich (?:one|kind|type|model|brand) should\b|\bwhat (?:kind|type|size) should (?:i|we) (?:get|buy)\b"),
    ('where', r"^where(?! (?:do|should|can) (?:i|we) (?:start|begin)\b)(?:'s| is| are| should| do| can| would)?\b|\bwhere(?:'s| is) (?:best|the best)\b|\bbest (?:place|places|spot|spots|area)\b"),
    ('instead', r"\b(?:do|try|use|have) instead\b|\binstead\?|\bwhat (?:else|other) (?:can|could|should)\b|\balternatives?\b|"
                r"\b(?:other|any other) options\b|\banything else (?:i|we) can\b"),
    ('decide', r"^(?:should|shall) (?:i|we)\b|\ba (?:good|bad) idea\b|\bwould (?:it|that) be (?:a )?(?:good|bad|wise|mistake)\b|\bam i (?:right|wrong)\b|\bdo (?:i|we) have to\b"),
    ('expect', r"\bwhat (?:should|can|do) (?:i|we) expect\b|\bwhat (?:is|will) it (?:be )?like\b"),
    ('how', r"^how (?:do|can|should|would|could|to|might|much|long|often)\b|\bwhat (?:can|could|should|would) (?:help|i do|we do|he do|she do|they do|i try|we try|i change|he change|she change)\b|\bwhat helps\b|\bany (?:tips|advice|ideas)\b|\bwhat(?:'s| is) the best way\b|\bwhat (?:should|can|could) (?:he|she|they|i|we) (?:change|eat|avoid|do|try|say)\b|\bwhere do (?:i|we) start\b|\bwhat do (?:i|we) do\b|\bwhat (?:to|now)\b|"
            r"\bwhat are (?:my|our|his|her|their) (?:rights|options)\b|\bwhat (?:rights|options) do (?:i|we) have\b"),
    # a yes/no question about what happened ("Did they block me?", "Has it gone off?"): answered with what usually
    # explains it, never as a recall question about the chat
    ('whether', r"^(?:did|do|does|has|have|was|were|could|would|will) (?:they|he|she|it|someone|my|the|i|we)\b.*\?\s*$"),
]

DOMAINS = {
    'health': r"\b(?:pain|ache|aches|aching|hurt|hurts|sore|bleed|bleeding|crack|cracked|rash|skin|eczema|hay fever|allerg\w*|hair|blood pressure|diagnosed|doctor|gp|symptom|"
              r"sleep|insomnia|waking|tired|dementia|diabetes|cholesterol|weight|diet|sugar|eating|anxious|anxiety|stress|stressed|"
              r"headache|cough|injury|knee|back|heart|medication|tablets)\b",
    'child': r"\b(?:toddler|baby|son|daughter|kids?|children|child|teen|teenager|teenage|boy|girl|nursery|school|homework)\b",
    'pet': r"\b(?:dog|dogs|puppy|cat|cats|kitten|pet|pets|crate|vet|rabbit|hamster|horse)\b",
    'home': r"\b(?:washing machine|dishwasher|fridge|boiler|oven|house|home|flat|roof|kitchen|garden|solar|heating|leak|leaking|damp|mould)\b",
    'money': r"\b(?:money|budget|save|saving|savings|debt|loan|mortgage|pension|salary|pay|cost|costs|price|bills?)\b",
    'work': r"\b(?:job|work|boss|manager|colleague|commute|office|career|interview|promotion|salary)\b",
    'travel': r"\b(?:trip|travel|holiday|flight|hotel|visit|tour|abroad)\b",
    'housing': r"\b(?:landlord|tenant|tenancy|lease|rent|rented|renting|deposit|flat|letting)\b",
    'people': r"\b(?:friend|friends|partner|husband|wife|boyfriend|girlfriend|sister|brother|mum|mom|dad|father|mother|grandmother|"
              r"grandfather|grandma|grandad|neighbour|neighbor|family|godparent|in-laws?)\b",
}

AFTER = {   # a short, generally true note by domain, added after the points
    'health': "If it gets worse, doesn't improve within a few weeks, or comes with anything alarming, it's worth seeing a doctor or pharmacist.",
    'pet': "If it carries on or you notice anything else unusual (eating, energy, toilet habits), a vet or a qualified trainer can help.",
    'child': "Staying calm and consistent matters more than any one technique; children respond to what happens every time, not once.",
    'housing': "A free tenancy or housing advice service can tell you exactly where you stand where you live.",
}

ADVICE_START = re.compile(r"^(?:try|use|keep|make|give|put|start|avoid|don't|do not|never|always|consider|talk|ask|check|look|get|let|set|"
                          r"take|stay|wear|apply|moisturi[sz]e|limit|reduce|cut|eat|drink|practi[sc]e|go|find|choose|spend|plan|buy|read|"
                          r"learn|write|leave|ignore|reward|praise|stick|be|remember|focus|switch|turn|add|remove|replace|wash|dry|clean|"
                          r"cover|place|move|walk|play|teach|show|offer|encourage|build|break|book|compare|measure|test|aim|allow|"
                          r"expect|accept|wait|rest|sleep|breathe|exercise|lower|increase|swap|install|contact|call|visit|join|sign|"
                          r"keep|note|record|document|speak|explain|tell)\b", re.I)
ADVICE_MARK = re.compile(r"\b(?:you (?:should|can|could|might|need to|may want to|will want to|want to)|it(?:'s| is) (?:best|better|"
                         r"a good idea|worth|normal|common|important|usually|often)|it helps|helps to|the key is|most people|many people|"
                         r"usually|generally|typically|in most cases|a good (?:way|idea|rule)|the best (?:way|thing))\b", re.I)
BAD = re.compile(r"https?:|www\.|\.com\b|@|\b(?:answer|answers|question|questions|OP|edit|edited|upvote|downvote|comment|comments|"
                 r"this site|stack ?exchange|thread|post|posts|posted|link|linked|above|below|google|wikipedia|lol|imho|imo|"
                 r"disclaimer|source|sources|cite|citation|ianal|ymmv)\b|\?|\[|\]|\(\)|^(?:and|but|or|so|also|then|because|which|"
                 r"this|that|these|those|it|they|he|she)\b|:$", re.I)
FIRST = re.compile(r"\b(?:i|i'm|i've|i'd|i'll|me|my|mine|myself|we|we're|we've|our|us)\b", re.I)


def stem(w):
    w = w.lower().strip("'")
    w = re.sub(r"'s$", '', w)
    for suf, rep in (('ies', 'y'), ('ing', ''), ('ed', ''), ('es', ''), ('s', '')):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[:-len(suf)] + rep
    return w


def words(text):
    return [w for w in re.findall(r"[a-z][a-z'-]*[a-z]", (text or '').lower()) if w not in STOP and len(w) > 2]


@lru_cache(maxsize=1)
def _open():
    return sqlite3.connect(f'file:{OPEN}?mode=ro', uri=True, check_same_thread=False) if OPEN.exists() else None


@lru_cache(maxsize=1)
def _fielded():
    return sqlite3.connect(f'file:{FIELDED}?mode=ro', uri=True, check_same_thread=False) if FIELDED.exists() else None


@lru_cache(maxsize=1)
def _think():
    return sqlite3.connect(f'file:{THINK}?mode=ro', uri=True, check_same_thread=False) if THINK.exists() else None


@lru_cache(maxsize=20000)
def idf(word):
    conn = _fielded()
    if conn is None:
        return 3.0
    row = conn.execute('select title, body from wdf where word = ?', (word.lower(),)).fetchone()
    if not row:
        return 6.0 if len(word) > 3 else 2.0   # unseen: rare (or a typo)
    df = (row[0] or 0) * 3 + (row[1] or 0)
    return max(0.0, math.log(DOCS / (df + 1)))


# ---------------------------------------------------------------- reading the conversation

def user_turns(messages):
    return [m['content'] for m in messages if isinstance(m, dict) and m.get('role') == 'user' and isinstance(m.get('content'), str)]


def said(messages):
    return [m['content'] for m in messages if isinstance(m, dict) and m.get('role') == 'assistant' and isinstance(m.get('content'), str)]


def qtype(text):
    parts = [x for x in re.split(r'(?<=[.!?])\s+', text.strip()) if x]
    asks = [x for x in parts if x.endswith('?')]
    t = (asks[-1] if asks else parts[-1] if parts else text).lower().strip()
    if not (t.endswith('?') or re.match(r"(?:how|what|where|which|should|is|are|can|could|would|do|does|any)\b", t)):
        return None
    for name, rx in QTYPES:
        if re.search(rx, t):
            return name
    return 'open' if t.endswith('?') else None


def domains(text):
    t = text.lower()
    return [d for d, rx in DOMAINS.items() if re.search(rx, t)]


DICT = ROOT / 'models' / 'cael-dictionary-wn30' / 'dictionary.sqlite'
NUMWORDS = set('one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen '
               'nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand half quarter'.split())


@lru_cache(maxsize=1)
def _dict():
    return sqlite3.connect(f'file:{DICT}?mode=ro', uri=True, check_same_thread=False) if DICT.exists() else None


@lru_cache(maxsize=20000)
def pos_weight(word):
    """Nouns carry a topic; verbs and adjectives less so (WordNet sense counts)."""
    if word in NUMWORDS or word.isdigit():
        return 0.0
    conn = _dict()
    if conn is None:
        return 0.8
    counts = {}
    for base in {word} | {b for (b,) in conn.execute('select base from form where form = ?', (word,))}:
        for pos, tagged in conn.execute('select pos, tagged from lemma where word = ?', (base,)):
            p = 'a' if pos in ('a', 's') else pos
            counts[p] = counts.get(p, 0) + (tagged or 0) + 1
    if not counts:
        return 0.8
    best = max(counts, key=counts.get)
    if word.endswith('ing') and 'v' in counts:
        return 0.8                                      # "hitting", "waking": the activity is the topic
    return {'n': 1.0, 'v': 0.55, 'a': 0.5, 'r': 0.3}.get(best, 0.8)


def topic(turns):
    """Weighted topic words: rarer words, nouns, and words from the first (situation) turn count more."""
    weights = {}
    for i, t in enumerate(turns):
        for w in words(t):
            s = stem(w)
            v = idf(w) * pos_weight(w) * (1.3 if i == 0 else 1.0)
            if v > weights.get(s, (0, ''))[0]:
                weights[s] = (v, w)
    return {s: v for s, (v, w) in weights.items()}, {s: w for s, (v, w) in weights.items()}


def who(turns):
    """The person or thing the conversation is about, in the second person ("your dad", "your puppy")."""
    for t in turns:
        m = re.search(r"\b(?:my|our) ((?:teenage |new |elderly |little |older |younger |baby |first |second )?"
                      r"(?:grandmother|grandfather|grandma|grandad|mum|mom|dad|father|mother|son|daughter|toddler|baby|kids|children|"
                      r"child|partner|husband|wife|friend|sister|brother|boss|manager|colleague|neighbours?|neighbors?|landlord|"
                      r"puppy|dog|cat|kitten|teen|teenager))\b", t, re.I)
        if m:
            return 'your ' + m.group(1).lower()
    return None


WORDNUM = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
           'eleven': 11, 'twelve': 12, 'fifteen': 15, 'twenty': 20, 'thirty': 30, 'forty': 40, 'forty-five': 45, 'sixty': 60, 'ninety': 90}


def commute_minutes(text):
    m = re.search(r"\b(\d+|[a-z-]+) (minutes?|mins?|hours?|hrs?)(?: each way| one way| either way)\b", text.lower())
    if not m:
        return None
    n = int(m.group(1)) if m.group(1).isdigit() else WORDNUM.get(m.group(1))
    if not n:
        return None
    return n * (60 if m.group(2).startswith('h') else 1)


def place(turns):
    for t in turns:
        m = re.search(r"\b(?:in|to|near|around) (?:the )?((?:north|south|east|west|north-east|north-west|south-east|south-west) of )?"
                      r"((?:[A-Z][a-z]+)(?: [A-Z][a-z]+)?)", t)
        if m and m.group(2) not in ('I', 'My', 'We', 'Our', 'The', 'It'):
            return ((m.group(1) or '') + m.group(2)).strip()
    return None


# ---------------------------------------------------------------- recall and extraction

def threads(weights, k=6):
    """Discussions whose titles share the conversation's rarest words."""
    conn = _open()
    if conn is None or not weights:
        return []
    terms = sorted(weights, key=lambda s: -weights[s])[:9]
    anchors = [s for s in terms[:3] if weights[s] >= 4.0] or terms[:1]
    query = ' OR '.join('"%s"*' % s.replace('"', '') for s in terms if len(s) >= 3)
    try:
        rows = conn.execute('select d.id, d.title, d.extra, d.answer, d.votes, d.site from idx join doc d on d.id = idx.rowid '
                            'where idx match ? order by bm25(idx, 3.0, 1.0) limit 60', (query,)).fetchall()
    except sqlite3.Error:
        return []
    top = sum(weights[s] for s in terms[:3]) or 1.0
    found = []
    convo = set(weights)
    for rid, title, extra, answer, votes, site in rows:
        if not answer or site in ('', 'academia', 'photo', 'music'):
            continue
        tstems = {stem(w) for w in re.findall(r"[a-z][a-z'-]*[a-z]", title.lower())}
        estems = {stem(w) for w in re.findall(r"[a-z][a-z'-]*[a-z]", (extra or '')[:600].lower())}
        if terms[0] not in tstems:
            continue                                    # the main topic word must be in the title
        if len(terms) > 1 and weights[terms[1]] >= 0.6 * weights[terms[0]] and terms[1] not in tstems and terms[1] not in estems:
            continue
        if foreign(tstems, convo):
            continue
        cover = sum(weights[s] for s in weights if s in tstems)
        body = sum(weights[s] for s in weights if s in estems and s not in tstems)
        score = cover / top + 0.25 * body / top + 0.02 * math.log1p(max(0, votes or 0))
        if cover / top >= 0.45:
            found.append((score, rid, title, answer, votes or 0))
    found.sort(key=lambda x: -x[0])
    return found[:k]


ENTITIES = {stem(w) for w in '''baby babies newborn infant toddler child children kid kids son daughter teen teenager boy girl student
students husband wife boyfriend girlfriend partner spouse mother father mom mum dad parent parents grandmother grandfather grandma
grandpa sister brother uncle aunt cousin friend friends roommate flatmate coworker colleague colleagues boss manager employer employee
interviewer recruiter landlord tenant neighbour neighbor customer client teacher doctor nurse dog dogs puppy cat cats kitten horse
rabbit bird fish hamster athlete athletes team player players band musician professor advisor supervisor phd thesis paper journal
car bike bicycle laptop computer phone camera guitar piano wedding funeral flight visa passport hotel airline'''.split()}
KIN = {stem(w) for w in 'son daughter kid kids child children boy girl teen teenager toddler baby'.split()}


def foreign(stems, convo):
    """True when a text is about someone or something the conversation never mentions (a newborn, a husband, a car)."""
    there = {s for s in convo if s in ENTITIES}
    for s in stems & ENTITIES:
        if s in convo:
            continue
        if s in KIN and there & KIN:
            continue                                     # "child" for "son", "kids" for "children"
        return True
    return False


def sentences(text):
    text = re.sub(r"\s+", ' ', re.sub(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+", '. ', text or ''))
    for s in re.split(r"(?<=[.!])\s+(?=[A-Z])", text):
        s = s.strip(' .-*')
        if 35 <= len(s) <= 200:
            yield s


def actions(title):
    conn = _think()
    if conn is None:
        return []
    out = []
    try:
        for (qid,) in conn.execute('select id from question where title = ? limit 2', (title,)):
            for action, reason, negative, weight in conn.execute(
                    'select action, reason, negative, weight from advice where question = ? order by weight desc limit 6', (qid,)):
                if action and 20 <= len(action) <= 160 and not negative:
                    out.append(action[0].upper() + action[1:].rstrip(' ,;') + '.')
    except sqlite3.Error:
        return []
    return out


def norm(s):
    return {stem(w) for w in words(s)}


def points(weights, found, avoid=(), limit=4):
    """Advice sentences from the recalled discussions, ranked by topic overlap and advice form."""
    cands = []
    seen_text = ' '.join(avoid).lower()
    anchors = sorted(weights, key=lambda s: -weights[s])[:3]
    convo = set(weights)
    for rank, (score, rid, title, answer, votes) in enumerate(found[:3]):
        pool = [(s, 'a') for s in actions(title)] + [(s, 's') for s in sentences(answer)]
        for s, kind in pool:
            st0 = norm(s)
            if not any(a in st0 for a in anchors) or foreign(st0, convo):
                continue
            if BAD.search(s) or FIRST.search(s) or re.search(r'["“”]', s) or s.count(',') > 4:
                continue
            if re.search(r"\b(?:husband|wife|boyfriend|girlfriend|op|asker|poster)\b", s, re.I):
                continue
            if not (ADVICE_START.match(s) or ADVICE_MARK.search(s)):
                continue
            st = norm(s)
            overlap = sum(weights.get(x, 0) for x in st)
            if overlap < 3.0:
                continue
            if len({x for x in st if weights.get(x, 0) >= 1.0}) < 2:
                continue                                # one shared word: "posters" for framing -> "pick up the posters in Berlin"
            val = overlap + (3 if ADVICE_START.match(s) else 1) + 2 * score - 0.6 * rank + (1 if kind == 'a' else 0)
            cands.append((val, s, st))
    cands.sort(key=lambda x: -x[0])
    chosen = []
    for val, s, st in cands:
        if any(len(st & c[2]) / max(1, len(st | c[2])) > 0.4 for c in chosen):
            continue
        if s.lower()[:50] in seen_text:
            continue
        chosen.append((val, s, st))
        if len(chosen) >= limit:
            break
    return [tidy(s) for _, s, _ in chosen]


FORUMS = re.compile(r"(?:reddit|quora|youtube|tiktok|facebook|instagram|twitter|x\.com|pinterest|wikipedia|amazon|ebay|stackexchange|"
                    r"stackoverflow|mumsnet|answers\.)", re.I)
PROMO = re.compile(r"[\"“”©™®]|\b(?:cookie|subscribe|newsletter|sign up|click|affiliate|privacy|advertis\w*|keep reading|read on|"
                   r"learn (?:how|more|about)|find out (?:how|more|why)|this (?:article|guide|post|page|blog|video|course|recipe)|"
                   r"in this|let's|we'll|you'll (?:learn|find|discover)|discover|our (?:guide|team|experts?|product|app)|"
                   r"download|shop|buy now|free trial|coupon|discount|sponsored|expert tips|step-by-step|ultimate|"
                   r"dermatologists? see|according to|study|studies|research(?:ers)?|survey|percent)\b|%", re.I)
QWORDS = {'how': 'how to', 'normal': 'is it normal', 'worth': 'is it worth it', 'too_much': 'too much', 'too_hard': 'for beginners',
          'look_for': 'what to look for when buying', 'where': 'best places', 'instead': 'alternatives ideas', 'decide': 'should I',
          'allowed': 'is it legal', 'expect': 'what to expect', 'open': '', 'statement': 'tips'}


def web_query(turns, weights, kind):
    terms = [_ for _ in sorted(weights, key=lambda s: -weights[s])[:5]]
    _, surface = topic(turns)
    ws = [surface.get(s, s) for s in terms]
    return (QWORDS.get(kind or 'statement', '') + ' ' + ' '.join(ws)).strip()


def web_points(turns, weights, kind, avoid=(), limit=4):
    """Advice sentences from the top public pages for the conversation (only when web search is on)."""
    import os
    if os.environ.get('CAEL_WEB_SEARCH', '1') == '0' or os.environ.get('CAEL_ONLINE', '1') == '0':
        return [], []
    try:
        from . import web_search
        results, _ = web_search.search(web_query(turns, weights, kind), exclude_wikipedia=True)
    except Exception:
        return [], []
    pages = [r for r in results if r.url.startswith('http') and not FORUMS.search(r.domain())][:3]
    convo = set(weights)
    anchors = sorted(weights, key=lambda s: -weights[s])[:3]
    cands = []
    used = []
    seen_text = ' '.join(avoid).lower()
    from concurrent.futures import ThreadPoolExecutor
    try:
        with ThreadPoolExecutor(3) as pool:
            texts = list(pool.map(lambda r: web_search.read_page(r.url).get('text', ''), pages))
    except Exception:
        return [], []
    for rank, (r, text) in enumerate(zip(pages, texts)):
        n = 0
        for line in (text or '').split('\n'):
            for s in sentences(line):
                st = norm(s)
                if BAD.search(s) or FIRST.search(s) or PROMO.search(s):
                    continue
                if not (ADVICE_START.match(s) or ADVICE_MARK.search(s)) or foreign(st, convo):
                    continue
                overlap = sum(weights.get(x, 0) for x in st)
                if not any(a in st for a in anchors) or re.match(r"[A-Z][a-z]+, ", s):
                    continue                             # must name a main topic word; "Crain, ..." is a quote tail
                cands.append((overlap + (3 if ADVICE_START.match(s) else 1) - 0.8 * rank, s, st, r))
                n += 1
    cands.sort(key=lambda x: -x[0])
    chosen = []
    for val, s, st, r in cands:
        if any(len(st & c[2]) / max(1, len(st | c[2])) > 0.4 for c in chosen) or s.lower()[:50] in seen_text:
            continue
        chosen.append((val, s, st, r))
        if r not in used:
            used.append(r)
        if len(chosen) >= limit:
            break
    return [tidy(s) for _, s, _, _ in chosen], used


def tidy(s):
    s = s.strip()
    s = re.sub(r"\s+([,.;:])", r'\1', s)
    s = s[0].upper() + s[1:]
    return s if s.endswith(('.', '!')) else s + '.'


# ---------------------------------------------------------------- category cards
# Advice that holds for a whole kind of everyday situation, not one subject: the knowledge cards (cards.py,
# cael_unified/cards/*.json). Each card needs its signals asserted in the conversation (who/what + what is happening),
# read through the scope automaton, so "my blinds aren't dusty any more" or "she said..." don't trigger advice.
from . import cards as _cards
from . import understand as _understand
from . import topic_cards as _topic_cards
import contextvars

# area-level (fallback) cards may only replace general chat and retrieval drafts: never memory answers ("you haven't told
# me"), notes ("Got it"), follow-ups about the last answer or exact skills
_FALLBACK_OK = contextvars.ContextVar('fallback_ok', default=True)
FALLBACK_ROUTES = re.compile(r"^chat/(?:reader|general|talk-converse|local-smalltalk|thinking|web-single|web-closest|web-not-found|"
                             r"core-open|open-retrieval|corpus|plus-view|problem|dialogue-advice|advice\w*|situation|everyday|support|"
                             r"general-answer\w*)$")


class _Cards:
    """cards.find, without area-level cards where they must not replace the draft."""
    @staticmethod
    def find(turns):
        c = _cards.find(turns)
        return None if c is not None and c.fallback and not _FALLBACK_OK.get() else c


_find_cards = _Cards()

AREA_DOMAINS = {'child': {'child', 'people'}, 'people': {'people', 'child', 'work'}, 'pet': {'pet'}, 'health': {'health'},
                'lifestyle': {'health'}, 'fitness': {'health'}, 'work': {'work', 'money'}, 'money': {'money', 'housing'},
                'home': {'home', 'housing'}, 'garden': {'home', 'housing'}, 'cleaning': {'home'}, 'food': {'home'},
                'travel': {'travel', 'child'}}


def schema_points(turns, avoid=()):
    """(card, points not yet said) for the first card that fits, or (None, [])."""
    card = _find_cards.find(turns)
    if card is None:
        return None, []
    seen = ' '.join(avoid).lower()
    return card, relevant_first([p for p in card.points if p.lower()[:40] not in seen], turns, card)


def detail_words(turns, card):
    """What the person said beyond the card's subject: "too spicy", "left out overnight" (not "curry", "blinds")."""
    allt = ' '.join(turns)
    subject = set()
    if card is not None and card.needs and card.needs[0] is not None:
        subject = {stem(w) for m in card.needs[0].finditer(allt) for w in words(m.group())}
    return norm(allt) - subject - {stem(w) for w in STOP} - {'my', 'i', 'it', 'is', 'do', 'can', 'how', 'what', 'should'}


def relevant_first(ps, turns, card=None, seen=''):
    """Points that share detail words with the conversation first ("too spicy" puts the spicy point first), then points
    not said yet, then card order."""
    said_ = detail_words(turns, card)
    if card is not None and card.urgent:
        seen = ''                                        # safety steps keep their order, even if said once already
    # a card of several "If X: ..." cases answers the case asked about: when the question names one case's condition,
    # the other cases (a gas leak, a carbon monoxide alarm) are left out rather than listed beside it
    asked = norm(' '.join(t for t in turns if isinstance(t, str))) if turns else set()
    conds = {i: re.match(r"(?i)\s*if\s+([^:]{3,160}?)(?::|,\s)", p) for i, p in enumerate(ps)}
    conditional = {i: norm(m[1]) for i, m in conds.items() if m}
    if len(conditional) >= 2 and asked:
        # only the words that set one case apart count ("smoke" vs "carbon monoxide"), not those every case shares ("alarm")
        from collections import Counter
        shared = Counter(w for words in conditional.values() for w in words)
        hit = {i for i, words in conditional.items() if {w for w in words if shared[w] == 1} & asked}
        if hit and len(hit) < len(conditional):
            ps = [p for i, p in enumerate(ps) if i not in conditional or i in hit]
    scored = [(-len(norm(p) & said_), bool(seen) and p.lower()[:40] in seen, i, p) for i, p in enumerate(ps)]
    ordered = [p for *_, p in sorted(scored)]
    return _cards.with_branch(card, ordered, turns) if card is not None else ordered


def schema_focus(turns):
    """The signal that put the conversation into a specific card (its first need), e.g. 'baby' for travelling with a baby."""
    card = _find_cards.find(turns)
    return card.focus if card else None



# ---------------------------------------------------------------- writing

def bullets(ps):
    return '\n'.join(f'- {p}' for p in ps)


# situations where "should I be worried?" deserves "get it checked", whatever the topic words say
RED_FLAGS = re.compile(r"(?i)\b(?:(?:repeat\w*|forget\w*|confus\w*|memory|getting lost|wander\w*)\b.{0,80}\b(?:grand\w*|mum|mom|dad|"
                       r"mother|father|8\d|9\d|7\d|elderly)|(?:grand\w*|mum|mom|dad|mother|father|elderly)\b.{0,80}\b(?:repeat\w*|"
                       r"forget\w*|confus\w*|memory|getting lost)|chest pain|blood in|lump|unexplained weight loss|fainted|"
                       r"lost consciousness|numb\w*|slurr\w*|can't breathe|short of breath|seizure|fit(?:s)? and|vomiting blood|"
                       r"black stools?|stopped eating|not eaten (?:for|in) (?:two|three|\d) days|lethargic|swollen (?:belly|tummy))\b")


def frame(kind, turns, ps, doms, subject):
    last = turns[-1]
    allt = ' '.join(turns)
    lines = []
    after = None
    for d in ('health', 'pet', 'child', 'housing'):
        if d in doms:
            after = AFTER[d]
            break
    if kind == 'feel_ok':
        feeling = re.search(r"\b(?:be|feel) (hurt|upset|angry|sad|disappointed|jealous|annoyed|anxious|lonely|left out)\b", last, re.I)
        lines.append(f"No, it's completely understandable to feel {feeling.group(1).lower() if feeling else 'that way'}. "
                     "Feelings aren't right or wrong; they tell you something mattered to you.")
        if ps:
            lines.append("If it helps:\n" + bullets(ps[:3]))
        else:
            lines.append("It can help to say how you feel, calmly and without blame, to the person involved; "
                         "they may not realise how it landed.")
        return '\n\n'.join(lines)
    if kind == 'blame':
        lines.append("Probably not, or at least not on purpose. People change how they behave for lots of reasons that have nothing to "
                     "do with you: a busy patch, stress, health, family or work. It's natural to wonder, but it's rarely the whole story.")
        if ps:
            lines.append("What you can do:\n" + bullets(ps[:4]))
        lines.append("If you think something you said might have landed badly, a short, honest \"if I upset you, I'm sorry\" costs little.")
        return '\n\n'.join(lines)
    if kind == 'worry' and RED_FLAGS.search(allt):
        # understood as a warning sign, not a everyday niggle: never open with "probably not"
        lines.append("It's worth taking seriously and getting checked, rather than waiting to see. It may well have a simple, "
                     "treatable cause, but a doctor (or vet) should look at it.")
        if ps:
            lines.append("Meanwhile:\n" + bullets(ps[:3]))
        lines.append("Get help urgently if it comes on suddenly or with confusion, weakness, chest pain, trouble breathing or a "
                     "severe headache.")
        return '\n\n'.join(lines)
    if kind == 'worry':
        lines.append("Probably not, from what you've described: this is common and usually settles with simple steps.")
        if ps:
            lines.append("What tends to help:\n" + bullets(ps[:4]))
        lines.append(AFTER['health'] if 'health' in doms else AFTER['pet'] if 'pet' in doms else
                     "Get it checked if it's sudden, severe, getting worse, or not settling after a few weeks.")
        if 'health' in doms:
            lines.append("Get help urgently for anything severe or sudden, such as numbness, weakness, a high fever or trouble breathing.")
        return '\n\n'.join(lines)
    if kind == 'too_late':
        age = re.search(r"\b(?:i'm|i am|aged?) (\d{2})\b|^(\d{2})\b", allt, re.I)
        age = age and (age[1] or age[2])
        lines.append(f"No, not at all{' at ' + age if age else ''}. Plenty of people start this later in life and do really well; "
                     "what matters is starting gently and keeping at it, not when you begin.")
        if ps:
            lines.append("A few things that help:\n" + bullets(ps[:4]))
        if 'health' in doms or re.search(r"\b(?:run\w*|swim\w*|gym|exercise|fitness|sport)\b", allt, re.I):
            lines.append("If you have a health condition or haven't exercised for a long time, a quick check with your GP first is sensible.")
        return '\n\n'.join(lines)
    if kind == 'practical':
        lines.append("It can be, but it depends on your situation. The things that decide it:")
        weigh = list(ps[:3])
        if re.search(r"\b(?:hill|hills|steep)\b", allt, re.I):
            weigh.append("Hills: an electric-assist (e-bike) version makes steep hills manageable, especially with a load.")
        if re.search(r"\b(?:no driveway|flat|parking|charg\w*)\b", allt, re.I):
            weigh.append("Charging or storage at home: without it you depend on public options, which costs more time and money.")
        if re.search(r"\b(?:buy\w*|get(?:ting)? a|bike|car|van|e-?bike|scooter|heat pump|solar|hot tub|dog|puppy|lease)\b", allt, re.I):
            weigh += ["How often and how far you'd really use it, week to week.",
                      "The total cost against what you use now, including running costs and upkeep.",
                      "Try it first if you can: a rental, test ride or trial week shows quickly whether it fits your life."]
        elif not weigh:
            return None                                  # "is that realistic?" about a goal: no purchase checklist
        lines.append(bullets(weigh[:5]))
        return '\n\n'.join(lines)
    if kind == 'allowed' and re.search(r"\b(?:park\w*|driveway|gate|bins?|access|block\w*)\b", allt, re.I):
        lines.append("Usually not, if it stops you getting in or out. Blocking someone's driveway or gate is generally not allowed, "
                     "and the council (or sometimes the police) can act on obstructed access or bins left on the pavement.")
        lines.append("What to do:\n" + bullets(ps[:2] + ["Keep a record with dates and photos.",
                                                        "If asking hasn't worked, put it in a short, polite note.",
                                                        "Then contact the council; a mediation service can help if things get tense."]))
        return '\n\n'.join(lines)
    if kind == 'allowed' and not re.search(r"\b(?:enter\w*|come in|came in|let (?:himself|herself|themselves) in|"
                                           r"without (?:telling|asking|notice|permission)|key|inspect\w*|visit\w*)\b", allt, re.I) and ps:
        # a rule question about a problem a card covers (mould in a rented flat): where people usually stand, from the card
        duty = sorted(ps, key=lambda p: not re.search(r"(?i)\b(?:landlord|must|legal|law|rights?|council|report|entitled)\b", p))
        lines.append("It depends on the rules where you live, but here's where you usually stand:")
        lines.append(bullets(duty[:4]))
        lines.append("A free advice service (Citizens Advice or a local housing or legal advice centre) can tell you exactly what applies to you.")
        return '\n\n'.join(lines)
    if kind == 'allowed':
        lines.append("It depends on the rules where you live and on any agreement you signed, but in many places the answer is no: "
                     "the other side usually has to give notice or get permission first.")
        if 'housing' in doms or re.search(r'\blandlord\b', allt, re.I):
            lines.append("For a rented home, most places require the landlord to give written notice (often at least 24 hours) "
                         "and to come at a reasonable time, except in a genuine emergency.")
        lines.append("What to do:\n" + bullets(ps[:2] + ["Keep a record: dates, what was moved, photos.",
                                                        "Raise it in writing, calmly, and ask for notice before any visit.",
                                                        "If it carries on, get free advice from a local housing or legal advice service."]))
        return '\n\n'.join(lines)
    if kind == 'safe' and ps:
        lines.append("Here's the safe answer:")
        lines.append(bullets(ps[:4]))
        lines.append("If in doubt, don't risk it, and ask a pharmacist, doctor or the relevant helpline.")
        return '\n\n'.join(lines)
    if kind == 'normal':
        head = "Quite often, yes."
        if subject:
            head = f"Quite often, yes, and it's one of the most common worries about {subject}."
        lines.append(head)
        if ps:
            lines.append("What tends to help:\n" + bullets(ps))
        lines.append("It's worth getting advice if it's sudden, severe, getting worse, or affecting sleep, eating, school or work.")
        return '\n\n'.join(lines)
    if kind == 'too_much':
        mins = commute_minutes(allt)
        if mins:
            day = mins * 2
            week = day * 5
            lines.append(f"It's a lot: {mins} minutes each way is {day // 60} hours{(' ' + str(day % 60) + ' minutes') if day % 60 else ''} "
                         f"a day, about {week // 60} hours a week, if you go in every day.")
            lines.append("Whether it's too much depends on:\n" + bullets(ps[:2] + [
                "How many days you'd actually travel: two or three days in the office feels very different from five.",
                "Whether the time is usable: on a train you can read or work; driving it is just lost time and tiredness.",
                "What the job gives you in return: pay after travel costs, career step, and how long you'd do it.",
                "What it takes from you: sleep, exercise, family time."]))
            lines.append("If you can, ask about remote days or flexible hours before you accept, and try the journey at rush hour once.")
            return '\n\n'.join(lines)
    if kind == 'too_hard':
        lines.append("No, it's very doable for a beginner, as long as you expect the first few attempts to be imperfect.")
        lines.append(("What helps:\n" + bullets(ps)) if ps else
                     "What helps: start with the simplest version, follow one reliable guide step by step, and change one thing at a time.")
        lines.append("Most people get a result they're happy with within a few tries.")
        return '\n\n'.join(lines)
    if kind == 'worth':
        where = place(turns)
        lines.append("It can be. It usually comes down to the upfront cost against what you save or gain each year, how long it "
                     "takes to pay back, and how long you'll keep it.")
        if ps:
            lines.append("Points people make:\n" + bullets(ps))
        if where:
            lines.append(f"Where you are matters ({where}), so use costs and figures for your own area rather than national averages, "
                         "and get two or three quotes.")
        else:
            lines.append("Get two or three quotes and work out the payback time with your own figures.")
        return '\n\n'.join(lines)
    if kind == 'look_for':
        lines.append("Things worth comparing:")
        lines.append(bullets(ps[:2] + ["Size or capacity that fits your space and how much you use it.",
                                      "Running costs: energy and water ratings matter more over ten years than the price.",
                                      "Reliability: reviews and how long the warranty is.",
                                      "Noise, and the features you'll actually use rather than the longest list."]))
        if re.search(r"\b(?:leak|leaking|broken|years old)\b", allt, re.I):
            lines.append("If the old one is leaking, turn off its water supply until the new one is in.")
        return '\n\n'.join(lines)
    if kind == 'decide':
        if not ps and 'people' not in doms and 'child' not in doms and 'pet' not in doms:
            return None
        lines.append("It depends on a few things, and there's no wrong answer.")
        weigh = list(ps[:3])
        if 'pet' in doms:
            weigh.append("How it would affect the animal you already have: its temperament, age and health matter most.")
            weigh.append("The extra time, space and cost, every day, for years.")
        elif 'people' in doms or 'child' in doms:
            weigh.append("What the other person expects or hopes for: ask them directly, it often turns out simpler than you fear.")
            weigh.append("How you feel about it honestly; say so once, kindly, before you decide anything.")
            weigh.append("It needn't be all or nothing: there's usually a middle way you can try first.")
        elif 'work' in doms:
            weigh.append("How it fits the rest of your life: hours, travel, stress and time for the people and things you care about.")
            weigh.append("Talk it through with someone who has done a similar move; they'll know the parts no job description mentions.")
        if not weigh:
            return None
        lines.append("Things to weigh:\n" + bullets(weigh))
        lines.append("A good test: if you imagine saying no, do you feel relief or regret?")
        if after:
            lines.append(after)
        return '\n\n'.join(lines)
    if not ps or (kind == 'open' and len(ps) < 2):
        return None
    if kind == 'where':
        lines.append("What people who know the area suggest:\n" + bullets(ps))
    elif kind == 'instead':
        lines.append("Some ideas:\n" + bullets(ps))
    elif kind == 'expect':
        lines.append("What to expect:\n" + bullets(ps))
    else:
        lead = ("It's hard to say for certain from here, but this is what usually explains it" if kind == 'whether'
                else "Here's what tends to help")
        lines.append(lead + ":\n" + bullets(ps))
    if after:
        lines.append(after)
    return '\n\n'.join(lines)


OPENING = re.compile(r"^(?:my|our|i|i'm|i've|we|we're|we've)\b", re.I)
PROBLEMISH = re.compile(r"\b(?:keeps?|won't|can't|cannot|doesn't|don't|isn't|crack|cracks|bleed|cries|crying|waking|wake|nervous|"
                        r"anxious|moody|snaps|hitting|hits|leaking|broken|diagnosed|struggl\w*|worried|stressed|hate|hates|problem|"
                        r"without telling)\b", re.I)


GOOD_NEWS = re.compile(r"(?i)\b(?:look(?:s)? (?:great|good|lovely|amazing|much better)|(?:all|finally) (?:sorted|done|fixed)|"
                       r"fixed (?:it|them)|sorted (?:it|them)|managed to|it worked|that worked|went well|passed|got the job|"
                       r"cleaned (?:it|them)|much better now|feel(?:ing)? better|so happy|really pleased|thrilled)\b")


def statement(turns, weights, found, avoid, doms, subject):
    """A reply to a statement turn: something useful on the topic rather than an echo."""
    last = turns[-1]
    ps, _ = web_points(turns, weights, None, avoid, limit=3)   # forum sentences read badly out of context here
    if len(ps) < 2:                                            # offline: advice for the category of problem, if one fits
        name, extra = schema_points(turns, avoid)
        ps = (ps + extra)[:2] if name else ps          # keep the rest for the question that usually follows
    first = len(turns) == 1
    card = _find_cards.find(turns)
    if card is not None and card.urgent and len(ps) >= 2:
        return "Please act on this straight away:\n\n" + bullets(relevant_first(list(card.points), turns, card)[:3])
    if PROBLEMISH.search(last) or re.search(r"\b(?:aren't|isn't|not working|hate|worse|again|twice|clipped|soggy|flood\w*)\b", last, re.I):
        open_ = "That sounds frustrating." if first else "That makes sense, and it's useful to know."
    elif first:
        open_ = "That's a big step." if re.search(r"\b(?:thinking about|thinking of|planning|want to|going to|coming to|offered|asked to)\b",
                                                  last, re.I) else "That's a common situation, and there's plenty you can do."
    else:
        open_ = "Thanks, that helps."
    if len(ps) == 1 and card is not None and not first:
        return f"{open_} One more thing that helps:\n\n- {ps[0]}\n\nTell me a bit more and I can be more specific."
    if len(ps) >= 2:
        return f"{open_} A couple of things that usually help:\n\n{bullets(ps)}\n\nTell me a bit more and I can be more specific."
    if first:
        return None
    # no fitting category: a short reflection and a question that moves things on, rather than repeating their words back
    if GOOD_NEWS.search(last) and not PROBLEMISH.search(last):
        return "That's good to hear. Nice when something finally comes together."
    if re.search(r"\b(?:offered|thinking (?:about|of)|deciding|choice|option|means|would mean)\b", ' '.join(turns), re.I):
        ask = "What's pulling you each way: what would you gain, and what worries you about it?"
    elif PROBLEMISH.search(' '.join(turns)):
        ask = "What have you tried so far, and what would a good outcome look like for you?"
    else:
        ask = "What would help most right now: some practical ideas, or talking it through?"
    return f"{open_} {ask}"


def repeats(response, avoid):
    """True when the candidate reply says again what an earlier assistant turn already said."""
    r = norm(response)
    if len(r) < 3:
        return False
    for a in avoid:
        b = norm(a)
        if b and len(r & b) / max(1, len(r | b)) >= 0.8:
            return True
    return False


STATEMENT_ROUTES = re.compile(r"^chat/(?:followup-noted|memory-talk-noted|ledger-reflection|dialogue-topic|memory-talk-plan|web-single|"
                              r"general|support|talk-converse|problem|beginner|advice-pattern|advice-schema|reader|local-smalltalk|swarm-personal-noted)$")
FILLER = re.compile(r"^(?:Got it: |Thanks, that helps me picture it|How are you feeling about it|Oh no, I am sorry to hear that\.|"
                    r"Tell me more about (?:that|it)\.?$)")


WEAK = re.compile(r"^chat/(?:followup-noted|guard-unsure|talk-unsure|team-last-resort|ledger-reflection|memory-talk-noted|"
                  r"dialogue-followup-clarify|context-memory|web-single|web-closest|plus-view|dialogue-slot|general|"
                  r"dialogue-topic|memory-talk-plan|open-retrieval|corpus|core-open|swarm-personal-noted)$")


PRONE = re.compile(r"^chat/(?:dialogue-advice|general$|problem$|thinking|advice|plus-view|web-single|web-closest|reader$|situation|support$|everyday)")


# routes whose replies are checked against what the conversation is about (exact skills, memory and comfort aren't)
# replies from retrieval-style modules (looked-up text, not written for this conversation) are checked against what the
# conversation is about; hand-written replies often say "it" instead of repeating the topic and are left alone
TOPIC_CHECKED = re.compile(r"^chat/(?:local-howto|thinking|web-single|web-closest|web-not-found|core-open|open-retrieval|corpus|"
                           r"plus-view)$")


def answers_topic(reply, turns):
    """True when a looked-up reply mentions most of the key words of the question: the subject and what's being asked
    about it ("give up sugar" needs more than the word "sugar")."""
    keys = _understand.key_words(turns, idf)
    if not keys:
        return True
    # words a reply only echoes from the question don't show it answers it ("Here is what helps if you want to check
    # whether a sofa will fit through the entryway: 1. Pick an activity you enjoy...")
    for t in turns:
        bit = re.sub(r"(?i)^\s*(?:how (?:do|can|could|should) (?:i|you|we)|can (?:i|you)|what (?:can|should) (?:i|you))\s+", '',
                     t.strip().rstrip('?.!'))
        if len(bit) > 15:
            reply = re.sub(re.escape(bit), ' ', reply, flags=re.I)
    low = reply.lower()
    stems = norm(reply)
    hits = sum(1 for k in keys if k in stems or k in low)
    return hits >= min(2, len(keys))


def off_topic(reply, weights):
    """True when a reply of some length shares no word at all with what the person said and doesn't open as a direct
    answer ("Yes, that's almost certainly it" answers "Could that be the cause?" without repeating its words)."""
    if len(reply) <= 80 or re.match(r"(?i)\s*(?:yes|no|not|probably|possibly|maybe|it(?:'s| is| can| could| depends)|that(?:'s| is)|"
                                    r"usually|often|quite|a (?:little|bit|lot))\b", reply):
        return False
    return not (norm(reply) & set(weights))


def urgent_check(messages, answer):
    """Last check on the finished reply: when the conversation fits a safety card ("the fire alarm keeps beeping", "I
    can smell gas") and the reply misses its act-now step, the safety steps replace it, whichever layer wrote the
    reply (VM test, 8 December 2026: a fire alarm got "check the plug and the warranty")."""
    if not isinstance(answer, dict) or not isinstance(answer.get('response'), str):
        return None
    turns = user_turns(messages) if isinstance(messages, list) and messages else []
    if not turns:
        return None
    from . import scope
    # only what is still the case: "dusted the smoke detector and stopped the false alarms" is solved (batch 5)
    from .smoke_state import ElectricalSmoke, equipment_reply
    electrical = ElectricalSmoke()
    hazards = _cards.active_hazards(turns, electrical)
    if not hazards:
        kept = equipment_reply(electrical, turns[-1])
        incident = getattr(electrical, 'incident', None)
        if kept is None and incident is not None and incident.electrical and incident.state == 'resolved' \
                and incident.source == 'equipment' and incident.sense == 'incident':
            # the smoke stopped: no emergency, but the thing that smoked has a fault (VM QA pass 12: a charger that smoked
            # once got the evacuation steps)
            return dict(route='chat/electrical-status', sources=[], electrical_status='stopped', response=(
                "Since the smoke has stopped, this isn't an emergency, but don't use it again. Unplug it (or switch it off at "
                "the wall) and let it cool somewhere it can't touch anything that burns. Something that has smoked has a "
                "fault, so replace it or have a qualified repairer check it before any further use. If smoke or a "
                "burning smell comes back, leave the room, keep the door shut and call the fire service."))
        return kept
    home = set(hazards) & {'gas', 'co', 'fire'}
    if home:
        steps = ["Get everyone outside now. Call local emergency services from a safe location and stay outside until responders say it is safe to return."]
        if 'gas' in home:
            steps.append("Avoid flames and leave electrical switches alone as you leave.")
        if 'co' in home:
            steps.append("Tell responders the carbon monoxide alarm is sounding.")
        incident = getattr(electrical, 'incident', None)
        if 'fire' in home and incident is not None and incident.source == 'cooking' and incident.flames:
            # a pan or oven fire: smothering it is the first step, and water makes burning oil explode
            steps.insert(0, "If it's a pan fire, turn off the heat and cover the pan with a lid or a damp tea towel; never use "
                            "water on it. If the flames don't go out straight away, leave.")
        if 'fire' in home and electrical.active:
            # smoke from something carrying current: cutting the power is the one step that stops it
            steps.insert(0, "If there are no flames and you can reach it on your way out, switch the power off at the fuse box or "
                            "breaker (or unplug it at the wall); never use water on it.")
        for other in hazards.keys() - home:
            card = next(c for c in _cards.deck() if c.id == other)
            steps.append(card.points[0])
        return dict(route='chat/general-answer-urgent', response=' '.join(steps), sources=[], hazards=list(hazards))
    card = next(c for c in _cards.deck() if c.id == next(iter(hazards)))
    if card is None or not card.urgent:
        return None
    resp = answer['response']
    if any(p[:40] in resp for p in card.points):
        return None
    ps = relevant_first(list(card.points), turns, card)[:3]
    if card.focus and re.search(card.focus, resp, re.I) and len(norm(resp) & (norm(ps[0]) - norm(' '.join(turns)) - {stem(w) for w in STOP})) >= 3:
        return None                                    # the step for this situation is already there, in other words
    # (a reply about plugs and warranties shares "switch", "open", "off" with the gas step but never names the alarm)
    return dict(response="Please act on this straight away:\n\n" + bullets(ps), route='chat/general-answer-urgent',
                replaced_route=answer.get('route'), sources=[], details=f'card {card.id}: safety steps the reply missed')


def reply(messages, route, response=''):
    turns = user_turns(messages) if isinstance(messages, list) and messages else []
    problem = bool(turns) and bool(PROBLEMISH.search(turns[-1]) or re.search(
        r"(?i)\b(?:toxic|terrified|scared|out of breath|offline|hurts?|pain\w*|sore|itch\w*|swollen|smells?|stinks?|broken|"
        r"stopped|leak\w*|ruin\w*|awful|terrible|nightmare|drives? me mad|got a \w+ on my)\b", turns[-1]))
    # a note ("Got it: you live in Bristol") stays for facts about you; a problem statement deserves an area-level answer
    ok = bool(FALLBACK_ROUTES.match(route or '') or ((route or '') == 'chat/followup-noted' and problem)) and \
        (not str(response or '').startswith('Got it') or problem)
    token = _FALLBACK_OK.set(ok)
    try:
        return _reply(messages, route, response)
    finally:
        _FALLBACK_OK.reset(token)


# drafts a topic card may replace: general chat, retrieval and "not sure" replies; never exact skills (arithmetic,
# code, memory, dates), comfort, or a note about the person
TOPIC_ROUTES = re.compile(r"^chat/(?:team-last-resort|talk-unsure|talk-converse|general|general-answer[\w-]*|thinking[\w-]*|explain[\w-]*|reader|"
                          r"local-smalltalk|local-howto|web-not-found|web-closest|web-single|corpus|core-open|open-retrieval|plus-view|"
                          r"evidence-missing|problem|dialogue-advice|dialogue-topic|advice[\w-]*|situation|everyday|swarm[\w-]*|beginner|"
                          r"task-tips)$")


MEMORY_Q = re.compile(r"(?i)\b(?:my|our|i|me)\b.{0,40}\b(?:born|birthday|birthplace|age|name|called|live|lives|from|job)\b|"
                      r"^\s*(?:where|when|what|which|who|how old)\b.{0,30}\b(?:my|our|i)\b")


def topic_answer(turns, route, response):
    """The facts a topic card knows that are closest to the question, when the draft is a general reply."""
    if not TOPIC_ROUTES.match(route or ''):
        return None
    last = turns[-1]
    card = _cards.find(turns)
    if card is not None and not card.fallback:
        return None                                      # someone's own situation: the advice card answers
    if MEMORY_Q.search(last):
        return None                                      # "What is my birthplace?" is a memory question
    context = ''
    if len(turns) > 1 and not _cards.PERSON.search(last):
        from .conversation_cards import CONTINUATION
        if CONTINUATION.search(last):
            context = ' '.join(turns[-3:-1])
    text, tid = _topic_cards.answer(last, context=context)
    if text is None:
        return None
    resp = str(response or '')
    topic = _topic_cards.by_id(tid)
    if (route or '').startswith('chat/explain') and (topic is None or not topic.rx.search(last) or (
            answers_topic(resp, turns) and not _topic_cards.relevant(topic, last)[1])):
        # an on-topic explanation stays unless the card is named and has something more specific ("why do stars
        # twinkle" is not about exoplanet transits, though their facts share "star" and "planet")
        return None
    from . import local_reference
    if topic is not None:
        sourced = local_reference.answer(topic, last)
        if sourced is not None:
            return sourced
    return dict(response=text, route='chat/topic-card', details=f'topic card {tid}: facts closest to the question')


def _reply(messages, route, response=''):
    if not isinstance(messages, list) or not messages:
        return None
    turns = user_turns(messages)
    if not turns or len(turns[-1]) > 300:
        return None
    last = turns[-1]
    known = topic_answer(turns, route, response)
    if known:
        return known
    weak = bool(WEAK.match(route or ''))
    if (route or '').startswith('chat/thinking-recipe') and not re.search(
            r"\b(?:cook|cooking|bake|baking|recipe|eat|dinner|lunch|breakfast|meal|dish|food|brew|brewing)\b", ' '.join(turns), re.I):
        weak = True                                     # "How do we prepare the house?" is not a recipe
    weights, _ = topic(turns)
    if not weights:
        return None
    resp = str(response or '')
    avoid = said(messages)
    kind = qtype(last)
    if re.match(r"^I(?: don't know|'m not sure): you didn't mention\b", resp) or (
            (route or '') == 'chat/evidence-missing' and kind and _find_cards.find(turns)):
        weak = True                                     # "What else can I try?" / "What are our rights?" are advice, not recall
    if (route or '').startswith('chat/picture') and not re.search(
            r"(?i)\b(?:draw\w*|picture|image|photo|paint\w*|sketch\w*|emoji|logo|illustrat\w*|portrait)\b", last):
        weak = True                                     # "Are there other options?" about hay fever is not an image request
    if (route or '') == 'chat/local-smalltalk' and FILLER.match(resp):
        weak = True
    if kind == 'decide' and not (route or '').startswith('chat/general-answer') and not re.search(
            r"(?i)\b(?:depends|weigh|worth|decid\w*|pros|cons|if you|yes|no|should|choice|option|consider|trade-?off|balance)\b", resp):
        weak = True                                     # "Should I take it?" answered with steps for a different problem
    if avoid and repeats(resp, avoid):
        weak = True                                     # never say the same thing twice in a row
    if (route or '') == 'chat/support' and re.match(r"(?i)I'm (?:so )?sorry", resp) and any(
            re.search(r"(?i)\bsorry (?:about|for) (?:your|the) loss\b|\bI'm (?:so )?sorry\b", a) for a in avoid):
        weak = True                                     # condolences once is enough; the next turn is about something else
    if kind in ('how', 'instead', 'open', None) and re.match(r"^chat/(?:advice|dialogue-advice|advice-pattern|advice-schema|beginner|task-tips|problem|thinking)$",
                                                           route or ''):
        focus = schema_focus(turns)
        if focus and not re.search(focus, resp, re.I):
            weak = True                                 # tips for a long flight that never mention the baby the person asked about
    if kind in ('allowed', 'worry', 'too_late', 'practical', 'blame', 'feel_ok') and not (route or '').startswith('chat/general-answer') and not re.match(
            r"(?i)\s*(?:yes|no|not|probably|usually|it (?:is|isn't|can|depends)|it's|that's|generally|in most)\b", resp):
        weak = True                                     # a yes/no question needs a direct answer first, not a list on something else
    card = _find_cards.find(turns)
    if kind == 'whether' and (card is None or card.generic):
        kind = None                                     # only answer "did they...?" when a specific card knows the situation
    urgent = bool(card is not None and card.urgent and not (route or '').startswith('chat/general-answer')
                  and len(norm(resp) & (norm(card.points[0]) - {stem(w) for w in STOP})) < 3)   # misses the act-now step
    if urgent:
        weak = True                                     # "I can smell gas" needs what to do now, not "how long has it been like this?"
    if card is not None and card.area == 'health' and (route or '') == 'chat/reader' and re.search(
            r"(?i)\b(?:what made you|are you happy with|go for it|enjoying it|how's it going with)\b", resp):
        weak = True                                     # "I've got a verruca" is a symptom, not something I chose and might enjoy
    # drift: a statement that adds a detail about the card's problem ("it started after I hit a pothole", for a shaking
    # steering wheel) answered about something else (a head bump)
    drift = bool(kind is None and card is not None and card.tier == 0 and card.focus and 'cope' not in card.goal
                 and not (route or '').startswith('chat/general-answer') and not re.search(card.focus, resp, re.I)
                 and detail_words([last], card) & norm(' '.join(card.points)))
    if drift:
        weak = True
    # read the whole question first: an answer that never mentions what the conversation is about (its key words) was
    # written for a different question ("start a podcast" answered with a quote about a podcast's tagline, "give up
    # sugar" with the types of sugar)
    misread = bool(TOPIC_CHECKED.match(route or '') and len(resp) > 80 and not re.match(r"(?i)\s*(?:yes|no)\b", resp)
                   and not answers_topic(resp, turns))
    if misread:
        weak = True
    if card is not None and card.verdict and kind in ('decide', 'safe', 'allowed', 'worth', 'worry', 'normal') \
            and not (route or '').startswith('chat/general-answer'):
        return dict(response=card.verdict + '\n\n' + bullets(card.points[:3]), route=f'chat/general-answer-{kind}',
                    details=f'card {card.id}: fixed answer to a yes/no question')
    if not weak and not (PRONE.match(route or '') and off_topic(resp, weights)):
        return None
    doms = domains(' '.join(turns))
    if card is not None and not card.generic:
        doms = [d for d in doms if d in AREA_DOMAINS.get(card.area, set())]   # glitter on the rug: a cleaning answer, not a parenting note
    subject = who(turns)
    if misread and (card is None or card.generic):
        # If the user moved on, declining an earlier question is another off-topic answer.
        if last.rstrip().endswith('?'):
            text = f'I don’t have a reliable answer to “{last.strip()}” yet.'
        else:
            about = _understand.restate(turns)
            text = (f"Just to check I've understood: this is about how {about}. I don't have reliable advice "
                    "on that yet, and I'd rather not guess. What's the main thing you'd like to work out?")
        return dict(response=text, route='chat/general-answer-understood',
                    details=f'misread: the draft never mentioned {_understand.key_words(turns, idf)}')
    found = threads(weights)
    if kind is None:
        if not weak or not (STATEMENT_ROUTES.match(route or '') or urgent or drift or misread):
            return None
        if re.search(r"(?i)\b(?:good luck|congratulations|congrats|well done|how exciting|that's exciting|have fun|enjoy (?:it|the)|"
                     r"fingers crossed)\b", resp):
            return None                                  # "I've got an interview tomorrow" wants good luck, not a list
        if (route or '') in ('chat/general', 'chat/talk-converse', 'chat/support', 'chat/local-smalltalk') and not FILLER.match(resp) \
                and not repeats(resp, avoid) and not resp.startswith("I'm so sorry") and not urgent and not drift and not misread:
            return None
        text = statement(turns, weights, found, avoid, doms, subject)
        if not text or repeats(text, avoid):
            return None
        if '\n- ' not in text and not (re.match(r"^(?:Got it: |Tell me more)", resp) or repeats(resp, avoid)):
            return None                                  # the earlier reply already asks something; keep it over a generic question
        return dict(response=text, route='chat/general-answer-statement',
                    details=f'general answer: topic {sorted(weights, key=lambda s: -weights[s])[:4]}, {len(found)} related discussions')
    ps = points(weights, found, avoid)
    if kind in ('decide', 'feel_ok') and not (card is not None and not card.generic):
        ps = []                                          # loose forum sentences read badly as reasons to weigh
    extra = []
    name, cat = schema_points(turns, avoid)
    if name and not name.generic:
        # a direct question gets the card's points most relevant to what was said first ("left out overnight" -> the
        # "isn't safe" point), not only the ones earlier statement turns left unsaid
        cat = relevant_first(name.points, turns, name, ' '.join(avoid).lower())
        if kind in ('worry', 'safe'):                    # "Should I be worried?": when to get it checked comes first
            cat = sorted(cat, key=lambda p: not re.search(r"(?i)\b(?:urgent\w*|emergency|get it checked|see a (?:gp|doctor|vet)|"
                                                          r"call (?:a|your|the) (?:vet|doctor)|medical help)\b", p))
        ps, extra = [], cat                              # a specific category beats loosely matched forum sentences
    elif len(ps) < 2 and kind in ('how', 'instead', 'open', 'decide', 'normal', 'too_hard', 'worry', 'too_late'):
        extra = cat                                      # broad categories don't say whether something is practical or allowed
    # web points fill in where the local discussions and the category advice leave gaps (online only)
    web, used = web_points(turns, weights, kind, avoid, limit=2 if extra else 4) if len(ps) < 3 else ([], [])
    if extra:
        ps = (ps + extra[:4 if kind == 'allowed' else 3] + web)[:5] if kind != 'decide' else ps + extra[:2] + web[:1]
    else:
        ps = (web + ps)[:4]
    if not web:
        used = []
    text = frame(kind, turns, ps, doms, subject)
    if not text:
        if not re.match(r'^chat/(?:thinking|dialogue-advice|web-single|web-closest)', route or ''):
            return None                                  # keep a weak but on-subject reply rather than say nothing
        # the earlier reply was about something else: say so plainly rather than keep it
        text = ("I don't have reliable specifics for that, and I'd rather not guess. "
                "Which part matters most to you right now? I can think it through with you step by step.")
        if AFTER.get(next((d for d in ('health', 'pet', 'housing') if d in doms), ''), ''):
            text += '\n\n' + AFTER[next(d for d in ('health', 'pet', 'housing') if d in doms)]
        return dict(response=text, route='chat/general-answer-honest', details='the previous candidate reply was off topic')
    if used:
        text += '\n\nSources: ' + ', '.join(f'[{r.domain()}]({r.url})' for r in used[:3])
    return dict(response=text, route=f'chat/general-answer-{kind}',
                details=f'general answer ({kind}): topic {sorted(weights, key=lambda s: -weights[s])[:4]}, '
                        f'{len(found)} related discussions, {len(ps)} points ({len(web)} from the web); no neural model')
