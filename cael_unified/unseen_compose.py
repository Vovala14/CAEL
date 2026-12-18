"""Everyday chat about things the matchers have no entry for ("my secateurs have gone rusty", "how do we stop the
marquee blowing over", "I'm flabbergasted, we won the quiz"). Non-neural: the message is read for

- its shape: what is asked (is it safe, what to bring, how to stop it, what to check before hiring, is it normal...)
  or what happened (my own slip, someone else's doing, a loss, a test ahead, good news);
- the thing it is about, put in a broad class from WordNet's hypernyms (a marquee is a tent, secateurs are an edge
  tool, a gerbil is a rodent) or, for a word WordNet lacks, from its parts ("wetsuit" -> suit) and the sentence;
- the problem said of it (smell, rust, wobble, mould, not eating...), read the same way;

and answered from what holds for the whole class, with the user's own word put back. A reply is only made when the
shape and the class or problem are both read; otherwise None and the caller keeps what it had.
"""
from functools import lru_cache
import functools
import re

from . import dictionary

# ---------------------------------------------------------------------------------------------------------------
# classes of things, by the WordNet nouns their hypernym chains pass through
CLASS_SEEDS = {
    'food': {'food fish', 'game', 'shellfish', 'food', 'foodstuff', 'nutriment', 'dish', 'condiment', 'spread', 'beverage', 'drink', 'ingredient',
             'baked goods', 'dairy product', 'produce', 'sauce', 'fruit', 'vegetable', 'meat', 'bread', 'cheese',
             'preserve', 'flavorer', 'leftovers', 'meal', 'soup', 'dip', 'paste', 'fare'},
    'boat': {'boat', 'small boat', 'watercraft', 'raft', 'surfboard', 'canoe', 'kayak', 'paddle'},
    'shelter': {'tent', 'canopy', 'shelter', 'awning', 'marquee', 'gazebo', 'pavilion', 'umbrella', 'parasol',
                'summerhouse', 'trampoline'},
    'animal': {'animal', 'mammal', 'bird', 'rodent', 'reptile', 'fish', 'amphibian', 'pet', 'dog', 'cat', 'canine',
               'feline', 'placental', 'vertebrate', 'insect', 'turtle', 'parrot', 'invertebrate'},
    'garment': {'garment', 'clothing', 'footwear', 'suit', 'shoe', 'boot', 'coat', 'jacket', 'trousers', 'shirt',
                'sweater', 'apparel', 'wear', 'glove', 'hat', 'towel', 'bedclothes', 'sock'},
    'furniture': {'furniture', 'furnishing', 'piece of furniture', 'bed', 'mattress', 'seat', 'chair', 'table',
                  'cabinet', 'wardrobe', 'bookcase', 'sofa', 'shelf', 'desk', 'chest of drawers', 'cupboard'},
    'tool': {'tool', 'hand tool', 'edge tool', 'cutter', 'shears', 'scissors', 'knife', 'saw', 'spade', 'implement',
             'cutting implement', 'garden tool', 'hammer', 'drill', 'blade'},
    'device': {'device', 'appliance', 'home appliance', 'electrical device', 'machine', 'heater', 'electronic device',
               'electronic equipment', 'camera', 'computer', 'telephone', 'gadget', 'kitchen appliance', 'cooker',
               'oven', 'stove', 'equipment', 'router', 'regulator', 'mechanism', 'utensil', 'pot', 'boiler'},
    'carer': {'minder', 'sitter', 'babysitter', 'nanny', 'walker', 'caretaker', 'keeper', 'nurse', 'tutor',
              'cleaner', 'worker', 'employee', 'tradesman', 'builder', 'plumber', 'electrician', 'gardener',
              'professional', 'carer', 'attendant', 'groomer', 'trainer'},
    'document': {'document', 'legal document', 'passport', 'license', 'licence', 'card', 'ticket', 'certificate',
                 'identification', 'key', 'wallet', 'purse'},
    'company': {'company', 'enterprise', 'business', 'firm', 'organization', 'facility', 'service', 'airline',
                'agency', 'shop', 'store', 'bank', 'provider', 'carrier', 'insurer', 'retailer'},
    'event': {'test', 'examination', 'exam', 'interview', 'audition', 'presentation', 'performance', 'speech',
              'match', 'race', 'competition', 'appointment', 'operation', 'surgery', 'wedding', 'party', 'trip',
              'holiday', 'flight', 'concert', 'meeting', 'date'},
    'vehicle': {'vehicle', 'motor vehicle', 'wheeled vehicle', 'car', 'bicycle', 'motorcycle', 'van', 'scooter',
                'self-propelled vehicle', 'conveyance'},
    'child': {'child', 'juvenile', 'kid', 'toddler', 'teenager', 'adolescent', 'offspring', 'baby', 'infant', 'son',
              'daughter', 'youngster', 'teen'},
    'medicine': {'drug', 'medicine', 'medication', 'analgesic', 'painkiller', 'pill', 'tablet', 'antibiotic',
                 'antihistamine', 'anti-inflammatory', 'nonsteroidal anti-inflammatory', 'remedy', 'vitamin',
                 'supplement'},
    'fitting': {'door', 'gate', 'hinge', 'window', 'drawer', 'latch', 'lock', 'handle', 'doorknob', 'sash', 'casement',
                'shutter', 'catch'},
    'plant': {'plant', 'flora', 'vascular plant', 'flower', 'shrub', 'herb', 'seedling', 'bulb', 'houseplant', 'vine',
              'tree'},
    'post': {'package', 'parcel', 'mail', 'envelope', 'packet', 'bundle', 'consignment'},
    'body': {'body part', 'external body part', 'organ', 'tooth', 'limb', 'joint', 'back', 'leg', 'arm', 'neck',
             'head', 'skin', 'muscle', 'nerve'},
}
# a class can also be said by the phrase the word heads ("pet": "our tortoise"), so these words are checked as
# words of the noun phrase too
_ALL_SEEDS = {w: c for c, ws in CLASS_SEEDS.items() for w in ws}


_TOPS = {'act', 'activity', 'action', 'concept', 'idea', 'measure', 'unit', 'attribute', 'quality', 'state',
         'condition', 'communication', 'message', 'abstraction', 'whole', 'object', 'physical entity', 'entity',
         'group', 'collection', 'location', 'region', 'possession', 'property', 'psychological feature', 'event',
         'happening', 'relation', 'content', 'cognition', 'matter', 'substance', 'part', 'thing', 'organism',
         'living thing', 'causal agent', 'artifact', 'instrumentality', 'structure', 'covering', 'commodity'}
_GLOSS_STOP = {'which', 'that', 'with', 'from', 'used', 'usually', 'often', 'having', 'other', 'something',
               'someone', 'person', 'thing', 'various', 'especially', 'small', 'large', 'their', 'there', 'such'}


_NAMED_KIND = re.compile(r"(?i)\b(?:city|capital|town|village|port|country|state|province|region|county|island|river|lake|"
                         r"mountain|planet|star|constellation|deity|god|goddess|being|genus|family|order|person|writer|poet|"
                         r"painter|composer|statesman|general|king|queen|emperor|saint|apostle|prophet|language|people|"
                         r"tribe|dynasty|company|manufacturer|university|era|period|battle|war|siege)\b")


@lru_cache(maxsize=4096)
def _noun_senses(word):
    found, base = dictionary.senses(word.lower(), 'noun')
    common = [s for s in found if any(x == x.lower() for x in s[3])]
    if common or not found:
        return common
    # only a capitalised entry ("Parmesan", "Brie"): a kind of thing written lowercase is still that thing; a place,
    # person, god or genus is a name, not a thing the user has
    return [s for s in found if not s[1].lstrip().startswith('(') and not any(_NAMED_KIND.search(h) for h in s[5])
            and not re.search(r"\b(?:born|died|\d{3,4})\b", s[1])]


def gloss_words(sense):
    return {x[:5] for x in re.findall(r"[a-z]{4,}", (sense[1] + ' ' + ' '.join(sense[3])).lower())} - _GLOSS_STOP

def climb(sense, wt, depth=0, seen=()):
    for h in sense[5]:
        hl = h.lower()
        c = _ALL_SEEDS.get(hl) or (_ALL_SEEDS.get(hl.split()[-1]) if depth == 0 else None)
        if c:
            return c, wt * (0.95 ** depth)
    if depth >= 7:
        return None
    for h in sense[5][:1]:
        hl = h.lower()
        if hl in seen or hl in _TOPS:
            return None                       # above here unrelated meanings meet ("act" -> "legal document")
        nxt = _noun_senses(hl)[:4]
        if not nxt:
            return None
        # the hypernym's sense that shares most with the sense below it ("sweet": a sugary food, not a course)
        mine = gloss_words(sense)
        ranked = sorted(enumerate(nxt), key=lambda ks: (-len(mine & gloss_words(ks[1])), ks[0]))
        score = [len(mine & gloss_words(s2)) for _, s2 in ranked[:2]]
        # the second sense is tried only when the gloss can't tell them apart ("bay window": a window, not a paunch)
        tries = [s2 for _, s2 in ranked[:2 if depth == 0 and len(score) > 1 and score[1] >= score[0] else 1]]
        for k, s2 in enumerate(tries):
            got = climb(s2, wt * (1.0 if k == 0 else 0.5), depth + 1, seen + (hl,))
            if got:
                return got
    return None



@lru_cache(maxsize=4096)
def classes(word):
    """{class: weight} for a noun: for each of its first three senses, the chain of hypernyms is walked up and the
    first class it reaches is that sense's class (the closest hypernym decides: a marquee is a tent before it is a
    structure). WordNet stores hypernyms as words, so each step takes the hypernym word's first sense; only the first
    step may also try its second sense, at a lower weight."""
    w = word.lower()
    out = {}
    if w in _ALL_SEEDS:
        out[_ALL_SEEDS[w]] = 1.0

    for k, sense in enumerate(_noun_senses(w)[:3]):
        got = climb(sense, 1.0 / (1 + k))
        if got:
            c, v = got
            out[c] = max(out.get(c, 0), v)
    if out.get('food', 0) < 0.5 and any(re.search(r"\b(?:edible|eaten|used\s+(?:for|as)\s+food|for\s+food|cooked|"
                                                     r"as\s+a\s+vegetable)\b", s[1]) for s in _noun_senses(w)[:3]):
        out['food'] = 0.6                         # "seed ... used for food": eaten, whatever its plant hypernyms say
    if 'food' in out and 'plant' in out:
        out['food'] = max(out['food'], out.pop('plant'))   # an edible plant is talked about as food
    for form in dictionary.bases(w)[1:2]:
        if form != w and len(form) >= 3 and _noun_senses(form):
            # "letters": the plural's own senses (literary culture) come first, but everyday talk means the plural of
            # "letter"; the base's classes count too, a little lower
            for c, v in classes(form).items():
                out[c] = max(out.get(c, 0), v * 0.9)
    if not out:
        # the gloss of the first sense often names the class ("preserve of crushed fruit", "a thick spread")
        sense = _noun_senses(w)[:1]
        if sense:
            for g in re.findall(r"[a-z]+(?:\s+[a-z]+)?", sense[0][1].lower())[:6]:
                for name in (g, g.split()[-1]):
                    if name in _ALL_SEEDS:
                        out.setdefault(_ALL_SEEDS[name], 0.5)
    return out


_BODY_GLOSS = re.compile(r"\b(?:skin|body|eye|eyes|eyelid|ear|tooth|teeth|gum|tongue|throat|chest|stomach|bowel|"
                         r"bladder|breast|joint|muscle|bone|nail|scalp|foot|feet|hand|leg|arm|back|neck|head)\b")


@lru_cache(maxsize=4096)
def readings(word):
    """Every class any noun sense of the word can have, not just the usual ones: a slug can be a creature, a mole a
    spot on the skin. The message's problem or question then picks among them."""
    out = set()
    w = word.lower()
    senses = _noun_senses(w)
    if re.search(r"[^s]s$", w) and len(_noun_senses(w[:-1])) > len(senses):
        senses = _noun_senses(w[:-1])                 # "moles": the plural's own entry ("mol") is not the word meant
    for sense in senses[:8]:
        got = climb(sense, 1.0)
        if got:
            out.add(got[0])
        if re.search(r"(?i)\b(?:on|of|in|under|from)\s+the\s+(?:skin|body|eyelid|eye|scalp|foot|feet)\b", sense[1]):
            out.add('body')
    return frozenset(out)


def classes_of_sense(sense):
    """The class one sense reaches going up its hypernyms (closest first), or None."""
    for h in sense[5]:
        c = _ALL_SEEDS.get(h.lower()) or _ALL_SEEDS.get(h.lower().split()[-1])
        if c:
            return c
    seen = set()
    cur = sense
    for _ in range(7):
        if not cur[5]:
            return None
        h = cur[5][0].lower()
        if h in seen or h in _TOPS:
            return None
        seen.add(h)
        c = _ALL_SEEDS.get(h)
        if c:
            return c
        nxt = _noun_senses(h)[:1]
        if not nxt:
            return None
        cur = nxt[0]
        for h2 in cur[5]:
            c = _ALL_SEEDS.get(h2.lower())
            if c:
                return c
    return None


# the class a problem or a question is about, when a word could be read more than one way
_CONTEXT_CLASS = {'pest': 'animal', 'worry': 'body', 'unwell': 'animal'}


def _split(word):
    """A compound WordNet lacks, as its two parts: "wetsuit" -> ("wet", "suit"), "childminder" -> ("child", "minder")."""
    w = word.lower()
    best = None
    for i in range(3, len(w) - 2):
        a, b = w[:i], w[i:]
        if (dictionary.senses(a)[0] or a in _ALL_SEEDS) and (_noun_senses(b) or b in _ALL_SEEDS or
                                                            (b.endswith('er') and dictionary.senses(b[:-2])[0])):
            score = len(b)
            if best is None or score > best[0]:
                best = (score, a, b)
    return best[1:] if best else None


def class_of(word):
    """(class, weight) for a word, from WordNet or, failing that, its parts: the head names the class
    ("wetsuit" -> suit -> garment; "dogwalker" -> walker -> carer), the first part can too ("paddleboard" -> paddle)."""
    got = classes(word)
    if not got and not dictionary.senses(word.lower())[0]:
        parts = _split(word)
        if parts:
            a, b = parts
            got = {c: v * 0.9 for c, v in classes(b).items()}
            for c, v in classes(a).items():
                if c in ('boat', 'food', 'animal') and c not in got:
                    got[c] = v * 0.6
    got = {c: v for c, v in got.items() if v >= 0.3}
    if not got:
        return None
    c = max(got, key=got.get)
    return c, got[c]


# ---------------------------------------------------------------------------------------------------------------
# feelings, by the WordNet words a feeling word's senses give (its synonyms, "similar to" adjectives and gloss)
FEELING_SEEDS = {
    'anger': {'angry', 'anger', 'furious', 'mad', 'annoyed', 'irritated', 'enraged', 'rage', 'indignant', 'cross',
              'resentful', 'resentment', 'bitter', 'distaste', 'disgusted',
              'resentful', 'fume', 'infuriated', 'exasperated'},
    'fear': {'afraid', 'fear', 'frightened', 'scared', 'anxious', 'anxiety', 'nervous', 'terrified', 'worried',
             'panic', 'dread', 'apprehensive', 'fearful', 'troubled', 'uneasy', 'tense'},
    'sad': {'sad', 'sorrowful', 'sorrow', 'unhappy', 'grief', 'miserable', 'dejected', 'depressed', 'disappointed',
            'heartbroken', 'downcast', 'devastated', 'gutted', 'upset'},
    'shame': {'ashamed', 'embarrassed', 'humiliated', 'shame', 'sheepish', 'abashed', 'mortified'},
    'surprise': {'surprised', 'astonished', 'amazed', 'astounded', 'shocked', 'stunned', 'astonishment'},
    'bored': {'bored', 'boredom', 'tedium', 'restless', 'fidgety'},
    'tired': {'tired', 'exhausted', 'weary', 'fatigued', 'sleepy', 'worn', 'exhaust', 'exhaustion', 'fatigue', 'weariness'},
    'hungry': {'hungry', 'famished', 'starving'},
    'guilt': {'guilty', 'guilt', 'remorseful', 'remorse', 'regret', 'contrite'},
    'envy': {'envious', 'jealous', 'envy', 'jealousy', 'covetous'},
    'lonely': {'lonely', 'lonesome', 'isolated', 'friendless'},
    'happy': {'happy', 'glad', 'pleased', 'delighted', 'elated', 'joyful', 'thrilled', 'proud', 'excited'},
}
_FEEL = {w: f for f, ws in FEELING_SEEDS.items() for w in ws}
_STOP = set('''i me my we our you your he she they them his her their it its the a an and or but so to of in on at for
with from by about as is are was were be been am do does did have has had not no this that these those there here what
which who how why when where can could would should will shall may might must just still really very so too all any
some more most much many again now then than also even only out up down over off into onto after before because if
while though although every each get got gets going go went come came make made take took keep keeps kept tips tip
advice ideas idea way ways thing things stuff lot bit'''.split())


