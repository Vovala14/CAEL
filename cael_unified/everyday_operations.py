"""Match goals to authored actions and check the available choices before replying."""
from functools import lru_cache
import re

from . import chat_compose, request_checks
from . import everyday_decisions, everyday_dialogue, everyday_speech
from .everyday_choices import CHOICES
from .everyday_mechanisms import MECHANISMS
from .everyday_methods import METHODS


@lru_cache(maxsize=256)
def _cue(pattern):
    return re.compile(r'\b(?:' + pattern + r')\b', re.I)


_ASK = _cue(r'how|help|suggest|recommend|what|could|should|can|any tips|ideas|looking for|need|ways?|advice|tips?|please|struggling|keeps?|keep|won.t|i.m trying|i.ve|i lost')
_EXPLAIN = re.compile(r'^(?:so[, ]+)?(?:why\b|how come\b|how (?:does|do|is|are) (?!i\b|we\b)|(?:can you )?explain\b)', re.I)
_COUNT = re.compile(r'\b(?:(?:suggest|recommend|list|name|give (?:me|us)|share|offer|propose|what are|come up with|'
                    r'i (?:need|want)|we (?:need|want)|looking for|could (?:i|we) (?:get|have))\s+(?:exactly )?|exactly )'
                    r'(?P<n>\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?P<noun>[a-z-]+)', re.I)
_NUM = request_checks._NUMBER
_TIME_UNITS = {'minutes', 'minute', 'mins', 'min', 'hours', 'hour', 'people', 'person', 'kids', 'adults', 'friends',
               'of', 'days', 'day', 'years', 'year'}
_TIME = re.compile(r'\b(under|less than|at most|within|in|only have|no more than)\s+(\d+|five|ten|fifteen|twenty|thirty)\s*(?:minutes?|mins?)\b', re.I)
_TIME_NUMBER = dict(_NUM, fifteen=15, twenty=20, thirty=30)
_COMPLEX = _cue(r'allerg\w*|diagnos\w*|medicat\w*|pregnan\w*|urgent|emergency|password|safety.critical|legally|nutrition facts')
_RESTRICTED = _cue(r'without|only|no|must|except|avoid|strictly|allergic|can.t|cannot|under|less than|budget|vegetarian|vegan|gluten.free|dairy.free|nut.free|kosher|halal|keto|high.protein|low.carb|don.t have')
_OTHER_INTENT = _cue(r'what did (?:i|you|we) say|you said earlier|do you remember|write (?:code|a poem|a story)|translate|summari[sz]e|'
                     r'just (?:listen|vent)|don.t want (?:any )?advice|not looking for (?:any )?advice|pretend|fictional|according to')
