"""Answers built from the general reading of a request (request_reading.py), for when nothing stored fits (9 December 2026).

The reading says what kind of answer is wanted, about what, for whom, what they like and dislike, the limits, and the
situation in the person's own words. This module turns that into a reply, the same way for any topic:

  choose   the two options weighed against what the person said about their situation. A fact that shares words with
           one option (said in it, or in its dictionary meaning) leans the choice: towards it when the fact is a use or
           a need ("I train after work" -> the gym close to work), away from it when the fact is a problem ("hates
           water on her face" -> not the shower, whose meaning is spraying water). With no such link, the fact itself
           is made the deciding test.
  decide   a yes or no on one step, leaning on what was said: something seldom used ("a gym I rarely use") or a limit
           ("I work long hours") is the condition the yes depends on.
  wording  example words for the social move the goal names (thank, decline, raise a problem, sympathy), built from
           the goal and the situation, with the person addressed.

Nothing here is a topic rule: every lean comes from the person's own words and word meanings (dictionary.py).
"""
import re
from functools import lru_cache

from . import request_reading as rr


def _you(text):
    """The person's words said back as a clause: 'if my knees hurt sometimes' -> 'your knees hurt sometimes';
    'for a slow river with my two small kids' -> 'it's for a slow river with your two small kids'."""
    t = rr.second_person(text).strip(' .,;')
    t = re.sub(r"(?i)^(?:if|when|because|since|as)\s+", '', t)
    t = re.sub(r"(?i)^for\s+", "it's for ", t)
    t = re.sub(r"(?i)^with\s+", "you'll have ", t)
    # "There is a hard deadline" said back mid-sentence: "there is a hard deadline" (names and "I" keep capitals)
    first = t.split(' ', 1)[0] if t else ''
    if first[:1].isupper() and first not in ('I', "I'm", "I've", "I'd") and (
            first.lower() in rr.STOP or rr.pos(first.lower())) and not rr.is_person(first.lower()):
        t = t[:1].lower() + t[1:]
    return t


def _plain(option, ask):
    """'Stairs or lift ...?' -> 'stairs': capitalised only because it starts the sentence ('Spanish' keeps its
    capital: it is not at the start)."""
    w = option.split()[0] if option else ''
    if w[:1].isupper() and ask.lstrip().startswith(w):
        return w.lower() + option[len(w):]
    return option


def _ing(step):
    """'buy a treadmill' -> 'buying a treadmill' (the -ing form from the verb's dictionary base)."""
    words = step.split()
    if not words or not rr.verb_base(words[0]):
        return step
    return ' '.join([rr.ing(words[0])] + words[1:])


def _fact_lines(r):
    """The situation as short clauses in the person's words: other sentences, and the 'if/with/for' parts of the ask."""
    out = []
    for f in r.facts:
        for part in re.split(r"(?<=[.!?])\s+|\s*,\s*(?:but|and|so)\s+|\s+but\s+", f):
            part = part.strip(' .,!?')
            # (the old test asked _is_ask(part + '?'), which every part passes: only facts with "I/my/we" were kept,
            # so "only the workshop has step-free access" or "there is a hard deadline today" never counted)
            asked = rr._is_ask(part) or f.strip().endswith('?') and f.strip(' ?').endswith(part)
            if len(part.split()) >= 3 and not asked or re.search(r"(?i)\b(?:i|my|we|our)\b", part) and not asked:
                # the sentence that names the choice is the choice, not a fact about the situation
                if part and not rr._options(part) and not re.search(r"(?i)\bbetween\b", part):
                    out.append(part)
    ask = r.ask or ''
    for m in re.finditer(r"(?i)\b(?:if|when|because|since|as|with|for)\s+((?:i|my|we|our|a|an|the|two|three|\w+)\b[^,?.!]{3,70})", ask):
        clause = m.group(0).strip(' ?.!')
        if re.match(r"(?i)\w+\s+(?:do|does|did|should|can|could|would|will|is|are)\s+(?:i|we|you)\b", clause):
            continue                                   # "when do I use each": a question, not a fact
        if re.search(r"(?i)\b(?:i|my|we|our|kids?|children|baby|toddler|son|daughter)\b", clause) or \
                re.match(r"(?i)(?:if|when|because|since)\b", clause):
            out.append(clause)
    seen, keep = set(), []
    for o in out:
        k = o.lower()
        if k not in seen and not any(k in s for s in seen):
            seen.add(k)
            keep.append(o)
    return keep[:4]


