"""One shared record of what the user wants and what is true now.

Every fact has an owner and a field: ``user.budget``, ``Quickbox.price``, ``event.room``. Named options,
option facts, hard constraints, preferences, proposals and requested deliverables are kept apart. A later
statement about an (owner, field) pair replaces that pair only; everything else stays as it was. A proposal
("what if I stretched to $1,200?") is kept as a proposal and never overwrites a confirmed fact. The record
remembers which pairs the latest turn changed, so the answer is recomputed only for what depends on them.

The reader is shape-based: an amount belongs to the option named in its clause, otherwise to the user when the
clause is about the user's own money; a cost part ("fee", "service charge") belongs to its option or to every
option; a day belongs to the option it follows or, after "by/before", to the user as a deadline. No cue phrases
are copied from failing rows.
"""
from __future__ import annotations

import contextvars
import functools
import re
from dataclasses import dataclass, field
from decimal import Decimal

current = contextvars.ContextVar('chat_record_current', default=None)
_lower_words = contextvars.ContextVar('chat_record_lower_words', default=frozenset())


def _bare(word):
    """The word without quotes or a possessive/contracted 's: "Budget's $650" is about the budget."""
    return re.sub(r"['’]s$", '', word.casefold()).strip("'’")


def _common_word(name):
    """A capitalised word the user also writes in lower case ("Step-free access is required" next to "step-free
    access") is an ordinary word, not a name."""
    if len(name.split()) != 1 or not name[:1].isupper():
        return False
    if name.casefold() in _lower_words.get():
        return True
    from .smoke_state import _living_or_food
    plural = name.casefold()
    return plural.endswith('s') and plural[:-1] in _living_or_food()   # "Guests arrive on the 11th": people, not a choice

_MONEY = re.compile(r'(?:\$|USD\s*|£|€)\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?')
_WEEKDAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
_MONTHS = ('january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october',
           'november', 'december')
_DATE = re.compile(r"(?i)\b(?:(?P<wd>monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
                   r"(?P<ab>(?-i:Mon|Tue|Tues|Wed|Thu|Thur|Thurs|Fri|Sat|Sun))\.?(?![\w'])|"
                   r"(?:the\s+)?(?P<ord>\d{1,2})(?:st|nd|rd|th)\b|"
                   r"(?P<mon>january|february|march|april|may|june|july|august|september|october|november|december)"
                   r"\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?)\b")
_TIME = re.compile(r"(?i)\b\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)|\bnoon\b|\bmidday\b|\b\d{1,2}:\d{2}\b")
_NAME = re.compile(r"(?:(?:Ms|Mr|Mrs|Dr)\.?\s+)?[A-Z][\w'’-]*(?:\s+&\s+[A-Z][\w'’-]*|\s+[A-Z0-9][\w'’-]*)*")
# Capitalised words that open sentences or stand for the speaker, never options.
_NOT_NAME = set('''i i'm i'd i've i'll we we're we've we'd my our me us you your the a an this that these those which
what who whom where when why how should could would can will do does did is are was were both two three four five
either neither sorry wait oh ok okay actually correction update also and but so then now just please hi hello hey
thanks thank it it's its there here looking choosing comparing getting picking booking need needs hotels pick choose
write draft change move switch make keep tell help yes no not if what's let let's any each every some none all one
anyway still maybe perhaps hmm um well deadline budget limit cap total options option choice nothing anything everything none nobody for with from about into onto after her his him their them she he they
someone somebody max maximum min minimum ceiling allowance spend spending total'''.split()) | set(_WEEKDAYS) | set(_MONTHS)
_FACT_VERB = re.compile(r"^\s*(?:['’]s(?:\s+(?!is\b|was\b)[a-z]+){0,2}\s+|[a-z]{3,}\s+(?=(?i:is|are|was|costs?|at|for|runs?|comes?|charges?|seats?|"
                        r"fits?|holds?|sleeps?|has|have|arrives?|delivers?|lasts?|weighs?|offers?|includes?|takes?|gets?|uses?)\b|[$£€]))?"
                        r"(?i:\(|:|[$£€]|is\b|was\b|are\b|costs?\b|charges?\b|quoted\b|quotes\b|asks?\b|wants\b|"
                        r"can\b|could\b|will\b|delivers?\b|arrives?\b|ships?\b|fits\b|seats\b|holds\b|sleeps\b|has\b|"
                        r"hasn['’]t\b|have\b|haven['’]t\b|offers\b|comes\b|runs\b|goes\b|lists?\b|listed\b|at\s+[$£€]|for\s+[$£€]|"
                        r"adds?\b|added\b|just\b|also\b|only\b|gets?\b|gives?\b|includes?\b|lasts?\b|feels?\b|seems?\b|"
                        r"looks?\b|sounds?\b|takes?\b|needs?\b|requires?\b|,\s*(?:about\s+|around\s+|only\s+)?[$£€]\s?\d|"
                        r"(?-i:[a-z]{3,}s)\b(?=[^.;!?]*(?:[$£€]\s?\d|\d+(?:\.\d+)?\s?(?:kg|g|lb|km|mi|miles|cm|mm|m|gb|tb|mah|w|kw|l|litres|hours|hrs|mph|kmh)\b)))")
_COST_PART = re.compile(r"(?i)\b(?:fees?|charges?|surcharges?|deposits?|tax(?:es)?|tips?|permits?|tolls?|shipping|postage|"
                        r"commission|markup|insurance)\b(?!\s+(?:[$£€]|about|around|only|just|roughly|me|us|you)\b|\s+[$£€])")
_ADD_ON = re.compile(r"(?i)\b(?:on\s+top|extra|additional|plus|adds?|added|on\s+top\s+of)\b")
_SHARED = re.compile(r"(?i)\b(?:either\s+way|whichever|regardless|no\s+matter|both|same|each|every|all\s+of\s+them)\b")
_PROPOSAL = re.compile(r"(?i)\b(?:what\s+if|if\b|suppose|supposing|hypothetically|thinking\s+(?:out\s+loud|about|of)|"
                       r"might|maybe|perhaps|could\s+(?:i|we)\b|considering)\b")
_OWN_CONDITION = re.compile(r"(?i)\bif\s+(?:i|we)\s+(?:can|could|only|have|need|must|are|['’]re)\b[^.!?]*\?")
_STILL = re.compile(r"(?i)\b(?:still|remains?|unchanged|stays?|same\s+as\s+before)\b")
_NEGATION = re.compile(r"(?i)\b(?:not|no|hasn['’]t|haven['’]t|hasnt|havent|isn['’]t|didn['’]t|doesn['’]t|yet|pending|waiting|unknown|"
                       r"tbd|unsure|still\s+working|working\s+on|to\s+come|to\s+follow)\b")
_PRICE_NOUN = re.compile(r"(?i)\b(?:quote|price|rate|number|cost|figure|fee|estimate|bid)s?\b")
_USER = re.compile(r"(?i)\b(?:i|we|my|our|me|us|i['’]m|we['’]re|i['’]ve|we['’]ve|i['’]d|we['’]d)\b")
_LIMIT_NOUN = re.compile(r"(?i)\b(?:budget|cap|limit|ceiling|max(?:imum)?|allowance|spend(?:ing)?)\b")
# Money the user sets aside for something: the thing after "for" is what the budget covers, never an option or a price.
_SET_ASIDE = re.compile(r"(?i)\b(?:(?:set|put|kept|keep|keeping|setting|putting)\s+aside|allocat\w*|earmark\w*|budget(?:ed|ing)?)\b")
_BUDGET_FOR = re.compile(r"(?i)\b(?:budget|limit|cap|ceiling|allowance|max(?:imum)?|aside|allocated|earmarked|budgeted)\s+(?:\w+\s+){0,2}?for\s*$"
                         r"|^\s*for\s*$|\bfor\s*$")
_PART_OF_BUDGET = re.compile(r"(?i)[$£€][\d,]+(?:\.\d+)?\s+of\s+(?:that|it|this|which|the\s+(?:budget|total|money))\b")
_WHOLE = re.compile(r"(?i)\b(?:whole|total|entire|overall|all[- ]in|everything|altogether|in\s+total|all\s+told)\b")
_FLOOR = re.compile(r"(?i)\b(?:at\s+least|minimum|min\.?|no\s+less\s+than)\b")
_EXCLUSIVE = re.compile(r"(?i)\b(?:under|below|less\s+than|cheaper\s+than)\b")
_PAST_SPEND = re.compile(r"(?i)\b(?:paid|spent|cost\s+me|bought|sold)\b")
_DEADLINE = re.compile(rf"(?i)\b(?P<op>by|before|no\s+later\s+than|until|in\s+time\s+for)\s+(?:the\s+)?(?:next\s+)?(?={_DATE.pattern[4:]})")
_SEATS = re.compile(r"(?i)\b(?:fits|seats|holds|sleeps|takes|carries)\s+(?:up\s+to\s+)?(\d+)\b|\b(\d+)\s+seats\b")
_GROUP = re.compile(r"(?i)\b(?:(?:a\s+)?(?:group|party|team|family|crew)\s+of\s+(\d+)|there\s+(?:are|will\s+be)\s+(\d+)\s+of\s+us|"
                    r"(\d+)\s+of\s+us|we\s+(?:are|['’]re)\s+(\d+)\b|need\s+(?:room|space|seats)\s+for\s+(\d+)|"
                    r"\bfor\s+(\d+)\s+(?:people|persons|guests|passengers|adults|travell?ers|of\s+us)\b|"
                    # "need a van for 7": a bare count after something booked for the group
                    r"\b(?:need|want|book|rent|hire|reserve|seat|fit)\w*\s+(?:a|an|the|one)?\s*[a-z]+(?:\s+[a-z]+)?\s+for\s+(\d+)\b"
                    r"(?!\s*(?:[$£€%:.]\d|dollars|pounds|euros|hours?|days?|nights?|minutes?|weeks?|months?|years?|am|pm|o['’]clock|percent))|"
                    r"^\s*(?:an?\s+)?[A-Za-z][a-z]+(?:\s+[a-z]+)?\s+for\s+(\d+)\b(?!\s*(?:[$£€%:.]\d|dollars|pounds|euros|hours?|days?|nights?|"
                    r"minutes?|weeks?|months?|years?|am|pm|o['’]clock|percent|st|nd|rd|th)\b))")
# a bare number of people doing what guests do: "only 55 can make it now", "62 have signed up", "40 of us are coming"
_HEADS = re.compile(r"(?i)\b(\d+)\s+(?:of\s+(?:us|them)\s+|(?!(?:are|have|has|can|could|will|now|more|of|were|had)\b)(?P<who>[a-z]+)\s+)?(?:(?:can|could|will|'ll)\s+(?:now\s+)?(?:make\s+it|come|attend|be\s+there)|"
                    r"(?:are|have|'ve|'re)?\s*(?:now\s+)?(?:coming|attending|going|signed\s+up|booked|confirmed|replied|said\s+yes|"
                    r"registered|want\s+to\s+come|joining))\b")
_RATING = re.compile(r"(?i)^\s*(?:is|feels|seems|looks|sounds|runs|works)\s+(?:(?:much|far|way|a\s+lot|a\s+bit|slightly|definitely|"
                     r"noticeably|clearly|so\s+much)\s+)?(?P<q>more\s+[a-z]{3,}|[a-z]{3,}er|better|nicer)\b")
_QTY = re.compile(r"(?i)(?<![$£€\d.,])(\d+(?:\.\d+)?)(?:\s*|-)(?P<unit>[a-z]{1,12})\b(?:\s+(?:of\s+)?(?P<noun>[a-z]{3,}))?")
# number words read as digits wherever a count is read ("there are four of us", "two more people")
_NUMBER_WORDS = dict(one=1, two=2, three=3, four=4, five=5, six=6, seven=7, eight=8, nine=9, ten=10, eleven=11, twelve=12,
                     thirteen=13, fourteen=14, fifteen=15, sixteen=16, twenty=20, thirty=30, forty=40, fifty=50)


def _digits(text):
    return re.sub(r"(?i)\b(" + '|'.join(_NUMBER_WORDS) + r")\b(?=\s+(?:of\s+us|more|people|persons|adults|kids|children|"
                  r"guests|teens|teenagers|seniors|toddlers|babies|friends|colleagues|of\s+them)\b)",
                  lambda m: str(_NUMBER_WORDS[m[1].casefold()]), text)


_PEOPLE = r"(?:people|persons|adults|kids|children|guests|teens|teenagers|seniors|toddlers|babies|friends|colleagues|grown-?ups)"
# what the user needs of a measured thing: "I use about 30GB a month", "I need at least 16GB of RAM"
_NEED_QTY = re.compile(r"(?i)\b(?:i|we)\s+(?:only\s+|usually\s+|probably\s+|really\s+)?(?!(?:am|are|have|had|was|were|paid|spent)\b)[a-z]+\s+(?:about|around|roughly|"
                       r"at\s+least|over|more\s+than|up\s+to|maybe|probably|approximately|~)?\s*(\d+(?:\.\d+)?)\s*(?P<unit>[a-z]{1,6})\b"
                       r"(?:\s+(?:of\s+)?(?P<noun>[a-z]{3,}))?")
_LASTS = re.compile(r"(?i)\b(?:lasts?|lasting|runs?\s+for|goes\s+for|battery\s+(?:life\s+)?(?:of|is)|(?:battery\s+)?life\s+of)\s+(?:about\s+|around\s+|up\s+to\s+|roughly\s+)?"
                    r"(\d+(?:\.\d+)?)\s*-?\s*(?:hours?|hrs?|h)\b")
_LAST_NEED = re.compile(r"(?i)\b(?:i|we|it|has\s+to|have\s+to|must|needs?\s+to)\b[^.?!]{0,30}?\b(?:last|run|go)\s+(?:for\s+)?(?:at\s+least\s+)?(?:an?\s+|the\s+)?"
                        r"(?:whole\s+|full\s+)?(\d+(?:\.\d+)?)\s*-?\s*(?:hours?|hrs?|h)\b")
# the user's own activity lasts that long: "my night hikes are about 7 hours", "our flights take up to 9 hours",
# "I'm out for 10 hours", "a 12-hour shift"
_SPAN_NEED = re.compile(r"(?i)\b(?:(?:my|our)\s+(?:[a-z]+\s+){0,2}?[a-z]+\s+(?:is|are|was|were|takes?|lasts?|runs?|goes\s+on)\s+"
                        r"(?:for\s+)?(?:about|around|roughly|up\s+to|over|nearly|almost|usually|often)?\s*|"
                        r"(?:i'?m|we'?re|i\s+am|we\s+are)\s+(?:out|away|on\s+the\s+go|walking|hiking|working|travelling|traveling)\s+for\s+"
                        r"(?:about|around|up\s+to|over)?\s*|(?:i|we)\s+(?:do|work|walk|hike|ride|cycle|drive|travel)\s+(?:an?\s+)?)"
                        r"(\d+(?:\.\d+)?)\s*-?\s*(?:hours?|hrs?|h)\b")
_NOT_UNIT = {'am', 'pm', 'st', 'nd', 'rd', 'th', 'a', 'an', 'the', 'and', 'or', 'of', 'per', 'for', 'to', 'in', 'at', 'on',
             'hour', 'hours', 'hr', 'night', 'nights', 'day', 'days', 'week', 'weeks', 'month', 'months', 'year', 'years',
             'people', 'guests', 'seats', 'of', 'us', 'person', 'minutes', 'mins', 'percent', 'times', 'x', 'k', 'is'}
_DECIDE = re.compile(r"(?i)\bwhat\s+(?:do|should|can|would)\s+(?:i|we)\s+do\b|\bwhat\s+now\b|\bwhat\s+are\s+my\s+options\b|\b(?:which|who|whom)\b[^.?!]*\?|\b(?:should\s+(?:i|we)|pick|choose|recommend|go\s+with|decide|"
                     r"book|hire|rent|buy|get)\b[^.!]*\?|(?:^|[.!?]\s+)(?:please\s+)?(?:(?:help|let)\s+(?:me|us)\s+)?"
                     r"(?:pick|choose|select|decide)\b")
_SELECT = re.compile(r"(?i)\b(?:the|whichever(?:\s+one)?\s+is)\s+(?:[a-z]+er|[a-z]+est|more\s+[a-z]+|less\s+[a-z]+|best|better)\b"
                     r"(?:\s+[a-z]+)?\s+(?:of|between|one|option)\b|\bwhichever\s+(?:one\s+)?is\b")
_MOVE = re.compile(r"(?i)\b(?:move|switch|change|shift|push|make)\s+(?:it|that|the\s+[a-z]+(?:\s+[a-z]+)?)\s+(?:to|into)\s+"
                   r"(?P<value>[^,.;!?]+)")
_DRAFT = re.compile(r"(?i)\b(?:write|draft|compose|prepare)\b[^.?!]*\b(?:invite|invitation|email|message|note|announcement|"
                    r"reminder)\b")
_EDIT = re.compile(r"(?i)\b(?:change|move|switch|update|make)\s+(?:the\s+)?(?P<field>room|venue|location|place|date|day|time)\s+"
                   r"(?:to|into|for)\s+(?P<value>[^,.;!?]+)")
_ROOM = re.compile(r"(?i)\b(?:in|at)\s+(?P<room>(?:room|hall|suite|studio)\s+[\w-]+|[A-Z][\w'’-]*(?:\s+[A-Z0-9][\w'’-]*)*)")
_RECIPIENT = re.compile(r"(?i)\b(?:to|for)\s+(?P<who>(?:the\s+)?[\w'’-]+(?:\s+[\w'’-]+)?\s+(?:team|group|club|class|committee|"
                        r"department|crew|staff|family|neighbors|neighbours|friends|parents)|everyone|all\s+staff)\b")
_TITLE = re.compile(r"(?i)\bfor\s+(?:our|the|a|my)\s+(?P<title>[\w'’ -]{2,40}?)(?=\s+(?:on|at|in|this|next|tomorrow)\b|[.,;!?]|$)")


_ABBREV = dict(mon='Monday', tue='Tuesday', tues='Tuesday', wed='Wednesday', thu='Thursday', thur='Thursday',
               thurs='Thursday', fri='Friday', sat='Saturday', sun='Sunday')


def day_text(found):
    """A day as people write it in full: "Thu" is Thursday."""
    if found['ab']:
        return _ABBREV[found['ab'].casefold()]
    if found['wd']:
        return found['wd'].capitalize()
    return found[0].strip()


# Step-free / wheelchair access of a place or vehicle, from what the sentence says about getting in.
_ACCESS_YES = re.compile(r"(?i)\b(?:ramps?|lifts?|elevators?|step[- ]free|level\s+(?:access|entry|entrance)|ground[- ]floor|"
                         r"(?:street|ground)[- ]level|at\s+grade|no\s+steps|"
                         r"wheelchair[- ](?:accessible|friendly)|wheelchair\s+access|accessible\s+(?:entrance|entry))\b")
_ACCESS_NO = re.compile(r"(?i)\b(?:no|without|lacks?|not|isn['’]t|missing)\s+(?:a\s+|any\s+|an\s+)?(?:\w+\s+)?"
                        r"(?:ramps?|lifts?|elevators?|step[- ]free|wheelchair|accessible|access)\b|\binaccessible\b")
_STAIRS = re.compile(r"(?i)\b(?:stairs|steps|staircase|flights?\s+of\s+stairs|basement|upstairs|downstairs|walk-?up|"
                     r"(?:second|third|fourth|fifth|upper|top|2nd|3rd|4th|5th)\s+floor)\b")
# "No idea whether it has steps": the access is unknown, not stated.
_UNSURE = re.compile(r"(?i)\b(?:no\s+idea|not\s+sure|unsure|(?:don['’]?t|do\s+not|doesn['’]?t)\s+know|can['’]?t\s+tell|unclear|"
                     r"no\s+clue|wonder(?:ing)?\s+(?:if|whether)|need\s+to\s+(?:check|ask))\b")
