"""Everyday knowledge cards: advice for a kind of situation, with the conditions under which it applies.

A card is data, not code (cael_unified/cards/*.json):

    id       a short name, e.g. "home.kettle-limescale"
    area     home, garden, car, health, child, pet, money, work, people, travel, food, tech, learning...
    needs    signal patterns that must all appear (who or what + what is happening); {CHILD}, {PET}, {OLDER} expand
    avoid    patterns that rule the card out ("buy", "recipe"...)
    goal     what the person must be after for the card to fit: fix, choose, make, learn, plan, cope (empty = any)
    generic  true for catch-all cards (used only when nothing else fits)
    broad    true for a whole field (car trouble, pet behaviour): any narrower card wins
    points   the advice, most important first

One shared matcher applies the same checks to every card:
  - each signal must be asserted, read by the scope automaton (scope.py): not negated ("aren't dusty"), resolved
    ("fixed now"), reported about someone else ("she said") or only possible ("might want") in a statement;
  - the person's purpose must fit the card's goal (removing glitter is not using it for a craft);
  - no avoid pattern anywhere in the conversation;
  - nothing when the person says they only want to be listened to.
Files load in order: core.json, then the area files, then generic.json last, and the first card that fits wins.
"""
import json
import math
import os
import re
from functools import lru_cache
from pathlib import Path

from . import phrasing, scope, understand, word_senses

DIR = Path(__file__).resolve().parent / 'cards'
MACROS = {
    'CHILD': r"\b(?:toddler|baby|son|daughter|kids?|children|child|boy|girl|grandson|granddaughter|teen|teenager|teenage|"
             r"(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
             r"seventeen)-year-old)\b",
    'PET': r"\b(?:dog|dogs|puppy|cat|cats|kitten|rabbit|pet)\b",
    'OLDER': r"\b(?:elderly|grandmother|grandfather|grandma|grandad|grandpa|mum|mom|dad|father|mother|parent|aunt|uncle|[789]\d)\b",
}
ANY = ('.*', r'.*')
LISTEN = re.compile(r"(?i)\b(?:just (?:want|need) to (?:vent|talk|rant|get it off)|don't (?:want|need) (?:any )?advice|"
                    r"(?:just|only) (?:listen|need someone to listen)|not looking for (?:advice|solutions))\b")
CHOOSE = re.compile(r"(?i)\b(?:which (?:one|kind|type|brand|model)|what (?:kind|type|brand|model)|best (?:one|brand|model|type)|"
                    r"(?:should|shall) i (?:buy|get|choose|pick)|recommend (?:a|an|one|any)|worth buying|thinking of buying)\b")
MAKE = re.compile(r"(?i)\b(?:how (?:do|can|would|should) (?:i|we|you) decorate|"
                  r"for a (?:craft|project|card|costume|party)|crafts?|decorat\w*|recipe for)\b")
FIXING = re.compile(r"(?i)\b(?:get rid|remove|removing|clean\w*|off|out of|stop\w*|fix\w*|repair\w*|unblock\w*|spilled|spilt|"
                    r"everywhere|stuck|stain\w*)\b")


class Card:
    __slots__ = ('id', 'area', 'needs', 'avoid', 'goal', 'generic', 'broad', 'tier', 'urgent', 'verdict', 'points', 'source', 'raw_needs', 'yes',
                 'fallback', 'branches', 'ask')

    def __init__(self, d, source):
        self.id = d['id']
        self.area = d.get('area', '')
        self.raw_needs = [expand(n) for n in d['needs']]
        self.needs = [None if n in ANY else re.compile(n, re.I) for n in self.raw_needs]
        self.avoid = [re.compile(expand(a), re.I) for a in d.get('avoid', [])]
        self.goal = set(d.get('goal') or [])
        self.generic = bool(d.get('generic'))
        self.broad = bool(d.get('broad'))                  # a whole field (car trouble, pet behaviour): a narrower card wins
        self.tier = 2 if self.generic else 1 if self.broad else 0
        self.verdict = d.get('verdict')                    # a fixed answer to yes/no questions (scams: no)
        self.urgent = bool(d.get('urgent'))                # safety: act-now advice replaces any reply that misses it
        self.points = list(d['points'])
        self.yes = list(d.get('yes', []))                  # example sentences: part of what the card is about
        self.source = source
        self.fallback = bool(d.get('fallback'))           # an area-level answer, used only when no other card fits
        # the first check depends on a detail ("still cold" vs "not cold"): each branch is a pattern and the point to
        # give first when the conversation says it; with no branch said, `ask` names the detail that decides it
        self.branches = [(re.compile(expand(b['when']), re.I), b['first']) for b in d.get('branches', [])]
        self.ask = d.get('ask', '')

    @property
    def focus(self):
        """The first signal (who or what the card is about), or None for broad cards."""
        if self.generic or self.needs[0] is None:
            return None
        return self.raw_needs[0]


def expand(pattern):
    return re.sub(r'\{(CHILD|PET|OLDER)\}', lambda m: MACROS[m.group(1)], pattern)


def _order(path):
    return (0 if path.stem == 'core' else 2 if path.stem == 'generic' else 1, path.stem)


@lru_cache(maxsize=1)
def deck():
    cards = []
    seen = set()
    for path in sorted(DIR.glob('*.json'), key=_order):
        for d in json.loads(path.read_text(encoding='utf-8')):
            if d['id'] in seen:
                raise ValueError(f'duplicate card id {d["id"]} in {path.name}')
            seen.add(d['id'])
            cards.append(Card(d, path.name))
    return cards


def purpose(text):
    """What the person is clearly after in their last turn: choose, make, fix, or None when it doesn't say."""
    if CHOOSE.search(text):
        return 'choose'
    if MAKE.search(text) and not FIXING.search(text):
        return 'make'
    if FIXING.search(text):
        return 'fix'
    return None


@lru_cache(maxsize=512)
def _cells(turn):
    return scope.read(turn)


def _strength(rx, turns):
    """Length of the longest asserted match of a signal (0 when none); -1 when the signal was said to be resolved."""
    best = 0
    resolved = False
    for t in turns:
        q = t.rstrip().endswith('?')
        cells = _cells(t)
        for m in rx.finditer(t):
            if scope.state_at(cells, m.start()) == 'X':
                resolved, best = True, 0                   # "aren't dusty any more" rules it out, unless it comes back later
            elif scope.asserted(cells, m.start(), question=q):
                resolved = False
                best = max(best, len(m.group()) or 1)
    if resolved and not best:
        return -1
    return best