@lru_cache(maxsize=4096)
def feeling_of(word):
    """The feeling a word names, read through the dictionary: "flabbergasted" (surprised), "ravenous" (hungry),
    "heartbroken" (sorrowful), "fuming" (be angry)."""
    w = word.lower()
    if w in _FEEL:
        return _FEEL[w]
    found, base = dictionary.senses(w)
    if base in _FEEL:
        return _FEEL[base]
    for s in found[:3]:
        if s[0] not in ('adjective', 'verb', 'noun'):
            continue
        if s[0] == 'noun' and not re.search(r"\b(?:feeling|emotion|state|mood|condition|sensation)\b", s[1].lower() + ' ' + ' '.join(s[5]).lower()):
            continue                                  # a thing ("thumb"), not a feeling
        if s[0] == 'verb' and not re.match(r"(?i)(?:be|feel|become|get|experience|cause\s+to\s+feel)\b", s[1]):
            continue
        words = [x.lower() for x in list(s[3]) + list(s[6])] + re.findall(r"[a-z]+", s[1].lower())[:6]
        for x in words:
            if x in _FEEL and x != w:
                return _FEEL[x]
    return None


@functools.lru_cache(maxsize=512)
def _hard_food(word):
    """The dictionary calls the food hard or firm ("hard smooth-textured cheese"): mould can be cut off it."""
    for sense in [x for x in (dictionary.senses(word)[0] or []) if x[0] == 'noun'][:2]:
        if re.search(r"(?i)\b(?:hard|firm)\b(?!\s+(?:candy|sweet|drink|liquor))", sense[1]):
            return True
    return False


def _fix_spelling(text):
    """Slips of the keys put right where one common word is clearly meant ("anxous" -> "anxious")."""
    from . import lexicon
    def fix(m):
        w = m[0]
        if w[0].isupper() or dictionary.senses(w.lower())[0]:
            return w
        got = lexicon.correction(w)
        return got or w
    text = _fix_person_word(text)      # first: in a doer's place ("the plasturer hasn't shown") the person word wins
    return re.sub(r"[A-Za-z][a-z]{3,}", fix, text)


_PERSON_ROLE = re.compile(r"(?i)\b(?P<det>the|my|our|a|an|his|her|their)\s+(?P<w>[a-z]{4,})\s+(?=(?:was|were|is|has|had|hasn'?t|"
                          r"didn'?t|never|still|said|says|promised|agreed|cancelled|left|came|turned|showed|forgot|wont|won'?t|took|takes|charged|quoted|"
                          r"keeps|kept|isn'?t|is|wasn'?t|went|did)\b)")


def _one_slip(word):
    """Every string one slip away: a letter swapped, dropped, added or two letters turned round."""
    letters = 'abcdefghijklmnopqrstuvwxyz'
    splits = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    out = {a + b[1:] for a, b in splits if b}
    out |= {a + b[1] + b[0] + b[2:] for a, b in splits if len(b) > 1}
    out |= {a + c + b[1:] for a, b in splits if b for c in letters}
    out |= {a + c + b for a, b in splits for c in letters}
    out.discard(word)
    return out


@functools.lru_cache(maxsize=1024)
def _person_for(word):
    """The one dictionary word a slip away that names a person ("joyner" -> "joiner"), or None."""
    found = [w for w in sorted(_one_slip(word)) if len(w) >= 4 and _noun_senses(w) and _is_person(w)]
    if len(found) > 1:
        found = [w for w in found if w[0] == word[0]]     # a slip rarely changes the first letter ("rofer": roofer, not gofer)
    if len(found) > 1:
        # the commonest slip is a doubled letter typed once ("rofer" -> roofer): prefer the one that restores it
        doubled = [w for w in found if len(w) == len(word) + 1 and any(w[i] == w[i + 1] and w[:i] + w[i + 1:] == word for i in range(len(w) - 1))]
        found = doubled or found
    return found[0] if len(found) == 1 else None


def _fix_person_word(text):
    """A word the dictionary doesn't know, in the place of the person doing something ("the joyner never showed"): the
    one known word a slip away that names a person."""
    def fix(m):
        w = m['w']
        senses = dictionary.senses(w.lower())[0]
        # "gardner" is only a surname in the dictionary: lowercase in a person's place, it is a slip for a common word
        if senses and any(not s_[3] or any(l == l.lower() for l in s_[3]) for s_ in senses):
            return m[0]
        got = _person_for(w.lower())
        return m[0].replace(w, got, 1) if got else m[0]
    return _PERSON_ROLE.sub(fix, text)


# ---------------------------------------------------------------------------------------------------------------
# what is asked: the sentence shape of the question
FRAMES = [
    ('safe', r"\bis\s+(?:it|this|that|they|these)\s+(?:still\s+)?(?:safe|ok|okay|alright|all\s+right|fine|good)\s+to\s+(?:eat|drink|use|keep|have|cut|scrape|trim|wash|freeze|reheat|cook|wipe)\b|"
             r"\b(?:is|are)\s+(?:it|they|this)\s+(?:still\s+)?safe\b|\bcan\s+(?:i|we)\s+(?:still\s+)?(?:eat|drink|use|scrape|cut)\b|"
             r"\bis\s+it\s+safe\s+to\b|\bsafe\s+to\s+(?:eat|drink)\b"),
    ('check', r"\bwhat\s+(?:should|do|must)\s+(?:i|we)\s+(?:check|look\s+for|ask|look\s+out\s+for)\s+(?:before|when)\b|"
              r"\bwhat\s+to\s+(?:check|look\s+for)\s+(?:before|when)\b"),
    ('getting', r"\b(?:thinking\s+(?:of|about)|planning\s+(?:on|to)|want\s+to|going\s+to)\s+(?:getting|get|buying|buy|adopting|adopt)\s+(?:a|an|some)\b.*\b(?:know|need|consider|think\s+about)\b"),
    ('tell', r"\bwhat\s+(?:should|do)\s+(?:i|we)\s+(?:tell|leave(?:\s+for)?|show|write\s+down\s+for|explain\s+to)\b"),
    ('bring', r"\bwhat\s+(?:should|do|must|shall)\s+(?:i|we)\s+(?:bring|take|pack|carry|need\s+to\s+(?:bring|take|pack))\b|"
              r"\bwhat\s+to\s+(?:bring|take|pack)\b"),
    ('stop', r"\bhow\s+(?:do|can|could|should)\s+(?:i|we|you)\s+(?:stop|prevent|keep|deter)\b|\bstop\s+\w+\s+from\b"),
    ('find', r"\bhow\s+(?:do|can|should)\s+(?:i|we)\s+(?:find|choose|pick|get\s+hold\s+of)\s+(?:a\s+)?(?:good|decent|reliable|trustworthy)\b|"
             r"\bwhere\s+(?:do|can)\s+(?:i|we)\s+find\s+(?:a\s+)?(?:good|decent|reliable)\b"),
    ('tips', r"\b(?:any|some|got\s+any)\s+(?:tips|advice|pointers)\b|\btips\s+for\s+(?:a\s+)?(?:beginner|first)|\bfor\s+the\s+first\s+time\b.*\?|"
             r"\bfirst\s+time\b[^.?!]*\bwhat\s+should\b"),
    ('rude', r"\bis\s+it\s+(?:really\s+)?(?:rude|impolite|bad\s+manners|tacky|cheeky|unkind|ok|okay|acceptable|bad\s+form)\s+(?:to|if)\b|"
             r"\bwould\s+it\s+be\s+(?:rude|cheeky|impolite)\b|\bam\s+i\s+(?:being\s+)?rude\b"),
    ('start', r"\bwhere\s+(?:do|should|can)\s+(?:i|we)\s+(?:even\s+)?(?:start|begin)\b|\b(?:don'?t|do\s+not)\s+know\s+where\s+to\s+(?:start|begin)\b"),
    ('keep', r"\bhow\s+long\s+(?:does|do|will|can|should|would)\s+[^?.!]{1,40}?\s+(?:keep|last|stay\s+(?:good|fresh)|be\s+(?:ok|okay|good|safe))\b|"
             r"\bhow\s+long\s+can\s+(?:i|you|we)\s+(?:keep|leave|store)\b"),
    ('normal', r"\bis\s+it\s+(?:normal|weird|odd|strange|bad|wrong|unusual|childish|silly)\s+(?:that|to|if|for)\b|\bam\s+i\s+(?:weird|odd|strange)\b"),
    ('necessary', r"\b(?:is\s+it\s+(?:really\s+)?(?:necessary|worth\s+it|needed|essential)|do\s+(?:i|we)\s+(?:really\s+)?(?:need|have)\s+to)\b"),
    ('worry', r"\bshould\s+(?:i|we)\s+be\s+(?:worried|concerned)\b|\bis\s+(?:it|this|that)\s+a\s+(?:worry|concern)\b|\bis\s+(?:it|this|that)\s+(?:serious|something\s+to\s+worry)\b"),
    ('entitled', r"\b(?:what\s+are\s+(?:we|i)\s+entitled\s+to|what\s+(?:are\s+)?(?:my|our)\s+rights|can\s+(?:i|we)\s+claim)\b"),
    ('raise', r"\bhow\s+(?:do|can|should)\s+(?:i|we)\s+(?:bring\s+it\s+up|raise\s+it|mention\s+it|tell\s+(?:him|her|them)|say\s+something)\b"),
    ('fix', r"\bhow\s+(?:do|can|should)\s+(?:i|we)\s+(?:fix|sort|get\s+rid\s+of|clean|remove|repair|unblock|stop\s+the\s+smell)\b|"
            r"\bcan\s+(?:i|we|it)\s+(?:be\s+)?(?:fix|fixed|save|saved|rescue|repair)\b|\bwhat\s+(?:can|should)\s+(?:i|we)\s+do\b"),
]
FRAMES = [(k, re.compile('(?i)' + p)) for k, p in FRAMES]

# the problem said of the thing, by its usual words and anything the dictionary reads as one of them
PROBLEMS = [
    ('mould', r"\bmou?ld(?:y|ed)?\b|\bfuzz(?:y)?\b|\bfur(?:ry)?\b(?!\s+(?:baby|coat))"),
    ('film', r"\b(?:film|skin|layer|scum)\s+on\s+(?:the\s+)?top\b|\bfilm\b"),
    ('smell', r"\bsmell(?:s|y|ing)?\b|\bstinks?\b|\bstinking\b|\bpong(?:s|y)?\b|\breeks?\b|\bmusty\b|\bwhiff\b|\bodou?r\b"),
    ('rust', r"\brust(?:y|ed|ing)?\b|\bstiff\b|\bseized\b|\bblunt\b"),
    ('wobble', r"\bwobbl(?:e|es|y|ing)\b|\bcreak(?:s|ing|y)?\b|\blean(?:s|ing)\s+to\b|\brock(?:s|ing)\s+(?:about|around)\b|\bloose\b|\bunsteady\b|\bsways?\b"),
    ('wind', r"\bblow(?:ing|s|n)?\s+(?:over|away|down)\b|\btoppl(?:e|es|ed|ing)\b|\b(?:fall|falls|falling|tip|tips|tipping)\s+over\b|\bbreeze\b|\b(?:wind|windy|gusts?|gale)\b|\btake\s+off\s+in\b"),
    ('unwell', r"\b(?:won'?t|doesn'?t|not)\s+(?:eat|eating|drink)\b|\bstopped\s+(?:eating|chirping|singing|moving|playing)\b|"
               r"\bsleeping\s+all\s+day\b|\bfluffed\s+up\b|\blethargic\b|\bhiding\s+all\b|\b(?:off|gone\s+off)\s+(?:its|his|her|their)\s+food\b"),
    ('pest', r"\b(?:steal(?:ing|s)?|nick(?:ing|s)?|eat(?:ing|s)?\s+(?:all\s+)?(?:the|my|our)|dig(?:ging|s)?\s+up|(?:getting|coming)\s+(?:in|into)|wreck(?:ing|s)?|ruin(?:ing|s)?|destroy(?:ing|s)?|raid(?:ing|s)?|pinch(?:ing|es)?)\b"),
    ('damage', r"\b(?:scratch(?:es|ing)?|chew(?:s|ing)?|claw(?:s|ing)?|wee(?:s|ing)?\s+on|pee(?:s|ing)?\s+on|dig(?:s|ging)?\s+(?:up|in))\b"),
    ('limescale', r"\b(?:white|chalky)\s+(?:flaky\s+)?(?:bits|flakes|crust|deposit|marks)\b|\blimescale\b|\bfurred\s+up\b"),
    ('damp', r"\b(?:damp|condensation|wet\s+walls|mildew)\b"),
    ('late', r"\b(?:turn(?:s|ing)?\s+up|arriv(?:es|ing)|shows?\s+up)\s+late\b|\balways\s+late\b|\blate\s+every\b"),
    ('ignored', r"\bnever\s+(?:replies|texts?\s+back|answers|calls?\s+back|gets?\s+back|messages\s+back)\b|"
                r"\bignor(?:es|ing)\s+(?:me|my)\b|\bleft\s+(?:me\s+)?on\s+read\b|\bghost(?:ed|ing)\b"),
    ('cancels', r"\bcancel(?:s|l?ing)\s+(?:our|my|the)?\s*(?:plans?|at\s+the\s+last)|\blast[\s-]minute\b"),
    ('taking', r"\bkeeps?\s+taking\s+(?:money|payments?)\b|\btook\s+(?:a\s+)?payments?\b|\bstill\s+(?:charging|taking)\b"),
    ('charged', r"\b(?:charged|billed|took\s+(?:money|payment)|taken\s+(?:money|payment)|still\s+(?:took|taking|charging))\b"),
    ('delivery', r"\b(?:says?|marked|shows?)\s+(?:as\s+)?delivered\b|\bnever\s+(?:arrived|came|turned\s+up|showed(?:\s+up)?|sent|delivered)\b|"
                 r"\b(?:didn'?t|did\s+not)\s+(?:turn\s+up|show(?:\s+up)?|come|arrive)\b|\bno[\s-]show\b|\bparcel\s+(?:is\s+)?missing\b|"
                 # "was supposed to start today and hasn't shown up"
                 r"\b(?:hasn'?t|haven'?t|has\s+not|have\s+not|still\s+(?:hasn'?t|haven'?t))\s+(?:shown(?:\s+up)?|turned\s+up|come|arrived|appeared)\b|"
                 # "said he'd come on Monday and he's not answering his phone": promised, then can't be reached
                 r"\b(?:said|promised|was\s+(?:supposed|meant|due))\b[^.?!]*\b(?:not|isn'?t|won'?t|doesn'?t|stopped)\s+(?:answering|replying|picking\s+up|returning)\b|"
                 # paid up front, then silence: "took a deposit and now won't answer my calls"
                 r"\b(?:took|taken|has|got|had)\s+(?:(?:a|my|the|our)\s+|(?:half|some|most|all|part)\s+(?:of\s+)?(?:the|my|our)\s+)(?:deposit|money|payment|cash)\b"
                 r"[^.?!]*\b(?:won'?t|not|isn'?t|doesn'?t|hasn'?t|haven'?t|stopped|never)\s+(?:been\s+)?"
                 r"(?:answer(?:ing)?|repl(?:y|ying)|respond(?:ing)?|pick(?:ing)?\s+up|return(?:ing)?|get(?:ting)?\s+back|back|seen|heard|turn(?:ed)?\s+up|show(?:n|ed)?\s+up)\b"),
    ('deposit', r"\bdeposit\b[^.?!]*\b(?:back|returned|return|kept|keeping|withheld|refund)|\b(?:returned|return|kept|keeping|withheld|back)\b[^.?!]*\bdeposit\b"),
    ('moved', r"\b(?:rebooked|moved|cancell?ed|delayed|bumped)\b.*\b(?:flight|train|ferry|coach)\b|\b(?:flight|train|ferry|coach)\b.*\b(?:cancell?ed|delayed|moved|rebooked)\b"),
    ('stick', r"\bstick(?:s|ing|y)?\b|\bjamm(?:ed|ing)\b|\bwon'?t\s+(?:open|close|shut|slide)\b"),
    ('left', r"\b(?:left|dropped|forgot)\s+(?:my|our|the|a|his|her)\s+(?:[\w-]+\s+){0,2}?(?:on|in|at)\s+(?:the|a)\s+"
             r"(?:bus|train|tube|taxi|cab|plane|flight|coach|tram|uber|restaurant|pub|cafe|shop|cinema|station|airport|gym|office)\b"),
    ('lost', r"\b(?:lost|misplaced|can'?t\s+find|cannot\s+find)\b"),
    ('missed', r"\b(?:missed|overslept|slept\s+through|was\s+late\s+for|forgot\s+(?:about\s+)?(?:my|the|our))\b"),
    ('wrong', r"\bnot\s+(?:mine|ours|for\s+(?:me|us))\b|\b(?:someone|somebody)\s+else'?s\b|\bwrong\s+(?:address|house|flat|door|person|name)\b|"
              r"\b(?:isn'?t|wasn'?t|aren'?t)\s+(?:mine|ours|addressed\s+to\s+(?:me|us)|for\s+(?:me|us))\b|"
              r"\bnext\s+door'?s\s+(?:post|mail|parcels?|letters?|packages?|deliver(?:y|ies))\b|"
              # for whoever lived here before: "letters for the bloke who lived here before", "the previous tenant's post"
              r"\b(?:for|addressed\s+to)\s+(?:the\s+|a\s+)?(?:[\w-]+\s+){0,2}?(?:who\s+(?:used\s+to\s+live|lived|was)\s+here)\b|"
              r"\b(?:previous|former|last|old)\s+(?:owners?|tenants?|occupants?|residents?|people)'?s?\s+(?:post|mail|letters?|parcels?)\b|"
              r"\b(?:post|mail|letters?|parcels?)\s+(?:for|addressed\s+to)\s+(?:the\s+)?(?:previous|former|last|old)\s+(?:owners?|tenants?|occupants?|residents?|people)\b|"
              # meant for someone else, and it ended up here: "addressed to someone down the road got left at mine"
              r"\b(?:to|for)\s+(?:someone|somebody|a\s+neighbou?r|next\s+door|the\s+(?:house|people|family|flat)|number\s+\d+|no\.?\s*\d+)\b"
              r"[^.?!]*?\b(?:left|delivered|dropped|posted|put|pushed|came|arrived|ended\s+up)\b[^.?!]*?"
              r"\b(?:at\s+(?:mine|ours|my|our)|here|to\s+(?:me|us|my|our)|through\s+(?:my|our)|on\s+(?:my|our))\b|"
              # the other order: "the courier left a parcel for number 12 on my doorstep"
              r"\b(?:left|delivered|dropped|posted|put|pushed)\b[^.?!]*?\b(?:to|for)\s+(?:someone|somebody|a\s+neighbou?r|next\s+door|"
              r"number\s+\d+|no\.?\s*\d+|the\s+(?:house|flat|people|family)\s+(?:next\s+door|opposite|across|over\s+the\s+road))\b"),
    ('noise', r"\b(?:grinding|rattl(?:e|es|ing)|squeak(?:s|ing|y)?|bang(?:s|ing)|clunk(?:s|ing)?|buzz(?:es|ing)?|whin(?:e|es|ing)|"
              r"bark(?:s|ing)?|howl(?:s|ing)?|yap(?:s|ping)?|"
              r"(?:horrible|weird|strange|loud|funny)\s+(?:noise|sound))\b"),
    ('leak', r"\b(?:leak(?:s|ing|y)?|drip(?:s|ping)?|keeps?\s+running|won'?t\s+stop\s+running)\b"),
    ('pain', r"\b(?:pain|ache|aches|aching|hurts?|sore|shooting|throbbing|twinge|numb)\b"),
    ('broken', r"\b(?:broken|broke\s+down|stopped\s+working|won'?t\s+(?:turn\s+on|start|work|charge)|not\s+working|keeps?\s+(?:cutting|turning)\s+(?:out|off))\b"),
]
PROBLEMS = [(k, re.compile('(?i)' + p)) for k, p in PROBLEMS]