_NEEDS_ACCESS = re.compile(r"(?i)\b(?:wheelchairs?|walkers?|mobility\s+scooter|step[- ]free|accessible|"
                           r"(?:can['’]?t|cannot|can\s+not|unable\s+to|isn['’]t\s+able\s+to|not\s+able\s+to)\s+(?:do|manage|climb|use|walk\s+up)\s+"
                           r"(?:the\s+)?(?:stairs|steps)|no\s+(?:stairs|steps))\b")


def access_of(text):
    """True when the text says there is a step-free way in, False when it says there is none, else None."""
    if _UNSURE.search(text):
        return None
    if re.search(r"(?i)\b(?:no|without|free\s+of|zero)\s+(?:any\s+)?(?:steps|stairs)\b", text):
        return True                         # "no steps" is a step-free way in
    if _ACCESS_NO.search(text):
        return False
    feature = _ACCESS_YES.search(text)
    if feature and re.search(r"(?i)\b(?:broken|out\s+of\s+(?:order|service)|not\s+working|isn['’]t\s+working|closed|"
                             r"down|under\s+repair|being\s+repaired|unavailable)\b", text[feature.start():]):
        return False                        # "the lift is broken": no step-free way in for now
    if feature:
        return True
    if _STAIRS.search(text):
        return False
    return None


# A day the user sets as a limit, in any of the usual shapes. Returns (day, exclusive) or None.
_DAY = r"(?:the\s+)?(?:next\s+)?(?P<lday>" + re.sub(r"\(\?P<(\w+)>", r"(?:", _DATE.pattern[4:]) + r")"
_LIMIT_DAY = [
    (re.compile(rf"(?i)\b(?P<op>by|before|no\s+later\s+than|not\s+later\s+than|until|in\s+time\s+for|at\s+the\s+latest\s+on)\s+{_DAY}"), None),
    (re.compile(rf"(?i)\b(?:later\s+than|after)\s+{_DAY}[^.?!]{{0,25}}\btoo\s+late\b"), False),
    (re.compile(rf"(?i){_DAY}\s+(?:is|would\s+be)\s+(?:already\s+)?too\s+late\b"), True),
    (re.compile(rf"(?i){_DAY}\s+is\s+the\s+(?:last|latest|final)\b"), False),
    (re.compile(rf"(?i)\bdeadline\b[^.?!$]{{0,30}}?\b(?:is|of|on|to|now|:)\s+{_DAY}"), False),
    (re.compile(rf"(?i)\bdeadline\s+{_DAY}"), False),
]


_CLOCK = re.compile(r"(?i)\b(\d{1,2})(?::(\d\d))?\s*(am|pm|a\.m\.|p\.m\.)(?![\w])")
_LIMIT_CLOCK = re.compile(r"(?i)\b(?P<op>by|before|no\s+later\s+than|not\s+later\s+than|until)\s+(?P<clock>\d{1,2}(?::\d\d)?\s*"
                          r"(?:am|pm|a\.m\.|p\.m\.))(?![\w])")


def clock_text(found):
    """A clock time written one way: "7 pm", "7:30 pm"."""
    half = found[3].casefold().replace('.', '')
    return f"{int(found[1])}{':' + found[2] if found[2] else ''} {half}"


def limit_clock(text):
    """A latest time of day the user gives ("by 8 pm"): (time, exclusive, span) or None."""
    found = _LIMIT_CLOCK.search(text)
    if not found:
        return None
    return clock_text(_CLOCK.search(found['clock'])), found['op'].casefold() == 'before', found.span()


_OPEN_ALL = re.compile(r"(?i)\b(?:open\s+(?:24\s*(?:hours|hrs|h|/\s*7|-?7)|all\s+(?:day\s+and\s+)?night|round\s+the\s+clock|around\s+the\s+clock)|24/7|24-hour)\b")
_OPEN_UNTIL = re.compile(r"(?i)\b(?:open\s+(?:until|till|til|to|up\s+to)|clos(?:es|ing)\s+(?:at\s+)?|shuts?\s+(?:at\s+)?|"
                         r"(?:runs?|goes|lasts?|finish(?:es)?|ends?|is\s+on|are\s+on)\s+(?:until|till|til|to)\s+|(?:pick-?up|collection)\s+(?:is\s+)?by\s+)\s*"
                         r"(?P<clock>midnight|noon|\d{1,2}(?::\d\d)?\s*(?:am|pm|a\.m\.|p\.m\.))")


def _minutes(clock):
    """'10pm' -> 1320, 'midnight' -> 1440; a small-hours closing ('2am') counts as after midnight."""
    clock = clock.strip().casefold()
    if clock == 'midnight':
        return 1440
    if clock == 'noon':
        return 720
    found = _CLOCK.search(clock)
    if not found:
        bare = re.fullmatch(r"(\d{1,2}):(\d\d)", clock)
        if bare and 1 <= int(bare[1]) <= 12:      # "at 5:30" with no am/pm: before 8 reads as the afternoon or evening
            h = int(bare[1]) % 12 + (12 if int(bare[1]) < 8 else 0)
            return h * 60 + int(bare[2])
        return None
    h, m, half = int(found[1]), int(found[2] or 0), found[3].casefold().replace('.', '')
    h = (h % 12) + (12 if half == 'pm' else 0)
    return h * 60 + m


def open_until(text):
    """The time an option stops being available: "open until 10pm", "closes at 9", "open 24 hours"."""
    from .message_tasks import ALL_DAY
    if _OPEN_ALL.search(text):
        return ALL_DAY
    found = _OPEN_UNTIL.search(text) or _OPEN_RANGE_END.search(text)
    if not found:
        return None
    value = _minutes(found['clock'])
    return value + 1440 if value is not None and value <= 6 * 60 else value


_OPEN_FROM = re.compile(r"(?i)\b(?:opens?\s+(?:at\s+|from\s+)?|open\s+(?:from\s+)?(?=\d{1,2}(?::\d\d)?\s*(?:am|pm|a\.m\.|p\.m\.)\s*(?:to|until|till|-|–))|"
                        r"(?<![\d:])(?=\d{1,2}(?::\d\d)?\s*(?:am|pm)\s*[-–]\s*\d{1,2}(?::\d\d)?\s*(?:am|pm)\b(?!\s+(?:slot|delivery|window))))"
                        r"(?P<clock>noon|\d{1,2}(?::\d\d)?\s*(?:am|pm|a\.m\.|p\.m\.))")
_OPEN_RANGE_END = re.compile(r"(?i)(?:\bopen\s+(?:from\s+)?\d{1,2}(?::\d\d)?\s*(?:am|pm|a\.m\.|p\.m\.)\s*(?:to|until|till|-|–)|"
                             r"(?<![\d:])\d{1,2}(?::\d\d)?\s*(?:am|pm)\s*[-–](?=\s*\d{1,2}(?::\d\d)?\s*(?:am|pm)\b(?!\s+(?:slot|delivery|window))))\s*"
                             r"(?P<clock>midnight|noon|\d{1,2}(?::\d\d)?\s*(?:am|pm|a\.m\.|p\.m\.))")


def open_from(text):
    """The time an option starts being available: "opens at 6am", "open 10am to 7pm"."""
    found = _OPEN_FROM.search(text)
    return _minutes(found['clock']) if found else None


def without_hours(text):
    return _OPEN_FROM.sub(' ', _OPEN_RANGE_END.sub(' ', _OPEN_UNTIL.sub(' ', _OPEN_ALL.sub(' ', text))))


_EARLIEST = re.compile(r"(?i)\b(?:can'?t|cannot|can\s+not|won'?t\s+be\s+able\s+to|not\s+able\s+to|unable\s+to)\s+(?:\w+\s+){0,3}?"
                       r"(?:before|until|till|earlier\s+than)\s+(?P<clock>\d{1,2}(?::\d\d)?\s*(?:am|pm|a\.m\.|p\.m\.))|"
                       r"\b(?:not|only)\s+(?:free|available|back|home|off)\s+(?:until|till|after|from)\s+(?P<clock2>\d{1,2}(?::\d\d)?\s*(?:am|pm))")
_USE_AT = re.compile(r"(?i)\b(?:I|we|my|our)\b[^.;!?$£€]{0,40}?\b(?:at|around|from|after)\s+(?P<clock>midnight|\d{1,2}(?::\d\d)?\s*(?:am|pm|a\.m\.|p\.m\.)|\d{1,2}:\d\d\b)")


def _clock_after_owner(clause):
    """The time an option is available, when it gives no day: "a table at 7 pm"."""
    limit = limit_clock(clause)
    for found in _CLOCK.finditer(clause):
        if limit and limit[2][0] <= found.start() < limit[2][1]:
            continue
        return clock_text(found)
    return None


def limit_day(text):
    then = re.search(r"(?i)\b(?P<op>by|before|no\s+later\s+than|until)\s+then\b", text)
    if then:                                # "guests arrive on the 11th, so … before then": the day named earlier
        days = [d for d in _DATE.finditer(text[:then.start()])]
        if days:
            return day_text(days[-1]), then['op'].casefold() == 'before', (days[-1].start(), then.end())
    for pattern, exclusive in _LIMIT_DAY:
        found = pattern.search(text)
        if found:
            day = _DATE.search(found['lday'])
            op = (found.groupdict().get('op') or '').casefold()
            return day_text(day), (op == 'before') if exclusive is None else exclusive, found.span()
    return None


def _plain_amounts(text):
    """Amounts and labels in the shape the readers take: "1150 dollars" is $1150, "40 quid" is £40, and a list label
    ("Option one: Kestrel, ...") is not part of the option's name."""
    text = re.sub(r"(?i)\b(\d{1,3}(?:,\d{3})+|\d+)(\.\d{1,2})?\s*(dollars|bucks|usd|pounds|quid|gbp|euros|eur)\b",
                  lambda m: {'dollars': '$', 'bucks': '$', 'usd': '$', 'pounds': '£', 'quid': '£', 'gbp': '£'}.get(m[3].casefold(), '€')
                  + m[1] + (m[2] or ''), text)
    return re.sub(r"(?i)\b(?:option|choice|number|no\.)\s+(?:one|two|three|four|[1-4]|[a-d])\s*[:)\-–]\s*", '', text)


def money(text):
    found = _MONEY.search(text)
    return Decimal(found[1].replace(',', '') + ('.' + found[2] if found[2] else '')) if found else None


def amounts(text):
    return [Decimal(m[1].replace(',', '') + ('.' + m[2] if m[2] else '')) for m in _MONEY.finditer(text)]


def date_key(text):
    """A comparable key for a day: weekdays compare with weekdays, dated days with dated days."""
    found = _DATE.search(text or '')
    if not found:
        return None
    if found['wd'] or found['ab']:
        name = day_text(found)
        return ('week', _WEEKDAYS.index(name.casefold()), name)
    if found['ord']:
        day = int(found['ord'])
        return ('month', day, f"the {found[0].strip().split()[-1]}")
    return ('year', _MONTHS.index(found['mon'].casefold()) * 40 + int(found['day']), f"{found['mon'].capitalize()} {found['day']}")


@dataclass
class Fact:
    owner: str
    field: str
    value: object
    turn: int
    text: str
    status: str = 'stated'          # stated | corrected | proposed | unknown
    was: object = None              # the value this fact replaced, if any


@dataclass
class Record:
    options: list = field(default_factory=list)          # display names, first-mention order
    facts: dict = field(default_factory=dict)            # (owner_key, field) -> Fact
    proposals: list = field(default_factory=list)        # Facts that were only floated
    preferences: list = field(default_factory=list)      # dicts: {'field','direction'} / {'quality','rated'} / {'quantity'}
    deliverables: list = field(default_factory=list)     # ('decide'|'draft', turn)
    changed: set = field(default_factory=set)            # (owner_key, field) changed by the latest user turn
    turns: int = 0
    log: list = field(default_factory=list)              # (turn, stage, detail) for tracing
    comparison: list = field(default_factory=list)       # the deciding facts behind the last decision
    access_word: str = 'step-free access'                # how the user named their access need
    described: set = field(default_factory=set)          # options named by description ("the upstairs room")

    # ---- facts
    def get(self, owner, name, default=None):
        fact = self.facts.get((owner.casefold(), name))
        return default if fact is None else fact.value

    def put(self, owner, name, value, turn, text, status='stated'):
        key = (owner.casefold(), name)
        previous = self.facts.get(key)
        if previous is not None and previous.value == value and previous.status == status:
            return False
        self.facts[key] = Fact(owner, name, value, turn, text,
                               'corrected' if previous is not None and status == 'stated' else status,
                               previous.value if previous is not None else None)
        if previous is not None or turn == self.turns - 1:
            self.changed.add(key)
        self.log.append((turn, 'update', f"{owner}.{name} = {value!r}" + (f" (was {previous.value!r})" if previous else '')))
        return True

    def add_option(self, name):
        if name.casefold() not in (option.casefold() for option in self.options):
            self.options.append(name)

    def option(self, text):
        """The option a mention refers to, allowing a shared head noun to be dropped ("Haven" for "Haven sofa")."""
        folded = re.sub(r"^(?:the|a|an)\s+", '', text.casefold().strip())
        for name in self.options:
            if name.casefold() == folded:
                return name
        for name in self.described:
            if folded in {alias.casefold() for alias in _aliases(name, self.options)}:
                return name
        heads = {name.split()[-1].casefold() for name in self.options if len(name.split()) > 1}
        for name in self.options:
            if len(heads) == 1 and len(name.split()) > 1 and name.rsplit(' ', 1)[0].casefold() == folded:
                return name
            if folded.startswith(name.casefold() + ' ') or name.casefold().startswith(folded + ' '):
                longer = text.strip() if len(folded) > len(name) else name
                if re.search(r"\s(?:[A-Z]|\d{1,3}|[A-Z]\d|I{1,3}|IV|V)$", re.sub(r"^(?:the|a|an)\s+", '', longer, flags=re.I)):
                    continue                  # "Plan A" and "Plan B" are two options, not "the plan" said twice
                return name
        return None

    # ---- views
    def constraints(self):
        return {name: fact for (owner, name), fact in self.facts.items() if owner == 'user' and fact.status != 'proposed'}

    def option_facts(self, name):
        return {fname: fact for (owner, fname), fact in self.facts.items() if owner == name.casefold()}

    def event(self):
        return {name: fact.value for (owner, name), fact in self.facts.items() if owner == 'event'}

    def wants(self, kind):
        return any(deliverable == kind for deliverable, _ in self.deliverables)

    def last_asks(self, kind):
        return any(deliverable == kind and turn == self.turns - 1 for deliverable, turn in self.deliverables)

    def priced(self):
        return [name for name in self.options if self.option_facts(name)]


# ----------------------------------------------------------------------------------------------------------- reader

def _clauses(text):
    """Sentences, then clauses that start a new owner: a new name, "the X", or the user."""
    text = re.sub(r"\s+", ' ', text.replace('’', "'"))
    for sentence in re.split(r'(?<!\bMr\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bSt\.)(?<!\bMrs\.)(?<=[.!?])\s+(?=[A-Za-z0-9"\'(])', text):
        pieces = re.split(r"\s*;\s*|:\s+(?=(?:the\s+)?[A-Z])|,?\s+(?:and|but|while|whereas)\s+(?=(?:the\s+)?[A-Z]|(?:i|we|my|our)\b)|,\s+or\s+(?=(?:the\s+)?[A-Z][\w'-]+)|\s+(?:or|vs\.?|versus)\s+(?=(?:the\s+)?[A-Z][\w'-]*(?:\s+[A-Za-z0-9][\w'-]*)?\s+(?:is\s+|at\s+|for\s+|costs?\s+)?[$£€\d])"
                          r"|,\s+(?=(?:the\s+)?[A-Z][\w'-]*(?:\s+&\s+[A-Z][\w'-]*|\s+[A-Z0-9][\w'-]*)*(?:\s+[a-z]{3,})?\s+(?:is|are|was|were|costs?|"
                          r"charges?|quoted|at|asks?|wants?|can|delivers?|arrives?|has|have|fits?|seats?|gives?|offers?|includes?|comes?|runs?|sleeps?|"
                          r"holds?|opens?|closes?|takes?|gets?|starts?|weighs?|lasts?|measures?|uses?|folds?|needs?)\b)"
                          r"|,\s+(?=(?:and\s+)?(?:i|we|my|our)\b)|,\s+(?=[A-Z][\w'-]*(?:\s+[A-Z0-9][\w'-]*)*\s*:)"
                          r"|,\s+(?=[A-Z][\w'-]*(?:\s+[a-z]{3,})?\s+[$£€])|\s+or\s+(?=the\s+[a-z]+(?:\s+[a-z]+)?\s+(?:for|at|is)\s+[$£€])"
                          r"|,?\s+(?:and|but|while)\s+(?=the\s+[a-z]+(?:\s+[a-z]+)?\s+(?:is|costs?|runs|comes)\s+(?:only\s+|just\s+)?[$£€])",
                          sentence)
        for piece in pieces:
            if piece and piece.strip(' ,.'):
                yield piece.strip()


_COMMON_OPTION = re.compile(r"(?i)\bthe\s+(?P<np>(?-i:[a-z]+(?:\s+[a-z]+)?))\s+"
                            r"(?:is|was|costs?|comes\s+to|runs|for|at)\s+(?:only\s+|just\s+|about\s+)?[$£€]")


# ---- options named by description: "the upstairs room", "the studio by reception", "Long table at the back: 10 seats"
_PLACE_PREP = r"(?:by|near|on|at|above|below|across|in|next\s+to|behind|over|under|off|beside|opposite|facing|downtown|uptown)"
_FACT_START = re.compile(r"\s*(?:\(|:|,\s*(?:[$£€]|\d)|\s+(?:is|are|was|costs?|charges?|asks?|quotes?|has|have|seats|holds|fits|"
                         r"sleeps|can|could|will|takes|comes|runs|offers|opens|gets|finishes|delivers?|arrives?|sits|starts?|"
                         r"leaves?|departs?)\b)")
_DESCRIBED = re.compile(r"(?:(?<![\w'’])(?:[Tt]he|[Aa]n?)\s+|(?:^|(?<=[.;:?!])\s*|(?<=^)|(?<=\bor)\s+)(?=[A-Za-z]))"
                        r"(?P<core>[A-Za-z][a-z'’-]*(?:\s+(?:[a-z][a-z'’-]*|[A-Z][a-z'’-]+(?=\s+[A-Z]|\s*[,.:;(]|\s+(?:is|has|can|costs?)\b)"
                        r"|[A-Z][a-z'’-]+\s+[A-Z][a-z'’-]+)){0,6}?)(?=" + _FACT_START.pattern + r")")
_RELATIVE = re.compile(r"\s+(?:my|our|your|his|her|their|i|we|you|that|which|who|whom|where)\b.*$")
_REQUIREMENT = re.compile(r"(?i)\b(?:must|need|needs|needed|require[sd]?|required|has\s+to|have\s+to|by\s+then|before\s+then|"
                          r"too\s+late|at\s+the\s+latest|deadline)\b")
_NOT_HEAD = set('''one ones thing things option options choice choices place places price cost total most least rest other
others same first second last next which what whole party event day date time'''.split())


def _option_fact(text):
    """Does this stretch state something an option can have: a price, a day, a size, a way in?"""
    return bool(money(text) is not None or _DATE.search(text) or _SEATS.search(text) or access_of(text) is not None
                or re.search(r"(?i)\b\d+\s*(?:seats?|people|guests|places)\b|\b\d{1,2}(?::\d\d)?\s*(?:am|pm)\b", text))


