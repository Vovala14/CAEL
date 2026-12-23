"""Choosing between two options and leaning one way when the question gives a reason to (9 December 2026).

"Pick one: pizza or curry tonight?", "I can't decide between a gym membership and running outside. Thoughts?", "Is it
better to rent or buy a bike for a week-long holiday?", "Should I paint the bedroom blue or grey?". The two options
and the context are read from the sentence shape, in any of the usual forms. What decides the lean comes from word
meanings and the context, never from a list of products:

- keeping something for a while against owning it (verb meanings: "let for money", "get temporarily", "obtain by
  purchase") weighed against how long it is needed (a number and a time unit, "week-long", "every day");
- a small choice for now (both options are dishes, drinks or meals, or the question says tonight or today): pick one
  and give a quick way to check the pick;
- otherwise the points that decide most choices, a way to break a tie, and one question.

Authored rules; no model.
"""
import re

from . import dictionary

OPT = r"(?:an? |the |some |my )?[\w'-]+(?: [\w'-]+){0,4}?"
FORMS = (
    re.compile(r"(?i)\b(?:can'?t|cannot|can not|trying to|struggling to|help me) decide between (?P<a>" + OPT + r") and (?P<b>"
               + OPT + r")(?=\s*(?:for|to|when|at|in|on)\b|\s*[.?!,]|\s*$)(?P<rest>[^.?!]*)"),
    re.compile(r"(?i)\b(?:pick|choose) (?:one|for me)(?: for me)?\s*[:,-]?\s*(?P<a>" + OPT + r") or (?P<b>" + OPT
               + r")(?=\s*(?:for|tonight|today|this|now|at|in|on)\b|\s*[.?!,]|\s*$)(?P<rest>[^.?!]*)"),
    re.compile(r"(?i)\bwhich (?:is|would be|'s) (?:better|best)(?P<c> for [^,?]{2,60})?,?\s+(?P<a>" + OPT + r") or (?P<b>"
               + OPT + r")(?=\s*(?:for|to)\b|\s*[.?!,]|\s*$)(?P<rest>[^.?!]*)"),
    re.compile(r"(?i)\bis it (?:better|wiser|cheaper|smarter) to (?P<a>" + OPT + r") or (?P<b>" + OPT
               + r")(?=\s*(?:for|to|when|if)\b|\s*[.?!,]|\s*$)(?P<rest>[^.?!]*)"),
    re.compile(r"(?i)^\s*(?:so,? |and |ok,? )?(?:should|shall) (?:i|we) (?P<a>" + OPT + r") or (?P<b>" + OPT
               + r")(?=\s*(?:for|to|when|if|because|as|since|while|tonight|today|this)\b|\s*[.?!,]|\s*$)(?P<rest>[^.?!]*)"),
    re.compile(r"(?i)^\s*(?!(?:is|are|was|were|do|does|did|can|could|will|would|should|what|who|how|why|where|when|which)\b)"
               r"(?P<a>" + OPT + r") (?:or|vs\.?|versus) (?P<b>" + OPT + r")(?P<rest>(?: for| tonight| today| this)[^.?!:]*)?\s*[?:]"),
)
NOT_OPTION = re.compile(r"(?i)^(?:not|no|yes|either|neither|something else|anything|nothing|both|this|that|it|me|you)$")
SHORT = r"day|days|night|nights|weekend|weekends|week|weeks|fortnight|month"
LONG = r"years?|decades?|every day|daily|long term|long-term|for good|permanently|every week|weekly|commut\w*"


def _clean(opt):
    return re.sub(r"(?i)^(?:an?|the|some|my)\s+", '', opt.strip(' ,.'))