def score(card, turns):
    """0 when the card doesn't fit; otherwise how much of the conversation its signals cover (longer, more signals = more specific)."""
    if any(a.search(t) for a in card.avoid for t in turns):
        return 0
    want = purpose(turns[-1])
    if card.goal and want in ('choose', 'make') and want not in card.goal:
        return 0                                           # removing glitter is not using it for a craft
    total = 0
    for i, rx in enumerate(card.needs):
        if rx is None:
            continue
        s = _strength(rx, turns if i else [_owned_elsewhere(card, rx, _said(t)) for t in turns])
        if s <= 0:
            return 0
        total += s
    return total or 1


# ---------------------------------------------------------------- whose alarm is it?
# A card's subject can be a general word that other things own: "alarm keeps beeping" is the smoke-alarm card's
# subject, but in "the fridge alarm keeps beeping" the alarm belongs to the fridge, and gas-leak steps answer a
# different appliance (VM test, 8 December 2026). A subject match counts only when the noun just before it is not
# another subject the deck knows (fridge, car, phone...) that this card never mentions.
_TOKEN = re.compile(r"[a-z]+")
_GLUE = re.compile(r"(?:\\[bwdsB]|\(\?[:!=<]+|[()?|*+\[\]{}^$\\.])")
_FUNCTION = set('''a an the my our your his her their its this that these those some any every no not and or but of in on at to
for with from by is are was were be been has have had do does did can could will would should may might must very really so
too also just still again keeps keep kept new old other another one two three all both each own'''.split())


@lru_cache(maxsize=1)
def _deck_subjects():
    """Words that name the subject (first signal) of some card: the things the deck tells apart."""
    found = set()
    for c in deck():
        if c.generic or not c.raw_needs or c.raw_needs[0] in ANY:
            continue
        found.update(w for w in _TOKEN.findall(_GLUE.sub(' ', c.raw_needs[0]).lower()) if len(w) >= 3)
    return frozenset(found)


@lru_cache(maxsize=4096)
def _card_words(card_id):
    c = next(c for c in deck() if c.id == card_id)
    text = ' '.join(c.raw_needs + c.yes + c.points + [c.id.replace('-', ' ').replace('.', ' ')]).lower()
    return frozenset(_TOKEN.findall(_GLUE.sub(' ', text)))


@lru_cache(maxsize=4096)
def _noun(word):
    """True when the word's commonest sense is a noun ("fridge", "car"), not a verb ("stop spending", "get eczema")."""
    try:
        from . import ask_parts
        return ask_parts.top_pos(word) == 'noun'
    except Exception:
        return False


def _owned_elsewhere(card, rx, turn):
    """The turn with every subject match blanked out whose head noun is owned by another known subject ("fridge alarm"
    for a smoke-alarm card), so only the card's own subject counts."""
    out = turn
    for m in rx.finditer(turn):
        before = turn[:m.start()].rstrip()
        prev = re.search(r"([A-Za-z]+)$", before)
        if not prev or before[-1:] in '.,;:!?':
            continue
        word = prev.group(1).lower()
        if word in _FUNCTION or word.endswith(('ing', 'ed', 'ly')):
            continue                                   # "our CO alarm", "the beeping alarm": not an owner noun
        if word in _deck_subjects() and _noun(word) and word not in _card_words(card.id) and word + 's' not in _card_words(card.id):
            out = out[:m.start()] + ' ' * (m.end() - m.start()) + out[m.end():]
    return out


def _one_word(card, turns):
    """True when one word is all the evidence for a card that needs two things: "a group trip" is both the subject and
    the problem of the tripping-electrics card ("trip" | "trips?"), which says nothing about what else was said."""
    real = [(n, raw) for n, raw in zip(card.needs, card.raw_needs or []) if n is not None and raw not in ANY]
    if len(real) < 2:
        return False
    first = {(i, m.start(), m.end()) for i, t in enumerate(turns) for m in real[0][0].finditer(_said(t))}
    if not first:
        return False
    for rx, _ in real[1:]:
        others = [(i, m.start(), m.end()) for i, t in enumerate(turns) for m in rx.finditer(t)]
        if others and all((i, s, e) in first and ' ' not in turns[i][s:e] for i, s, e in others):
            return True                                # every match of this need is the same single subject word
    return False


def with_branch(card, ps, turns):
    """The points with the branch the conversation describes first ("it's still cold" -> check the door and the alarm
    setting; "not cold at all" -> check power and the vents). With no branch described, the card's own points and one
    line naming the detail that decides the first check."""
    if card is None or not getattr(card, 'branches', None):
        return ps
    said = [t for t in turns if t]
    chosen = [first for rx, first in card.branches if any(rx.search(t) for t in said)]
    rest = [p for p in ps if p not in chosen]
    if chosen:
        return chosen[:1] + rest
    return rest + ([card.ask] if card.ask else [])


def fits(card, turns):
    return score(card, turns) > 0


def _enrich(turn):
    return synonyms(phrasing.enrich(_time_not_money(_read_unseen(turn))))


def _read_unseen(turn):
    """A rare or unknown word read through the dictionary ("cockatiel" -> parrot, "dogsitter" -> dog sitter,
    "barkign" -> barking), so the card patterns see a word they know (lexicon.py)."""
    if not turn or os.environ.get('CAEL_LEXICON', '1') == '0':
        return turn
    try:
        from . import lexicon
        return lexicon.rewrite(turn)[0]
    except Exception:
        return turn


# money words in their other senses: "spending hours outdoors" is time, "battery-saving settings" and "time-saving
# tips" are modifiers; neither is about money
_SPEND_TIME = re.compile(r"(?i)\bspend(?:s|ing)?\b(?=\s+(?:\d+|a few|several|many|long|whole|all|hours?|days?|weeks?|"
                         r"months?|time|the (?:day|night|evening|weekend|morning|afternoon)|my (?:day|time|evenings?|weekends?)))")
_COMPOUND_SAVING = re.compile(r"(?i)\b([a-z]+)-sav(?:ing|er|ers)\b")


def _time_not_money(turn):
    turn = _SPEND_TIME.sub('pass', turn or '')
    return _COMPOUND_SAVING.sub(lambda m: m.group(1) + '-sparing', turn)


def _sense_views(raw_turns):
    """Use original words to disambiguate before synthetic synonyms are appended."""
    evidence = tuple(word_senses.readings(turn) for turn in raw_turns)
    if not any(evidence):
        return None

    @lru_cache(maxsize=32)
    def view(card_id, count):
        expected = word_senses.advice_senses(card_id)
        if not expected:
            return None
        originals = raw_turns[:count]
        masked = [word_senses.mask_incompatible(t, reading, expected)
                  for t, reading in zip(originals, evidence)]
        return [_enrich(t) for t in masked] if masked != originals else None

    return view