_LIST_GOAL = _cue(r'ideas?|suggest\w*|recommend\w*|options?|activities|list|name|examples?|ways? to|what (?:can|could|should) (?:i|we) (?:do|eat|try|play)|something to (?:do|eat|try|play)|things to (?:do|eat|try|play)|(?:need|want|give me|share) (?:some|a few|\d+|two|three|four|five)')
_REQUEST_WORDS = set("""i we us me my our you a an the be am is are do does can could should would will want looking
for got have has get have any some something things what which please give show list suggest recommend name offer
share few good easy simple ideas options suggestions activities activity game games play do fun ways to pass time
spend afternoon evening weekend try eat bring take along work have make prepare prep people friends group of at on
in it that with and or each them needs need must be all both stay really about looking would like any other more
there exactly just only quick short lunch lunches snack snacks breakfast breakfasts dinner dinners meal meals study
methods revision tips learn study techniques strategies review notes material memory studying""".split())
_DOMAINS = {
    'meet-people': r'(?:meet|get to know) (?:new |local )?(?:people|neighbors?|neighbours?)|make (?:new |local )?friends',
    'personalize-room': r'personali[sz]e (?:my |a |the )?(?:room|space|bedroom)|make (?:my |a |the )?(?:plain |rental |rented |spare )*(?:room|bedroom|space) feel (?:personal|homely|like home)',
    'connection': r'(?:stay|keep) (?:connected|in touch|close)|maintain (?:a |our )?(?:long.distance )?friendships?',
    'gift': r'(?:gift|present) ideas|gifts?|presents?',
    'less-waste': r'(?:waste less food|(?:cut|reduce|avoid) (?:household |kitchen |food )*waste|reduce food waste)',
    'focus': r'(?:stay|keep|remain) focus\w*|avoid distractions|protect (?:my |our )?focus',
    'food': r'lunch\w*|snacks?|dinners?|meals?|breakfasts?',
    'activity': r'activities|activity|games?|icebreakers?|pastimes?|entertain\w*|(?:things?|something) (?:(?:i|we) (?:can|could|might)|to) do|pass the time|spend .+ (?:evening|afternoon)|keep .+ occupied|what (?:can|could) we do for fun',
    'learning': r'study methods?|revision (?:methods?|ideas?)|ways to (?:study|revise|practi[cs]e|memorize)|study (?:tips|ideas|strategies|techniques)|review .+ (?:notes|learned)|learn .+ (?:notes|vocabulary)',
}
# Each phrase is consumed before checking for unsupported restrictions.
_PROPERTIES = {
    'noheat': r'(?:without|no|don.t (?:have|use)|can.t use) (?:access to )?(?:a |an |any )?(?:microwave|oven|stove|heat|kitchen|cooking)(?: or (?:an? )?(?:oven|microwave|stove))?|no.cook|no.heat|microwave.free|cold',
    'vegan': r'vegan|(?:without|no) animal products',
    'vegetarian': r'vegetarian|meatless|meat.free|(?:without|no) meat',
    'dairyfree': r'dairy.free|(?:without|no) dairy',
    'glutenfree': r'gluten.free|(?:without|no) gluten',
    'protein': r'high.protein|protein.rich',
    'free': r'free(?: of charge)?|no.cost|low.cost|on a budget|at no cost|(?:without|no) (?:spending|buying)(?: any(?:thing| money))?|zero budget',
    'screenfree': r'screen.free|offline|(?:without|no) (?:using )?(?:any )?(?:screens?|phones?|internet|wifi|devices?)',
    'noequipment': r'(?:without|no) (?:any )?(?:equipment|materials?|supplies|props)|no.prep',
    'quiet': r'quiet\w*|silent\w*|(?:without|no) (?:noise|talking|speaking)',
    'indoor': r'indoors?|rainy|at home|inside|raining',
    'outdoor': r'outdoors?|outside',
    'seated': r'seated|sitting|(?:without|no) (?:standing|walking)',
    'group': r'group|together|friends|family|team|(?:two|three|four|five|six|\d+) (?:of us|people|friends)',
    'solo': r'alone|solo|on my own|by myself',
    'portable': r'portable|to go|(?:to |can )?take (?:to work|along)|pack(?:ed)? lunch',
    'creative': r'creative|arts? and crafts',
    'social': r'icebreakers?',
    'remote': r'long.distance|far apart|from (?:a )?distance|remotely',
    'async': r'asynchronous\w*|(?:without|no) (?:calls|phone calls|meetings)|different time zones',
    'wall-safe': r'(?:without|no) (?:(?:putting|making|drilling) )?(?:holes? in (?:the )?walls?|drilling|nails?|fixing things to (?:the )?wall)',
    'local': r'nearby|locally|in (?:my|our|the) neighbou?rhood',
}
_DETAIL = _cue(r'why|how come|what makes .+ work')
_FOLLOW = re.compile(r'^(?:ok[, ]+|and |but |so )?(?:why(?: is that| does (?:that|it) (?:work|help))?|'
                     r'(?:make (?:it|that) |something |can you be )(?:shorter|simpler|brief)|'
                     r'what (?:else|if that (?:doesn.t|does not) work)|another (?:way|idea|option)|'
                     r'anything else|give me another(?: one)?|what.s (?:the )?(?:first|next) step)[?!. ]*$', re.I)


def _number(text):
    values = {m['n'].lower() for m in _COUNT.finditer(text) if m['noun'].lower() not in _TIME_UNITS}
    if len(values) == 1:
        n = values.pop()
        return int(n) if n.isdigit() else _NUM.get(n)
    return 0 if values else None


def _out(text, key):
    return dict(route='chat/everyday-operation', response=text, details='Authored everyday operation: ' + key,
                everyday_operation=key)