def read(text):
    """(a, b, context) for a question that asks to choose between two options, else None."""
    q = ' '.join((text or '').replace('’', "'").split())
    for rx in FORMS:
        for sentence in re.split(r"(?<=[.?!])\s+", q):
            m = rx.search(sentence)
            if not m:
                continue
            a, b = _clean(m['a']), _clean(m['b'])
            if not a or not b or NOT_OPTION.match(a) or NOT_OPTION.match(b) or a.lower() == b.lower():
                continue
            # "paint the bedroom blue or grey": the second option fills the same slot as the last word of the first
            wa, wb = a.split(), b.split()
            if len(wa) > 1 and len(wb) == 1:
                head, a = ' '.join(wa[:-1]), wa[-1]
            else:
                head = ''
            # other sentences add context ("We have no car."), but not a tag asking for a view ("Thoughts?")
            others = [s for s in re.split(r"(?<=[.?!])\s+", q) if s != sentence and len(s.split()) > 3
                      and not re.search(r"(?i)\b(?:thoughts?|think|reckon|advice|help me|ideas?)\b", s)]
            context = ' '.join(x.strip() for x in ((m.groupdict().get('c') or ''), m['rest'] or '', *others)
                               if x and x.strip()).strip(' ,.?!')
            context = re.sub(r"(?i)^for\s+", '', context)
            if a[:1].isupper() and sentence.startswith(m['a']) and dictionary.senses(a.split()[0].lower())[0]:
                a = a[0].lower() + a[1:]                   # "Tea or coffee?" -> "tea"
            return a, b, head, context
    return None


def _glosses(word, pos=None, n=3):
    try:
        return [(s[1], s[5]) for s in dictionary.senses(word.lower(), pos)[0][:n]]
    except Exception:
        return []


def _keeps(option):
    """'temporary' for an option whose verb means having something for a while (rent, hire, borrow, lease), 'own' for
    one that means buying it; None otherwise."""
    verb = (option.split() or [''])[0]
    for gloss, _ in _glosses(verb, 'verb', 2):
        if re.search(r"(?i)\b(?:for money|lease|rental|temporarily|term of contract)\b", gloss):
            return 'temporary'
        if re.search(r"(?i)\bpurchase\b", gloss):
            return 'own'
    return None


def _how_long(context):
    """'short' or 'long' from the time the context names, else None."""
    low = context.lower()
    if re.search(r"\b(?:once|twice) a (?:year|month)|\b(?:rarely|occasionally|hardly ever|a few times a year|just once|"
                 r"one-off|one off)\b", low):
        return 'rare'                                  # "used about once a year": seldom, however long the years
    if re.search(rf"\b(?:{LONG})\b", low):
        return 'long'
    m = re.search(rf"\b(?:a|one|two|three|four|five|six|\d+|a few|couple of)?[\s-]*(?:{SHORT})(?:-long)?\b", low)
    if m:
        return 'short'
    if re.search(r"\b(?:once|one-off|one off|for a trip|for the trip|holiday|visit)\b", low):
        return 'short'
    return None


def _small_now(a, b, context):
    """A choice that is small and for now: both options are dishes, drinks or meals, or it is for tonight or today."""
    now = r"(?i)\b(?:tonight|today|this (?:evening|afternoon|morning)|(?:for )?(?:dinner|lunch|breakfast|supper)|right now)\b"
    if re.sub(now, '', context).strip(' ,.'):
        return False                                   # "for my diet", "for the kids' party": a purpose to weigh
    if re.search(now, context):
        return True

    def eaten(option):
        for w in re.findall(r"[A-Za-z]+", option)[-1:]:
            for gloss, hyper in _glosses(w, 'noun', 2):
                if re.search(r"(?i)\b(?:dish|food|meal|beverage|drink|dessert|snack|cuisine)\b", ' '.join(hyper) + ' ' + gloss):
                    return True
        return False
    return eaten(a) and eaten(b)