def _described_in(sentence):
    """Phrases that stand for an option by what it is rather than what it is called. Each must be followed at once by a
    fact about it (or a list colon), and the stretch it heads must state an option fact, not a requirement."""
    found = []
    matches, position = [], 0
    while position < len(sentence):
        match = _DESCRIBED.search(sentence, position)
        if not match:
            break
        matches.append(match)
        position = match.start() + 1          # a rejected long phrase must not hide a shorter one inside it
    taken = []
    for match in matches:
        if any(a <= match.start('core') < b for a, b in taken):
            continue
        core = match['core'].strip()
        article = re.match(r"(?i)(?:the|an?)\s+", core)
        if article:                             # "Option one: the studio …": the label's article starts the phrase
            core = core[article.end():]
        bare = _RELATIVE.sub('', core).strip()
        words = bare.split()
        if not words or any(ch.isdigit() for ch in bare):
            continue
        lead = sentence[:match.start()].rstrip()
        if re.search(r"(?i)\b(?:booking|book|choosing|choose|picking|pick|need|needs|want|wants|looking\s+for|hiring|hire|renting|rent|"
                     r"buying|buy|finding|find|getting|get)$", lead):
            continue                            # "Booking a room for a christening lunch": what the user is after, not an option
        if re.search(r"(?i)\bfor$", lead) and re.match(r"(?i)\s*(?:(?:i|we)(?:'m|'re|\s+am|\s+are)?\s+)?(?:booking|choosing|picking|planning|"
                                                     r"hiring|renting|buying|finding|looking|getting|need|want)\b|"
                                                     r"\s*(?:two|three|four|\d+|a\s+few|some|several)\s+[a-z]+s\b", sentence) \
                or re.fullmatch(r"(?i)\s*(?:(?:a|an|the)\s+)?[a-z]+(?:\s+[a-z]+)?\s+for", lead):
            continue                            # "... a room for a christening lunch": what it is for
        determiner = bool(article or re.match(r"(?i)(?:the|an?)\s", match[0]))
        if not determiner and re.search(r"(?i)\s(?:for|suitable\s+for)\s+(?:a|an|the|my|our|his|her|their|\d+)\b", ' ' + bare):
            continue                            # "Room for a christening, 70 guests": what is needed, said by its purpose
        if article:
            lead = (lead + ' x').rstrip('x').rstrip()
        if not determiner and not (lead == '' or lead[-1:] in '.;:?!' or re.search(r"\bor$", lead)):
            continue
        if re.search(r"(?:^|\s)(?:Mr|Ms|Mrs|Dr|St|Prof)\.$", lead):
            continue                            # "Dr. Lin's office": a title's full stop does not start a new phrase
        # without "the", a list label: lower-case words after the first ("Long table at the back:")
        if not determiner and (len(words) < 2 or not words[1][:1].islower()) and words[0].casefold() not in _lower_words.get():
            continue
        if _bare(words[0]) in _NOT_NAME and not (determiner and words[0].casefold() == 'one'):
            continue
        place = re.search(rf"\s+{_PLACE_PREP}\b", ' ' + bare)
        thing = (' ' + bare)[:place.start()].strip() if place and place.start() > 0 else bare
        head = (thing.split() or [''])[-1].casefold()
        if not head or (head in _NOT_HEAD and not place and len(thing.split()) == 1) or _LIMIT_NOUN.fullmatch(head) \
                or _COST_PART.fullmatch(head) or _PRICE_NOUN.fullmatch(head) or head in _NOT_NAME and head != 'one':
            continue
        if any(_bare(word) in ('i', 'we', 'you', 'my', 'our', 'should', 'would', 'could', 'which', 'what', 'and', 'or', 'but',
                               'while', 'than', 'per', 'each', 'every') for word in words):
            continue
        if re.search(r"\b(?:for|of)\s+(?:the\s+)?[A-Z]", bare) or _PRICE_NOUN.match(bare) \
                or re.match(r"(?i)(?:\w+\s+)?(?:date|day|time|deadline|delivery|arrival|handover|start|finish)\b", bare):
            continue                            # "the price for Nacre", "the handover date for Amber": a property of a name
        if head in ('steps', 'stairs', 'staircase', 'step', 'lift', 'lifts', 'elevator', 'ramp', 'door', 'doors', 'entrance',
                    'entry', 'access') or re.fullmatch(r"(?i)step[- ]free|level", head):
            continue                            # "the steps at the door": a feature of an option, not one
        if re.search(r"(?i)\b(?:need|needs|want|wants|require|requires|looking\s+for|after|seeking)$", lead):
            continue                            # "we need a coach that seats 40": what they need, not one on offer
        if re.search(r"(?i)\bfor$", lead) and (_LIMIT_NOUN.search(sentence) or _SET_ASIDE.search(sentence)):
            continue                            # "the budget for the whole party is $900": what the money covers
        opening = lead == '' or lead[-1:] in '.;:?!(' or re.search(r"(?i)\b(?:or|either|between|vs\.?|versus)$", lead)
        named = [n for n, st, _ in _names_in(sentence) if st < match.start() and n[:1].isupper() and not _common_word(n)]
        contrast = re.search(r"(?i)\b(?:but|though|although|except|yet)$", lead)
        if not opening and named and contrast:
            continue                            # mid-sentence after a named option: it describes that option
        rest = sentence[match.end('core'):]
        if not determiner and re.match(r"\s*:\s*(?:the\s+)?[A-Z][\w'&-]*(?:\s+[A-Z0-9&][\w'-]*)*\s*(?:\(|:|,|[$£€]|is\b|has\b|costs?\b|seats\b)",
                                       rest):
            continue                            # "Hall hire: Grange Hall is $300": a heading over named options
        rest = re.sub(r"^\s*\(([^)]*)\)", r" \1;", rest)       # "(… $120, no lift)" belongs to the phrase before it
        stop = re.search(r"(?<=[a-z0-9)])\s*(?:;|\.\s|\?|!|,?\s+(?:and|but|or|while|whereas)\s+(?:the|a|an)\s)|"
                         r"\s(?:or|and)\s+(?:the|a|an)\s", rest)
        stretch = rest[:stop.start()] if stop else rest
        own = _USER_TURN.search(stretch)
        if own and own.start() == 0:
            continue
        if _REQUIREMENT.search(stretch[:own.start()] if own else stretch) or not _option_fact(stretch[:own.start()] if own else stretch):
            continue
        name = bare if determiner or not bare[:1].isupper() or (len(words) > 1 and words[1][:1].isupper()) \
            else bare[0].lower() + bare[1:]
        begin = match.end('core') - len(core)
        found.append((name, begin, begin + len(core)))
        taken.append((begin, begin + len(core)))
    return found


def _aliases(name, options):
    """Shorter ways a described option comes back: "the studio", "the upstairs one", "the round table"."""
    if name[:1].isupper():
        return {name}
    place = re.search(rf"\s+{_PLACE_PREP}\b", ' ' + name)
    thing = (' ' + name)[:place.start()].strip() if place and place.start() > 0 else name
    words = thing.split()
    found = {name, thing}
    if len(words) > 1:
        found.add(words[-1])
        found.add(' '.join(words[:-1]) + ' one')
    others = [o for o in options if o != name]
    unique = set()
    for alias in found:
        if alias in ('one', 'place') or (alias != name and alias.split()[-1] == 'one' and len(alias.split()) == 1):
            continue
        clash = any(re.search(rf"(?i)(?<![\w])(?:{re.escape(alias)})(?![\w])", other) or
                    alias.casefold() in {a.casefold() for a in _alias_seed(other)} for other in others)
        if alias == name or not clash:
            unique.add(alias)
    return unique


def _alias_seed(name):
    place = re.search(rf"\s+{_PLACE_PREP}\b", ' ' + name)
    thing = (' ' + name)[:place.start()].strip() if place and place.start() > 0 else name
    words = thing.split()
    seed = {name, thing}
    if len(words) > 1:
        seed |= {words[-1], ' '.join(words[:-1]) + ' one'}
    return seed


@functools.lru_cache(maxsize=2048)
def _people_word(word):
    """A plural noun the dictionary files under person ("pupils", "kids", "players", "volunteers")."""
    word = word.casefold()
    if word in ('guests', 'people', 'persons', 'attendees', 'adults', 'visitors', 'passengers', 'diners', 'delegates', 'children'):
        return True
    try:
        from . import unseen_compose
        single = next((b for b in __import__('cael_unified.dictionary', fromlist=['bases']).bases(word)[1:]), word.rstrip('s'))
        return unseen_compose._is_person(single)
    except Exception:
        return False


@functools.lru_cache(maxsize=2048)
def _place_or_thing(word):
    """The dictionary files the noun under a place, building, vehicle or made thing ("hall", "van", "barn"), not an
    attribute of one ("rate", "price", "offer")."""
    try:
        from . import unseen_compose
        senses = unseen_compose._noun_senses(word.lower())[:2]
        return any(unseen_compose._reaches(sense, {'artifact', 'structure', 'building', 'area', 'facility', 'room',
                                                    'vehicle', 'establishment', 'place', 'location', 'region', 'land',
                                                    'conveyance', 'construction'}, depth=5)
                   for sense in senses)
    except Exception:
        return False


def _noun_first(word):
    """The word's first dictionary sense is a noun ("hall", "barn"), not a verb or an adjective."""
    from . import dictionary
    try:
        senses = dictionary.senses(word)[0] or []
    except Exception:
        return False
    return bool(senses) and senses[0][0] == 'noun'


def _names_in(clause):
    """Option-like names in a clause: capitalised, not a sentence opener, and either mid-clause or followed by a fact."""
    found = []
    common = _COMMON_OPTION.search(clause)
    if common and not _LIMIT_NOUN.search(common['np']) and not _COST_PART.search(common['np']) \
            and not _PRICE_NOUN.search(common['np']):
        found.append((common['np'], common.start('np'), True))
    for match in _NAME.finditer(clause):
        name = match[0].strip()
        words = name.split()
        while words and _bare(words[0]) in _NOT_NAME:
            words.pop(0)
        while len(words) > 1 and _bare(words[-1]) in _NOT_NAME and len(words[-1]) > 1:
            words.pop()
        owned = None
        if words and re.search(r"['’]s$", words[-1]):
            rest = clause[match.end():]
            owned = re.match(r"\s+([a-z]{3,})\b", rest)
            if owned and _FACT_VERB.match(rest[owned.end():]) and _noun_first(owned[1]) and _place_or_thing(owned[1]):
                words.append(owned[1])            # "St Anne's hall holds 100": the hall is the option, St Anne's says whose
            elif not re.match(r"\s+(?:is|was|has|offers|costs|charges|can|will|serves|takes)\b", rest):
                words[-1] = re.sub(r"['’]s$", '', words[-1])
        if not words or not words[0][:1].isupper():
            continue
        name = ' '.join(words)
        start = clause.find(name, match.start())
        if re.match(r"(?i)^(?:room|hall|suite|studio)\s+\w+$", name) or _common_word(name):
            continue
        if re.search(r"\d\s?$", clause[:start]) and len(words) == 1:
            continue                              # "15GB", "40 GB", "4K": a unit of a measurement, not an option
        opener = not clause[:start].strip(' "(').casefold() in ('', 'the', 'a', 'an') or True
        followed = _FACT_VERB.match(clause[start + len(name):])
        if clause[:start].strip(' "(') in ('', 'the', 'The', 'a', 'A', 'an', 'An') and not followed:
            continue
        found.append((name, start, bool(followed) or bool(opener)))
    return found


def _owner(record, clause):
    """The option a clause is about: the first name in it that is (or can become) an option."""
    described = [(start, end, name) for start, end, name in _mentions(record, clause) if name in record.described
                 and not re.match(r"\s+(?:[A-Z]|\d{1,3}|[A-Z]\d)\b", clause[end:])]   # "Plan A": a name, not "the plan"
    if described:
        start, end, name = described[0]
        named = [(n, s) for n, s, _ in _names_in(clause) if s < start and not record.option(n)
                 and not any(a <= s < b for a, b, _ in described)]
        if not named:
            return name, start
    for name, start, _ in sorted(_names_in(clause), key=lambda item: item[1]):
        known = record.option(name)
        if known:
            return known, start
        return name, start
    for name in record.options:
        for alias in {name, name.rsplit(' ', 1)[0] if len(name.split()) > 1 else name}:
            hit = re.search(rf"(?i)\b{re.escape(alias)}\b", clause)
            if hit:
                return name, hit.start()
    return None, -1


def _date_after_owner(clause):
    limit = limit_day(clause)
    days = list(_DATE.finditer(clause))
    if len(days) > 1:                       # "ships Tuesday; delivery Thursday": the day it gets there counts
        arriving = [d for d in days if re.search(r"(?i)\b(?:deliver\w*|arriv\w*|here|there|ready|lands?|gets?\s+(?:here|there|in))\s+"
                                                 r"(?:on\s+)?(?:the\s+)?$", clause[max(0, d.start() - 20):d.start()])]
        if arriving:
            days = arriving
    for found in days:
        before = clause[max(0, found.start() - 12):found.start()].casefold()
        if re.search(r"\b(?:not|by|before|until)\s+(?:the\s+)?$", before):
            continue
        if limit and limit[2][0] <= found.start() < limit[2][1]:
            continue
        return day_text(found)
    return None


def _read_option_clause(record, owner, clause, turn, proposal):
    status = 'proposed' if proposal else 'stated'
    target = record.proposals if proposal else None
    tail = clause
    for start, end, _ in reversed(_mentions(record, clause)):
        tail = tail[:start] + ' ' * (end - start) + tail[end:]   # "the upstairs one is $90": its name is not a fact
    facts = {}
    # Bracketed or inline prices for several names in one clause: "Northgate ($1,450) and Riverside ($1,250)".
    for found in re.finditer(r"([A-Z][\w'&-]*(?:\s+[A-Z0-9&][\w'-]*)*)\s*\(\s*([$£€][\d,]+(?:\.\d+)?)\s*\)", clause):
        name = record.option(found[1]) or found[1]
        if _bare(name.split()[0]) not in _NOT_NAME:
            record.add_option(name)
            _store(record, name, 'price', money(found[2]), turn, clause, status, target)
    if re.search(r"\(\s*[$£€]", clause):
        return
    cost = money(tail)
    # "40km per charge", "on a full charge": a battery measure, not a fee
    if cost is not None and _COST_PART.search(re.sub(r"(?i)\b(?:per|a|one|on\s+(?:a|one)|(?:a\s+|one\s+)?(?:full|single))\s+(?:charge|tank|fill)\b", ' ', tail)):
        if _ADD_ON.search(tail):
            base = record.get(owner, 'price')
            if base is not None:
                _store(record, owner, 'price', base + cost, turn, clause, status, target)
        return                                         # a cost part without "on top" is not the option's price
    if cost is not None:
        _store(record, owner, 'price', cost, turn, clause, status, target)
        # A later price edit alone does not change the billing basis.
        basis = re.search(r'(?i)\$[\d,.]+\s*(?:(?:(?:per|an?)\s+|/\s*)([a-z]+)\b|(each)\b|(?:in\s+)?(?:total|flat)\b)', tail)
        if basis:
            _store(record, owner, 'billing', (basis[1] or basis[2] or 'flat').lower(), turn, clause, status, target)
    elif _NEGATION.search(tail) and _PRICE_NOUN.search(tail):
        _store(record, owner, 'price', None, turn, clause, 'unknown', target)
        record.facts[(owner.casefold(), 'price')].text = _PRICE_NOUN.search(tail)[0].casefold().rstrip('s')
    shut = open_until(tail)
    opens = open_from(tail)
    if opens is not None:
        _store(record, owner, 'open_from', opens, turn, clause, status, target)
    if shut is not None:
        _store(record, owner, 'open_until', shut, turn, clause, status, target)
    if shut is not None or opens is not None:
        tail = without_hours(tail)          # opening hours are not when the option is available
    day = _date_after_owner(tail) or (_clock_after_owner(tail) if not _DATE.search(tail) else None)
    if day:
        _store(record, owner, 'arrival', day, turn, clause, status, target)
    seats = _SEATS.search(tail)
    if seats:
        _store(record, owner, 'seats', int(seats[1] or seats[2]), turn, clause, status, target)
    way_in = access_of(tail)
    if way_in is not None:
        _store(record, owner, 'access', way_in, turn, clause, status, target)
    elif _UNSURE.search(tail) and (_STAIRS.search(tail) or _ACCESS_YES.search(tail) or re.search(r"(?i)\baccess", tail)):
        _store(record, owner, 'access', None, turn, clause, 'unknown', target)
    for found in _QTY.finditer(tail):
        unit = found['unit'].casefold()
        if unit in _NOT_UNIT or found.start() < 0:
            continue
        noun = (found['noun'] or '').casefold()
        if noun in _NOT_UNIT or noun in ('and', 'with', 'for', 'per', 'a', 'the'):
            noun = ''
        if not any(fname.startswith('qty:') for fname in record.option_facts(owner)) or record.get(owner, f"qty:{unit}") is not None:
            _store(record, owner, f"qty:{unit}", (Decimal(found[1]), unit, noun), turn, clause, status, target)
        # every measurement the option has ("8GB of RAM and 256GB storage"), for checking what the user needs
        _store(record, owner, f"meas:{unit}:{noun}", Decimal(found[1]), turn, clause, status, target)
    # how long it lasts ("lasts 10 hours", "a battery life of 12 hours"): a capacity, unlike "2 hours away"
    for found in _LASTS.finditer(tail):
        _store(record, owner, 'meas:hours:', Decimal(found[1]), turn, clause, status, target)
    after = clause[clause.casefold().find(owner.split()[0].casefold()) + len(owner.split()[0]):] if owner else clause
    after = re.sub(r"(?i)^(?:\s+[A-Za-z0-9][\w'-]*){0,2}?(?=\s+(?:is|feels|seems|looks|sounds|runs|works)\b)", '', after)
    rating = _RATING.match(after)
    if rating and rating['q'].casefold() in ('another', 'other', 'either', 'neither', 'whether', 'never', 'over', 'under',
                                              'rather', 'after', 'ever', 'together', 'number', 'offer'):
        rating = None
    if rating and not proposal and cost is None:
        quality = rating['q'].casefold()
        record.preferences.append(dict(rated=owner, quality=quality, turn=turn))
        record.log.append((turn, 'preference', f"user rated {owner} as {quality}"))


def _store(record, owner, name, value, turn, text, status, target):
    if target is not None:
        target.append(Fact(owner, name, value, turn, text, 'proposed'))
        record.log.append((turn, 'proposal', f"{owner}.{name} = {value!r} (not confirmed)"))
        return
    record.add_option(owner)
    record.put(owner, name, value, turn, text, status)


