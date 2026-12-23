"""Answers from the open web for everyday knowledge questions CAEL has no notes on (chat plan step 2, 8 December 2026).

Before, a "why", "how does it work" or "how do I" question with no authored answer got an honest shell ("I can't give
you the exact reason without a source") even when web search was on: the page researchers only quote a passage for
fact questions (a year, a name, a number), and their passage then lost to the shell. This module reads the question's
shape, searches the web with the free metasearch (web_search.search), reads a few ordinary pages, and keeps the
sentences that do the asked job:

  why        a sentence giving a cause ("because", "due to", "releases", "when ... it ...")
  works      a sentence describing the mechanism ("uses", "converts", "by ...ing", "through")
  howto      instructions: sentences that start with a verb or say "you can / you should"
  compare    sentences that set the two things side by side, or one defining sentence for each
  yesno      a sentence that settles it ("is safe", "should not", "can", "is not")
  what       the defining sentence ("X is a ...")
  amount     a sentence with a number and a unit (how long, how much, how often)

A sentence must name the question's subject (its head word, or two of its content words), must not be promotion,
a question, a first-person story or a citation line, and is scored by its shape, by position on the page, and by
agreement with the other pages (the same content words said elsewhere). The reply is two or three short sentences
(a short list of steps for "how do I"), with the pages named. Sentences are quoted as written; nothing is added that
the pages do not say. No neural model.
"""
import os
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

SKIP_HOSTS = re.compile(r"(?:^|\.)(?:reddit|quora|youtube|youtu|tiktok|facebook|instagram|twitter|x|pinterest|amazon|ebay|etsy|"
                        r"walmart|linkedin|stackexchange|stackoverflow|answers|imdb|spotify|apple|play\.google|msn|"
                        r"dictionary|merriam-webster|thesaurus|collinsdictionary|wiktionary|vocabulary|ludwig|linguee|"
                        r"bing|duckduckgo|brave|mojeek|yahoo|google)\.", re.I)
PROMO = re.compile(r"\b(?:cookie|subscribe|newsletter|sign up|click|affiliate|privacy|advertis\w*|keep reading|read on|"
                   r"products?|brands?|specifically designed|compiled|roundup|tested|our picks?|best-selling|check out|"
                   r"these tips|this tip|tips on|guide to|"
                   r"learn (?:how|more)|find out (?:how|more)|this (?:article|guide|post|page|blog|video|course|recipe|list)|"
                   r"in this (?:article|guide|post)|let's|we'll|you'll (?:learn|find|discover)|our (?:guide|team|experts?|products?|app|store|shop)|"
                   r"download|shop now|buy now|free trial|coupon|discount|sponsored|ultimate guide|disclaimer|"
                   r"terms of (?:use|service)|all rights|copyright|share this|follow us|comments?\b|reply|posted|updated|"
                   r"author|editor|reviewed by|written by|medically reviewed|table of contents|jump to|skip to|"
                   r"scroll|watch|podcast|episode|webinar|call us|contact us|email us|order|checkout|cart)\b", re.I)
FIRST_PERSON = re.compile(r"\bI\b|\b(?i:I'm|I've|I'd|my|me|we|we're|we've|we'd|our|ours|us)\b")
OPENS_REFERRING = re.compile(r"^(?:This|That|These|Those|It|They|He|She|Such|Here|There|However|But|And|Also|So|Then|Instead|Since then|"
                             r"For (?:this|that|these) reasons?|For example|For instance|In fact|As (?:such|a result)|Because of (?:this|that)|"
                             r"Another|Other|Both|Either|Neither|In addition|Additionally|Similarly|Likewise|Finally|First|Second|"
                             r"Third|Next|Lastly)\b")
QUESTIONISH = re.compile(r"\?\s*$|^\s*(?:what|why|how|when|where|who|which|can|do|does|is|are|should)\b", re.I)

STRONG_CAUSE = re.compile(r"\b(?:because|due to|caused by|the reason|result(?:s|ing)? (?:of|in|from)|leads? to|led to|triggers?|"
                          r"releases?|which (?:makes|means|causes|lets|allows|creates|produces)|this (?:makes|means|causes)|"
                          r"so that|as a result|thanks to|breaks? down (?:into|in|when|over|the|and)|reacts? with|produces?|irritat\w*|stimulat\w*|encourag\w*|promot\w*|forc(?:es|ing))\b", re.I)
