"""Explanations found by search: "Why do bats hang upside down?", "How do blacksmiths judge steel by its colour?".

CAEL cannot store an explanation for every topic, so for a why / how-does / what-makes question it does what a person
with a library would do:

1. **Read the question's shape.** The lead ("why do", "how does", "what makes", "what happens when") says it wants a
   reason or a mechanism. The rest gives the subject and what is said about it.
2. **Search.** Wikipedia's documented free search API, with the question's content words. An article counts only if its
   title is the subject or part of the question (the "Bat" article for "bats hang upside down").
3. **Read the articles and pick sentences.** A sentence must say something about what was asked: at least one of the
   question's own words besides the subject, and more weight for reason words ("because", "allows", "so that", "due
   to") when the question asks why or how.
4. **Answer only from what was read.** The best two or three sentences from one article, in its own order, with a link.
   Nothing is written that the article does not say. When nothing passes these checks, there is no answer and CAEL says
   it does not know.

Wikipedia text is CC BY-SA 4.0; every answer links its article. No neural model.
"""
import re
from urllib.parse import urlencode

WIKI = 'https://en.wikipedia.org/w/api.php?'
LEAD = re.compile(r"(?i)^\s*(?:(?:so|and|but|ok|okay),?\s+)?(?:(?:can you |could you )?(?:explain|tell me) )?"
                  r"(?P<kind>why|how come|how|what makes|what made|what causes|what caused|what happens|what happened|what is it about|"
                  r"what's the reason|what is the reason|what's the science behind|what is the science behind|what's behind|is it true that|"
                  r"can|could|does|do|did|is|are|was|were)\b(?P<rest>.*)$")
EXPLAIN_KIND = {'why', 'how come', 'how', 'what makes', 'what made', 'what causes', 'what caused', 'what happens', 'what happened',
                'what is it about', "what's the reason", 'what is the reason', "what's the science behind", 'what is the science behind',
                "what's behind"}
YESNO = {'can', 'could', 'does', 'do', 'did', 'is', 'are', 'was', 'were', 'is it true that'}
# Practical "how do I / how do you <do something>" asks are tasks, not explanations: other engines answer those.
TASK = re.compile(r"(?i)^\s*how (?:do|can|should|would) (?:i|we|you|one)\b|^\s*how to\b|^\s*(?:can|could|should|do|does) (?:i|we|you)\b")
# "How do <people / animals / things> <verb>" is a mechanism question ("How do bats find food in the dark?").
STOP = set("""a an the of in on at to for from by with without into onto over under about as and or but so than then that this these those it its
it's they them their there here is are was were be been being do does did doing done have has had having can could will would should may might
must shall not no nor only just even still also very really actually truly quite rather such some any many much more most less least few
each every other another same own why how what when where which who whom whose whether if while because since though although after before
during until up down out off again ever never always often sometimes usually instead like likely almost nearly completely totally exactly
people person someone something anything everything thing things way ways get gets got make makes made making go goes went seem seems
one two three four five six seven eight nine ten first second half twice times time year years day days minute minutes hour hours you your
i me my we us our he she his her him yes true really so-called whole entire certain""".split())
REASON = re.compile(r"(?i)\b(?:because|due to|owing to|caused by|causes?|so that|in order to|allow(?:s|ing)?|enabl(?:e|es|ing)|help(?:s|ing)? (?:to )?|"
                    r"which (?:means|lets|gives|makes)|as a result|result(?:s|ing)? (?:in|from)|thanks to|the reason|prevent(?:s|ing)?|protect(?:s|ing)?|"
                    r"reduc(?:e|es|ing)|increas(?:e|es|ing)|produc(?:e|es|ing)|lead(?:s|ing)? to|thought to|believed to|explain(?:s|ed)?|"
                    r"by (?:\w+ing)\b|through|when|if)\b")