def find(turns):
    """The best-fitting card for the conversation (a list of user turns), or None. Specific cards first: the one whose
    signals cover most of what was said (ties: deck order); broad (generic) cards only when no specific card fits."""
    turns = [t for t in turns if t]
    over = False
    if turns:
        hazards = active_hazards(turns)
        if hazards:
            key = next(iter(hazards))
            wanted = 'home.gas-smoke-safety' if key in _HOME_HAZARDS else key
            return next(c for c in deck() if c.id==wanted)
        over = _hazard_over(turns)
        # Prevent an inactive signal from resurfacing through the ordinary card ranking.
        turns = [' '.join(part for part in _HAZARD_CLAUSES.split(t) if not (
            any(rx.search(part) for rx in _HOME_HAZARDS.values()) and
            (_INACTIVE.search(part) or _CONDITIONAL.search(part) or over))) for t in turns]
        turns = [t for t in turns if t.strip()]
    if not turns or any(LISTEN.search(t) for t in turns):
        return None
    if explanation(turns):
        return None                                    # "How can pollen in lake sediment...?" wants an explanation, not advice
    sense_view = _sense_views(turns)
    turns = [_enrich(t) for t in turns]  # everyday wording -> the plain words the cards know
    # understand first: who, what stage of life, what area, what about; a card must fit that, not just share a word
    u = understand.understand([_said(t) for t in turns])   # the area and topic of what was said, not of synonyms
    best = _best(turns, u, sense_view, over=over)
    if best is None:
        # no card's patterns match the wording: match by meaning (shared words, the rare ones counting most) before
        # falling back to advice for the whole area
        return _by_meaning(turns, u, sense_view) or _fallback(turns, u)
    if len(turns) < 2:
        return best
    # topic continuity: the card the conversation opened with stays, unless the latest question itself brings in the
    # other card ("camping... with two kids" stays camping; "my laptop is slow... is it worth fixing?" moves on)
    opener = _best(turns[:1], u, sense_view, over=over)
    if opener is not None and opener is not best and opener.tier <= best.tier and fits(
            opener, _matching_turns(opener, turns, sense_view)):
        last = turns[-1]
        current = _matching_turns(best, turns, sense_view)[-1]
        asks_other = last.rstrip().endswith('?') and any(rx is not None and rx.search(current) for rx in best.needs)
        if not asks_other:
            return opener
    return best


# ---------------------------------------------------------------- advice or explanation
# Cards are advice for someone's situation. A question about how or why something works, whose subject is a thing and
# not a person ("Why do the ribs of an umbrella hinge...?", "How can pollen in lake sediment help...?", "What does a
# turbine's capacity factor compare?"), wants an explanation: no card, whatever words it shares with one.
EXPLAIN = re.compile(r"(?i)^\s*(?:(?:why|how) (?:do|does|did|can|could|might|would|will|is|are|was|were|should) "
                     r"(?!i\b|you\b|we\b|my\b|our\b|your\b|me\b|us\b|one\b|people\b|someone\b|it\b)"
                     r"(?!(?:\w+ ){0,3}(?:taxed|charged|paid|calculated|treated|split|refunded|claimed)\b)|"
                     r"how (?:does|do|did) .{1,50} (?:work|affect|change|differ|form|happen)\b|"
                     r"what (?:does|do|did) (?:a|an|the)\b|what (?:is|are) (?:a|an|the)\b.{0,60}\b(?:for|made of|called|used)\b|"
                     r"which (?:would|is|are|shows|tells)\b)")
PERSON = re.compile(r"(?i)\b(?:i|i'm|i've|i'd|my|me|we|we're|our|us|mine)\b")


def explanation(turns):
    """True when the latest question asks how or why something works, not about anyone's own situation."""
    last = turns[-1]
    return bool(EXPLAIN.search(last)) and not PERSON.search(' '.join(turns))


# ---------------------------------------------------------------- synonyms
# People use words the cards don't list ("my brakes squeaks", "I feel poorly"). A compact table from ConceptNet's
# synonym and word-form links (cael_unified/synonyms.json, CC BY-SA 4.0) maps such words to the words cards use; the
# mapped words are added to the turn like the phrasing step does, only for words said as true.
@lru_cache(maxsize=1)
def _synonym_table():
    try:
        return json.loads((Path(__file__).resolve().parent / 'synonyms.json').read_text(encoding='utf-8'))['words']
    except (OSError, ValueError, KeyError):
        return {}


def synonyms(turn):
    table = _synonym_table()
    if not turn or not table:
        return turn
    cells = None
    add = []
    for m in re.finditer(r"[A-Za-z]+", turn):
        w = m.group().lower()
        if len(w) < 4 or w in understand.STOP or w not in table:
            continue
        cells = cells if cells is not None else _cells(turn)
        if scope.asserted(cells, m.start(), question=turn.rstrip().endswith('?')):
            add += [x for x in table[w] if x not in add and not re.search(rf"\b{x}\b", turn, re.I)]
    return turn.rstrip() + SYNONYMS_MARK + ', '.join(add) + ').' if add else turn


# marks where the synonym words start: a synonym can be of another sense of the word ("trick" -> con, fox; "inflated"
# -> swollen; "gentle" -> weak), so it may complete what a card needs but not name the card's subject
SYNONYMS_MARK = ' (~ '


def _said(turn):
    """The turn without its synonym words."""
    i = turn.find(SYNONYMS_MARK)
    return turn if i < 0 else turn[:i]


# ---------------------------------------------------------------- matching by meaning
# A card's patterns list the ways people usually say its problem, but people say things in endless ways ("the bath takes
# ages to drain" is a slow drain). When no pattern matches, the question's words are compared with what each card is
# about (its signal words, examples and name), rare words counting most. A card is used only when it shares the
# subject (a word of its first signal), said as true, plus enough rare words, clearly ahead of the next card, and the
# understanding step agrees on area, stage and topic.
MEANING_MIN = 6.0         # summed rarity of the shared words
MEANING_MARGIN = 1.5      # ahead of the runner-up by at least this
MEANING_SIGNALS = 2       # shared words that belong to the card's signal patterns
# words that say how or when, not what about
PLAIN = {understand.stem(w) for w in '''awful terrible horrible bad worse good great nice lovely really last night day days week
weeks month months year years morning evening today yesterday tomorrow lately recently always never keep keeps getting get
got going thing things stuff lot bit little big small new old time times every much many way want need help problem
issue start started stop stopped feel feels think know like make made take takes ages hour hours minute minutes long term
use using used free space sign still safe ok okay right wrong best better way ways can't cannot won't don't
someone something anything nothing everything everyone anyone next end enough finish finished whole part'''.split()}