# "Why do sea cucumbers shoot out sticky threads?" is answered by what the act is for: "threads that serve as a defense
# mechanism", "tubes that sea cucumbers use to tangle foes", "so the falconer can locate the bird". A purpose is a reason.
PURPOSE = re.compile(r"\b(?:serves? (?:as|to)|serving as|functions? as|functioning as|acts? as an? (?:defen[cs]e|warning|signal|"
                     r"barrier|deterrent)|as an? (?:form of |means of |way of )?(?:defen[cs]e|protection|deterrent|warning|"
                     r"safeguard)|defen[cs]e (?:mechanism|against)|uses? (?:it |them |these |this |its |their )?to|"
                     r"used (?:to (?!be\b)|for|as)|in order to|so (?:that )?(?:it|they|the \w+|you|he|she) (?:can|could|will|"
                     r"won't|doesn't|don't|is|are)|(?:allows?|enables?|lets?|helps?) (?:it|them|the \w+|him|her) (?:to )?\w+|"
                     r"to (?:ward off|deter|fend off|scare off|locate|protect (?:it|them|itself|themselves)))\b", re.I)
CAUSE = re.compile(r"\b(?:because|due to|caused by|causes?|the reason|reasons?|result(?:s|ing)? (?:of|in|from)|leads? to|led to|"
                   r"triggers?|releases?|so that|which (?:makes|means|causes|lets|allows)|this (?:makes|means|causes)|"
                   r"helps? (?:to )?|allows?|prevents?|thanks to|as a result|when\b|since\b|in order to|"
                   r"breaks? down|reacts?|produces?|contains?|absorbs?|reflects?|evaporat\w*|expands?|contracts?)\b", re.I)
MECHANISM = re.compile(r"\b(?:uses?|using|converts?|turns?|by (?:\w+ing)|through|works? by|works? because|when|which|"
                       r"creates?|produces?|generates?|pushes?|pulls?|heats?|cools?|sends?|receives?|measures?|detects?|"
                       r"pumps?|spins?|moves?|flows?|passes?|stores?|releases?|(?:done|played|made|held|worked) (?:with|by|on)|"
                       r"with (?:the|a|an|their|its) [\w-]+ (?:of|on|in|to)|learns? to|teach(?:es)? (?:it|them|the)|so that)\b", re.I)
IMPERATIVE = re.compile(r"^(?:try|use|mix|put|keep|add|remove|place|rinse|wash|soak|wipe|dry|let|leave|apply|spray|pour|scrub|"
                        r"blot|cover|store|wrap|turn|set|cut|trim|fill|check|make|start|stop|avoid|don't|do not|never|always|"
                        r"give|take|hold|press|pull|push|lift|move|open|close|unplug|switch|clean|brush|sprinkle|dab|rub|heat|"
                        r"cool|freeze|boil|simmer|bake|cook|water|feed|repot|prune|plant|wear|practi[cs]e|ask|talk|tell|write|"
                        r"listen|offer|praise|reward|ignore|walk|run|stretch|breathe|drink|eat|choose|pick|look|find|buy|"
                        r"replace|tighten|loosen|lubricate|oil|grease|sand|paint|seal|fix|reset|restart|update|install|"
                        r"disconnect|connect|plug|charge|limit|reduce|increase|lower|raise|schedule|plan|prepare|pack|"
                        r"label|sort|fold|hang|iron|steam|vacuum|sweep|mop|fluff|shake|gently|first|then|next|finally)\b", re.I)
YOU_CAN = re.compile(r"\byou (?:can|should|could|need to|may want to|might want to|'ll want to|want to)\b", re.I)
SETTLES = re.compile(r"\b(?:is|are|isn't|aren't|is not|are not|can|can't|cannot|should|shouldn't|should not|safe|unsafe|"
                     r"harmful|fine|okay|ok|recommended|not recommended|risk|toxic|dangerous|no evidence|myth)\b", re.I)
CONTRAST = re.compile(r"\b(?:while|whereas|unlike|but|both|differ\w*|instead|however|on the other hand|compared|than)\b", re.I)
AMOUNT = re.compile(r"\b\d[\d,.]*\s*(?:-|to|–)?\s*\d*\s*(?:seconds?|minutes?|mins?|hours?|days?|weeks?|months?|years?|"
                    r"°[cf]|degrees|%|percent|times|kg|g|grams?|ml|litres?|liters?|cups?|inches|cm|mm|metres?|meters?|feet|miles?|km|"
                    r"dollars?|pounds?|euros?|calories|beats)\b|[$£€]\s?\d", re.I)