def lean(text):
    """The reply for a two-way choice, leaning one way when the question gives a reason to. None if not a choice."""
    got = read(text)
    if not got:
        return None
    a, b, head, context = got
    A, B = (f"{head} {a}".strip(), b) if head else (a, b)
    try:
        from .chat_plus import _waits_for
        named = _waits_for(A, B)
    except Exception:
        named = None
    if named:
        return named, 'condition'
    ka, kb = _keeps(a), _keeps(b)
    if {ka, kb} == {'temporary', 'own'}:
        temp, own = (a, b) if ka == 'temporary' else (b, a)
        tv, ov = temp.split()[0].lower(), own.split()[0].lower()
        thing = ' '.join(temp.split()[1:]) or ' '.join(own.split()[1:])
        if not thing:                                  # "We need two folding chairs ... Should we borrow or buy?"
            need = re.search(r"(?i)\b(?:need|want|looking for|have to get)\s+(?:(?:a|an|some|the|two|three|four|five|\d+|"
                             r"new|few|couple of)\s+)*(?:[a-z-]+\s+){0,2}?([a-z-]+?)(?=\s+(?:for|to|by|this|next|tomorrow|"
                             r"today|on|in|at)\b|[.,?!]|$)", text)
            thing = need[1] if need else 'it'
        if thing != 'it':
            thing = re.sub(r"(?i)^(?:an?|some)\s+", 'the ', thing)
            thing = thing if re.match(r"(?i)(?:the|my|your|our|their|his|her)\b", thing) else 'the ' + thing
        ing = lambda v: (v[:-1] if v.endswith('e') and not v.endswith('ee') else v) + 'ing'
        span = _how_long(context)
        if span in ('short', 'rare'):
            return (f"I'd {tv} {thing}. For something you {'use only rarely' if span == 'rare' else 'need only for a short time'}, {ing(tv)} almost always costs "
                    f"less than {ing(ov)}, and you skip storing it, looking after it and selling it on afterwards. "
                    f"{ing(ov).capitalize()} only wins if you'd keep using it after this, often enough that {ing(tv)} "
                    f"it again would cost more than owning one.\n\nWill you use it again after this, and roughly how "
                    f"often?"), 'rent-short'
        if span == 'long':
            return (f"I'd lean towards {ing(ov)} {thing}. With regular use over a long stretch, {ing(tv)} charges add "
                    f"up past the price of owning, and you can sell it on later. {ing(tv).capitalize()} first makes "
                    f"sense only if you're not sure it suits you: a short spell is a cheap trial.\n\nRoughly how "
                    f"often would you use it?"), 'own-long'
        return (f"It turns on how much you'll use it. Add up what {ing(tv)} would cost for every time you expect to "
                f"use it; if that comes to more than the price of {ing(ov)} {thing} (less what you could sell it for "
                f"later), {ov}; if not, {tv}.\n\nHow long, and how often, do you need it?"), 'rent-or-own'
    if _small_now(A, b, context):
        return (f"Go with {a}. It's a small choice for now, so don't spend long on it. Quick check: picture "
                f"yourself with {a} — if you feel a flicker of disappointment, that's your answer and it's {b}. "
                f"If you had one of them recently, have the other."), 'small-now'
    purpose = f" to {head}" if head else ''          # "blue and grey to paint the bedroom"
    if context and len(context.split()) < 8 and '?' not in context:
        purpose += f" for {context}" if not re.match(r"(?i)(?:if|when|because|as|since|while)\b", context) else f", {context}"
    return (f"Between {a} and {b}{purpose}, "
            f"weigh three things:\n\n"
            f"- **Which you'd be glad of later**: picture next week, or next year if it lasts; the one you'd still "
            f"be happy with, or would actually keep up, beats the one that looks better on paper.\n"
            f"- **What each costs you**: money, time and effort, now and to keep it going.\n"
            f"- **Which is easier to undo**: if one is easy to change later, it's the safer one to try first.\n\n"
            f"If they still come out level, imagine I've chosen {a} for you: if that feels like a let-down, go with "
            f"{b}.\n\nWhat matters most to you here?"), 'weigh'


def reply(text):
    got = lean(text)
    if not got:
        return None
    said, kind = got
    return dict(route='chat/choice-lean', response=said, sources=[],
                details=f'choice between two options ({kind}): read from the sentence shape; the lean comes from word '
                        f'meanings and the stated context (choice_lean.py, authored rules; no model).')