@lru_cache(maxsize=4096)
def _meaning_words(option):
    """The words of an option and of its head word's first two meanings (glosses and kinds)."""
    words = set(rr.stem(w) for w in rr.content(option))
    head = (rr.content(option) or [''])[-1]
    for s in rr._senses(head, 'noun', 2) + rr._senses(head, None, 1):
        words |= {rr.stem(w) for w in rr.content(s[1])}
        words |= {rr.stem(w) for h in s[5] for w in rr.content(h)}
    return frozenset(words)


NEGATIVE = re.compile(r"(?i)\b(?:hurt\w*|pain\w*|sick|ill|hates?|scared|afraid|can't|cannot|don't|doesn't|never|rarely|"
                      r"seldom|no|not|grumpy|struggl\w*|tired|bad|worse|allergic|motion sick|nervous|shy|broken|"
                      r"long hours|too|\w+n't)\b")


def _polarity(fact):
    """-1 when the fact is a problem or a limit ("my knees hurt", "I get motion sick"), +1 when it is a use or need."""
    if NEGATIVE.search(fact):
        return -1
    return -1 if any(rr.attitude(w) < 0 for w in rr.WORD.findall(fact)) else 1


def _links(fact, option, other):
    """How strongly a fact is about one option and not the other: shared words, then shared meaning words."""
    fw = {rr.stem(w) for w in rr.content(fact)}
    mine, theirs = {rr.stem(w) for w in rr.content(option)}, {rr.stem(w) for w in rr.content(other)}
    direct = len((fw & mine) - theirs)
    meant = len((fw & _meaning_words(option)) - _meaning_words(other) - theirs)
    return direct * 2 + meant


HARD = re.compile(r"(?i)\b(?:only|must|have to|has to|need to|needs to|deadline|urgent\w*|can't|cannot|won't|unable)\b")
ONE_SENTENCE = re.compile(r"(?i)\b(?:in |with )?(?:one|a single|1) sentence\b|\bone line\b")


@lru_cache(maxsize=4096)
def _time_word(word):
    """'today', 'tomorrow', 'Friday', 'weekend': a word for a time, from its meaning."""
    chain = rr._chain(word.lower(), 'noun', 3)
    return any(re.match(r"(?:time|time period|time unit|day|weekday|present|calendar day)$", h) for h in chain[:3])


def choose(r):
    """A lean between the two options from the stated situation, or the situation made the deciding test."""
    if len(r.options) != 2:
        return None
    a, b = (_plain(r.options[0], r.ask), _plain(r.options[1], r.ask))
    if a.lower() == b.lower():
        return None
    facts = _fact_lines(r)
    said = ' '.join([r.ask] + list(r.facts))
    # "in the bright studio or the dim workshop": say them back with the article they had
    a, b = [('the ' + o if re.search(rf"(?i)\bthe {re.escape(o)}\b", said) else o) for o in (a, b)]
    score = {a: 0.0, b: 0.0}
    why = {a: [], b: []}
    for f in facts:
        if re.search(r"(?i)\b(?:both|either|neither|each)\b", f):
            continue                                   # "Both have enough space": true of both, so it decides nothing
        p = _polarity(f)
        # a time limit is a reason to act inside it: "after today the demo won't be accepted" is for shipping today,
        # however negative its words (a time word shared with one option, in a sentence with a hard limit)
        if HARD.search(f) and any(_time_word(w) for w in rr.content(f) if any(
                rr.stem(w) == rr.stem(x) for o in (a, b) for x in rr.content(o))):
            p = 1
        # a hard limit ("only the workshop has step-free access", "a hard deadline today", "can only fix it today")
        # outweighs a preference: it can rule an option out
        hard = 2 if HARD.search(f) else 1
        for o, other in ((a, b), (b, a)):
            k = _links(f, o, other) * hard
            if k:
                score[o] += p * k
                why[o].append((f, p, k))
    lead = (f"Between {a} and {b}")
    if facts and abs(score[a] - score[b]) >= 1:
        pick, other = (a, b) if score[a] > score[b] else (b, a)
        reasons = [(f, p, k, True) for f, p, k in why[pick] if p > 0] + [(f, p, k, False) for f, p, k in why[other] if p < 0]
        f, p, k, own = max(reasons, key=lambda x: x[2]) if reasons else (facts[0], 1, 0, True)
        # "wait until the second quote comes" is a step: "I'd wait until ..."; "the dim workshop" a thing: "I'd go with ..."
        step = rr.pos(pick.split()[0].lower()) == 'verb' and not pick.lower().startswith('the ')
        against = (f"a reason not to {other}" if rr.pos(other.split()[0].lower()) == 'verb' and not other.lower().startswith('the ')
                   else f"which counts against {other}")
        because = (f"because {_you(f)}" if own else f"because {_you(f)}, {'which is ' if against.startswith('a ') else ''}{against}")
        first = f"I'd {pick}, {because}." if step else f"I'd go with {pick}, {because}."
        if ONE_SENTENCE.search(' '.join([r.ask] + list(r.facts))):
            return first
        return (f"{first}\n\n"
                f"What would change it: if {other} turned out clearly cheaper or easier in an ordinary week, or "
                f"{_you(f)} stopped being true.\n\nDoes anything else matter to you here that I haven't counted?")
    if facts:
        f = facts[0]
        others = [x for x in facts[1:]]
        more = (' Also keep in mind: ' + '; '.join(_you(x) for x in others) + '.') if others else ''
        return (f"{lead}, the deciding thing is what you said: {_you(f)}.\n\n"
                f"- Picture an ordinary week with {a}, with that in mind: what gets easier, what gets harder.\n"
                f"- Then the same with {b}.\n"
                f"- The one that copes better with it is the one to pick; the other's advantages only count if "
                f"they're big.{more}\n\n"
                f"If it's still close, choose the one that's easier to change your mind about later. Which of the two "
                f"copes better with that, as far as you can tell?")
    return None