GENERIC = set("thing things way ways people person someone something anything everything good best better bad really very "
              "much many lot lots kind sort type time times make makes made get gets got do does did go goes going "
              "some other others more most less one two first new old use used using work works working "
              "them they it its your you yours our us him her one ones there here this that these those".split())


def _parts(question):
    try:
        from . import ask_parts
        return ask_parts.read(question)
    except Exception:
        return None


def kind_of(question):
    q = question.strip().lower()
    if re.match(r"(?:why|how come)\b|what(?:'s| is)? (?:makes?|causes?|caused)\b|what happens\b", q):
        return 'why'
    if re.search(r"\bdifference between\b|\bvs\.?\b|\bversus\b", q) or re.match(r"(?:what's|what is) the difference", q):
        return 'compare'
    parts = _parts(question)
    if parts and parts.get('kind') == 'howto':
        return 'howto'                                    # "what's a polite way to ...", "how do home cooks make ..."
    if re.match(r"how (?:long|much|many|often|far|hot|cold|big|old)\b|what(?:'s| is)? (?:a )?(?:normal|healthy|average|typical|good)\b", q):
        return 'amount'
    if re.match(r"(?:how (?:do|can|should|would) (?:i|you|we|one)\b|how to\b|what(?:'s| is) (?:the|a) (?:best|easiest|good|quickest|"
                 r"fastest|cleanest|safest|right) (?:way|method)|any tips|what should i\b|how should i\b)", q):
        return 'howto'
    if re.match(r"how (?:do|does|did|is|are|can|could)\b", q):
        return 'works'
    if re.match(r"(?:is|are|can|could|should|does|do|will|would|was|were)\b", q):
        return 'yesno'
    if re.match(r"(?:what|who) (?:is|are|was|were|does|do)\b|what's\b", q):
        return 'what'
    return 'other'


def _stem(w):
    """One key for every inflection of a word: dive/dives/diving -> div, submarine(s) -> submarin, cutting/cut -> cut."""
    w = w.lower().strip("'-")
    if w.endswith("'s"):
        w = w[:-2]
    for suffix, repl in (('ies', 'y'), ('ied', 'y'), ('ing', ''), ('ed', ''), ('es', ''), ('s', '')):
        if w.endswith(suffix) and len(w) - len(suffix) >= 3 and not w.endswith(('ss', 'us', 'is')):
            w = w[:-len(suffix)] + repl
            break
    if len(w) > 3 and w[-1] == w[-2] and w[-1] not in 'aeiouls':
        w = w[:-1]                                       # cutt -> cut, stopp -> stop
    return w.rstrip('e') if len(w) > 3 else w


def content(question):
    """The question's content stems, the subject head first."""
    from . import web_search
    words = [w for w in re.findall(r"[a-z][a-z'-]+", question.lower()) if w not in web_search.STOP and w not in GENERIC
             and len(w) > 2 and w not in ('get', 'rid', 'stop', 'keep', 'tell', 'like', 'why', 'how')]
    return [_stem(w) for w in words]


def head(question):
    """The asked thing, as stems: "How do I clean a cast iron pan?" -> {cast, iron, pan}; "How do home cooks make fresh
    paneer ...?" -> {fresh, paneer} (the doer is a person, so the question is about what they act on)."""
    parts = _parts(question)
    if parts and parts.get('topic'):
        from . import web_search
        words = {_stem(w) for w in parts['topic'] if w not in web_search.STOP and w not in GENERIC and len(w) > 2}
        if words:
            return words
    try:
        from . import why_search
        phrases = why_search.lead_phrases(question, why_search.read(question)[1])
    except Exception:
        phrases = []
    if phrases:
        return {_stem(w) for w in phrases[0].lower().split()}
    words = content(question)
    return set(words[-1:]) if words else set()


def query(question, kind):
    """The search words: the question as asked, with the asker's own possessives made general ("my cat" -> "a cat"),
    which the search guard would otherwise refuse as private."""
    q = re.sub(r"\s+", " ", question.strip().rstrip('?'))
    q = re.sub(r"(?i)\b(?:my|our)\b", "a", q)
    q = re.sub(r"(?i)\b(?:mine|ours|myself|ourselves)\b", "", q)
    return re.sub(r"\s+", " ", q).strip()