HEADING = re.compile(r"^\s*=+.*=+\s*$")
# A sentence that gives a reason or a mechanism, not only restating the fact.
CAUSE = re.compile(r"(?i)\b(?:because|due to|owing to|caused by|cause[sd]?|so that|in order to|allow(?:s|ed|ing)?|enabl(?:e|es|ed|ing)|"
                   r"help(?:s|ed)? (?:to )?\w+|which (?:means|lets|gives|makes)|as a result|result(?:s|ed|ing)? (?:in|from)|thanks to|reason|"
                   r"prevent(?:s|ed|ing)?|protect(?:s|ed|ing)?|thought to|believed to|explain(?:s|ed)?|hypothes\w+|theor(?:y|ies|ised|ized)|"
                   r"mechanism|responsible for|leads? to|led to|origin(?:ated)?|derive[sd]? from|stems? from|attributed to|since)\b")
LISTY = re.compile(r"\(e\.g\.,|^\W|:\s*$|;.*;")
# "Why do brides TRADITIONALLY wear white?", "Why DID purple dye become expensive?": the answer is history, dates welcome
HISTORY = re.compile(r"(?i)\b(?:did|was|were|traditional\w*|tradition|histor\w*|ancient|origin\w*|first|medieval|"
                     r"century|centuries|era|old days|used to|came to|became)\b")
LIGHT_VERBS = {'know', 'knows', 'manage', 'manages', 'learn', 'learns', 'seem', 'seems', 'tend', 'tends', 'get', 'gets',
               'keep', 'keeps', 'use', 'use', 'try', 'tries', 'need', 'needs', 'start', 'starts', 'appear', 'appears'}
# A dated event ("Later that night, tornadic supercells formed...", "2,700 war elephants (1297)") tells a story, not how
# things of that kind work: never the fact an explanation rests on
NARRATIVE = re.compile(r"\b(?:1[0-9]{3}|20[0-9]{2})s?\b|\b(?:January|February|March|April|June|July|August|September|October|"
                       r"November|December)\s+\d|\b(?:later that|that (?:night|morning|evening|afternoon|day))\b")
# Quoted speech, dialogue and questions are not explanations ("Why do we feel it's necessary to...?Vincent: ...").
QUOTED = re.compile(r"\?|[A-Z][a-z]+: |^\"|\"[^\"]{40,}\"|\b(?:said|says|wrote|writes|recalled),? [\"“]|\b(?:fuck\w*|shit\w*|bullshit)\b", re.I)
_COUNTS = {}


def rarity(s):
    """How much a question word counts when it appears in a sentence: rare words ("echolocation") far more than common
    ones ("hold", "players"). From the word counts of models/cael-spelling-v1, matched on the 6-letter stem."""
    if not _COUNTS:
        try:
            import gzip
            import json
            from pathlib import Path
            words = json.load(gzip.open(Path(__file__).resolve().parents[1] / 'models' / 'cael-spelling-v1' / 'words.json.gz', 'rt', encoding='utf-8'))
            for w, c in words.items():
                k = stem(w)
                _COUNTS[k] = max(_COUNTS.get(k, 0), int(c))
        except Exception:
            _COUNTS['_'] = 0
    c = _COUNTS.get(s, 0)
    return 0.4 if c >= 20000 else 0.7 if c >= 4000 else 1.1 if c >= 800 else 1.5 if c >= 150 else 1.8


def stem(w):
    w = w.lower().strip("'’")
    w = re.sub(r"(?:'s|’s)$", '', w)
    for suf in ('ingly', 'edly', 'ings', 'ing', 'ies', 'ied', 'es', 'ed', 'ly', 's'):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[:-len(suf)] + ('y' if suf in ('ies', 'ied') else '')
            break
    return w[:6]


def content(text):
    return [w for w in re.findall(r"[A-Za-z][A-Za-z'’-]*", text) if w.lower().strip("'’") not in STOP and len(w) > 2]