def _words(pattern):
    text = re.sub(r"\\[bwds]|\(\?[:!=<]+|[()?|*+\[\]{}^$\\.]", ' ', pattern)
    return {understand.stem(w) for w in re.findall(r"[a-z][a-z'-]+", text.lower()) if w not in understand.STOP and len(w) > 2}


@lru_cache(maxsize=1)
def _meaning_index():
    deck_ = [c for c in deck() if not c.fallback and not c.generic]
    docs = {}
    for c in deck_:
        docs[c.id] = understand.card_vocab(c) | {understand.stem(w) for w in c.id.split('.')[-1].split('-') if len(w) > 2}
    df = {}
    for c in deck_:                                    # rarity over everything a card says, advice included, so
        seen = docs[c.id] | {understand.stem(w) for p in c.points for w in re.findall(r"[a-z][a-z'-]+", p.lower())}
        for w in seen:                                 # general words ("night", "keep") don't count as rare
            df[w] = df.get(w, 0) + 1
    n = len(deck_)
    idf = {w: math.log((n + 1) / (k + 0.5)) for w, k in df.items()}
    subject = {c.id: (_words(c.raw_needs[0]) if c.needs and c.needs[0] is not None and not re.search(r'\{[A-Z]+\}', c.raw_needs[0])
                      else set()) for c in deck_}
    signal = {c.id: set().union(*[_words(n) for n in c.raw_needs if n not in ANY]) if c.raw_needs else set() for c in deck_}
    problem = {c.id: set().union(*[_words(n) for n in c.raw_needs[1:] if n not in ANY]) if len(c.raw_needs) > 1 else set()
               for c in deck_}
    for c in deck_:
        # the alternatives of the first signal, each as its own set of words ("forgot my password" | "tablet")
        alts = [_words(a) for a in _top_alternatives(c.raw_needs[0])] if c.needs and c.needs[0] is not None else []
        signal[c.id] = (signal[c.id], problem[c.id], [a for a in alts if a])
    return deck_, docs, idf, subject, signal


def _top_alternatives(pattern):
    """The pattern's alternatives at its outer level, each with its inner groups whole: "healthy (?:diet|snacks)|junk
    food" -> ["healthy (?:diet|snacks)", "junk food"], so "healthy snack" is one phrase of the card, not two."""
    body = re.sub(r"^\\b\(\?:(.*)\)\\b$", r"\1", pattern.strip())
    out, depth, start = [], 0, 0
    for i, ch in enumerate(body):
        if ch == '\\':
            continue
        if ch == '(' and (i == 0 or body[i - 1] != '\\'):
            depth += 1
        elif ch == ')' and (i == 0 or body[i - 1] != '\\'):
            depth -= 1
        elif ch == '|' and depth == 0:
            out.append(body[start:i])
            start = i + 1
    out.append(body[start:])
    return out


def _asserted_words(turns):
    """Stems of the content words said as true (not negated, resolved, reported or only possible)."""
    return set(_asserted_sources(turns))


def _asserted_sources(turns):
    """Each asserted stem with the word said that gave it: "bleeding" gives both "ble" and "bleed", one word, one piece
    of evidence (so agreement is counted in words said, never in stems)."""
    out = {}
    for t in turns:
        t = _said(t)                                   # matching by meaning uses the words said, not synonyms of them
        cells = _cells(t)
        q = t.rstrip().endswith('?')
        for m in re.finditer(r"[A-Za-z][A-Za-z'-]+", t):
            w = m.group().lower()
            if w in understand.STOP or len(w) <= 2:
                continue
            if scope.asserted(cells, m.start(), question=q):
                out.setdefault(understand.stem(w), w)
                for base in _lemmas(w):
                    out.setdefault(understand.stem(base), w)    # "aching" is "ache", whatever the stemmer makes of each
    return out


@lru_cache(maxsize=20000)
def _lemmas(word):
    """The dictionary forms a word may come from ("aching" -> "ache", "teeth" -> "tooth"), other than itself."""
    try:
        from . import dictionary
        return tuple(b for b in dictionary.bases(word)[1:] if len(b) >= 3 and dictionary.senses(b)[0] and dictionary.senses(b)[1] == b)
    except Exception:
        return ()


def _named_elsewhere(card, turns):
    """True when the card's own subject is not named but the words name the subject of a card in another area: shared
    symptom words ("grinding noise") then belong to that other thing, not to this card."""
    if card.needs and card.needs[0] is not None and any(card.needs[0].search(t) for t in turns):
        return False
    return any(other.area and other.area != card.area and not other.generic and not other.fallback
               and other.needs and other.needs[0] is not None and any(other.needs[0].search(t) for t in turns)
               for other in deck())


@lru_cache(maxsize=4096)
def _slot_words(card_id):
    """Stems of the fillers in a card's long alternations ("lost my (mum|dad|...|teacher)"): a slot, not evidence."""
    c = next(c for c in deck() if c.id == card_id)
    out = set()
    for group in re.findall(r"\(\?:([^()]*)\)", ' '.join(c.raw_needs or [])):
        if group.count('|') >= 11:
            out.update(understand.stem(w) for w in re.findall(r"[a-z]{3,}", group.lower()))
    return frozenset(out)