def _read_user_clause(record, clause, turn, proposal):
    status = 'proposed' if proposal else 'stated'
    if _PAST_SPEND.search(clause) and not _LIMIT_NOUN.search(clause):
        return
    clause = _digits(clause)
    lasting = _LAST_NEED.search(clause) or _SPAN_NEED.search(clause)
    if lasting:
        _user_fact(record, 'need:hours', (Decimal(lasting[1]), ''), turn, clause, status)
    need = _NEED_QTY.search(clause)
    if need and need['unit'].casefold() not in _NOT_UNIT:
        noun = (need['noun'] or '').casefold()
        noun = '' if noun in _NOT_UNIT or noun in ('and', 'with', 'for', 'per', 'a', 'the', 'month', 'week', 'day') else noun
        _user_fact(record, f"need:{need['unit'].casefold()}", (Decimal(need[1]), noun), turn, clause, status)
    more = re.search(rf"(?i)\b(\d+)\s+more\s+(?:{_PEOPLE}|of\s+us|[a-z]+\s+(?:are|will\s+be|is)?\s*(?:coming|joining|attending))\b|"
                     rf"\b(?:added|adds|adding|invited|invites|inviting|bringing|asked)\s+(?:another\s+)?(\d+)\s+(?:more\s+)?[a-z]+s\b|"
                     rf"\badd\s+(\d+)\s+(?:more\s+)?(?:{_PEOPLE})\b", clause)
    held = record.get('user', 'seats')
    if more and isinstance(held, int):           # "that's two more people": the head count grows by two
        _user_fact(record, 'seats', held + int(more[1] or more[2] or more[3]), turn, clause, status)
        return
    parts = re.findall(rf"(?i)\b(\d+)\s+(?:{_PEOPLE})\b", clause)
    if len(parts) >= 2 and re.search(rf"(?i)\b\d+\s+{_PEOPLE}\s*(?:,|and|\+|plus|with)\s*(?:\d+\s+{_PEOPLE}\b|(?:my|our)\b)", clause) \
            and not _GROUP.search(clause):
        # "three adults and two kids": the group is the sum
        _user_fact(record, 'seats', sum(int(x) for x in parts), turn, clause, status)
        parts = True
    summed = parts is True
    cost = money(clause)
    group = _GROUP.search(clause)
    minimum = re.search(r"(?i)\b(?:seats?|fits?|holds?|room\s+for|space\s+for|carry|carries)\s+(?:at\s+least|a\s+minimum\s+of|"
                        r"minimum(?:\s+of)?)\s+(\d+)|\bat\s+least\s+(\d+)\s+(?:seats|people|passengers|guests)\b|"
                        # "we need a coach that seats 40": the size of what they need
                        r"\b(?:need|needs|want|wants|require|requires|looking\s+for)\s+(?:an?\s+|the\s+)?(?:[\w']+\s+){1,5}?"
                        r"(?:that|which|to)\s+(?:can\s+)?(?:seats?|fits?|holds?|takes?|sleeps?|carr(?:y|ies))\s+(?:up\s+to\s+)?(\d+)\b", clause)
    explicit_count = re.search(r"(?i)\b(?:need|require|must have|minimum of)\s+(\d+)\s+seats?\b", clause)
    if explicit_count:
        _user_fact(record, 'seats', int(explicit_count[1]), turn, clause, status)
    elif minimum:
        _user_fact(record, 'seats', int(minimum[1] or minimum[2] or minimum[3]), turn, clause, status)
    elif group:
        value = int(next(g for g in group.groups() if g))
        _user_fact(record, 'seats', value, turn, clause, status)
    else:
        # "We expect 70 guests", "70 people are coming": a head count the user gives is the size to fit
        count = re.search(r"(?i)\b(\d+)\s+(?:guests|people|persons|attendees|adults|visitors|passengers|diners|delegates)\b", clause) \
            or next((m for m in re.finditer(r"(?i)\b(\d+)\s+([a-z]+s)\b", clause) if _people_word(m[2])), None) \
            or re.search(r"(?i)\b(\d+)\s+(?:coming|attending|expected|joining|confirmed|signed\s+up|turning\s+up)\b|"
                         r"\bexpecting\s+(?:about\s+|around\s+|roughly\s+|maybe\s+|up\s+to\s+|over\s+|nearly\s+)?(\d+)\b", clause)
        # ...and once a head count is on the record, a later bare one ("it's grown to 12 people") replaces it
        if count and not summed and (_USER.search(clause) or re.search(r"(?i)\b(?:coming|attending|expected|invited|joining|booked)\b", clause)
                      or re.match(r"(?i)\s*(?:booking|planning|organi[sz]ing|hosting|throwing|choosing|picking|finding|hiring|renting)\b", clause)
                      # "..., about 40 people": a head count standing on its own in the user's sentence
                      or re.search(r"(?i)(?:^|[,:;(]|\s-)\s*(?:(?:about|around|roughly|approximately|approx\.?|some|maybe|up\s+to|nearly|almost)\s+)?\d+\s+"
                                   r"[a-z]+\s*\)?\s*[.!]?\s*$", clause) and _people_word(count[2] if count.lastindex and count.lastindex >= 2 else 'people')
                      or record.facts.get(('user', 'seats')) is not None) \
                and not _SEATS.search(clause) and not _mentions(record, clause):
            _user_fact(record, 'seats', int(count[1] or count[2]), turn, clause, status)
        elif not summed and record.facts.get(('user', 'seats')) is not None and not _SEATS.search(clause) and not _mentions(record, clause):
            # "only 55 can make it now", "62 have signed up": once a head count is on the record, a bare number of
            # people doing what guests do (coming, making it, signing up) is the new head count
            bare = _HEADS.search(clause)
            if bare and bare['who'] and not _people_word(bare['who']):
                bare = None                       # "13 lanes are booked": a count of things, not of people
            # "..., so 7", "so just 6 now", "that makes 9": the new total said on its own after the change
            total = re.search(r"(?i)(?:^|[,;:]|\b(?:so|now|that'?s|that\s+makes|which\s+makes|making(?:\s+it)?|meaning))\s+"
                              r"(?:it'?s\s+|we'?re\s+|there'?(?:s|re|ll\s+be)\s+)?(?:just\s+|only\s+|now\s+)?(\d+)"
                              r"(?:\s+(?:now|of\s+us|people|in\s+total|altogether|total))?\s*[.!]?\s*$", clause)
            if bare:
                _user_fact(record, 'seats', int(bare[1]), turn, clause, status)
            elif total and not money(clause):
                _user_fact(record, 'seats', int(total[1]), turn, clause, status)
    earliest = _EARLIEST.search(clause)
    timing = without_hours(clause)
    deadline = limit_day(timing) or (limit_clock(timing) if not earliest else None)
    use = earliest or (_USE_AT.search(clause) if not deadline else None)
    if use is not None and not earliest:
        # "I finish work at 5:30 and get there at 5:45": the time they arrive is when the option must be open
        arriving = [m for m in re.finditer(r"(?i)(?P<clock>\d{1,2}(?::\d\d)?\s*(?:am|pm|a\.m\.|p\.m\.)|\d{1,2}:\d\d\b)", clause)
                    if re.search(r"(?i)\b(?:get|getting|be|am|arrive|arriving|reach|pick(?:ing)?\s+(?:\w+\s+)?up|turn\s+up|show\s+up)\s+"
                                 r"(?:there\s+|in\s+)?(?:at|around|about|by)\s+$", clause[max(0, m.start() - 30):m.start()])]
        if arriving:
            use = arriving[-1]
    if use is not None and 'clock2' in use.re.groupindex and use['clock'] is None:
        use = re.search(r"(?P<clock>\d{1,2}(?::\d\d)?\s*(?:am|pm))", use[0])
    if use and _minutes(use['clock']) is not None:     # "I train at 11pm": when the user needs the option open
        at = _minutes(use['clock'])
        _user_fact(record, 'use_at', at + 1440 if at <= 6 * 60 else at, turn, clause, status)
    if deadline:
        _user_fact(record, 'deadline', deadline[0], turn, clause, status)
        _user_fact(record, 'deadline_exclusive', deadline[1], turn, clause, status)
    if status == 'stated' and (_NEEDS_ACCESS.search(clause) or (
            re.search(r"(?i)\b(?:must|need|needs|require[sd]?|has\s+to|have\s+to|only\s+if)\b", clause) and access_of(clause))):
        record.put('user', 'access', True, turn, clause)
        record.access_word = 'wheelchair access' if re.search(r"(?i)wheelchair", clause) else 'step-free access'

    if cost is None or _FLOOR.search(clause):
        return
    if _COST_PART.search(clause) or (_SHARED.search(clause) and not _LIMIT_NOUN.search(clause)):
        record.log.append((turn, 'ignored', f"shared cost {cost} does not change the choice"))
        return
    every = amounts(clause)
    if len(every) == 2 and re.search(r"(?i)[$£€][\d,.]+\s+or\s+[$£€]", clause) and (_USER.search(clause) or _LIMIT_NOUN.search(clause)):
        # "either $250 or $320, not sure yet": the budget is one of two amounts
        _user_fact(record, 'budget_options', tuple(every), turn, clause, status)
        record.facts.pop(('user', 'budget'), None)
        return
    ceiling = re.search(r"(?i)\b(?:nothing|not|never|no\s+more\s+than|none)\s+(?:over|above|beyond|more\s+than|higher\s+than)\b|"
                        r"\b(?:up\s+to|at\s+most|no\s+more\s+than|not\s+more\s+than|tops)\s+[$£€]", clause)
    part = _PART_OF_BUDGET.search(clause)
    if part and (record.facts.get(('user', 'budget')) is not None or len(amounts(clause)) > 1):
        record.facts.setdefault(('user', 'budget'), None)
        cost = money(part[0])                 # "$700 of that is for catering": the part of the budget this choice gets
        record.facts.pop(('user', 'budget'))
        ceiling = True
    if _USER.search(clause) or _LIMIT_NOUN.search(clause) or _EXCLUSIVE.search(clause) or ceiling or _SET_ASIDE.search(clause):
        held = record.facts.get(('user', 'budget'))
        if _WHOLE.search(clause) and held is not None and held.turn == turn and not _WHOLE.search(held.text):
            record.log.append((turn, 'ignored', f"budget {cost} covers the whole event; the narrower one applies"))
            return
        if held is not None and held.turn == turn and _WHOLE.search(held.text) and not _WHOLE.search(clause):
            record.facts.pop(('user', 'budget'))      # the item budget replaces the whole-event one, not corrects it
        record.facts.pop(('user', 'budget_options'), None)
        _user_fact(record, 'budget', cost, turn, clause, status)
        _user_fact(record, 'budget_exclusive', bool(_EXCLUSIVE.search(clause)), turn, clause, status)


def _user_fact(record, name, value, turn, clause, status):
    if status == 'proposed':
        record.proposals.append(Fact('user', name, value, turn, clause, 'proposed'))
        record.log.append((turn, 'proposal', f"user.{name} = {value!r} (not confirmed)"))
    else:
        record.put('user', name, value, turn, clause)
        record.user_fact_texts = tuple(getattr(record, 'user_fact_texts', ())) + (clause,)   # read, even if later replaced


_LOW_COST = re.compile(
    r"\b(?:cheap(?:er|est)|(?:lower|lowest|smaller|smallest)\s+(?:total|price|cost|bill|fee)|"
    r"(?:less|least)\s+expensive|(?:costs?|pay|spend|charge[sd]?)\s+(?:the\s+)?(?:less|least)|"
    r"saves?\s+(?:(?:me|us)\s+)?(?:the\s+most\s+)?money)\b", re.I)


def cost_objective(text):
    """A cost-minimization goal may be separate from the request for judgment."""
    if re.search(r'["“”]|\b(?:said|asks?|asked|if|maybe|never|not|don|instead|ignore|avoid|draft|write|explain|'
                 r'quote|summarize|meaning|calculate|sum|why|quality|speed|faster|earlier)\b', text, re.I):
        return False
    goal = ask = False
    for part in re.split(r'[.;!\n]|(?<=\?)', text):
        part = part.strip()
        if re.search(r"(?i)\b(?:i|we|my|our|priority|goal|objective)\b", part):
            # Bind the scalar objective separately from the request for judgment.
            metric = re.search(r"\b(?:pay|spend|spending|costs?|price|bill|expenses?|outlay|money)\b", part, re.I)
            minimize = re.search(r"\b(?:minimi[sz]e|reduce|cut|low|little|minimal|minimum|save)\b",part,re.I)
            goal |= bool(_LOW_COST.search(part) or (metric and minimize and abs(metric.start()-minimize.start())<40))
        ask |= bool(_DECIDE.search(part) or re.search(
            r"(?i)^(?:(?:what(?:'s| is| are)|give me|can i get)\s+)?(?:your|a|any|the)\s+"
            r"(?:recommendation|pick|choice|call|verdict|advice|suggestion|vote)s?\s*\??$",part))
    return goal and ask


def cost_comparison(text):
    """Link an unquoted cost objective to a direct or indirect choice request."""
    from .comparison_patterns import comparative_goal
    text = re.sub(r'"[^"]*"|“[^”]*”', ' ', text)
    if comparative_goal(text, _LOW_COST.search) or cost_objective(text):
        return True
    for clause in re.split(r'(?<=[.?!;])\s+|\n', text):
        if not _LOW_COST.search(clause):
            continue
        if re.match(r"(?i)^\s*(?:please\s+)?(?:what|where|which|who|find|identify|select|pick|choose|"
                    r"(?:can|could|would)\s+you\s+(?:find|identify|pick|choose|tell))\b", clause) \
                and not re.search(r"(?i)\b(?:explain|difference|how much|said|asked|means?|meaning|"
                                  r"definition|quote|sum|add|combined|if|might|maybe)\b", clause):
            return True
    return False


def _read_preferences(record, clause, turn):
    about_option = not _USER.search(clause) and (any(re.search(rf"(?i)\b{re.escape(n)}\b", clause) for n in record.options)
                                                 or bool(_names_in(clause)) or re.match(r"(?i)\s*(?:it\s+)?(?:has|have|comes\s+with|with)\b", clause))
    for name in sorted(record.options, key=len, reverse=True):
        clause = re.sub(rf"(?i)\b{re.escape(name)}\b", ' ', clause)
    lowered = clause.casefold()
    if _LOW_COST.search(lowered):
        record.preferences.append(dict(field='price', direction='min', turn=turn))
    if re.search(r"\b(?:earliest|soonest|fastest|first\s+available|sooner)\b", lowered):
        record.preferences.append(dict(field='arrival', direction='min', turn=turn))
    # what the user does with it says which measurement matters: carrying it all day wants the lighter one; using it
    # away from a plug all day wants the longer battery
    # "quiet matters most", "the quietest one", "not too noisy": less noise is better
    if re.search(r"\b(?:quiet|quieter|quietest|quietness|silent|silence|less\s+noisy|least\s+noisy|not\s+(?:too\s+|very\s+)?(?:loud|noisy)|low\s+noise)\b", lowered):
        record.named_priority = True
        record.preferences.append(dict(quantity='noise', unit='db', direction='min', turn=turn))
    if re.search(r"\b(?:carry|carrying|carried|lug|lugging|portable|lightweight|light\s+one|lighter|lightest|heavy|too\s+heavy|on\s+my\s+back|"
                 r"travel\s+with|take\s+it\s+everywhere)\b", lowered) and not re.search(r"\bweighs?\s+\d", lowered) \
            or (_USER.search(clause) and (_STAIRS.search(clause) or access_of(clause) is False
                                          or re.search(r"(?i)\b(?:\w+\s+)?floor\b[^.;!?]*\b(?:no|without)\s+(?:a\s+)?(?:lift|elevator)\b", clause))):
        # the user's own place has stairs or no lift: whatever they choose gets carried, so the lighter one is better
        record.preferences.append(dict(quantity='weight', unit='kg', direction='min', turn=turn))
    # "weight matters most", "battery life is the priority": the user names the measurement that decides
    said = re.search(r"\b(weight|battery(?:\s+life)?|storage|capacity|speed|power|noise|loudness|size)\s+(?:is\s+what\s+)?(?:matters|counts|"
                     r"is\s+(?:the\s+)?(?:most\s+important|priority|key|main\s+thing))\b|\b(?:i|we)\s+care\s+(?:most\s+)?about\s+(weight|battery(?:\s+life)?|"
                     r"storage|capacity|speed|power|noise)\b", lowered)
    if said:
        record.named_priority = True
        what = (said[1] or said[2]).split()[0]
        unit, direction = {'weight': ('kg', 'min'), 'battery': ('hours', 'max'), 'storage': ('*', 'max'), 'capacity': ('*', 'max'),
                           'speed': ('*', 'max'), 'power': ('*', 'max'), 'noise': ('db', 'min'), 'loudness': ('db', 'min'),
                           'size': ('*', 'max')}[what]
        if what == 'weight':
            record.preferences.append(dict(quantity='weight', unit='kg', direction='min', turn=turn))
        elif what == 'battery':
            record.preferences.append(dict(quantity='battery life', unit='hours', direction='max', turn=turn))
        else:
            record.preferences.append(dict(quantity='capacity' if unit == '*' else what, unit=unit, direction=direction, turn=turn))
    if re.search(r"\b(?:battery|away\s+from\s+(?:a\s+)?(?:plug|socket|charger)|unplugged|without\s+charging)\b", lowered):
        record.preferences.append(dict(quantity='battery life', unit='hours', direction='max', turn=turn))
    if re.search(r"\b(?:every\s+day|daily|all\s+the\s+time|a\s+lot|heavy|heavily|lots\s+of|loads\s+of|tons\s+of|plenty\s+of|frozen|tough|big\s+batches|for\s+work|"
                 r"professional(?:ly)?|serious(?:ly)?|several\s+times\s+a\s+(?:day|week))\b", lowered) \
            and re.search(r"\b(?:i|we)\s+(?:use|make|do|run|cook|blend|need|want|play|edit|game|work|shoot|take)\b|\b(?:i'?m|we'?re)\s+(?:a|an)\b", lowered) \
            and not getattr(record, 'named_priority', False):       # a measurement the user named outranks one inferred from use
        record.preferences.append(dict(quantity='capacity', unit='*', direction='max', turn=turn))   # resolved to the unit they differ on
    if about_option:
        return                                    # "the Orsa ... has a bigger basket": what an option has, not what the user wants
    for found in re.finditer(r"(?<!\d\s)(?<!\d)\b(?:more|most|bigger|biggest|larger|largest|longer|longest|higher|highest)\s+([a-z]{3,})\b", lowered):
        if re.search(r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|a\s+few|few|several|some|any|no)\s+$", lowered[:found.start()]):
            continue                              # "5 more friends": a count, not a wish for more of something
        if _only_adjective(found[1]):
            continue                              # "the most important thing": a judgement, not something to have more of
        if found[1] not in ('than', 'expensive', 'money', 'cash', 'of', 'to', 'people', 'seats'):
            record.preferences.append(dict(quantity=found[1], direction='max', turn=turn))
    for found in re.finditer(r"\b(?:less|fewer|smaller|lower|shorter|least|fewest)\s+([a-z]{3,})\b", lowered):
        if found[1] not in ('than', 'expensive', 'money', 'cash', 'of'):
            record.preferences.append(dict(quantity=found[1], direction='min', turn=turn))


def _field_of(value):
    """Which event field a bare new value fills, from its shape."""
    if _TIME.fullmatch(value.strip()) or _TIME.match(value.strip()):
        return 'time'
    if _DATE.match(value.strip()) or re.match(r"(?i)(?:next|this)\s+(?:week|monday|tuesday|wednesday|thursday|friday|saturday|sunday)",
                                              value.strip()):
        return 'date'
    if re.match(r"(?i)^(?:\d+|a\s+couple|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
                r"(?:thir|four|fif|six|seven|eigh|nine)teen|(?:twen|thir|for|fif|six|seven|eigh|nine)ty)(?:\s+[a-z]+){0,2}$", value.strip()) \
            and not re.match(r"^\d+$", value.strip()):
        return 'count'                         # "three lanes", "ten of us": how many, not where
    return 'room'


_CORRECTION_LEAD = re.compile(r"(?i)^\s*(?:actually|correction|update)\s*[,:-]\s*")
_REVISION_REQUEST = re.compile(
    r"(?i)\s*(?:(?:please\s+)?(?:write|draft|give|show|send|provide)\b\s+(?:me\s+)?(?:the\s+)?"
    r"(?:updated|corrected|revised|new)\s+(?:invitation|invite|message|note|email|text))\s*[.!?]?\s*"
)


