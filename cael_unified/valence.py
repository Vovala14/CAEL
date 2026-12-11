"""How good or bad something sounds, read from word meanings rather than from word lists.

A small fixed seed of plain feeling words ("good", "pleasant", "pain", "damage", ...) gets +1 or -1. Any other word
gets the leaning of its dictionary meaning (WordNet, dictionary.py): its synonyms, similar words, the words it is a
kind of, and its antonyms (flipped) count first; the content words of its definition count next, read the same way
one level down. So "undefeated" (victorious) leans good, "betrayal" (treachery, dishonesty) bad, "bliss" (a state of
extreme happiness) good, and "squeak" (a short high-pitched noise) neither, without listing any of them.

A sentence's valence adds its words, flips a word after a negation ("isn't", "never", "no"), and lets the last clause
after a turn ("but", "now", "until", a dash) count double: "Eating alone used to feel weird, now I love it" is good.
No learning, no stored answers.
"""
import re
from functools import lru_cache

SEED_GOOD = set('good nice excellent fortunate correct superior happy happiness pleasant pleasure pleasing joy joyful '
                'love enjoy enjoyable delight delightful beautiful beauty calm relaxed comfortable comfort satisfying '
                'satisfaction success successful win victory benefit useful helpful kind wonderful glad grateful '
                'peaceful favorable favourable admire praise reward lucky cheerful warmth cozy cosy fun amusing'.split())
SEED_BAD = set('bad nasty poor negative unfortunate wrong inferior sad sadness unpleasant pain painful fear hate annoy '
               'annoying annoyance damage harm fail failure loss broken dirty trouble difficult difficulty error mistake '
               'anger angry disappointment disappoint waste hurt injury ugly sick illness unlucky awkward embarrassing '
               'embarrassment dangerous danger accident worry anxiety stress tired boring disgusting bitter die death '
               'kill evil crime dishonest dishonesty destroy ruin cheat incorrect inaccurate'.split())
NEGATION = re.compile(r"(?i)^(?:not|no|never|nothing|none|nobody|noone|without|cannot|can't|won't|don't|doesn't|didn't|isn't|aren't|"
                      r"wasn't|weren't|hardly|barely|zero)$")
TURN = re.compile(r"(?i)\s+(?:but|yet|though|although|until|now|instead|except)\s+|\s*[—–]\s*|\s+-\s+|;\s*")
WORD = re.compile(r"[A-Za-z][A-Za-z'-]*")
SMALL = set('a an the of to in on at by for with from into onto over under and or so as is are was were be been being '
            'it its this that these those my your our their his her i you we they he she me him them us up out off '
            'just very really still even all some any every each one two three four five ten first last half '
            'something someone thing things way time day week minute minutes hour hours morning night today'.split())


def _base(word):
    try:
        from . import dictionary
        return dictionary.senses(word.lower())[0] or []
    except Exception:
        return []


@lru_cache(maxsize=20000)
def word(w, depth=3):
    """Leaning of one word in [-1, 1]; 0 when its meaning says nothing either way."""
    w = w.lower().strip("'")
    if w in SEED_GOOD:
        return 1.0
    if w in SEED_BAD:
        return -1.0
    if len(w) < 3 or w in SMALL or depth <= 0:
        return 0.0
    senses = _base(w)[:2]
    if not senses:
        return 0.0
    votes, weight = 0.0, 0.0
    for rank, s in enumerate(senses):
        share = 1.0 if rank == 0 else 0.5
        near = [x for x in list(s[3]) + list(s[5]) + list(s[6]) if ' ' not in x and x.lower() != w]
        for x in near:
            seeded = x.lower() in SEED_GOOD or x.lower() in SEED_BAD
            v = (1.0 if x.lower() in SEED_GOOD else -1.0) if seeded else 0.7 * word(x, depth - 1)
            if v:
                votes += share * v
                weight += share
        for pair in s[4]:                              # antonym pairs: [this word, its opposite]
            x = pair[-1] if isinstance(pair, (list, tuple)) else pair
            v = 1.0 if x.lower() in SEED_GOOD else -1.0 if x.lower() in SEED_BAD else 0.0
            if v:
                votes -= share * v
                weight += share
        gloss = [g for g in WORD.findall(s[1]) if g.lower() not in SMALL and len(g) > 2]
        flip = 1.0
        for g in gloss:
            if NEGATION.match(g) or g.lower() in ('lacking', 'free', 'freedom', 'absence', 'avoid', 'avoiding'):
                flip = -1.0
                continue
            v = word(g, depth - 1) if g.lower() not in (SEED_GOOD | SEED_BAD) else (1.0 if g.lower() in SEED_GOOD else -1.0)
            if v:
                votes += 0.5 * share * flip * v
                weight += 0.5 * share
    if not weight:
        return 0.0
    return max(-1.0, min(1.0, votes / max(weight, 1.0)))


def clauses(text):
    return [c for c in TURN.split(text or '') if c and c.strip()]


@lru_cache(maxsize=20000)
def part(w):
    try:
        from .ask_parts import top_pos
        return top_pos(w.lower())
    except Exception:
        return ''


@lru_cache(maxsize=5000)
def removes(w):
    """True for a word that takes away what follows ("stopped the false alarms", "takes the ache off", "without
    fuss"), read from its meaning: to stop, end, remove, prevent or free from something."""
    if w.lower() in ('without', 'rid', 'minus'):
        return True
    for s in _base(w)[:1]:
        if s[0] == 'verb' and re.match(r"(?i)(?:put an end|cause to (?:stop|cease)|come to a halt|remove|get rid|"
                                       r"prevent|free from|relieve|ease|cure|stop\b|cease|save from|refrain from harm)", s[1]):
            return True
    return False