def decide(r):
    """A yes/no on one step, leaning on the stated situation."""
    facts = _fact_lines(r)
    goal = r.goal.split(' if ')[0].split(' (')[0]
    thing = re.search(r"(?i)\b(?:it|them|this|that)\s+([a-z]+)$", goal)
    if thing:                                          # "take it puppy" (the reading resolved "it") -> "take the puppy"
        goal = re.sub(r"(?i)\b(?:it|them|this|that)\s+[a-z]+$", 'the ' + thing.group(1), goal)
    step = _you(re.sub(r"(?i)^(?:to\s+)?", '', goal)).strip()
    if not step or not facts or ':' in step or len(step.split()) > 8:
        return None                                    # no clean step to say yes or no to
    seldom = next((f for f in facts if re.search(r"(?i)\b(?:rarely|seldom|hardly|never|barely|once a)\b", f)), None)
    # only a limit on time, money, space or effort is something a plan can get round ("I work long hours");
    # a feeling ("I'm hurt") or a trait ("a bit grumpy") is not
    kinds = {k for _, k in r.limits}
    limit = next((f for f in facts if _polarity(f) < 0 and (kinds or any(rr._limit_kind(w) for w in rr.content(f)))),
                 None)
    if seldom:
        return (f"Probably not yet. You said {_you(seldom)}, and a new thing of the same kind usually goes the same way: "
                f"what stops you there tends to stop you at home too.\n\n"
                f"Try this first: for a month, use what you already have on fixed days. If you keep it up and the "
                f"only thing in the way was the thing itself, then {_ing(step)} makes sense.\n\n"
                f"What usually stops you from going?")
    if limit:
        return (f"Only if you can get round one thing you said: {_you(limit)}. That is what decides it.\n\n"
                f"- If you have a plan for it that you'd actually keep, not one that relies on hoping, then yes, "
                f"{step}.\n"
                f"- If not, I'd hold off for now: it's easier to say yes later than to undo it.\n\n"
                f"What would you do about it in an ordinary week?")
    return None


SPEECH_MOVES = (
    ('thank', r"(?i)\bthank\w*\b|\bgrateful\b|\bappreciat\w*"),
    ('sympathy', r"(?i)\bsympathy\b|\bcondolence\w*\b|\b(?:died|passed away|lost (?:his|her|their) )\b"),
    ('decline', r"(?i)\b(?:decline|turn down|say no|refuse)\b"),
    ('raise', r"(?i)\b(?:bring (?:it|this|that) up|raise (?:it|this|that)|mention (?:it|this|that)|"
              r"ask (?:him|her|them|my \w+) to stop|talk to (?:him|her|them|my \w+) about)\b"),
    ('speech', r"(?i)\bspeech\b|\btoast\b"),
)