def frame_of(text):
    for k, rx in FRAMES:
        if rx.search(text):
            return k
    return None


_SOUND_GLOSS = re.compile(r"(?i)^\s*(?:(?:make|utter|emit|produce|give)\s+(?:a\s+|an\s+)?(?:[\w-]+,?\s+){0,3}?(?:noise|sounds?|cry|cries|calls?)\b|"
                          r"cry\s+(?:loudly|out)|(?:howl|wail|shriek|scream|squawk|squeal)\b)")


@functools.lru_cache(maxsize=4096)
def _sound_verb(word, senses=2):
    """The dictionary says the verb is making a sound: "crow" (utter shrill sounds), "screech", "yowl" (cry loudly)."""
    bases = [b for b in dictionary.bases(word)[1:] if b != word] or [word]
    for lemma in bases[:2]:
        for sense in [x for x in (dictionary.senses(lemma)[0] or []) if x[0] == 'verb'][:senses]:
            if _SOUND_GLOSS.search(sense[1]):
                return True
    return False


def problems_of(text):
    found = [k for k, rx in PROBLEMS if rx.search(text)]
    if 'noise' not in found:
        # "the cat yowls all night", "the parrot screeches": a verb whose meaning is making a sound, said of something
        for m in re.finditer(r"(?i)\b(?:my|our|the|his|her|their|next\s+doors?'?s?|neighbou?rs?'?s?)\s+(?:[a-z]+\s+)?([a-z]+)\s+"
                             r"(?:keeps?\s+|always\s+|constantly\s+|won'?t\s+stop\s+)?([a-z]{3,}(?:s|es|ing))\b", text):
            # an animal's verb is read a little deeper: "crow" makes a sound in its third sense
            animal = any(_reaches(sense, {'animal', 'bird', 'mammal', 'fowl'}) for sense in _noun_senses(m[1].lower())[:1])
            if _sound_verb(m[2].lower(), 3 if animal else 2):
                found.append('noise')
                break
    return found


_NUMBERS = set('one two three four five six seven eight nine ten eleven twelve twenty thirty hundred first second third half'.split())
_DET = r"(?:my|our|the|a|an|his|her|their|your|this|that|some)"


def things(text):
    """[(word, class, weight, position)] for the nouns of the message the class reader knows, best first: a rare word
    beats a common one, a word after "my/the/a" beats a bare one, the first named thing beats later ones."""
    from . import lexicon
    out = []
    for m in re.finditer(r"[A-Za-z][a-z'-]{2,}", text):
        w = m[0]
        low = re.sub(r"'s$", '', w.lower()).strip("'")
        if low in _STOP or low in _NUMBERS or (w[0].isupper() and m.start() > 0 and not re.search(r"[.!?]\s*$", text[:m.start()])):
            continue
        det = bool(re.search(rf"(?i)\b{_DET}\s+(?:[a-z-]+\s+)?$", text[:m.start()]))
        found = dictionary.senses(low)[0]
        if found and found[0][0] != 'noun' and not det:
            continue                              # "stop", "check", "died": not the thing it is about
        if not found and low.endswith('ing') and len(low) > 7:
            low = low[:-3]                        # "paddleboarding": the thing done with
        elif re.search(r"(?:ed|ly)$", low) and not _noun_senses(low):
            continue
        got = class_of(low)
        if not got:
            continue
        c, wt = got
        score = wt
        if det:
            score += 0.5
        if lexicon.rare(low):
            score += 0.3
        score -= m.start() / max(len(text), 1) * 0.3
        out.append((w, c, score, m.start()))
    return sorted(out, key=lambda x: -x[2])


def feelings_of(text):
    """[(word, feeling)] in the order said."""
    out = []
    for m in re.finditer(r"[A-Za-z][a-z'-]{3,}", text):
        low = m[0].lower()
        if low in _STOP:
            continue
        if low == 'sorry' and not re.search(r"(?i)\b(?:feel|feeling|felt|am|i'm|so|really|very|truly)\s+$", text[:m.start()]):
            continue                                  # "Sorry, it was 6 mugs": an apology, not guilt
        before = text[:m.start()]
        if re.search(r"(?i)\b(?:smells?|smelled|smelt|looks?|looked|tastes?|tasted|sounds?|sounded|is|was|are|were|it'?s|"
                     r"that'?s|weather|day|film|food|meal)\s+(?:\w+\s+)?$", before) \
                and not re.search(r"(?i)\b(?:i|i'?m|i\s+am|i\s+was|i\s+feel|feeling|felt)\s+(?:\w+\s+){0,2}$", before):
            continue                                  # "smells awful", "the day was miserable": said of a thing
        if low.endswith('ing') and before.strip() and not re.search(r"(?i)\b(?:i'?m|am|was|feel|feeling|felt|so|really|absolutely)\s+$", before):
            continue                                  # "it keeps bleeding": a verb, not a feeling
        f = feeling_of(low)
        if f:
            out.append((m[0], f))
    for m in re.finditer(r"(?i)\b([a-z]+)\s+(up|off|out|down)\b", text):
        f = feeling_of(m[0].lower())
        if f and not any(w.lower() == m[1].lower() for w, _ in out):
            out.append((m[0], f))                     # "fed up", "worn out", "pissed off"
    return out


# ---------------------------------------------------------------------------------------------------------------
# what holds for a whole class of things ({x}: the user's own word for it)
ADVICE = {
    ('food', 'mould'): [
        "With fuzzy mould on {x}, throw it away rather than scraping it off: in soft or wet food (jams, chutneys, "
        "sauces, dips, yoghurt, bread) the mould's threads run well below what you can see.",
        "Only hard cheese and firm fruit or veg can be saved, by cutting at least 2-3 cm around the spot.",
        "Bin it sealed, and wipe the jar or shelf it sat on so the spores don't start on the next one."],
    ('food', 'mould-hard'): [
        "On hard cheese or firm fruit and veg like {x}, you can cut the mould off: take at least 2-3 cm around and below "
        "the spot, keeping the knife out of the mould itself.",
        "Rewrap it in fresh paper or film afterwards, and use it soon.",
        "If the mould has spread through it, or it's soft, crumbly or smells off, throw it away instead."],
    ('food', 'film'): [
        "A smooth, pale, even film on homemade {x} is often harmless yeast or the culture itself.",
        "Dry, fuzzy, raised spots, or any green, blue, black or pink colour, are mould: throw the whole batch away.",
        "If it smells rotten rather than sour, or you're not sure, don't risk it: throw it out and start again with "
        "clean equipment."],
    ('food', 'safe'): [
        "Most opened chilled foods are good for about 3 to 5 days; the label's 'once opened, eat within' line is "
        "the one to go by.",
        "Past that, or if it smells sour or off, looks slimy, or has any mould, throw it away; don't taste it to check.",
        "If in doubt, throw it out: a new {x} costs less than a bad stomach."],
    ('boat', 'bring'): [
        "Wear a buoyancy aid the whole time, and use a leash or stay with your craft if you fall in.",
        "Check the weather, the wind and the tide or river flow before you go; an offshore wind or an outgoing tide "
        "can carry you away from land faster than you can paddle back.",
        "Take water, sun cream, a snack, and a phone in a waterproof pouch; dress to fall in (no cotton, a wetsuit "
        "if the water is cold).",
        "Stay close to the bank, go with someone, and tell someone on land where you're going and when you'll be back."],
    ('shelter', 'wind'): [
        "Peg every leg and guy rope well into the ground, ropes at an angle away from the {x}.",
        "On hard ground, weight each leg: about 10-15 kg a leg (sandbags or water containers), more for a big one.",
        "Keep the side facing the wind closed, or take all the sides off, so wind can't get underneath and lift it.",
        "Check the forecast and the maker's wind limit; if gusts go over it, take it down: a {x} can lift in one gust."],
    ('animal', 'unwell'): [
        "Small animals and birds hide illness, so a {x} that has stopped eating or sits still all day needs a vet "
        "soon; ring today, ideally a vet who sees {x}s (an exotics vet for birds, reptiles and small pets).",
        "Meanwhile keep it warm and quiet, and keep water and its usual food in easy reach.",
        "Note when it last ate, drank and passed droppings; the vet will ask.",
        "Treat it as an emergency if it's breathing hard, can't stand or perch, or hasn't eaten or drunk for a day."],
    ('animal', 'getting'): [
        "Check how long a {x} lives and how much room it needs; many small pets need a far bigger home than shop "
        "cages, and some must live in pairs.",
        "Find out what it eats, how often it needs cleaning out, and how much handling it likes.",
        "Find a vet who treats {x}s before you need one, and price food, bedding and vet bills.",
        "Agree who does the daily care, and who looks after it when you're away."],
    ('animal', 'pest'): [
        "Take away what draws them: food left in the open, scraps, and easy-to-open bins.",
        "Use guards or caged feeders with gaps small birds or animals fit through but bigger ones don't.",
        "Put food in feeders rather than on an open tray or the ground, and give smaller amounts more often.",
        "Move deterrents around now and then; {x} get used to anything that stays the same."],
    ('animal', 'plants'): [
        "Protect what they go for: fine netting, mesh or chicken wire over beds and pots, pegged down at the edges.",
        "For anything that digs, lay mesh just under the soil over bulbs and seeds; for slugs and snails, copper tape, "
        "grit or wool pellets round pots, and evening hand-picking after rain.",
        "Clear hiding places nearby (long grass, boards, pots left upside down), and water in the morning rather than "
        "the evening.",
        "Grow a few extra, or plants {x} tend to leave alone, and encourage birds, frogs and hedgehogs, which eat many pests."],
    ('animal', 'indoors'): [
        "Clean up what draws them: crumbs, spills, pet food and open packets; keep food in sealed tubs and empty the bin often.",
        "Follow their trail back to where they get in, and seal gaps round pipes, skirting boards, doors and windows.",
        "Bait stations or traps from a hardware shop work better than sprays, which only kill the ones you see.",
        "If they keep coming back, or it's a nest you can't reach (wasps, rats, mice in the walls), call the council "
        "or a pest controller."],
    ('animal', 'died'): [
        "I'm so sorry; losing a pet is a real loss, for children most of all.",
        "Tell the children plainly what happened, using the word 'died', and let them be sad and ask questions.",
        "A small goodbye can help: burying it in the garden, a drawing, or planting something in its place.",
        "Expect the sadness to come and go for a while; talking about the good times helps."],
    ('garment', 'smell'): [
        "Don't leave {x} damp: smells come from bacteria in wet fabric. Rinse it in cool fresh water soon after use.",
        "Wash it now and then in cool water with a gentle or specialist wash, no fabric softener.",
        "Soak a set-in smell for an hour in water with a cup of white vinegar or a few spoons of bicarbonate of soda.",
        "Turn it inside out and dry it fully, in the shade and away from direct heat, before you put it away."],
    ('furniture', 'wobble'): [
        "Tighten every screw, bolt and cam lock; they often settle a turn or two after the first few days.",
        "Check the thin back panel is fixed in all round: it is what stops the frame swaying.",
        "Check the floor: pack under the low foot until it stands level.",
        "Fix anything tall to the wall with the anti-tip bracket it came with."],
    ('furniture', 'smell'): [
        "Find the damp first: musty smells come from moisture, so check the wall behind it and the room's air.",
        "Air it outside on a dry, sunny day if you can, or by an open window.",
        "Sprinkle bicarbonate of soda over it, leave it a few hours, then vacuum it off.",
        "Keep it from going back: a gap from the wall, the window open a little, and a dehumidifier in a damp room."],
    ('tool', 'rust'): [
        "Scrub the rust off with wire wool or a scourer and a little oil, and wash off sap and dirt with warm soapy water.",
        "Dry it fully, then oil the pivot and open and close it until it moves freely.",
        "Sharpen the blade with a file or sharpening stone, along the angle it already has.",
        "Keep it dry, and wipe it with an oily rag after use so it doesn't rust again."],
    ('device', 'limescale'): [
        "Those white flakes are limescale from hard water, not harmful, just unpleasant.",
        "Half-fill it with equal parts water and white vinegar (or water and a sachet of citric acid), boil, leave an "
        "hour, then rinse and boil fresh water once or twice.",
        "Descale every month or so in a hard water area."],
    ('carer', 'check'): [
        "Check they are registered or qualified for the work, where that applies (for childcare, with the official "
        "regulator), and hold first aid and insurance.",
        "Ask for references from people they work for now, and follow them up.",
        "Meet them first, with your child or pet, and see how they get on.",
        "Agree hours, fees, what happens when they're ill, and what they will and won't do, in writing; start with a trial."],
    ('carer', 'tell'): [
        "Write it all down in one place: the daily routine, food and how much, walks or play, and bedtimes.",
        "Where things are: food, leads or litter, cleaning things, spare keys.",
        "Who to call: your number, a local backup, and the vet's or doctor's name and number, with permission to treat.",
        "Any medicines and how to give them, and house basics: alarm code, bins day, the stopcock and the wifi."],
    ('carer', 'late'): [
        "Raise it soon and plainly, at a calm moment: 'You've been arriving after the time we agreed, which leaves "
        "me stuck. Can we fix a time that works?'",
        "Ask if something has changed for them; there may be a reason you can work around.",
        "Agree a clear time and what happens if they're running late (a message in advance)."],
    ('document', 'lost'): [
        "Search properly first: every bag, coat and drawer, and anywhere you last used it.",
        "If it's still missing, report it lost or stolen; that cancels it, so only once you're sure.",
        "Apply for a replacement straight away; for a passport with travel soon, use the paid fast-track service "
        "and book the earliest appointment.",
        "Keep a photo or copy of the new one somewhere safe."],
    ('company', 'charged'): [
        "Gather the proof: the bank statement line, the booking or order, the terms you agreed to, and any "
        "cancellation confirmation.",
        "Write to them, say exactly which charge is wrong and why, and ask for the money back by a date (14 days is fair).",
        "If they don't refund, ask your bank or card provider to dispute the payment, and cancel the direct debit or "
        "payment with your bank so it can't happen again."],
    ('company', 'delivery'): [
        "Check around: porch, bins, safe places, and the neighbours; look for a delivery photo in the tracking.",
        "Contact the seller rather than the courier: your contract is with them, and it's their job to find it or "
        "send a replacement or refund.",
        "If the seller won't help, ask your card provider about a dispute."],
    ('company', 'deposit'): [
        "Ask them in writing for the deposit back, with a date to reply by, and ask for an itemised list of any "
        "deductions.",
        "Check which deposit protection scheme holds it (they must tell you); if they won't pay, raise a free "
        "dispute with that scheme.",
        "Keep photos and the check-in inventory; they are your evidence."],
    ('company', 'moved'): [
        "When the airline or operator changes your journey, you can usually choose a refund or another option.",
        "If you're left waiting, they owe you meals, and a hotel if it runs overnight; keep every receipt.",
        "You may also be owed compensation depending on how much notice they gave and the length of delay; claim in "
        "writing, quoting your booking reference."],
    ('event', 'missed'): [
        "Contact them now, by phone if you can: a quick, honest apology and a one-line reason.",
        "Ask straight away whether you can rearrange, and offer times.",
        "Most people will if you get in touch before they chase you."],
    ('event', 'ahead'): [
        "Nerves before {x} are normal, and a bit of adrenaline helps you focus.",
        "Do something calm the evening before, and get a proper night's sleep rather than going over it all again.",
        "On the day, eat something, arrive early, and slow your breathing: in for 4, out for 6.",
        "If something goes wrong in the middle, it isn't over: pause, breathe, and carry on."],
    ('event', 'slip'): [
        "Everyone else will have forgotten it long before you do; people remember how you took it, not the slip.",
        "If it comes up, laugh along: it shows you're fine and it ends the moment.",
        "Be as kind to yourself as you'd be to a friend who did the same."],
    ('body', 'worry'): [
        "Most aches like this settle within a few weeks, but see a GP if it lasts, keeps getting worse, or stops you sleeping.",
        "Get urgent help for numbness or weakness, loss of bladder or bowel control, fever, or pain after an injury.",
        "Meanwhile keep gently moving, and use ordinary painkillers if they suit you."],
    ('device', 'necessary'): [
        "For anything that burns gas or oil, yes: a yearly service checks it is burning safely and not leaking carbon "
        "monoxide, and it's often needed to keep the warranty.",
        "It also catches small faults before they become breakdowns, usually in winter.",
        "Whatever you decide, have a carbon monoxide alarm near it."],
    ('garment', 'safe'): [
        "It's fine now and then, but drying clothes indoors all winter puts a lot of water into the air, which "
        "settles as condensation and can lead to damp and mould.",
        "Open a window a little or run a dehumidifier in the room while they dry.",
        "Use an airer rather than covering the radiators, which also makes the heating work harder."],
}