def _by_meaning(turns, u, sense_view=None):
    deck_, docs, idf, subject, signal = _meaning_index()
    if not _situation(turns):
        return None                                    # advice is for someone's situation, not a fact or a task
    source = _asserted_sources(turns)
    said = set(source)
    if not said:
        return None
    words = lambda stems: {source.get(w, w) for w in stems}    # independent evidence: distinct words said
    scored = []
    for c in deck_:
        shared = said & docs[c.id]
        if not shared:
            continue
        matching = _matching_turns(c, turns, sense_view)
        if matching is not turns:
            shared &= _asserted_words(matching)
        shared -= PLAIN
        rare = [w for w in shared if idf.get(w, 0) >= 2.0]
        sig, prob, alts = signal[c.id]
        strong = {w for w in shared & sig if idf.get(w, 0) >= 3.0}     # rare words from the card's own signals
        if len(words(rare)) < 2 or len(words(strong)) < MEANING_SIGNALS:
            continue                                   # two agreeing words said, not two stems of one word
        subj = strong & subject[c.id]
        if prob:                                       # like the card itself: its subject and what is happening to it
            if not subj or not (strong & prob) - subject[c.id]:
                continue
            # two of the card's signals, each shown by a word of its own: "power outlet" names only the thing ("power",
            # "outlets"), and says nothing of the "keeps tripping" the card is for, even where "power" is in both lists
            hits = [strong & _words(raw) for raw in c.raw_needs if raw not in ANY]
            if not any(words(hits[i]) - words(hits[j]) and words(hits[j]) - words(hits[i])
                       for i in range(len(hits)) for j in range(i + 1, len(hits))):
                continue
        elif not any(len(words(subj & a)) >= 2 and words((subj & a) - _slot_words(c.id)) for a in alts):
            # ("mum" and "teacher" are both fillers of "lost my (mum|...|teacher)": the phrase's own word must agree too)  # a one-signal card: two rare words of the same phrase
            continue
        s = sum(idf.get(w, 0) for w in shared)
        if s >= MEANING_MIN:
            scored.append((s, c))
    scored.sort(key=lambda x: -x[0])
    for i, (s, c) in enumerate(scored[:3]):
        nxt = scored[i + 1][0] if i + 1 < len(scored) else 0
        if s - nxt < MEANING_MARGIN:
            return None                                # two cards fit about equally: not sure enough to choose
        if any(a.search(t) for a in c.avoid for t in turns) or one_corner(c, turns):
            continue
        if not (said & subject[c.id]) and _named_elsewhere(c, turns):
            continue                                   # "bike chain ... grinding" names a bike, not the car card's brakes
        want = purpose(turns[-1])
        if c.goal and want in ('choose', 'make') and want not in c.goal:
            continue
        if understand.why_not(c, u, turns) is None:
            return c
    return None


# an area-level answer needs a personal situation or question about everyday life, not a task or a fact to look up
PERSONAL = re.compile(r"(?i)\b(?:i|i'm|i've|i'd|my|we|we're|we've|our|me|us)\b")
SITUATION = re.compile(r"(?i)\?|\b(?:keep|keeps|won't|can't|cannot|doesn't|isn't|aren't|hasn't|haven't|never|always|broken|problem|"
                       r"help|how (?:do|can|should|much|many|often|long|far)|should|worried|worry|struggl\w*|hate|too|again|"
                       r"hurts?|sore|stuck|need|want|wants|trying|tried|any (?:tips|advice|ideas)|is it (?:ok|normal|safe|worth))\b")
TASK = re.compile(r"(?i)^\s*(?:please\s+)?(?:write|tell me (?:a|about)|explain|define|translate|summari[sz]e|list|give me (?:a|an) "
                  r"(?:poem|story|joke|example)|what (?:is|are|was|were) (?:a|an|the)\b|who (?:is|was|were)|when (?:did|was|is)|"
                  r"calculate|solve|compute|code|draw|generate|make me)\b|\b(?:poem|story|joke|haiku|essay|python|javascript|sql|"
                  r"function|equation|capital of)\b")


# questions about how the world is, words or definitions: answered by lookup, not by advice for a situation
FACT = re.compile(r"(?i)\b(?:difference between|vs\.?|versus|what does .{1,30} mean|meaning of|is it true|did (?:a|the)|"
                  r"why (?:is|are|was|were|does|do|did) (?!my|our|i\b|we\b|me\b)|how (?:does|do) .{1,40} work\b|"
                  r"grammar|synonym|pronounc\w*)\b|[\"“”]|"
                  r"^\s*(?:where|when|what|which|who|how old)\b.{0,30}\b(?:born|birthday|birthplace|age|name|called|"
                  r"live|lives|from|work as|job)\b.{0,20}\?\s*$")   # "Where was my sister born?" is a memory question


# a statement about something around me that has gone wrong ("The litter tray smells awful", "Ants are coming in")
THINGS = re.compile(r"(?i)^\s*(?:(?:the|there(?:'s| is| are)|this|these|ants|mice|water|it)\b.{0,80}\b(?:won't|isn't|doesn't|"
                    r"stopped|keeps?|smells?|stinks?|broken|leak\w*|coming (?:in|out|through)|no longer|too|awful|terrible)|"
                    r"[\w'-]+(?: [\w'-]+)? (?:keeps?|won't|isn't|doesn't|has stopped|stopped|smells|stinks))\b(?![^?]*\?$)")


def _situation(turns):
    """Someone's own situation or question about everyday life: not a task, a fact or a question about words."""
    last = turns[-1]
    if TASK.search(last) or FACT.search(last):
        return False
    return bool(PERSONAL.search(' '.join(turns)) or THINGS.search(last))  # "I've got a verruca"; "the tray smells"


def _fallback(turns, u):
    """The area-level card for what the conversation is about, when CAEL understands the area but no specific card fits."""
    if not u.wide_area or not _situation(turns):
        return None
    for card in deck():
        if card.fallback and card.area == u.wide_area:
            # area-level advice must touch what was asked: "socks in deep drawers ... cheap" leans to money by one word,
            # but money advice says nothing about socks or drawers
            # with no signal of its own matched, two words said must agree with what it tells ("teacher" alone in a
            # story about calling the teacher "mum" is not a learning problem)
            return card if _touches(card, turns, need=2) and not one_corner(card, turns) else None
    return None


def _touches(card, turns, beyond=None, need=1):
    """True when what was said shares a content word with what the card tells (its points and examples), apart from
    the words that matched its signal (`beyond`)."""
    source = _asserted_sources(turns)
    said = set(source) - PLAIN
    if beyond is not None:
        said -= {understand.stem(m.group(0).lower()) for t in turns for m in beyond.finditer(_said(t))}
        said -= {understand.stem(w) for t in turns for m in beyond.finditer(_said(t))
                 for w in re.findall(r"[a-z][a-z'-]+", m.group(0).lower())}
    told = {understand.stem(w) for p in card.points + card.yes for w in re.findall(r"[a-z][a-z'-]+", p.lower())
            if w not in understand.STOP}
    idf = _meaning_index()[2]
    # "look" is in everything; "socks" or "deposit" says something; counted in distinct words said
    return len({source.get(w, w) for w in said & told if idf.get(w, 0) >= 3.0}) >= need


def _matching_turns(card, turns, sense_view):
    return (sense_view(card.id, len(turns)) if sense_view else None) or turns