def _gerund(fact, people):
    """The thing a person does, said as an activity: 'My flatmate never washes up' -> 'washing up'; 'my mum has started
    using her phone at the table all the time' -> 'using your phone at the table all the time'.

    The verb is found from the dictionary (its base form, through WordNet's morphy rules), the last verb of the verb
    group is the one that carries ("has started using": using), and the phrase runs to the end of its clause, not a
    fixed number of words (retest trace, 10 December 2026: home-made endings gave "starteding" and a six-word window
    cut "all the time" to "all")."""
    from .writer_agent import to_you
    clause = re.split(r"(?i)[.;!?]|,\s*(?:but|and|so)\b|\s+(?:but|because|so that|when|whenever|although)\s+", fact)[0]
    tokens = re.findall(r"[A-Za-z0-9'’-]+", clause)
    start = None
    for i, t in enumerate(tokens):
        low = t.lower()
        if low in people or low in rr.SELF or rr.pos(low) == 'adverb' or rr.attitude(low):
            continue
        base = rr.verb_base(low)
        if not base or base in ('be', 'have', 'do') and i + 1 < len(tokens) and rr.verb_base(tokens[i + 1]):
            continue                                   # "has", "is", "does" before the verb that carries
        if rr.main_pos(low) != 'verb' and not (i and (tokens[i - 1].lower() in people or rr.pos(tokens[i - 1].lower()) == 'adverb'
                                                      or tokens[i - 1].lower() in ('has', 'have', 'had', 'is', 'are', 'was'))):
            continue                                   # a noun that can also be a verb ("table"), not after its doer
        start = i
        # a verb that only carries another ("started using", "keeps leaving", "tries to call"): the next one
        while start + 1 < len(tokens) and (tokens[start + 1].lower().endswith('ing') and rr.verb_base(tokens[start + 1])
                                           or tokens[start + 1].lower() == 'to' and start + 2 < len(tokens)
                                           and rr.verb_base(tokens[start + 2])):
            start += 2 if tokens[start + 1].lower() == 'to' else 1
        break
    if start is None:
        nouns = [w for w in rr.content(fact) if rr.pos(w) == 'noun' and w not in people]
        return ' '.join(nouns[:3]) if nouns else 'something small'
    rest = ' '.join(tokens[start + 1:])
    return to_you(f"{rr.ing(tokens[start])} {rest}".strip())


LET_KNOW = re.compile(r"(?i)\blet (?P<who>(?:my |our |the |him|her|them|\w+ ){1,2}?)know(?: that)?\b\s*(?P<news>[^.?!]*)|\binform (?P<who2>(?:my |our |the )?\w+)\b|"
                      r"\btell (?P<who3>(?:my|our|the) \w+)(?: that)?\s+(?P<news3>(?:the|my|our|a|an|we|i|he|she|they)\b[^.?!]*)")
CORRECTION = re.compile(r"(?i)\b(?:make (?:that|it)|it's|it is|change (?:it |that )?to|correction:?\s*(?:it's|it is)?|"
                        r"actually(?:,)? (?:it's|it is))\s+(?:on |at |to )?(?P<new>[A-Za-z0-9:]+)\b")


def _same_kind(a, b):
    """Two words of one kind that can stand in for each other: 'Thursday'/'Friday', '11'/'2pm'."""
    if a.lower() == b.lower():
        return False
    if re.match(r"\d", a) and re.match(r"\d", b):
        return True
    ca, cb = rr._chain(a.lower(), 'noun', 1), rr._chain(b.lower(), 'noun', 1)
    return bool(ca and cb and ca[0] == cb[0])