DATE = re.compile(r"(?:^|\s)(?:[A-Z][a-z]{2} \d{1,2}, \d{4}|\d{1,2} [A-Z][a-z]{2} \d{4}|\d+ (?:days?|hours?|weeks?) ago)\s*·\s*")


def snippet_text(r):
    """A search result's summary as plain sentences: dates cut, a trailing unfinished sentence dropped."""
    text = DATE.sub('\n', ' ' + (r.snippet or ''))
    parts = []
    for line in text.split('\n'):
        line = line.strip()
        if line and not line.endswith(('.', '!')):
            line = re.sub(r"[^.!]*$", '', line).strip()        # "... Learn ..." cut off by the engine
        if line:
            parts.append(line)
    return '\n'.join(parts)


def pages(question, kind, limit=6):
    """(result, page text) for up to `limit` ordinary pages, plus (result, snippet) for every usable result."""
    from . import web_search
    try:
        results, _ = web_search.search(query(question, kind))
    except Exception:
        results = []
    if len(results) < 3:
        # a long question can come back empty from the engines: ask again with its key words only
        try:
            from . import ask_parts
            short = ask_parts.compact_query(question)
            if short and short.lower() != query(question, kind).lower():
                more, _ = web_search.search(short)
                seen = {r.url for r in results}
                results = list(results) + [r for r in more if r.url not in seen]
        except Exception:
            pass
    chosen, sites, snippets = [], set(), []
    extra = _missing_search(question, results)
    results = list(results[:4]) + extra[:3] + list(results[4:]) + extra[3:]   # the new search gets pages read too
    for r in results:
        host = (urlparse(r.url).hostname or '').removeprefix('www.')
        if not r.url.startswith('http') or SKIP_HOSTS.search(host) or r.url.lower().endswith('.pdf'):
            continue
        if r.snippet:
            snippets.append((r, snippet_text(r)))
        if host in sites or len(chosen) >= limit:
            continue
        sites.add(host)
        chosen.append(r)
    if not chosen:
        return [], snippets
    with ThreadPoolExecutor(len(chosen)) as pool:
        texts = list(pool.map(lambda r: web_search.read_page(r.url).get('text', '') or '', chosen))
    return [(r, t) for r, t in zip(chosen, texts) if len(t) > 400], snippets


def _missing_search(question, results):
    """When the results found never mention two or more of the question's naming words ("microscope", "meadow" for
    honey from one hive), the search found the topic but not the asked point: one more search with the subject and those
    words. Results not already found are returned, after the first ones."""
    from . import web_search
    said = {_stem(w) for r in results for w in re.findall(r"[a-z][a-z'-]+", f'{r.title} {r.snippet}'.lower())}
    words = [w for w in re.findall(r"[a-z][a-z'-]+", question.lower())
             if _stem(w) in set(content(question)) and not _weak(w)]
    subject = head(question)
    missing = [w for w in dict.fromkeys(words) if _stem(w) not in said and _stem(w) not in subject]
    if len(missing) < 2 or not results:
        return []
    topic = [w for w in dict.fromkeys(words) if _stem(w) in subject][:3]
    try:
        more, _ = web_search.search(' '.join(topic + missing[:4]))
    except Exception:
        return []
    seen = {r.url for r in results}
    return [r for r in more if r.url not in seen]


def sentences(text):
    from . import web_search
    for position, s in web_search.sentences(text.replace('’', "'").replace('‘', "'")):
        s = s.strip()
        if not 7 <= len(s.split()) <= 38 or PROMO.search(s) or FIRST_PERSON.search(s) or QUESTIONISH.search(s):
            continue
        if re.match(r"(?i)(?:learn|discover|find out|wondering|read|see|explore|here's|here are|check out|get|yes|no)\b", s):
            continue                                          # a page's teaser ("Learn what causes ...") or an FAQ label
        if s.count(':') >= 2 or re.search(r"(?i)\b(?:published|updated|last reviewed|date)\b|:\s*$|\bbecause of:", s):
            continue                                          # a list's lead-in run into its first item, or page furniture
        if re.search(r"[|{}<>#@]|https?:|www\.|\.com\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b|^\W|\.\.\.|…", s):
            continue
        if sum(c.isupper() for c in s) > len(s) / 5:
            continue
        yield position, s