ADVICE[('person', 'cancels')] = [
    "Raise it with them kindly rather than letting it build: 'I've noticed our plans keep falling through at the "
    "last minute, and I end up disappointed. Is everything OK?'",
    "Listen: there may be something going on (money, health, work, anxiety) that makes plans hard to keep.",
    "Try plans that are easy to keep: shorter, closer to them, or ones that don't matter if they're late.",
    "If it carries on, it's fair to stop doing the organising and let them suggest the next one."]
ADVICE[('carer', 'delivery')] = [
    "Message them in writing today (text or email, so there's a record): say they didn't come or call, and ask them to "
    "confirm a new time or cancel.",
    "Don't pay anything more up front; if you paid a deposit and they won't rebook, ask for it back in writing.",
    "Line up someone else meanwhile: get a second quote or ask neighbours who they use, especially if it's urgent.",
    "If they went through a booking site or trade scheme, report the no-show there; a fair, factual review helps others."]
ADVICE[('post', 'wrong')] = [
    "Check the name and address on the {x}: if it's for a neighbour or a nearby number, just drop it round.",
    "If not, contact the courier or Royal Mail (the label or tracking number tells you which) and ask them to collect it; "
    "you can also write 'not known at this address' on it and put it back in the post if it came by post.",
    "Don't open it, and don't keep or sell it: it still belongs to the sender or the person it's for.",
    "If you're being sent goods you never ordered in your own name, tell the seller and your bank, as it can be a scam."]
ADVICE[('animal', 'noise')] = [
    "Raise it calmly and early, face to face or in a friendly note: if it happens while they're out, they may honestly "
    "not know.",
    "Stick to facts, not blame: when it happens and for how long ('most weekdays from about 9 until lunchtime').",
    "Suggest a way forward rather than a complaint: a dog walker or sitter, a trainer for separation anxiety, or "
    "leaving a radio on.",
    "Keep a simple log of dates and times; if nothing changes after a few weeks, your council's noise team can step in."]
ADVICE[('animal', 'damage')] = [
    "It isn't naughtiness: scratching, chewing and digging are needs, so give the {x} somewhere it's allowed to do it.",
    "Put that right next to the thing it's damaging (a sturdy, tall scratching post or a chew toy), and reward it "
    "every time it uses it.",
    "Make the target unappealing for a few weeks: a throw or double-sided tape over it, or block access.",
    "Never shout or punish afterwards; interrupt calmly and move it to the right place."]
ADVICE[('food', 'keep')] = [
    "Cooked homemade food keeps about 2 to 3 days in the fridge; cool it within a couple of hours and keep it covered.",
    "If you won't eat it by then, freeze it in portions: it keeps well for about 3 months.",
    "Reheat it once only, until it's piping hot all the way through, and throw it out if it smells or looks off."]
ADVICE[('device', 'broken')] = [
    "Switch it off and unplug it (or turn off the fuel or water) before you look at anything.",
    "Check the simple causes first: power or fuel, a filter, anything caught, blocked or loose, and any error light.",
    "Look up the model's troubleshooting page or manual; most common faults have a simple fix listed.",
    "If it's still under warranty, or the fix means opening it up, call the maker or an engineer rather than forcing it."]
ADVICE[('device', 'smell')] = [
    "Clean the parts that trap dirt and water: the filter, the door seal or gasket, the drawer or tray, and any drain hole.",
    "Run it empty on its hottest setting with a cleaner made for it, or a cup of white vinegar or bicarbonate of soda.",
    "Wipe it dry and leave the door or lid open between uses so it can air.",
    "If the smell is burning or electrical rather than musty, stop using it and get it checked."]
ADVICE[('fitting', 'noise')] = [
    "Squeaks and creaks are nearly always the hinges: a drop of oil or a squirt of silicone spray on each, then open "
    "and close it a few times; lift a rising hinge pin to get oil down it.",
    "Tighten every hinge and latch screw; if one just spins, pack the hole with matchsticks and glue, or use a longer screw.",
    "A rattle is usually a gap: adjust the latch or keep, or add self-adhesive draught strip where it meets the frame.",
    "If the frame itself has moved or the hinges are worn through, replace the hinges; they're cheap."]
ADVICE[('fitting', 'stick')] = [
    "Look for the shiny or worn spot where it rubs, and check the screws first: loose hinges or runners cause most sticking.",
    "For drawers and sliding parts, clean the runners and rub them with candle wax or a little silicone spray.",
    "If it swells in damp weather, wait for a dry spell, then sand or plane the rubbing edge a little and seal it with paint.",
    "Don't force it; a bent runner or hinge is harder to fix than a loose screw."]
ADVICE[('device', 'noise')] = [
    "Switch it off and unplug it; a new noise usually means something caught, loose or worn.",
    "Check for something stuck where the noise comes from: a filter, a trap, a fan, or something under or behind it.",
    "Check the feet and fixings: a lot of rattles are just it not standing level or a loose panel.",
    "If it's a grinding or burning smell from the motor or pump, stop using it and get it looked at."]
ADVICE[('device', 'leak')] = [
    "Turn off the water to it (the valve on the pipe, or the stopcock) and put something down to catch drips.",
    "Find where it comes from: a loose connection, a worn washer or seal, or a valve that doesn't shut.",
    "Tightening a fitting or swapping a washer or seal is often all it takes; take the old part to a shop to match.",
    "If it's coming from inside a sealed part, or you can't stop it, call a plumber or engineer."]
ADVICE[('child', 'young')] = [
    "At this age it's normal: big feelings arrive before the words and the self-control to handle them.",
    "Give warnings before changes ('five more minutes, then shoes'), and a choice where you can ('scooter or walk?').",
    "Stay calm and close in the moment; keep it short, and don't give in to what the meltdown was about.",
    "Notice and praise the times it goes well, and keep the routine steady; tiredness and hunger make it worse."]
ADVICE[('child', 'teen')] = [
    "It's normal for teenagers to pull back, and it doesn't mean they don't need you.",
    "Talk side by side rather than face to face: in the car, cooking, walking the dog; questions land better then.",
    "Listen more than you ask, and don't jump to advice or worry out loud.",
    "Keep some time together that's easy and regular, and show interest in what they care about."]
ADVICE[('medicine', 'safe')] = [
    "Check each one's leaflet: it lists the medicines it mustn't be taken with.",
    "Take each at its own dose and spacing, and watch for the same ingredient in two products (cold remedies often "
    "contain paracetamol).",
    "A pharmacist can check the combination for you in a minute, for free, including with anything else you take.",
    "Different rules apply in pregnancy, for children, and with kidney, liver or stomach problems: ask first."]
ADVICE[('trip', 'bring')] = [
    "Check the forecast for where you're going, and pack for the worst of it.",
    "Layers rather than one thick coat, a proper waterproof, warm socks and shoes or boots that can get wet.",
    "A torch or head torch, phone charger or power bank, and any medicines you need.",
    "Something warm to sleep in, and a hat; nights are much colder than days, outside of summer."]


def _points(key, x):
    x = re.sub(r"['’]s$", '', x) if isinstance(x, str) else x      # "the boiler's making a noise": the thing is "boiler"
    return [p.format(x=x) for p in ADVICE[key]]


def _plural(word):
    return word if word.lower().endswith('s') else word + 's'


def _bulleted(lead, points):
    return (lead + '\n\n' if lead else '') + '\n'.join('- ' + p for p in points)


# ---------------------------------------------------------------------------------------------------------------
# what happened, for a message that tells rather than asks
OFFENCE = re.compile(r"(?i)\b(?:my|our|the|his|her)\s+(?:[a-z]+\s+)?[a-z]+\s+(?:has\s+|have\s+|just\s+|went\s+and\s+|keeps\s+)?"
                     r"(?:[a-z]+ed|ate|took|broke|stole|drank|read|threw|lost|wore|eating|taking|using|borrowing)\s+"
                     r"(?:all\s+|some\s+of\s+)?(?:my|our)\s+\w+|\b(?:without\s+(?:asking|telling|permission))\b")
SLIP = re.compile(r"(?i)\b(?:i\s+)?(?:trip(?:ped|ping)|fell|falling|called|calling|said|saying|spilt|spilled|"
                  r"spilling|forgot|forgetting|walked|walking|tripped|dropped|dropping|waved|waving|snorted|burped|slipped)\b[^.?!]*\b(?:in\s+front\s+of|"
                  r"on\s+stage|the\s+whole|everyone|at\s+(?:the|my|our|her|his)\s+\w+)")
AHEAD = re.compile(r"(?i)\b(?:about|before|for)\s+(?P<np>(?:my|our|the|his|her|their)\s+(?:[a-z']+\s+){0,5}?[a-z]+)\s+"
                   r"(?:tomorrow|tonight|today|next\s+\w+|this\s+\w+|on\s+\w+day|in\s+\w+\s+(?:days?|weeks?))\b|"
                   r"\babout\s+(?P<act>(?:going|getting|starting|moving|going\s+back)\b[^.?!,]{3,60})")
DIED = re.compile(r"(?i)\b(?:died|passed\s+away|was\s+put\s+down|had\s+to\s+be\s+put\s+down|we\s+lost|"
                  # the causative shape: "had to have our dog put down", "had him put to sleep", "were put to sleep"
                  r"(?:have|had|having|get|got)\s+(?:(?:our|my|his|her|their|the)\s+(?:\w+\s+){0,2}?\w+|him|her|them|it)\s+put\s+(?:down|to\s+sleep)|"
                  r"(?:was|were|been|be)\s+put\s+to\s+sleep|"
                  r"(?:was|got)\s+(?:run\s+over|hit\s+by\s+a\s+(?:car|van|lorry|bus)|killed))\b")
LEAVING = re.compile(r"(?i)\b(?:is|are|'s|'re)\s+(?:moving|emigrating|relocating)\s+(?:abroad|away|to|overseas|next)\b|"
                     r"\b(?:is|are|'s|'re)\s+(?:retiring|leaving\s+(?:work|the\s+company|the\s+job|for)|going\s+travelling)\b")
ACHIEVED = re.compile(r"(?i)\b(?:won(?!['’]t)|passed(?!\s+away|\s+out)|promoted|got\s+(?:the\s+job|the\s+place|a\s+place|in|into|engaged)|"
                      r"been\s+accepted|got\s+accepted|engaged|been\s+offered|got\s+offered|made\s+it\s+(?:into|onto|to)|qualified|graduated|"
                      r"aced|nailed|(?:ran|did|finished|completed|swam|cycled|climbed|walked|baked|built|sold)\s+(?:my|our|a|the)\s+(?:very\s+)?first)\b")
BIRTH = re.compile(r"(?i)\b(?:had|has\s+had|have\s+had|'ve\s+had|gave\s+birth\s+to|welcomed)\s+(?:a|her|his|their|our|the|my)\s+(?:(?:baby|little|new|beautiful|healthy|first|second|third)\s+)*"
                   r"(?:baby|boy|girl|son|daughter|twins?)\b|\b(?:was|were)\s+born\b|\bgave\s+birth\b")
# what the dictionary says a verb does when it names a success: "be successful; achieve a goal", "receive an academic
# degree upon completion", "finish a task completely", "eliminate by paying off (debts)", "come out better in a competition"
SUCCESS_GLOSS = re.compile(r"(?i)\b(?:success\w*|succeed\w*|achiev\w*|accomplish\w*|attain\w*|upon\s+completion|finish\s+a\s+task|"
                           r"come\s+out\s+better|be\s+the\s+winner|by\s+one's\s+efforts|with\s+effort|meet\s+requirements|prove\s+capable|"
                           r"paying\s+off|discharge\s+a\s+debt|debts?)\b")
_SUBJECT_VERB = re.compile(r"(?i)(?:\b(?P<who>i|we|my\s+[a-z]+|our\s+[a-z]+|he|she|they)\s+|^\s*(?=(?:just|finally|at\s+last)\s)|^\s*(?P<bare>(?=[a-z]+(?:ed|id|ot|ught|ade)\b)))(?:(?:'ve|have|has|had|just|finally|now|also|actually|"
                           r"only|really|officially|at\s+last)\s+)*(?P<v>[a-z]+)(?:\s+(?P<p>off|through|up|out|in))?\b")


_TIME_COUNT = r"(?:\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|a\s+hundred)"
# "six months sober as of today", "a year debt-free": a stretch of time spent in a state, marked as reached today
MILESTONE = re.compile(rf"(?i)^\s*(?:(?:it'?s|it\s+has|it'?s\s+been|that'?s|i'?m|i\s+am|we'?re)\s+(?:been\s+|now\s+|officially\s+)*)?{_TIME_COUNT}\s+"
                       r"(?:days?|weeks?|months?|years?)\s+(?:of\s+being\s+|now\s+)?(?P<state>(?:[a-z]+(?:-|\s+)){0,3}?[a-z]+)\s*"
                       r"(?:today|now|as\s+of\s+today|this\s+week|this\s+month|tomorrow)\b")


# the state first and the time after: "finally debt free after 6 years", "sober for two years now"
MILESTONE_AFTER = re.compile(rf"(?i)^\s*(?:(?:finally|now|officially|at\s+last)\s+|(?:i'?m|i\s+am|we'?re|we\s+are)\s+(?:finally\s+|now\s+|officially\s+)*)"
                             r"(?P<state>(?:[a-z]+(?:-|\s+)){0,2}?[a-z]+)\s+(?:after|for)\s+" + _TIME_COUNT +
                             r"\s+(?:days?|weeks?|months?|years?)\b")