def _read_event(record, text, turn, draft_turn):
    correction = _CORRECTION_LEAD.match(text)
    if correction and record.wants('draft') and record.event():
        update, separator, request = text[correction.end():].partition('. ')
        update += separator.strip()
        day, time = _DATE.search(update), _TIME.search(update)
        if (day or time) and (not request or _REVISION_REQUEST.fullmatch(request)):
            leftover = _TIME.sub('', _DATE.sub('', update)).strip(' .!?')
            if leftover.casefold() in ('', 'at'):
                if day:
                    record.put('event', 'date', day[0], turn, text)
                if time:
                    record.put('event', 'time', time[0], turn, text)
                return
    edit = _EDIT.search(text)
    if record.wants('draft') and _PROPOSAL.search(text) and not draft_turn:
        return
    move = None if edit or draft_turn else _MOVE.search(text)
    if move and record.wants('draft'):
        value = re.split(r"(?i),?\s+(?:and\s+)?(?:everything|all|the\s+rest|keep)\b", move['value'])[0].strip()
        value = re.sub(r"(?i)^(?:the\s+)?", '', value) if not re.match(r"(?i)the\s+\d", value) else value
        day, time = _DATE.search(value), _TIME.search(value)
        if day and time:                       # "Wednesday at 4 pm" changes two fields, each on its own
            record.put('event', 'date', day[0], turn, text)
            record.put('event', 'time', time[0], turn, text)
            return
        edit = dict(field=_field_of(value), value=value)
        if edit['field'] == 'count':
            return                             # a new count is the draft's own edit (deliverable.read_edit)
    if edit and record.wants('draft') and edit['field'].casefold() in ('day', 'date', 'time'):
        date, clock = _DATE.search(edit['value']), _TIME.search(edit['value'])
        if date and clock and not _PROPOSAL.search(text):
            record.put('event', 'date', date[0], turn, text)
            record.put('event', 'time', clock[0], turn, text)
            return
    if edit:
        name = {'venue': 'room', 'location': 'room', 'place': 'room', 'day': 'date'}.get(edit['field'].casefold(),
                                                                                       edit['field'].casefold())
        value = edit['value'].strip()
        value = re.split(r"(?i),?\s+(?:and\s+)?(?:everything|all|the\s+rest|keep)\b", value)[0].strip()
        previous = record.get('event', name)
        if name == 'room' and previous and re.match(r"^[\w-]+$", value):
            head = re.match(r"(?i)^(room|hall|suite|studio)\s+", previous)
            value = f"{head[1]} {value}" if head else value
        record.put('event', name, value, turn, text)
        return
    if not draft_turn:
        return
    day = _DATE.search(text)
    if day and record.get('event', 'date') is None:
        record.put('event', 'date', day[0], turn, text)
    time = _TIME.search(text)
    if time and record.get('event', 'time') is None:
        record.put('event', 'time', time[0], turn, text)
    room = _ROOM.search(text)
    if room and record.get('event', 'room') is None and not _DATE.fullmatch(room['room']):
        record.put('event', 'room', room['room'].strip(), turn, text)
    kind = re.search(r"(?i)\b(invite|invitation|email|message|note|announcement|reminder|update|memo|letter)\b", text)
    if kind and record.get('event', 'kind') is None:
        record.put('event', 'kind', kind[1].casefold().replace('invitation', 'invite'), turn, text)
    after = text[kind.end():] if kind else text
    who = re.match(r"(?i)\s+(?:to|for)\s+(?:the\s+|our\s+|my\s+)?(?P<who>(?!our\b|the\b)[\w'’-]+(?:\s+(?!for\b|about\b|to\b|on\b|at\b|"
                   r"in\b|that\b|saying\b)[\w'’-]+){0,2})(?=\s+(?:for|about|to|on|at|in|that|saying)\b|[.,;!?]|$)", after)
    if who and record.get('event', 'recipient') is None and not _DATE.fullmatch(who['who']):
        record.put('event', 'recipient', who['who'].strip(), turn, text)
        after = after[who.end():]
    title = re.search(r"(?i)\b(?:for|about|to|of)\s+(?:our|the|a|my|this|next)\s+(?P<title>[\w'’ -]{2,40}?)"
                      r"(?=\s+(?:on|at|in|this|next|tomorrow|from|with)\b|[.,;!?]|$)", after)
    if title and record.get('event', 'title') is None:
        record.put('event', 'title', title['title'].strip(), turn, text)


_CHOOSING = re.compile(r"(?i)\b(?:i'?m|we'?re|i\s+am|we\s+are)\s+(?:choosing|picking|deciding|comparing|trying\s+to\s+(?:choose|pick|decide))\b|"
                       r"(?:^|[.!?]\s+)(?:choosing|picking|deciding\s+(?:on|between)|comparing)\s+(?:a|an|the|between|our|my)\b|"
                       r"^\s*(?:booking|renting|hiring|buying|getting|ordering)\s+(?:a|an|the|our|my|some)\b(?=[^.?!]*[.!?]\s+[^.?!]*[£$€]\s?\d[^.?!]*[£$€]\s?\d)|"
                       r"\b(?:stuck|torn|undecided|dithering|going\s+back\s+and\s+forth)\s+(?:between|on)\b|"
                       r"\bhelp\s+(?:me|us)\s+(?:choose|pick|decide)\b|\b(?:can'?t|cannot)\s+decide\b|"
                       # "I got two quotes for moving", "two gyms near me:": options counted out are options to choose from
                       r"\b(?:got|have|found|looking\s+at|comparing|considering|between|torn\s+between)\s+(?:two|three|four|2|3|4|a\s+couple\s+of|a\s+few)\s+(?:[a-z-]+\s+)?[a-z]+s\b|"
                       r"^\s*(?:two|three|four|2|3|4)\s+(?:[a-z-]+\s+){0,2}[a-z]+s\b[^.?!]{0,30}:")
_GONE = re.compile(r"(?i)\s*(?:\s(?:is|are|was|has|have)|'s|'re|’s|’re)\s+(?:now\s+|just\s+|already\s+)?(?:been\s+)?(?P<why>sold\s+out|unavailable|not\s+available|"
                   r"no\s+longer\s+available|out\s+of\s+stock|fully\s+booked|booked\s+up|closed(?:\s+down)?|discontinued|gone)\b|"
                   r"\s+(?P<why2>isn'?t\s+available|aren'?t\s+available|isn'?t\s+an\s+option|can'?t\s+do\s+(?:it|that|the\s+\w+|"
                   r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\w*)(?:\s+after\s+all)?|(?:has\s+)?pulled\s+out|cancelled|canceled)\b")


def _gone(record, text, turn):
    """An option that is no longer available ("Kestrel is sold out", "Atlas isn't available in my area", "they can't do
    Friday after all") leaves the comparison; the reason is kept for the answer."""
    for sentence in re.split(r'(?<=[.!?])\s+', text):
        for name in list(record.options):
            for found in re.finditer(rf"\b{re.escape(name)}\b(?:\s+(?:just\s+)?(?:told|said|says|emailed|called|texted|replied|wrote|rang)"
                                     rf"(?:\s+(?:me|us))?\s*,?\s*(?:that\s+)?(?:they|it|he|she))?", sentence):
                after = _GONE.match(sentence, found.end())
                if after:
                    why = after['why'] or after['why2']
                    why = why[0].casefold() + why[1:]
                    why = re.sub(r"\s+after\s+all$", '', why)
                    record.gone[name] = why if why.startswith(("can't", "isn't", "aren't", 'is', 'was')) else f"is {why}"
                    if turn == record.turns - 1:
                        record.changed.add((name.casefold(), 'available'))
                    record.log.append((turn, 'ruled out', f"{name} {record.gone[name]}"))


def build(messages):
    """Read every user turn into one record, in order, so later turns update earlier facts field by field."""
    record = Record()
    record.gone = {}
    record.user_sentences = [x for m in messages if isinstance(m, dict) and m.get('role') == 'user'
                             for x in re.split(r'(?<=[.!?])\s+', str(m.get('content', ''))) if x.strip()]
    users = [m.get('content', '') for m in messages if isinstance(m, dict) and m.get('role') == 'user']
    record.turns = len(users)
    last_owner = None
    _lower_words.set(frozenset(re.findall(r"(?<![\w'’-])[a-z][a-z'’-]+", ' '.join(users))))
    for turn, text in enumerate(users):
        text = re.sub(r'"[^"]{0,80}"|“[^”]{0,80}”', ' ', text)     # quoted words are someone else's, not facts
        text = _plain_amounts(text)
        if turn == len(users) - 1:
            record.changed = set()
        if _DECIDE.search(text) or re.search(r"[A-Za-z)]\s+or\s+(?:the\s+[a-z]|(?:the\s+)?[A-Z])[^.?!]*\?", text):
            # "X or Y?" offers alternatives: it asks for a choice as much as "which one?"
            record.deliverables.append(('decide', turn))
        if _CHOOSING.search(text):
            record.deliverables.append(('decide', turn))   # "I'm choosing a storage unit": a decision without a question mark
        draft_turn = bool(_DRAFT.search(text))
        if draft_turn:
            record.deliverables.append(('draft', turn))
            if _SELECT.search(text) and not _DECIDE.search(text):
                record.deliverables.append(('decide', turn))
        _read_event(record, text, turn, draft_turn)
        for sentence in re.split(r'(?<!\bMr\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bSt\.)(?<!\bMrs\.)(?<=[.!?])\s+', re.sub(r"\s+", ' ', text.replace('’', "'"))):
            for name, _, _ in _described_in(sentence):
                if not record.option(name):
                    record.add_option(name)
                    record.described.add(name)
                    record.log.append((turn, 'option', f"described option: {name}"))
        for sentence in re.split(r'(?<=[.!?])\s+', text):
            # "Two gyms, both $40 a month: FitBox and CoreZone": one price that every named option shares.
            prices = amounts(sentence)
            names = [name for name, _, _ in _names_in(sentence)]
            if len(prices) == 1 and len(names) >= 2 and re.search(r"(?i)\b(?:both|each|all|same)\b", sentence) \
                    and not _COST_PART.search(sentence) and not _USER.search(sentence):
                for name in names:
                    _store(record, record.option(name) or name, 'price', prices[0], turn, sentence,
                           'proposed' if _PROPOSAL.search(sentence) else 'stated', None)
                text = text.replace(sentence, ' ')
        for clause in _clauses(text):
            proposal = bool(_PROPOSAL.search(clause)) and not _STILL.search(clause)
            if proposal and _OWN_CONDITION.search(clause) and re.search(r"(?i)\b(?:which|who|what)\b", clause) \
                    and len(_PROPOSAL.findall(clause)) == 1:
                proposal = False                # "Which venue if we can spend up to $900?": the user's own limit
            _read_preferences(record, clause, turn)
            if record.described and len({n for _, _, n in _mentions(record, clause)}) > 1 and not proposal:
                user_part = _USER_TURN.search(clause)
                if user_part and user_part.start() > 0:
                    _read_user_clause(record, clause[user_part.start():].lstrip(' ,;:'), turn, proposal)
                continue                        # one clause about several options: the binder splits it per option
            owner, start = _owner(record, clause)
            if not owner and last_owner and re.search(r"(?i)\b(?:its|it|they|their|them|this\s+one|that\s+one)\b", clause) \
                    and not re.search(r"(?i)\b(?:must|need|needs|has\s+to|have\s+to|should|required|requirement)\b", clause) \
                    and not re.search(r"(?i)\b(?:my|our)\s+(?:budget|limit|cap|max)", clause) and not amounts(clause) \
                    and not (re.search(r"(?i)\b\d+\s+(?:guests|people|persons|attendees|adults|of\s+us)\b", clause) and not _SEATS.search(clause)) \
                    and not _HEADS.search(clause):
                # "it's now 80 guests": a head count is the user's, not more about the last option
                owner, start = last_owner, 0
                clause = f"{owner} {clause}"
            if not owner and last_owner and not _USER.search(clause) and not _LIMIT_NOUN.search(clause) \
                    and not re.match(r"(?i)\s*(?:they|both|each|all|either)\b", clause) \
                    and not re.search(r"(?i)\b(?:must|need|needs|require[sd]?|has\s+to|have\s+to|should|which|what)\b", clause) \
                    and not limit_day(clause) and not re.search(r"(?i)\b(?:over|above|under|below|beyond|more\s+than|less\s+than|"
                                                                r"at\s+most|up\s+to|nothing|no\s+more)\b", clause) \
                    and (_date_after_owner(clause) or access_of(clause) is not None or money(clause)
                                                   or _SEATS.search(clause)) and len(clause.split()) <= 8:
                owner, start = last_owner, 0        # "…; delivery Thursday, step-free access": more about the same option
                clause = f"{owner} {clause}"
            if owner and money(clause) is not None and (_LIMIT_NOUN.search(clause) or _SET_ASIDE.search(clause)) \
                    and re.search(r"(?i)\bfor\s+(?:the\s+|our\s+|my\s+)?$", clause[:max(start, 0)]):
                _read_user_clause(record, clause, turn, proposal)   # "for the DJ we set aside $400": a budget, not a price
                continue
            if owner:
                last_owner = owner
            # The user owns a clause about their own money even when it later names an option.
            own_money = (_USER.search(clause[:max(start, 0)] or ' ') or _LIMIT_NOUN.search(clause[:max(start, 0)] or ' ')) \
                if owner else True
            if owner and not (own_money and start > 0 and not _FACT_VERB.match(clause[start + len(owner):])):
                if _LIMIT_NOUN.fullmatch(owner.split()[-1].casefold()) or _COST_PART.fullmatch(owner.split()[-1]):
                    _read_user_clause(record, clause, turn, proposal)
                    continue
                facts_before = len(record.facts) + len(record.proposals)
                _read_option_clause(record, owner, clause, turn, proposal)
                if len(record.facts) + len(record.proposals) == facts_before and _SHARED.search(clause) and money(clause):
                    record.log.append((turn, 'ignored', 'a cost shared by the options'))
                elif len(record.facts) + len(record.proposals) == facts_before and (limit_day(clause) or limit_clock(clause)):
                    _read_user_clause(record, clause, turn, proposal)
            else:
                _read_user_clause(record, clause, turn, proposal)
        for sentence in re.split(r'(?<=[.!?])\s+', text):
            _bind_segments(record, sentence, turn)
        for sentence in re.split(r'(?<=[.!?])\s+', text):
            own = _USER_TURN.search(sentence)
            prices = amounts(sentence[:own.start()] if own and own.start() > 0 else sentence)
            if len(prices) == 1 and len(record.options) > 1 and re.match(r"(?i)\s*(?:they|both|each|all\s+(?:of\s+them|three|four)|"
                                                                          r"either\s+one)\b", sentence) \
                    and not _mentions(record, sentence) and not _COST_PART.search(sentence):
                for name in record.options:             # "Both are about $15 a head": the same price for every option
                    if record.get(name, 'price') is None:
                        record.put(name, 'price', prices[0], turn, sentence)
        # "Pick X or Y": names in a choice list are options even before they carry a fact.
        for found in re.finditer(r"(?:between|either)\s+(?:the\s+)?([A-Z][\w'&-]*(?:\s+[A-Z0-9][\w'-]*)*)\s+(?:and|or)\s+(?:the\s+)?"
                                 r"([A-Z][\w'&-]*(?:\s+[A-Z0-9][\w'-]*)*)|(?:^|[,:]\s*|\b(?:pick|choose)\s+)(?:the\s+)?"
                                 r"([A-Z][\w'&-]*(?:\s+[A-Z0-9][\w'-]*)*)\s+or\s+(?:the\s+)?([A-Z][\w'&-]*(?:\s+[A-Z0-9][\w'-]*)*)",
                                 text):
            for name in filter(None, found.groups()):
                if _bare(name.split()[0]) not in _NOT_NAME:
                    record.add_option(record.option(name) or name)
    record.options = [name for name in record.options if record.option_facts(name) or _listed(name, users)]
    _keep_offered(record, users)
    if not record.wants('decide') and not record.wants('draft') and len(record.options) >= 2 \
            and sum(1 for n in record.options if record.option_facts(n)) >= 2 \
            and (any(record.get('user', f) is not None for f in ('budget', 'deadline', 'seats', 'use_at', 'access'))
                 or any(p.get('quantity') for p in record.preferences)) \
            and (re.search(r"(?i)\b(?:i|we)(?:'m|'re|\s+am|\s+are)?\s+(?:need|want|looking\s+for|after|shopping\s+for|getting|booking|hiring)\s+"
                           r"(?:a|an|some|one|new|to\s+(?:find|get|book|hire|buy|rent))\b", ' '.join(users))
                 or re.match(r"(?i)\s*(?:booking|choosing|picking|hiring|renting|buying|finding|getting)\s+(?:a|an|the|our|my|some)\b", users[0] if users else '')
                 or sum(1 for f in ('budget', 'deadline', 'seats', 'use_at', 'access') if record.get('user', f) is not None) >= 2
                 # a limit changed in a later turn ("the budget is £900 now"): restating it only matters for the choice
                 or any(owner == 'user' and field in ('budget', 'deadline', 'seats', 'use_at', 'access') and record.facts[(owner, field)].was is not None
                        for owner, field in record.changed)):
            # two limits of the user's own ("50 guests and £900"), or "Booking a room for ...": the choice is the task
        # options with facts, a limit, and a need the user states ("I need a passport photo service"): choosing is the
        # task even with no "which?"; bare facts ("Marlin costs $51. Pike costs $53. Budget $45.") are not a request
        first = next((t for t, text in enumerate(users) if any(re.search(rf"\b{re.escape(n)}\b", text) for n in record.options)), 0)
        record.deliverables.append(('decide', first))
    for turn, text in enumerate(users):
        _gone(record, text, turn)
    comparable = lambda n: any(f == 'price' or f.startswith(('meas:', 'qty:')) or f == 'seats' for f in record.option_facts(n))
    if sum(1 for n in record.options if comparable(n)) >= 2:
        # "The wedding is on a Sunday" beside two priced florists: the occasion, described, is not a third option
        record.options = [n for n in record.options if comparable(n) or n not in record.described]
    _trip_need(record, users)
    _feature_need(record, users)
    _apply_needs(record)
    _use_time_in_context(record)
    if record.gone and len([n for n in record.options if n not in record.gone]) >= 1:
        record.options = [n for n in record.options if n not in record.gone]
    if users and record.wants('decide') and not record.last_asks('decide') and record.turns > 1:
        for sentence in re.split(r'(?<=[.!?])\s+', users[-1]):
            if sentence.rstrip().endswith('?') and _mentions(record, sentence):
                record.deliverables.append(('decide', record.turns - 1))   # "Still Grange Hall?"
                break
    return record


_TRIP = re.compile(r"(?i)\b(?:each\s+way|both\s+ways|and\s+back(?:\s+again)?|there\s+and\s+back|return\s+trip|round\s+trip|back\s+again)\b")
_REFILL = re.compile(r"(?i)\b(?:charg\w*|plug\w*|sockets?|refuel\w*|fill\s+up|top\s+up|petrol|recharg\w*)\b")
_NO_REFILL = re.compile(r"(?i)\b(?:can'?t|cannot|can\s+not|unable\s+to|no|without|nowhere\s+to|isn'?t\s+(?:a|any)|aren'?t\s+any|there'?s\s+no)\b")


def _trip_need(record, users):
    """A distance the user covers ("my commute is 25 km each way", "25km and back again, no plug there") is what an
    option measured in that unit must manage on one charge or tank: the whole round trip when it can't be topped up at
    the far end, one leg when it can. The latest thing said about charging there decides, so "they just put chargers in
    at work" changes the need."""
    units = {f.split(':')[1] for n in record.options for f in record.option_facts(n) if f.startswith('meas:')}
    if not units or record.get('user', 'need:' + next(iter(units))) is not None and len(units) == 1 and False:
        return
    for unit in units:
        distance = None
        for turn, text in enumerate(users):
            for sentence in re.split(r'(?<=[.!?])\s+', _plain_amounts(text)):
                if any(re.search(rf"(?i)\b{re.escape(n)}\b", sentence) for n in record.options) or not _USER.search(sentence):
                    continue
                found = re.search(rf"(?i)(\d+(?:\.\d+)?)\s*{re.escape(unit)}\b", sentence)
                if found:
                    distance = (Decimal(found[1]), bool(_TRIP.search(sentence)), turn, sentence)
        if distance is None or not distance[1]:
            continue
        refill = None
        for turn, text in enumerate(users):
            for clause in re.split(r'(?<=[.!?])\s+|,\s+|\s+(?:and|but|so)\s+', text):
                if _REFILL.search(clause):
                    refill = (not _NO_REFILL.search(clause), turn, clause)
        amount, _, turn, sentence = distance
        need = amount if refill and refill[0] else amount * 2
        why = sentence + (' ' + refill[2] if refill else '')
        latest = max(turn, refill[1] if refill else turn)
        _user_fact(record, f"need:{unit}", (need, ''), latest, why, 'stated')
        record.read_clauses = getattr(record, 'read_clauses', set()) | {why}
        record.trip = dict(unit=unit, leg=amount, need=need, refill=bool(refill and refill[0]), told=bool(refill))