def _options(text, count):
    if not (_LIST_GOAL.search(text) or re.search(r'\bany\b.+\b(?:games|lunches|snacks|meals)\b', text, re.I)):
        return None
    domains = [k for k, cues in _DOMAINS.items() if _cue(cues).search(text)]
    if len(domains) != 1:
        return None
    domain = domains[0]
    if domain == 'activity' and _cue(r'video game|board games? to buy|movies?|sporting events?|podcasts?|computer games?|gaming|party favors|gaming console').search(text):
        return None
    if domain == 'food' and _cue(r'restaurant|lose weight|calories|weight loss|diet plan|prices?|leftovers?|recipe for|using|made (?:from|with)|ingredients on hand').search(text):
        return None
    remainder = text.replace('’', "'")
    wanted = set()
    # Common scene adjuncts describe where or when the choice will be used.
    # Preserve their implications and leave other purpose/condition clauses intact.
    remainder = re.sub(r"\b(?:while|as) (?:i|we) (?:wait|are waiting)\b(?: for (?:an? |the |our |my )?(?:appointment|bus|train|flight|turn))?", ' ', remainder, flags=re.I)
    if domain=='food':
        outing = re.compile(r"\b(?:(?:i'm |we're |i am |we are )?(?:taking|bringing|carrying) (?:my |our |a )?(?:lunch|dinner|snacks?|food) |(?:to take|to bring|to carry) )to (?:the |a |our |my )?(?:park|office|museum|train|picnic|school|beach|work)\b",re.I)
        if outing.search(remainder):
            wanted.add('portable')
            remainder=outing.sub(' ',remainder)
    remainder = re.sub(r'\bwithout (?:using )?(?:a|an|any) ', 'without ', remainder, flags=re.I)
    # Coordinate exclusions before consuming them, so "without X or Y"
    # applies to both properties and an unknown second property stays visible.
    remainder = re.sub(r'\b(without|no) ([a-z]+)(?:,? (?:and|or) (?:any )?((?!no\\b|without\\b)[a-z]+))\b',
                       lambda m: f'{m[1]} {m[2]} and {m[1]} {m[3]}', remainder, flags=re.I)
    minutes = None
    if bound := _TIME.search(remainder):
        n = bound[2].lower()
        minutes = (int(n) if n.isdigit() else _TIME_NUMBER[n]) - int(bound[1].lower() in ('under', 'less than'))
        remainder = remainder[:bound.start()] + ' ' + remainder[bound.end():]
    for trait, pattern in _PROPERTIES.items():
        if _cue(pattern).search(remainder):
            wanted.add(trait)
            remainder = _cue(pattern).sub(' ', remainder)
    if domain == 'food':
        meal = re.search(r'\b(breakfast|lunch|dinner|snack)(?:es|s)?\b', text, re.I)
        if meal:
            wanted.add(meal[1].lower())
    remainder = _cue(_DOMAINS[domain]).sub(' ', remainder.casefold().replace("we've", "we have").replace("i've", "i have"))
    if domain in ('connection', 'gift'):
        remainder = _cue(r'(?:my |a |our )?(?:friend|partner|brother|sister|cousin|family|parent|neighbor|neighbour)s?').sub(' ', remainder)
    if domain == 'meet-people':
        remainder = _cue(r'as a newcomer|for a new neighbou?r|(?:without|no) (?:joining (?:a |the )?)?gym').sub(' ', remainder)
    if (_RESTRICTED.search(remainder) or any(word not in _REQUEST_WORDS and word not in _NUM
            and not word.isdecimal() for word in re.findall(r"[\w'-]+", remainder))):
        return None
    # Unqualified topic mentions do not turn a troubleshooting or factual question into a recommendation.
    if not wanted and count is None:
        return None
    rows = [item for item in CHOICES[domain] if wanted <= item.traits and (minutes is None or item.minutes <= minutes)]
    if not rows:
        return None
    target = count if count is not None else 3
    if not 1 <= target <= 10:
        return None
    chosen = rows[:target]
    lines = [f'{i}. {row.title}: {row.detail}' for i, row in enumerate(chosen, 1)]
    if len(chosen) < target:
        lines.insert(0, f'I have {len(chosen)} options that fit those limits out of the {target} requested.')
    if domain == 'food' and wanted & {'dairyfree', 'glutenfree', 'vegan'}:
        lines.append('Choose versions of packaged ingredients that meet your dietary requirement.')
    return _out('\n'.join(lines), 'choices/' + domain)


# Cues are words, not roles: "my friend lent me a book" and "I lent my friend a book" share every cue word. A method
# written from the owner's side must not answer the person who borrowed, and the other way round.
_SPEAKER_HOLDS = re.compile(r"\b(?:\w+ (?:lent|loaned|gave) me|i borrowed|i(?:'ve| have)? still (?:got|have)|"
                            r"(?:haven.t|have not|never|didn.t|did not) (?:returned|given (?:it |them )?back|paid (?:it |them )?back)|"
                            r"(?:when|before|as) i (?:return|give) (?:it|them|\w+ \w+) back|i owe)\b", re.I)
OWNER_SIDE = frozenset({'return-borrowed-property'})


def _method(text):
    found = [row for row in METHODS if all(_cue(group).search(text) for group in row.cues)]
    if _SPEAKER_HOLDS.search(text):
        found = [row for row in found if row.key not in OWNER_SIDE]
    if not found:
        return None
    keys = {row.key for row in found}
    if 'share-the-floor' in keys:
        found = [row for row in found if row.key not in ('take-a-turn', 'practical-meeting-entry')]
    elif 'take-a-turn' in keys:
        found = [row for row in found if row.key != 'practical-meeting-entry']
    if 'find-friction' in keys:
        found = [row for row in found if row.key != 'separate-cause-from-symptom']
    if 'prevent-tangles' in keys:
        found = [row for row in found if row.key != 'separate-flexible-strands']
    if found:
        strongest = max(len(row.cues) for row in found)
        found = [row for row in found if len(row.cues) == strongest]
    return found[0] if len(found) == 1 else None