def inform(r, messages_text):
    """A short message telling someone some news, with any later correction applied: 'let my landlord know the
    plumber is coming Thursday at 11 ...' then 'Actually make that Friday' -> the news with Friday in it."""
    sents = [s for f in [r.ask] + list(r.facts) for s in rr._sentences(f)]
    m = next((LET_KNOW.search(s) for s in sents if LET_KNOW.search(s)), None)
    who = ''
    news = ''
    if m:
        who = (m.group('who') or m.group('who2') or m.group('who3') or '').strip()
        news = (m.group('news') or m.group('news3') or '').strip(' ,.')
    if len(news.split()) < 3:
        # the news is the plain statement next to it ("The plumber will fix my kitchen tap at 11 on Thursday.")
        news = next((s.strip(' .') for s in sents if not rr._is_ask(s) and not LET_KNOW.search(s)
                     and not CORRECTION.search(s) and len(s.split()) >= 5), '')
    if not news:
        return None
    if not who or who.lower() in ('him', 'her', 'them'):
        t = re.search(r"(?i)\b(?:text|tell|message|email|write to|send (?:it )?to|to) (?P<w>(?:my|our|the) \w+)", ' '.join(sents))
        who = t.group('w') if t else who
    # a correction in the latest turn replaces the word of the same kind ("make that Friday": Thursday -> Friday)
    fix = CORRECTION.search(r.ask + ' ' + ' '.join(rr._sentences(messages_text)[-3:]))
    if fix:
        new = fix.group('new')
        for w in re.findall(r"[A-Za-z0-9:]+", news):
            if _same_kind(w, new):
                news = re.sub(rf"\b{re.escape(w)}\b", new[:1].upper() + new[1:] if new[:1].isalpha() else new, news)
                break
    news = news[:1].lower() + news[1:] if news[:1].isupper() and not rr.is_person(news.split()[0]) else news
    if news.split()[0].lower() in ('i', "i'm", "i've"):
        news = news[:1].upper() + news[1:]
    hello = 'Hi'
    to = (' to ' + re.sub(r"(?i)\b(?:my|our)\b", 'your', who)) if who else ''
    return (f"Here's a short text you can send{to}:\n\n"
            f"\"{hello}, just to let you know {news}. Let me know if that's a problem. Thanks!\"")


WISH = re.compile(r"(?i)\b(?P<who>\w+)\s+(?:really\s+)?(?:wants?|would like|hopes?|plans?|is planning|is thinking of|"
                  r"is keen|asked|asks|keeps asking)\s+(?:to\s+|on\s+|for\s+)?(?P<wish>[^,.;!?]+?)"
                  r"(?:\s*(?:,\s*)?\b(?:but|although|though|even though|while)\b\s+(?P<worry>[^.;!?]+))?(?:[.;!?]|$)")


def advise(r):
    """What to say to someone about a choice of theirs: back the wish, name the one worry from what was said, and
    offer a way to try it ('My teenager wants a part-time job but has exams in spring. What should I tell her?').
    Built from the person's own words for any wish and any worry."""
    from .writer_agent import to_you
    said = ' '.join(list(r.facts) + [r.about])
    for m in WISH.finditer(said):
        who = m.group('who').lower()
        if who not in r.people:
            continue
        info = r.people[who]
        they, them = info['pronoun']
        wish = m.group('wish').strip()
        wish = re.sub(r"(?i)^(?:a|an)\s+", 'a ', wish)
        worry = (m.group('worry') or '').strip()
        if not worry:
            worry = next((f.strip(' .') for f in _fact_lines(r) if f.strip(' .') not in m.group(0) and _polarity(f) < 0), '')
        # "has exams in spring" said to them: "you have exams in spring"
        worry_you = re.sub(r"(?i)^(?:he|she|they)\s+", '', worry)
        worry_you = re.sub(r"(?i)^has\b", 'you have', worry_you)
        worry_you = re.sub(r"(?i)^is\b", "you're", worry_you)
        worry_you = to_you(worry_you) if worry_you else ''
        step = _ing(wish) if rr.verb_base(wish.split()[0]) and not wish.lower().startswith(('a ', 'an ', 'the ')) else wish
        line = (f"\"I can see why {step} appeals to you, and it's your call as much as mine. "
                + (f"My one worry is that {worry_you}. Can we talk through how it would work with that, and agree "
                   f"what we'd do if it doesn't?\"" if worry_you else
                   "Tell me what you're hoping for from it, and let's work out the first step together.\""))
        return (f"Something like this takes what {they} want{'s' if they in ('he', 'she') else ''} seriously"
                f"{' and names your worry' if worry_you else ''}, without deciding for {them}:\n\n{line}\n\n"
                f"Then let {them} answer first; a plan {they} help{'s' if they in ('he', 'she') else ''} make is one "
                f"{they}'ll keep. How do you think {they}'ll take it?")
    return None


