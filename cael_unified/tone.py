"""The tone of a remark, and a reply whose opener matches it.

People tell CAEL small things that happened: a mishap ("Metal zipper tab snapped clean off my favorite backpack"), a
small win ("Wrapped a rubber band round a stuck jam lid and popped it"), a pleasant moment ("First robins singing at
dawn"), or a small annoyance ("Every single time I grab the cart with the crooked wheel"). In batch 5 of the owner's
chat data (8 December 2026) about 60 replies opened with the wrong tone ("That's great, it's good to have something you
enjoy" for a snapped zipper; "Oh no, that's a hassle" for robins at dawn), and 261 only restated the remark.

read() names the tone from fixed cue patterns, checked in order; check() replaces a finished reply whose opener says
the opposite, or that is only a generic prompt, with a short reaction in the right tone. No learning and no stored
answers: cue patterns and a handful of reactions, picked by a stable hash so the same remark gets the same reply.
"""
import re
import zlib

# Grammar only, no topic words: a habit ("always", "every time", "keeps"), and an action the speaker did, told
# without "I" ("Dropped my keys...", "Woke up at 6...") or with it ("I spilled...").
HABIT = re.compile(r"(?i)\b(?:always|every (?:single )?time|whenever|keeps?|kept|never|again and again|constantly)\b")
LEAD = re.compile(r"(?i)^\s*(?:(?:i|just|finally|accidentally|actually|then)\s+)*([a-z]+)\b")


OWNED = re.compile(r"(?i)^\s*(?:my|our)\s+")


def command(text):
    """True when the sentence opens with a verb in its plain form ("Name one remake...", "Step into a puddle..."):
    an instruction or a dare, not a remark about something that happened. Read from the dictionary: the word is its
    own verb base and is not also a common noun or adjective ("Coffee...", "Cold cereal...")."""
    m = re.match(r"\s*([A-Za-z]+)\b", text or '')
    if not m:
        return False
    w = m[1].lower()
    try:
        from . import dictionary
        from .ask_parts import top_pos
        senses, base = dictionary.senses(w, 'verb')
    except Exception:
        return False
    return bool(senses) and base == w and top_pos(w) == 'verb'


def did(text):
    """True when the sentence opens with something the speaker did: a past-tense verb ("Dropped...", "Woke up...",
    "I spilled..."), read from the dictionary (a verb form that is not its own base), never "That" or "Cat"."""
    m = LEAD.match(text or '')
    if not m:
        return False
    w = m[1].lower()
    try:
        from . import dictionary
        senses, base = dictionary.senses(w, 'verb')
    except Exception:
        return False
    return bool(senses) and base != w and not w.endswith(('ing', 's'))
# how a mishap is told, whatever it is about: something forgotten, a late realisation, a wrong belief, a swap, an
# outcome against the plan ("Joined the call THINKING my camera was off", "FORGOT my padlock", "INSTEAD OF my partner")
SLIP = re.compile(r"(?i)\b(?:forgot|forgetting|forget to|realized|realised|realizing|realising|thinking (?:it|my|the|i|that)|"
                  r"accidentally|by mistake|instead of|only to|turns? out|before remembering|without realizing|"
                  r"without realising|meant to|wrong)\b")
STRONG = 0.45                                         # how clear the leaning must be before CAEL reacts to it

REACT = {
    'mishap': ["Oh no, those little accidents always pick the worst moment.", "Ouch, that's annoying.",
               "Oh no! That's one of those moments you can only laugh about later."],
    'silver': ["A small disaster with a good ending: the best kind.", "Ha, that's a happy accident if ever there was one."],
    'win': ["Nice one, that's a satisfying little win.", "Love that: small fixes like that make a real difference.",
            "That's clever, and so simple."],
    'pleasant': ["That sounds lovely.", "That's a really nice moment.", "Simple things like that are the best."],
    'annoyed': ["That would test anyone's patience.", "Ha, that's maddening every time.", "That's the worst, and it always happens."],
}
FOLLOW = {
    'mishap': "Is it fixable, or a lost cause?",
    'silver': "",
    'win': "How did you come up with it?",
    'pleasant': "",
    'annoyed': "Does it happen a lot?",
}
POSITIVE_OPENER = re.compile(r"(?i)^\s*(?:that's (?:great|brilliant|wonderful|lovely|exciting)|congrat|how exciting|"
                             r"what (?:great|lovely) news|that's a big step|nice|good for you)")
NEGATIVE_OPENER = re.compile(r"(?i)^\s*(?:oh no|what a hassle|that sounds (?:hard|frustrating|unpleasant|tough)|"
                             r"i'm (?:so )?sorry|that's frustrating|sorry, that sounds|annoying, and)")
GENERIC = re.compile(r"(?i)^\s*(?:thanks for telling me\. how are you feeling about it|sounds like there's a bit to think "
                     r"about there|tell me more about that|got it: |so .{0,240}were you just telling me\?$|"
                     r"that's great, it's good to have something you really enjoy|good morning! how are you)")


REQUEST = re.compile(r"(?i)^\s*(?:please|can|could|would|will|help|tell|show|give|make|write|let's|retell|explain|describe|"
                     r"list|suggest|recommend|i (?:need|want|would like|'d like)|how|what|which|where|when|who|why)\b")
TO_CAEL = re.compile(r"(?i)\b(?:you|your|you're|thanks|thank|cheers)\b")
KEEP_ROUTES = ('chat/emotional', 'chat/story', 'chat/support', 'chat/crisis', 'chat/listening', 'chat/grief',
               'chat/general-answer-urgent', 'chat/resolved', 'chat/possession')


