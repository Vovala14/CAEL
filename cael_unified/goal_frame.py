"""Does the answer do what was asked? A last check on every chat answer.

CAEL's chat path has many stages, each able to replace the answer by its own keyword rules. Each can pick an answer
that shares a word with the question but acts on a different object ("keep the fasteners in order" answered about
network packets arriving out of order), or ignores a stated limit ("without electricity" answered with baking).

Here the request is read into a small goal frame, and the final answer must fit it:
  action      what the person wants done: find, keep in order, remove, fix or inspect, choose, suggest, write, explain
  objects     the thing it is done to ("a tiny earring", "the fasteners", "two folding chairs", "two books")
  exclusions  what must not be used ("without electricity", "no drilling", "the car is unavailable")
An answer fails when it never mentions the object (or a WordNet synonym or parent word of it), or when it suggests
something the person excluded. A failed answer is replaced by an honest reply that says what CAEL understood.
Plain word rules and the local WordNet: no learning, no neural model.
"""
from dataclasses import dataclass, field
from functools import lru_cache
import json
import re

from . import dictionary, understand

ACTIONS = (
    # a lost thing to search for, not something to seek out ("find a job", "find friends", "find time", "find out")
    ('find', r"\b(?:find|locate|look(?:ing)? for|search(?:ing)? for|track down)\b(?!\s+(?:(?:a|an|some|new|good|cheap|better|the right|"
             r"more|my|our)\s+)?(?:\w+\s+)?(?:jobs?|work|partner|friends?|purpose|motivation|ways?|time|flat|house|home|apartment|love|"
             r"passion|balance|doctor|dentist|tutor|school|flights?|deals?|hobby|hobbies|course|club|career|meaning|confidence|energy|"
             r"inspiration|ideas?|information|out)\b)|\bwhere (?:is|are|did|could) (?:i|my|it|they)\b"),
    # "sort out my papers" is putting things in order; "sort out fruit flies" or "a squeaky chair" is a fix
    ('order', r"\b(?:keep .{0,30}?(?:in order|organi[sz]ed|together|straight|track of)|organi[sz]e|tidy|label|"
              r"sort (?:out )?(?:my |our |the |all )?(?:\w+ )?(?:papers|paperwork|files|documents|cables|wires|screws|bolts|parts|pieces|"
              r"photos|wardrobe|cupboards?|drawers?|clothes|toys|books|spices|garage|loft|shed|desk|inbox|emails)|"
              r"store (?:them|these|those)\b|put (?:them|these|those) away)\b"),
    # "get the gum out", never "get out of breath" or "get off work": the thing to remove comes between
    ('remove', r"\b(?:get (?!out\b|off\b)[^.?!]{1,25}?\b(?:off|out)\b(?! of (?:breath|bed|the house|a rut|shape|hand|control))|get rid of|take .{0,25}?\boff|remove|clean (?:off|up)?|unblock|unstick)\b"),
    ('fix', r"\b(?:inspect|what should i (?:check|look at|inspect)|fix|repair|sort (?:it |this |that )?out|catch(?:es|ing)?|sticks?|stuck|squeak\w*|rattl\w*|"
            r"creak\w*|wobbl\w*|loose|leak(?:s|ing|y)|dripp\w*|drags?|dragging|jammed|"
            r"what can i (?:try|do) before|keeps? (?:splitting|breaking|coming (?:off|undone|loose)|falling)|split(?:ting|s)? open|"
            r"doesn't work|won't (?:work|stay|close|open))\b"),
    ('choose', r"\b(?:should (?:i|we) (?:\w+ )?or\b|\w+ or \w+\?|which (?:one|should|is better)|borrow or buy|rent or buy|choose between|"
               r"\w+ or (?:an? |the |some )?\w+(?: \w+)? (?:for|to|when)\b.{0,60}?(?:what do you (?:think|reckon|suggest)|which|better|\?))"),
    ('suggest', r"\b(?:suggest|recommend|ideas?|give me (?:\w+ )?(?:ways|ideas|tips|options))\b"),
    ('write', r"\b(?:write|message|text (?:her|him|them)|email|what (?:could|should|can) i (?:say|write)|how should i (?:respond|reply)|"
              r"how (?:do|can|should|could) i (?:\w+ )?(?:tell(?!\s+(?:when|if|whether|the difference|apart|how|what|which|"
              r"its?\b|it'?s))|ask|say|raise|bring (?:it |this )?up|word|put it to))\b"),
    ('explain', r"^\s*(?:why|how come|how (?:does|do|did|is|are) (?!i\b|we\b))"),
    ('plan', r"\b(?:plan|schedule|prepare for|get ready for|split (?:the|my|our) time|"
             r"how (?:should|could|can|do) (?:i|we) (?:split|divide|spend|organi[sz]e|use) (?:the|my|our|this|that) "
             r"(?:time|hours?|day|morning|afternoon|evening|weekend))\b"),
)
COMPILED = [(a, re.compile(rx, re.I)) for a, rx in ACTIONS]
# actions whose object the answer must be about
OBJECT_ACTIONS = {'find', 'order', 'remove', 'fix', 'choose'}

# nouns that never make a useful object to check
VAGUE = set('''thing things way ways time times day days minute minutes hour hours week weeks people person someone something
anything everything idea ideas tip tips option options step steps lot bit kind sort type part parts place places home house
one ones first friend friends way question answer help today tomorrow tonight morning evening night year years problem
issue stuff work job advice reply message suggestion suggestions order track care touch use end start rest'''.split())
NUMBER = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|a few|some|several)"
# a stated limit, and what it rules out with it
EXCLUSION = re.compile(r"\b(?:without|no|avoid(?:ing)?|not using|can't use|cannot use|don't have)\s+(?:any\s+|a\s+|an\s+)?"
                       r"([a-z][a-z-]+)|\bthe ([a-z]+) is (?:unavailable|broken|out of action|not available)", re.I)
IMPLIES = {
    'electricity': r"electric\w*|power(?:ed)?|plug\w*|oven|bak(?:e|ing)|microwave|tv|television|screens?|films?|movies?|"
                   r"console|video\w*|lamps?|torch\w*|flashlights?|chargers?|kettle|fairy lights|music speaker|stream\w*",
    'screens': r"screens?|tv|television|phones?|tablets?|films?|movies?|video\w*|console|streaming|apps?",
    'drilling': r"drill\w*|screws?|nails?|hammer\w*|mount\w* (?:it|them) on the wall|wall plugs?",
    'car': r"\bdriv(?:e|ing)\b|\bthe car\b|by car",
    'money': r"buy\w*|purchas\w*|order (?:one|some)|spend\w*",
}
# replies that say CAEL has no answer
ABSTAIN = re.compile(r"guard-unsure|talk-unsure|relation-unsure|team-last-resort|general-answer-understood|general-answer-honest|open-ended-unsure|"
                     r"web-not-found|evidence-missing|core-talk-unsure|goal-check")
ACK_ROUTES = re.compile(r"unsure|clarify|not-found|last-resort|refus|evidence-missing|followup-noted|personal-noted|"
                        r"understood|honest|guard-|abstain|chat/memory|helper/|question-math|reason|solve-math|compose-|social-|"
                        r"request-|message|speech|everyday-message|decision|dictionary|goal-check")


# a reply to "what could I write/say" contains wording: a quoted line, or a message that opens like one
DRAFT = re.compile(r"[\"“‘]\s*[A-Z]|(?:^|\n)\s*(?:>|\*\*)?\s*(?:hi|hello|hey|dear|congratulations|congrats|"
                   r"thank|thanks|sorry|happy|so sorry|i'm (?:so |really )?sorry|i wanted|just wanted|i'd love|would you)\b|"
                   r"\b(?:here's|here is) (?:a|an|one|the) [\w -]{0,25}?(?:text|message|note|email|card|reply|version|draft)\b|"
                   r"\byou could (?:say|write|send|text)\b|\bsomething like:", re.I)


@dataclass
class Frame:
    action: str = None
    objects: list = field(default_factory=list)
    exclusions: list = field(default_factory=list)
    count: int = 0
    to_person: bool = False                            # a message for someone, not a prompt, story, poem or code
    # nouns naming the whole an object belongs to ("umbrella" in "umbrella spoke"): a reply about the whole is on topic
    wholes: list = field(default_factory=list, repr=False, compare=False)


def _concrete(w):
    """A physical thing ("umbrella"), not a quality that can also be a noun ("dark", "light")."""
    senses = dictionary.senses(w)[0]
    return bool(senses) and senses[0][0] == 'noun'     # its usual sense is a thing: "dark" is first an adjective


@lru_cache(maxsize=8192)
def _is_noun(w):
    found, base = dictionary.senses(w)
    if not found or found[0][0] != 'noun':
        return False
    if w.endswith('ing') and base and base != w and any(s[0] == 'verb' for s in dictionary.senses(base)[0]):
        return False                                   # "fogging" is a form of the verb "fog", not a thing
    if w.endswith('ing'):                              # "buying", "folding" are verbs; "earring", "ceiling" are things
        for stem in (w[:-3], w[:-3] + 'e', w[:-4]):
            senses, _ = dictionary.senses(stem)
            if any(s[0] == 'verb' for s in senses[:3]):
                return False
    return True


def _nouns(text):
    """Head nouns: a noun directly followed by another noun is a modifier ("dark rug", "folding chairs", "wool coat")."""
    words = [w.strip("'") for w in re.findall(r"[a-z][a-z'-]*", text.lower())]   # keep "a": it marks a noun

    def noun_at(i):
        # a word whose usual sense is a verb ("bubble", "handle") is still a noun right after "the"/"my" or a noun
        w = words[i]
        if _is_noun(w):
            return True
        prev = words[i - 1] if i else ''
        senses = dictionary.senses(w)[0]
        if w.endswith('ing') and any(s[0] == 'noun' for s in senses) and (
                prev in _DETERMINER or (i >= 2 and words[i - 2] in _DETERMINER)):
            return True                                # "a (rambling) meeting", "the (big) wedding": a thing, not an action
        if not senses or senses[0][0] not in ('noun', 'verb') or w.endswith(('ing', 'ed')):
            return False                               # "somewhere" is an adverb first
        after_noun = prev and len(prev) > 2 and prev not in understand.STOP and _is_noun(prev)
        return (prev in _DETERMINER or after_noun) and any(s[0] == 'noun' for s in senses)

    out = []
    for i, w in enumerate(words):
        if len(w) < 3 or w in understand.STOP or w in VAGUE or w in WORD_NUMBER or not noun_at(i):
            continue
        nxt = words[i + 1] if i + 1 < len(words) else ''
        if nxt and nxt not in understand.STOP and len(nxt) > 2 and noun_at(i + 1):
            continue
        out.append(w)
    return out


_CAUSAL = re.compile(r"^\s*(?:why(?: (?:do|does|did|is|are|was|were|would|might|can|could|will|should))?|how come|"
                     r"what (?:makes?|made|causes?|caused))\s+(.*)", re.I)
_DETERMINER = {'a', 'an', 'the', 'my', 'your', 'our', 'their', 'his', 'her', 'its', 'some', 'this', 'that', 'these',
               'those', 'all', 'most', 'many'}
# passages retrieved by shared words from a large store; their topic can drift entirely ("kids busy on a car journey"
# -> car maintenance). Advice and everyday answers may rightly say "it" or talk about the conversation instead.
PASSAGE = re.compile(r"chat/(?:topic-card|core-knowledge|core-open|corpus|open-retrieval|threads|thinking)")


# routes that pick a stored passage by shared words; only these can explain the wrong thing (film "cuts" for onions)
# (not lookups of a named subject such as local-knowledge, concept or web-*, nor status replies like web-unavailable)
LOOKUP = re.compile(r"chat/(?:topic-card|core-knowledge|core-open|corpus|open-retrieval|threads|general-answer|"
                    r"conversation-card|card|semantic-everyday|thinking|advice\b)")
CONCRETE = {'physical entity', 'object', 'whole', 'organism', 'substance', 'matter', 'food', 'artifact', 'body part',
            'plant', 'living thing', 'solid', 'liquid'}


def _has_verb(w):
    found, _ = dictionary.senses(w)
    return any(s[0] == 'verb' for s in found)


@lru_cache(maxsize=4096)
def subject(question):
    """The thing a causal question is about: the noun phrase before its verb ("Why do onions make you cry" ->
    onions; "Why does a car windscreen ice up" -> car, windscreen). The first noun is always taken; after it, a
    word that can be a verb ends the phrase. Empty when the question has no such shape."""
    m = _CAUSAL.match(question or '')
    if not m:
        return ()
    words = re.findall(r"[a-z][a-z'-]*", m.group(1).lower())
    out = []
    for i, w in enumerate(words):
        if not out and w in _DETERMINER:
            continue
        if w in understand.STOP or not dictionary.senses(w)[0]:
            break
        senses = dictionary.senses(w)[0]
        if not any(s[0] == 'noun' for s in senses):
            # A prenominal adjective is part of the same subject, provided
            # a noun actually follows. Do not treat a predicate as an anchor.
            nxt = words[i+1] if i+1 < len(words) else ''
            if not out and any(s[0]=='adjective' for s in senses) and nxt and _is_noun(nxt):
                out.append(w)
                continue
            break
        if out and _has_verb(w):
            # "a feedback exercise help": a noun-first word stays in the phrase when the next word is the verb
            nxt = words[i + 1] if i + 1 < len(words) else ''
            if not (senses[0][0] == 'noun' and nxt and nxt not in understand.STOP and _has_verb(nxt)
                    and nxt not in ('up', 'down', 'out', 'off', 'over', 'away', 'back', 'in', 'on')):
                break
        out.append(w)
    return tuple(out)


MAIN_CLAUSE = re.compile(r"(?is)\s*(?:if|when|whenever|since)\b[^,?]{3,160},\s*((?:what|how|where|which|who|should|can|"
                         r"could|is|are|do|does|any)\b.+)$")


def _physical_fault(text):
    """True when a fix request is about a thing: it says fix/repair/inspect outright, or names a physical object
    (a drawer that sticks, a zip that catches). "Catch" and "stick" also mean hearing and habits."""
    if re.search(r"\b(?:inspect|fix|repair|what should i (?:check|look at))\b", text, re.I):
        return True
    if re.search(r"\b(?:squeak\w*|creak\w*|rattl\w*|leak\w*|dripp\w*|wobbl\w*|loose|broken|cracked|jammed|drags?|dragging|"
                 r"won't (?:close|open|shut|lock|stay)|doesn't (?:close|open|shut|lock))\b", text, re.I):
        return True                                    # words that only describe things going wrong with objects
    # the things the repair steps are written for (WordNet's first sense is no guide: "habit" is a garment there)
    from .advice_schemas import LEXICON
    things = set(' '.join(LEXICON[k] for k in PHYSICAL_KINDS if k in LEXICON).split())
    words = re.findall(r"[a-z][a-z-]*", text.lower())
    return any(w in things or w.rstrip('s') in things for w in words if not SYMPTOM.fullmatch(w))


FAULT = re.compile(r"(?i)\b(?:sticky|sticks|sticking|stuck|jammed|jams|fogs? up|fogging|steams? up|mists? up|squeak\w*|"
                   r"creak\w*|rattl\w*|leak\w*|dripp?\w*|wobbl\w*|loose|broken|cracked|blocked|clogged|won't (?:close|open|"
                   r"shut|lock|start|turn on|work|drain)|doesn't (?:close|open|shut|lock|work|drain)|not working|keeps? "
                   r"(?:tripping|falling|coming)|nests?|will not \w+|lost (?:its )?(?:suction|power|signal|pressure)|"
                   r"damp|cloudy|punctur\w*|split|frozen|burst|torn|ripped|mouldy|smelly|go(?:es|ne)? flat|flat (?:tyre|tire|battery))\b")
PHYSICAL_KINDS = ('plumbing', 'appliance', 'gadget', 'house', 'fabric', 'bike', 'vehicle')


def read(messages):
    """The goal frame of the latest request; objects from earlier turns when it only says "it" or "them"."""
    users = [m['content'] for m in messages if m.get('role') == 'user']
    last = users[-1] if users else ''
    f = Frame()
    if re.match(r"\s*(?:why|how come)\b", last, re.I):
        f.action = 'explain'                           # "Why do ice cubes stick...?" wants a reason, not a how-to method
        f.objects = list(subject(last))                # and the reason must be about the thing asked about
        return f
    # the action of the sentence that asks (ends with "?"), else of the whole request
    asking = ' '.join(s for s in re.split(r"(?<=[.!?])\s+", last) if s.rstrip().endswith('?')) or last
    # "If I can't find matching socks in deep drawers, what divider setup works best?": the clause before the comma is
    # the situation; what is asked for is in the main clause
    main = MAIN_CLAUSE.match(asking)
    if main:
        asking = main.group(1)
    # A purpose clause describes the desired effect of an operation. It
    # cannot take priority over the verb addressed to the assistant.
    purpose=re.split(r'(?i)\s+(?:so(?: that)?|in order to|to make sure)\s+',asking,maxsplit=1)
    current=purpose[0] if len(purpose)>1 and any(rx.search(purpose[0]) for _,rx in COMPILED) else asking
    for text in ((current,) if main else (current, last)):
        for a, rx in COMPILED:
            if rx.search(text):
                if a == 'fix' and not _physical_fault(text):
                    continue                           # "didn't catch what they said", "a routine that sticks"
                f.action = a
                break
        if f.action:
            break
    # a thing named with an article and a fault ("a cloudy fish tank", "a kettle that will not switch off") is a
    # physical thing, even when it isn't one the repair lexicon lists
    named_fault = re.search(r"(?i)\b(?:a|an|my|our|the)\s+(?:\w+\s+){0,3}?(?:" + FAULT.pattern[9:-3] + r")\b|"
                            r"\b(?:a|an|my|our|the)\s+[\w ]{2,30}?\s+that\s+(?:has\s+|is\s+|keeps\s+)?(?:" + FAULT.pattern[9:-3] + r")",
                            last)
    if named_fault and re.search(r"(?i)\b(?:stick\w*|stuck|split|frozen|torn|catch\w*)$", named_fault.group(0)):
        named_fault = None                             # "a habit that sticks", "feeling torn": only things the repair lexicon knows
    if f.action is None and FAULT.search(last) and (named_fault or _physical_fault(last)):
        # "I've got a sticky oven door. What should I do?", "Help, a jammed paper shredder!": a thing going wrong, so
        # the request is to fix it, though no fix verb is used
        f.action = 'fix'
    if f.action is None:
        return f
    if f.action == 'write':
        # only an explicit ask for the words themselves: "how should I respond" or "reply to an email" in a task list
        # may rightly get advice or a plan
        f.to_person = bool(re.search(r"\bwhat (?:could|should|can|do|would) i (?:write|say|text|send|put)\b|"
                                     r"\b(?:write|draft|compose) (?:a|an|the|my) (?:\w+ )?(?:message|note|text|email|card)\b",
                                     last, re.I)) and \
            not re.search(r"\b(?:prompt|story|poem|haiku|song|lyrics|essay|code|script|program|function|article|blog)\b",
                          last, re.I)
    if f.action == 'suggest':
        # "Recommend two books": the kind of thing asked for is the object; "three things to do" names no kind
        # only named works are repeated in a good answer ("two books": titles); "three dinners" lists dishes, not
        # the word "dinner", so other kinds aren't checked
        m = re.search(rf"\b{NUMBER}\s+(?:\w+\s+)?(books|novels|titles|films|movies|podcasts|apps|songs|albums|websites|shows|"
                      rf"documentaries)\b", last, re.I)
        if m:
            f.objects = [m.group(1).lower()]
    elif f.action in OBJECT_ACTIONS:
        sentence = [s for s in re.split(r"(?<=[.!?])\s+", last) if s.strip()]
        rx = dict(COMPILED)[f.action]
        asked = next((s for s in sentence if rx.search(s)), sentence[-1] if sentence else last)
        if (m := MAIN_CLAUSE.match(asked)) and rx.search(m.group(1)):
            asked = m.group(1)
        nouns = _nouns(asked)
        if not nouns or re.search(r"\b(?:it|them|this|that|they)\b", asked, re.I):
            rest = [s for s in sentence if s is not asked]
            nouns = nouns + _nouns(' '.join(rest) + ' ' + ' '.join(users[-3:-1]))
        # "the handle on my kitchen cupboard", "an earring on a dark rug": the noun after on/in/under is where the
        # thing is, not the thing; it stays an object only when nothing else is named
        located = {w for m in SETTING.finditer(' '.join(users[-3:])) for w in m.group(1).lower().split()}
        things = [n for n in nouns if n not in located]
        f.objects = list(dict.fromkeys(things or nouns))[:4]
        low = re.findall(r"[a-z][a-z'-]*", asked.lower())
        f.wholes = [low[i - 1] for i, w in enumerate(low) if w in f.objects and i and len(low[i - 1]) > 2
                    and low[i - 1] not in understand.STOP and _is_noun(low[i - 1]) and _concrete(low[i - 1])]
        if f.action == 'choose':
            # "a cat or a dog for a small flat": the options are what the answer must be about, not the setting
            pair = re.search(r"\b(?:an? |the |some )?([a-z][\w-]*)\s+or\s+(?:an? |the |some )?([a-z][\w-]*)(?:\s+([a-z][\w-]*))?", asked, re.I)
            if pair:
                second = pair.group(3) if pair.group(3) and pair.group(3).lower() not in ('for', 'to', 'in', 'on', 'when', 'if', 'what', 'which') \
                    else pair.group(2)
                options = [w.lower() for w in (pair.group(1), second) if w.lower() not in VAGUE]
                if len(options) == 2 and all(_is_noun(w) and not _has_verb(w) for w in options):
                    f.objects = options        # "borrow or buy" are ways to get the thing; the thing stays the object
    for m in EXCLUSION.finditer(' '.join(users[-3:])):
        word = (m.group(1) or m.group(2) or '').lower()
        if word and word not in VAGUE and word not in ('one', 'more', 'longer', 'idea', 'time'):
            f.exclusions.append(word)
    return f