def wording(r, messages_text=''):
    text = ' '.join([r.ask, r.goal] + r.facts)
    # "What should I tell her?" about a wish of hers: what to say about her choice
    if len(rr.content(r.goal)) <= 2 and any(rr.speech(w) for w in rr.content(r.goal) or ['tell']):
        got = advise(r)
        if got:
            return got
    if LET_KNOW.search(text) or (re.search(r"(?i)\b(?:text|message|note|email)\b", r.ask) and CORRECTION.search(r.ask)):
        got = inform(r, messages_text)
        if got:
            return got
    move = next((m for m, rx in SPEECH_MOVES if re.search(rx, text)), None)
    who = next((p for p, i in r.people.items() if i.get('at', 0) >= 0), None)
    they = r.people[who]['pronoun'][0] if who else 'they'
    if move == 'thank':
        deed = re.search(r"(?i)\bwho\s+(\w+?)(?:ed|d)?\s+(.+?)(?:[?.!(]|$)", r.goal)
        did = ''
        if deed:
            verb = deed.group(1)
            verb = verb[:-1] if verb.endswith('e') else verb
            did = f" for {verb}ing {deed.group(2).strip()}"     # the speaker's own words: "covering my shifts"
        line = (f"\"Thank you so much{did}. It made a real difference, and I really appreciate it. "
                f"Coffee (or lunch) is on me this week!\"")
        return (f"Something short and specific works best, said or in a card:\n\n{line}\n\n"
                f"Naming exactly what {they} did is what makes it land; a small treat is a nice extra, not a must. "
                f"Would you rather say it, or write it in a card?")
    if move == 'sympathy':
        return ("Keep it short and warm; you don't need the perfect words:\n\n"
                "\"I was so sorry to hear about your loss. He'll be missed, and I'm thinking of you. If there's anything "
                "you need, even just a hand with shopping, please knock.\"\n\n"
                "Add a memory of him if you have one, even a small one. Is there something you remember about him?")
    if move == 'raise':
        problem = next((f for f in r.facts if rr.TROUBLE.search(f) or re.search(r"(?i)\b(?:always|all the time|late|loud\w*)\b", f)),
                       r.facts[0] if r.facts else '')
        thing = _gerund(problem, r.people) if problem else 'something small'
        return (f"Pick a calm moment, not the moment it's happening, and keep it about the thing, not about "
                f"{'them' if they == 'they' else ('him' if they == 'he' else 'her')}:\n\n"
                f"\"Hey, can I mention something small? It's about {thing}. It's been getting to me a bit, and I'd rather "
                f"say it than let it build up. Could we find something that works for both of us?\"\n\n"
                f"Then listen: there's often a reason you didn't know about. How do you think {they}'ll take it?")
    if move == 'speech':
        return ("A short speech works best in three parts, about two minutes in all:\n\n"
                "1. **A welcome and why we're here**: thank everyone for coming, and say what the day is for.\n"
                "2. **One or two stories**: a moment that shows what they're like; one funny, one warm.\n"
                "3. **A toast**: ask everyone to raise a glass, and finish with their name.\n\n"
                "Which story about them comes to mind first?")
    if move == 'decline' or r.act == 'wording':
        # the social moves polite_lines knows (ask, decline, refuse, leave, tell), read from the goal
        try:
            from . import polite_lines
            goal = r.goal.split(' (')[0]
            # "decline a wedding invitation from an old friend": declining the wedding
            goal = re.sub(r"(?i)\s+(?:invitation|invite)\b.*$", '', goal)
            return polite_lines.answer(f"What's a polite way to {goal}?")
        except Exception:
            return None
    return None


def compose(messages):
    """A reply built from the reading, or None when the reading gives nothing to build on."""
    r = rr.read(messages)
    try:
        if r.act == 'choose':
            text = choose(r)
            return dict(response=text, route='chat/reading-choose') if text else None
        if r.act == 'decide':
            text = decide(r)
            return dict(response=text, route='chat/reading-decide') if text else None
        if r.act == 'wording':
            text = wording(r, ' '.join(m['content'] for m in messages if m.get('role') == 'user'
                                       and isinstance(m.get('content'), str)))
            return dict(response=text, route='chat/reading-wording') if text else None
        if r.act in ('ideas', 'how'):
            # cards picked by shared goal words chose wrong cards too often on the dev sets (pond algae for house
            # plants, tenant repairs for heating), so ideas and how-to answers stay with the card matcher; only a
            # social move ("bring it up", "thank them") is built here
            text = wording(r)
            return dict(response=text, route='chat/reading-wording') if text else None
    except Exception:                                  # a reading aid must never break the chat
        return None
    return None