_FEAT_STOP = set("""it them one ones option options thing things something some any a an the to be have has get got do does did
really just also very more most less too so and or but for of with on in at my our your its their this that these those
able need needs want wants must""".split())
_FEAT_NEG = re.compile(r"(?i)\b(?:can'?t|cannot|can\s+not|doesn'?t|does\s+not|don'?t|isn'?t|is\s+not|aren'?t|won'?t|no|not|without|lacks?)\s+"
                       r"(?:(?:do|offer|have|cater|make|provide|serve|include|support|be|any|a|an)\s+){0,2}$")


def _only_adjective(word):
    """The dictionary knows the word only as an adjective ("important", "likely"), or does not know it as a noun at all
    ("most because"): it names no amount."""
    try:
        from . import dictionary
        found = dictionary.senses(word)
        kinds = {sense[0] for sense in (found[0] if found else []) or []}
    except Exception:
        return False
    if not kinds:
        return word in _FUNCTION_WORDS
    return 'noun' not in kinds


_FUNCTION_WORDS = {'because', 'since', 'though', 'although', 'when', 'while', 'than', 'then', 'about', 'with', 'from', 'into',
                   'that', 'this', 'these', 'those', 'what', 'which', 'there', 'here', 'for', 'and', 'but'}


def _feature_stems(text):
    return {w[:6] for w in re.findall(r"[a-z]{4,}", text.casefold()) if w not in _FEAT_STOP}


def _feature_need(record, users):
    """A thing the user needs or wants that options have or lack in words ("We need vegan options" with "Fennel can't do
    vegan, Basil does vegan"; "I want it dimmable" with "the Brite lamp is dimmable"): an option that lacks it, or is not
    said to have it when another is, drops out, and the need counts as read."""
    if len(record.options) < 2:
        return
    wants = []
    for said_at, text in enumerate(users):
        for part in re.split(r"(?<=[.!?])\s+|[,;]\s*|\s+but\s+", text.replace('’', "'")):
            m = re.search(r"(?i)\b(?:i|we)(?:\s+|(?='))(?:really\s+|also\s+|definitely\s+)?(?:need|want|must\s+have|have\s+to\s+have|require|'d\s+like|"
                          r"'ll\s+need|will\s+need|'ll\s+want|have\s+to|'ve\s+got\s+to|must)\s+(?:it\s+(?:to\s+be\s+)?|them\s+|one\s+(?:that'?s\s+|that\s+is\s+)?|something\s+|"
                          r"somewhere\s+(?:that\s+|which\s+)?)?(.+)$", part) \
                or re.search(r"(?i)\b(?:it|this|that|they|the\s+[a-z]+)\s+(?:really\s+|definitely\s+)?(?:has|have|needs?|must|'ll\s+need|will\s+need)\s+"
                             r"(?:to\s+)?(?:be\s+|take\s+|allow\s+|accept\s+|have\s+|include\s+|offer\s+|come\s+with\s+)(.+)$", part)
            if m:
                stems = _feature_stems(m[1]) - {stem for n in record.options for stem in _feature_stems(n)}
                if _option_fact(m[1]) or re.search(r"\d", m[1]):
                    # "a cordless one for the stairs": the access, date or amount words are read elsewhere; the rest is a feature
                    toks = re.findall(r"[a-z]+(?:-[a-z]+)+|[a-z]+", m[1].casefold())
                    held = set()
                    for i, c in enumerate(toks):
                        if _option_fact(c) or access_of(c) is not None:
                            # "step-free": both parts; "wheelchair access": the word naming the access too
                            held |= {p[:6] for p in c.split('-')} | ({toks[i - 1][:6]} if i and len(toks[i - 1]) >= 4 else set())
                    # "9 children": a counted word is how many, not a feature the option must have
                    counted = {w.group(1)[:6] for w in re.finditer(r"\d[\d,.]*\s+([a-z]{3,})", m[1].casefold())}
                    stems = {stem for stem in stems for w in re.findall(r"[a-z]{4,}", m[1].casefold())
                             if w[:6] == stem and stem not in held and stem not in counted and not _option_fact(w) and not re.search(r"\d", w)}
                if stems:
                    wants.append((part.strip(' .?!'), stems, said_at))
    if not wants:
        return
    # an option with nothing comparable said about it ("the wedding is on a Sunday") is what the others are for, not one of them
    has = {name: {} for name in record.options
           if any(f == 'price' or f.startswith(('meas:', 'qty:')) or f == 'seats' for f in record.option_facts(name))}
    words, phrases = {}, {}
    for text in users:
        for sentence in re.split(r"(?<=[.!?])\s+", text.replace('’', "'")):
            if re.search(r"(?i)\b(?:i|we)\s+(?:need|want|must|require|'d\s+like)\b", sentence):
                continue                              # the user's own wish is not something an option has
            marks = sorted((start, end, name) for start, end, name in _mentions(record, sentence) if name in has)
            for w in re.finditer(r"[a-z]{4,}", sentence.casefold()):
                owner = next((name for start, end, name in reversed(marks) if end <= w.start()), None)
                if owner is None or w[0] in _FEAT_STOP:
                    continue                          # each word belongs to the option named last before it
                if re.search(r"(?i)(?:\bper|\ba|\ban|\beach|/)\s*$", sentence[max(0, w.start() - 6):w.start()]) \
                        and re.search(r"[$£€]\s?\d", sentence[max(0, w.start() - 20):w.start()]):
                    continue                          # "$5 per child": the unit the price is counted in, not a feature
                since = max(end for start, end, name in marks if end <= w.start())
                has[owner][w[0][:6]] = not _FEAT_NEG.search(sentence[since:w.start()])
                words.setdefault(w[0][:6], w[0])
                verb = re.search(r"(?i)\b(has|have|offers?|allows?|takes?|accepts?|includes?|comes\s+with|welcomes?)\s+((?:[a-z-]+\s+){0,2})$",
                                 sentence[since:w.start()])
                if verb:
                    base = {'has': 'have', 'comes with': 'come with'}.get(verb[1].casefold(), re.sub(r"(?i)s$", '', verb[1]).casefold())
                    phrases.setdefault(w[0][:6], f"{base} {verb[2]}{w[0]}")
    for part, stems, said_at in wants:
        for stem in sorted(stems, key=lambda st: (-len(phrases.get(st, '')), st)):   # "night vision" whole, not "night"
            said = {name: feats[stem] for name, feats in has.items() if stem in feats}
            word = next((w for w in re.findall(r"[a-z]{4,}", part.casefold()) if w[:6] == stem), stem)
            if not any(said.values()):
                # "I want to swim" with "has a pool": the dictionary joins the activity and the thing ("swimming pool")
                linked = [f for f, full in words.items() if _feature_link(word, full)] \
                    or [f for f, full in words.items() if _kind_link(word, full)]
                if len(linked) != 1:
                    continue
                said = {name: feats[linked[0]] for name, feats in has.items() if linked[0] in feats}
                if not any(said.values()):
                    continue
                stem = linked[0]
                word = words[stem] if words[stem].endswith('s') else 'a ' + words[stem]   # "isn't said to have a pool"
            if stem in phrases:
                word = None                               # "isn't said to allow dogs": the option's own verb
            for name in list(record.options):
                if name in record.gone or name not in has:
                    continue
                if said.get(name) is False:
                    record.gone[name] = f"can't do {word or words[stem]}, which you need"
                elif name not in said:
                    record.gone[name] = f"isn't said to {phrases[stem]}" if word is None \
                        else f"isn't said to be {word}" if re.search(r"(?:able|ible|ful|ous|ive|al|ic|less)$", word) \
                        else f"isn't said to have {word}" if word.startswith('a ') else f"isn't said to offer {word}"
                else:
                    continue
                record.log.append((said_at, 'ruled out', f"{name} {record.gone[name]}"))
            record.read_clauses = tuple(getattr(record, 'read_clauses', ())) + (part,)
            break


def _kind_link(want, feature):
    """The dictionary says the option's thing is a kind of what the user wants: "pets" and "dogs" (a dog is a domestic
    animal; a pet is a domesticated animal), "parking" and "park"."""
    try:
        from . import dictionary
        wants = [b for b in dictionary.bases(want)] or [want]
        feats = [b for b in dictionary.bases(feature)] or [feature]
        if any(f in wants for f in feats[1:]) or any(w in feats for w in wants[1:]):
            return True                               # one is the other's inflection
        wsenses = dictionary.senses(wants[-1])[0] or []
        nouns = [s for s in wsenses if s[0] == 'noun']
        # a describing word ("online") is read by its own meanings: "connected to a computer network"
        gloss = ' '.join(s[1] for s in (nouns or [s for s in wsenses if s[0] == 'adjective'][:3]))[:200].casefold()
        gstems = {w[:6] for w in re.findall(r"[a-z]{4,}", gloss)}
        for sense in [x for x in (dictionary.senses(feats[-1])[0] or []) if x[0] == 'noun'][:1]:
            hyps, seen = list(sense[5] or []), 0
            while hyps and seen < 3:                  # up to three kinds up: wifi -> local area network -> computer network
                hyp = hyps.pop(0)
                seen += 1
                if hyp.casefold() == wants[-1]:
                    return True
                parts = [w[:6] for w in re.findall(r"[a-z]{4,}", hyp.casefold())]
                if len(parts) >= 2 and all(p in gstems for p in parts):
                    return True                       # "domestic animal" in the meaning of "pet"
                up = [x for x in (dictionary.senses(hyp.casefold())[0] or []) if x[0] == 'noun'][:1]
                hyps += list(up[0][5] or [])[:1] if up else []
    except Exception:
        return False
    return False


def _feature_link(want, feature):
    """The dictionary names the thing by the activity: "swim" and "pool" make "swimming pool", "park" and "space" make
    "parking space"."""
    if len(want) < 3 or want == feature:
        return False
    forms = {want, want + 'ing', want + want[-1] + 'ing', want[:-1] + 'ing' if want.endswith('e') else want + 'ing'}
    try:
        from . import dictionary
        return any((found := dictionary.senses(f"{form} {feature}")) and found[0] for form in forms)
    except Exception:
        return False


def _apply_needs(record):
    """What the user needs of a measured thing ("I use about 30GB a month") rules out an option that measures less."""
    needs = {fname[5:]: fact for (owner, fname), fact in record.facts.items() if owner == 'user' and fname.startswith('need:')}
    for unit, fact in needs.items():
        amount, noun = fact.value
        for name in list(record.options):
            facts = {f: v.value for f, v in record.option_facts(name).items() if f.startswith(f"meas:{unit}:")}
            if not facts:
                continue
            hits = [v for f, v in facts.items() if noun and f.endswith(':' + noun)] or (list(facts.values()) if len(facts) == 1 else [])
            if not hits:
                continue
            if hits[0] < amount:
                shown = (' ' + unit) if unit in ('km', 'mi', 'miles', 'kg', 'g', 'lb', 'cm', 'mm', 'm', 'hours', 'hrs', 'mph', 'kmh') \
                    else unit.upper() if len(unit) <= 3 else ' ' + unit
                trip = getattr(record, 'trip', None)
                why = (f" for {trip['leg']:g}{shown} each way" + ('' if trip['refill'] else ' with no charging at the other end'))\
                    if trip and trip['unit'] == unit and trip['need'] != trip['leg'] else ''
                record.gone[name] = f"has {hits[0]:g}{shown}" + \
                    (f" of {noun.upper() if len(noun) <= 3 else noun}" if noun else '') + f", less than the {amount:g}" + \
                    shown + ' you need' + why
                record.log.append((fact.turn, 'ruled out', f"{name} {record.gone[name]}"))


def _use_time_in_context(record):
    """"I train at 5:15" with no am/pm: the half of the day the options' own hours are in."""
    fact = record.facts.get(('user', 'use_at'))
    if fact is None or re.search(r"(?i)\d\s*(?:am|pm|a\.m|p\.m)|midnight|noon", fact.text):
        return
    hours = [f.value % 1440 for (owner, fname), f in record.facts.items()
             if owner != 'user' and fname in ('open_from', 'open_until') and isinstance(f.value, int) and f.value < 7 * 1440]
    if not hours:
        return
    at = fact.value % 1440
    other = (at + 720) % 1440
    if min(abs(other - h) for h in hours) < min(abs(at - h) for h in hours):
        fact.value = other
        record.log.append((fact.turn, 'update', f"user.use_at read as {other // 60}:{other % 60:02d} beside the opening hours"))


def _asked_kind(users):
    """The kind of thing the user asks to choose: "Which caterer?", "What venue should we book?"."""
    for text in reversed(users):
        found = re.findall(r"(?i)\b(?:which|what)\s+(?:one\s+of\s+the\s+)?([a-z]+)\b(?=[^.?!]*\?)", text)
        for noun in reversed(found):
            noun = noun.casefold()
            if noun not in ('one', 'ones', 'option', 'options', 'is', 'are', 'should', 'would', 'do', 'does', 'of', 'to', 'now'):
                return noun[:-1] if noun.endswith('s') and len(noun) > 3 else noun
    return None


def _keep_offered(record, users):
    """Compare only what the user offered: a described thing that is not the kind they asked about ("The location is
    $200" beside two caterers and "Which caterer?") is a detail, not a third option."""
    kind = _asked_kind(users)
    if not kind or len(record.options) < 3:
        return
    def fits(name):
        if name not in record.described:
            return True
        heads = {w.casefold().rstrip('s') for w in re.split(r"\s+", name)}
        return kind in heads or kind.rstrip('s') in heads
    kept = [name for name in record.options if fits(name)]
    if len(kept) >= 2 and len(kept) < len(record.options):
        for name in set(record.options) - set(kept):
            record.log.append((record.turns - 1, 'ignored', f"{name} is not a {kind}: a detail, not an option"))
        record.options = kept


_USER_TURN = re.compile(r"(?i)[,;:]?\s+(?:and\s+|but\s+|so\s+)?(?=(?:i|we|my|our|she|he|they|me|us)\b|it\s+(?:must|has\s+to|needs|should)\b|"
                        r"the\s+(?:deadline|budget|limit|cap)\b|(?:deadline|budget|limit|cap)\b|anything\s+(?:later|after)\b)")


def _mentions(record, sentence):
    """Where each option is named in a sentence: known options (or their head-noun short form) and new names that
    carry a fact right after them."""
    spans = []
    for name in record.options:
        aliases = {name}
        if name in record.described:
            aliases = _aliases(name, record.options)
        elif len(name.split()) > 1 and len({o.split()[-1] for o in record.options if len(o.split()) > 1}) == 1:
            aliases.add(name.rsplit(' ', 1)[0])
        for alias in aliases:
            article = r"(?:the\s+)?" if alias == name or name not in record.described else r"(?:the|this|that)\s+"
            for hit in re.finditer(rf"(?<![\w&]){article}{re.escape(alias)}(?![\w&])", sentence, re.I):
                spans.append((hit.start(), hit.end(), name))
    for match in _NAME.finditer(sentence):
        words = match[0].split()
        while words and _bare(words[0]) in _NOT_NAME:
            words.pop(0)
        if not words:
            continue
        name = ' '.join(words)
        start = sentence.find(name, match.start())
        if any(a <= start < b for a, b, n in spans if n in record.described):
            continue                            # "the flat on Elm Street": the street is part of the description
        rest = sentence[start + len(name):]
        listed = re.match(r",\s*([^,;.]+)", rest)
        if listed and (money(listed[1]) or _DATE.search(listed[1]) or access_of(listed[1]) is not None
                       or re.search(r"\d+\s+seats?", listed[1])) and not record.option(name):
            pass                                # "Ironpeak, second floor; Riverfit, ground floor"
        elif record.option(name) or not re.match(r"\s*(?:\(|:|,\s*[$£€]|[$£€])|\s+(?:is|was|has|have|costs?|charges?|asks?|quoted|"
                                               r"quotes|delivers?|arrives?|gets|can|seats|fits|holds|sleeps|finishes|"
                                               r"opens|offers|comes|runs|goes|needs|takes)\b", rest):
            continue
        if _bare(name.split()[0]) in _NOT_NAME or limit_day(name) or _DATE.fullmatch(name) or _common_word(name):
            continue
        spans.append((start, start + len(name), name))
    spans.sort()
    kept = []
    for span in spans:                     # drop a mention that overlaps an earlier, longer one
        if kept and span[0] < kept[-1][1]:
            if span[1] - span[0] > kept[-1][1] - kept[-1][0]:
                kept[-1] = span
            continue
        kept.append(span)
    return kept


def _bind_segments(record, sentence, turn):
    """Second capture pass. Cut the sentence at its option mentions; a day, price, seat count or access cue belongs to
    the option whose stretch of the sentence it sits in, until a clause about the user begins. Fills fields the first
    pass left empty; it never overwrites a stated fact."""
    if (_PROPOSAL.search(sentence) and not _STILL.search(sentence)) or _UNSURE.search(sentence):
        return                              # floated or hedged: nothing here is a confirmed fact
    spans = _mentions(record, sentence)
    for index, (start, end, name) in enumerate(spans):
        stop = spans[index + 1][0] if index + 1 < len(spans) else len(sentence)
        segment = sentence[end:stop]
        cut = _USER_TURN.search(segment)
        if cut and cut.start() > 0:
            segment = segment[:cut.start()]
        if not segment.strip(' ,;:.()'):
            continue
        filled = []
        price = money(segment)
        if price is not None and record.get(name, 'price') is None and not _COST_PART.search(segment) \
                and not record.facts.get((name.casefold(), 'price')):
            filled.append(('price', price))
        if record.get(name, 'arrival') is None:
            timing = without_hours(segment)          # "closes at 6pm" is when it shuts, not when it arrives
            day = _date_after_owner(timing) or (_clock_after_owner(timing) if not _DATE.search(timing) else None)
            if day:
                filled.append(('arrival', day))
        seats = _SEATS.search(segment) or re.search(r"(?i)\b(\d+)\s+(?:seats?|seater|passengers|people|guests)\b", segment)
        if seats and record.get(name, 'seats') is None:
            filled.append(('seats', int(next(g for g in seats.groups() if g))))
        way_in = access_of(segment)
        if way_in is not None and record.get(name, 'access') is None:
            filled.append(('access', way_in))
        for field_name, value in filled:
            record.add_option(name)
            record.put(name, field_name, value, turn, sentence)
            record.log.append((turn, 'bind', f"{name}.{field_name} from its part of the sentence"))


def _listed(name, users):
    return any(re.search(rf"\b{re.escape(name)}\b\s*(?:,|\bor\b|\band\b)|\b(?:or|and)\s+(?:the\s+)?{re.escape(name)}\b", text)
               for text in users)


# ----------------------------------------------------------------------------------------------------------- solver