@lru_cache(maxsize=4096)
def related(word):
    """The word, its WordNet synonyms and parent words (one level), as stems."""
    out = {understand.stem(word), word}
    found, base = dictionary.senses(word)
    out.add(understand.stem(base))
    for sense in found[:2]:
        if sense[0] != 'noun':
            continue
        for w in sense[3] + sense[5]:
            if ' ' not in w and len(w) > 3:
                out.add(understand.stem(w.lower()))
    return frozenset(out)


def _mentions(text, word):
    words = {understand.stem(w) for w in re.findall(r"[a-z][a-z'-]+", text.lower())}
    return bool(words & related(word))


def problem(frame, reply):
    """Why the reply doesn't do what was asked, or None when it fits (or there is nothing to check)."""
    if not reply or len(reply) < 40:
        return None
    if frame.objects and frame.action == 'explain':
        # an explanation of apples is not one of bananas; film "cuts" are not about onions. Only for physical things:
        # an answer about "a feedback exercise" may rightly call it "an attempt"
        from .conversation_memory import kinds
        concrete = any(kinds(o) & CONCRETE for o in frame.objects)
        if concrete and not any(_mentions(reply, o) for o in frame.objects):
            return f'it explains something other than {" ".join(frame.objects)}'
        return None
    if frame.action == 'write' and frame.to_person and not DRAFT.search(reply):
        return 'it gives no wording to send or say'
    if frame.objects and frame.action in OBJECT_ACTIONS | {'suggest'}:
        # "Start at the last place you used it": a reply may refer to the object as "it" or "them"
        if not any(_mentions(reply, o) for o in frame.objects + frame.wholes) and not re.search(r"\b(?:it|them)\b", reply[:300], re.I):
            return f'it never mentions {frame.objects[0]}'
    for ex in frame.exclusions:
        rx = IMPLIES.get(ex) or IMPLIES.get(ex.rstrip('s')) or re.escape(ex)
        if ex in ('car',) and frame.action != 'choose':
            continue
        hit = re.search(rf"\b(?:{rx})\b", reply, re.I)
        if hit and not re.search(rf"\b(?:no|without|avoid\w*|not)\s+(?:any\s+)?(?:{rx})\b", reply, re.I):
            return f'it suggests {hit.group()} although you said without {ex}'
    return None


# ---------------------------------------------------------------- a general method when there is no exact answer
# The person still deserves a useful answer when CAEL has no card for their exact case. Each kind of task has a
# general way of going about it that works across objects; the object and setting the person named fill it in.
SETTING = re.compile(r"\b(?:on|in|under|behind|inside|along|from|across) (?:a |an |the |my |our |its |their )?((?:[a-z]+ ){0,2}[a-z]+)",
                     re.I)
SYMPTOM = re.compile(r"\b(catch(?:es|ing)?|sticks?|stuck|jams?|squeak\w*|rattl\w*|drags?|won't (?:close|open|shut|slide|turn|move)|"
                     r"leaks?|drips?)\b(?: ([^.!?,]{0,40}))?", re.I)


def _setting(messages, frame):
    text = ' '.join(m['content'] for m in messages if m.get('role') == 'user')
    for m in SETTING.finditer(text):
        words = m.group(1).lower().split()
        head = next((w for w in reversed(words) if w not in understand.STOP and w not in VAGUE), None)
        if head and head not in frame.objects and head not in ('order', 'half', 'case'):
            return ' '.join(w for w in words if w not in ('a', 'an', 'the'))
    return None


def _thing(frame):
    return frame.objects[0] if frame.objects else 'it'


# How each staple is made into the base of a simple meal; the other foods named are added to it. With no hob, the
# second form. General kitchen knowledge, written for this, not taken from any source.
STAPLES = {
    'pasta': ("cook the pasta in salted boiling water and drain it, keeping a splash of the water",
              "cook microwave pasta, or put the pasta in a large bowl of water and microwave it, stirring, until soft"),
    'spaghetti': ("cook the spaghetti in salted boiling water and drain it, keeping a splash of the water", None),
    'noodles': ("cook the noodles as the packet says and drain them", "soak the instant noodles in kettle-hot water"),
    'rice': ("cook the rice (or reheat leftover rice until piping hot)", "microwave a pouch of rice"),
    'couscous': ("cover the couscous with just-boiled water, cover for five minutes, then fluff it with a fork", None),
    'oats': ("make porridge: simmer the oats with milk or water for a few minutes, stirring",
             "make overnight oats: soak the oats in milk or yogurt in the fridge overnight, or microwave them with milk "
             "for two to three minutes, stirring halfway"),
    'eggs': ("beat the eggs and cook them gently in a pan as an omelette or scrambled eggs",
             "beat the eggs in a mug and microwave in 30-second bursts, stirring, until just set"),
    'potatoes': ("bake the potatoes, or microwave them until soft, then split them open",
                 "microwave the potatoes until soft, then split them open"),
    'bread': ("toast the bread", None), 'toast': ("make the toast", None),
    'wraps': ("warm the wraps for a few seconds in a dry pan", "warm the wraps for a few seconds in the microwave"),
    'tortillas': ("warm the tortillas for a few seconds in a dry pan", "warm the tortillas briefly in the microwave"),
}
_NO_HOB = re.compile(r"\b(?:no|without|not use|rather not use|don't have|can't use)\s+(?:a |the |an )?"
                     r"(?:hob|stove|cooker|pan|cooking)\b", re.I)


# word-sense kinds of foods that are cooked through before they are eaten (chicken is "domestic fowl" in WordNet)
_RAW = {'domestic fowl', 'poultry', 'meat', 'cut of pork', 'cut of beef', 'cut of meat', 'bony fish', 'crustacean', 'shellfish'}
_RAW_WORDS = {'chicken', 'beef', 'pork', 'lamb', 'mince', 'sausages', 'sausage', 'bacon', 'salmon', 'cod', 'prawns', 'turkey', 'steak'}


def _dish(text):
    """A simple meal from the foods the person named: make the staple, then add the rest."""
    # "I have cabbage, apples and noodles. What should I cook?": the foods come first, the ask after
    have = re.search(r"(?i)\bi(?:'ve| have)?\s+(?:got|have|only have|just have)\s+(?:some\s+)?([^.?!]+?)[.,!]?\s+"
                     r"(?:what|any ideas|ideas|anything|how)\b[^?]*\b(?:make|cook|eat|have|do with)\b", text)
    if not have and not re.search(r"\b(?:make|cook|eat|have|do)\b.{0,40}\b(?:with|using|from|out of)\b|\b(?:breakfast|lunch|dinner|"
                                  r"meal|tea|supper)\b.{0,30}\bwith\b", text, re.I):
        return None
    from .conversation_memory import is_food, kinds
    m = have or re.search(r"(?i)(?:with|using|from|out of)\s+([^.?!]+)", text)
    if not m:
        return None
    words = [w for w in re.findall(r"[a-z]+", m.group(1).lower())
             if w not in ('and', 'or', 'some', 'a', 'few', 'bit', 'of', 'the', 'tin', 'tins', 'can', 'cans', 'jar',
                          'packet', 'leftover', 'bag')]
    foods = [w for w in words if w in STAPLES or is_food(w) or kinds(w) & {'legume', 'squash', 'vegetable',
                                                                             'edible fruit', 'herb', 'fish'} | _RAW]
    base = next((s for s in STAPLES if s in foods), None)          # the staple that makes the meal: eggs before bread
    if not base or len(foods) < 2:
        return None
    others = [w for w in foods if w != base]
    hob, no_hob = STAPLES[base]
    step = no_hob if _NO_HOB.search(text) and no_hob else hob
    if _NO_HOB.search(text) and not no_hob:
        return None
    meal = next((w for w in ('breakfast', 'lunch', 'dinner', 'supper') if re.search(rf"\b{w}\b", text, re.I)), 'meal')
    add = ' and '.join(others)
    sweet = base == 'oats' or any(o in ('banana', 'bananas', 'apple', 'apples', 'berries', 'honey', 'jam', 'raisins')
                                  for o in others)
    verb = 'top it with' if base in ('oats', 'bread', 'toast', 'potatoes') else 'stir through' if base in (
        'pasta', 'spaghetti', 'noodles', 'rice', 'couscous') else 'serve it with' if set(others) & {'bread', 'toast', 'wraps'} else 'add'
    raw = [w for w in others if kinds(w) & _RAW or w in _RAW_WORDS]
    if raw:
        # meat and fish are cooked first: "stir through the chicken" would leave it raw
        cooked = ' and '.join(raw)
        rest = [w for w in others if w not in raw]
        extra = f", and add the {' and '.join(rest)}" if rest else ''
        return (f"A simple {meal} with {base} and {add}: cut the {cooked} into pieces and fry in a little oil in a pan "
                f"for 6 to 8 minutes, until cooked through. Meanwhile, {step[0].lower() + step[1:]}. Then {verb} the "
                f"{cooked}{extra}. Season with salt and pepper, and add soy sauce, garlic, lemon, chilli or herbs if you have them.")
    return (f"A simple {meal} with {base} and {add}: {step}, then {verb} the {add}"
            f"{' (sliced or mashed)' if any(o in ('banana', 'bananas') for o in others) else ''}. "
            + ("Add cinnamon, a little honey or a pinch of salt to taste." if sweet else
               "Season with salt and pepper, and add lemon, herbs, chilli or a little cheese if you have them."))


def _arrange(text,frame):
    """Assign places to named categories for an ordinary ordering goal.

    Use the existing dictionary for physical affordances. Sequence and
    reassembly need a different operation from putting things away.
    """
    if re.search(r'(?i)\b(?:digital|emails?|inbox|computer files?|folders? on (?:my|the) computer)\b',text):
        return ("1. Keep an inbox for unsorted items.\n"
                "2. Group the existing items by project or purpose and name the groups consistently.\n"
                "3. Move finished work to an archive and leave current items easy to reach.\n"
                "4. Set aside a short regular review to empty the inbox.")
    if re.search(r'(?i)\b(?:tasks|priorities|projects|commitments|responsibilities)\b',text):
        return ("1. List the tasks and write down any real deadlines or dependencies.\n"
                "2. Put the prerequisite tasks first, then the tasks with the earliest deadlines.\n"
                "3. Set aside realistic time for each task and leave room for delays.\n"
                "4. Review the list when a deadline or dependency changes.")
    from .quantity_graph import singular
    items=[]
    # An enumerated consequence or inventory provides the actual categories.
    listing=re.search(r'(?i)\b(?:with|so|including|such as|contains?)\s+(.+?)(?=\s+(?:don.t|do not|doesn.t|won.t|will not|keep|are|is)\b|[.!?]|$)',text)
    if listing:
        for part in re.split(r'\s*,\s*|\s+and\s+',listing[1]):
            part=re.sub(r'(?i)^(?:my|our|the|some|a|an)\s+','',part.strip())
            if re.fullmatch(r'[a-z]+(?:\s+[a-z]+){0,2}',part,re.I) and dictionary.senses(singular(part.split()[-1].lower()))[0]:
                items.append(part)
    if len(items)<2:
        items=[name for name in frame.objects if name not in ('pile','order','space','system','area','room')]
        if len(items)>1:
            items=items[1:]
    if not items:
        items=['the items you use every day','the items you use less often']
    lines=[]
    for item in dict.fromkeys(items):
        senses=dictionary.senses(singular(item.split()[-1].lower()))[0]
        parent={word for sense in senses[:1] if sense[0]=='noun' for word in sense[5]}
        if parent & {'footwear'}:
            home='a low shelf or one designated spot off the walkway'
        elif parent & {'overgarment','garment','clothing'}:
            home='an existing hanger, wardrobe section or folded storage space'
        elif parent & {'device','writing implement','tool'}:
            home='one fixed place, using a shallow container for small items'
        elif parent & {'book','document','publication'}:
            home='a single shelf or folder, grouped by purpose'
        else:
            home='a separate, clearly defined spot using space or containers you already have'
        lines.append(f'- Put {item} in {home}.')
    return ("\n".join(lines)+"\n- Keep the frequently used items within easy reach and move the rest out of the main working area."
            "\n- Return each item to its assigned place after use, with a short daily reset before clutter builds up.")


def compose(messages, frame):
    """A general, honest method for the kind of task asked, filled in with the person's object and setting."""
    users = [m['content'] for m in messages if m.get('role') == 'user']
    text = ' '.join(users[-2:])
    obj, where = _thing(frame), _setting(messages, frame)
    on = f' on the {where}' if where else ''
    if frame.action in ('suggest', 'plan', None) and (dish := _dish(text)):
        return dish
    if frame.action == 'find':
        return (f"I don't have a tested method for this exact case, but a careful search usually works:\n\n"
                f"1. Stop moving around so you don't kick or tread on the {obj}; start where you think it fell.\n"
                f"2. Get low and shine a torch or phone light almost flat across the surface{on}: small things cast a "
                f"shadow or catch the light.\n"
                f"3. Search in strips, a small area at a time, then check edges, under furniture and in folds or seams.\n"
                f"4. If it's still missing, put a thin sock or stocking over a vacuum nozzle and go slowly, checking the "
                f"fabric after each pass.")
    if frame.action == 'order':
        if not re.search(r'(?i)\b(?:disassembl\w*|reassembl\w*|dismantl\w*|rebuild\w*|tak(?:e|ing) .{0,40} apart|removing .{0,40} parts)\b',text):
            return _arrange(text,frame)
        return (f"There's no single rule for this, but a simple system keeps the {obj} straight:\n\n"
                f"1. As you take each part off, put its {obj} in a small bag or container and label it with the step or "
                f"the part it came from.\n"
                f"2. Take a photo before each step so you can reverse the order later.\n"
                f"3. Keep the bags together in one box, numbered in the order you removed them, and tape any odd ones to "
                f"the piece they belong to.\n"
                f"4. When you rebuild, work back through the numbers from last to first.")
    if frame.action == 'remove':
        if not re.search(r"\b(?:lint|fluff|fuzz|hairs?|fur|dust|bobbles|pills?|crumbs|fibres|fibers)\b", text, re.I):
            return None                                # wax, stains or glue need their own method, not a lint brush
        return (f"Start with the gentlest method and only step up if it isn't working:\n\n"
                f"1. Check the care label first, and test anything on a hidden patch.\n"
                f"2. Lift the {obj} off with something dry and gentle: a soft clothes brush, a lint roller, or sticky tape "
                f"wrapped round your hand, working in one direction.\n"
                f"3. For stubborn bits, use slow short strokes rather than pressure, and stop if the surface starts to "
                f"roughen.\n"
                f"4. Afterwards, store it covered or in a bag so it doesn't pick up more.")
    if frame.action == 'fix':
        # only for something that moves and catches, sticks, squeaks or leaks; a plant or a stain needs other advice
        m = SYMPTOM.search(text)
        if not m:
            return None
        before = re.findall(r"[a-z]+", text[:m.start()].lower())
        thing = next((w for w in reversed(before) if w not in understand.STOP and len(w) > 2), obj)
        verb = m.group(1).lower()
        adjective = re.fullmatch(r"(squeak|rattl|catch|stick|jam)(?:y|ing|e)?", verb) and verb.endswith(('y', 'ing'))
        if adjective:
            # "a squeaky door", "a sticking drawer": the thing comes after the word, and the word reads as a verb
            after = re.match(r"\s+(?:\w+\s+){0,2}?([a-z]+)", text[m.end(1):].lower())
            thing = after.group(1) if after and after.group(1) not in understand.STOP else obj
            stem = re.sub(r"(?:y|ing)$", '', verb)
            verb = {'squeak': 'squeaks', 'rattl': 'rattles', 'catch': 'catches', 'stick': 'sticks', 'jamm': 'jams',
                    'jam': 'jams'}.get(stem, stem + 's')
        # only a physical thing catches or sticks in this sense: "didn't catch what they said" and "a routine that
        # actually sticks" are not a drawer or a hinge
        from .conversation_memory import kinds
        if not thing or not (kinds(thing) | kinds(re.sub(r"(?:es|s)$", '', thing))) & CONCRETE:
            return None
        what = f"{thing} {verb}"
        return (f"Before replacing anything, find out exactly where the {what}:\n\n"
                f"1. Move it slowly by hand and watch and feel for the exact point where it catches or changes.\n"
                f"2. Look closely at that spot: debris or dirt, a worn or damaged part, a loose or protruding screw, or "
                f"something bent or out of line.\n"
                f"3. Clean it, tighten anything loose, and straighten or realign what you can; then try it again.\n"
                f"4. Only if a part is cracked, worn through or bent beyond adjusting is it worth replacing that part.")
    if frame.action == 'choose':
        rare = re.search(r"\b(?:once a year|rarely|occasionally|only (?:once|a few times)|one-off|just once)\b", text, re.I)
        soon = re.search(r"\b(?:tomorrow|today|tonight|this weekend|in an hour)\b", text, re.I)
        opts = re.search(r"\b(borrow|rent|hire|buy|repair|replace|drive|walk|cycle|train|bus)\b or (?:\w+ )?(borrow|rent|hire|buy|"
                         r"repair|replace|drive|walk|cycle|train|bus)\b", text, re.I)
        if opts and rare and {opts.group(1).lower(), opts.group(2).lower()} & {'borrow', 'rent', 'hire'}:
            cheap = opts.group(1) if opts.group(1).lower() in ('borrow', 'rent', 'hire') else opts.group(2)
            other = opts.group(2) if cheap == opts.group(1) else opts.group(1)
            when = ' Ask today so you know in time;' if soon else ''
            return (f"I'd {cheap.lower()} the {obj}. You'd only use them rarely, so buying means paying for and storing "
                    f"things that sit unused most of the year.{when} if no one can lend them, {other.lower()} the cheapest "
                    f"decent ones or look for second-hand.")
        return None
    return None