def read(text):
    """(kind, content words) for an explanation question, else None."""
    t = text.strip()
    if len(t) > 300 or TASK.match(t):
        return None
    m = LEAD.match(t)
    if not m:
        return None
    kind = m['kind'].lower()
    if kind == 'how' and not re.match(r"(?i)\s*(?:do|does|did|is|are|was|were|can|could)\b", m['rest']):
        return None                                   # "how long", "how many": other engines
    words = content(m['rest'])
    if len(words) < 2:
        return None
    if kind in YESNO and not re.search(r"(?i)\b(?:really|actually|true|truly|myth|science|scientific)\b", t):
        return None                                   # plain yes/no questions go to the other engines
    return kind, words


class Finder:
    def __init__(self, net):
        self.net = net

    def titles(self, *queries, limit=5):
        out = []
        for q in queries:
            found = self.net.json(WIKI + urlencode(dict(action='query', format='json', list='search', srsearch=q[:250], srlimit=limit,
                                                        srnamespace=0)), ttl=86400)
            for hit in found.get('query', {}).get('search', []):
                if hit['title'] not in out and not hit['title'].startswith(('List of', 'Lists of')):
                    out.append(hit['title'])
        return out

    def articles(self, titles):
        pages = self.net.json(WIKI + urlencode(dict(action='query', format='json', prop='extracts|info', explaintext=1, exlimit=1 if len(titles) == 1 else 'max',
                                                    inprop='url', redirects=1, exsectionformat='wiki', titles='|'.join(titles[:1]))), ttl=86400)
        out = []
        for p in pages.get('query', {}).get('pages', {}).values():
            if p.get('extract') and not re.search(r'(?i)\bmay (?:also )?refer to\b', p['extract'][:400]):
                out.append((p['title'], p['extract'][:60000], p.get('fullurl') or 'https://en.wikipedia.org/wiki/' + p['title'].replace(' ', '_')))
        return out

    def answer(self, text):
        got = read(text)
        if not got:
            return None
        kind, words = got
        qstems = {stem(w) for w in words}
        # The subject comes first after the lead ("why do BATS hang upside down", "why does BLACK PEPPER smell"); its own
        # article is where the explanation usually is. The whole question finds articles about the effect itself.
        queries = [' '.join(words[:2]), words[0], ' '.join(words), ' '.join(words[1:4])]
        bracket = re.search(r'\(([^)]{3,40})\)', text)
        if bracket:
            queries.insert(0, bracket[1])            # "(misophonia)": the user named the topic
        titles = []
        for q in dict.fromkeys(queries):
            for t in self.titles(q, limit=4):
                if t not in titles:
                    titles.append(t)
        from .goal_frame import subject_nouns
        run, head = subject_nouns(words)
        subj = {stem(w) for w in run}
        # The question's main verb ("how do astronomers MEASURE distances") must be spoken to, unless it is a common one
        after = words[len(run):len(run) + 3] if words[:len(run)] == run else []
        verb = stem(after[0]) if after and rarity(stem(after[0])) >= 1.1 else None
        if after and verb is None and len(after) > 1 and after[0].lower() in LIGHT_VERBS:
            # "herding dogs KNOW how to STEER sheep", "bees MANAGE to FIND": the verb after the light one is the point
            from . import dictionary
            pos = {s[0] for s in dictionary.senses(after[1].lower())[0] or []}
            # "know the EXACT temperature": a word that can be an adjective is not the verb
            if 'verb' in pos and not pos & {'adjective', 'adj', 'adjective satellite'} and rarity(stem(after[1])) >= 1.1:
                verb = stem(after[1])
        best = None
        tried = 0
        for title in titles:
            tstems = {stem(w) for w in content(re.sub(r'\s*\(.*', '', title))}
            # The article must be about the subject ("Bat" for "why do bats..."), or be named wholly from the question's
            # own words ("Coronal heating" for "...the corona burn hotter..."). "Number sense" does not answer "animals sense".
            if not tstems or not (stem(head) in tstems or tstems <= qstems):
                continue
            tw = [stem(w) for w in content(re.sub(r'\s*\(.*', '', title))]
            if len(tw) > 1 and tw[-1] == stem(head) and any(rarity(t) >= 1.5 for t in set(tw[:-1]) - qstems):
                continue                               # "Stochastic parrot" is another concept, not parrots ("Track ballast" is fine)
            tried += 1
            if tried > 5:
                break
            for art_title, body, url in self.articles([title]):
                pick = self.pick(kind, qstems, subj | tstems, body, verb=verb, lowers={stem(w) for w in words if w[:1].islower()},
                                 history=bool(HISTORY.search(text)))
                if pick and not (stem(head) in tstems or subj & {stem(w) for w in content(pick[1])}):
                    pick = None                        # "Ceviche" on raw fish in pregnancy never names the lime ACID asked about
                if pick and (best is None or pick[0] > best[0]):
                    best = (pick[0], pick[1], art_title, url)
        if not best or best[0] < 4.0:
            return None
        return self.reply(best[1], best[2], best[3])

    @staticmethod
    def pick(kind, qstems, tstems, body, verb=None, lowers=None, history=False):
        """The best two or three sentences from one article for this question, in the article's order. `tstems` are the
        subject's words; the rest of the question is what must be spoken to, rare words counting for more."""
        rest = qstems - tstems                         # what the question says about the subject
        if not rest:
            return None
        weight = {h: rarity(h) for h in rest}
        lower = set(rest) if lowers is None else lowers   # stems of the question's lower-case words (not names)
        sents = []
        section = ''
        for para in body.split('\n'):
            if HEADING.match(para):
                section = para.strip('= ').lower()
                continue
            if re.match(r'(?i)(?:see also|references|further reading|external links|notes|bibliography|sources|gallery)$', section):
                continue
            for s in re.split(r'(?<=[.!?])\s+(?=[A-Z"(])', para.strip()):
                if 50 <= len(s) <= 360 and not re.search(r'[{}|=]|\[\d+\]|^\W', s) and not QUOTED.search(s):
                    sents.append(s)
        why = kind in EXPLAIN_KIND
        need = 2.0 if len(rest) >= 3 else 1.0
        stems = [{stem(w) for w in content(s)} for s in sents]
        best = None
        for i, s in enumerate(sents):
            hit = rest & stems[i]
            if sum(weight[h] for h in hit) < need or LISTY.search(s) or not history and NARRATIVE.search(s):
                continue
            # the fact itself must carry the point of the question: its main verb or one of its rarer words, not only
            # the subject ("war elephants" for "why do elephants FLAP their EARS")
            if not (verb and verb in stems[i] or any(weight[h] >= 1.5 and h in lower for h in hit)):
                continue
            # The fact and the two sentences after it: articles state a thing and then say why.
            window = [i] + [j for j in (i + 1, i + 2, i + 3) if j < len(sents) and not LISTY.search(sents[j])
                            and (rest & stems[j] or (tstems & stems[j] or re.match(r"(?:They|It|This|These|Their|Its|Such)\b", sents[j])) and CAUSE.search(sents[j]))]
            told = rest & set().union(*(stems[j] for j in window))
            score = sum(weight[h] for h in told) + sum(weight[h] for h in hit) / 2
            causes = [j for j in window if CAUSE.search(sents[j])]
            if why:
                if not causes:
                    continue                           # a why-question needs a sentence that gives a reason
                score += 1.5
            if tstems & stems[i] or re.match(r"(?:They|It|These|This|Their|Its)\b", s):
                score += 0.5
            keep = []
            if re.match(r"(?:This|These|Such|That|Those|It|They|Its|Their)\b", s):
                if i == 0:
                    continue
                window = [i - 1] + window              # "These jets insert heated plasma...": say which jets first
                keep.append(i - 1)
            for j in window:
                if j in keep:
                    continue
                # "This difference is due to...": a sentence that points back needs the one it points to
                if j != i and re.match(r"(?:This|These|Such|That|Those|The difference)\b", sents[j]) and j - 1 not in keep:
                    continue
                if j == i or j in causes or rest & stems[j]:
                    keep.append(j)
            keep = keep[:3]
            if not history and any(NARRATIVE.search(sents[j]) for j in keep if j <= i):
                continue                               # "They also made..." resting on a dated event is history, not how
            keep = [j for j in keep if history or not NARRATIVE.search(sents[j])]
            if why and not any(CAUSE.search(sents[j]) for j in keep):
                continue
            if verb and not any(re.search(r'(?i)\b' + re.escape(verb[:5]), sents[j]) for j in keep):
                continue                               # the main verb of the question is not spoken to
            if best is None or score > best[0]:
                best = (score, ' '.join(sents[j] for j in keep))
        return best

    @staticmethod
    def reply(text, title, url):
        body = f"{text}\n\n**Source:** [{title} (Wikipedia)]({url.replace(' ', '%20').replace(')', '%29')})"
        return dict(response=body, route='chat/web-explain', sources=[dict(source=f'Wikipedia: {title}', url=url, licence='CC BY-SA 4.0',
                    licence_url='https://creativecommons.org/licenses/by-sa/4.0/', attribution='Wikipedia contributors')],
                    details='An explanation question answered from sentences of the linked Wikipedia article that contain the question\'s '
                            'own words, weighted towards reason words (why_search.py). Nothing added that the article does not say. No neural model.')