def _absence_state(phrase):
    """A state that is the lack of something: "smoke free", "sober", "without a drink", "clean"."""
    if re.search(r"(?i)\bfree\b|\bwithout\b|\bno\s+more\b|\boff\s+(?:the\s+)?(?:booze|drink|cigarettes|alcohol)\b", phrase):
        return True
    word = phrase.split()[-1].lower()
    for sense in [x for x in (dictionary.senses(word)[0] or []) if x[0] in ('adj', 'adjective', 'a', 's')][:2]:
        if re.match(r"(?i)\s*(?:not\b|free\s+(?:from|of)\b|without\b|abstaining\b)", sense[1]):
            return True
    return False


def _heats(word):
    """A device the dictionary says heats water or a building, or burns fuel ("boiler", "furnace", "storage heater")."""
    word = re.sub(r"['’]s$", '', word or '')
    for form in dict.fromkeys([word.lower(), *dictionary.bases(word.lower())]):
        if any(re.search(r"(?i)\b(?:heated|heats|heating|heat\s+is\s+produced|to\s+steam|hot\s+water|furnace|burns?\s+(?:gas|oil|fuel))\b", s_[1]) for s_ in _noun_senses(form)[:2]):
            return True
    return False


ADVICE_HEATER = {
    'noise': [
        "Banging or kettling when the heating comes on is common, and usually air, low pressure or limescale in the system.",
        "Check the pressure gauge on the {x}: most sit around 1 to 1.5 bar when cold; if it's low, top it up as the manual shows.",
        "Bleed the radiators (heating off, a radiator key, a cloth to catch drips), starting downstairs, then recheck the pressure.",
        "If it keeps banging, get a Gas Safe registered engineer to look at it (often a pump, a valve or a system flush); "
        "if you ever smell gas or see the flame go yellow, turn it off, open windows and call the gas emergency line."],
    'leak': [
        "Turn the {x} off and put a tray or towels under the drip; if water is near electrics, switch those off at the fuse box.",
        "Check the pressure gauge: a leak usually makes it drop, and the {x} may lock out until it's topped up.",
        "A drip from the small pipe outside is often the pressure relief valve: it means the pressure went too high.",
        "Book a Gas Safe registered engineer; don't open the casing yourself. If you smell gas, call the gas emergency line."],
    'broken': [
        "Check the basics first: power to the {x}, the thermostat and timer settings, and the pressure gauge (about 1 to 1.5 bar).",
        "Try a reset (the button or dial in the manual), once; if it locks out again, leave it.",
        "In cold weather a frozen condensate pipe outside is a common cause: pour warm (not boiling) water over it.",
        "If it still won't fire, call a Gas Safe registered engineer; if you smell gas, turn it off and call the gas emergency line."],
}
for _p, _lines in ADVICE_HEATER.items():
    ADVICE[('heater', _p)] = _lines


def _sent_thing(word):
    """A thing the dictionary says is addressed or sent to someone ("a written message addressed to a person")."""
    for form in dict.fromkeys([word.lower(), *dictionary.bases(word.lower())]):
        if any(re.search(r"(?i)\b(?:addressed|sent|mailed|posted|delivered)\b", s_[1]) for s_ in _noun_senses(form)[:2]):
            return True
    return False


def _born_word(word):
    """A noun the dictionary defines as offspring or the newly born ("triplets", "twins")."""
    for form in dict.fromkeys([word.lower(), *dictionary.bases(word.lower())]):     # "twins" -> "twin"
        for sense in [x for x in (dictionary.senses(form)[0] or []) if x[0] == 'noun'][:2]:
            if re.search(r"(?i)\b(?:offspring|born|newborn|infant)\b", sense[1]):
                return True
    return False


# what the dictionary says is done to someone when they are given a place or a step up: "give a promotion to or assign
# to a higher position", "allow to enter; grant entry to", "engage or hire for work", "select by a vote", "select
# carefully from a group", "receive willingly something given"
_GIVEN_GLOSS = re.compile(r"(?i)\b(?:promotion|higher\s+position|grant\s+entry|right\s+to\s+be\s+part|hire\s+for\s+work|"
                          r"select\s+by\s+a\s+vote|select\s+carefully|chosen\s+for|short\s+list|award\w*|honou?r\w*|"
                          r"promise\s+of\s+marriage|engaged\s+to\s+be\s+married|recogni[sz]\w*\s+(?:for|of)\s+merit)\b")
_GIVEN = re.compile(r"(?i)(?:^|\b(?:i|we|i'?ve|we'?ve|i'?m|we'?re|my\s+[a-z]+|our\s+[a-z]+|he|she|they|just|finally)\s+)"
                    r"(?:(?:just|finally|now|officially|actually)\s+)*(?:got|get|been|was|were|have\s+been|has\s+been|'ve\s+been|'s\s+been)\s+"
                    r"(?:(?:just|finally|officially)\s+)?(?:(?P<made>made|named|appointed|voted)\s+(?:the\s+|a\s+|an\s+)?(?P<role>[a-z]+)|(?P<part>[a-z]+(?:ed|en)))\b")


@functools.lru_cache(maxsize=2048)
def _given_verb(participle):
    """The participle's verb, by the dictionary, gives someone a place or a step up ("promoted", "accepted", "elected")."""
    word = participle.lower()
    if re.fullmatch(r"engaged", word):
        return True                               # "got engaged": the promise of marriage, said with "got"
    bases = [b for b in dictionary.bases(word)[1:] if b != word] or [word]
    for lemma in bases[:2]:
        for sense in [x for x in (dictionary.senses(lemma)[0] or []) if x[0] == 'verb'][:3]:
            if _GIVEN_GLOSS.search(sense[1]):
                return True
    return False


def _role_word(word):
    """A noun for a role someone holds ("captain", "head", "partner", "manager"), not an adjective state."""
    w = (word or '').lower()
    if dictionary.senses(w, 'adjective')[0] and not _noun_senses(w):
        return False
    first = (dictionary.senses(w)[0] or [None])[0]
    if first and first[0] != 'noun':
        return False                              # "redundant", "homeless": a state first
    senses = _noun_senses(w)
    if any(re.search(r"(?i)\b(?:unfortunate|without|lack(?:ing|s)?|poor|deprived|victim|unemployed|out\s+of\s+work)\b", s_[1]) for s_ in senses[:2]):
        return False                              # "homeless": a person, but a hardship, not a role given
    return _is_person(w) or any(re.search(r"(?i)\b(?:in\s+charge|leader|officer|position|office|title|member|chief|head\s+of)\b", s_[1])
                                for s_ in senses[:8])


def given(text):
    """'self' or 'other' when the message says someone was given a place or a step up ("got promoted", "my sister got
    accepted onto the course", "been made captain"); None otherwise."""
    if re.search(r"(?i)\b(?:not|didn'?t|never|failed|wasn'?t|haven'?t|hasn'?t)\b", text):
        return None
    m = _GIVEN.search(text)
    if not m or not ((m['made'] and _role_word(m['role'])) or (m['part'] and _given_verb(m['part']))):
        return None                               # "made captain" is a role; "made redundant" is a state, not a step up
    who = re.search(r"(?i)\b(?:my|our)\s+([a-z]+)\s+(?:(?:just|finally|now)\s+)*(?:got|get|has|have|was|were|'s)\b", text[:m.end()])
    return 'other' if who and _is_person(who[1]) else 'self'


# a round or big birthday: "my grandad turned 90 yesterday", "I'm 40 today", "her 18th birthday"
AGE_TURNED = re.compile(r"(?i)\b(?:turned|turns\s+(?=\d+\s+(?:today|tomorrow|next|this|on)\b)|(?:is|'s|are|'re|am|'m)\s+turning\s+(?=\d+\b))\s*(?P<n>\d{2,3})\b(?!\s*(?:%|pounds|quid|miles|minutes|degrees|mph|kmh))|"
                        r"\b(?:i'?m|i\s+am|she'?s|he'?s|they'?re)\s+(?P<m>\d{2,3})\s+today\b|\b(?P<o>\d{2,3})(?:st|nd|rd|th)\s+birthday\b")


def _ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def achieved(text):
    """'birth', 'self' or 'other' when the message tells of a success or a birth (the speaker's, or someone close to
    them: "my son just got his offer"), from the verb's dictionary sense and the sentence shape; None otherwise."""
    if re.search(r"(?i)\b(?:not|didn'?t|never|failed|couldn'?t|haven'?t|hasn'?t|won'?t|wasn'?t)\b", text):
        return None
    if BIRTH.search(text):
        return 'birth'
    if AGE_TURNED.search(text) and '?' not in text:
        return 'birthday'                         # said as news, not a question about planning one
    had = re.search(r"(?i)\b(?:had|has\s+had|have\s+had|'ve\s+had|welcomed)\s+(?:(?:a|her|his|their|our|the|my|healthy|beautiful|baby|little)\s+)*([a-z]+)\b", text)
    if had and _born_word(had[1]):
        return 'birth'
    mile = MILESTONE.search(text) or MILESTONE_AFTER.search(text)
    if mile and _absence_state(mile['state']):
        from . import lexicon
        # "debt free": the trouble word is what is gone, so it is read with the state taken out
        if lexicon.kind(text.replace(mile['state'], ' ')) != 'trouble':
            return 'self'
    old = ACHIEVED.search(text)
    finally_ = re.search(r"(?i)\b(?:finally|at\s+last|after\s+(?:\w+\s+){0,2}(?:years?|months?|attempts?|tries|goes))\b", text)
    for m in _SUBJECT_VERB.finditer(text):
        verb = m['v'].lower()
        if verb in ('am', 'is', 'are', 'was', 'were', 'be', 'been', 'got', 'get', 'go', 'went', 'feel', 'felt', 'think', 'want', 'need'):
            if not (old and old.start() >= m.start('v')):
                continue
        bases = [b for b in dictionary.bases(verb)[1:] if b != verb] or ([verb] if re.search(r"ed$", verb) else [])
        past = bool(bases) or bool(re.search(r"(?i)\b(?:'ve|have|has|had)\s+(?:\w+\s+)?$", text[m.start():m.start('v')]))
        if not past:
            continue
        lemmas = bases or [verb]
        glosses = []
        for lemma in lemmas[:2]:
            if m['p']:
                glosses += [g[1] for g in (dictionary.senses(f"{lemma} {m['p']}")[0] or []) if g[0] == 'verb'][:3]
            glosses += [g[1] for g in (dictionary.senses(lemma)[0] or []) if g[0] == 'verb'][:2]
        from . import lexicon
        if lexicon.kind(text[m.start('v'):m.end()]) == 'trouble':
            continue                              # "finally broke down": something gone wrong, however long it took
        if m['bare'] is not None and not finally_:
            continue                              # a sentence opening on its verb is news only when it says it took a while
        who = (m['who'] or 'i').lower()
        if who not in ('i', 'we') and not _is_person(who.split()[-1]) and who not in ('he', 'she', 'they'):
            continue                              # "my boiler finally ...": a thing, not someone the news is about
        if any(SUCCESS_GLOSS.search(g) for g in glosses) or finally_ or (old and old.start() >= m.start('v')):
            return 'self' if who in ('i', 'we') else 'other'
    if old and re.search(r"(?i)\b(?:i|i'?ve|i'?m|we|we'?ve)\b", text):
        return 'self'
    return 'other' if old and re.search(r"(?i)\b(?:my|our)\s+[a-z]+", text) else None


def whose_news(text):
    """'other' when the sentence is about someone close ("my son just got his offer"), else 'self'."""
    m = re.match(r"(?i)\s*(?:(?:guess\s+what|so|well|omg|wow)[,!.]?\s+)?(?:my|our)\s+([a-z]+)\b", text)
    return 'other' if m and _is_person(m[1]) else 'self'


def good_news_reply(text, how):
    """Congratulations that fit who it happened to."""
    person = None
    for who in re.finditer(r"(?i)\b(?:my|our)\s+((?:[a-z]+\s+)?[a-z]+)\b", text):
        words = who[1].lower().split()          # "my best mate", "my little sister": the person word, with its describer
        if len(words) == 2 and _is_person(words[-1]) and dictionary.senses(words[0], 'adjective')[0]:
            person = ' '.join(words)             # "my best mate": a describer, then the person
            break
        if _is_person(words[0]):                 # "my sister had": the person is the first word
            person = words[0]
            break
        if _is_person(words[-1]):                # "my best mate": a describer, then the person
            person = ' '.join(words)
            break
    if how == 'birthday':
        m = AGE_TURNED.search(text)
        n = int(m['n'] or m['m'] or m['o'])
        ahead = re.search(r"(?i)\b(?:turns|turning)\b", text) and not re.search(r"(?i)\btoday\b", text)
        if ahead:                                 # "my grandad turns 100 next week": still to come
            who = f"your {person}" if person else 'you'
            return (f"Wow, {n}! That's a huge milestone, and lovely that {who} {'gets' if person else 'get'} to celebrate it. "
                    f"Are you planning something special for the day?" + (" A card from the King is worth arranging for a 100th, if "
                    "it isn't already." if n == 100 else ''))
        party = re.search(r"(?i)\b(?:party|do|celebration|meal|surprise)\b", text)
        extra = " And a surprise party, that's lovely; how did they take it?" if party and re.search(r"(?i)surprise", text) else \
            (" How did the celebration go?" if party else " How are you celebrating?")
        if person:
            return f"Happy {_ordinal(n)} to your {person}! That's a real milestone.{extra}"
        return f"Happy {_ordinal(n)} birthday! That's a real milestone.{extra}"
    if how == 'birth':
        many = re.search(r"(?i)\b(?:twins|triplets|quads|quadruplets|babies)\b", text)
        baby = 'two new babies' if many and many[0].lower() == 'twins' else ('new babies' if many else 'a new baby')
        if person:
            return (f"Congratulations, that's lovely news! {baby[0].upper() + baby[1:]} for your {person}. Please pass on "
                    f"congratulations; how are they all doing?")
        return (f"Congratulations, that's wonderful news! Welcome to the little {'ones' if many else 'one'}. "
                f"How are you all doing?")
    if how == 'other' and person:
        return f"That's brilliant news, congratulations to your {person}! You must be really proud of them."
    return "That's brilliant news, congratulations! You must be really pleased. How are you going to celebrate?"


def _is_person(word):
    try:
        # the first two noun senses: "mum" is a chrysanthemum first and "informal terms for a mother" second
        for sense in [x for x in (dictionary.senses(word.lower())[0] or []) if x[0] == 'noun'][:2]:
            if sense[0] == 'noun' and _reaches(sense, {'person', 'relative', 'kin', 'family', 'friend', 'kinsman', 'kinswoman',
                                                         'child', 'offspring', 'spouse', 'partner', 'sibling', 'parent'}):
                return True
    except Exception:
        return False
    return False


CARE = re.compile(r"(?i)\b(?:kids|children|child|baby|toddler|nephew|niece|grandchildren|look(?:ing)?\s+after|all\s+weekend|have\s+to)\b")
MONEY = re.compile(r"(?i)\b(?:cash|money|skint|broke|afford|overdrawn|payday|pennies|funds)\b")
BILL = re.compile(r"(?i)\b(?:due|bill|tax|rent|insurance|mortgage|payment|fine|invoice)\b")
STAPLE = re.compile(r"(?i)\b(rice|pasta|noodles|bread|toast|potatoes?|couscous|wraps?|tortillas?|oats|crackers)\b")


def _you(np):
    return re.sub(r"(?i)\b(?:my|our)\b", 'your', np)


def _is_kin(word):
    """Family, a partner or a friend: some sense of the word reaches a relative, a lover or a friend."""
    senses = _noun_senses(word.lower())[:5]
    return any(_reaches(sense, {'relative', 'kinsman', 'kinswoman', 'sibling', 'lover', 'spouse', 'friend', 'family', 'mate'})
               for sense in senses[:3]) \
        or any(re.search(r"(?i)\b(?:friend|partner\s+in\s+marriage|spouse)\b", sense[1]) for sense in senses)


def _reaches(sense, words, depth=6):
    """True if the sense's hypernym chain reaches one of the words."""
    cur = sense
    for _ in range(depth):
        if any(h.lower() in words for h in cur[5]):
            return True
        if not cur[5]:
            return False
        nxt = _noun_senses(cur[5][0].lower())[:1]
        if not nxt:
            return False
        cur = nxt[0]
    return False