WORD_NUMBER = dict(one=1, two=2, three=3, four=4, five=5, six=6, seven=7, eight=8, nine=9, ten=10)
ITEM = re.compile(r"^\s*(?:\d{1,2}[.)]|[-*•])\s+")
# things to do together that need no power or screens, for topping up a list after removing excluded items
UNPLUGGED = (
    "**Card games**: one deck covers rummy, crazy eights or a quick round of snap.",
    "**A board game or a jigsaw**: pick something you can finish in an hour.",
    "**Charades or a guessing game**: films, books or animals, acted out with no talking.",
    "**Draw or write together**: take turns adding to one picture or one story, a line each.",
    "**Bake-free kitchen treat**: make no-cook snacks such as fruit kebabs or a simple sandwich platter.",
)


def _violates(frame, text):
    for ex in frame.exclusions:
        rx = IMPLIES.get(ex) or IMPLIES.get(ex.rstrip('s')) or re.escape(ex)
        if ex == 'car' and frame.action != 'choose':
            continue
        if re.search(rf"\b(?:{rx})\b", text, re.I) and not re.search(rf"\b(?:no|without|avoid\w*|not)\s+(?:any\s+)?(?:{rx})\b", text, re.I):
            return True
    return False


def _requested(messages):
    last = next((m['content'] for m in reversed(messages) if m.get('role') == 'user'), '')
    m = re.search(r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:\w+\s+)?(?:things|ideas|ways|activities|options|"
                  r"games|suggestions)\b", last, re.I)
    if not m:
        return 0
    v = m.group(1).lower()
    return int(v) if v.isdigit() else WORD_NUMBER.get(v, 0)


def keep_allowed(messages, frame, reply):
    """A list with the items that break a stated limit taken out (and topped up when too few are left), or None."""
    lines = reply.split('\n')
    items = [l for l in lines if ITEM.match(l)]
    if len(items) < 2:
        return None
    kept = [ITEM.sub('', l).strip() for l in items if not _violates(frame, l)]
    want = _requested(messages) or min(3, len(items))
    unplugged = {'electricity', 'screens', 'power'} & set(frame.exclusions)
    if len(kept) < want and unplugged:
        def key(t):
            first = re.findall(r"[a-z]{3,}", t.lower())[:1]
            return {understand.stem(w) for w in first}
        for u in UNPLUGGED:                            # skip one that repeats an idea already on the list
            if len(kept) >= want:
                break
            if not _violates(frame, u) and not any(key(u) & key(k) for k in kept):
                kept.append(u)
    if len(kept) < want or not kept:
        return None
    head = next((l for l in lines if l.strip() and not ITEM.match(l)), 'Here are a few ideas:')
    return head.strip() + '\n\n' + '\n'.join(f'{i}. {k}' for i, k in enumerate(kept[:want], 1))


ACTION_TEXT = {'find': 'find', 'order': 'keep in order', 'remove': 'get off', 'fix': 'sort out', 'choose': 'choose between options for',
               'suggest': 'get suggestions for', 'write': 'word something about', 'explain': 'understand'}


# ---------------------------------------------------------------- a general answer with a clarifying question
# When CAEL has no exact answer (or its answer is about something else), the person still gets the most useful general
# answer CAEL has, ending with one question that would let it be specific. Never a bare refusal, never off topic.
CLARIFY = re.compile(r"dialogue-plan-clarify|conversation-card-clarify|check-clarify|followup-clarify|request-clarify|"
                     r"memory-talk-noted|followup-noted|plus-talk")
REQUEST = re.compile(r"\?\s*$|^\s*(?:please\s+)?(?:suggest|recommend|name|give me|list|write|draft|help|plan|tell me|show me|"
                     r"explain|describe|how|what|which|why|should|can|could|would|is|are|do|does)\b", re.I)
# practical requests: the ones a general answer can serve ("Name three games", "How can I...", "Help me plan...")
PRACTICAL = re.compile(r"^\s*(?:please\s+)?(?:suggest|recommend|name|give me|list|write|draft|help|plan|show me how)\b|"
                       r"\b(?:how (?:can|do|should|could) (?:i|we)|what (?:can|should|could) (?:i|we)|ideas?|ways? to|tips)\b", re.I)
# questions about the person's own details or facts to look up: a general answer cannot serve them
# a question about a remembered personal fact ("When is my birthday?"), not any request that mentions one ("thank my
# aunt for the birthday money")
MEMORY_OR_FACT = re.compile(r"^\s*(?:(?:what|what's|when|where|who)(?:\s+(?:is|was|are|am|do|did|does))?|do you (?:know|remember)|"
                            r"can you remember|tell me)\s+(?:my|our|i|me|where i|when i|what i)\b(?:\s+[\w']+){0,2}?\s+"
                            r"(?:born|birthday|birthplace|age|name|called|live|lives)\b|^\s*how old (?:am i|is my)\b|"
                            r"^\s*(?:who|when|where) (?:is|was|were|did)\b|"
                            # "What is the best way to deal with...?" asks how, not for a fact
                            r"^\s*what (?:is|was|are|were) (?:the|a|an|my|your)\b(?!\s+(?:best|easiest|quickest|simplest|safest|cheapest|right|"
                            r"proper|good|better|fastest)\s+(?:way|ways|method|thing to do|fix|approach|option)s?\b)", re.I)
HEALTH_ASK = re.compile(
    r"(?i)\b(?:stye|rash|ache|aches|aching|pain|pains|painful|sore|itch\w*|cough\w*|cold sores?|flu|fever|temperature|swollen|swelling|"
    r"lump|blister\w*|bruis\w*|sprain\w*|burn|burns|bite|bites|sting|stings|nausea|nauseous|sick|vomit\w*|diarrh\w*|"
    r"constipat\w*|headaches?|migraines?|toothache|earache|sore throat|runny nose|blocked nose|congest\w*|wart\w*|"
    r"verruca\w*|athlete'?s foot|dandruff|acne|spots? on (?:my|your|his|her|their) (?:face|chin|nose|forehead|back|skin)|pimples?|eczema|hay ?fever|allerg\w*|insomnia|cramps?|dizz\w*|"
    r"infect\w*|symptoms?|home remed\w*|ingrown\w*|chapped|dry eyes?|pink ?eye|conjunctivitis|heartburn|indigestion|"
    r"bloat\w*|hangover|hiccups?|nosebleeds?|shin splints|stiff neck|bad back|back pain|splinter)\b")
HEALTH_STEPS = ("I don't have detailed notes on that, but these are safe general steps for most minor complaints:\n\n"
                "- Rest, keep warm and drink enough water; keep the area clean and avoid picking, squeezing or "
                "scratching it.\n"
                "- A pharmacist can look at it or talk it through and suggest an over-the-counter treatment, with no "
                "appointment needed.\n"
                "- See a GP if it isn't getting better after a few days or a week, keeps coming back, or worries you; get "
                "urgent help for severe pain, high fever, trouble breathing, or if it spreads fast.")
GENERAL_STEPS = {
    'choose': ("Weigh it on the facts you already have:\n\n"
               "- Rule out any option a stated fact makes impossible or impractical.\n"
               "- Compare what's left on cost, time and effort, and on how often you'll need it.\n"
               "- If it's still close, pick the option that's easier to undo or change later."),
    'suggest': ("A good way to come up with options:\n\n"
                "- Start from what you already have and the limits you mentioned.\n"
                "- Pick ideas that are quick to start and need little preparation.\n"
                "- Keep two or three that are clearly different from each other, then try the easiest first."),
    'write': ("A simple shape that works for most short messages:\n\n"
              "- Open with the main point or a thank-you in the first sentence.\n"
              "- Give one line of reason or detail, without over-explaining.\n"
              "- End warmly, with the next step or a kind wish."),
    'plan': ("A simple way to plan it:\n\n"
             "- Write down the fixed points first: date, time, people, budget and any limits.\n"
             "- Split it into a few steps and give each one a rough time.\n"
             "- Do the step with the earliest deadline or longest lead time first."),
    'fix': ("A careful way to approach it:\n\n"
            "- Pin down exactly what happens, when, and where it starts.\n"
            "- Check the simple causes first: dirt or debris, something loose, worn or out of line.\n"
            "- Change one thing at a time and test again before replacing anything."),
    'remove': ("A safe general order for getting something off a surface or fabric:\n\n"
               "- Lift off as much as you can first without spreading it: let it dry or harden if needed, then scrape or "
               "blot gently.\n"
               "- Test any treatment on a hidden spot, and check the care label for fabrics.\n"
               "- Treat what's left with the mildest method that suits the material, then rinse or wash as usual."),
    'find': ("A careful search usually works:\n\n"
             "- Stop moving around the area and start from where you last had it.\n"
             "- Use good light at a low angle, and search in small sections rather than all over.\n"
             "- Check edges, folds, under things and anywhere it could have rolled or dropped."),
    'explain': ("I'm not sure of the exact reason, so I won't guess at the details. It usually helps to notice when it "
                "happens and what changes it: temperature, time, moisture or how it's used often explain everyday effects."),
    'howto': ("I don't have tested steps for this exact case, so here is a general way to work it out:\n\n"
              "- Be clear about the result you want and what usually gets in the way of it.\n"
              "- Change the one thing most likely to matter first, and try it a few times before adding more.\n"
              "- Keep what works, drop what doesn't, and ask someone who does it often for their routine."),
    'mechanism': ("I don't have checked details on how this works or how it's done, so I won't guess at the specifics. "
                  "A reliable source on it would be a guide or article from people who do it or study it."),
    'check': "I can't say that reliably without a source, so I won't guess.",
    'compare': ("I don't have checked facts on these, so I won't guess at the differences. Comparing them usually "
                "comes down to:\n\n"
                "- What each one is made from, or how it's made.\n"
                "- How it behaves, tastes or works in use.\n"
                "- When you'd pick one over the other, and what each costs."),
}
# "How do you keep granola chunky?" asks for a method, not a reason: no reason template for it
HOW_TASK = re.compile(r"(?i)^\s*(?:(?:if|when)\b[^?]{0,60},\s*)?how (?:do|can|should|would) (?:you|i|we|one)\b|^\s*how to\b")
# The kind of question decides which general answer fits, not the verbs inside it: "How do luthiers REPAIR a soundboard?"
# and "How do pearls form?" ask how something works or is done by others (not a repair to make or a choice to weigh);
# "What causes...", "What happens when..." ask for a mechanism; "Can woodpeckers really...?" asks yes or no;
# "What's the difference between..." asks for a comparison; "What's the best way to..." asks how to do it.
HOW_OTHERS = re.compile(r"(?i)^\s*how (?:do|does|did|can|could|is|are|was|were|would|might)\s+(?!(?:i|you|we|one|u|my|our|your)\b)")
WHAT_MECHANISM = re.compile(r"(?i)^\s*what(?:'s|’s| is| are| was)?\s+(?:actually\s+)?(?:causes?|caused|makes?|made|happens?|happened|"
                            r"happening|keeps?|kept|is going on|goes on|lets?|allows?|drives?|triggers?)\b|"
                            r"^\s*what (?:was|were) (?:life|it) (?:\w+ )?like\b|^\s*what(?:'s|’s| is| was) the (?:purpose|point|reason|origin)\b")
YES_NO = re.compile(r"(?i)^\s*(?:can|could|is|are|was|were|does|do|did|will|would|has|have)\s+(?!(?:i|we|my|our)\b)")
COMPARE = re.compile(r"(?i)^\s*what(?:'s|’s| is| are)\s+(?:the|a)\s+(?:real\s+|main\s+|actual\s+)?differences?\b|\bdifference between\b")
WAY_TO = re.compile(r"(?i)^\s*what(?:'s|’s| is| are)\s+(?:the|a|an|one|some)\s+(?:[\w-]+[ ,]+){0,3}?(?:way|ways|trick|tricks|secret|"
                    r"method|rule|approach)\s+(?:to|for|of)\b")


def question_kind(text):
    """'mechanism', 'check', 'compare' or 'howto' when the shape of the question settles what a general answer should
    be, else None."""
    t = text.strip()
    if COMPARE.search(t):
        return 'compare'
    if HOW_OTHERS.match(t) or WHAT_MECHANISM.match(t):
        return 'mechanism'
    if WAY_TO.match(t) or HOW_TASK.match(t):
        return 'howto'                                 # "How do I keep cut flowers fresh longer?": a method, never options
    if YES_NO.match(t) or FACT_ASK.match(t) or AMOUNT_ASK.match(t):
        return 'check'
    return None


# "How long can cooked chicken stay in the fridge?", "What's a healthy resting heart rate?": a figure to look up
AMOUNT_ASK = re.compile(r"(?i)^\s*(?:how (?:long|much|many|often|far|hot|cold|big|old|soon)\b|what(?:'s|’s| is| are)\s+(?:a\s+|the\s+)?"
                        r"(?:normal|healthy|average|typical|safe|good|usual|recommended)\s+\w+)")


# "What's the oldest living tree on Earth?", "Which whale holds the record?": a fact to look up, not options to weigh
FACT_ASK = re.compile(r"(?i)^\s*(?:what(?:'s|’s| is| was| are| were)\s+the\s+(?:[\w-]+\s+)?(?:\w+est|most|least|first|last|only|"
                      r"record|largest|biggest|tallest|deepest|oldest)\b|which\s+\w+\s+(?:is|was|holds?|has|had)\b)")
QUESTION = {
    'find': "Where did you last have it, and what's the surface like?",
    'order': "How many parts or pieces are involved?",
    'remove': "What is the material, and what does the care label say?",
    'fix': "What exactly happens, and when did it start?",
    'choose': "What matters most to you here: cost, time or effort?",
    'suggest': "Who is it for, and are there any limits I should know about?",
    'write': "Who is it for, and how formal should it sound?",
    'plan': "What's the date, how many people, and is there a budget?",
    'explain': "Where did you notice it, and what were the conditions?",
    'howto': "What have you tried so far, and what happens when you do?",
    'mechanism': "Which part of it would you like to dig into?",
    'check': "What made you wonder about it, or where did you come across it?",
    'compare': "What will you use them for, so I can say which matters most?",
}

SUBSTANCE = re.compile(r"(?i)\b(?:stains?|marks?|spill\w*|grease|greasy|ink|wax|gum|paint|mould|mold|limescale|rust|"
                       r"residue|glue|blood|wine|sticker|fabric|carpet|clothes|shirt|sofa|upholstery|dye|tea|coffee|oil|"
                       r"scuffs?|scratch\w*|smell\w*|odou?r\w*|dirt|mud|soot|hair dye|lipstick|sweat|yellow\w*)\b")


def _question(frame, last):
    """The clarifying question for the request: "get rid of" a cold bedroom or a wasp nest is a fix, not a stain."""
    action = frame.action
    if action == 'remove' and not SUBSTANCE.search(last):
        action = 'fix'
    return QUESTION.get(action, "Could you tell me a bit more about your situation?")


REVISION = re.compile(r"^\s*(?:(?:no|without|only|just|actually|instead|but|and|also|make it|make them|change|keep it|"
                      r"swap|drop|remove|add|less|more|under|cheaper|shorter|longer)\b|(?:i|we) (?:don't|do not|can't|cannot|"
                      r"only|haven't|have no|work|prefer)\b|(?:i|we)'d (?:rather|prefer)\b|i'd like it\b|"
                      r"(?:they're|they are|she's|he's|it's|it is) only\b|(?:it|they|that) (?:needs?|has|have) to\b|"
                      r"(?:they're|they are|she's|he's|the kids are|my kids are) (?:aged |ages )?(?:\d{1,2}|one|two|three|"
                      r"four|five|six|seven|eight|nine|ten|eleven|twelve|toddlers|teenagers|teens)\b|"
                      r"(?:they're|they are|the kids are) (?:both |all )?(?:under|over|aged|about) \w+|"
                      r"(?:i'm|i am) (?:cooking|shopping|buying|eating|living|travelling|traveling) (?:for|on|with|alone)\b|"
                      r"(?:i'm|i am) (?:on my own|alone|single|vegetarian|vegan)\b|"
                      r"(?:i'm|i am|we're|we are) on an? (?:tight |small |low |limited |strict |shoestring )?budget\b|"
                      r"(?:he|she) (?:loves|likes|is into|enjoys)\b)|"
                      r"\bdoes that change\b", re.I)
WEAK_FOR_REVISION = re.compile(r"dialogue-plan-clarify|conversation-card-clarify|followup-clarify|followup-noted|"
                               r"memory-talk-noted|plus-talk|general-answer-statement|talk-unsure|guard-unsure|"
                               r"team-last-resort|personal-noted|request-clarify|detail-focus|^chat/general$")


def revision_request(messages, answer):
    """The earlier request with a short revision added ("Suggest three dinners. No meat."), when the revision only got
    a clarification or an acknowledgement; otherwise None."""
    users = [m['content'] for m in messages if m.get('role') == 'user']
    route = str(answer.get('route', ''))
    # a correction that only says "Got it: Saturday. I've updated that." without showing anything counts as no answer
    said = str(answer.get('response', ''))
    bare = (route.endswith('followup-correction') and len(said) < 80
            and bool(re.match(r"(?i)\s*got it\b", said)) and not re.search(r"\d", said))
    if len(users) < 2:
        return None
    last = users[-1].strip()
    if len(last) > 140 or not REVISION.search(last):
        return None
    start = next((i for i in range(len(users) - 2, -1, -1) if REQUEST.search(users[i]) and not REVISION.search(users[i])), None)
    if start is None:
        return None
    # a reply to the revision about neither it nor the earlier request ("Make them vegetarian" -> advice on cooking
    # for a vegetarian guest) is no better than an acknowledgement
    unrelated = len(last.split()) <= 8 and PASSAGE.search(route) and not _about_request(users[start], said)
    if not (WEAK_FOR_REVISION.search(route) or bare or unrelated):
        return None
    revisions = [u.strip() for u in users[start + 1:] if REVISION.search(u) and len(u) <= 140]
    head = users[start].strip()
    head = head if head[-1:] in '.!?' else head + '.'
    return ' '.join([head] + [r if r[-1:] in '.!?' else r + '.' for r in revisions])