def local_lead(text):
    """What CAEL knows offline about the subject of an explanation question: the first sentence of the encyclopedia card
    for it (models/cael-topic-pack/enwiki.sqlite), as (title, sentence), or None. The phrase is tried whole first
    ("sea otters"), then its head noun ("otters"), singular and plural, so "Stream" never stands for "Gulf Stream"."""
    got = read(text)
    if not got:
        return None
    import sqlite3
    from pathlib import Path
    from .goal_frame import subject_nouns
    phrases = lead_phrases(text, got[1])
    if not phrases:
        return None
    pack = Path(__file__).resolve().parents[1] / 'models' / 'cael-topic-pack' / 'enwiki.sqlite'
    if not pack.is_file():
        return None
    try:
        db = sqlite3.connect(f'file:{pack}?mode=ro', uri=True)
        for p in phrases:
            if len(p) < 3 or p in STOP:
                continue
            last = stem(p.split()[-1])
            keys = [(p, False), (re.sub(r'(?:ies)$', 'y', p), False), (re.sub(r'(?<!s)s$', '', p), False)]
            keys += [(r[0], True) for r in db.execute('select target from aliases where alias=? limit 2', (p,))]
            for key, alias in dict.fromkeys(keys):
                row = db.execute("select title, evidence from cards where topic_key=? and category='Encyclopedia' limit 1", (key,)).fetchone()
                if not row or re.search(r'(?i)\bmay (?:also )?refer to\b', row[1]):
                    continue
                tstems = {stem(x) for x in content(re.sub(r'\s*\(.*', '', row[0]))}
                if not tstems & {stem(x) for x in got[1]}:
                    continue
                if alias and last not in tstems:
                    continue                           # "lamps" -> LAMPS, a Navy helicopter programme: not lamps
                first = re.split(r'(?<=[.!?])\s+', row[1].replace('\n', ' '))[0]
                first = re.sub(r'\s*\(\s*[;,]?\s*(?:or\s*)?\)', '', first)
                if named_work(row[0], first, text):
                    continue                           # "Threes" the video game, "Ruin" the band, "Toward" the village
                if 30 <= len(first) <= 320:
                    return row[0], first
        return None
    except sqlite3.DatabaseError:
        return None