def _ranked(turns, sense_view=None):
    out = []
    for card in deck():
        if card.fallback:
            continue
        matching = _matching_turns(card, turns, sense_view)
        # An avoid rule still sees the complete conversation.
        if matching is not turns and any(rule.search(turn) for rule in card.avoid for turn in turns):
            continue
        s = score(card, matching)
        if s > 0:
            out.append(((-card.tier, s), card))            # specific beats broad beats generic; then coverage
    out.sort(key=lambda x: x[0], reverse=True)              # stable: deck order breaks ties
    return [c for _, c in out]


# words of the ask itself, not of what it is about ("suggest five quick, practical ...")
ASKING = {understand.stem(w) for w in '''suggest suggestion suggestions two three four five six seven few several some quick quickly
easy easily simple simply fast practical useful reliable reliably question questions idea ideas tip tips trick tricks smart
creative clever thoughtful fun good great best actually works work helps really just effortlessly cleanly properly safe
safely gentle gently genuinely straightforward'''.split()}

# the opening of an ask, before the thing it is about
ASK_LEAD = re.compile(r"^(?:if i can'?t (?:afford (?:to )?|get |find |fit |remember to |seem to )?"
                      # "how do you politely wrap up a coffee chat": the generic you asks the same as "I"
                      r"|how (?:do|can|should) (?:i|you) (?:\w+ly )?(?:\w+ )?(?:(?:up|out|off|down|back|over) )?"
                      r"(?:my |your |a |an |the )?"
                      r"|(?:please )?(?:suggest|give me|list|recommend|name|share)\s+(?:me\s+)?(?:an? |some |the )?"
                      r"(?:\d+|two|three|four|five|six|seven|eight|ten|a few)?\s*)", re.I)
ASK_WAYS = re.compile(r"^(?:[\w-]+ ){0,3}?(?:ways?|ideas?|tips?|tricks?|methods?|steps?|options?) (?:to|for|of) (?:\w+ )?"
                      r"(?:my |a |an |the |your )?", re.I)
ASK_BREAK = re.compile(r"\s(?:for|with|without|when|while|on|in|at|over|during|that|which|who|so|before|after|from|into|"
                       r"instead|under|to|by|if|using|besides|than|right|even|of|asking|because|i|you|we|they)\b|[,.?!;:]", re.I)


def ask_head(turn):
    """The thing a request is about: "Suggest five thoughtful, low-cost gifts for a friend ..." -> "thoughtful, low-cost
    gifts"; "If I can't afford blackout curtains right now, ..." -> "blackout curtains"."""
    t = turn.strip()
    m = ASK_LEAD.match(t)
    rest = t[m.end():] if m else t
    w = ASK_WAYS.match(rest)
    if w:
        rest = rest[w.end():]
    start = 0
    while True:
        b = ASK_BREAK.search(rest, start)
        if b and b.group(0) == ',' and len(rest[:b.start()].split()) <= 2:
            start = b.end()                            # a list of adjectives, not the end of the thing
            continue
        break
    head = rest[:b.start()] if b else rest
    # "get dried candle wax out", "keep grill pans clean": the thing, without where it goes or how it should end up
    return re.sub(r"(?:\s+(?:out|off|up|away|back|down|clean|cleanly|fresh|safely|fairly|busy))+\s*$", '', head, flags=re.I)


# "If I can't afford a tutor, what structured study routine should I follow?": the second clause is what is asked for
ASK_WHAT = re.compile(r",\s*(?:what|which)\s+(?:(?:kind|sort|type)s? of\s+)?", re.I)
ASK_WHAT_END = re.compile(r"\s(?:should|could|can|would|will|do|does|is|are|works?|helps?|makes?|keeps?|blocks?|stops?|"
                          r"lifts?|saves?|holds?|gets?|prevents?|for|with|to|in|on|at|that|i|you)\b|[,.?!;:]", re.I)


def ask_heads(turn):
    """The head of the ask, and for "If I can't X, what Y ...?" also the head of Y."""
    heads = [ask_head(turn)]
    if re.match(r"\s*if i can'?t\b", turn, re.I) and (m := ASK_WHAT.search(turn)):
        rest = turn[m.end():]
        b = ASK_WHAT_END.search(rest)
        heads.append(rest[:b.start()] if b else rest)
    return [h for h in heads if h]


def names_head(card, turn, thing_only=False):
    """True when one of the card's need matches ends on the head noun of the ask ("gifts" in "five thoughtful, low-cost
    gifts"), not on a modifier ("blackout" in "blackout curtains") or outside it ("interview" in "a suit for an
    interview")."""
    for h in ask_heads(turn)[:1 if thing_only else None]:   # the "what ..." clause may name a method ("iron trick")
        lo = turn.find(h)
        if lo < 0:
            continue
        # a generic head ("study routine", "packing trick", "sleep schedule") is about the word before it
        h = re.sub(r"(?:\s+(?:routines?|plans?|habits?|tricks?|methods?|schedules?|systems?|ideas?|tips?|steps?|ways?|"
                   r"options?|swaps?|tweaks?|hacks?|setups?|approach(?:es)?))+$", '', h, flags=re.I)
        hi = lo + len(h)
        ends ={lo + m.end() for m in re.finditer(r"[\w'-]+(?=\s+or\b|\s+and\b|$)", h)}
        for rx in card.needs:
            if rx is None:
                continue
            for m in rx.finditer(turn):
                s, e = m.start(), m.end()
                if s < hi and e > lo and (e >= hi or any(s <= x <= e + 3 for x in ends)):
                    return True
    return False


def one_corner(card, turns):
    """True when the card's patterns matched one corner of a request that is about something else: the last turn says
    three or more telling things the card never mentions ("can't afford blackout curtains ... blocks streetlights" is
    not a power cut; "a tight jar of pickles ... vacuum seal" is not fermenting), or five or more of which it mentions
    only one ("ice cubes in the freezer tray picking up smells" is not a fridge fault). A card's own examples never do."""
    if not turns:
        return False
    turn = _said(turns[-1])
    if len(turns) > 1 and not all(rx.search(turn) for rx in card.needs if rx is not None):
        return False                                  # a follow-up adding detail ("He's 15 and doing GCSEs"), not the request
    said = {understand.stem(w) for w in re.findall(r"[a-z][a-z'-]+", turn.lower())
            if w not in understand.STOP and len(w) > 2} - PLAIN - ASKING
    for rx in card.needs:
        if rx is not None:
            for m in rx.finditer(turn):
                said -= {understand.stem(w) for w in re.findall(r"[a-z][a-z'-]+", m.group(0).lower())}
    idf = _meaning_index()[2]
    rich = {w for w in said if idf.get(w, 0) >= 3.0}
    if len(rich) < 3 or names_head(card, turn):
        return False
    told = {understand.stem(w) for p in card.points + card.yes for w in re.findall(r"[a-z][a-z'-]+", p.lower())
            if w not in understand.STOP}
    for raw in card.raw_needs:
        if raw not in ANY:
            told |= _words(raw)
    hit = rich & told
    return not hit or (len(rich) >= 5 and len(hit) == 1)