def echoes(merged, reply):
    """True when a reply only pastes the revision text in ("Hi Thursday, ... Change the day to Thursday.")."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", merged)[1:] if len(p.strip()) > 8]
    low = reply.lower()
    return any(p.lower()[:14] in low for p in parts)


DAYS = r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|tomorrow|tonight"


def change_in_previous(messages):
    """"Change the day to Thursday" / "make it 3pm instead": the previous reply with that one value changed, or None."""
    users = [m['content'] for m in messages if m.get('role') == 'user']
    prev = next((m['content'] for m in reversed(messages[:-1]) if m.get('role') == 'assistant'), '')
    if len(users) < 2 or not prev:
        return None
    last = users[-1]
    if not re.search(r"\b(?:change|move|switch|make)\b", last, re.I):
        return None
    out, day = prev, None
    # "Make it Thursday at 6pm": the day and the time are both changed, each where the previous reply had one
    m = re.search(rf"\b(?:change|move|switch|make)\b.{{0,25}}?\b(?:to|it|on)\s+({DAYS})\b", last, re.I)
    if m:
        new = m.group(1)
        olds = re.findall(rf"\b({DAYS})\b", prev, re.I)
        if olds and olds[0].lower() != new.lower():
            day = new.capitalize() if olds[0][0].isupper() else new.lower()
            out = re.sub(rf"\b{olds[0]}\b", day, out)
    t = re.search(r"\b(\d{1,2}(?::\d{2})?\s*(?:am|pm))\b", last, re.I)
    if t and re.search(r"\b(?:change|move|make)\b.{0,40}?\b(?:to|it|at)\b", last, re.I):
        olds = re.findall(r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b", out, re.I)
        if olds:
            out = out.replace(olds[0], t.group(1))
        else:
            # no time said before: the new one goes after the day, in place of a loose time ("after work")
            anchor = re.search(rf"\b(?:{DAYS})\b(?:\s+(?:after work|evening|night|morning|afternoon|lunchtime))?", out, re.I)
            if anchor:
                d = re.match(rf"(?:{DAYS})", anchor.group(0), re.I).group(0)
                out = out[:anchor.start()] + f"{d} at {t.group(1)}" + out[anchor.end():]
    return out if out != prev else None


MEATS = r"meat|chicken|beef|pork|lamb|bacon|ham|sausages?|mince|turkey|steak|chorizo|salami|duck|fish|tuna|salmon|prawns?"


def apply_to_previous(messages):
    """A limit stated after a list ("No meat.", "without nuts"), applied to the list just given: the items that still
    fit, or a note that all of them already do. None when there is no list or nothing to apply."""
    users = [m['content'] for m in messages if m.get('role') == 'user']
    prev = next((m['content'] for m in reversed(messages[:-1]) if m.get('role') == 'assistant'), '')
    if len(users) < 2 or not prev:
        return None
    last = users[-1]
    if any(prev.startswith(s.split('\n')[0]) for s in GENERAL_STEPS.values()):
        return None                                    # general advice steps are not a list of suggestions to trim
    lines = prev.split('\n')
    items = [l for l in lines if ITEM.match(l)]
    if len(items) < 2:
        return None
    n = re.search(r"\b(?:make (?:it|them|that)|just|only|give me)\s+(\d+|one|two|three|four|five)\b", last, re.I)
    if n:
        want = int(n.group(1)) if n.group(1).isdigit() else WORD_NUMBER[n.group(1).lower()]
        if 0 < want < len(items):
            kept = [ITEM.sub('', l).strip() for l in items][:want]
            return f"Here {'is' if want == 1 else 'are'} {n.group(1).lower()}:\n\n" + '\n'.join(
                f'{i}. {k}' for i, k in enumerate(kept, 1))
    m = re.search(r"\b(?:no|without|not|avoid)\s+(?:any\s+)?([a-z]+)", last, re.I)
    if not m:
        return None
    word = m.group(1).lower()
    rx = MEATS if word in ('meat', 'meats') else re.escape(word.rstrip('s')) + r"s?"
    kept = [ITEM.sub('', l).strip() for l in items if not re.search(rf"\b(?:{rx})\b", l, re.I)]
    if not kept:
        return None
    if len(kept) == len(items):
        head = f"All of those already work with no {word}:"
    else:
        head = f"Here are the ones with no {word}:"
    return head + '\n\n' + '\n'.join(f'{i}. {k}' for i, k in enumerate(kept, 1))


def _area_points(messages, frame=None):
    """The closest area-level or topic knowledge CAEL has, as two or three points, or None."""
    last = next((m['content'] for m in reversed(messages) if m.get('role') == 'user'), '')
    practical = frame is not None and frame.action in ('find', 'remove', 'fix', 'order')
    try:
        if practical:
            raise LookupError                          # topic facts explain a topic; a practical task needs steps

        from . import topic_cards
        text, _ = topic_cards.answer(last)
        if text and not topic_cards.missing_procedure(last, text) and _shares_two(last, text):
            return text                                # a how-to needs steps, not facts about the topic; and a fact
            #                                            chosen by one shared word ("pot") is about something else
    except Exception:                                  # knowledge lookups must never break the chat
        pass
    try:
        from . import cards
        turns = [m['content'] for m in messages if m.get('role') == 'user'][-3:]
        card = cards.find(turns)
        if card is not None:
            from . import general_answer
            points = general_answer.relevant_first(card.points, turns, card)[:3]
            text = "Here's what generally helps:\n\n" + '\n'.join(f'- {p}' for p in points)
            # a specific card matched its own signals (its thing and what is wrong with it) and is written in its own
            # words ("draughts" for "drafty"); a broad card was chosen by the area alone and must share the request's words
            if (card.generic or card.fallback) and not _shares_two(last, text):
                return None
            _area_points.specific = not (card.generic or card.fallback or card.broad)
            return text
    except Exception:
        pass
    return None


def _lead_fits(question, known):
    """An encyclopedia lead may stand in only when its title names the head of what is asked about: "Home" is not
    the subject of "How do home cooks make fresh paneer", nor "Space" of "How do space probes catch comet dust"
    (ask_parts.py reads the doer, the action and the thing acted on)."""
    try:
        from . import ask_parts, web_explain
        parts = ask_parts.read(question)
    except Exception:
        return True
    if not known or not parts or not parts.get('topic'):
        return True
    title = {web_explain._stem(w) for w in re.findall(r"[a-z][a-z'-]+", re.sub(r"\s*\(.*", '', known[0]).lower())}
    return web_explain._stem(parts['topic'][-1]) in title


def general(messages, frame):
    """The most useful general answer CAEL has for this request, ending with one clarifying question."""
    last = next((m['content'] for m in reversed(messages) if m.get('role') == 'user'), '')
    try:
        from . import ways_lists
        ways = ways_lists.answer(last)
        if ways and (bare := _without_limits(last)) and not ways_lists.answer(bare):
            ways = None                                # found from a limit clause ("while my roommate sleeps"), not
            #                                            from what is asked for (practising rhythm)
    except Exception:                                  # a list builder must never break the chat
        ways = None
    if ways and not _against_request(last, ways):
        return ways                                    # "Suggest three ways to make a hotel room feel cosy": the ways
    try:
        from . import polite_lines
        said = polite_lines.answer(last)
    except Exception:
        said = None
    if said:
        return said                                    # "How do I politely decline ...": how, then the words
    if frame.action == 'explain' and HOW_TASK.search(last):
        frame.action = 'howto'
    kind = None if re.match(r"(?i)\s*(?:why|how come)\b", last) else question_kind(last)
    if kind in ('mechanism', 'check', 'compare'):
        # the shape of the question decides the answer, not the verbs inside it ("How do luthiers REPAIR...")
        frame.action = kind
        known = None
        if kind != 'compare':
            try:
                from . import why_search
                known = why_search.local_lead(last)
            except Exception:
                known = None
        if known and not _lead_fits(last, known):
            known = None
        if known:
            opening = ("I can't say that reliably without a source, so I won't guess." if kind == 'check'
                       else "I can't give you the exact cause without a source, so I won't guess."
                       if re.match(r"(?i)\s*what\W*\w*\s*(?:caus|made|make)", last)
                       else "I can't give you the details of how it works without a source, so I won't guess.")
            return (f"{opening} What I do know: {known[1]} (from Wikipedia's article \"{known[0]}\")\n\n"
                    f"{QUESTION[kind]}")
        return GENERAL_STEPS[kind] + f"\n\nTo make this more specific: {QUESTION[kind]}"
    if frame.action == 'write' and not frame.to_person and (kind == 'howto' or HOW_TASK.search(last)):
        frame.action = 'howto'                         # "How do you protect work hours when every Slack MESSAGE...": not a note
    elif kind == 'howto' and frame.action in (None, 'suggest', 'choose', 'explain'):
        frame.action = 'howto'                         # "What's the best way to keep a dog calm...": a method, not options
    if frame.action == 'explain':
        try:
            from . import why_search
            known = why_search.local_lead(last)
        except Exception:
            known = None
        if known and not _lead_fits(last, known):
            known = None
        if known:
            # No source for the reason itself: say so, and give what CAEL does know about the subject
            return (f"I can't give you the exact reason without a source, so I won't guess. What I do know: {known[1]} "
                    f"(from Wikipedia's article \"{known[0]}\")\n\nWhich part would you like to dig into?")
    body = compose(messages, frame)
    if body is not None and len(re.findall(r"[A-Za-z]+", body)) < 6:
        body = None                                    # a fragment ("Turn for air.") is not an answer
    if body is not None and len(body) < 200 and unrelated(last, body, strict=True):
        # only a single stored fact: a composed method is built around the request's own objects
        body = None                                    # "Actors cheat out" for facing a desk toward a window
    if body is None or problem(frame, body) or misses_head(last, body):
        _area_points.specific = False
        body = _area_points(messages, frame)
        if body and len(re.findall(r"[A-Za-z]+", body)) < 6:
            body = None                                # a fragment ("Turn for air.") is not an answer
        nouns = _nouns(last)
        if body and not _area_points.specific and unrelated(last, body, strict=True):
            body = None                                # coffee brewing for "wrap up a coffee chat"
        if body and misses_head(last, body):
            body = None                                # "my dog jumping at the door" is not about static "jumps"
        if body and _area_points.specific and not (frame.action and problem(frame, body))                 and not _against_request(last, body):
            # a specific card matched on its own signals (its thing and what is wrong with it) and speaks in its own
            # words ("cool the skin" for "sunburn"): it is about the request even without repeating its nouns
            question = _question(frame, last)
            return body.rstrip() + f"\n\nTo make this more specific: {question}"
        # stored points must name something the request names; _area_points has already required topic facts and
        # broad cards to share the thing and the job ("a pot boiling over" is not "mint grown in its own pot")
        if body and (problem(frame, body) or not nouns or not any(_mentions(body, n) for n in nouns)):
            body = None
    if body is None and frame.action in (None, 'suggest', 'fix') and HEALTH_ASK.search(last):
        # "What should I do about a stye?": a health complaint CAEL has no notes on gets safe self-care steps and when
        # to get help, never "ways to come up with options"
        return HEALTH_STEPS + "\n\nTo make this more specific: How long has it been going on, and how bad is it?"
    if body is not None and frame.action in (None, 'suggest') and _ASK_HEAD.match(last) \
            and not re.search(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+\S", body):
        body = None                                    # a request for options: one stored sentence about the place
        #                                                ("Children's activities ... are common") is not an option
    if body is not None and frame.action in (None, 'suggest', 'plan', 'howto') and _against_request(last, body):
        body = None                                    # about a limit instead of the subject, or needs what is missing
    if body is not None and '\n' not in body.strip() and len(body) < 200 and not _ASK_HEAD.match(last.strip()) \
            and any(_ask(s) for s in re.split(r"(?<=[.!?])\s+", last.strip())) \
            and (built := own_terms(last)) and '\n1. ' in built:
        body = None                                    # one stored fact (friction) for "How do I keep warm without
        #                                                the heating?": the ways built from the request's shape instead
    own = None
    if body is None and frame.action in (None, 'suggest', 'plan', 'howto'):
        body = own = own_terms(last)                   # the request's own subject and limits, not a method for options
    if body is None:
        body = GENERAL_STEPS.get(frame.action) or GENERAL_STEPS['plan' if frame.action == 'order' else 'suggest']
    question = _question(frame, last)
    if own and '\n1. ' in own:
        question = "Which one would you like worked out step by step?"
    elif own and '\n- ' in own:
        # its limits are already stated; ask for what is still missing, not "who is it for, any limits?"
        question = "What have you already tried, or ruled out?"
    return body.rstrip() + f"\n\nTo make this more specific: {question}"


_MONEY = r"[£$€]?\s?(\d[\d,]*(?:\.\d+)?)\s*(?:pounds|dollars|euros|quid|bucks)?"
_REPAIR = re.compile(rf"\b(?:repair\w*|fix\w*|mend\w*|service)\b[^.?!]{{0,60}}?\b(?:for|costs?|at|of)\s+(?:about\s+)?{_MONEY}",
                     re.I)
_NEW = re.compile(rf"\b(?:buy|get|replace it with|a new|brand new|new one)\b[^.?!]{{0,40}}?\b(?:for|costs?|at|of)\s+"
                  rf"(?:about\s+)?{_MONEY}", re.I)
_AGE = re.compile(r"\b(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+years?\s+old\b", re.I)


_MODES = r"bus|coach|taxi|cab|uber|train|tube|tram|metro|drive|car|walk|cycle|bike|ferry|flight|plane"
_LEG = re.compile(rf"\b(?P<mode>{_MODES})\b[^.?!]{{0,40}}?(?:£|\$|€)?(?P<cost>\d+(?:\.\d+)?)\s*(?:pounds|dollars|euros|quid)?"
                  rf"[^.?!]{{0,30}}?\b(?P<mins>\d+)\s*(?:minutes?|mins?)\b", re.I)
_STAKES = re.compile(r"\b(?:interview|appointment|exam|flight|wedding|funeral|meeting|first day|court|hospital|train to catch)\b", re.I)


def cheaper_or_quicker(text):
    """A decision between two ways of getting somewhere, each with a cost and a time ("the bus for 2 pounds that takes
    40 minutes, or a taxi for 15 pounds that takes 15 minutes"), from the person's numbers. None if not that shape."""
    legs = [(m['mode'].lower(), float(m['cost']), int(m['mins'])) for m in _LEG.finditer(text)]
    if len(legs) != 2 or legs[0][0] == legs[1][0] or not re.search(r"\b(?:or|vs|versus|which)\b", text, re.I):
        return None
    (a, ca, ta), (b, cb, tb) = sorted(legs, key=lambda x: x[1])
    go = lambda m: {'drive': 'drive', 'car': 'drive', 'walk': 'walk', 'cycle': 'cycle', 'bike': 'cycle'}.get(m, f'take the {m}')
    the = lambda m: {'drive': 'driving', 'car': 'driving', 'walk': 'walking', 'cycle': 'cycling', 'bike': 'cycling'}.get(m, f'the {m}')
    if ca == cb or ta <= tb:
        cheap = a if ca < cb else b
        return f"I'd {go(cheap)}: it's cheaper and no slower." if ta <= tb else None
    extra, saved = cb - ca, ta - tb
    sign = (re.search(r"[£$€]", text) or [None])[0] or ''
    money = lambda v: f"{sign}{v:g}" if sign else f"{v:g} {'pound' if re.search(r'pound', text, re.I) else ''}".rstrip() + (
        's' if re.search(r'pound', text, re.I) and v != 1 else '')
    if _STAKES.search(text):
        return (f"I'd {go(a)} and leave early enough to arrive 20 to 30 minutes before you need to be there. "
                f"It saves you {money(extra)}, and the extra {saved} minutes don't matter if you set off in good time. "
                f"{go(b)[0].upper() + go(b)[1:]} instead if you're short of time or {the(a)} is often late, because being late "
                f"for something important costs more than {money(extra)}.")
    per_hour = extra / saved * 60
    if per_hour <= 20:
        return (f"I'd {go(b)}: it costs {money(extra)} more but saves {saved} minutes, about {money(round(per_hour, 2))} "
                f"an hour of your time, which is usually worth it. If money is tight, {the(a)} gets you there too.")
    return (f"I'd {go(a)}: {the(b)} saves {saved} minutes but costs {money(extra)} more (about {money(round(per_hour))} "
            f"for every hour saved). {go(b)[0].upper() + go(b)[1:]} only if you're short of time.")


def repair_or_replace(text):
    """A decision for "repair it for X or buy new for Y": a common rule of thumb is to repair when the repair costs
    under about half of replacing, and to lean towards replacing as the thing gets old. Uses the person's numbers."""
    if not re.search(r"\b(?:or|vs|versus)\b", text, re.I):
        return None
    r, n = _REPAIR.search(text), _NEW.search(text)
    if not r or not n:
        return None
    repair, new = float(r[1].replace(',', '')), float(n[1].replace(',', ''))
    if not 0 < repair < new * 3 or new <= 0:
        return None
    age = _AGE.search(text)
    years = None
    if age:
        a = age[1].lower()
        years = int(a) if a.isdigit() else dict(WORD_NUMBER, eleven=11, twelve=12).get(a)
    share = repair / new
    cost = '£' if re.search(r"£|pound|quid", text, re.I) else '$' if re.search(r"\$|dollar|buck", text, re.I) else         '€' if re.search(r"€|euro", text, re.I) else ''
    show = lambda v: f"{cost}{v:,.0f}"
    part = 'well under a quarter' if share < 0.2 else 'about a quarter' if share < 0.3 else 'about a third' if share < 0.4 else 'a bit under half' if share < 0.5 \
        else 'more than half'
    old = years is not None and years >= 8
    if share >= 0.5 or (old and share >= 0.4):
        lead = "I'd buy the new one."
        why = (f"The repair is {part} of the price of a new one ({show(repair)} against {show(new)}), and a common rule "
               f"of thumb is to replace when a repair costs more than about half of replacing"
               + (f", especially at {years} years old." if old else "."))
        after = "A newer model may also be cheaper to run and come with a warranty."
    else:
        lead = "I'd repair it."
        why = (f"The repair is {part} of the price of a new one ({show(repair)} against {show(new)}), and a common rule "
               f"of thumb is to repair when it costs less than about half of replacing.")
        after = (f"At {years} years old it's later in its life, so if another big part fails soon, replace it then "
                 f"rather than paying for a second repair." if old else
                 "Ask whether the repair comes with a guarantee, and check nothing else is worn while it's open.")
    return f"{lead} {why} {after}"


# stored advice for a whole class of problem (a schema, a pattern, a beginner list, a meal list, a stored passage): it
# can name the right thing and still do another job ("webcam" -> charging steps; "vitamins" -> vitamin facts for "how
# do I remember to take them"; "oven" -> oven cleaning for "bake evenly")
STORED = re.compile(r"^chat/(?:advice|advice-schema|advice-pattern|beginner|request-meal|topic-card|core-open|corpus|"
                    r"open-retrieval|threads)$")   # core-knowledge answers are written for their topic: the looser check
_GENERIC_ASK = {'help', 'helps', 'tip', 'tips', 'way', 'ways', 'easy', 'simple', 'quick', 'quickly', 'fast', 'good', 'best',
                'thing', 'things', 'make', 'keep', 'get', 'use', 'time', 'stop', 'start', 'without', 'suggest', 'three',
                'five', 'few', 'need', 'want', 'should', 'work', 'works', 'actually', 'really', 'great', 'little'}


def _shares_two(text, reply):
    """True when the reply, past a lead line that only names the topic, shares at least two content words with the
    request: the thing and something about what is wanted with it."""
    if len(reply) < 40:
        return True
    from . import general_answer as ga
    lead = re.match(r"[^\n]{0,90}:\s*\n", reply)
    body = reply[lead.end():] if lead else reply
    common = {ga.stem(w) for w in ga.STOP} | {ga.stem(w) for w in _GENERIC_ASK}
    split = lambda t: ga.norm(t.replace('-', ' '))   # "battery-saving" is about a battery
    return len((split(text) - common) & split(body)) >= 2


# "Suggest/recommend/give me/list (N) <items> that/to/for/while/... <what they are for>": the items part
ITEMS_ASKED = re.compile(r"(?is)\s*(?:please\s+)?(?:suggest|recommend|give me|list|name)\s+(.{3,80}?)"
                         r"(?=\s+(?:that|which|to|for|while|when|without|i|we|you|in|on|at|from|after|before|during)\b|[,.?!]|$)")


# routes that choose something stored because it shares a word with the request: "wind down my brain" -> wind and air
# pressure, "keep toddlers busy while waiting" -> waiting for exam results, "pizza dough snapping back" -> back stretches
WORD_PICKED = re.compile(r"^chat/(?:topic-card|core-knowledge|core-open|core-explain|corpus|open-retrieval|threads|thinking|"
                         r"explain|task-health|support|beginner|conversation-grounded-method|advice|advice-schema|"
                         r"advice-pattern|problem)$")


VERBISH = re.compile(r"(?i)^(?:detect|make|get|use|keep|have|take|feel|look|know|become|stay|sound|go|knead|hang|survive|build|grow|need|"
                     r"turn|form|work|change|create|produce|cause|remember|forget|lose|win|fly|swim|smell|taste|see|hear|sleep|eat|drink|"
                     r"move|stop|start|fall|rise|shine|glow|break|crack|burn|melt|freeze|float|sink|spin|travel|navigate|communicate|"
                     r"protect|kill|attract|avoid|prefer|hate|love|like|choose|decide|learn|recognize|recognise|predict|tell|"
                     r"spot|find|catch|hold|carry|steer|plant|time|hit|stay|keep|dry|wake)"
                     # the verb and its endings only: "flies", "turned", "swimming", never "FLYtraps" or "TURNips"
                     r"(?:s|es|e?d|\w?ing|ies|ied|e?n)?$")


STORED_LOOSE = re.compile(r"^chat/(?:general-answer(?!-worth)\S*|semantic-everyday|advice\S*)$")


def unrelated(text, reply, strict=False):
    """True when a stored reply was chosen by a common word: it names none of the question's rarer words (by word counts,
    why_search.rarity) and shares fewer than two of its content words at all."""
    try:
        from . import why_search as ws
    except Exception:
        return False
    if len(reply) < 20 or len(ws.content(text)) < 4:
        return False                                   # a short follow-up leans on the turns before it
    rare = {ws.stem(w) for w in ws.content(text) if ws.rarity(ws.stem(w)) >= 1.5}
    key = lambda s: s if len(s) >= 5 else s.rstrip('e')   # "edge"/"edges" stem apart ("edge", "edg"); "sweat" isn't "sweater"
    said = {key(ws.stem(w)) for w in ws.content(reply)}
    has = lambda stems: {s for s in stems if key(s) in said}
    if strict and bool(rare) and not has(rare) and len(reply) < 200:
        return True                                    # one stored fact ("Actors cheat out, angling towards...") that
        #                                                shares only everyday words ("toward", "facing") is not about it
    return bool(rare) and not has(rare) and len(has({ws.stem(w) for w in ws.content(text)})) < 2


def misses_subject(text, reply):
    """True when a why / how-does question got a reply that is not about its subject, or says nothing about what was
    asked: "Why does green tea give a calmer boost than espresso?" -> "Green tea: 70-80°C 2-3 min." The subject is the
    first content words after the lead; the rest is what the question says about it."""
    try:
        from . import why_search
        got = why_search.read(text)
    except Exception:
        return False
    if not got:
        return False
    words = got[1]
    stems = [why_search.stem(w) for w in words]
    said = {why_search.stem(w) for w in why_search.content(reply)}
    if re.match(r"(?i)(?:A good way to raise it with|A sensible way to sort out|What usually helps with your|To get rid of|"
                r"Here's what tends to help|A careful way to approach it|A safe general order)", reply.strip()):
        return True                                    # a fix-it template does not explain why something happens
    run, head = subject_nouns(words)
    head_stem = why_search.stem(head)
    told = {why_search.stem(w) for w in words if w not in run} & said      # something said about what was asked
    if head_stem in said and told:
        return False
    # An explanation may name the thing and the event in the words that define them: "Why does popcorn pop?" ->
    # "Each KERNEL holds water... the shell BURSTS" (popcorn: "kernels that burst when exposed to dry heat";
    # pop: "burst open with a sharp, explosive sound"). Definition words come from WordNet, rarer words only.
    # two of the subject's defining words, not one shared word ("sparklers" -> "burn" in a reply about candles)
    defined = _defined_by(head, 2, 'noun') & said
    named = head_stem in said or len(defined) >= 2
    if not told and len(defined) >= 2:
        told = defined                                 # the definition itself states the event ("kernels that burst")
    return not (named and told)


def _defined_by(word, n, pos=None):
    """Stems of the rarer words in the first n WordNet definitions and synonyms of a word."""
    try:
        from . import why_search
        found = dictionary.senses(word.lower())[0] or []
        if not found and word.lower().endswith('s'):
            found = dictionary.senses(word.lower()[:-1])[0] or []
    except Exception:
        return set()
    out = set()
    for s in [x for x in found if pos is None or x[0] == pos][:n]:
        text = s[1] + ' ' + ' '.join(s[3])
        out |= {why_search.stem(w) for w in why_search.content(text) if why_search.rarity(why_search.stem(w)) >= 1.1}
    return out - {why_search.stem(word)}


def subject_nouns(words):
    """The nouns of the phrase a question is about: "hot springs" in "why do hot springs smell...", "green tea" in "why
    does green tea give...". The phrase runs from the first content word until a word that can be a verb once a noun has
    been seen (WordNet senses, cael-dictionary-wn30)."""
    try:
        from . import dictionary
    except Exception:
        return words[:1], words[0]
    def senses(w):
        s = dictionary.senses(w.lower())[0] or []
        if (not s or s[0][0] != 'noun') and w.lower().endswith('s'):
            s = dictionary.senses(w.lower()[:-1])[0] or s     # "bats" -> "bat"
        return [x[0] for x in s]
    run, head = [], None
    for k, w in enumerate(words[:4]):
        s = senses(w)
        if not head and (s[:1] == ['adverb'] or re.search(r'(?i)ly$', w) and 'noun' not in s):
            continue                                   # "freshly ground black pepper": the adverb is not the subject
        if k and (VERBISH.match(w) or s[:1] == ['verb'] or head and s[:1] not in (['noun'], [])):
            break
        # after a plural head, a word that can be a verb is the verb: "volcanoes OOZE", "astronomers MEASURE"
        if head and re.search(r'(?i)[^s]s$', run[-1]) and 'verb' in s:
            break
        run.append(w)
        if not s or s[0] == 'noun' or 'noun' in s and not head and k == len(words[:4]) - 1:
            head = w                                   # the last noun of the phrase is its head ("recording STUDIOS")
        elif 'noun' in s and not head:
            head = w
    return run, head or words[0]


def misses_head(text, reply):
    """True when the request is a practical ask ("How do I ...", "If I can't ...", "Suggest ...") and the reply never
    mentions the thing it is about (its head nouns: "pizza dough" -> dough, "keep toddlers busy" -> toddlers)."""
    from . import cards
    if len(reply) < 12 or not cards.ASK_LEAD.match(text.strip()):
        return False
    nouns = [n for h in cards.ask_heads(text) for n in _nouns(h) if n not in VAGUE and n not in WORD_NUMBER and len(n) > 2]
    if not nouns:
        return False
    try:
        card = cards.find([text])
    except Exception:
        card = None
    if card is not None and any(p[:40] in reply for p in card.points) \
            and cards.names_head(card, cards._said(text), thing_only=True):
        return False                                   # the points of the card about the thing ("a hard, flat surface")
    asked = set(re.findall(r"[a-z]+", text.lower()))
    lead = re.split(r"[:\n]", reply, maxsplit=1)
    opening = set(re.findall(r"[a-z]+", lead[0].lower())) if len(lead) == 2 else set()
    # a word start names the thing ("draught" for "drafty"), but not a shorter word inside it ("SWEAT" is not "sweater")
    named = lambda t, ns: any(_mentions(t, n) or re.search(r'\b' + re.escape(n[:-1] if len(n) > 5 else n[:5]), t.lower())
                              for n in ns)
    if opening and len(opening & asked) >= 0.6 * min(len(opening), len(asked)):
        # an opening that repeats the request ("To get wax out of a carpet:") counts only when the body is about
        # something the request names too
        if named(lead[0], nouns) and named(lead[1], _nouns(text)):
            return False
        reply = lead[1]
    return not named(reply, nouns)


def head_card(messages):
    """The points of the card whose patterns name the head of the ask ("my homemade pizza dough" -> the pizza-dough
    card), or None."""
    turns = [m['content'] for m in messages if m.get('role') == 'user'][-3:]
    try:
        from . import cards, general_answer
        card = cards.find(turns)
    except Exception:
        return None
    if card is None or card.fallback or card.generic or card.broad \
            or not cards.names_head(card, cards._said(turns[-1]), thing_only=True):
        return None
    points = general_answer.relevant_first(card.points, turns, card)
    return dict(route='chat/goal-card', response="Here's what usually helps:\n\n" + '\n'.join(f'- {p}' for p in points),
                sources=[], details=f'goal check: card {card.id} names the thing asked about')


def _about_request(text, reply):
    """True when the reply mentions at least one thing the request names (not where it is, not vague words)."""
    if len(reply) < 40:
        return True
    located = {w for m in SETTING.finditer(text) for w in m.group(1).lower().split()}
    heads = [n for n in _nouns(text) if n not in located and n not in VAGUE and n not in WORD_NUMBER]
    items = ITEMS_ASKED.match(text)
    if items:
        # "Suggest five marinades that work on any vegetable": the reply must name the marinades, not only the thing
        # they are for ("radishes" are a vegetable, but growing them is not a marinade)
        named = set(re.findall(r"[a-z]+", items.group(1).lower()))
        heads = [h for h in heads if h in named] or heads
    if not heads:
        # no noun found ("tell a friend I'm not up for going out without sounding flaky"): the reply must still share
        # some word of substance with the request, or it was chosen for something else
        heads = [w for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in understand.STOP and w not in VAGUE
                 and w not in WORD_NUMBER and w not in located]
        if not heads:
            return True
    # "If you want to keep your kids busy on a long car journey, ...": an opening that repeats the request
    # doesn't make the rest of the reply about it
    asked = set(re.findall(r"[a-z]+", text.lower()))
    lead = re.split(r"[:\n]", reply, maxsplit=1)
    opening = set(re.findall(r"[a-z]+", lead[0].lower())) if len(lead) == 2 else set()
    if opening and len(opening & asked) >= 0.6 * min(len(opening), len(asked)):
        reply = lead[1]
    low = reply.lower()
    return any(_mentions(reply, h) or h[:5] in low for h in heads)


# advice composed for a whole class of problem (schemas, patterns, the general answer): right in shape, but it can be
# about the wrong member of the class (car checks for a bike chain, noise steps for a blocked driveway)
GENERIC_ADVICE = re.compile(r"^chat/(?:advice|advice-schema|advice-pattern|counsel|general-answer-[\w-]+|semantic-everyday|"
                            r"core-knowledge|task-tips|everyday-operation|detail-[\w/-]+)$")


def card_instead(messages, answer):
    """A specific card's points, when the person named the card's subject and the generic advice shares almost
    nothing with what the card says about it. None to keep the answer."""
    route = str(answer.get('route', ''))
    if not GENERIC_ADVICE.match(route):
        return None
    turns = [m['content'] for m in messages if m.get('role') == 'user'][-3:]
    try:
        from . import cards, general_answer
        card = cards.find(turns)
    except Exception:
        return None
    if card is None or card.fallback or card.generic or card.broad or not card.needs or card.needs[0] is None:
        return None
    said = ' '.join(turns)
    if not card.needs[0].search(said) or not cards.fits(card, turns):
        return None                                    # matched by loose meaning only: not sure it is this thing
    reply = str(answer.get('response', ''))
    if any(p[:40] in reply for p in card.points):
        return None                                    # the reply already gives this card's points
    # a lead line that only repeats what was said ("Since you work nights, here's what fits better:", "A sensible way
    # to sort out your bike chain:") shows nothing about whether the advice is about it
    reply = re.sub(r"^(?:Since [^\n]{3,120}|[^\n]{0,60}\b(?:your|the) [^\n]{1,60}:)\s*\n+", '', reply.strip())
    asked = general_answer.norm(said)
    common = {general_answer.stem(w) for w in general_answer.STOP}
    # the reply speaks to more of the request than the card does ("keep cilantro and parsley crisp" -> a herb-storage
    # answer, not the knife-skills card that matched "onions"): keep it
    wanted = general_answer.norm(turns[-1]) - common - {general_answer.stem(w) for w in _GENERIC_ASK}
    in_reply = len(wanted & general_answer.norm(reply))
    if in_reply >= 2 and in_reply >= len(wanted & general_answer.norm(' '.join(card.points))):
        return None
    knows = general_answer.norm(' '.join(card.points)) - asked - common
    shared = (general_answer.norm(reply) - asked - common) & knows
    echo = route.startswith('chat/detail-') or route == 'chat/core-knowledge'
    # generic method text shares chance words with any card ("side", "track", "rub"); it covers the card only when it
    # also names the thing or something the request asked about
    # (the card's own first signal may be a verb like "practise": it is the person's word for the thing that counts)
    first = card.needs[0].search(said)
    names_it = bool(in_reply or (first and re.search(r'\b' + re.escape(first.group(0).lower()), reply.lower())))
    doing = wanted - {general_answer.stem(m.group(0).lower()) for m in card.needs[0].finditer(said)} \
        - common - {general_answer.stem(w) for w in ('best', 'way', 'good', 'easiest', 'quickest')}
    if route == 'chat/everyday-operation':
        # a worked procedure for the person's own task ("pack framed prints", "start the essay") stays; only a fault in
        # a thing that the procedure never names gives way to the card about that thing ("a sticking sash window")
        try:
            fixing = read(messages).action == 'fix'
        except Exception:
            fixing = False
        if names_it or not fixing and len(wanted) < 2:
            return None                                # a procedure that never names the asked thing ("choose one small
                                                       # example" for learning the guitar) gives way to the card
    if len(shared) >= 3 and (card.needs[0].search(reply) if echo else names_it) and (not doing or doing & general_answer.norm(reply)):
        return None                                    # the advice already covers what the card knows, about this thing
    if echo:
        # the first need is not always the thing (food.substitutes starts with "without|instead of"): a stored answer
        # that names any thing the person asked about, that the card also needs, is about it ("peel boiled eggs
        # without tearing" -> the boiled-egg answer, not egg substitutes)
        named = {general_answer.stem(m.group(0).lower()) for n in card.needs if n is not None
                 for m in n.finditer(said)} - common
        # ... and that also does what was asked with it: "how a microwave heats food" names the microwave but says
        # nothing about cleaning one
        if named & (general_answer.norm(reply) - common) - {'without', 'instead', 'replace', 'swap'} and \
                (not doing or doing & general_answer.norm(reply)):
            return None
    points = general_answer.relevant_first(card.points, turns, card)
    # a card that covers several things, one per labelled point ("Smells: ...", "Tumble dryer taking ages: ..."):
    # only the points whose label is about what was asked
    labels = [re.match(r"([A-Z][^:.]{2,40}):\s", p) for p in points]
    if sum(1 for m in labels if m) >= 3:
        fit = [p for p, m in zip(points, labels) if m and general_answer.norm(m[1]) & (asked - common)]
        if fit:
            points = fit
    n = re.search(r"\b(two|three|four|five|[2-5])\b(?=\s+(?:\w+\s+){0,3}(?:ways?|things?|tips?|ideas?|steps?|options?))",
                  turns[-1], re.I)
    if n:
        points = points[:{'two': 2, 'three': 3, 'four': 4, 'five': 5}.get(n[1].lower()) or int(n[1])]
    try:
        frame = read(messages)
    except Exception:
        frame = None
    if frame is not None and frame.action == 'choose' and frame.objects and problem(frame, ' '.join(points)):
        return None                                    # "a cat or a dog for a small flat": a card about the flat isn't the choice
    return dict(route='chat/goal-card', response="Here's what usually helps:\n\n" + '\n'.join(f'- {p}' for p in points),
                sources=[], replaced_route=route,
                details=f'goal check: generic advice missed what card {card.id} knows about the thing named')


REQUESTISH = re.compile(r"(?i)^\s*(?:please\b|can you|could you|would you|will you|help|tell me|show me|give me|let's|"
                        r"i (?:need|want|would like|'d like) (?:to|you|some|a|an|help|advice|tips|ideas)|how (?:to|do|can|should)|"
                        r"what|which|where|when|who|why|is|are|do|does|should|any)\b")


DAY_NAMES = set('monday tuesday wednesday thursday friday saturday sunday january february march april may june july '
                'august september october november december'.split())


def remark(messages, frame, route=''):
    """A plain statement that asks for nothing ("My sister borrowed my blue scarf last week", "Thursday feels like
    Friday's exhausted older sibling"), whose draft reply was about something else: what they said, turned round, and
    one open question, instead of a method for coming up with options nobody asked for (owner chat set and VM test,
    8 December 2026). None for anything that asks."""
    users = [m.get('content', '') for m in messages if isinstance(m, dict) and m.get('role') == 'user']
    last = (users[-1] if users else '').strip()
    if frame.action is not None or not last or '?' in last or REQUESTISH.match(last) or len(last) > 220:
        return None
    if re.search(r"(?i)\b(?:ideas?|tips|advice|suggest\w*|recommend\w*|options|help me)\b", last):
        return None
    reported = _reported_fit(messages)
    if reported:
        return dict(route='chat/reported-choice', sources=[], replaced_route=route, response=reported,
                    details='reported choice: the facts checked against the stated limit, no pick made for someone else')
    from . import stated_limits
    told = stated_limits._turned(last).rstrip(' .!')
    if re.match(r"(?:Your|You|You're|You've|The|A|An|This|That|It|It's|They|Our|My|Some|There|Everyone|Nobody)\b|"
                r"[A-Z][a-z]+(?:ed|ing)\b", told):
        told = told[0].lower() + told[1:]              # names and days keep their capital
    elif re.match(r"[A-Z][a-z-]+\b", told):
        # a common word starts the sentence ("Snowstorms make...", "Ice water at 3 a.m.", "Been sitting..."): lower
        # case; a name ("Sarah moved") or a day or month keeps its capital
        try:
            from . import dictionary
            word = re.match(r"[A-Za-z-]+", told)[0]
            senses = dictionary.senses(word.lower())[0] or []
            # a dictionary word that is never written with a capital (WordNet keeps "Sarah", "Tom" capitalised)
            if senses and word.lower() not in DAY_NAMES and not any(word.capitalize() in s[3] for s in senses):
                told = told[0].lower() + told[1:]
        except Exception:
            pass
    # a remark without its subject gets one ("So you woke up naturally..."), unless the -ed word describes the noun
    # after it ("Rubberized handles on my tools turned sticky", "Used bookstores with staff notes are the best")
    described = re.match(r"[a-z]+ed [a-z]+s (?:on|in|with|at|from|of|are|were|turned|have|look|feel|get|keep)\b", told)
    if not described and re.match(r"[a-z]+ed\b|(?:woke|found|got|sent|left|made|took|ate|saw|heard|put|spent|went|came|"
                                  r"bought|brought|thought|forgot|broke|lost|ran|tried|wore|caught|knew|felt|kept|held|"
                                  r"hit|cut|meant|flew)\b", told):
        told = 'you ' + told                           # a remark without its subject: "So you woke up naturally..."
    return dict(route='chat/goal-remark', sources=[], replaced_route=route,
                response=f"So {told}. Is there something about it you'd like a hand with, or were you just telling me?",
                details='goal check: a statement that asks for nothing; the draft was about something else')


def _reported_fit(messages):
    """Someone else's choice that the user only reports ("My brother asked if he should pick Coreflex ($45) or Pulse
    ($29). His cap is $35."): check each option against the stated limit, but leave the pick to them."""
    try:
        from .request_clauses import compile_evidence
        evidence = compile_evidence(messages)
    except Exception:
        return None
    budget = evidence.limits.get('budget')
    if not evidence.reported_choice or budget is None or len(evidence.options) < 2:
        return None
    from decimal import Decimal
    limit = Decimal(str(budget))
    exclusive = bool(evidence.limits.get('cost_exclusive'))
    inside, outside = [], []
    for label, values in evidence.options.values():
        cost = values.get('cost')
        if cost is None:
            return None
        fits = cost < limit if exclusive else cost <= limit
        (inside if fits else outside).append(f"{label} (${cost:,})")
    parts = []
    if inside:
        parts.append(f"{' and '.join(inside)} {'is' if len(inside) == 1 else 'are'} within the ${limit:,} limit")
    if outside:
        parts.append(f"{' and '.join(outside)} {'is' if len(outside) == 1 else 'are'} over it")
    return ("From what you said, " + ', and '.join(parts) +
            ". It's their call; do you want help with anything else they should weigh?")


# what is worth keeping from a statement: a name, a place, a time or date, a booking, a diet, a preference, a count
# (a time or a day counts only with a plan: "booked table 12 for 7 pm", "dentist on Friday"; "trying not to think about
# alarms on Sunday" and "the 3 a.m. false alarms" are remarks, batch 5)
DAY = (r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|tonight|next (?:week|month)|this (?:weekend|week)|"
       r"\d{1,2}(?::\d\d)?\s*(?:am|pm|a\.m\.|p\.m\.|o'clock))")
KEEPABLE = re.compile(r"(?i)\b(?:my name|i(?:'m| am) called|call me|i live|we live|i work (?:at|as|in|for)|i study|"
                      r"i(?:'m| am) (?:from|based)|allergic|intoleran\w*|vegetarian|vegan|pescatarian|halal|kosher|"
                      r"gluten[- ]free|booked|booking|reservation|appointment|meeting|deadline|flight (?:is|at|on)|"
                      r"birthday|anniversary|my (?:dog|cat|wife|husband|partner|son|daughter)(?:'s)? (?:name|is called)|"
                      r"(?:table|room|seat|gate|flat|platform) (?:number )?\d+|"
                      r"(?:i(?:'m| am)|we(?:'re| are)|i'll|we'll|i have|we have|i've got|got) (?:\w+ ){0,5}(?:on|at|for|this|next) " + DAY + r")\b|"
                      r"\bmy favou?rite \w+ is\b|\bi prefer\b")
TROUBLE = re.compile(r"(?i)\b(?:keeps?|kept|always|never|won't|wouldn't|doesn't|didn't|can't|couldn't|isn't|aren't|turns? out|"
                     r"too (?:\w+)|broke\w*|broken|stuck|ruin\w*|soggy|spongy|burn\w*|mess\w*|fail\w*|leak\w*|stain\w*|"
                     r"smell\w*|hurts?|ache\w*|sore|annoy\w*|frustrat\w*|struggl\w*|hate|worse|problem|trouble|no matter)\b")


def noted_reply(messages, answer):
    """A plain statement echoed back as a note ("Got it: your pan-fried tofu always turns out spongy") is right only
    for something worth keeping (a name, a time, a booking, a diet). A problem gets a short acknowledgement and an
    offer of help; a remark gets what was said turned round and an open question (owner chat set, 8 December 2026:
    256 of 811 replies were such echoes). None when the echo is right or the reply is something else."""
    route = str(answer.get('route', '')) if isinstance(answer, dict) else ''
    said = str(answer.get('response', '')) if isinstance(answer, dict) else ''
    # the memory note ("Noted: on Sunday and actually felt rested. I'll remember that.") is the same echo
    if not (route == 'chat/followup-noted' and said.startswith('Got it: ')
            or route == 'chat/memory-talk-noted' and said.startswith('Noted: ')):
        return None
    users = [m.get('content', '') for m in messages if isinstance(m, dict) and m.get('role') == 'user']
    last = (users[-1] if users else '').strip()
    if not last or KEEPABLE.search(last):
        return None
    if TROUBLE.search(last):
        return dict(answer, route='chat/noted-problem', replaced_route='chat/followup-noted',
                    response="That sounds frustrating. Would you like a few things to try, or is there a detail "
                             "(when it started, what you've tried) that would help me narrow it down?")
    frame = Frame()
    return remark(messages, frame, 'chat/followup-noted')


# What a request asks for and the limits it sets, read from its shape: "Give me a way to practise rhythm | without
# making any noise", "Suggest a quiet activity | for a group of kids | in a library". Each limit opens with a
# preposition, and the preposition says what kind of limit it is.
_ASK_HEAD = re.compile(r"(?i)^\s*(?:please\s+|can you\s+|could you\s+)?(?:suggest|recommend|give me|list|name|think of|"
                       r"come up with|help me (?:find|pick|plan|think of|choose)|i need|what(?:'s| is) (?:a|an|one|some) good)\s+"
                       r"(?:me\s+)?(?P<rest>.+?)[.?!]*$")
_LIMIT = re.compile(r"(?i)\s+(?=(?:without|with no|instead of|rather than|other than|with|for|in|on|at|under|below|"
                    r"within|that|which|while|during|before|after|using)\b)")
# something the request has to do without, or wants replaced: "stay awake | without coffee", "snack on | instead of crisps"
_SWAP = r"without|with no|instead of|rather than|other than|in place of"
# a how/what question is a request too when it names something to do without ("How can I stay awake without coffee?")
_ASK_HOW = re.compile(r"(?i)^\s*(?:so\s+|and\s+)?(?:how (?:can|do|could|should|would|might) (?:i|we)|what (?:can|could|"
                      r"should|might|else can) (?:i|we)|what(?:'s| is) a (?:good )?way to)\s+(?P<rest>.+?)[.?!]*$")


def _ask(sentence):
    """The request in a sentence: 'Suggest ...', 'Recommend ...', or a how/what question with something to do without."""
    m = _ASK_HEAD.match(sentence or '')
    if m:
        return m
    m = _ASK_HOW.match(sentence or '')
    return m if m and _swapped(_parts(m['rest'])[1:]) else None


def _parts(rest):
    """The thing asked for and its limits; a preposition left on its own ("snack on", "turning the heating on") stays
    with the words before it."""
    parts = []
    for p in _LIMIT.split(rest.strip()):
        if parts and len(p.split()) == 1:
            parts[-1] += ' ' + p
        elif p.strip():
            parts.append(p)
    return parts or ['']
_RULE = (
    (r"without|with no", "work {0}"),
    (r"with", "work {0}"),
    (r"for", "suit {1}"),
    (r"in|on|at|while|during", "fit {0}"),
    (r"under|below|within", "stay {0}"),
    (r"that|which", "be one {0}"),
    (r"before|after", "fit {0}"),
    (r"using", "be done {0}"),
)


def _glosses(w, pos=None, n=3):
    try:
        from . import dictionary
        return [(s[1], s[5]) for s in dictionary.senses(w.lower(), pos)[0][:n]]
    except Exception:
        return []


def _time_unit(w):
    """'hour', 'minutes' (whose own first meaning is the notes of a meeting, so the singular is read too)."""
    forms = {w.lower(), re.sub(r"(?i)s$", '', w.lower())}
    return any('time unit' in h for f in forms for _, h in _glosses(f, 'noun', 3))


def _short_of(text):
    """What the request says it has to do without, read from meanings and sentence shape, never from a list of
    phrases: 'silently' (without speaking) or 'without noise' (a kind of sound) -> sound; 'nobody to talk to', 'by
    myself', 'alone' (lacking companions) -> partner; 'no budget' (a sum of money) or 'cheap' -> money; 'one hour'
    (a time unit) -> the time it has to fit."""
    from . import valence
    words = valence.WORD.findall(text or '')
    low = [w.lower() for w in words]
    short, span = set(), None
    for i, w in enumerate(low):
        negated = any(valence.NEGATION.match(x) or x == 'no' for x in low[max(0, i - 3):i])   # "without making any noise"
        if w in ('nobody', 'noone') or w == 'one' and i and low[i - 1] == 'no' \
                or w.endswith(('self', 'selves')) and i and low[i - 1] in ('by', 'on') \
                or w == 'own' and i > 1 and low[i - 2] == 'on':
            short.add('partner')                                       # a person who isn't there
        for gloss, hyper in _glosses(w, n=2):
            if re.search(r"(?i)\b(?:absence of sound|little or no sound|free of noise|without speaking|no sound|"
                         r"low volume|not made to sound)\b", gloss) or negated and ('sound' in hyper or
                                                                         re.match(r"(?i)sound\b", gloss)):
                short.add('sound')
            if re.search(r"(?i)\b(?:lacking companions?|isolated from others|unaccompanied)\b", gloss):
                short.add('partner')
            if negated and re.search(r"(?i)\b(?:money|fund|currency|expenditure|payment|price)\b", gloss + ' ' + ' '.join(hyper)) \
                    or re.search(r"(?i)\b(?:low in price|costing nothing|without (?:cost|charge))\b", gloss):
                short.add('money')
        follows = low[i + 1] if i + 1 < len(low) else ''
        if (not follows or valence.part(follows) != 'noun') and any(
                re.search(r"(?i)\bcosting nothing\b", g) for g, _ in _glosses(w, 'adjective', 3)):
            short.add('money')                         # "for free", "it has to be free"; not "free time"
        if _time_unit(w) and i and \
                (low[i - 1].isdigit() or valence.part(low[i - 1]) in ('noun', 'adjective') and
                 re.fullmatch(r"one|an?|two|three|four|five|ten|fifteen|twenty|thirty|forty|fifty|sixty|ninety|half",
                              low[i - 1])):
            span = f"{words[i - 1]} {words[i]}"
    return short, span


def _wants(thing, rest):
    """The kind of thing asked for, from meanings: practising a skill (a verb meaning rehearsal, repetition or
    getting better) and what follows it; or an activity (a noun meaning an activity, pastime or game) for a group
    (a noun meaning people or a person, in the plural or counted)."""
    from . import valence
    words = valence.WORD.findall(thing)
    for i, w in enumerate(words):
        if valence.part(w) == 'verb' and any(re.search(r"(?i)\b(?:rehearsal|repetition|systematic training|gain "
                                                       r"knowledge or skills|get better)\b", g)
                                             for g, _ in _glosses(w, 'verb', 3)):
            skill = ' '.join(x for x in words[i + 1:] if valence.part(x) != 'adverb')
            if skill:
                return 'practise', skill
    if any(valence.part(w) == 'noun' and any(re.search(r"(?i)\b(?:activity|amusement|pastime|game|relaxes|specific behavior)\b", g)
                                             for g, _ in _glosses(w, 'noun', 3)) for w in words):
        found = re.findall(r"[A-Za-z][A-Za-z'-]*|\d+", rest + ' ' + thing)
        for i, w in enumerate(found):
            counted = any(x.isdigit() or valence.part(x) == 'noun' and any(
                re.search(r"(?i)\b(?:cardinal number|number of entities)\b", g) for g, _ in _glosses(x, 'noun', 1))
                for x in found[max(0, i - 2):i])     # "six coworkers", "a group of teenagers"
            if _time_unit(w):
                continue                               # "ten minutes" counts time, not people
            if (w.lower().endswith('s') or w.lower() == 'people') and (counted or any(
                    re.search(r"(?i)\b(?:person|people|human beings|learner|associate)\b", g)
                    for g, _ in _glosses(w, 'noun', 4))):
                return 'group', w                      # "kids", "students", or any counted plural: "six coworkers"
    return None, None


_IDEAS = {
    ('practise', 'sound'): [
        "**Keep the movement, drop the sound**: tap it out on your leg or a cushion, or mouth it, so the timing and "
        "the motions still get trained while nothing is heard.",
        "**Do it in your head along with a recording on headphones**: follow every beat or word inwardly, then "
        "check where you drifted.",
        "**Swap ears for eyes**: follow something you can see instead of hear, such as a blinking light, a moving "
        "dot, or a written version you read along with."],
    ('practise', 'partner'): [
        "**Narrate out loud**: describe what you're doing or planning as you go, as if someone were listening.",
        "**Shadow a recording**: play a short clip of someone doing it well and copy it straight after them, a "
        "phrase at a time.",
        "**Record yourself for a minute**: play it back next to the original and pick one thing to fix next time.",
        "**Write a short back-and-forth, then perform both parts**: it makes you produce both the question and the "
        "answer."],
    ('practise', None): [
        "**Short and often**: ten focused minutes a day beats an hour once a week.",
        "**Copy a good example closely**: find someone doing it well and match one small part of it at a time.",
        "**Record yourself and compare**: you hear or see the gap far more clearly than while you're doing it."],
    ('group', 'sound'): [
        "**A pass-the-paper story**: each person writes one line, folds the paper over and passes it on; read the "
        "story together at the end.",
        "**A drawing guess**: one person draws a word with no letters, and the others write their guess down.",
        "**A clue trail on cards**: written clues that lead from one spot to the next, solved in pairs."],
    ('practise', 'partner-other'): [
        "**Copy a recording as your partner**: play a short clip of someone doing it well, then do the same part "
        "straight after them.",
        "**Record yourself for a minute**: play it back next to the original and pick one thing to fix next time.",
        "**Short and often**: ten focused minutes a day beats an hour once a week."],
    ('group', 'meet'): [
        "**A shared challenge against the clock**: split into pairs or small teams and give each the same small "
        "problem to solve together in a set time, then compare.",
        "**Two true, one made up**: each person says three things about themselves, and the others guess which one "
        "isn't true.",
        "**Find what you have in common**: in pairs, find three things you share that aren't obvious, then each "
        "pair tells the group one."],
    ('group', None): [
        "**A shared challenge against the clock**: give everyone the same small problem to solve together in a set "
        "time, such as listing as many things of one kind as you can in two minutes.",
        "**A drawing guess**: one person draws a word with no letters, and the others call out guesses.",
        "**A story round**: each person adds one sentence to a story, and the next one has to carry it on."],
}


def _stem(w):
    from . import general_answer as ga
    return ga.stem(ga.stem(w.lower()))


def _content(text):
    from . import general_answer as ga
    return {_stem(w) for w in re.findall(r"[A-Za-z]+", text or '') if len(w) > 2 and w.lower() not in ga.STOP}


def _near(a, b):
    """Two sets of stems that share a word or a five-letter start ("sweeten" and "sweetener", "drink" and "drinking")."""
    return any(x == y or len(x) >= 5 and len(y) >= 5 and x[:5] == y[:5] for x in a for y in b)


def _swapped(limits):
    """The thing the request has to do without or replace: the last word with a noun meaning in a 'without' or
    'instead of' limit ("without turning the heating on" -> heating)."""
    for lim in limits:
        m = re.match(rf"(?i)(?:{_SWAP})\s+(?P<y>.+?)(?:\s+(?:when|if|so|because|but|and|or)\b.*)?$", lim)
        if m and re.match(r"(?i)(?:it|them|him|her|me|you|us|this|that)\s+\w+", m['y']):
            continue                                   # "without it shrinking back": a happening, not a thing
        if m:
            nouns = [w for w in re.findall(r"[A-Za-z]+", m['y']) if _glosses(w, 'noun', 1)
                     and w.lower() not in ('turning', 'using', 'having', 'making', 'any', 'one')]
            if nouns:
                return nouns[-1]
    return None


def _kin(goal, y):
    """Other things of the same kind as y that serve the goal, from the dictionary: the meaning of y that the goal is
    about ("sweeten tea" -> sugar as a sweetener), then the other common things under the same heading (honey,
    syrup). Ones that share what makes y itself ("carbonated" for soda) are skipped, and when too few are left the
    heading above is used if the goal is about it too ("drink" -> beverages). Each comes with its own meaning."""
    try:
        from . import dictionary, valence
        connection = dictionary.db()
        ranked = {w: i for i, w in enumerate(dictionary.frequent()[:12000])}
    except Exception:
        return []
    if not connection or not y:
        return []
    want = _content(goal)
    senses = dictionary.senses(y.lower(), 'noun')[0][:4]
    sense = next((s for s in senses if s[5] and _near(want, _content(s[1]) | _content(' '.join(s[5])))), None)
    if not sense:
        return []
    own = _content(sense[1]) - _content(' '.join(sense[5]))
    skip = {w.lower() for w in sense[3]} | {y.lower()}
    picked, parent, done = [], sense[5][0], set()
    for level in range(2):
        for words, gloss, sid, hyper in connection.execute(
                'SELECT words, gloss, id, hypernyms FROM synset WHERE pos="noun" AND hypernyms LIKE ?', (f'%"{parent}"%',)):
            name = json.loads(words)[0]
            first = dictionary.senses(name, 'noun')[0]
            if sid == sense[7] or name.lower() in skip | done or ' ' in name or name not in ranked \
                    or not first or first[0][7] != sid or not level and _content(gloss) & own \
                    or any(valence.sentence(h)[0] < -0.1 for h in json.loads(hyper)) or valence.sentence(gloss)[0] < -0.1:
                continue                               # "potion" (poisonous), "alcohol" (a drug of abuse), "cola" (carbonated)
            done.add(name.lower())
            picked.append((ranked[name], name, gloss))
        if len(picked) >= 2 or level:
            break
        up = dictionary.senses(parent, 'noun')[0]
        above = dictionary.senses(up[0][5][0], 'noun')[0] if up and up[0][5] else []
        if not (above and _near(want, _content(up[0][5][0]) | _content(above[0][1]))):
            break                                      # "snack food" -> "dish" is no longer about snacking
        skip.add(parent.lower())
        parent = up[0][5][0]
    picked.sort()
    return [(n, g) for _, n, g in picked[:3]] if len(picked) >= 2 else []


# A state the request wants to keep or reach, read from the meanings of its words ("awake": not in a state of sleep;
# "warm": an agreeable degree of heat), and general ways to get there that need no particular thing.
_STATES = (
    ('awake', r"not in a state of sleep|completely conscious|stop sleeping|close observation"),
    ('warm', r"agreeable degree of heat|make warm|get warm"),
    ('cool', r"relief from heat|make cool|become cool"),
    ('asleep', r"periodic state of rest|(?<!not )in a state of sleep|fall asleep"),
)
_STATE_IDEAS = {
    'awake': [
        "**Move for a few minutes**: a brisk walk, a few flights of stairs or some star jumps lift your heart rate "
        "and clear the fog for a while.",
        "**Bright light and cooler air**: sit by a window or under a bright lamp, open a window, or splash cold water "
        "on your face.",
        "**A short nap if you can**: 15 to 20 minutes with an alarm set; much longer and you wake up groggier.",
        "**Change what you're doing**: switch to a task that has you talking or moving, or stand up to work for a while."],
    'warm': [
        "**Warm yourself, not the room**: layers, thick socks, a hat, or a blanket round your shoulders keep in the "
        "heat your body makes.",
        "**Get moving**: a few minutes of brisk activity warms you from the inside, and rubbing your hands together "
        "warms them quickly.",
        "**Something hot inside you or on your lap**: a hot drink, soup, or a hot-water bottle.",
        "**Stop the draughts**: close doors to rooms you aren't using, draw the curtains at dusk and block the gap "
        "under doors."],
    'cool': [
        "**Cool your body, not the room**: a cool shower, a damp cloth on your neck and wrists, or your feet in cool water.",
        "**Get air moving across you**: open windows on opposite sides for a through-draught, early and late in the day.",
        "**Keep the heat out**: close curtains on the sunny side during the day and open up once it's cooler outside.",
        "**Light and loose**: loose cotton clothes, cool drinks and lighter meals."],
    'asleep': [
        "**The same wake-up time every day**: weekends too; a fixed morning is what sets the time you get sleepy at night.",
        "**An hour of winding down**: dim lights, screens away, and something calm and boring, such as reading or a "
        "warm shower.",
        "**Get up if you're still awake after about 20 minutes**: do something quiet in low light and go back when "
        "you feel sleepy, so bed stays the place you sleep.",
        "**A cool, dark, quiet room**: and caffeine only before midday."],
}
_STATE_NOTES = {'awake': "If you're this tired often, the lasting fix is more or better sleep; see a doctor if it "
                         "goes on for weeks despite that.",
                'asleep': "If poor sleep goes on for weeks or leaves you struggling in the day, see a doctor: it is "
                          "common and treatable."}

# Something to listen to, read from meanings (hearing, playback, sound): kinds that suit most occasions.
_LISTEN_IDEAS = [
    "**A long story**: a gripping novel read aloud, or a drama told over many episodes, where each part makes you "
    "want the next.",
    "**A true story**: a memoir, a history or a real-life case told in parts by someone who dug into it.",
    "**Something to learn from**: a popular-science or history title, or a language course in short lessons."]


def _other_ideas(thing, rest):
    """Ideas for a request that is neither practice nor a group activity: other things of the same kind as what it
    has to do without, general ways to reach the state it wants, or kinds of thing to listen to for an occasion."""
    limits = [p for p in _parts(rest) if p.strip()] if rest else []
    y = _swapped(limits)
    if y and (kin := _kin(thing, y)):
        ideas = [f"**{n.capitalize()}**: {g[0].lower() + g[1:]}." for n, g in kin]
        return ideas, [f"Each is something of the same kind as {y.lower()}, so it does the same job in a similar way."]
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", thing)  # "warm-up" is one word (an exercise), not "warm"
    for state, rx in _STATES:
        if any(re.search(rf"(?i)\b(?:{rx})\b", g) for w in words for g, _ in _glosses(w, None, 3)):
            ideas = [i for i in _STATE_IDEAS[state] if not (y and re.search(rf"(?i)\b{re.escape(y)}s?\b", i))]
            return ideas[:3], [_STATE_NOTES[state]] if state in _STATE_NOTES else []
    # a word the dictionary lacks is read by its parts: "audiobook" -> "audio" (the audible part of a signal) + "book"
    pieces = [p for w in words for p in ([w] if _glosses(w, None, 1) else
                                         next(([w[:i], w[i:]] for i in range(4, len(w) - 2)
                                               if _glosses(w[:i], None, 1) and _glosses(w[i:], None, 1)), [w]))]
    if any(re.search(r"(?i)\b(?:hear|audible|playback|audio|sound recording)\b", g) for w in pieces for g, _ in _glosses(w, None, 2)):
        notes = []
        said = re.findall(r"[A-Za-z]+", rest or '')
        if any(re.search(r"(?i)\brelatively great duration\b", g) for w in said for g, _ in _glosses(w, 'adjective', 1)) \
                or any('travel' in h for w in said for _, h in _glosses(w, None, 2)):
            notes.append("For a long stretch, a series beats single episodes: one choice lasts the whole way. Download "
                         "a few before you set off in case the signal drops.")
        if any(re.search(r"(?i)\boperate or control a vehicle\b", g) for w in said for g, _ in _glosses(w, 'verb', 1)):
            notes.append("Keep to ones you can follow by ear alone, with nothing to look at.")
        return list(_LISTEN_IDEAS), notes
    return None


def shaped_ideas(thing, rest):
    """A few concrete ideas built from the request's shape when nothing is stored on its subject: the kind of thing
    asked for (practising a skill, an activity for a group) crossed with what it has to do without (sound, a
    partner, money) and the time it has to fit; otherwise other things of the same kind as what it has to do
    without, ways to reach the state it wants, or things to listen to. None when the request has none of these shapes."""
    kind, who = _wants(thing, rest)
    if not kind:
        return _other_ideas(thing, rest)
    short, span = _short_of(thing + ' ' + rest)
    missing = next((s for s in ('sound', 'partner') if s in short and (kind, s) in _IDEAS), None)
    words = re.findall(r"[A-Za-z]+", thing + ' ' + rest)
    if missing == 'partner' and not any(re.search(r"(?i)\b(?:language|speech|utterance|conversation)\b", g)
                                        for w in re.findall(r"[A-Za-z]+", who or '') for g, _ in _glosses(w, 'noun', 2)):
        missing = 'partner-other'                      # narrating and two-part dialogues only suit a spoken skill
    if kind == 'group' and missing is None and any(
            re.search(r"(?i)\b(?:relaxes a tense|cooperative unit|arranged gathering)\b", g)
            for w in words for g, _ in _glosses(w, 'noun', 2)):
        missing = 'meet'                               # an icebreaker, a team, a meeting: people getting to know each other
    ideas = list(_IDEAS[(kind, missing)])
    notes = []
    if 'money' in short:
        notes.append("None of these needs anything bought: paper, pens or what you already have is enough."
                     if kind == 'group' else "All of these are free: your time, recordings and what you already have.")
    if span:
        notes.append(f"Each takes ten to twenty minutes, so two or three fit into {span}." if kind == 'group'
                     else f"Within {span}, pick one and do it properly rather than all of them briefly.")
    return ideas[:3], notes


def own_terms(text):
    """A reply built from the request itself when CAEL has nothing stored on it: what was asked for, each limit
    turned into a condition the answer has to meet, and no pretend method. None when the request has no shape to read."""
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", (text or '').strip()) if s.strip()]
    at = next((i for i, s in enumerate(sentences) if _ask(s)), None)
    if at is None:
        return None
    m = _ask(sentences[at])
    parts = _parts(m['rest'])
    thing, limits = parts[0].strip(), [p.strip() for p in parts[1:] if p.strip()]
    others = [s for i, s in enumerate(sentences) if i != at and not s.rstrip().endswith('?')]
    if len(re.findall(r"[A-Za-z]+", thing)) < 2 and not limits:
        return None
    rules = []
    for lim in limits:
        word = lim.split()[0].lower()
        if swap := re.match(r"(?i)(?:instead of|rather than|other than|in place of)\s+(.+)", lim):
            rules.append(f"be something other than {_you(swap[1])}")
            continue
        for rx, shape in _RULE:
            if re.fullmatch(rx, word) or re.match(rf"(?i)(?:{rx})\b", lim):
                rules.append(shape.format(_you(lim), _you(lim.split(None, 1)[1] if ' ' in lim else lim)))
                break
    for s in others[:2]:
        said = _you(s.rstrip('.!? '))
        rules.append(f"fit what you said: {said[0].lower() + said[1:]}")
    shaped = shaped_ideas(thing, ' '.join(limits + others))
    thing = re.sub(r"(?i)^(?:a|one|some|good|a good|a few)?\s*ways?\s+to\s+", 'how to ', _you(thing))
    if not _ASK_HEAD.match(sentences[at]):              # "How can I stay awake ..." -> "how to stay awake",
        thing = ('what to ' if re.match(r"(?i)\s*(?:so\s+|and\s+)?what\b(?!'s| is)", sentences[at]) else 'how to ') + thing
        #                                                "What can I drink instead of soda?" -> "what to drink"
    if shaped:
        ideas, notes = shaped
        asked = _you(' '.join([thing] + limits)).rstrip('.?! ')
        listed = '\n'.join(f"{i}. {idea}" for i, idea in enumerate(ideas, 1))
        tail = ('\n\n' + ' '.join(notes)) if notes else ''
        return (f"I have nothing stored on {asked}, so these are general ideas built from what you asked "
                f"for:\n\n{listed}{tail}")
    opening = (f"I don't have anything tested on {thing} yet, and I'd rather not hand you a generic method in place "
               f"of real ideas.")
    if not rules:
        return opening
    lines = '\n'.join(f"- {r}" for r in rules)
    return f"{opening} From what you've told me, a good one has to:\n\n{lines}"


def _you(text):
    """'my 3 month stay' -> 'your 3 month stay', for repeating the person's words back."""
    swap = {'my': 'your', 'i': 'you', 'me': 'you', 'mine': 'yours', 'our': 'your', 'we': 'you', 'us': 'you',
            "i'm": "you're", 'am': 'are', "we're": "you're"}
    return re.sub(r"(?i)\b(?:my|i|me|mine|our|we|us|i'm|am|we're)\b", lambda w: swap[w[0].lower()], text)


# a sentence that opens with a request verb in its plain form asks CAEL to do something
ASKS_TASK = re.compile(r"(?i)^\s*(?:please\s+|can you\s+|could you\s+)?(?:suggest|recommend|give me|list|name|plan|"
                       r"help me|think of|come up with|tell me (?:a|some|how|what)|show me how)\b")
TALK_ROUTES = re.compile(r"^chat/(?:talk-|general-answer-statement|plus-talk|local-smalltalk|followup-noted|"
                         r"memory-talk-noted|support$|general$)")


OWN_ROUTES = re.compile(r"^chat/(?:goal-|recipe|write-|plus-view|core-decision|math|quantit|calc|convert|dictionary|"
                        r"code|web-)")


def _without_limits(text):
    """The message with the limit clauses of its request sentence taken out ("...rhythm silently while my roommate
    sleeps" -> "...rhythm silently"); who it is with or for stays. None when there is nothing to take out."""
    sentences = re.split(r"(?<=[.!?])\s+", (text or '').strip())
    for i, s in enumerate(sentences):
        m = _ask(s)
        if not m:
            continue
        parts = _parts(m['rest'])
        kept = [parts[0]] + [p for p in parts[1:] if re.match(r"(?i)(?:with|for)\s+(?!no\b|nobody\b|none\b|nothing\b)", p)]
        if len(kept) == len(parts):
            return None
        sentences[i] = s[:m.start('rest')] + ' '.join(kept).rstrip('.?! ') + '.'
        return ' '.join(sentences)
    return None


def _against_request(text, body):
    """True when stored material does not fit the request it was found for: it is about something the request only
    named as a limit ("while my roommate sleeps" -> a card on sharing a flat), or it relies on what the request says
    is missing ("with nobody to talk to" -> "a conversation partner or tutor makes the biggest difference": a noun
    whose meaning is a person)."""
    asked = next((s for s in re.split(r"(?<=[.!?])\s+", (text or '').strip()) if _ask(s)), None)
    if not asked or not body:
        return False
    lead = re.match(r"[^\n]{0,160}:\s*\n", body)
    rest = body[lead.end():] if lead else body
    if _misses_subject(asked, rest):
        return True
    short, _ = _short_of(text)
    if 'partner' in short:
        from . import valence
        for w in valence.WORD.findall(rest):
            if valence.part(w) == 'noun' and any(re.match(r"(?i)(?:a|an) (?:person|associate)\b", g)
                                                for g, _ in _glosses(w, 'noun', 1)):
                return True
    return False


def _misses_subject(asked, reply):
    """True when a reply to a request never names what the request is about, or opens on something the request only
    mentioned as a limit. "Suggest a way to practise speaking French with nobody to talk to" answered with a practice
    method that never says French; "Suggest a way to practise rhythm silently while my roommate sleeps" answered with a
    card on sleeping badly. The subject is the nouns before the first limit word, read by their part of speech."""
    m = _ask(asked)
    if not m or not reply:
        return False
    from . import general_answer as ga, valence
    parts = _parts(m['rest'])
    st = lambda w: ga.stem(ga.stem(w))                # "endings" and "Ending" meet at "end"
    common = {st(w) for w in set(ga.STOP) | set(_GENERIC_ASK) | set(valence.SMALL)}
    subject = {st(w) for w in valence.WORD.findall(parts[0]) if valence.part(w) == 'noun'} - common
    subject -= {st(w) for w in 'activity idea option something anything place person people advice help tip '
                                 'suggestion recommendation'.split()}
    y = _swapped(parts[1:])
    if y:
        # "How can I stay awake without coffee?": with no noun, the state or action wanted is the subject; a reply
        # that talks about the thing to do without (brewing coffee, cutting sugar) and never about that misses it
        wanted = subject or {st(w) for w in valence.WORD.findall(parts[0]) if valence.part(w) in ('verb', 'adjective')} \
            - common - {st(w) for w in 'stay keep get make do have be go use find try put'.split()}
        if not wanted:                                 # "put | in my coffee | instead of sugar": what it is done to
            wanted = {st(w) for p in parts[1:] if not re.match(rf"(?i)(?:{_SWAP})\b", p)
                      for w in valence.WORD.findall(p) if valence.part(w) == 'noun'} - common
        lead = re.match(r"[^\n]{0,160}:\s*\n", reply)
        text = (reply[lead.end():] if lead else reply).strip()
        body = {st(w) for w in valence.WORD.findall(text.replace('-', ' '))}
        swap_word = rf"(?i)\b(?:{_SWAP}|no|not|never|less|fewer|cut|swap\w*|replac\w*|avoid\w*|skip\w*|instead|alternative\w*)\b"
        first = re.split(r"(?<=[.!?])\s|\n", re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", '', text), maxsplit=1)[0]
        if re.search(rf"(?i)\b{re.escape(y)}s?\b", first) and not re.search(swap_word, first):
            return True                                # "instead of a rolling pin" -> "Get a heavy wooden rolling pin."
        if wanted and not wanted & body and (st(y.lower()) in body and (subject or not re.search(swap_word, text))
                                             or not subject and not body & {st(w) for w in valence.WORD.findall(asked)} - common):
            return True                                # coffee brewing for staying awake; baking swaps for a drink
    # "with my roommate", "for my sister", "advice on burnout": who it is with or for, and what it is about, belong to
    # the subject; "with nobody", "while my roommate sleeps", "in a library" are the limits it has to work within
    joins = [p for p in parts[1:] if re.match(r"(?i)(?:with|for|on|about)\s+(?!no\b|nobody\b|none\b|nothing\b|no-one\b)", p)]
    subject |= {st(w) for p in joins for w in valence.WORD.findall(p) if valence.part(w) == 'noun'} - common
    limits = {st(w) for p in parts[1:] if p not in joins for w in valence.WORD.findall(p)} - common - subject
    said = {st(w) for w in valence.WORD.findall(reply.replace('-', ' '))}
    listed = re.search(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+\S", reply)   # list items needn't repeat the noun ("3 dinners")
    if subject and not listed and not subject & said:
        return True
    head = {st(w) for w in valence.WORD.findall(re.split(r"(?<=[.!?:])\s|\n", reply.strip(), maxsplit=1)[0])}
    return bool(subject and limits & head and not subject & head)


_REQUEST = re.compile(r"(?i)^\s*(?:so,? |and |ok,? |please )?(?:any (?:ideas|suggestions|tips|advice)|ideas|help me|can you help|"
                      r"how (?:do|can|should|could|would) (?:i|we)|what (?:should|can|could|would) (?:i|we)|what(?:'s| is) "
                      r"(?:a|the) (?:good|best|nice) (?:way|thing|idea)|suggest|recommend|give me|i need|i want|"
                      r"(?:can|could) you (?:suggest|recommend|think))\b")
_PERSON = re.compile(r"(?i)\b(?:a person|human offspring|young person|juvenile|father|mother|an associate|relative|"
                     r"partner in marriage|learner|visitor|child of)\b")


def _people_named(text):
    """The people a request is for or about, read from word meanings ('dad': a father; 'kids': a young person;
    'colleague': an associate), each with the other words for it. The speaker and people in general are left out."""
    from . import valence
    found = {}
    for w in valence.WORD.findall(text or ''):
        low = w.lower()
        if low in ('i', 'me', 'we', 'us', 'people', 'person', 'someone', 'somebody', 'anyone', 'everyone', 'myself',
                   'yourself', 'guy', 'guys', 'folks', 'mates') or len(low) < 3 or valence.part(low) != 'noun' \
                and not low.endswith('s'):
            continue
        try:
            senses = dictionary.senses(low, 'noun')[0][:1]
        except Exception:
            senses = []
        for s in senses:
            layer, hit = list(s[5]), False
            for _ in range(3):                         # dad -> father -> parent; kid -> juvenile
                if any(re.search(r"(?i)\b(?:person|relative|juvenile|parent|spouse|adult|associate|offspring|woman|"
                                 r"man|child|worker|friend|peer|visitor)\b", h) for h in layer):
                    hit = True
                    break
                layer = [h2 for h in layer for x in dictionary.senses(h, 'noun')[0][:1] for h2 in x[5]]
            if hit:
                found[low] = {x.lower() for x in s[3] if ' ' not in x} | {low, low.rstrip('s')}
    return found


def _pronoun(word):
    """he / she / they for a person word, from its meaning ('dad': a father -> he)."""
    try:
        s = dictionary.senses(word.lower(), 'noun')[0][:1]
    except Exception:
        s = []
    text = ' '.join(' '.join(x[5]) + ' ' + x[1] for x in s)
    she = re.search(r"(?i)\b(?:female|woman|mother|daughter|sister|wife|girl|aunt|niece|grandmother)\b", text)
    he = re.search(r"(?i)\b(?:male|man|father|son|brother|husband|boy|uncle|nephew|grandfather)\b", text)
    if she or he:                                      # the first one named ("the brother of your father or mother")
        return ('she', 'her') if she and (not he or she.start() < he.start()) else ('he', 'him')
    return 'they', 'them'


def _liked_ideas(text):
    """Ideas built around what the person a request is for likes ("my dad who loves fishing", "he's into drawing",
    "the host is a wine lover"), for any request for ideas or ways to do something for them: doing it together, kit
    for it, going further with it, and a personal touch. The person, the liking and the limits come from the general
    reading (request_reading.py), so the words and the kind of request need not have been seen before."""
    from . import request_reading as rr
    r = rr.read([dict(role='user', content=text)])
    if r.act not in ('ideas', 'how'):
        return None
    goal_low = (r.goal + ' ' + r.ask).lower()
    for who, info in r.people.items():
        if not info['likes'] or info.get('at', 0) < 0:
            continue
        if who not in goal_low and not re.search(r"(?i)\b(?:him|her|them|he|she|they)\b", r.ask):
            continue                                   # a liking of someone the request is not for
        loved = info['likes'][0]
        if any(rr.stem(w) in {rr.stem(x) for x in r.ruled_out} for w in rr.content(loved)):
            continue
        he, him = info['pronoun']
        his = {'he': 'his', 'she': 'her', 'they': 'their'}[he]
        s = '' if he == 'they' else 's'
        has, hasnt = ('have', "haven't") if he == 'they' else ('has', "hasn't")
        money = any(k == 'money' for _, k in r.limits)
        out = (f"Ideas built around {loved}, since that's what {he} like{s}:\n\n"
               f"1. **{loved[0].upper() + loved[1:]} together**: set aside time to do it with {him}, or find a place or "
               f"event known for it and go along.\n"
               f"2. **Something for it**: find out quietly what {he} {has} been meaning to replace, upgrade or try for "
               f"{loved}, and get that.\n"
               f"3. **Going further**: a class, a club, a book or a course on a side of {loved} {he} {hasnt} tried yet.\n"
               f"4. **A personal touch**: something about {him} and {loved}: a framed photo or piece, a shared project, "
               f"or a card with a plan for a day of it together.")
        if money:
            out += "\n\nOn a tight budget, 1 and 3 cost least: library books, free videos and local clubs are often free."
        out += f"\n\nWhat has {he} already got or done for it, so I can narrow these down?"
        return out
    return None


def _acted_on(text, people):
    """The people the request wants to change or help, by sentence shape: "get my kids to ...", "help my son ...",
    "my partner keeps ...", "my dad won't ..."."""
    out = {}
    for p, forms in people.items():
        if re.search(rf"(?i)\b(?:get|help|make|teach|stop|convince|encourage|persuade|motivate|calm|support|cheer up)\s+"
                     rf"(?:my|our|the|his|her|their)?\s*{re.escape(p)}\b|\b(?:my|our)\s+{re.escape(p)}\s+(?:keeps?|won't|"
                     rf"doesn't|don't|refuses?|never|always|is|are)\b", text or ''):
            out[p] = forms
    return out


def _misses_detail(text, reply):
    """True when a reply leaves out who the request is for or what they like ("my dad who loves fishing" answered with
    party games for anyone; "get my kids to eat more vegetables" answered with diet rules for the reader). Read with
    the general request reader (request_reading.py)."""
    if not reply or len(reply) < 40:
        return False
    from . import request_reading as rr
    r = rr.read([dict(role='user', content=text)])
    if r.act in ('share', 'fact'):
        return False
    return any(m.startswith(('person:', 'likes:')) for m in rr.fits(r, reply))


def _people_named(text):
    """{person word: other words for them} for the people a request names (request_reading.py)."""
    from . import request_reading as rr
    out = {}
    for p in rr._people(text or ''):
        forms = {p, p.rstrip('s')}
        for s in rr._senses(p, 'noun', 1) or rr._senses(p.rstrip('s'), 'noun', 1):
            forms |= {x.lower() for x in s[3] if ' ' not in x}
        out[p] = forms
    return out


def check(messages, answer):
    """The answer, or the best general answer with a clarifying question when CAEL has no exact or on-topic one."""
    if not isinstance(answer, dict) or not isinstance(messages, list) or not messages:
        return answer
    route = str(answer.get('route', ''))
    last = next((m['content'] for m in reversed(messages) if m.get('role') == 'user'), '')
    if decided := repair_or_replace(last):
        return dict(route='chat/goal-decision', response=decided, sources=[], replaced_route=route,
                    details='repair-or-replace decision from the stated prices and age')
    if decided := cheaper_or_quicker(last):
        return dict(route='chat/goal-decision', response=decided, sources=[], replaced_route=route,
                    details='cheaper-or-quicker decision from the stated costs and times')
    if not route.startswith(('chat/plus-view', 'chat/core-decision', 'chat/goal-decision')):
        try:
            from .chat_plus import judgement
            weighed = judgement(messages)
        except Exception:                              # a reading aid must never break the chat
            weighed = None
        if weighed and str(weighed.get('details', '')).endswith('either-or-condition.'):
            # "Accept the offer now or wait until after my other interview?": the question names its own reason, so
            # a card on a nearby topic (workplace problems) must not answer it
            return dict(weighed, replaced_route=route)
        try:
            from . import choice_lean
            chosen = choice_lean.reply(last)
        except Exception:                              # a reading aid must never break the chat
            chosen = None
        if chosen and ('(weigh)' not in chosen['details'] or ABSTAIN.search(route) or CLARIFY.search(route)
                       or route.startswith(('chat/guard-unsure', 'chat/goal-general', 'chat/general-answer', 'chat/core-open',
                                            'chat/talk-', 'chat/topic-card'))):
            # "Pick one: pizza or curry tonight?" -> a refusal; "rent or buy a bike for a week-long holiday?" -> "I can't
            # say that reliably": a choice gets a lean when the question gives a reason, and a way to weigh it otherwise
            return dict(chosen, replaced_route=route)
    if not re.search(r"math|quantit|calc|convert|arith|word-problem|percent|unit|solver|everyday-reasoning", route) \
            and not re.search(r"\d", str(answer.get('response', ''))):   # a draft that already worked numbers out stays
        try:
            from . import quantities
            exact = quantities.reply(last)
        except Exception:                              # a solver must never break the chat
            exact = None
        if exact and exact.get('response') and not str(exact.get('route', '')).endswith(('-clarify', 'unsupported')):
            # "How many teaspoons are in a tablespoon?": a unit conversion, worked out, not a fact to look for a source on
            return dict(exact, replaced_route=route)
    if len(re.findall(r"[$£€]?\d[\d,.]*%?", last)) >= 2 or re.search(r"\b(?:(?:split|share) (?:the |a )?(?:bill|cost|"
                                                                   r"rent|price|money|total)|calculate|how much|how many|"
                                                                   r"percent|per person|each pay)\b", last, re.I):
        return answer                                  # a calculation: the maths solvers answer it, not a method
    if MEMORY_OR_FACT.search(last):
        return answer                                  # "What is my birthplace?": memory or a fact to look up
    if route == 'chat/write-letter':
        return answer                                  # the text asked for, written around its kind and topic
    drafted = str(answer.get('response', ''))
    if not route.startswith('chat/recipe'):
        dish = _dish(last)
        named = re.match(r"A simple meal with (.+?):", dish or '')
        foods = re.split(r"\s+and\s+", named[1]) if named else []
        # "I have noodles, tofu and bananas. What should I cook?": a meal from those foods, unless the draft already uses them
        if foods and sum(bool(re.search(rf"(?i)\b{re.escape(f[:5])}", drafted)) for f in foods) < min(2, len(foods)):
            return dict(route='chat/goal-dish', response=dish, sources=[], replaced_route=route,
                        details='a simple meal from the foods named')
    # a reply already composed as a list for this request ("1. Hummus wrap… 2. …") stays; a stored passage, a
    # non-answer or a clarifying question gives way to the list
    composed_list = (len(re.findall(r"(?m)^\s*(?:\d+[.)]|[-*•])\s+\S", drafted)) >= 2
                     and not (PASSAGE.search(route) or STORED.search(route) or ABSTAIN.search(route)
                              or CLARIFY.search(route) or route.startswith(('chat/general-answer', 'chat/ideas'))))
    from . import item_lists
    if not route.startswith('chat/recipe') and not composed_list:
        try:
            # CAEL's own ideas lists stay unless the request sets limits they can't keep ("not candles or wine")
            asked = item_lists.read(last)
            # CAEL's ideas list stays only when it is the kind asked for: rainy-day activities are not songs
            ideas_ok = (route.startswith('chat/ideas') and not item_lists.limited(last)
                        and not (asked and asked[0] in ('music', 'questions', 'stretches', 'kit', 'plants', 'games')))
            listed = None if ideas_ok else item_lists.answer(last)
        except Exception:                              # a knowledge lookup must never break the chat
            listed = None
        if listed:
            # "Suggest five snacks that keep without a fridge": items of a kind CAEL has, kept to the request's limits
            return dict(route='chat/goal-items', response=listed, sources=[], replaced_route=route,
                        details='goal check: a request for items of a known kind; list kept to its limits')
    from . import trip_advice, device_help, saving_tips, choice_guide, compose_text
    if not route.startswith(('chat/write', 'chat/plus-writing', 'chat/task-story', 'chat/poem', 'chat/creative')) \
            or route == 'chat/write-simple':                # "explain X simply" from a dictionary sense is an explanation
        try:
            # "Help me write a cover letter opening to a bakery about a weekend job": the words asked for, not job tips
            wrote = re.search(r"message|email|note|letter|reply|writ", route)   # a writer already composed it, limits kept
            trip = (None if wrote else compose_text.letter(last)) or trip_advice.reply(last) or device_help.reply(last) or saving_tips.reply(last) \
                or choice_guide.reply(last)
            if not trip and not route.startswith(('chat/explain', 'chat/web')):
                from . import how_it_works          # "Can you explain how GPS works?": a plain explanation of that thing
                trip = how_it_works.reply(last)
        except Exception:                              # a knowledge lookup must never break the chat
            trip = None
        if trip:
            # "Any tips for Paris with kids?": points for each kind of trip, season and company it names
            return dict(trip, replaced_route=route, details='goal check: ' + trip['details'])
    from . import emotional_chat
    try:
        felt = emotional_chat.feeling_asked(last)
        listen_only = emotional_chat.preferences(messages)[0]
    except Exception:
        felt, listen_only = None, True
    if felt and not listen_only and (route == 'chat/emotional-reflection' or not emotional_chat.addresses(drafted, felt[1], felt[2])):
        # "How do I stop feeling lonely after moving?": help with the feeling, not a checklist for the move; someone
        # who asked only to be listened to gets no advice
        return dict(route='chat/emotional-advice', response=emotional_chat.advise(last), sources=[], replaced_route=route,
                    details=f'goal check: a request for help with feeling {felt[0]}; the reply did not address it')
    if felt and not ABSTAIN.search(route) and not CLARIFY.search(route):
        return answer                                  # it speaks to the feeling and to what it is about: keep it
    frame = read(messages)
    reply = str(answer.get('response', ''))
    asked = next((s for s in re.split(r"(?<=[.!?])\s+", last.strip()) if ASKS_TASK.match(s) or _ask(s)), None)
    if asked and (TALK_ROUTES.search(route) and not _shares_two(asked, reply + ' ' * 40)   # short talk counts too
                  or not OWN_ROUTES.search(route) and _misses_subject(asked, reply)
                  # "How do I keep warm without turning the heating on?" -> one stored fact about friction: a how
                  # question with something to do without wants ways, which the request's own shape can give
                  or not OWN_ROUTES.search(route) and not ASKS_TASK.match(asked) and '\n' not in reply.strip()
                  and len(reply) < 200 and (built := own_terms(last)) and '\n1. ' in built):
        # "We have one hour and no budget. Suggest a team-building activity..." -> "Nice. What happened next?", or a
        # card on shy children for "Suggest a quiet activity for kids in a library": a sentence that asks for something
        # gets an answer about what it asks for, never a story prompt or a remark on a nearby topic
        frame.action = frame.action or ('plan' if re.search(r"\bplan\w*\b", asked, re.I) else 'suggest')
        return dict(route='chat/goal-general', response=general(messages, frame), sources=[], replaced_route=route,
                    details='goal check: a request answered as talk or as another topic; general answer for the request')
    if not OWN_ROUTES.search(route) and not route.startswith(('chat/choice', 'chat/emotional', 'chat/listening')) \
            and _misses_detail(last, reply):
        # party games for "my dad who loves fishing", diet rules for "my kids": the reply has to be about the people
        # the request is for and what they love, or it gives way to a general answer that asks about them
        if gift := _liked_ideas(last):
            return dict(route='chat/goal-gift', response=gift, sources=[], replaced_route=route,
                        details='goal check: ideas built around what the person likes')
        frame.action = frame.action or 'suggest'
        better = general(messages, frame)
        if not _misses_detail(last, better):
            return dict(route='chat/goal-general', response=better, sources=[], replaced_route=route,
                        details='goal check: the reply left out who the request is for or what they love')
        acted = _acted_on(last, _people_named(last))
        who = next(iter(acted), None)
        if who:
            he = _pronoun(who)[0]
            are = 'are' if he == 'they' else 'is'
            said = (f"What I have here is general advice for adults, not for getting your {who} to change, so I won't "
                    f"pass it off as an answer. Two things would let me help properly: how old {he} {are}, and what "
                    f"you've already tried and how {he} reacted?")
        else:
            said = ("I don't have ideas stored that fit them specifically, and I'd rather not give you generic ones. "
                    "What are they like and what do they enjoy most? Then I can suggest things that suit them.")
        return dict(route='chat/goal-general', replaced_route=route, sources=[], response=said,
                    details='goal check: the reply left out who the request is for; asked about them instead')
    if frame.action != 'explain' and (PASSAGE.search(route) and not _about_request(last, reply)
                                      or STORED.search(route) and not _shares_two(last, reply)):
        # a stored passage chosen by shared words that names none of the things asked about ("kids busy on a car
        # journey" -> car maintenance)
        if remarked := remark(messages, frame, route):
            return remarked
        frame.action = frame.action or ('plan' if re.search(r"\bplan\w*\b", last, re.I) else 'suggest')
        return dict(route='chat/goal-general', response=general(messages, frame), sources=[], replaced_route=route,
                    details='goal check: the stored answer is about something else; general answer with a question')
    if (WORD_PICKED.match(route) or route.startswith(('chat/general-answer', 'chat/semantic-everyday', 'chat/advice'))) \
            and misses_subject(last, reply):
        # "How do giant redwoods survive forest fires?" -> "They model growth, traffic, forest fires and crystal formation."
        # An explanation must be about the thing asked about and say something about what was asked; otherwise it is
        # no answer (and the assistant looks the explanation up, why_search.py).
        frame.action = 'explain'
        return dict(route='chat/goal-general', response=general(messages, frame), sources=[], replaced_route=route,
                    details='goal check: the reply is not about the subject of the question; general answer with a question')
    if (WORD_PICKED.match(route) or STORED_LOOSE.match(route)) and unrelated(last, reply):
        # "dung beetles navigate straight lines" -> wallpaper "straight match lines"; "wrap up a coffee chat" -> brewing
        # coffee: a stored reply that shares none of the question's telling words and at most one word in all
        if remarked := remark(messages, frame, route):
            return remarked
        if frame.action is None:
            frame.action = 'plan' if re.search(r"\bplan\w*\b", last, re.I) else 'suggest'
        return dict(route='chat/goal-general', response=general(messages, frame), sources=[], replaced_route=route,
                    details='goal check: the stored reply shares no telling word with the question; general answer with a question')
    if frame.action != 'explain' and WORD_PICKED.match(route) and misses_head(last, reply):
        # chosen by a word that the request uses in another sense: the card about the thing, else a general answer
        if carded := head_card(messages):
            return dict(carded, replaced_route=route)
        if remarked := remark(messages, frame, route):
            return remarked
        frame.action = frame.action or ('plan' if re.search(r"\bplan\w*\b", last, re.I) else 'suggest')
        return dict(route='chat/goal-general', response=general(messages, frame), sources=[], replaced_route=route,
                    details='goal check: the reply never names the thing asked about; general answer with a question')
    if not frame.to_person and frame.action != 'explain' and (carded := card_instead(messages, answer)):
        return carded
    if frame.action is None:
        if not PRACTICAL.search(last) or not (ABSTAIN.search(route) or CLARIFY.search(route)):
            return answer
        frame.action = 'plan' if re.search(r"\bplan\w*\b", last, re.I) else 'suggest'
    picture = route.startswith('chat/picture') and not re.search(
        r"\b(?:draw\w*|picture|image|photo|paint\w*|sketch\w*|illustrat\w*|logo|prompt)\b", last, re.I)
    no_answer = ABSTAIN.search(route) or (CLARIFY.search(route) and PRACTICAL.search(last)) or picture
    if no_answer:
        return dict(route='chat/goal-general', response=general(messages, frame), sources=[], replaced_route=route,
                    details=f'no exact answer: general answer for {frame.action} {frame.objects} with a clarifying question')
    if ACK_ROUTES.search(route):
        return answer
    if frame.action == 'explain' and not LOOKUP.search(route):
        return answer                                  # reasoned explanations may describe the thing in other words
    why = problem(frame, str(answer.get('response', '')))
    if why is None:
        return answer
    if why.startswith('it suggests'):
        trimmed = keep_allowed(messages, frame, str(answer.get('response', '')))
        if trimmed:
            return dict(answer, route=route + '+goal-limits', response=trimmed, replaced_route=route,
                        details=f'goal check: removed suggestions that break the limit ({why})')
    return dict(route='chat/goal-general', response=general(messages, frame), sources=[], replaced_route=route,
                details=f'goal check: {why}; general answer for {frame.action} {frame.objects} with a clarifying question')