def secures(w):
    """True for a word whose meaning is making something sound or sure: repairing, correcting, testing, checking,
    approving ("the last bug FIX", "after the safety CHECK", "once it's REVIEWED"), read from its first sense."""
    for s in _base(w)[:1]:
        if s[0] in ('verb', 'noun') and re.search(r"(?i)\b(?:repair\w*|restor\w*|mend\w*|correct\w*|put (?:\w+ )?in "
                                                   r"(?:working )?order|in working order|examin\w*|inspect\w*|"
                                                   r"verif\w*|ascertain|make sure|make certain|test\w*|approv\w*|"
                                                   r"sanction\w*|confirm\w*)\b", s[1]):
            return True
    return False


def _noun_senses(w):
    try:
        from . import dictionary
        return dictionary.senses(w.lower(), 'noun')[0][:2]
    except Exception:
        return []


@lru_cache(maxsize=5000)
def noun_leaning(w):
    """Leaning of a word read as a thing ("after THE STORM passes"), from its two commonest noun meanings: a storm is
    'a violent weather condition', so it leans bad even though the verb 'storm' says little."""
    ss = _noun_senses(w)
    return sum(sentence(s[1])[0] for s in ss) / len(ss) if ss else 0.0


@lru_cache(maxsize=5000)
def informs(w):
    """True for a thing whose outcome tells you something: questioning, a test, a contest, a vote, a verdict ("after my
    other INTERVIEW", "once the EXAM is marked"), read from its noun meanings."""
    return any(re.search(r"(?i)\b(?:information|evaluat\w*|assess\w*|judg\w*|select\w*|decid\w*|decision|verdict|"
                         r"outcome|contest|compet\w*|test\w*|suitability|find out|measur\w*)\b", s[1])
               for s in _noun_senses(w))


@lru_cache(maxsize=5000)
def commits(w):
    """True for an act that binds you to something: accepting, signing, buying, booking, choosing ("ACCEPT the offer
    now"), read from its first verb meanings."""
    try:
        from . import dictionary
        ss = dictionary.senses(w.lower(), 'verb')[0][:3]
    except Exception:
        return False
    return any(re.search(r"(?i)\b(?:assent|affirmative|agree\w*|commit\w*|obligation|purchase|reserve|engage|"
                         r"undertak\w*|choose|decid\w*|enlist|enrol\w*)\b", s[1]) for s in ss)


def clause(text):
    """A clause's leaning. What happens (verbs, and words describing the outcome) counts in full; a word describing a
    thing in passing ("my FAVOURITE backpack") counts a third; a negation, or a word that removes something ("stopped
    the alarms", "took the ache off"), turns the leaning of what it governs around."""
    words = WORD.findall(text or '')
    score, flip_left, removed, bad_noun = 0.0, 0, False, 0.0
    has_event = any(part(w) == 'verb' and not w.lower().endswith('ing') for w in words)
    skip = -1
    for i, w in enumerate(words):
        if i == skip:
            continue
        if NEGATION.match(w):
            nxt = ' '.join(words[i + 1:i + 3]).lower()
            if re.match(r"(?:beats?|compares?|tops?|(?:feels?|is|tastes?|sounds?|smells?|looks?) (?:better|nicer|best))\b", nxt):
                score += 1.0                           # "nothing beats ...", "nothing feels better than ...": the best
                continue
            rest = ' '.join(words[i + 2:]).lower()
            if w.lower() == 'nothing' and i + 1 < len(words) and part(words[i + 1]) == 'verb' and \
                    re.search(r"\b(?:like|than|faster|better|more|quite like)\b", rest):
                # "nothing KILLS the mood faster than ...", "nothing REFRESHES a boring commute like ...": what follows
                # "like"/"than" is the strongest at that verb; the clause is the verb's leaning, whatever else it names
                v = word(words[i + 1])
                return 1.5 if v >= 0 else -1.5
            flip_left = 3
            continue
        if w.lower() in ('off', 'away'):
            if bad_noun < 0:                           # "the ACHE off": the bad thing just named is gone
                score -= 2 * bad_noun
                bad_noun = 0.0
            continue                                   # otherwise a particle: "snapped clean off"
        if removes(w):
            removed = True                             # until the end of the clause: "stopped the false alarms"
            continue
        v = word(w)
        if abs(v) < 0.15:
            v = 0.0                                    # a faint leaning from a long chain of meanings is noise
        if not v:
            continue
        nxt = words[i + 1] if i + 1 < len(words) else ''
        if part(w) == 'adjective' and nxt and part(nxt) == 'noun' and has_event:
            v /= 3                                     # describes a thing; it is not what happened (a remark with
            #                                            no verb, "A peaceful walk by the river", is its adjectives)
        elif part(w) == 'noun':
            # a thing ("tab", "backpack") is not a feeling; only a noun whose meaning leans clearly counts ("ache",
            # "comfort", "stress")
            v = v / 2 if abs(v) >= 0.45 else 0.0
        elif part(w) == 'verb':
            # what happened counts most, but only a verb whose meaning leans clearly ("ruin", "enjoy"); an action
            # ("squeak", "rock", "shook") gets a faint leaning from its definition that says nothing about the feeling
            v = 1.5 * v if abs(v) >= 0.45 else 0.0
        if flip_left:
            v, flip_left = -v, flip_left - 1
        if removed and v < 0:
            v = -v
        bad_noun = v if (part(w) == 'noun' and v < 0) else bad_noun
        score += v
    return score


def sentence(text):
    """(score, first clause score, last clause score): the last clause after a turn counts double."""
    parts = clauses(text)
    if not parts:
        return 0.0, 0.0, 0.0
    scores = [clause(p) for p in parts]
    total = sum(scores) + (scores[-1] if len(scores) > 1 else 0.0)
    return total, scores[0], scores[-1]