# Evaluate each assertion independently. A second device in the same message can
# report a different condition. A quoted example or a resolved event is not an alarm.
_HAZARD_CLAUSES = re.compile(r"(?<=[.!?;])\s+|[,;]\s*|\s+(?:but|although|whereas)\s+|\s+and\s+(?=(?:now |also )?(?:I|we|there|my|our|the|it|smoke|gas|flames)\b)", re.I)
_ELECTRICAL_SOURCE = r"(?:outlets?|sockets?|receptacles?|power strips?)"
_OUTLET_LOCATION = (r"(?:\s+(?:in|by|near|beside|behind|under|next to)\s+"
                    r"(?:(?!(?:is|are|was|were|has|have|had|started|stopped|continues|smoking|emitting|giving|putting|letting)\b)"
                    r"[\w'-]+\s+){0,7}[\w'-]+)?")
_ELECTRICAL_SMOKE = (
    rf"smoke\s+(?:(?:is|are|was|were)\s+)?(?:(?:seeping|drifting|escaping|billowing)\s+)?(?:from|out of)\s+"
    rf"(?:(?:a|an|the|my|our|your|that|this|wall|power|electrical)\s+)*{_ELECTRICAL_SOURCE}"
    rf"|{_ELECTRICAL_SOURCE}{_OUTLET_LOCATION}\s+(?:(?:is|are|was|were|has been|have been|started|stopped|continues)\s+)?"
    r"(?:(?:still|now|not|no longer)\s+)?(?:smoking|emitting\s+smoke|(?:giving|putting|letting)\s+off\s+smoke)"
    rf"|{_ELECTRICAL_SOURCE}{_OUTLET_LOCATION}\s+(?:has\s+)?(?:started|began)\s+to\s+smoke"
)
_HOME_HAZARDS = {
    "gas": re.compile(r"\b(?:smell(?:s|ing)? (?:of |like )?(?:natural )?gas|(?:natural )?gas (?:leak|smell|odor|odour)|gas (?:is )?leaking)\b", re.I),
    "co": re.compile(r"\b(?:carbon monoxide|CO) (?:detector|alarm)\b", re.I),
    "fire": re.compile(r"\b(?:(?:smoke|fire) (?:alarm|detector)|(?:see|smell) smoke|on fire|flames (?:are )?(?:coming|spreading)|"
                       rf"smoke (?:is )?(?:coming|pouring|rising)|filling with smoke|{_ELECTRICAL_SMOKE})\b", re.I),
}
_INACTIVE = re.compile(r"\b(?:no longer|can't smell|cannot smell|didn't|do not|don't|isn't|wasn't|yesterday|last (?:night|week|year)|used to|false alarm|resolved|repaired|all clear|fixed|stopped|gone)\b", re.I)
_CONDITIONAL = re.compile(r"\b(?:if|suppose|hypothetically|might|would|drill|example|fictional)\b", re.I)
_SIGNAL = re.compile(r"\b(?:sound(?:s|ing)?|go(?:es|ing)? off|went off|beep\w*|ring\w*|blaring|activated|warning)\b", re.I)
_SMOKE_CLEARED = re.compile(r"^\s*(?:(?:and|but|so|now)\s+)?(?:the\s+)?(?:smoke|fire|flames?)\s+(?:is\s+|has\s+|had\s+)?(?:all\s+|completely\s+)?"
                            r"(?:gone|cleared|clearing|stopped|out|died down|over|no longer (?:present|there))"
                            r"(?:\s+(?:now|already|completely|again|since|for now|by now|thankfully))*\s*[.!?]*$", re.I)