def to_request(record):
    """The decision solver's input, built only from the record."""
    from .message_tasks import DecisionOption, DecisionRequest

    constraints = record.constraints()
    limits = {}
    if 'budget' in constraints:
        limits['cost'] = constraints['budget'].value
        limits['cost_exclusive'] = bool(constraints.get('budget_exclusive') and constraints['budget_exclusive'].value)
    described = lambda fname: any(fname in record.option_facts(name) for name in record.options)
    if 'deadline' in constraints:
        limits['deadline'] = constraints['deadline'].value.casefold()
        limits['deadline_exclusive'] = bool(constraints.get('deadline_exclusive') and constraints['deadline_exclusive'].value)
    if 'seats' in constraints:
        limits['seats'] = constraints['seats'].value
    if 'use_at' in constraints and (described('open_until') or described('open_from')):
        limits['use_at'] = constraints['use_at'].value
    if 'access' in constraints:
        limits['wheelchair' if record.access_word == 'wheelchair access' else 'step_free'] = True
    roll = _month_window(record, limits.get('deadline'))
    if roll and limits.get('deadline') in roll:
        limits['deadline'] = roll[limits['deadline']]
    options = []
    for name in record.options:
        facts = record.option_facts(name)
        price = facts.get('price')
        arrival = facts.get('arrival')
        if arrival and roll and arrival.value.casefold() in roll:
            arrival = Fact(arrival.owner, arrival.field, roll[arrival.value.casefold()], arrival.turn, arrival.text)
        seats = facts.get('seats')
        access = facts.get('access')
        options.append(DecisionOption(name=name, cost=price.value if price and price.status != 'unknown' else None,
                                      seats=seats.value if seats else None,
                                      arrival=arrival.value.casefold() if arrival else None,
                                      wheelchair=access.value if access else None,
                                      step_free=access.value if access else None,
                                      open_until=facts['open_until'].value if facts.get('open_until') else None,
                                      open_from=facts['open_from'].value if facts.get('open_from') else None))
    preference, unmeasured, scores, rated = None, '', (), ''
    latest = sorted(record.preferences, key=lambda p: p['turn'])
    if {'cost', 'deadline'} <= limits.keys() and all(option.cost is not None for option in options):
        preference = 'cost'                 # same policy as the solver's own reader: compare verified prices
    for pref in latest:
        if pref.get('field') == 'price' or (pref.get('quantity') in ('price', 'cost') and pref.get('direction') == 'min'):
            preference = 'cost'
        elif pref.get('field') == 'arrival' and described('arrival'):
            preference = 'arrival'
    quantity = next((p for p in reversed(latest) if p.get('quantity')), None)
    rated_pref = next((p for p in reversed(latest) if p.get('rated')), None)
    if not preference and quantity:
        scores = _quantity_scores(record, quantity)
        if scores:
            unmeasured = quantity['quantity']
    if not preference and rated_pref and not scores:
        unmeasured = f"which one is {rated_pref['quality']}" if not rated_pref['quality'].startswith('more ') else \
            rated_pref['quality'][5:]
        rated = rated_pref['rated']
    elif not preference and quantity and not scores and not unmeasured:
        unmeasured = quantity['quantity']
    return DecisionRequest(tuple(options), limits, preference, unmeasured, scores, rated)


def _month_window(record, deadline):
    """Days of the month in one request sit within a month of each other: beside the 29th and the 30th, "the 2nd" is
    next month's. When the days given span more than half a month, the low ones roll over (and the reply says so)."""
    days = [f.value.casefold() for (owner, field), f in record.facts.items()
            if field == 'arrival' and isinstance(f.value, str)] + ([deadline] if deadline else [])
    numbers = {}
    for day in days:
        found = re.fullmatch(r"(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)", day.strip())
        if found:
            numbers[day] = int(found[1])
    if len(numbers) < 2 or len(numbers) != len(days) or max(numbers.values()) - min(numbers.values()) <= 15:
        return {}
    top = max(numbers.values())
    return {day: f"{day} of next month" for day, number in numbers.items() if top - number > 15}


def _access_needed(record):
    return any(re.search(r"(?i)\b(?:wheelchair|step[- ]free|can['’]t\s+(?:do|manage)\s+(?:stairs|steps))\b", fact.text)
               for (owner, _), fact in record.facts.items()) and any(
        'access' in record.option_facts(name) for name in record.options)


def _quantity_scores(record, pref):
    if pref.get('unit') == '*':
        # heavy use: more of the one measured capacity the options differ on (never weight, which is a burden, not a capacity)
        per = {}
        for name in record.options:
            for fname, fact in record.option_facts(name).items():
                if fname.startswith('meas:') and fname.split(':')[1] not in ('kg', 'g', 'lb', 'lbs'):
                    per.setdefault(fname.split(':')[1], {})[name] = fact.value
        differ = [u for u, v in per.items() if len(v) == len(record.options) and len(set(v.values())) > 1]
        if len(differ) != 1:
            return ()
        unit = differ[0]
        pref['quantity'] = UNIT_WORD.get(unit, unit)
        return tuple((name, float(v), f"{v:g}{_unit_shown(unit)}") for name, v in per[unit].items())
    if pref.get('unit'):
        units = {'kg': {'kg': 1, 'g': .001, 'lb': .4536, 'lbs': .4536}, 'hours': {'hours': 1, 'hour': 1, 'hrs': 1, 'h': 1},
                 'db': {'db': 1, 'dba': 1, 'decibels': 1, 'decibel': 1}}.get(pref['unit'], {pref['unit']: 1})
        found = {}
        for name in record.options:
            for fname, fact in record.option_facts(name).items():
                unit = fname.split(':')[1] if fname.startswith('meas:') else ''
                if unit in units:
                    found[name] = (fact.value * Decimal(str(units[unit])), fact.value, unit)
        if len(found) != len(record.options):
            return ()
        sign = 1 if pref['direction'] == 'max' else -1
        return tuple((name, sign * float(base), f"{shown:g}{unit if len(unit) <= 3 else ' ' + unit}") for name, (base, shown, unit) in found.items())
    found = {}
    for name in record.options:
        for fname, fact in record.option_facts(name).items():
            if fname.startswith('qty:'):
                found[name] = fact.value
    if len(found) != len(record.options) or len({unit for _, unit, _ in found.values()}) != 1:
        return ()
    nouns = {noun for _, _, noun in found.values() if noun}
    if nouns and pref['quantity'] not in nouns and pref['quantity'] not in {unit for _, unit, _ in found.values()}:
        return ()
    sign = 1 if pref['direction'] == 'max' else -1
    return tuple((name, sign * value, f"{value:g}{unit if len(unit) <= 3 else ' ' + unit}"
                  + (f" {noun}" if noun else '')) for name, (value, unit, noun) in found.items())


def decide(record):
    """Check every hard constraint, then preferences among the eligible options only."""
    from .message_tasks import solve_decision

    request = to_request(record)
    if len(request.options) < 2 and not (getattr(record, 'gone', None) and request.options):
        return None                               # one option left only after the others dropped out is still checked
    outcome = solve_decision(request)
    record.log.append((record.turns - 1, 'decide', repr(outcome)))
    return request, outcome


# ----------------------------------------------------------------------------------------------------------- writer

def _changed_note(record):
    notes = []
    for owner, fname in sorted(record.changed):
        fact = record.facts.get((owner, fname))
        if not fact or fname.endswith('_exclusive') or owner == 'event':
            continue
        if fact.status != 'corrected':
            continue
        if fname == 'price' and fact.value is not None:
            notes.append(f"With {fact.owner} at ${fact.value:,}")
        elif fname == 'budget':
            notes.append(f"With your budget now ${fact.value:,}")
    return ', and '.join(notes[:1] + [note[0].lower() + note[1:] for note in notes[1:]])


def decision_reply(record, ask=''):
    """The visible answer to the decision, or None when the record does not hold a decision."""
    from .message_tasks import choice_contrast, choice_text

    alternatives = record.get('user', 'budget_options')
    if alternatives:
        picks = []
        for amount in alternatives:
            record.facts[('user', 'budget')] = Fact('user', 'budget', amount, record.turns - 1, 'alternative')
            outcome = decide(record)
            result = outcome[1] if outcome else None
            picks.append(result[0] if result and result[0] else
                         'tie' if result and 'tied' in result[1] else None)
        record.facts.pop(('user', 'budget'), None)
        if len(set(picks)) == 1 and picks[0] not in (None, 'tie'):
            record.facts[('user', 'budget')] = Fact('user', 'budget', min(alternatives), record.turns - 1, 'alternative')
            outcome = decide(record)
            record.facts.pop(('user', 'budget'), None)
            names = ' or '.join(f"${amount:,}" for amount in alternatives)
            body = _articles(record, choice_text(picks[0], outcome[1][1], '', grounded=True))
            return f"Either way ({names}), the answer is the same. {body}", picks[0]
        if len(set(picks)) > 1:
            parts = [f"with ${amount:,} both fit and they stay tied" if pick == 'tie' else
                     f"with ${amount:,} only {pick} fits" if pick else f"with ${amount:,} neither fits"
                     for amount, pick in zip(alternatives, picks)]
            names = ' or '.join(f"${amount:,}" for amount in alternatives)
            return (f"The answer depends on your budget: {'; '.join(parts)}. Which budget applies, {names}?"), None
        record.facts[('user', 'budget')] = Fact('user', 'budget', max(alternatives), record.turns - 1, 'alternative')
    decided = decide(record)
    if not decided:
        return None
    request, outcome = decided
    if outcome is None and len(request.options) == 1 and record.gone and not request.limits:
        # the others dropped out on a fact the user gave ("has 10GB, less than the 25GB you need"): the one left is the answer
        left = request.options[0].name
        why = '; '.join(f"{n} {w}" for n, w in record.gone.items())
        cost = f" (${request.options[0].cost:,})" if request.options[0].cost is not None else ''
        fresh = any(t == record.turns - 1 and stage == 'ruled out' for t, stage, _ in record.log)
        return (f"I'd choose {left}{cost}, the only one that fits." if fresh else
                f"I'd choose {left}{cost}, the only one that fits: {why}."), left
    if outcome is None:
        return _difference_question(record, request)
    picked, rationale, comparisons = outcome
    record.comparison = [rationale, *comparisons]
    if picked:
        lead = _changed_note(record)
        # a later turn changed a fact: the new answer gives its reason whatever the turn's wording
        body = _articles(record, choice_text(picked, rationale, ask if record.turns == 1 else '', grounded=True))
        rejected = [c for c in comparisons if c.startswith('I ruled out')]
        if rationale and ' because ' not in body and (rejected or len(request.options) > 1):
            # the solver's reason is part of the answer: "I'd choose Kestrel." alone hides why Volta lost
            body = body.rstrip('.') + f" because {_articles(record, rationale)}."
        if rejected and body.endswith(f"because {_articles(record, rationale)}."):
            body += ' ' + _articles(record, ' '.join(c.rstrip('.') + '.' for c in rejected[:2]))
        body += _articles(record, choice_contrast(comparisons, ask))
        return (f"{lead}, {_soften(body)}" if lead else body), picked
    # An unknown capacity cannot make a rejected option eligible. When this is
    # the sole remaining check for a single option, make the pick conditional.
    if request.limits.get('seats') and rationale.startswith("I need these details"):
        from .message_tasks import _compare_option
        remaining = []
        for option in request.options:
            reasons, missing, violations, _ = _compare_option(option, request.limits, request.preference)
            if not violations:
                remaining.append((option.name, reasons, missing))
        if len(remaining) == 1:
            name, reasons, missing = remaining[0]
            if missing == ['capacity'] and reasons:
                seats = request.limits['seats']
                body = f"I'd choose {name} only if it seats at least {seats}, because " + ' and '.join(reasons)
                return _articles(record, body + f'. Can {name} accommodate {seats} people?'), name
    question = _missing_question(record, rationale)
    if question:
        return question, None
    lead = _changed_note(record)
    text = rationale
    if rationale.startswith(('Neither', 'No option')) and comparisons:
        # say why each one fails: the deciding facts, not just the verdict
        text = rationale.rstrip('.') + ': ' + '; '.join(c.replace(': it ', ' ', 1) for c in comparisons) + '.'
        budget = request.limits.get('cost')
        over = sorted((o.cost - budget, o.name) for o in request.options if o.cost is not None and budget is not None and o.cost > budget)
        if over and all('budget' in c for c in comparisons):
            gap, name = over[0]
            text += (f" {name} is the closest, ${gap:,} over. You could ask {name} to come down to ${budget:,}, stretch the "
                     f"budget by ${gap:,}, or get one more quote to compare.")
    elif 'remain tied' in rationale:
        tied = [o.name for o in request.options if re.search(rf"\b{re.escape(o.name)}\b", rationale.split(' both remain')[0])]
        tied = tied or [o.name for o in request.options]
        out = [o.name for o in request.options if o.name not in tied]
        names = ' and '.join(tied)
        shared = '; '.join(_fact_line(record, name) for name in tied)
        word = 'both' if len(tied) == 2 else 'all'
        need = _unread_need(record)
        if need:
            need_text = re.sub(r"(?i)\bmy\b", 'your', re.sub(r"(?i)\b(?:i|me|we)\b", 'you', need))
            return (f"{names} {'both' if len(tied) == 2 else 'all'} fit the limits you gave, but I can't check one thing you said "
                    f"against them: {need_text}. Which of them fits that? Then I'll pick."), None
        cheaper = _cheaper_dominates(request, tied) if not need else None
        if cheaper:
            note = f" {' and '.join(out)} {'does' if len(out) == 1 else 'do'} not meet your requirements." if out else ''
            return ((f"{lead}, " if lead else '') + cheaper[0] + note), cheaper[1]
        text = (f"{names} {word} meet what you've asked for ({shared}), so they {word} remain tied on what you've told me.")
        if out:
            text += f" {' and '.join(out)} {'does' if len(out) == 1 else 'do'} not meet your requirements."
        priced_tied = sorted((o for o in request.options if o.name in tied and o.cost is not None), key=lambda o: o.cost)
        if len(priced_tied) == len(tied) >= 2 and priced_tied[0].cost < priced_tied[1].cost:
            saving = priced_tied[1].cost - priced_tied[0].cost
            text += (f" On price alone {priced_tied[0].name} saves you ${saving:,}, so I'd lean that way unless something else "
                     f"matters more to you, like location or reviews.")
        else:
            text += " Tell me what else matters, like location or reviews, and I'll pick one."
    return (f"{lead}: {_soften(text)}" if lead else text), None


def _articles(record, text):
    """Lower-case option names ("blue tent") read as common nouns and take "the"."""
    for name in record.options:
        if name[:1].islower():
            text = re.sub(rf"(?<![Tt]he )\b{re.escape(name)}\b", f"the {name}", text)
    return text


def _sentence_case(text):
    """A sentence that now opens with an added "the" starts with a capital."""
    return re.sub(r"(^|[.!?]\s+)(the)\b", lambda m: m[1] + 'The', text)


def _soften(text):
    """Lower-case the first word after a lead-in unless it is a name or "I"."""
    first = text.split()[0]
    if first.startswith(("I'", "I ")) or first == 'I' or first[1:2].isupper() or first[1:].islower() is False:
        return text
    return text[0].lower() + text[1:] if first.lower() in ('neither', 'no', 'both', 'all') else text


def _unread_need(record):
    """A sentence where the user states a need ("I can only go Saturday") that put no fact on the record: the options
    may differ on it, so price alone must not decide."""
    texts = [f.text for f in record.facts.values() if f is not None and f.owner == 'user'] + list(getattr(record, 'user_fact_texts', ()))
    value = re.compile(r"(?i)[$£€]\s?\d|\d|\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|tomorrow|weekend)\b")
    for sentence in getattr(record, 'user_sentences', []):
        for part in re.split(r"[,;]\s*|\s+(?:and|but|so)\s+", sentence):
            if not re.search(r"(?i)\b(?:i|we|my|our|me|us|i'm|we're)\b", part):
                continue                          # an option's own detail ("Shear ... only weekdays") is not the user's need
            if not re.search(r"(?i)\b(?:only|need|needs|must|have\s+to|has\s+to|can'?t|cannot|require[sd]?|allergic|"
                             r"(?:i|we)\s+(?:have|own)\s+an?\s+\w+)\b|"
                             # how they'll use it: "I'll be on video calls all day", "we work from home"
                             r"\b(?:i|we)(?:'ll|\s+will)\s+be\s+(?:on|doing|working|using|running|making)\b|\b(?:i|we)\s+(?:work|rely)\s+(?:on|from)\b|"
                             # where and how they live or travel: "I live somewhere really hilly", "we commute 20 miles"
                             r"\b(?:i|we)\s+(?:live|commute|cycle|ride|drive|walk|travel)\b|"
                             # how they use things: "we often have friends staying over", "I usually cook for six"
                             r"\b(?:i|we)\s+(?:often|usually|always|regularly|sometimes|tend\s+to|a\s+lot\s+of\s+the\s+time)\s+(?:have|host|get|do|go|use|need|work|cook|travel|"
                             r"take|carry|walk|drive|entertain|sleep|store|keep)\b", part):
                continue
            heads = {w.casefold().rstrip('s') for n in record.options for w in re.findall(r"[A-Za-z]{4,}", n)}
            if heads & {w.casefold().rstrip('s') for w in re.findall(r"[A-Za-z]{4,}", part)}:
                continue                          # "I need a meeting room" beside "the upstairs room": the thing being chosen
            read = (value.search(part) and any(t and part.strip(' .?!') in t for t in texts)) or \
                any(part.strip(' .?!') in t for t in getattr(record, 'read_clauses', ()))
            if not read:
                return part.strip(' .?!')
    return None


def _cheaper_dominates(request, names=None):
    """Options the same on everything known except price: the cheaper one is better on every count the user gave. A fact
    known for only some options counts only when the user has a limit on it."""
    opts = [o for o in request.options if names is None or o.name in names]
    if len(opts) < 2 or any(o.cost is None for o in opts) or request.limits:
        return None                               # with a limit both meet, the tie stands (they fit equally well)
    limited = {'wheelchair': 'access', 'arrival': 'deadline', 'seats': 'seats', 'open_until': 'use_at'}
    for attr in ('wheelchair', 'arrival', 'seats', 'open_until'):
        values = {str(getattr(o, attr, None)) for o in opts}
        if limited[attr] not in request.limits and not any(k.startswith(limited[attr]) for k in request.limits):
            values.discard('None')
        if len(values) > 1:
            return None
    for attr in ('open_from', 'open_until'):
        if len({str(getattr(o, attr, None)) for o in opts}) > 1:
            return None                           # one opens earlier or closes later: price is not the only difference
    record = current.get()
    if record is not None:
        measured = {}
        for o in opts:
            for fname, fact in record.option_facts(o.name).items():
                if fname.startswith('meas:'):
                    measured.setdefault(fname.split(':')[1], {})[o.name] = fact.value
        met = {u for u in measured if record.get('user', f'need:{u}') is not None}
        if any(len(v) == len(opts) and len(set(v.values())) > 1 and u not in met for u, v in measured.items()):
            return None                           # more memory, less weight: the cheaper one is not better on every count
    costs = sorted(opts, key=lambda o: o.cost)
    if costs[0].cost == costs[1].cost:
        return None
    best = costs[0]
    others = '; '.join(f"{o.name} is ${o.cost:,}" for o in costs[1:])
    others = ', '.join(f"{o.name} at ${o.cost:,}" for o in costs[1:])
    return (f"I'd choose {best.name}. It costs ${best.cost:,}, less than {others}, and nothing else you've told me separates them.", best.name)


UNIT_WORD = {'kg': 'weight', 'g': 'weight', 'lb': 'weight', 'tb': 'storage', 'hours': 'battery life', 'mah': 'battery', 'w': 'power',
             'kw': 'power', 'l': 'capacity', 'ml': 'capacity', 'litres': 'capacity', 'liters': 'capacity', 'mp': 'camera resolution',
             'hz': 'refresh rate', 'cm': 'size', 'in': 'screen size', 'inch': 'screen size', 'mbps': 'speed', 'db': 'loudness', 'rpm': 'speed'}
UNIT_UPPER = {'gb', 'tb', 'mb', 'w', 'kw', 'l', 'mp', 'mah'}


def _unit_shown(unit):
    return {'mah': 'mAh', 'hz': 'Hz', 'mbps': 'Mbps', 'db': 'dB'}.get(unit) or (unit.upper() if unit in UNIT_UPPER else unit)