def _primary(text):
    if answer := everyday_dialogue.reply(text):
        return _out(answer, 'dialogue')
    if _EXPLAIN.search(text) and not _RESTRICTED.search(text):
        explanations = [(i, reason, example) for i, (left, right, reason, example) in enumerate(MECHANISMS)
                        if (a := _cue(left).search(text)) and (b := _cue(right).search(text))
                        and (a.end() <= b.start() or b.end() <= a.start())]
        if len(explanations) == 1:
            i, reason, example = explanations[0]
            return _out(reason + ' ' + example, f'explain/{i}')
    count = _number(text)
    if count != 0 and (options := _options(text, count)):
        return options
    row = _method(text)
    if not row or not _ASK.search(text) or count is not None or _EXPLAIN.search(text):
        return None
    # Leave highly specific sub-requests and explicit conditions to their own readers.
    simplified = re.sub(r"(?i)\b(?:say(?:ing)? no|can.t (?:find|start|get started)|can.t commit|"
                        r"without (?:being|sounding) (?:rude|pushy|mean)|without making it awkward)\b", '', text)
    if row.key == 'listen-before-fixing':
        simplified = re.sub(r'(?i)\bwithout (?:taking over|trying to fix it|giving advice)\b', '', simplified)
    if _RESTRICTED.search(simplified) or _cue(r'quote|translate|write a poem|how much|recipe|summari[sz]e|steps? to (?:download|install)|why|broken (?:bone|skin)').search(simplified):
        return None
    return _out(row.action + ' ' + row.reason, row.key)


def reply(messages):
    text = messages[-1]['content'].strip()
    # This reader consumes both enumerated choices and the complete new constraint.
    # The standalone "which should I take?" wording is ambiguous without those choices.
    if not any(chat_compose.restricted(m['content']) or chat_compose.CRISIS.search(m['content'])
               or chat_compose._NOT_THIS.search(m['content']) for m in messages[-3:] if m['role'] == 'user'):
        if decision := everyday_decisions.reply(messages):
            return _out(decision, 'feasible-alternative')
    if not chat_compose._safe(text) or _COMPLEX.search(text) or _OTHER_INTENT.search(text):
        return None
    if speech := everyday_speech.reply(messages):
        return speech
    if len(messages) >= 3 and messages[-2]['role'] == 'assistant' and messages[-3]['role'] == 'user':
        original = messages[-3]['content']
        change = re.fullmatch(r"(?:(?:actually|instead|also)[, ]+)?(?:make (?:it|that) |give me )?(?:(\d+|two|three|four|five) )?(?:options? |ideas? )?(?:that are |and |but |keep (?:it|them) |they (?:must|have to) be )?(indoor[s]?|outdoor[s]?|quiet|screen.free|vegan|vegetarian|dairy.free|gluten.free|seated|portable)[.!? ]*", text, re.I)
        if change and chat_compose._safe(original):
            prev_count = _number(original)
            old = _options(original, prev_count)
            if old and old['response'] == messages[-2]['content']:
                new_count = _NUM.get(change[1], int(change[1]) if change[1] and change[1].isdigit() else prev_count)
                for trait, opposite in (('indoor', 'outdoor'), ('outdoor', 'indoor')):
                    if change[2].lower().startswith(trait):
                        original = _cue(_PROPERTIES[opposite]).sub(' ', original)
                return _options(original + ' ' + change[2], new_count)
    follow_text = re.sub(r"[?!.]\s*(?:i|we) (?:only |just )?have (?:two|three|four|five|ten|\d+) minutes?[.!? ]*$", '?', text, flags=re.I)
    if len(messages) >= 3 and _FOLLOW.fullmatch(follow_text):
        # Resolve references only against a real previous visible answer we can reproduce.
        if messages[-2]['role'] != 'assistant' or messages[-3]['role'] != 'user':
            return None
        original = messages[-3]['content']
        if not chat_compose._safe(original) or not (row := _method(original)):
            return None
        prior = _primary(original)
        if not prior or prior['response'] != messages[-2]['content']:
            return None
        detail = row.reason if _DETAIL.search(follow_text) else row.action.split('. ')[0].rstrip('.') + '.'
        if re.search(r'else|another|next|doesn.t|does not', follow_text, re.I):
            detail = row.alternative
        return _out(detail, row.key + '/follow-up')
    return _primary(text)