def read(text):
    """'mishap' (something went wrong), 'silver' (it went wrong, then right), 'win' (the speaker did something that
    worked), 'pleasant', 'annoyed' (a recurring bother), or None. The leaning comes from word meanings (valence.py);
    the kind from the sentence's shape."""
    t = (text or '').strip()
    if not t or '?' in t:
        return None
    from . import valence
    own = re.search(r"(?i)\b(?:i'?m|i\s+am|i\s+feel|i'?ve\s+been|feeling)\s+(?:so\s+|really\s+|very\s+|totally\s+|completely\s+|a\s+bit\s+)?([a-z]+)", t)
    if own:
        try:
            from .unseen_compose import feeling_of
            if feeling_of(own[1].lower()) in ('fear', 'sad', 'tired', 'anger', 'shame'):
                return None                            # "I'm so stressed": a feeling to support, not a mishap to quip about
        except Exception:
            pass
    if ALONE.search(t):
        return None                                    # "I don't really know anyone here": loneliness, not a mishap
    score, first, last = valence.sentence(t)
    if HABIT.search(t) and score < -STRONG / 2:
        return 'annoyed'
    if HABIT.search(t) and len(valence.clauses(t)) == 1:
        return None                                    # a habit told plainly ("I always pack six outfits") has no clear feeling
    turned =len(valence.clauses(t)) > 1 and last >= STRONG
    if SLIP.search(t) and did(t):
        return 'silver' if turned else 'mishap'
    if len(valence.clauses(t)) > 1 and first <= -STRONG / 2 and last >= STRONG / 2:
        return 'silver'
    if score <= -STRONG:
        return 'mishap'
    if score >= STRONG:
        if did(t) and not HABIT.search(t):
            return 'win' if score >= 2 * STRONG else None   # a clear success only; an awkward moment is not one
        if OWNED.match(t) and score < 2 * STRONG:
            return None                                # "My sneakers squeak...": a report on one's own thing is
            #                                            usually a complaint unless it clearly praises it
        return 'pleasant'
    return None


# being without people, said as a state of one's life: no one to know, talk to or go out with
ALONE = re.compile(r"(?i)\b(?:i|we)\s+(?:don'?t|do\s+not|still\s+don'?t|hardly|barely)\s+(?:really\s+)?(?:know|have|see|talk\s+to)\s+"
                   r"(?:anyone|anybody|any\s+friends|many\s+(?:friends|people)|a\s+soul)\b|\b(?:no\s+one|nobody)\s+to\s+(?:talk|go|hang|turn|spend)\b|"
                   r"\b(?:i'?ve|i\s+have|we'?ve)\s+(?:got\s+)?no\s+(?:friends|one)\b|\b(?:i'?m|i\s+am|i\s+feel|feeling)\s+(?:so\s+|really\s+|quite\s+|a\s+bit\s+)?(?:lonely|isolated|alone)\b")


def react(text, kind=None):
    kind = kind or read(text)
    if not kind:
        return None
    options = REACT[kind]
    line = options[zlib.crc32((text or '').encode('utf-8')) % len(options)]
    return (line + ' ' + FOLLOW[kind]).strip()


def check(messages, answer):
    """A reply whose opener contradicts the remark's tone, or that only restates or prompts, gets a reaction in the
    right tone. None when the reply fits or the message is not a remark."""
    if not isinstance(answer, dict) or not isinstance(answer.get('response'), str):
        return None
    users = [m.get('content', '') for m in messages if isinstance(m, dict) and m.get('role') == 'user']
    if not users or len(users[-1]) > 240:
        return None
    last = users[-1].strip()
    if REQUEST.match(last) or TO_CAEL.search(last) or command(last):
        return None                                    # a request, or words to CAEL ("Thank you, that was helpful")
    kind = read(last)
    if not kind:
        return None
    resp = answer['response']
    route = str(answer.get('route', ''))
    if route.startswith(KEEP_ROUTES):
        return None                                    # feelings and stories have their own replies
    good = kind in ('win', 'pleasant', 'silver')
    clash = (good and NEGATIVE_OPENER.search(resp)) or (not good and POSITIVE_OPENER.search(resp))
    elsewhere = False
    if not clash and len(users) > 1:
        return None                                    # later turns lean on the conversation; only a clash is wrong
    if not (clash or GENERIC.search(resp)):
        try:
            from . import goal_frame                    # advice about something else (a snapped zipper -> travel tips)
            elsewhere = not goal_frame._shares_two(last, resp)
        except Exception:
            elsewhere = False
        if not elsewhere:
            return None
    text = react(last, kind)
    if kind == 'mishap':
        tip = _fix_tip(last)
        if tip:                                       # wax on jeans: the reaction, then the first thing to try
            text = REACT['mishap'][1] + ' If you want to rescue it: ' + tip[0].lower() + tip[1:]
    return dict(answer, response=text, route='chat/tone-reaction', replaced_route=route, sources=[],
                details=f'tone of the remark: {kind}')


def _fix_tip(text):
    """The first point of a specific fix card for the mishap, if the deck has one."""
    try:
        from . import cards, general_answer
        card = cards.find([text])
        if card is None or card.generic or card.broad or card.fallback or (card.goal and 'fix' not in card.goal):
            return None
        return general_answer.relevant_first(list(card.points), [text], card)[0]
    except Exception:
        return None