def _foods(text):
    """The things said that can be eaten, by any of their readings ("a tin of tuna": the fish, as food)."""
    out = []
    for m in re.finditer(r"[A-Za-z][a-z'-]{2,}", text):
        low = m[0].lower()
        if low in _STOP or feeling_of(low):
            continue
        found = dictionary.senses(low)[0]
        if found and found[0][0] != 'noun' and not re.search(rf"(?i)\b{_DET}\s+(?:[a-z-]+\s+)?$", text[:m.start()]):
            continue
        if classes(low).get('food', 0) >= 0.3 or (class_of(low) or ('',))[0] == 'food':
            out.append(m[0])
    return out


def _statement(text, low, feels, found, probs):
    feel = [f for _, f in feels]
    kinds = {f for f in feel}
    top = found[0] if found else None
    # good news, the dictionary's or a plain achievement said with surprise or joy
    from . import lexicon
    if DIED.search(text):
        animal = next((w for w, c, _, _ in found if c == 'animal'), None)
        if animal and re.search(r"(?i)\b(?:kids?|children|child|son|daughter|toddler|little\s+one)\b", text):
            return dict(kind='died', response=_bulleted('', _points(('animal', 'died'), animal)))
        if animal and re.search(r"(?i)\b(?:my|our)\s+(?:\w+\s+)?(?:mum|dad|mother|father|sister|brother|friend|partner|wife|"
                                r"husband|nan|gran|grandad|grandma|neighbour|flatmate)'?s?\b|\b(?:he|she|they)\s+(?:is|are|'s|'re)\b", text):
            return dict(kind='died:other', response=_bulleted("I'm so sorry; losing a pet is a real grief, and it can hit as hard "
                                                              "as losing a person.", [
                "Be there and let them talk about the animal: the stories, the habits, the daft things it did.",
                "Don't rush to 'it was only a pet' or 'you could get another'; just say you're sorry and that it was loved.",
                "Practical help is kind too: a meal, a card, help with the burial or the vet's arrangements.",
                "Check in again in a week or two, when everyone else has stopped asking."]))
        if animal:
            return dict(kind='died:own', response=_bulleted("I'm so sorry. Losing a pet is losing family, and it's normal for "
                                                            "it to hurt this much.", [
                "Let yourself grieve; crying, missing the routines and the empty spaces are all part of it.",
                "Talk about them with people who knew them, or keep a photo, their collar, or a few words about them somewhere.",
                "There's no right time to get another pet; it's fine to wait, and fine not to.",
                "If it stays this heavy for weeks, pet bereavement support lines are there to talk to."]))
        return dict(kind='died', response="I'm so sorry. Losing someone is one of the hardest things there is, and "
                                          "there's no right way to feel. Is there anyone with you, or anything I can "
                                          "help with, like what to say or what needs doing first?")
    how = achieved(text)
    handed = given(text)
    if handed and not kinds & {'sad', 'anger', 'fear', 'shame'}:
        return dict(kind='good', response=good_news_reply(text, handed))   # the step up itself is the news
    mile = MILESTONE.search(text) or MILESTONE_AFTER.search(text)
    gone = mile['state'] if mile and _absence_state(mile['state']) else None   # "debt free": the debt is what's gone
    if gone:
        kinds = kinds - {'sad', 'fear', 'shame'}         # the worry was about what is now gone
    if how and lexicon.kind(text.replace(gone, ' ') if gone else text) != 'trouble' and not kinds & {'sad', 'anger', 'fear', 'shame', 'tired'} \
            and (re.search(r"(?i)\b(?:i|i'?ve|i'?m|we|we'?ve|my|our)\b", text) or mile
                 or re.match(r"(?i)\s*(?:just|finally|at\s+last|[a-z]+(?:ed|id|ot|ught|ade))\b", text)) \
            and not re.search(r"(?i)\b(?:not|didn'?t|never|failed)\b", text):
        return dict(kind='good', response=good_news_reply(text, how))
    if re.search(r"(?i)\b(?:someone|somebody|some\s+\w+|people|thieves|vandals)\s+(?:has\s+|have\s+|just\s+)?"
                 r"(?:keyed|scratched|smashed|broke\s+into|stole|nicked|nabbed|pinched|vandalised|damaged|dented|slashed|graffitied)\b", text):
        return dict(kind='crime', response=_bulleted("That's horrible, and it's natural to feel angry and a bit shaken.", [
            "Take photos of the damage or where it was, with the time and place, before anything is moved or fixed.",
            "Report it to the police (online for non-emergencies) and get a crime reference number; insurers ask for it.",
            "Ask the car park, shop or station about CCTV straight away; footage is often kept only for days.",
            "Tell your insurer, and check whether claiming affects your no-claims or excess before you decide."]))
    if OFFENCE.search(text) and (kinds & {'anger'} or not kinds) and not re.search(r"(?i)^\s*(?:i|we)\s+\w+ed\b", text):
        return dict(kind='anger', response=_bulleted(
            "That would make anyone cross, especially when it keeps happening or wasn't asked.",
            ["Give yourself time to cool down, then talk face to face rather than by note or message.",
             "Say plainly what happened and how it left you, about this one thing rather than everything they've ever done.",
             "Say what you want from now on (ask first, replace what's used), and agree it as a simple rule.",
             "If it happens again after that, a firmer conversation is fair."]))
    if SLIP.search(text) and (kinds & {'shame'} or not kinds - {'shame'}):
        return dict(kind='slip', response=_bulleted("Oh, that's a cringe, but it's much smaller to everyone else.",
                                                    _points(('event', 'slip'), '')))
    if LEAVING.search(text):
        return dict(kind='leaving', response=_bulleted(
            "That's hard: it's a real loss even when you're happy for them.",
            ["Make the most of the time before they go: plan a proper goodbye, not just a rushed drink.",
             "Agree how you'll keep in touch: a regular video call works better than 'we'll message'.",
             "Put a visit in the diary, even a rough one; it gives you both something to look forward to.",
             "It's normal to feel flat for a while after they've gone."]))
    ahead = AHEAD.search(text)
    if ahead and (kinds & {'fear'} or not kinds and lexicon.kind(text) != 'good' and
                  re.match(r"(?i)\s*(?:i'?m\s+|i\s+am\s+|feeling\s+|so\s+|really\s+|absolutely\s+)*[a-z]+(?:\s+[a-z]+){0,2}\s+(?:about|before)\b", text)):
        x = _you(ahead['np']) if ahead['np'] else _you(ahead['act']).strip()
        return dict(kind='ahead', response=_bulleted('', _points(('event', 'ahead'), x)))
    from .tone import ALONE
    preg = re.search(r"(?i)\b(?:my|our)\s+(?P<who>(?:(?:best|old|oldest|eldest|little|big|younger|older)\s+)?[a-z]+(?:'s\s+(?:wife|partner|girlfriend|husband|daughter|son|sister))?)(?:\s+(?:and\s+(?:her|his)\s+\w+))?\b[^.?!]{0,40}?\b(?:she'?s|she\s+is|is|they'?re|they\s+are|are)\s+"
                     r"(?:pregnant|expecting(?:\s+(?:a\s+baby|twins|their\s+first|her\s+first))?(?![^.?!]*\d))\b", text)
    if preg and _is_person(preg['who'].lower().split("'")[0].split()[-1]) and not re.search(r"\?\s*$", text) and not re.search(r"(?i)\b(?:worried|scared|unplanned|not\s+happy|miscarr)", text):
        who = preg['who'].lower()
        sib = re.match(r"(?:(?:little|big|younger|older)\s+)?(?:sister|brother|sis|bro)$", who)
        child = re.match(r"(?:(?:eldest|oldest)\s+)?(?:daughter|son)$", who)
        extra = (" You're going to be an auntie or uncle!" if sib else " You're going to be a grandparent!" if child else '')
        to = f"to them both" if "'s " in who else f"to your {who}"
        return dict(kind='pregnant:other', response=f"That's wonderful news, congratulations {to}!{extra} How are they feeling, "
                                                   f"and do you know when the baby's due?")
    hosp = re.search(r"(?i)\b(?:my|our)\s+(?P<who>[a-z]+)(?:'s|\s+has|\s+was|\s+is|\s+'s)?\s+(?:been\s+)?(?:taken|rushed|admitted|gone|went|ended\s+up|is|was|'s)\s+"
                     r"(?:in(?:to)?|to)\s+hospital\b(?:\s+(?:with|after|for)\s+(?:a\s+|an\s+|suspected\s+)?(?P<what>[a-z]+))?", text)
    if hosp and _is_person(hosp['who'].lower()) and not re.search(r"\?\s*$", text):
        who = hosp['who'].lower()
        what = (hosp['what'] or '').lower()
        stroke = what == 'stroke'
        return dict(kind='hospital:other', response=_bulleted(
            f"I'm so sorry, that's really frightening. I hope your {who} is in good hands and comfortable.", [
            "Ask the ward who the named nurse or doctor is, and agree one family member to call for updates so the news reaches "
            "everyone without the ward being swamped.",
            "Write questions down before you visit or call, and note the answers; it's a lot to take in at once.",
            "Bring small comforts if they're allowed: glasses, hearing aids, phone and charger, a familiar cardigan.",
            ("After a stroke the first days matter most and recovery often carries on for months; the Stroke Association "
             "(0303 3033 100) helps families too." if stroke else
             "Look after yourself too: eat, sleep when you can, and let others help with the driving and the waiting."),
        ]))
    diag = re.search(r"(?i)\b(?:diagnosed\s+with|found\s+out\s+(?:i|he|she|they)\s+(?:have|has|had)|told\s+(?:i|he|she|they)\s+(?:have|has))\s+"
                     r"(?:an?\s+|early\s+|stage\s+\w+\s+|(?:breast|bowel|lung|prostate|skin|blood)\s+)*(?P<x>[a-z']+)", text)
    if diag and not re.search(r"\?\s*$", text):
        gloss = ' '.join(g[1] for g in _noun_senses(diag['x'].lower())[:2])
        if re.search(r"(?i)\b(?:disease|disorder|malignant|tumou?r|neoplasm|infection|syndrome|deterioration|illness|cancer)\b", gloss) \
                and not re.search(r"(?i)\b(?:acute|contagious|viral|common\s+cold)\b", gloss):   # a passing bug is not life-changing news
            serious = re.search(r"(?i)malignant|tumou?r|neoplasm|chronic|progressive|deterioration|cancer", gloss) or \
                re.search(r"(?i)\b(?:cancer|tumou?r|dementia|motor\s+neurone|parkinson)", diag['x'])
            other = re.search(r"(?i)\b(?:my|our|his|her|their)\s+(?:\w+\s+)?(?P<who>[a-z]+)\s+(?:has|have|had|was|were|'s)\b", text[:diag.start()])
            cancer = re.search(r"(?i)malignant|cancer|neoplasm", gloss + ' ' + diag['x'])
            line = " Macmillan's support line (0808 808 00 00) is there for family and friends too, not just patients." if cancer else ''
            if other:
                who = other['who'].lower()
                return dict(kind='diagnosis:other', response=_bulleted(
                    f"I'm so sorry. That's {'frightening' if serious else 'hard'} news to hear about your {who}, and it's a lot to take in.", [
                    "You don't need the perfect words: 'I'm here, and I'm not going anywhere' means a lot. Let them lead on how much they want to talk about it.",
                    "Offer specific help rather than 'let me know': a lift to an appointment, a meal dropped round, sitting with them at a hospital visit.",
                    "Keep treating them as them: normal chat, jokes and plans still matter.",
                    "Look after yourself as well; it's hard on the people close by too." + line]))
            return dict(kind='diagnosis:self', response=_bulleted(
                "I'm really sorry. That's a lot to take in, and whatever you're feeling right now (shock, numb, scared, even relieved to know) is normal.", [
                "Write your questions down before the next appointment, and take someone with you to listen and take notes.",
                "Ask who your named contact is (often a specialist nurse) so you have someone to call between appointments.",
                "Tell people at your own pace; you don't owe anyone the details." + line,
                "Go easy on searching online: your own team knows your case far better than general figures do."]))
    if re.search(r"(?i)\bcharged\s+(?:me|us|my\s+\w+)?\s*(?:£\d+\s+)?for\b[^.?!]*\bbut\b[^.?!]*\b(?:still|never|wasn'?t|weren'?t|didn'?t|hasn'?t|haven'?t|isn'?t|not)\b", text) \
            and not re.search(r"\?\s*$", text):
        return dict(kind='charged-not-done', response=_bulleted(
            "That's not on: you've paid for work that wasn't done.", [
            "Keep the evidence: the invoice, a photo of the part still fitted, and any messages or quotes.",
            "Go back to them in writing first: say what you were charged for, that it wasn't done, and ask for the work to be done "
            "properly or a refund within a set time (say 14 days). Under the Consumer Rights Act a service must be done with "
            "reasonable care and as agreed.",
            "If you paid by card, ask your bank about a chargeback (or a Section 75 claim on a credit card for £100 to £30,000).",
            "If they won't put it right, Citizens Advice can help, and many garages belong to a code of practice (such as the Motor "
            "Ombudsman) you can complain to; small claims court is the last step."]))
    if ALONE.search(text) and not re.search(r"\?\s*$", text):
        moved = re.search(r"(?i)\b(?:moved|relocated|new\s+(?:city|town|area|country|job|school|uni))\b", text)
        return dict(kind='lonely', response=_bulleted(
            ("That's really hard. Being somewhere new where you don't know anyone yet is lonely, and it's very common; "
             "it usually takes a few months to build a circle, so it isn't a sign anything's wrong with you." if moved else
             "That sounds really lonely, and I'm glad you said it. It's more common than people admit, and it can change."), [
            "Pick one or two things that meet every week (a club, class, run group, choir, volunteering): seeing the same faces "
            "again is what turns strangers into friends.",
            "Say yes to small invitations, and make a few yourself: a coffee after work or a walk is enough.",
            "Apps like Meetup, or local Facebook groups, list regular events for people new to an area." if moved else
            "Get back in touch with one person you've drifted from; a short message is enough to start.",
            "Keep in touch with people back home by call or video meanwhile; it helps while the new circle grows." if moved else
            "If the loneliness is weighing on your mood or sleep, talking to your GP is worth it too.",
        ]))
    if re.search(r"(?i)\b(?:i|i'?ve|we|my\s+\w+|he|she|they)\b[^.?!]{0,30}\b(?:made\s+redundant|laid\s+off|let\s+go|sacked|fired|lost\s+(?:my|his|her|their)\s+job)\b", text) \
            and not re.search(r"(?i)\?\s*$", text):
        return dict(kind='jobloss', response=_bulleted("I'm really sorry, that's a horrible shock, and it's fine to feel knocked sideways by it.", [
            "Don't sign anything today: ask for the terms in writing (redundancy pay, notice, holiday owed, pension, reference).",
            "Check you've been treated fairly: in the UK, with 2+ years' service you're usually due statutory redundancy pay, and "
            "Acas gives free advice on whether the process was fair.",
            "Sort money next: a rough budget for the next three months, and check what you can claim (Universal Credit, "
            "New Style JSA) as soon as your job ends.",
            "Then, when you're ready, update your CV and tell people you're looking; most jobs come through someone you know. "
            "Be kind to yourself in the meantime."]))
    own_feel = re.search(r"(?i)\b(?:i'?m|i\s+am|i\s+feel|i'?ve\s+been|feeling)\s+(?:so\s+|really\s+|very\s+|totally\s+|a\s+bit\s+)?([a-z]+)", text)
    if own_feel and not feeling_of(own_feel[1].lower()):
        nxt = re.match(r"\s*-?\s*(out|down|up)\b", text[own_feel.end():], re.I)
        if nxt and feeling_of(f"{own_feel[1].lower()}-{nxt[1].lower()}"):
            own_feel = re.search(r"(?i)\b(?:i'?m|i\s+am|i\s+feel|i'?ve\s+been|feeling)\s+(?:so\s+|really\s+|very\s+|totally\s+|a\s+bit\s+)?([a-z]+-?\s*(?:out|down|up))", text)
            own_feel = own_feel if own_feel else None
    load = re.search(r"(?i)\b\d+[\s-]?hour\s+(?:weeks?|days?|shifts?)\b|\bfor\s+(?:weeks|months|years|ages)\b|"
                     r"\b(?:\d+|two|three|four|five|six|several|loads\s+of|so\s+many|too\s+many)\s+[a-z]+s\b|\b(?:so|too)\s+much\s+(?:on|to\s+do|work)\b|"
                     r"\bcan'?t\s+(?:sleep|switch\s+off|cope|keep\s+up|focus|concentrate)\b|\bnot\s+sleeping\b|\boverwhelm", text)
    if own_feel and feeling_of(re.sub(r"\s+", '-', own_feel[1].lower())) in ('fear', 'tired') and load and not ahead:
        sleep = re.search(r"(?i)\bsleep", text)
        return dict(kind='pressure', response=_bulleted("That's a lot at once, and it makes sense you're feeling it.", [
            "Write everything down, then pick the one deadline that's soonest or matters most and do the next small step on it; "
            "a list gets it out of your head.",
            "Ask early if anything can move or be shared: a short, honest message ('I can do A by Thursday, can B wait till "
            "Monday?') usually goes down better than a late miss.",
            ("Protect sleep: stop work an hour before bed, jot tomorrow's first task down so you don't lie there rehearsing it, "
             "and if you can't sleep after 20 minutes, get up and do something dull until you're drowsy." if sleep else
             "Take short breaks away from the screen; a ten-minute walk resets more than another coffee."),
            "If it's like this most weeks, or you feel it in your body (chest, stomach, headaches), talk to your GP or someone "
            "you trust; it's common and there's help."]))
    if re.search(r"(?i)\b(?:didn'?t|did\s+not|failed\s+to)\s+(?:get|pass|make|win)\b|\b(?:got\s+)?(?:rejected|turned\s+down|knocked\s+back)\b|"
                 r"\bfailed\s+(?:my|the|our)\b", text) and not re.search(r"(?i)\?\s*$", text):
        return dict(kind='setback', response=_bulleted("I'm sorry, that's really disappointing, especially when you got close.", [
            "Let yourself be fed up for a day or two; it shows how much it mattered.",
            "If there was an assessment or interview, ask for feedback: it's usually given, and it turns this into practice.",
            "Getting this far means you were nearly there; the next try starts from a stronger place.",
            "Do one small, nice thing for yourself today."]))
    if 'anger' in kinds and 'guilt' not in kinds and not OFFENCE.search(text) \
            and (lexicon.troubled(text) or re.search(r"(?i)\ball\s+the\b|\balways\b|\bevery\b", text)) \
            and re.search(r"(?i)\b(?:he|she|they|my\s+\w+|our\s+\w+|the\s+\w+s)\b|\b(?:feel|feeling|felt|i'?m|getting)\b", text):
        return dict(kind='anger:pattern', response=_bulleted("That's a fair thing to feel, and worth sorting before it builds up.", [
            "Pick a calm moment, not the middle of a row, and talk about the pattern rather than one incident.",
            "Be specific: what you do, what you'd like them to do, and how you'd both know it's fair.",
            "Write it down together if it helps (a simple list or rota), and agree to look at it again in a few weeks.",
            "Say what you appreciate as well; it makes the ask easier to hear."]))
    if re.search(r"(?i)\b(?:keeps?\s+)?borrow(?:s|ing|ed)?\b[^.?!]*\b(?:never|doesn'?t|don'?t|won'?t|hasn'?t)\s+(?:\w+\s+)?(?:pay|paid|give)|"
                 r"\b(?:owes?|owed)\s+(?:me|us)\b", text):
        return dict(kind='person:owes', response=_bulleted("That's awkward, and it's fair to want it sorted.", [
            "Ask plainly, once, with the amount: 'Can you pay me back the £50 by Friday?'; vague hints are easy to ignore.",
            "Suggest a way that's easy for them: smaller amounts on payday, or a bank transfer now.",
            "From now on, it's fine to say no, or to lend only what you could afford never to see again.",
            "If it's a lot of money and keeps happening, decide how much the friendship can carry, and say so kindly."]))
    if 'guilt' in kinds:
        return dict(kind='guilt', response=_bulleted("Everyone snaps sometimes; feeling bad about it means you care.", [
            "What matters is the repair: say sorry simply, and say what you'll do differently, without blaming them.",
            "With children, that apology teaches them how to put things right after a row.",
            "Then let it go: one bad moment doesn't undo all the good ones.",
            "If it keeps happening, look at what's behind it: tiredness, too much on, or not enough help."]))
    if 'envy' in kinds:
        return dict(kind='envy', response=_bulleted("That's a very normal feeling, and noticing it honestly is the hard part.", [
            "Envy usually points at something you want for yourself; ask what that is.",
            "Comparing your inside with someone's outside is never fair: you see their best bits.",
            "Let it be a nudge towards a step of your own, however small, rather than a reason to feel bad.",
            "You can be pleased for them and wish it were you, both at once."]))
    if 'lonely' in kinds:
        return dict(kind='lonely', response=_bulleted("That's hard, and really common after a move; it does get better.", [
            "Do something regular with the same people: a class, club, team, choir or volunteering; repeat contact is "
            "what turns faces into friends.",
            "Say yes to invites, even small ones, and suggest the next thing yourself.",
            "Keep in touch with people back home, but don't let it replace building something where you are.",
            "Give it months, not weeks."]))
    if 'tired' in kinds and re.search(r"(?i)\b(?:baby|newborn|little\s+one|twins)\b", text) and re.search(
            r"(?i)\b(?:night|nights|every\s+(?:\w+\s+)?hours?|feeds?|feeding|waking|wakes|up\s+(?:all|every|at))\b", text):
        # broken nights with a baby: not a day to get through, a stretch of weeks to share and survive
        return dict(kind='tired:baby', response=_bulleted(
            "That level of tiredness is brutal, and it's one of the hardest parts of the early months; it isn't a sign "
            "you're doing anything wrong.", [
            "Sleep when the baby sleeps at least once a day, even if the house is a mess; rest beats chores.",
            "If there's a partner or family member, split the night: one does the late feed or the early shift so the "
            "other gets one long block (expressed milk or formula makes this possible).",
            "Say yes to help with meals, washing or an hour's walk with the pram while you nap.",
            "Frequent waking is normal in the first months; if feeding seems hard, the baby isn't gaining weight, or "
            "you feel low or can't cope, talk to your health visitor or GP.",
            "Never fall asleep with the baby on a sofa or armchair; if you're nodding off while feeding, move to a safe spot."]))
    if 'tired' in kinds and CARE.search(text):
        return dict(kind='tired', response=_bulleted(
            "That's a tough combination; aim to get through the day, not to make it a great one.",
            ["Rest whenever they do, even 20 minutes with your eyes shut helps.",
             "Plan easy things: a film, the park, simple meals; screens are fine today.",
             "Ask someone to take an hour or two, or swap a favour with another parent.",
             "Don't drive if you're nodding off; walk or stay local."]))
    if 'hungry' in kinds:
        foods = _foods(text)
        base = STAPLE.search(text) or re.search(r"(?i)\b(eggs)\b", text)
        others = [f for f in foods if not base or f.lower() != base[1].lower()]
        if base and others:
            other = others[0]
            if base[1].lower() == 'eggs':
                how = (f"Beat the eggs with a pinch of salt and make an omelette or a scramble with the {other} chopped "
                       f"in; toast or bread on the side if you have it.")
                return dict(kind='hungry', response=f"That's a meal: {how}")
            dairy = any(_reaches(sense, ('dairy product', 'cheese')) for sense in _noun_senses(other.lower().rstrip('s'))[:2])
            if dairy:
                how = (f"Cook the {base[1]}, then stir or grate the {other} through it while it's hot (or bake it on "
                       f"top until it bubbles); a pinch of pepper and anything green you have makes it a proper meal.")
            elif re.match(r"(?i)(?:beans?|baked\s+beans)$", other) and re.match(r"(?i)(?:bread|toast)$", base[1]):
                how = f"Heat the {other} and pile them on toast; a bit of cheese or a fried egg on top if you have one."
            elif re.match(r"(?i)eggs?$", other):
                how = f"Scramble or fry the {other} and have them with the {base[1]}; with bread, eggy bread is another quick one."
            else:
                how = (f"Fry an onion or some garlic if you have any, stir in a spoon of whatever spice you've got (curry "
                       f"powder, cumin, paprika or chilli), add the {other} with a splash of water and simmer 5 minutes, "
                       f"then serve it with the {base[1]}.")
            return dict(kind='hungry', response=f"That's a meal: {how} A squeeze of lemon, some cheese or a fried egg on top "
                                                f"makes it go further.")
    if 'tired' in kinds and not CARE.search(text) and not re.search(r"(?i)\b(?:sick|tired|fed up) of\b", text):
        return dict(kind='tired:load', response=_bulleted(
            "That sounds like a lot to carry; no wonder you're worn out.",
            ["Do the minimum that has to be done for the next few days, and let the rest wait.",
             "Ask for or accept help with one specific thing: a meal, a lift, someone else taking a turn.",
             "Protect your sleep and eat properly, even simply; both go first when you're stretched.",
             "If it's been like this for weeks, talk to someone (your manager, family, or your GP) about what could change."]))
    if MONEY.search(text) and not BILL.search(text) and (lexicon.troubled(text) or re.search(r"(?i)\b(?:skint|broke|overdrawn|till\s+payday|until\s+payday)\b", text)) \
            and not re.search(r"(?i)\b(?:borrow\w*|lend\w*|owes?|pays?\s+(?:me|us)\s+back|tak(?:es|ing)\s+(?:my\s+)?(?:money|payments?))\b", text):
        return dict(kind='money:short', response=_bulleted(
            "That's a really common squeeze, and it can be broken.", [
                "Look at the last two months of your statement and mark what's fixed, what's essential, and what's extra; "
                "the extras are where the gap is.",
                "Move bills to just after payday where you can, and put a set amount aside for the month's essentials first.",
                "Ask your bank about the overdraft charges, and whether a cheaper arrangement or a buffer is possible.",
                "Free debt and budgeting advice services can help you plan it, at no cost."]))
    if MONEY.search(text) and BILL.search(text):
        return dict(kind='money', response=_bulleted(
            "That's stressful, but a bill you can't pay in one go can usually be spread if you ask before it's due.",
            ["Contact whoever the bill is from now and ask to pay in instalments; councils, insurers and energy firms "
             "all have arrangements for this.",
             "List what's essential until payday (housing, food, energy, travel to work) and pause anything that can wait.",
             "Check you're getting any discounts or support you're entitled to.",
             "Free debt advice charities can help you plan it, at no cost."]))
    return None