def shape(s, kind):
    """How well a sentence does the asked job (0 = not at all)."""
    if kind == 'why':
        return 2.5 if STRONG_CAUSE.search(s) else 2.0 if PURPOSE.search(s) else 1.0 if CAUSE.search(s) else 0.0
    if kind == 'works':
        return 2.0 if MECHANISM.search(s) else 0.0
    if kind == 'howto':
        return 2.5 if IMPERATIVE.match(s) else 1.5 if YOU_CAN.search(s) else \
            1.0 if re.search(r"\b(?:if|when|should|will|means|ripe|ready|done)\b", s, re.I) else 0.0
    if kind == 'compare':
        return 2.0 if CONTRAST.search(s) else 0.8
    if kind == 'yesno':
        return 2.0 if SETTLES.search(s) else 0.0
    if kind == 'amount':
        return 2.5 if AMOUNT.search(s) else 0.0
    if kind == 'what':
        return 2.0 if re.search(r"\b(?:is|are|refers to|means)\b", s) else 0.0
    return 1.0


def reason(s):
    """A sentence that gives a reason: a cause ("because", "triggers") or a purpose ("serves as a defense")."""
    return bool(STRONG_CAUSE.search(s) or PURPOSE.search(s))


DEFINITION = re.compile(r"(?i)^(?:the |a |an )?(?:[\w'’-]+ ){0,3}(?:is|are|means|refers to|is called|is known as) (?:a|an|the|one|“|\")\b")


QUANTITY = set("second minute hour day week month year decade century time mile foot feet inch yard meter metre kilometer "
               "gram kilogram pound ounce degree percent one two three four five six seven eight nine ten eleven twelve "
               "fifteen twenty thirty forty fifty sixty hundred thousand million dozen half twice double triple".split())


def _weak(word):
    """A question word that carries little of the asked point: "every", "within", "single", "slightly", "known"."""
    if word.lower().rstrip('s') in QUANTITY:
        return True                                            # "rings for minutes", "fifty bells", "two miles": sizes, not the point
    try:
        from . import ask_parts
        pos = ask_parts.top_pos(word)
    except Exception:
        return False
    if pos in ('noun', 'verb'):
        return False
    return bool(pos) or len(word) < 8                          # unknown long words are technical ("sporopollenin")


def word_weights(question, want, pool):
    """How much each asked word (stem) counts when it appears in a sentence. Rarer across the sentences read = more of
    the asked point: in pages about carillons "carillon" and "bell" are in most sentences, "lever" in two. Describing and
    linking words ("every", "within", "slightly") count half. Plain counting over the pages read; no trained weights."""
    words = {_stem(w): w for w in re.findall(r"[a-z][a-z'-]+", question.lower())}
    n = max(1, len(pool))
    # "quiet enough to hear your own blood rushing": the clause after "enough to" says how much, not what is asked
    degree = re.search(r"(?i)\benough (?:to|that|for)\b(.*)$", question)
    degree = {_stem(w) for w in re.findall(r"[a-z][a-z'-]+", degree[1].lower())} if degree else set()
    out = {}
    for w in want:
        share = sum(1 for have in pool if w in have) / n
        x = 2.0 if share < 0.04 else 1.5 if share < 0.12 else 1.0 if share < 0.3 else 0.6
        if _weak(words.get(w, w)) or w in degree:
            x *= 0.5
        out[w] = x
    return out


def aliases(question, want, pool):
    """Other names for an asked word that no sentence read uses: "tartar" -> calculus (dictionary synonyms of any of its
    senses, kept only when the pages read use them). A sentence saying "dental calculus" then counts as saying
    "tartar"."""
    try:
        from . import ask_parts
    except Exception:
        return {}
    said = set().union(*pool) if pool else set()
    words = {_stem(w): w for w in re.findall(r"[a-z][a-z'-]+", question.lower())}
    out = {}
    for w in want:
        if w in said:
            continue
        senses = ask_parts._senses(words.get(w, w))              # every sense: "tartar" is cream of tartar first, calculus later
        names = {_stem(x) for s in senses for x in s[3] if ' ' not in x and '_' not in x} - {w}
        if names & said:
            out[w] = names
    return out


EXCLUDED = re.compile(r"(?i)\b(?:without|no|not using|avoid(?:ing)?)\s+(?:any\s+|a\s+|an\s+|the\s+)?([a-z-]+)")