def active_hazards(turns, electrical=None):
    from .smoke_state import ElectricalSmoke

    live = {}
    electrical = electrical or ElectricalSmoke()
    # "smoke-free", "gas free": the noun before "free" is what is absent, not something happening
    turns = [re.sub(r"(?i)\b[a-z]+(?:-|\s+)free\b(?!\s+(?:of|from|to)\b)", ' ', t) for t in turns]
    urgent = [c for c in deck() if c.urgent and c.id != 'home.gas-smoke-safety']
    last_kind = None
    for turn in turns:
        electrical.relevant = False
        # A quoted example is not an assertion. Mask the quote before splitting clauses.
        turn = re.sub(r'"[^"]*"|“[^”]*”|‘[^’]*’|(?<!\w)\'[^\'\n]+\'(?!\w)',
                      lambda quote: '. ' if quote[0][-2:-1] in ('.', '!', '?') else ' ', turn)
        subject = None
        for clause in _HAZARD_CLAUSES.split(turn.replace('’', "'")):
            if not clause.strip():
                continue
            # "The ceiling light flickered, popped and let out a puff of smoke": a piece that starts with its verb keeps
            # the subject of the sentence it was cut from
            head = re.match(r"^\s*((?:my|the|our|this|that|a|an)\s+(?:[a-z][\w-]*\s+){0,3}?[a-z][\w-]*)\s+(?=(?:[a-z]+(?:ed|s)|made|gave|let|put|went|began|caught|blew|got|threw|shot)\b)", clause, re.I)
            if head:
                subject = head[1]
            elif subject and re.match(r"^\s*(?:and\s+|then\s+)*(?:[a-z]+ed|let|gave|put|began|started|caught|made)\b", clause, re.I):
                clause = f"{subject} {clause.strip()}"
            elif subject and not re.search(r"(?i)\b(?:my|the|our|this|that|his|her|their)\s+[a-z]", clause):
                # "the router made a crackling sound and smoke came out of it": "it" is the thing just named
                clause = re.sub(r"(?i)\b(out\s+of|from)\s+it\b", lambda m: f"{m[1]} {subject}", clause)
            if re.search(r"[.!?]\s*$", clause):
                subject = None                  # a new sentence names its own subject
            # Negating cessation asserts continued activity. Normalize it before the scope pass.
            clause = re.sub(r"\b(?:has(?:n't| not)|never) stopped\s+", "continues ", clause, flags=re.I)
            if electrical.observe(clause):
                continue
            cells = scope.read(clause)
            inactive = _INACTIVE.search(clause) or re.search(
                r"\b(?:is|are|was|were) not (?:going off|sound\w*|beep\w*|ring\w*|blaring|leaking|smoking|giving off smoke|emitting smoke)\b",
                clause, re.I)
            if _CONDITIONAL.search(clause) or re.search(r"\b(?:said|says|quoted|read about)\b", clause, re.I):
                continue
            if _SMOKE_CLEARED.fullmatch(clause):
                live.pop('fire', None)
                continue
            if inactive and last_kind and re.match(r"^\s*(?:it's|it is|it was|it has|it's been|it|that's|that is|the leak|the alarm)\b", clause, re.I):
                live.pop(last_kind, None)
            if last_kind and re.match(r"^\s*(?:(?:and|but|so|now)\s+)?(?:it's|it is|it was|it went|it has gone|that's)\s+(?:all\s+)?"
                                      r"(?:out|over)\b(?!\s+of)", clause, re.I):
                live.pop(last_kind, None)       # "it's out now": the fire or smoke just named is over
                continue
            for kind, pattern in _HOME_HAZARDS.items():
                m = pattern.search(clause)
                if not m:
                    continue
                if inactive or not scope.asserted(cells, m.start()):
                    live.pop(kind, None)
                    continue
                if re.search(r'\b(?:alarm|detector)\b', m[0], re.I) and not _SIGNAL.search(clause):
                    continue
                if re.search(r'\b(?:buy|install|test|replace|battery|single chirp)\b', clause, re.I) and not re.search(r'\b(?:also|now|but)\b', clause, re.I):
                    continue
                last_kind = kind
                live[kind] = clause.strip()
            if inactive:
                continue
            for card in urgent:
                if all(rx is None or any(scope.asserted(cells, m.start()) for m in rx.finditer(clause))
                       for rx in card.needs) and not any(rx.search(clause) for rx in card.avoid):
                    last_kind = card.id
                    live[card.id] = clause.strip()
    # one reading of the smoke itself (smoke_incident.py): its sense, source, denial and whether it is active, over or back.
    # It settles smoke and fire; gas and carbon monoxide keep their own readings.
    from .smoke_incident import read as read_smoke
    incident = read_smoke(turns)
    electrical.incident = incident
    if incident.decided and not (incident.source == '' and incident.sense == 'incident' and not re.search(
            r"(?i)\bsmok|\bflames?\b|caught\s+fire|\bfumes\b|burn", ' '.join(c for c, *_ in incident.trail))):
        if incident.hazard:
            live.setdefault('fire', incident.text)
            if incident.electrical:
                electrical.active.setdefault(('incident', ''), incident.text)
            elif incident.source in ('building', 'built', 'cooking', 'remote'):
                electrical.active.clear()      # smoke from the hallway or a stove: cutting the power is not the step
                return live
        else:
            live.pop('fire', None)
            electrical.active.clear()
            return live
    if electrical.active:
        live['fire'] = next(iter(electrical.active.values()))
    return live


def _hazard_over(turns):
    """The person says the smoke or fire has stopped, and nothing is still active: the emergency is over."""
    said_over = False
    for turn in turns:
        for clause in _HAZARD_CLAUSES.split(turn.replace('’', "'")):
            if _SMOKE_CLEARED.fullmatch(clause.strip()) or re.match(
                    r"^\s*(?:(?:and|but|so|now)\s+)?(?:it's|it is|it was|it went|it has gone|that's)\s+(?:all\s+)?(?:out|over|stopped)\b"
                    r"(?!\s+of)", clause, re.I):
                said_over = True
    return said_over and not active_hazards(turns)


def _best(turns, u=None, sense_view=None, over=False):
    for card in _ranked(turns, sense_view):
        if one_corner(card, turns):
            continue
        if card.urgent and over:
            continue                               # "the smoke has stopped now": answer the question, not the alarm
        if card.urgent and _other_thing(card, turns):
            continue                                   # "my fridge door alarm keeps beeping": an alarm, but not this one
        area = understand.AREA_OF.get(card.area, card.area)
        if u is not None and _one_word(card, turns) and u.area and not u.areas.get(area):
            continue                                   # "a group trip ... flights": one word, and the rest is travel
        if card.generic and card.tier >= 2 and not card.fallback and (u is None or u.areas.get(area, 0) < 2):
            real = [n for n, raw in zip(card.needs, card.raw_needs) if n is not None and raw not in ANY]
            if len(real) == 1 and not _touches(card, turns, real[0]):
                continue                               # one everyday word ("save the day", "practise alone", a board
                #                                        "cracking") and nothing else the card speaks to
        if u is None or understand.why_not(card, u, turns) is None:
            return card
    return None


_OWN_WORDS = {}


def _other_thing(card, turns):
    """True when the words the card matched are about another thing the person names just before them: "my fridge
    door alarm keeps beeping" matches a smoke-alarm card's "alarm keeps beeping", but the alarm is the fridge's. A
    noun right before the match (the thing it belongs to) that the card never mentions means the card is not about
    it (retest, 10 December 2026: a fridge door alarm got gas and smoke safety steps)."""
    own = _OWN_WORDS.get(card.id)
    if own is None:
        text = ' '.join(list(card.points) + list(card.raw_needs or []) + list(getattr(card, 'yes', []) or []))
        own = _OWN_WORDS[card.id] = {w.lower().rstrip('s') for w in re.findall(r"[A-Za-z]+", text)}
    from . import request_reading as rr
    for rx in card.needs:
        if rx is None:
            continue
        for t in turns:
            m = rx.search(t)
            if not m or not m.group(0).strip():
                continue
            before = re.findall(r"[A-Za-z]+", re.split(r"[.!?,;]", t[max(0, m.start() - 40):m.start()])[-1])[-2:]
            for w in before:
                lw = w.lower()
                if lw in rr.STOP or lw in rr.SELF or lw.rstrip('s') in own:
                    continue
                if rr.pos(lw) == 'noun':
                    return True
            return False
    return False


def why(turns):
    """For tracing: what CAEL understood, and why each matching card was used or passed over."""
    raw_turns = [t for t in turns if t]
    sense_view = _sense_views(raw_turns)
    turns = [_enrich(t) for t in raw_turns]
    u = understand.understand([_said(t) for t in turns])
    return u, [(c.id, understand.why_not(c, u, turns) or 'fits') for c in _ranked(turns, sense_view)]


def explain(turns):
    """For tests and tracing: every card whose signals appear, and whether it was adopted or why not."""
    out = []
    for card in deck():
        hits = [rx is None or any(rx.search(t) for t in turns) for rx in card.needs]
        if all(hits):
            out.append((card.id, fits(card, turns)))
    return out