def problems_span(text, key):
    m = dict(PROBLEMS)[key].search(text)
    return m.start() if m else 0


def _consumer(text):
    """A purchase or a paid job gone wrong: what the law gives the buyer, and the next step."""
    late = re.search(r"(?i)\b(?:returned|sent\s+back|posted\s+back|cancelled|took\s+back)\b[^.?!]{0,60}?\b(?P<n>\d+|a|two|three|four|five|six)\s+(?P<u>days?|weeks?|months?)\s+ago\b"
                     r"[^.?!]{0,60}?\b(?:still|haven'?t|hasn'?t|no\s+sign|not\s+(?:had|got|received)|never\s+(?:got|had|received))\b[^.?!]{0,30}\brefund", text)
    if late and not re.search(r"\?\s*$", text):
        return dict(kind='refund-late', response=_bulleted("That's too long; you're entitled to that money.", [
            "For an online order you cancelled, the seller must refund within 14 days of getting the item back (or of your "
            "proof of posting); for a faulty item, the refund should come within 14 days of them agreeing it.",
            "Send a written chase today with your order number, the date you returned it and your proof of postage, and "
            "give a deadline (say 7 days) before you take it further.",
            "If it was paid by card, ask your bank for a chargeback (or a Section 75 claim on a credit card over £100).",
            "Citizens Advice can help if they still don't pay; small claims court is the last step."]))
    faulty = re.search(r"(?i)\b(?:stopped\s+working|broke|broken|packed\s+(?:up|in)|died|gave\s+up|is\s+faulty|went\s+faulty|won'?t\s+(?:turn|switch)\s+on|doesn'?t\s+work)\b"
                       r"[^.?!]{0,30}?\b(?:after|within|in)\s+(?:only\s+|just\s+)?(?P<n>\d+|a|one|two|three|four|five|six)\s+(?P<u>days?|weeks?|months?)\b", text)
    passed = re.search(r"(?i)\b(?:contact|go\s+to|deal\s+with|speak\s+to|send\s+it\s+to)\s+the\s+(?:manufacturer|maker|brand)\b|\bnot\s+(?:their|our)\s+problem\b", text)
    if faulty and not re.search(r"\?\s*$", text):
        words = {'a': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6}
        n = int(words.get(faulty['n'].lower(), faulty['n']) if not faulty['n'].isdigit() else faulty['n'])
        days = n * {'day': 1, 'week': 7, 'month': 30}[faulty['u'].lower().rstrip('s')]
        when = ("That's inside the first 30 days, so you can reject it and ask the shop for a full refund."
                if days <= 30 else
                "Within the first 6 months it's assumed to have been faulty when sold, so the shop must repair or replace it, "
                "and refund you if that fails." if days <= 183 else
                "After 6 months you may need to show the fault was there from the start, but the shop is still responsible "
                "for goods that don't last a reasonable time.")
        return dict(kind='faulty-item', response=_bulleted(
            ("That's frustrating, and the shop is wrong to pass you on: under" if passed else "That's frustrating. Under") +
            " the Consumer Rights Act your contract is with the shop, not the manufacturer.", [
            when,
            "Take it back (or write to them) with the receipt or bank statement, say it's faulty, and ask for "
            + ("a refund." if days <= 30 else "a repair or replacement."),
            "A manufacturer's guarantee is extra; it doesn't replace your rights against the shop.",
            "If they refuse, put it in writing, and Citizens Advice can help; a card payment can also be disputed with your bank."]))
    delay = re.search(r"(?i)\b(?:took|paid|gave|had|taken|got)\s+(?:a\s+|the\s+|my\s+|our\s+)?(?:[£$€]\s?\d[\d,]*\s+)?deposit\b[^.?!]{0,60}?"
                      r"\b(?:keeps?\s+(?:putting\s+(?:it\s+)?off|delaying|postponing|rescheduling|moving|cancelling|changing)|still\s+(?:hasn'?t|not)\s+(?:started|begun|come)|"
                      r"(?:keeps|kept)\s+making\s+excuses|no\s+start\s+date|won'?t\s+(?:give|commit\s+to)\s+a\s+(?:start\s+)?date)", text)
    if delay and not re.search(r"\?\s*$", text):
        return dict(kind='deposit-delay', response=_bulleted(
            "That's worrying when they're holding your money; it's time to pin them down in writing.", [
            "Message or email them asking for a firm start date within the next 14 days, and say that if they can't commit "
            "you'll cancel and want the deposit back.",
            "Keep everything in writing and save the texts, quote and receipt for the deposit.",
            "If they miss that date, cancel in writing and ask for the deposit back within 7 days; a long, unexplained delay "
            "means they haven't done the job with reasonable care and in reasonable time (Consumer Rights Act).",
            "If you paid by card, ask your bank about a chargeback (or Section 75 on a credit card over £100); otherwise "
            "a letter before action and then the small claims court.",
            "Check reviews or ask if other customers have had the same; if it looks like they've taken deposits and "
            "vanished before, report it to Trading Standards via Citizens Advice."]))
    wrong = re.search(r"(?i)\b(?:(?:was|were|got|been)\s+sent|(?:they|it|the\s+\w+)\s+sent\s+(?:me|us)|delivered|arrived(?:\s+as)?|received|came)\s+"
                      r"(?:the\s+|a\s+)?wrong\s+(?:size|colour|color|item|one|thing|model|order|product|shoes|\w+)\b|"
                      r"\b(?:arrived|came|was|is)\s+(?:damaged|broken|faulty|smashed|cracked|not\s+working)\b", text)
    if wrong and not re.search(r"\?\s*$", text):
        charge = re.search(r"(?i)\bpay\s+(?:to\s+)?(?:send|post|return)|\breturn\s+(?:postage|cost|fee|shipping)|\bwon'?t\s+(?:refund|replace|take)", text)
        return dict(kind='wrong-item', response=_bulleted(
            "That's annoying" + (", and you shouldn't be the one paying for their mistake." if charge else "."), [
            "If they sent the wrong item (or it arrived damaged or faulty), it isn't what you ordered: under the Consumer Rights Act "
            "the seller has to put it right, and they should cover the cost of returning it.",
            "Reply in writing with your order number and a photo of what arrived, and ask for a prepaid returns label and either the "
            "right item or a full refund (including your original delivery charge).",
            "Online orders also give you 14 days to cancel for any reason, but then you may pay the return postage; this isn't that.",
            "If they won't budge, a card payment can be disputed with your bank (chargeback), and Citizens Advice can help."]))
    return None


