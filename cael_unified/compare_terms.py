"""The difference between two everyday things, from the dictionary (chat plan step 3, 8 December 2026).

"What's the difference between a lake and a pond?" had three kinds of reply: an authored comparison (good), two
encyclopedia openings (fine when they are the two subjects' own articles, wrong when they are not: "Powwow Pond" for
a pond), or a general shell. This pattern reads the two terms from the question, takes for each the dictionary sense
that fits the other (a "bond" next to "stock" is the financial bond, not a chemical one), and sets them side by side.
When one definition is made from the other ("pond: a small lake"), that is said plainly. Offline; no neural model.
"""
import re

PAIR = re.compile(r"(?i)\bdifference(?:s)?\s+between\s+(?:an?\s+|the\s+)?(?P<a>[a-z][a-z' -]{1,40}?)\s+and\s+(?:an?\s+|the\s+)?"
                  r"(?P<b>[a-z][a-z' -]{1,40}?)(?:\s+(?:in|for|when|on|at|as)\b[^?]*)?\s*\??\s*$")
VS = re.compile(r"(?i)^\s*(?:an?\s+|the\s+)?(?P<a>[a-z][a-z' -]{1,40}?)\s+(?:vs\.?|versus|or)\s+(?:an?\s+|the\s+)?(?P<b>[a-z][a-z' -]{1,40}?)"
                r"\s*[:,]?\s*(?:what'?s the difference|which is (?:which|better))?\s*\??\s*$")
WORD = re.compile(r"[a-z]+")
STOP = set("a an the of or and in on to for with by from as is are be that which usually often especially some any "
           "something someone made used make use having has have its it their than more most very".split())


def terms(question):
    m = PAIR.search(question) or VS.match(question)
    if not m:
        return None
    a, b = (re.sub(r"\s+", " ", m[g].strip(" '-")).lower() for g in ('a', 'b'))
    if not a or not b or a == b or len(a.split()) > 3 or len(b.split()) > 3:
        return None
    return a, b


def _nouns(term):
    from . import dictionary
    for form in (term, term.replace(' ', '_'), term.replace(' ', '-'), re.sub(r's$', '', term)):
        try:
            found = dictionary.senses(form)[0]
        except Exception:
            found = []
        nouns = [s for s in found if s and s[0] == 'noun']
        if nouns:
            return nouns[:6]
    return []


def _words(text):
    return {w[:6] for w in WORD.findall(text.lower()) if w not in STOP and len(w) > 2}


def _gloss(sense):
    return re.sub(r"^\([a-z ]+\)\s*", '', sense[1]).strip()


def senses(a, b):
    """The pair of senses that fit each other best: shared defining words, then the earlier (commoner) sense."""
    na, nb = _nouns(a), _nouns(b)
    if not na or not nb:
        return None
    best = None
    for i, sa in enumerate(na):
        for j, sb in enumerate(nb):
            wa, wb = _words(_gloss(sa)) | {a[:6]}, _words(_gloss(sb)) | {b[:6]}
            score = len(wa & wb) * 2 - 0.6 * (i + j) + (2 if a[:5] in _gloss(sb).lower() or b[:5] in _gloss(sa).lower() else 0)
            if best is None or score > best[0]:
                best = (score, sa, sb)
    return best[1], best[2]


def reply(question):
    pair = terms(question)
    if not pair:
        return None
    a, b = pair
    found = senses(a, b)
    if not found:
        return None
    ga, gb = (_gloss(s) for s in found)
    if len(ga) < 12 or len(gb) < 12:
        return None
    lines = [f"**{a.capitalize()}**: {ga}.", f"**{b.capitalize()}**: {gb}."]
    art = lambda w: ('an ' if w[0] in 'aeiou' else 'a ') + w
    # "pond: a small lake": the other term heads the definition (not "used in baking powders")
    kind = lambda term, gloss: re.match(r"(?:an?\s+)?(?:(?!of\b|in\b|used\b|for\b|with\b)[a-z-]+,?\s+){0,3}?" + re.escape(term) + r"s?\b",
                                        gloss.lower())
    if kind(a, gb):
        lines.append(f"So {art(b)} is a kind of {a}; the definition above says how it differs.")
    elif kind(b, ga):
        lines.append(f"So {art(a)} is a kind of {b}; the definition above says how it differs.")
    body = '\n\n'.join(lines)
    return dict(route='chat/compare-dictionary', sources=[dict(source='WordNet 3.1 (Princeton University)', url='https://wordnet.princeton.edu/')],
                response=f"Side by side, from the dictionary:\n\n{body}\n\nIf you tell me what you need them for, I can say which "
                         f"difference matters most.",
                details='Two dictionary senses chosen to fit each other (compare_terms.py). No neural model.')