# A lead that defines a named work, group or place ("Threes is a puzzle video game", "Toward is a village") is about the
# word as a name, not about the thing a lower-case question means
WORK = re.compile(r"(?i)\b(?:is|was|are|were) (?:an?|the) (?:(?!(?:of|who|that|which|with|for|in|by|used|to|and|or)\b)[\w'-]+ ){0,6}?"
                  r"(?:video game|film|movie|album|EP|song|single|band|duo|novel|musical|opera|television series|TV series|"
                  r"sitcom|episode|magazine|newspaper|company|brand|village|hamlet|town|parish|census-designated place|suburb|"
                  r"municipality|commune|rapper|singer|footballer|politician)(?: (?:in|by|from|released|developed|"
                  r"directed|written|based|located|founded|formed|published|produced|composed|recorded|starring)\b|[,.;(])")
WORK_TAG = re.compile(r"(?i)\((?:[^)]*\b)?(?:band|album|song|film|novel|game|TV|series|magazine|company|play|musical|"
                      r"comics|character|group|singer|rapper)\b")


def named_work(title, first, text):
    """True when a lead is about a name (a band, a game, a village) and the question uses the word for a thing."""
    if WORK_TAG.search(title):
        return True
    bare = re.sub(r'\s*\(.*', '', title)
    if re.search(r'[A-Za-z][A-Z]', bare) and bare not in text:
        return True                                    # "GReAT", "PoLAR", "CHILL": an acronym or a brand, not the word
    words = content(re.sub(r'\s*\(.*', '', title))
    if words and any(re.search(r'\b' + re.escape(w) + r'\b', text) for w in words if w[:1].isupper()):
        return False                                   # the question names it with capitals ("Uyuni", "the Nile")
    if re.search(r"(?i)\b(?:is|are|was) an? (?:\w+ )?series of (?:[\w'-]+ ){0,4}(?:novels|books|films|video games|comics|songs)\b",
                 first[:200]):
        return True                                    # "Goosebumps is a series of children's horror novels"
    m = WORK.search(first[:200])
    return bool(m) and m.start() < 120