def compose(text):
    """dict(response, kind) for an everyday message read from its shape, the class of the thing it is about and the
    problem said of it; None when those aren't all read."""
    from . import lexicon
    if not text or len(text) > 400:
        return None
    got = _consumer(text)
    if got:
        return got
    from . import spelling
    try:
        # a doer's slot first ("the electrican said ..." -> electrician, not "electrical"), then the shared corrector
        text = spelling.correct(_fix_person_word(text.replace('’', "'")))[0]
    except Exception:
        text = text.replace('’', "'")
    text = _fix_spelling(text)
    low = text.lower()
    frame = frame_of(text)
    probs = problems_of(text)
    found = things(text)
    feels = feelings_of(text)
    want = [_CONTEXT_CLASS[k] for k in list(probs) + [frame] if k in _CONTEXT_CLASS]
    if want:
        # read each word the way the problem or question needs, when it can be read that way
        found = [(w, want[0], wt, pos) if c != want[0] and want[0] in readings(w) else (w, c, wt, pos)
                 for w, c, wt, pos in found]
        if not any(c == want[0] for _, c, _, _ in found):
            for m in re.finditer(r"[A-Za-z][a-z]{2,}", text):
                if m[0].lower() not in _STOP and want[0] in readings(m[0].lower()):
                    found.insert(0, (m[0], want[0], 0.5, m.start()))   # "moles are wrecking the lawn": a rarer reading
                    break
    classes_found = [c for _, c, _, _ in found]

    def first(*cs):
        return next((w for w, c, _, _ in found if c in cs), None)

    def lead_for(c, p):
        return {'unwell': "That's worrying.", 'smell': '', 'wobble': '', 'rust': ''}.get(p, '')

    bought = re.search(r"(?i)\b(?:bought|ordered|purchased|receipt|refund|return(?:ed|ing)?|warranty|guarantee|"
                       r"brand\s+new|faulty)\b", text)
    # someone else's doing ("my friend forgot my birthday", "the plumber never turned up"): not the speaker's slip
    other = re.search(r"(?i)\b(?:my|our|the|his|her|their)\s+(?:[a-z]+\s+)?(?P<who>[a-z]+)\s+(?:\w+\s+)?(?:forgot|missed|ignored|cancelled|"
                      r"didn'?t\s+(?:even\s+)?(?:come|turn\s+up|show|remember|call|ring|text)|never\s+(?:came|turned\s+up|showed)|"
                      r"let\s+(?:me|us)\s+down|stood\s+(?:me|us)\s+up)\b", text)
    if other and _is_person(other['who']) and ((class_of(other['who']) or ('',))[0] != 'carer' or _is_kin(other['who'])):
        who = other['who'].lower()
        return dict(kind='person:letdown', response=_bulleted(f"That's disappointing, and it's fair to feel hurt, especially "
                                                              f"when it's not the first time.", [
            f"Forgetting is usually about how busy or disorganised someone is, not how much they care, but it still stings.",
            f"Tell your {who} lightly and honestly rather than going quiet: 'I was a bit gutted you forgot; it mattered to me.'",
            "Give them the chance to make it up; most people are mortified and glad to be told.",
            "If it keeps happening and the friendship feels one-sided, it's fair to put more of your energy into people "
            "who show up for you."]))
    # mould on something that isn't mainly food (grout, silicone, a window frame, a ceiling): cleaning and damp, never
    # "throw it away"; food counts only when it is the word's main sense ("grout" is porridge only in a later sense)
    if 'mould' in probs and not any(classes(w).get('food', 0) >= 0.5 for w, *_ in found):
        spot = next((w for w, c, _, _ in found if c not in ('food', 'animal', 'person', 'feeling')
                     or (c == 'food' and classes(w).get('food', 0) < 0.5)), None)
        if spot is None:
            # "mould on the silicone": the noun it grows on, when the dictionary knows it and it isn't food
            on = re.search(r"(?i)\b(?:on|in|round|around|behind|under|along)\s+(?:the|my|our|a|some)\s+(?:[a-z]+\s+)?([a-z]{3,})\b", text)
            if on and _noun_senses(on[1].lower()) and classes(on[1].lower()).get('food', 0) < 0.5:
                spot = on[1]
        if spot or re.search(r"(?i)\b(?:wall|walls|ceiling|window|bathroom|bedroom|kitchen|room|house|flat|corner)\b", text):
            return dict(kind='surface:mould', response=_bulleted("That's really common, and small patches are easy to sort.", [
                "Spray it with a mould and mildew remover (or a weak bleach solution on hard surfaces), gloves on and a "
                "window open; leave it as long as the label says, then scrub with an old toothbrush and rinse.",
                "Dry the area well afterwards: mould comes back wherever it stays damp.",
                "Cut the moisture: fan or window open during and after showers and cooking, wipe condensation off in the "
                "morning, and leave a gap behind furniture on outside walls.",
                "If it has soaked into silicone or grout and won't shift, cut out and replace the sealant or regrout; a "
                "patch bigger than about a metre square, or one that keeps coming back, points to damp or a leak (tell "
                "your landlord if you rent)."]))
    # a problem said of a thing, asked about or told: the class decides what helps
    for p in probs:
        for c in [c for c in dict.fromkeys(classes_found)] + [None]:
            key = (c, p)
            if c is None:
                continue
            if c == 'device' and ('heater', p) in ADVICE and _heats(first(c)):
                word = first(c)                       # "boiler": a vessel where water is heated, not a plug-in gadget
                found = [(w, 'heater' if w == word else cl, sc, pos) for w, cl, sc, pos in found]
                key, c = ('heater', p), 'heater'
            if key not in ADVICE and ('post', p) in ADVICE and _sent_thing(first(c)):
                word = first(c)                       # "letters": a written thing addressed and sent is post
                found = [(w, 'post' if w == word else cl, sc, pos) for w, cl, sc, pos in found]
                key, c = ('post', p), 'post'
            if key in ADVICE and not (p == 'pest' and c != 'animal') and not (p in ('broken', 'noise', 'leak') and bought) \
                    and not (frame == 'worry' and c == 'animal'):
                if frame == 'safe' and c == 'food' and p not in ('mould', 'film'):
                    continue
                x = first(c)
                if p == 'pest':
                    x = _plural(x).lower()
                    after = text[text.lower().find(x.lower()[:4]):]
                    if any(cl == 'plant' or 'plant' in readings(w) for w, cl, _, pos in found if w.lower() != first(c).lower()) \
                            or re.search(r"(?i)\b(?:dig(?:ging|s)?\s+up|garden|allotment|veg|plants?|seedlings?|bulbs?|beds?|lawn|grass|flowers?|crops?|borders?)\b", after):
                        key = ('animal', 'plants')
                    elif re.search(r"(?i)\b(?:kitchen|house|home|loft|attic|indoors|inside|cupboards?|bedroom|walls?|flat)\b", after):
                        key = ('animal', 'indoors')
                lead = lead_for(c, p)
                if key == ('food', 'mould') and _hard_food(x.lower()):
                    key = ('food', 'mould-hard')      # "hard smooth-textured cheese": the one kind you can cut it off
                return dict(kind=f'{c}:{p}', response=_bulleted(lead, _points(key, x.lower())))
    if frame == 'safe' and 'medicine' in classes_found:
        return dict(kind='medicine:safe', response=_bulleted('', _points(('medicine', 'safe'), first('medicine'))))
    if frame == 'keep':
        x = first('food')
        if x:
            return dict(kind='food:keep', response=_bulleted('', _points(('food', 'keep'), x.lower())))
    if frame == 'rude':
        neg = re.search(r"(?i)\b(?:not|n't|never|without)\s+(?:\w+\s+)?(?:reply|replying|rsvp|respond|answer|thank|thanking|say|saying|tell|telling|go|going|turn)", text)
        if neg:
            return dict(kind='rude:silent', response="On its own it isn't a big deal, but leaving people wondering can come "
                                                      "across badly. A short, warm word fixes it: a quick message to thank "
                                                      "them or let them know, and most people will think nothing more of it.")
        return dict(kind='rude:ask', response="No, it isn't rude if you ask politely and keep it light. Most people are "
                                              "happy to go along with a reasonable request, and a clear, friendly ask is "
                                              "easier for them than hints. Say it simply, give a short reason if there is "
                                              "one, and make it easy for them (offer an alternative, or say there's no rush).")
    if frame == 'start':
        x = (found[0][0].lower() if found else 'it')
        return dict(kind='start', response=_bulleted("Start small and finish one bit before you look at the rest:", [
            f"Pick one small, clear section of the {x} and give it a short session (an hour, not a whole weekend)."
            if x != 'it' else "Pick one small, clear section and give it a short session (an hour, not a whole weekend).",
            "Deal with the easy wins first (the obvious rubbish, the quick jobs); seeing progress keeps you going.",
            "Make a rough list of the rest, in order, and book in the next session now.",
            "Don't buy anything or plan the perfect result until the first section is done."]))
    if frame == 'safe':
        x = first('food')
        if x:
            return dict(kind='food:safe', response=_bulleted('', _points(('food', 'safe'), x.lower())))
        g = first('garment')
        if g and re.search(r"(?i)\bdry(?:ing)?\b", text):
            return dict(kind='garment:safe', response=_bulleted('', _points(('garment', 'safe'), g.lower())))
    if frame in ('bring', 'tips'):
        x = first('boat')
        if x:
            return dict(kind='boat:bring', response=_bulleted("For a first time out, the kit matters less than the "
                                                               "safety habits:", _points(('boat', 'bring'), x.lower())))
        if frame == 'bring' and re.search(r"(?i)\b(?:weekend|trip|holiday|camping|camp|stay|away|festival|break|getaway|hike|walk)\b", text):
            return dict(kind='trip:bring', response=_bulleted('', _points(('trip', 'bring'), '')))
    # a name the dictionary doesn't know, with a problem that says what it is: a firm that charged, lost a parcel,
    # kept a deposit or moved a journey; a person who keeps cancelling
    from . import lexicon
    named = lexicon.names(text)
    if named and not any(c in ('company', 'carer') for c in classes_found) and named[0][1] in (None, 'person') and 'late' in probs:
        return dict(kind='person:late', response=_bulleted("That gets wearing, especially when it's every time.", [
            "Tell them plainly how it affects you, once, without a lecture: 'I end up waiting about and it throws my day.'",
            "Plan around it: meet somewhere you don't mind waiting, or give a start time a bit earlier than you need.",
            "Agree that a quick message when they're running late is the minimum.",
            "If it still happens, it's fair to go ahead without them."]))
    if named and not any(c in ('company', 'carer') for c in classes_found):
        name, role = named[0]
        firm = [{'taking': 'charged'}.get(p, p) for p in probs if p in ('charged', 'taking', 'delivery', 'deposit', 'moved')]
        if firm and role != 'person':
            return dict(kind=f'company:{firm[0]}', response=_bulleted(f"I don't know {name} itself, so I've taken it to "
                                                                       f"be a company from what you said.",
                                                                       _points(('company', firm[0]), name)))
        if 'ignored' in probs and role in (None, 'person'):
            return dict(kind='person:ignored', response=_bulleted("That hurts, especially when you can see they're around.", [
                f"It's often not about you: some people are bad at replying, overwhelmed, or only manage quick, easy contact.",
                f"Ask {name} once, kindly and directly: 'I've noticed we don't really talk any more; is everything ok?'",
                "Then match the effort you get back; put more of your time into people who meet you halfway.",
                "If it matters to you, suggest one specific, easy plan rather than an open 'we should meet up'."]))
        if 'cancels' in probs and role in (None, 'person'):
            return dict(kind='person:cancels', response=_bulleted("That's disheartening, especially when it keeps happening.",
                                                                  _points(('person', 'cancels'), name)))
    if frame in ('stop', None) and 'wind' in probs:
        x = first('shelter')
        if x:
            return dict(kind='shelter:wind', response=_bulleted('', _points(('shelter', 'wind'), x.lower())))
    if frame == 'getting':
        x = first('animal')
        if x:
            return dict(kind='animal:getting', response=_bulleted('', _points(('animal', 'getting'), x.lower())))
    if frame in ('check', 'find'):
        x = first('carer')
        if x:
            return dict(kind='carer:check', response=_bulleted('', _points(('carer', 'check'), x.lower())))
        x = first('device', 'vehicle', 'furniture', 'garment', 'tool', 'boat')
        if x:
            return dict(kind='buy:check', response=_bulleted('', [
                f"Be clear what you need a {x.lower()} to do, and set a budget before you look.",
                "Read independent reviews and owners' complaints, not just the star rating.",
                "Check it fits and works with what you have (size, power, connections, how it mounts).",
                "Check the warranty and the returns policy, and keep the receipt."]))
    if frame == 'tell':
        x = first('carer')
        if x:
            return dict(kind='carer:tell', response=_bulleted('', _points(('carer', 'tell'), x.lower())))
    if frame == 'necessary':
        x = first('device')
        if x and re.search(r"(?i)\bservic", text):
            return dict(kind='device:necessary', response=_bulleted('', _points(('device', 'necessary'), x.lower())))
    if frame == 'worry' and 'pain' in probs and 'body' in classes_found:
        return dict(kind='body:worry', response=_bulleted('', _points(('body', 'worry'), first('body'))))
    if frame == 'worry' and first('animal') and 'body' not in classes_found:
        pet = first('animal')
        return dict(kind='animal:change', response=_bulleted("Changes like that are worth a vet's look; animals hide illness "
                                                             "well, so a change is often the only sign:", [
            f"Book your {pet.lower()} in with the vet in the next few days, and note when it started and anything else "
            "different (eating, drinking, weight, energy, toilet).",
            "Go the same day if it's off food, very quiet, in pain, being sick, or struggling to breathe or pee.",
            "Meanwhile keep things calm, and make sure there's fresh water."]))
    if frame == 'worry' and 'body' in classes_found:
        x = first('body').lower()
        pet = first('animal')
        if pet:
            return dict(kind='animal:change', response=_bulleted("Many lumps and changes in pets turn out to be harmless, "
                                                                 "but only a vet can tell which:", [
                f"Book a vet check for your {pet.lower()} in the next week or so; they may test a few cells with a needle, "
                "which is quick.",
                "Go sooner if it's growing fast, hot, sore, bleeding, or your pet is off food or unwell.",
                "Meanwhile note its size (a photo with a coin beside it) so you can tell if it changes."]))
        return dict(kind='body:change', response=_bulleted("Most changes like this turn out to be harmless, but it's worth "
                                                           "knowing what to watch for:", [
            f"Keep an eye on the {x} for a couple of weeks: a photo now makes it easy to compare.",
            "See a GP if it keeps changing (size, shape, colour), bleeds, itches, hurts, or hasn't settled in two or three weeks.",
            "Get seen sooner if it came on suddenly with other symptoms, or you just feel something isn't right.",
            "Pharmacists can look at many small things the same day and tell you whether a GP visit is needed."]))
    if frame == 'normal' and re.search(r"(?i)\b(?:that|if)\s+i\b|\bto\s+(?:still\s+)?\w+", text):
        return dict(kind='normal', response="It's not weird at all; lots of people do exactly that, and more admit to "
                                            "it than you'd think. Habits like this are usually a way of settling or "
                                            "comforting yourself, and they're only worth changing if they get in the "
                                            "way of something you need to do, or start to bother you.")
    fit = first('fitting')
    if fit:
        for p in probs:
            q = {'wobble': 'noise', 'noise': 'noise', 'wind': 'noise', 'stick': 'stick'}.get(p)
            if q:
                return dict(kind=f'fitting:{q}', response=_bulleted('', _points(('fitting', q), fit.lower())))
    if 'left' in probs:
        where = re.search(r"(?i)\b(?:on|in|at)\s+(?:the|a)\s+(\w+)\b", text[problems_span(text, 'left'):])
        return dict(kind='lost:left', response=_bulleted("That's horrible, but things left like that often turn up.", [
            f"Contact the {where[1].lower() if where else 'place'}'s operator or lost property as soon as you can, with "
            "when and where, and a description; many have an online form.",
            "For a phone, use its find-my-device service, and ring it; for cards, freeze or cancel them in your banking app.",
            "Retrace the journey if you can, and ask staff at both ends.",
            "If it held keys with your address, or ID, think about changing the locks or reporting it."]))
    for p in ('leak', 'noise', 'broken'):
        if p in probs and not bought:                 # a fault in something just bought is a matter for the seller
            x = first('device', 'tool')
            if x:
                return dict(kind=f'device:{p}', response=_bulleted('', _points(('device', p), x.lower())))
    kid = first('child') or (re.search(r"(?i)\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)[\s-]years?[\s-]old\b", text) or [None])[0]
    if kid and not feels and not any(c in ('body', 'tool', 'device') for c in classes_found) and (re.search(r"(?i)\b(?:tantrums?|meltdowns?|won'?t\s+(?:sleep|eat|listen)|barely|anymore|any\s+more)\b", text)):
        teen = re.search(r"(?i)\bteen|adolescen|\b1[3-9]\s*(?:year|yo)\b", text)
        return dict(kind='child:' + ('teen' if teen else 'young'), response=_bulleted('', _points(('child', 'teen' if teen else 'young'), kid)))
    if 'missed' in probs and 'event' in classes_found:
        return dict(kind='event:missed', response=_bulleted("Not ideal, but this can often be rescued if you move fast.",
                                                            _points(('event', 'missed'), first('event'))))
    if frame is None:
        return _statement(text, low, feels, found, probs)
    return None