def excluded(question):
    """Stems of things the question rules out: "without chemicals" bans sentences about chemicals. An action or outcome
    to avoid ("without vaporizing them", "without starving it", "without flushing them") is part of the asked point and
    is what answers talk about, so it is not banned (set C and D, 8 December 2026)."""
    out = set()
    for m in EXCLUDED.finditer(question):
        w = m[1].lower()
        if w.endswith(('ing', 'ed')):
            continue
        try:
            from . import ask_parts
            if ask_parts.top_pos(w) == 'verb':
                continue
        except Exception:
            pass
        out.add(_stem(w))
    return out


def candidates(question, kind, found, snippets=()):
    """Scored sentences from the pages read and from the engines' summaries. A summary sentence is written for this
    query by the engine, so it starts with a bonus; a page sentence counts for being early on its page."""
    from . import web_search
    wanted = content(question)
    want = set(wanted)
    subject = head(question)
    if not want:
        return []
    banned = excluded(question)
    want -= banned
    focus = want - subject
    out = []
    sources = [(rank, r, text, False) for rank, (r, text) in enumerate(found)] + \
              [(rank, r, text, True) for rank, (r, text) in enumerate(snippets)]
    pool = [(rank, r, text, summary, position, s, {_stem(w) for w in re.findall(r"[a-z][a-z'-]+", s.lower())})
            for rank, r, text, summary in sources for position, s in sentences(text)]
    for w, names in aliases(question, want, [p[6] for p in pool]).items():
        for p in pool:
            if names & p[6]:
                p[6].add(w)
    # one word family: "drug disposal kiosk" says "dispose", "storage" says "store", "protection" says "protect"
    family = {w: {w + x for x in ('al', 'ation', 'ion', 'ment', 'age', 'er', 'ure')} for w in want if len(w) >= 4}
    for p in pool:
        for w, forms in family.items():
            if forms & p[6]:
                p[6].add(w)
    degree = re.search(r"(?i)\benough (?:to|that|for)\b(.*)$", question)
    if degree:
        # "chambers quiet enough to hear your own blood rushing": the clause restates the result; it is not what to match
        want -= {_stem(w) for w in re.findall(r"[a-z][a-z'-]+", degree[1].lower())}
        focus = want - subject
    weight = word_weights(question, want, [p[6] for p in pool])
    act = None                                                # the asked action and what it acts on: (catch, {grain, comet, dust})
    try:
        from . import ask_parts
        parts = ask_parts.read(question)
        if parts and parts.get('verb') and parts.get('thing'):
            act = (_stem(parts['verb']), {_stem(w) for w in parts['thing']} - subject)
            act = act if act[1] else None
    except Exception:
        act = None
    strong = {w for w in focus if weight.get(w, 1.0) >= 1.0} or focus
    on_topic = {}
    for rank, r, text, summary in sources:
        # a page that is about the asked thing (its title names the subject, and the page says most of the asked words)
        # may answer in its own words: "expel Cuvierian tubules" for "shoot out sticky threads"
        if id(r) not in on_topic:
            title = {_stem(w) for w in re.findall(r"[a-z][a-z'-]+", (r.title or '').lower())}
            page = {_stem(w) for w in re.findall(r"[a-z][a-z'-]+", text[:30000].lower())}
            on_topic[id(r)] = bool(subject & title) and len(focus & (page | title)) >= max(2, (len(focus) + 1) // 2)
    for rank, r, text, summary, position, s, have in pool:
        if True:
            if banned & have:
                continue                                      # "without chemicals": no sentence about chemicals
            shared = want & have
            if kind in ('why', 'works', 'yesno') and focus and not strong & have and \
                    not (on_topic.get(id(r)) and subject & have and not summary):
                continue                                      # "golf balls ... dimples": a sentence on golf balls alone is not it
            named = bool(subject & have) if subject else False
            if not named and len(shared) < 2:
                continue
            if len(want) >= 3 and len(shared) < 2 and kind not in ('howto',):
                continue
            fit = shape(s, kind)
            if fit == 0 and kind == 'works' and act and act[0] in have and act[1] & have:
                fit = 1.5                                     # "aerogel ... 'soft catching' any particles" for how probes catch dust
            if fit == 0:
                continue
            # the asked point weighs more than the page's topic: "levers" and "feeder roots" are said in few sentences,
            # "carillon" and "root" in most of them (word_weights)
            score = fit + 1.2 * sum(weight.get(w, 1.0) for w in shared) + (1.0 if named else 0) + 0.4 / (1 + rank) + \
                (1.2 if summary else 1.0 / (1 + position / 6))
            if kind in ('why', 'works', 'howto') and DEFINITION.match(s) and not reason(s):
                score -= 1.5                                  # "Berkutchi means 'eagle man'" names the topic, answers nothing
            if OPENS_REFERRING.match(s) and not (kind == 'howto' and IMPERATIVE.match(s)):
                continue                                      # "This disrupts ..." leans on a sentence not quoted
            if kind == 'yesno':
                if re.search(r"(?i)\b(?:myth|no (?:scientific )?evidence|is (?:perfectly )?(?:safe|fine)|isn't (?:dangerous|harmful|bad)|"
                             r"is not (?:dangerous|harmful|bad)|not (?:necessary|needed)|unlikely to|there's no need|is safe)\b", s):
                    score += 1.5                              # a sentence that settles the question
                if re.search(r"(?i)\b(?:belief|common wisdom|many people (?:think|believe)|it is often said|old wives)\b", s) and \
                        not re.search(r"(?i)\b(?:myth|no evidence|not true|untrue|false)\b", s):
                    score -= 2.0                              # the claim being checked, not the answer
            if any(o['sentence'] == s for o in out):
                continue                                      # the engine's summary quoting the page's own sentence
            out.append(dict(score=score, sentence=s, result=r, have=have, rank=rank, position=position,
                            point=bool(strong & have)))
    # agreement: content words said on another page count for a sentence (a lone page's aside counts less)
    for c in out:
        others = set().union(*[o['have'] for o in out if o['result'] is not c['result']] or [set()])
        c['score'] += 0.25 * len((c['have'] - want) & others - web_search.STOP) ** 0.5
    out.sort(key=lambda c: -c['score'])
    return out


def compose(question, kind, picked):
    from . import web_search
    sources = []
    for c in picked:
        if c['result'] not in sources:
            sources.append(c['result'])
    names = ', '.join(web_search.link(r) for r in sources[:3])
    if kind == 'howto':
        body = 'Here is what the guides I found suggest:\n\n' + '\n'.join(f'{i}. {c["sentence"]}' for i, c in enumerate(picked, 1))
    else:
        lead = {'why': 'From what I found', 'works': 'From what I found', 'compare': 'From what I found',
                'yesno': 'From what I found', 'amount': 'From what I found', 'what': 'From what I found'}.get(kind, 'From what I found')
        body = lead + ': ' + ' '.join(c['sentence'] for c in picked)
    return body + f'\n\nSources: {names}', sources


LOOSE = re.compile(r"^chat/(?:topic-card|relation-evidence|local-knowledge|conversation-grounded-explanation|web-exact|"
                   r"web-wikipedia[\w-]*|web-checked|core-knowledge|everyday|general-answer[\w-]*|semantic-everyday|"
                   r"core-decision|topic-pack)$")
LOOSE_WORDS = {'best', 'way', 'easiest', 'good', 'tell', 'need', 'some', 'start', 'better', 'long', 'much', 'often', 'have',
               'has', 'different', 'sometimes', 'make', 'made', 'does', 'really', 'actually', 'usually', 'happen', 'work', 'what', "what's", 'without', 'not', 'take', 'takes', 'down', 'up', 'get', 'can', 'should'}
CITED = re.compile(r"\[([^\]]+)\]\((?:https?:)?[^)]*\)")


def misses(question, reply):
    """A stored or encyclopedia reply that is not about what was asked: its source's title does not name the subject
    ("Quark (dairy product)" for sour milk, "Pink Flamingos" for flamingos), or it never says the asked thing about it
    ("snow crystals" for why ice floats, how a microwave heats for cleaning one)."""
    if not isinstance(reply, dict) or not LOOSE.match(str(reply.get('route', ''))):
        return ''
    kind = kind_of(question)
    if kind not in ('why', 'works', 'howto', 'amount'):
        return ''
    subject = head(question)
    focus = set(content(question)) - subject - excluded(question) - \
        {_stem(w) for w in LOOSE_WORDS}
    text = str(reply.get('response', ''))
    body = re.split(r"\n\s*Sources?:", text)[0]
    said = {_stem(w) for w in re.findall(r"[a-z][a-z'-]+", body.lower())}
    titles = [str(s.get('source') or s.get('title') or '') for s in reply.get('sources') or [] if isinstance(s, dict)]
    titles = [t for t in titles if t] or CITED.findall(text)
    named = [re.sub(r"^wikipedia:\s*", '', t, flags=re.I) for t in titles if not re.search(r"(?i)wordnet|wikidata|^https?:|\.\w{2,3}\)?$", t)]
    if named and subject:
        title_words = {_stem(w) for w in re.findall(r"[a-z][a-z'-]+", re.sub(r"\s*\(.*", '', named[0]).lower())}
        if not subject & title_words:
            return 'title'                                # "Quark (dairy product)" for sour milk, "Propolis" for honey
        try:
            from . import why_search
            if why_search.named_work(named[0], body[:300], question):
                return 'work'                             # "Pink Flamingos" (a film), "Blue Suede Shoes" (a song)
        except Exception:
            pass
    if 'topic-card' in str(reply.get('route')) and subject and not subject & {_stem(w) for w in re.findall(r"[a-z][a-z'-]+", body.lower())[:8]}:
        return 'card'                                     # a stored fact whose subject is something else ("Gobos are ...")
    missing = focus - said
    return 'focus' if focus and 2 * len(missing) >= len(focus) else ''


def answer(question):
    """A short answer from web pages for an everyday knowledge question, or None."""
    if os.environ.get('CAEL_WEB_SEARCH', '1') == '0' or os.environ.get('CAEL_WEB_EXPLAIN', '1') == '0':
        return None
    from . import web_search
    if len(question) > 240 or '```' in question or not re.search(r"\?\s*$|^\s*(?:how|why|what|is|are|can|should|does|do)\b", question, re.I):
        return None
    kind = kind_of(question)
    if kind == 'other':
        return None
    out = _answer_kind(question, kind)
    if out is None and kind == 'howto' and re.match(r"(?i)\s*how\b", question):
        # "How do astronomers predict meteor storms" reads as a method done by people; when no page gives steps,
        # it is still a question about how something works
        out = _answer_kind(question, 'works')
    return out


def _answer_kind(question, kind):
    found, snippets = pages(question, kind)
    if not found and not snippets:
        return None
    ranked = candidates(question, kind, found, snippets)
    if not ranked:
        return None
    limit = 4 if kind == 'howto' else 2 if kind in ('what', 'amount', 'yesno', 'why') else 3
    if kind in ('howto', 'works') and any(c['point'] for c in ranked):
        # a step or mechanism must say something of the asked point, not only name the topic: "Look for operators who
        # name their berkutchi partners" is about eagle hunting, not about training the eagle to return
        ranked = [c for c in ranked if c['point']]
    picked = []
    for c in ranked:
        if c['score'] < ranked[0]['score'] * 0.6:
            break
        if kind == 'why' and not reason(c['sentence']):
            continue                                          # a why answer is made of causes
        if re.search(r"(?i)\b(?:several|a number of|many|various|multiple|different) (?:factors|reasons|things|causes)\b(?!\s*(?:,|:|such as|including|like))",
                     c['sentence']) and not re.search(r",.*,", c['sentence']):
            continue                                          # "due to several factors" names none of them
        if kind == 'howto' and (DEFINITION.match(c['sentence']) or
                                not IMPERATIVE.match(c['sentence']) and STRONG_CAUSE.search(c['sentence'])):
            continue                                          # "Berkutchi means 'eagle man'", "The reason you can hear ..." are not steps
        if kind == 'howto' and not (IMPERATIVE.match(c['sentence']) or YOU_CAN.search(c['sentence']) and len(picked) < 1
                                    or re.search(r"(?i)\b(?:ripe|ready|done|means)\b", c['sentence'])):
            continue                                          # steps, not the page's scene-setting
        if any(len(c['have'] & p['have']) / max(1, len(c['have'] | p['have'])) > 0.45 for p in picked):
            continue                                          # the same point twice
        if sum(1 for p in picked if p['result'] is c['result']) >= (3 if kind == 'howto' else 2):
            continue
        picked.append(c)
        if len(picked) >= limit:
            break
    if kind == 'howto' and len(picked) < 2:
        return None
    if kind == 'why' and not any(reason(p['sentence']) for p in picked):
        return None
    body, sources = compose(question, kind, picked)
    return dict(route=f'chat/web-explain-{kind}', response=body,
                sources=[dict(source=r.title or r.domain(), url=r.url) for r in sources],
                details=f'Web pages read for a "{kind}" question; sentences kept for doing the asked job, naming the subject and '
                        f'agreeing across pages (web_explain.py). Quoted as written, with the pages named. No neural model.')