def lead_phrases(text, words):
    """The phrases to look up for the subject of a question, most specific first. The subject is the noun phrase the
    question begins with, as it stands in the question ("fish ladders", not "ladders"; "storing tomatoes" stops before
    "in the fridge"). Only describing words may be dropped from its front ("deep-sea hydrothermal vents" ->
    "hydrothermal vents", "storing tomatoes" -> "tomatoes"); a noun in front makes a compound ("fish ladders",
    "Venus flytraps", "light therapy lamps") and is never dropped to leave the bare head."""
    from .goal_frame import subject_nouns
    from . import dictionary
    run, head = subject_nouns(words)
    flat = ' '.join(re.findall(r"[A-Za-z][A-Za-z'’-]*|[^\sA-Za-z]", text))
    k = 1
    while k < len(run) and re.search(r'(?i)(?<![\w-])' + r'\s+'.join(map(re.escape, run[:k + 1])) + r'(?![\w-])', flat):
        k += 1
    run = run[:k]                                      # the words in a row, as asked: no stop word or comma between
    if not run:
        return []

    def pos(w):
        s = dictionary.senses(w.lower())[0] or []
        if (not s or s[0][0] != 'noun') and w.lower().endswith('s'):
            s = dictionary.senses(w.lower()[:-1])[0] or s     # "bats" -> "bat"
        return [x[0] for x in s]

    def describing(w):
        if w[:1].isupper():
            return False                               # "Portuguese man o' war", "Venus flytrap": part of a name
        p = pos(w)
        # mainly a describing word ("deep-sea", "old"); "salmon" is a colour too, but a fish first
        return (re.search(r'(?i)ing$', w) and len(w) > 5) or not p or p[0] in ('adjective', 'adjective satellite', 'verb') \
            or 'noun' not in p
    phrases = []
    for i in range(len(run)):
        rest = run[i:]
        if len(rest) == 1:
            w = rest[0]
            p = pos(w)
            if not w[:1].isupper() and (p and ('noun' not in p or p[0] in ('adjective', 'adjective satellite') and len(run) == 1)
                                        or re.search(r'(?i)ing$', w) and len(run) == 1):
                break                                  # "remember", "spending": an action, not a thing to look up
        phrases.append(' '.join(rest).lower())
        if not describing(run[i]):
            break
    return phrases


def reply(text, net=None):
    if not read(text):
        return None
    from .network import LookupUnavailable, NETWORK
    try:
        return Finder(net or NETWORK).answer(text)
    except (LookupUnavailable, KeyError, TypeError, ValueError, IndexError, OSError):
        return None