def _sole_feature(record, request):
    """(option, "a garden") when exactly one option is said to have something ("Oak Close ... has a garden") and no
    other option is said to have anything."""
    found = {}
    for sentence in getattr(record, 'user_sentences', []):
        for o in request.options:
            m = re.search(rf"(?i)\b{re.escape(o.name)}\b[^.;]*?\b(?:has|have|comes\s+with|offers|includes|with)\s+((?:an?\s+|its\s+own\s+|free\s+|fast\s+)?"
                          rf"(?:\d+(?:\.\d+)?[\s-]?[a-z]+\s+)?[a-z][a-z-]+(?:\s+[a-z][a-z-]+)?)", sentence)
            # "has a 12 hour battery": a measured feature; a price is not one
            if m and not re.search(r"(?i)[$£€]\d", m[1]) and not re.search(r"(?i)\d+(?:\.\d+)?\s*(?:pounds|quid|dollars|euros|p)\b", m[1]):
                nxt = [x.name for x in request.options if x.name != o.name and x.name in sentence[m.start():m.end()]]
                if not nxt:
                    found[o.name] = m[1].strip()
    return next(iter(found.items())) if len(found) == 1 else None


def _difference_question(record, request):
    """No limit decides it yet: say how the options differ and ask the one question that would."""
    need = _unread_need(record)
    cheaper = _cheaper_dominates(request) if not need else None
    if cheaper:
        return cheaper
    if need and len(request.options) >= 2:
        names = ' and '.join(o.name for o in request.options)
        need_text = re.sub(r"(?i)^(?:i|we)\b", 'you', need)
        need_text = re.sub(r"(?i)\b(?:i|me)\b", 'you', need_text)
        need_text = re.sub(r"(?i)\bmy\b", 'your', need_text)
        only = _sole_feature(record, request)
        if only:
            name, feature = only
            others = ' and '.join(o.name for o in request.options if o.name != name)
            cost = next((o.cost for o in request.options if o.name == name), None)
            price = f" ({'$'}{cost:,})" if cost is not None else ''
            return (f"You said {need_text}. {name} is the one with {feature}, and {others} isn't said to have anything "
                    f"like that, so if {feature} {'cover' if re.search(r'[^s]s$', feature) and not feature.startswith(('a ', 'an ')) else 'covers'} it, "
                    f"I'd choose {name}{price}. If not, which of them fits?"), name
        return (f"I can't yet check {names} against one thing you said: {need_text}. Which of them fits that? "
                f"Then I'll pick."), None
    record_ = current.get() or record
    opens = {o.name: getattr(o, 'open_from', None) for o in request.options}
    if None not in opens.values() and len(set(opens.values())) > 1:
        clock = lambda m: f"{(m // 60) % 12 or 12}{':%02d' % (m % 60) if m % 60 else ''}{'am' if m < 720 else 'pm'}"
        parts = [f"{n} opens at {clock(v)}" + (f" and costs ${o.cost:,}" if o.cost is not None else '')
                 for (n, v), o in zip(opens.items(), request.options)]
        return f"The difference is opening time: {'; '.join(parts)}. What time do you usually go?", None
    closes = {o.name: getattr(o, 'open_until', None) for o in request.options}
    if None not in closes.values() and len(set(closes.values())) > 1:
        clock = lambda m: f"{((m % 1440) // 60) % 12 or 12}{':%02d' % (m % 60) if m % 60 else ''}{'am' if (m % 1440) < 720 else 'pm'}"
        parts = [f"{n} finishes at {clock(v)}" + (f" and costs ${o.cost:,}" if o.cost is not None else '')
                 for (n, v), o in zip(closes.items(), request.options)]
        return f"The difference is the finishing time: {'; '.join(parts)}. What time can you get there?", None
    measured = {}
    for o in request.options:
        for fname, fact in record_.option_facts(o.name).items():
            if fname.startswith('meas:'):
                unit, noun = fname.split(':')[1], fname.split(':')[2]
                measured.setdefault(unit, {})[o.name] = (fact.value, noun)
    differ = {u: v for u, v in measured.items() if len(v) == len(request.options) and len({x for x, _ in v.values()}) > 1
              and record_.get('user', f'need:{u}') is None}     # a need every option meets no longer separates them
    if differ and all(o.cost is not None for o in request.options):
        cheap = min(request.options, key=lambda o: o.cost)
        dear = [o for o in request.options if o is not cheap]
        gains = []
        for unit, values in differ.items():
            noun = next((nn for _, nn in values.values() if nn), '')
            shown = ' vs '.join(f"{values[o.name][0]:g}{_unit_shown(unit)}" for o in [*dear, cheap])
            word = {'gb': noun.upper() if len(noun) <= 4 and noun else 'GB'}.get(unit) or UNIT_WORD.get(unit) or noun or unit
            gains.append(f"{word} ({shown})")
        names = ' and '.join(o.name for o in dear)
        return (f"{cheap.name} is cheaper at ${cheap.cost:,} ({names} ${', $'.join(f'{o.cost:,}' for o in dear)}), but they differ on "
                f"{' and '.join(gains)}. What matters more to you: the lower price, or {' and '.join(g.split(' (')[0] for g in gains)}? "
                f"Or tell me your budget and how you'll use it, and I'll pick."), None
    fields = [('wheelchair', 'step-free access', "Do you need step-free access?"),
              ('arrival', 'timing', "By what day do you need it?"),
              ('seats', 'size', "How many people does it need to fit?"),
              ('cost', 'price', "What's the most you want to spend?")]
    for attr, label, question in fields:
        values = {o.name: getattr(o, attr) for o in request.options}
        if None in values.values() or len(set(map(str, values.values()))) < 2:
            continue
        if attr == 'wheelchair':
            parts = [f"{name} {'has a step-free way in' if value else 'has no step-free way in'}" for name, value in values.items()]
        elif attr == 'arrival':
            parts = [f"{name} arrives {value.capitalize()}" for name, value in values.items()]
        elif attr == 'seats':
            parts = [f"{name} seats {value}" for name, value in values.items()]
        else:
            parts = [f"{name} costs ${value:,}" for name, value in values.items()]
        return f"The difference is {label}: {'; '.join(parts)}. {question}", None
    return None


def _fact_line(record, name):
    facts = record.option_facts(name)
    parts = []
    if facts.get('price') and facts['price'].value is not None:
        parts.append(f"${facts['price'].value:,}")
    if facts.get('arrival'):
        f = facts['arrival']
        # "open 6am-10pm": an opening time read where an arrival would be; say it as hours, not as arriving
        opening = re.search(r"(?i)\bopen(?:s|ing)?\b|\bclos(?:es|ing)\b|\d\s*(?:am|pm)?\s*[-–]\s*\d", f.text or '')
        parts.append(f"open until {f.value}" if opening else f"arrives {f.value}")
    if facts.get('seats'):
        parts.append(f"seats {facts['seats'].value}")
    return f"{name} {', '.join(parts)}" if parts else name


def _missing_question(record, rationale):
    found = re.match(r"I need these details to check the options: (.+)\.$", rationale)
    if not found:
        return None
    first = found[1].split(', ')[0]
    name, _, missing = first.partition(': ')
    noun = 'price'
    fact = record.facts.get((name.casefold(), 'price'))
    if fact is not None and fact.status == 'unknown' and fact.text in ('rate', 'quote', 'fee', 'estimate', 'bid', 'number',
                                                                     'figure', 'cost'):
        noun = {'number': 'price', 'figure': 'price'}.get(fact.text, fact.text)
    if 'price' not in missing:
        noun = missing.split(' and ')[0]
        if 'access' in noun:
            return f"I can't check {name} yet: does {name} have {noun}?"
        if 'arrival' in noun:
            return f"I can't check {name} yet: when can {name} deliver?"
        if 'seat' in noun:
            return f"I can't check {name} yet: how many people does {name} seat?"
    known = [o for o in record.options if o != name and record.get(o, 'price') is not None]
    lead = ''
    budget = record.get('user', 'budget')
    if known and 'price' in missing and budget is not None:
        fits = [o for o in known if record.get(o, 'price') <= budget]
        over = [o for o in known if o not in fits]
        if fits:
            lead = f"{' and '.join(fits)} {'fits' if len(fits) == 1 else 'fit'} your ${budget:,} budget, but "
        elif over:
            lead = (f"{' and '.join(over)} {'is' if len(over) == 1 else 'are'} over your ${budget:,} limit, so it comes down to "
                    f"{name}, and ")
    wanted = {'quote': 'quoted price', 'estimate': 'estimated price', 'bid': 'bid price'}.get(noun, noun)
    return f"{lead}I can't compare {name} until I know its {noun}. What is {name}'s {wanted}?"


def _template(record, room=None):
    event = record.event()
    recipient = re.sub(r"(?i)^the\s+", '', event.get('recipient') or 'everyone')
    title = event.get('title') or 'meeting'
    kind = event.get('kind') or 'invite'
    when = ' '.join(filter(None, [f"on {event['date']}" if event.get('date') else '',
                                   f"at {event['time']}" if event.get('time') else '']))
    room = room or event.get('room')
    where = f" in {room}" if room else ''
    if kind == 'invite':
        return f"Hi {recipient}, you're invited to our {title} {when}{where}. Hope to see you there!".replace('  ', ' ')
    return f"Hi {recipient}, a reminder that our {title} is {when}{where}.".replace('  ', ' ').replace(' is .', '.')


def _previous_draft(messages):
    """The body of the last draft the assistant wrote, without its lead-in and closing offer."""
    for message in reversed(messages[:-1]):
        if message.get('role') != 'assistant':
            continue
        lines = [line for line in message.get('content', '').splitlines() if line.strip()]
        body = [line for line in lines if not re.match(r"(?i)^(?:here['’]s|here is|want it|would you like|i (?:changed|updated))", line)]
        return '\n'.join(body)
    return ''


def draft_reply(record, messages=()):
    """Rewrite the requested message: change only the corrected fields in the last draft, keep everything else."""
    event = record.event()
    if not record.wants('draft') or not event:
        return None
    body = _previous_draft(list(messages))
    changed = [record.facts[key] for key in record.changed if key[0] == 'event' and record.facts.get(key)]
    edited = body
    for fact in changed:
        if fact.was is None or not edited:
            edited = ''
            break
        pattern = rf"(?<!\w){re.escape(str(fact.was))}(?!\w)"
        found = re.search(pattern, edited, re.I)
        if not found:
            edited = ''
            break
        end = found.end()
        part = r"\s+(?:morning|afternoon|evening|night|lunchtime)\b"
        after = re.match(part, edited[end:], re.I)
        if after and re.search(part.replace('\\s+', '\\b'), ' ' + str(fact.value), re.I):
            end += after.end()             # "Tuesday morning" -> "Thursday afternoon": the old part of the day goes too
        if fact.field == 'recipient':
            edited = re.sub(pattern, lambda _: str(fact.value), edited, flags=re.I)
        else:
            edited = edited[:found.start()] + str(fact.value) + edited[end:]
    if changed and edited:
        # A second reference in the old draft may still state the superseded time or venue.
        current = {str(value).casefold() for value in event.values()}
        if any(fact.was is not None and str(fact.was).casefold() not in current and
               re.search(rf'(?<!\w){re.escape(str(fact.was))}(?!\w)', edited, re.I) for fact in changed):
            edited = ''
        for field in ('date', 'time', 'room', 'recipient', 'title'):
            value = event.get(field)
            if value and str(value).casefold() not in edited.casefold():
                edited = ''
                break
    if not edited and not event.get('title') and _previous_draft(list(messages)):
        # no title was ever read ("drinks", or a plain message): the template would invent "our meeting"; the
        # message reviser (deliverable.read_edit) changes the earlier draft in place instead
        return None
    text = edited or _template(record)
    kind = event.get('kind') or 'invite'
    framed = any(re.match(r"(?i)^(?:here['’]s|here is)", m.get('content', '')) for m in list(messages)[-2:-1])
    return f"Here's the updated {kind}:\n\n{text}" if framed or not edited else text      # keep the earlier framing


def decide_and_draft(record, messages):
    """A pick plus a message in one request: write the message even when the pick is blocked, and ask only for the gap."""
    decided = decide(record)
    if not decided or decided[1] is None:
        return None
    picked, rationale, _ = decided[1]
    kind = record.event().get('kind') or 'invite'
    if picked:
        lead = _articles(record, f"I'd choose {picked} because {rationale}.")
        return f"{lead}\n\nHere's the {kind}:\n\n{_template(record, room=picked)}"
    question = _missing_question(record, rationale)
    names = ' or '.join(record.options)
    if not question and re.match(r"I need these details", rationale):
        question = f"What does each option cost: {', '.join(record.options)}?"
    if not question and 'tied' in rationale:
        question = f"Both fit, so which do you prefer, {names}?"
    if not question:
        question = f"{rationale} Which one should I put in the {kind}?"
    elif record.preferences and any(p.get('field') == 'price' for p in record.preferences) and \
            not any(record.get(o, 'price') is not None for o in record.options):
        question = f"What do {' and '.join(record.options)} cost? Then I can fill in the cheaper one."
    draft = _template(record, room=f"[{names}]")
    return f"Here's the {kind} with the place left open:\n\n{draft}\n\n{question}"


def delivered(record, reply, picked=None):
    """Check the visible reply delivers what was asked: the pick, a clear 'neither', a question, or the draft."""
    if record.wants('decide') and not (picked and picked in reply or re.search(r"(?i)\bneither\b|\bno option\b|\?|\btie|\bboth\b",
                                                                            reply)):
        return ['decision not delivered']
    if record.last_asks('draft') or (record.wants('draft') and any(o == 'event' for o, _ in record.changed)):
        event = record.event()
        misses = [key for key in ('date', 'time', 'room') if event.get(key) and str(event[key]) not in reply]
        if misses:
            return [f"draft lost {', '.join(misses)}"]
    return []


def _shape(request):
    """A reading's content, for telling whether two readers saw the same decision."""
    if not request or not getattr(request, 'options', None):
        return None
    options = sorted((o.name.casefold(), o.cost, o.seats, (o.arrival or '').casefold() or None, o.wheelchair, o.step_free)
                     for o in request.options)
    limits = {k: (v.casefold() if isinstance(v, str) else v) for k, v in request.limits.items() if v not in (False, None)}
    return (options, sorted(limits.items(), key=str), request.preference, request.unmeasured or '',
            getattr(request, 'user_rated', '') or '')


def _covers(existing, mine):
    """The other reading saw the same options and every hard limit this record found."""
    if not existing or not getattr(existing, 'options', None):
        return False
    names = lambda request: {o.name.casefold() for o in request.options}
    keys = lambda request: {k for k, v in request.limits.items() if not k.endswith('_exclusive') and v not in (None, False)}
    return names(existing) == names(mine) and keys(mine) <= keys(existing)


def _known(request):
    """How much of the decision a reading holds: option facts, hard limits and a preference."""
    if not request or not getattr(request, 'options', None):
        return -1
    facts = sum(value is not None for option in request.options
                for value in (option.cost, option.seats, option.arrival, option.wheelchair, option.step_free))
    limits = sum(1 for key in request.limits if not key.endswith('_exclusive'))
    return facts + 2 * limits + bool(request.preference or request.unmeasured)


def reply(messages, existing=None):
    """The record route in the user's own currency: amounts are read as numbers, so a reply written with "$" is shown
    with the symbol the user used ("£900", "€40")."""
    found = _reply(messages, existing)
    if not isinstance(found, dict) or not found.get('response'):
        return found
    said = ' '.join(str(m.get('content', '')) for m in messages if isinstance(m, dict) and m.get('role') == 'user')
    symbols = set(re.findall(r"[$£€]", _plain_amounts(said)))
    if len(symbols) == 1 and symbols != {'$'}:
        found = dict(found, response=re.sub(r"\$(?=\s?\d)", symbols.pop(), found['response']))
    return found


def _reply(messages, existing=None):
    """The record route: a decision answer, a corrected draft, or None to leave the turn to other routes.

    ``existing`` is the single-turn reader's decision request. The record answers when it read at least as much, or
    when a later turn changed a fact; otherwise the turn stays with the reader that saw more."""
    record = build(messages)
    current.set(record)
    try:
        from .request_clauses import compile_evidence
        if compile_evidence(messages).reported_choice:
            return None                    # someone else's choice: the reported-choice route answers it
    except Exception:
        pass
    users = [m.get('content', '') for m in messages if m.get('role') == 'user']
    last = users[-1] if users else ''
    priced = record.priced()
    changed_decision = record.turns > 1 and any(owner != 'event' for owner, _ in record.changed)
    shared_note = record.turns > 1 and any(turn == record.turns - 1 and stage == 'ignored' for turn, stage, _ in record.log)
    new_preference = record.turns > 1 and any(p.get('turn') == record.turns - 1 for p in record.preferences)
    # an option ruled out by what this turn says ("I want to swim as well" with only one having a pool)
    newly_gone = record.turns > 1 and any(turn == record.turns - 1 and stage == 'ruled out' for turn, stage, _ in record.log)
    # a need said in this turn that no fact covers ("we really need outdoor space"): still a reason to look again
    unread_now = record.turns > 1 and (lambda n: bool(n) and n.casefold() in last.casefold())(_unread_need(record))
    changed_decision = changed_decision or shared_note or new_preference or newly_gone or unread_now
    decision_live = (len(priced) >= 2 or (record.gone and len(priced) >= 1)) and record.wants('decide') \
        and (record.last_asks('decide') or changed_decision)
    if decision_live and record.turns > 1 and ('user', 'deadline') in record.changed:
        loose = []
        for sentence in re.split(r'(?<=[.!?])\s+', last):
            if not _mentions(record, sentence):
                loose += [day_text(d) for d in _DATE.finditer(sentence)]
        if len(set(loose)) > 1:
            # two new days and no option to tie them to: which one is the limit is the open question
            days = ' or '.join(dict.fromkeys(loose))
            return dict(route='chat/record-decision', response=f"Which day must it arrive by: {days}? Then I'll recheck "
                        f"{' and '.join(record.options)}.", sources=[], record_checked=True)
    if decision_live and existing is not None and not changed_decision and not record.get('user', 'budget_options'):
        mine = to_request(record)
        same = _shape(existing) == _shape(mine)
        unknown = any(f.status == 'unknown' for f in record.facts.values())
        if (same and _covers(existing, mine) and not unknown) or (_covers(existing, mine) and _known(mine) < _known(existing)
                                                                    and not unknown):
            record.log.append((record.turns - 1, 'route', 'single-turn reader holds as much; it answers'))
            decision_live = False
    if decision_live and not record.last_asks('draft'):
        answer = decision_reply(record, last)
        if answer:
            text, picked = answer
            if shared_note and not any(owner != 'event' for owner, _ in record.changed):
                text = "That cost applies to every option, so it doesn't change the comparison. " + text
            gone_now = [f"{n} {why}" for n, why in record.gone.items()
                        if any(t == record.turns - 1 and stage == 'ruled out' and msg.startswith(n) for t, stage, msg in record.log)]
            if gone_now:
                text = f"Since {' and '.join(gone_now)}, that leaves {' and '.join(record.options)}. " + text
            text = _sentence_case(_articles(record, text))
            misses = delivered(record, text, picked)
            if not misses:
                return dict(route='chat/record-decision', response=text, sources=[], record_trace=list(record.log),
                            record_checked=True, choice_comparison=list(record.comparison))
    if record.last_asks('draft') and record.last_asks('decide') and len(record.options) >= 2:
        blocked = any(f.status == 'unknown' for f in record.facts.values()) or len(priced) < len(record.options)
        implicit = not _DECIDE.search(last)
        if blocked or implicit:
            text = decide_and_draft(record, messages)
            if text:
                return dict(route='chat/record-draft', response=text, sources=[], record_trace=list(record.log),
                            record_checked=True)
    revised = any(owner == 'event' and record.facts[(owner, field)].was is not None
                  for owner, field in record.changed if (owner, field) in record.facts)
    if record.wants('draft') and revised and not decision_live:
        text = draft_reply(record, messages)
        if text and not delivered(record, text):
            evidence = {field: dict(turn=fact.turn, value=fact.value)
                        for (owner, field), fact in record.facts.items()
                        if owner == 'event' and field != 'kind' and str(fact.value).casefold() in text.casefold()}
            return dict(route='chat/record-draft', response=text, sources=[], record_trace=list(record.log),
                        event_evidence=evidence)
    return None
