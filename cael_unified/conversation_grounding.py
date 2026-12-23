"""Bind conversation acts to authored knowledge using separate content roles."""

from collections import Counter
from dataclasses import dataclass
import re

from . import confidence, conversation_cards, open_ended_chat, understand
from .chat_compose import _safe
from .conversation_knowledge import DISTINCTIONS, ENTRIES, SOCIAL, SUGGESTIONS
from .discussion import _allowed


_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?", re.UNICODE)
_WHY = re.compile(
    r'(?:why(?: is it| does it seem| do people)?|how come|what explains|what causes|'
    r'how (?:does|do|can|did)(?! (?:i|we|you)\b)) (?P<topic>.+)', re.I)
_COMPARE = (
    re.compile(r'(?:what(?: is|[’\x27]s)|how (?:would|could|do) (?:you|we) (?:describe|explain|tell)) '
               r'(?:the )?difference between (?P<a>.+?) and (?P<b>.+)', re.I),
    re.compile(r'(?:how (?:does|do|is|are)) (?P<a>.+?) (?:differ from|different from) (?P<b>.+)', re.I),
    re.compile(r'how (?:can|do|would) (?:you|we|i) tell (?P<a>.+?) from (?P<b>.+)', re.I),
)
_METHOD = re.compile(
    r'(?:(?:how (?:can|could|would|should|do) (?:i|we|you)|'
    r'what(?: is|[’\x27]s| would be) (?:one |a |a good |a practical )?(?:simple |useful |practical |quick )?way to|'
    r'(?:suggest|give me|recommend) (?:one|a) (?:simple |practical |quick )?way to) (?P<goal>.+))', re.I)
_SAY = re.compile(
    r'\b(?:what (?:should|can|could|would|do) (?:i|we|you) (?:(?:kindly|gently|politely|respectfully|tactfully) )?(?:say|write|text|tell)|'
    r'how (?:should|can|could|do|would) (?:i|we|you) (?:(?:kindly|gently|politely|respectfully|tactfully) )?'
    r'(?:respond|reply|reassure|support|say|apologi[sz]e|decline)|'
    r'(?:one|a|a nice|a good|a kind|a gentle) way to (?:respond|reply|reassure|support|say|apologi[sz]e|decline)|'
    r'help me (?:respond|reply|apologi[sz]e|reassure|say))\b', re.I)
_PERSON = re.compile(
    r'\b(?:friend|friends|partner|classmate|colleague|coworker|co-worker|neighbou?r|sibling|'
    r'teammate|student|someone|guest|person|child|parent|my (?:brother|sister)|her|him|them)\b', re.I)
_SCRIPT = re.compile(r'\b(?:say|write|text|tell|what words|word it|reassure|decline)\b', re.I)
_PICK = re.compile(r'^(?:what(?: is|[’\x27]s| would be)|which|(?:name|suggest|give me) (?:one|a)) '
                   r'(?P<subject>.+)$', re.I)
_OPTION_LIMIT = re.compile(r'\b(?:if|when|for a person who|on a budget|instead|without|with only|and)\b', re.I)
_UNREAD = re.compile(
    r'\b(?:without|unless|except|only|exactly|at most|at least|no more|under \d+|'
    r'not using|avoid using|no longer|instead of|in (?:\d+|one|two|three) (?:minutes?|sentences?|words?)|'
    r'and (?:how|what|why|when|who|which|then|also)|or (?:how|what|why|when|who|which))\b', re.I)
_EXCLUSION = re.compile(
    r'(?P<stem>.+?) (?:(?P<intro>without|when (?:we|i) (?:can[’\x27]t|cannot)) (?P<limit>[^?]+))$', re.I)
_SUPPORTED_LIMITS = (
    ('buying', re.compile(r'(?:buying|purchasing|buy|purchase) (?:new |any )?'
                          r'(?:anything|supplies|materials|items|equipment|folders|boxes|labels|labels or trays|containers|trays)', re.I)),
    ('screens', re.compile(r'(?:using |use )?(?:an? |any )?(?:screens?|app[s]?|phones?|devices?|computer[s]?)', re.I)),
)
_NO_BUY = frozenset({'shared-placement', 'visible-order', 'welcoming-participation', 'repeatable-maintenance'})
_NO_SCREEN = frozenset({'shared-placement', 'visible-order', 'welcoming-participation', 'habit-at-point-of-use',
                        'decision-load', 'feedback-in-context', 'transfer-by-variation'})
_COSTS = {'buying': _NO_BUY, 'screens': _NO_SCREEN}
_NEG = re.compile(r'\b(?:no|never|not|cannot|isn[’\x27]t|doesn[’\x27]t|don[’\x27]t)\b', re.I)
_SCOPE = re.compile(r'\b(?:although|whereas|but|because|before|after|vs|versus|rather than|as opposed to)\b', re.I)
_REFERENTIAL = re.compile(r'^(?:it|they|that|this|them|those|these|she|he)\b', re.I)
_OTHER_TASK = re.compile(
    r'\b(?:according to|from the (?:text|article|passage)|latest|current(?:ly)?|historically|'
    r'in my area|who invented|legal|medical|interest rates?|cite|verify|prove|diagnos\w*)\b', re.I)
_ONGOING = re.compile(
    r'^(?:in (?:this|our) chat,?\s*)?(?:please )?(?:use only|only use|do not (?:mention|ask)|'
    r'don[’\x27]t (?:mention|ask)|answer in|keep (?:it|all replies) (?:under|to)|no (?:advice|questions))\b', re.I)
_FOLLOW = (
    ('example', re.compile(r'(?:(?:(?:can|could|would) you )?(?:give|show)(?: me)? (?:a concrete|a practical|an|one) example|'
                            r'(?:what would|what does) that look like(?: in practice)?|for example)', re.I)),
    ('limit', re.compile(r'(?:is that always true|are there any exceptions|when (?:does|would) that (?:fail|stop working|not work)|'
                          r'what(?: is|[’\x27]s) the (?:catch|downside|drawback)|any (?:downside|drawback)s?)', re.I)),
    ('reason', re.compile(r'(?:why (?:does that help|would that help|that works|is that helpful)|'
                           r'how does that help|why would you say that)', re.I)),
)
_WEAK = frozenset({'chat/relation-unsure', 'chat/open-ended-unsure', 'chat/social-choice-clarify',
                   'chat/everyday-suggest', 'chat/followup-noted', 'chat/request-clarify', 'chat/story-unsupported'})
_MECHANISM = re.compile(r'\b(?:because|when|lets?|allows?|depends|means|causes?|results? in|reduces?|'
                        r'lowers?|leads? to|makes?|by \w+ing)\b', re.I)
_TRANSIT = re.compile(r'\b(?:buses|bus|trains?|shuttles?|transit|ferr(?:y|ies)|metro)\b', re.I)
_TRANSIT_OUTCOME = re.compile(r'\b(?:attend|attendance|access|who can|participat\w*|classes?|events?|join)\b', re.I)
_EXTENDED = re.compile(r'\b(?:ran|run|operat\w*|went|go|depart\w*|end\w*|left) (?:a little |much )?later\b|'
                       r'\b(?:add\w* more|extend\w*) .{0,22}\b(?:hours?|service|departures?|trips?)\b', re.I)
_CUT = re.compile(r'\b(?:stopp\w*|stop|operat\w*|ceased|end\w*|finished|ended) (?:much )?earlier\b|'
                  r'\b(?:cut|reduc\w*) .{0,20}\b(?:hours?|departures?|service|trips?)\b', re.I)
_CHANNEL_CAP = re.compile(
    r'\b(?:(?:a|an|the) )?(?P<channel>notice ?board|message board|announcements? board|event calendar|bulletin board|display) '
    r'(?:could|can|were to) (?:display|hold|list|show|have|fit) only '
    r'(?:\d+|one|two|three|four|five|six|a few) (?:messages?|notices?|announcements?|events?|items?)\b', re.I)
_CAP_OUTCOME = re.compile(r'\b(?:posting|post|notices?|announcements?|messages?|leave out|slot|'
                           r'prioriti[sz]\w*|people see|get seen|display)\b', re.I)
_WRITTEN_VOTE = re.compile(r'\b(?:switch\w*|mov\w*) to written (?:votes?|ballots?)\b', re.I)
_DELIBERATION = re.compile(r'\b(?:discuss\w*|conversation\w*|speak\w*|talk|consensus|participat\w*)\b', re.I)
_DIALOGUE = re.compile(
    r'(?:write|invent|give me|draft|make up) (?:a |an )?(?:(?:two|2)[- ]line|two lines of) '
    r'(?:exchange|dialogue|conversation) between (?P<first>.+?) and (?P<second>.+)', re.I)
_SPEAKER = re.compile(r"(?:a |an |the )?(?:(?:tired|curious|excited|overexcited|new|busy|nervous|"
                      r"helpful|quiet|impatient) )?(?P<role>bus driver|driver|conductor|passenger|"
                      r"traveler|traveller|librarian|reader|visitor|teacher|student|pupil|learner|"
                      r"shopkeeper|shop assistant|customer)", re.I)
_SPEECH = (
    (('bus driver', 'driver', 'conductor'), ('passenger', 'traveler', 'traveller'),
     'I’ll call your stop. You can sit where you can see the street.',
     'I’ll try, but I want to catch the first glimpse of the station.'),
    (('librarian',), ('reader', 'visitor'),
     'You can open any book on that shelf before you decide.',
     'Good. I’ve changed my mind three times just looking at the covers.'),
    (('teacher',), ('student', 'pupil', 'learner'),
     'Show me the first step where you had to guess.',
     'Here. I got the answer, but I couldn’t do that part twice.'),
    (('shopkeeper', 'shop assistant'), ('customer',),
     'Take it over to the door. Everything looks darker on this shelf.',
     'Oh, that’s the color I was looking for. I almost walked past it.'),
)
_PRACTICAL_EXAMPLES = (
    (re.compile(r'\b(?:kitchen|pantry|cooking|cupboards?)\b', re.I),
     'If mugs and tea are kept on the same shelf, put them together at the spot you can reach first. Keep the same spot clear when the mugs are in use.'),
    (re.compile(r'\b(?:workshop|garage|tools?)\b', re.I),
     'If you keep measuring tools and fasteners together, give the measuring tools a fixed open space and the fasteners a separate one. The empty space tells people where each item goes back.'),
    (re.compile(r'\b(?:office|desk|stationery)\b', re.I),
     'If people usually take an envelope and a sheet of paper together, place them side by side near the front and reserve a separate area for less-used supplies.'),
)


def _stem(word):
    return understand.stem(word.casefold().replace('’', "'"))


def _terms(text):
    return {_stem(word) for word in _WORD.findall(text)}


def _role(text):
    return frozenset(_stem(alias) for alias in text.split())


_BANK = tuple((entry, _role(entry.topic), _role(entry.relation)) for entry in ENTRIES)
_TOPIC_COUNTS = Counter(term for _, topics, _ in _BANK for term in topics)
_RELATION_COUNTS = Counter(term for _, _, effects in _BANK for term in effects)
_CONTRASTS = tuple((record, re.compile(rf'\b(?:{record.first})\b', re.I),
                    re.compile(rf'\b(?:{record.second})\b', re.I)) for record in DISTINCTIONS)
_SOCIAL = tuple((record, re.compile(rf'\b(?:{record.cue})\b', re.I)) for record in SOCIAL)
_SUGGESTIONS = tuple((record, re.compile(record.topic, re.I)) for record in SUGGESTIONS)


@dataclass(frozen=True)
class Reply:
    act: str
    subject: str
    body: str
    example: str
    limit: str
    reason: str
    roles: tuple[frozenset[str], ...] = ()


def _clean(text):
    return ' '.join(text.strip().rstrip(' ?!.').split())


def _weight(words, counts):
    return sum(1 / counts[word] for word in words)


def _entry(text, method=False, constraint=''):
    known = _terms(text)
    ranked = []
    for entry, topics, effects in _BANK:
        if method and not entry.advice:
            continue
        if constraint and entry.name not in _COSTS[constraint]:
            continue
        topic_hits, effect_hits = topics & known, effects & known
        if not topic_hits or not effect_hits or len(topic_hits | effect_hits) < 2:
            continue
        # Distinct anchors matter more than repeated words in the question.
        score = _weight(topic_hits, _TOPIC_COUNTS) + _weight(effect_hits, _RELATION_COUNTS)
        if score >= 0.87:
            ranked.append((score, entry, topic_hits, effect_hits))
    ranked.sort(key=lambda row: row[0], reverse=True)
    if not ranked or (len(ranked) > 1 and ranked[0][0] - ranked[1][0] < 0.24):
        return None
    _, entry, topics, effects = ranked[0]
    lead = {'buying': 'Use the space and materials you already have. ', 'screens': 'Keep it offline. '}
    body = (lead.get(constraint, '') + entry.advice + ' ' + entry.explanation) if method else entry.explanation
    example = entry.example
    if method and entry.name == 'shared-placement':
        example = next((specific for pattern, specific in _PRACTICAL_EXAMPLES if pattern.search(text)), example)
    return Reply('method' if method else 'explanation', entry.name, body, example, entry.limit,
                 entry.explanation, (topics, effects))


def _comparison(text):
    for pattern in _COMPARE:
        if not (parts := pattern.fullmatch(text)):
            continue
        a, b = parts['a'], parts['b']
        if any(not (1 <= len(term.split()) <= 10) or _SCOPE.search(term) or _UNREAD.search(term)
               or re.search(r'\b(?:and|or|both)\b', term, re.I) for term in (a, b)):
            return None
        matches = [entry for entry, first, second in _CONTRASTS
                   if (first.search(a) and second.search(b)) or (first.search(b) and second.search(a))]
        if len(matches) == 1:
            entry = matches[0]
            return Reply('comparison', f'{a} / {b}', entry.answer, entry.example, entry.limit, entry.answer,
                         (frozenset(_terms(a)), frozenset(_terms(b))))
    return None


def _social(text):
    if not (_SAY.search(text) and (_PERSON.search(text) or re.search(r'\b(?:say no|apologi[sz]e)\b', text, re.I))):
        return None
    matched = [record for record, cue in _SOCIAL if cue.search(text)]
    if len(matched) != 1:
        return None
    record = matched[0]
    wants_words = bool(_SCRIPT.search(text) or re.search(r'\b(?:respond|reply)\b', text, re.I))
    body = f'“{record.utterance}”' if wants_words else record.step
    return Reply('social-words' if wants_words else 'social-approach', record.name, body, record.example,
                 record.limit, record.reason)


def _suggest(text):
    if not (request := _PICK.fullmatch(text)) or _OPTION_LIMIT.search(request['subject']):
        return None
    if re.search(r'\b(?:two|three|four|several|list|first|second|the best|the worst|favorite ever)\b', text, re.I):
        return None
    matched = [record for record, cue in _SUGGESTIONS if cue.search(request['subject'])]
    if len(matched) != 1:
        return None
    record = matched[0]
    return Reply('suggestion', request['subject'], record.answer, record.example, record.limit, record.answer)


def _projection(text):
    if not (change := open_ended_chat._PROJECT.fullmatch(text)) or _OTHER_TASK.search(text):
        return None
    premise, outcome = change['before'] or change['after'], change['ask'] or change['first']
    if (re.search(r'\b(?:unless|except|without|not|only if|and then|either|before|after)\b', premise, re.I)
            or re.search(r'\band (?:what|how|where|why)\b', outcome, re.I)):
        return None
    if _TRANSIT.search(premise) and _TRANSIT_OUTCOME.search(outcome):
        extended, reduced = _EXTENDED.search(premise), _CUT.search(premise)
        if bool(extended) == bool(reduced):
            return None
        if extended:
            body = ('A later service could let people attend without leaving early or arranging another way home. '
                    'It helps most where the route serves the venue and the final departure is actually after the activity ends.')
        else:
            body = ('An earlier end to service could leave some attendees without a way home. '
                    'They might have to leave early, find another ride, or skip the activity.')
        return Reply('forecast', 'transport access', body,
                     'An evening class is easier to attend when its end time leaves enough room to catch the last service.',
                     'A later departure alone does little if people cannot reach the stop or the route bypasses the venue.',
                     'A person needs both a route to the venue and a usable way to get home afterward.')
    if (limited := _CHANNEL_CAP.fullmatch(premise)) and _CAP_OUTCOME.search(outcome):
        label = limited['channel']
        body = (f'With fewer places on the {label}, people may stop posting routine updates and repeated reminders. '
                'Urgent notices and messages useful to many people have a stronger case for a slot. '
                'People might combine smaller items into one notice when the limit rewards doing so.')
        return Reply('forecast', 'scarce public notices', body,
                     'Three recurring announcements could share one weekly summary, leaving room for a date that just changed.',
                     'Without a clear replacement rule, old notices can keep their spots simply because nobody removes them.',
                     'Limited space creates a choice about which notices reach the shared audience.')
    if _WRITTEN_VOTE.search(premise) and _DELIBERATION.search(outcome):
        body = ('Writing can give quieter people a way to register a choice without having to win a turn to speak. '
                'The group may spend less of the discussion taking positions in public and more of it clarifying options. '
                'A written vote is private only if the group keeps individual votes private.')
        return Reply('forecast', 'written votes', body,
                     'A group could discuss the options first and give everyone time to write a choice before counting.',
                     'Writing down choices need not change who leads the discussion before the vote.',
                     'Giving everyone a way to record a choice changes participation in the vote itself.')
    return None


def _dialogue(text):
    if not (scene := _DIALOGUE.fullmatch(text)):
        return None
    first, second = scene['first'], scene['second']
    speakers = _SPEAKER.fullmatch(first), _SPEAKER.fullmatch(second)
    if not all(speakers):
        return None
    for a_group, b_group, a_line, b_line in _SPEECH:
        a, b = [speaker['role'].casefold() for speaker in speakers]
        if a in a_group and b in b_group:
            body = f'{a.capitalize()}: {a_line}\n{b.capitalize()}: {b_line}'
        elif b in a_group and a in b_group:
            body = f'{a.capitalize()}: {b_line}\n{b.capitalize()}: {a_line}'
        else:
            continue
        return Reply('dialogue', f'{first} / {second}', body, '', '', '')
    return None


def _analyze(text):
    if not _safe(text) or _OTHER_TASK.search(text) or text.count('?') > 1:
        return None
    question = _clean(text)
    if fiction := _dialogue(question):
        return fiction
    # A recognized equipment restriction is part of the plan. All other
    # restrictions stay with the established request and format handlers.
    if limited := _EXCLUSION.fullmatch(question):
        limit = next((kind for kind, pattern in _SUPPORTED_LIMITS if pattern.fullmatch(limited['limit'])), None)
        if limit and not _UNREAD.search(limited['stem']) and _allowed(limited['stem']):
            if method := _METHOD.fullmatch(limited['stem']):
                return _entry(method['goal'], method=True, constraint=limit)
        return None
    if not _allowed(question):
        return None
    if _UNREAD.search(question):
        if _CHANNEL_CAP.search(question) and not _UNREAD.search(_CHANNEL_CAP.sub('the display', question)):
            return _projection(question)
        return None
    if scenario := _projection(question):
        return scenario
    if distinction := _comparison(question):
        return distinction
    if social := _social(question):
        return social
    if reason := _WHY.fullmatch(question):
        if not (_NEG.search(reason['topic']) or _SCOPE.search(reason['topic']) or _REFERENTIAL.match(reason['topic'])):
            return _entry(reason['topic'])
        return None
    if practical := _METHOD.fullmatch(question):
        if not (_NEG.search(practical['goal']) or _SCOPE.search(practical['goal']) or _REFERENTIAL.match(practical['goal'])):
            return _entry(practical['goal'], method=True)
    return _suggest(question)


def _move(text):
    return next((kind for kind, pattern in _FOLLOW if pattern.fullmatch(_clean(text))), None)


def _continuation(messages):
    current = _move(messages[-1]['content'])
    if current is None or len(messages) < 3:
        return None
    prior_moves = set()
    for i in range(len(messages) - 3, max(-1, len(messages) - 8), -2):
        user, assistant = messages[i:i+2]
        if user['role'] != 'user' or assistant['role'] != 'assistant':
            return None
        if move := _move(user['content']):
            prior_moves.add(move)
            continue
        original = _analyze(user['content'])
        if original is None or original.body != assistant['content'] or current in prior_moves:
            return None
        if any(getattr(original, _move(messages[j]['content'])) != messages[j+1]['content']
               for j in range(i + 2, len(messages) - 1, 2)):
            return None
        body = getattr(original, current)
        if not body or body == original.body:
            return None
        return Reply('followup', original.subject, body, original.example, original.limit, original.reason)
    return None


def _fits(previous, text, proposal):
    """Preserve an existing reply that visibly covers the requested operation."""
    if confidence.label(previous) == 'not answered':
        return False
    body = previous.get('response', '').replace(text.strip(' ?!'), '').strip()
    words = _terms(body)
    if proposal.roles and not all(role & words for role in proposal.roles):
        return False
    if proposal.act == 'explanation':
        return bool(_MECHANISM.search(body))
    if proposal.act == 'social-words':
        return bool(re.search(r'“[^”]+”|"[^"]+"', body) and not previous.get('route', '').startswith('chat/local'))
    return False


def reply(messages, draft):
    route = draft.get('route', '')
    verification = draft.get('verification')
    if (draft.get('exact') or confidence.label(draft) == 'verified'
            or (verification and not (isinstance(verification, dict) and verification.get('status') == 'unchecked'))
            or any(_ONGOING.match(msg['content'].strip()) or conversation_cards.LIMITS.search(msg['content'])
                   for msg in messages[:-1] if msg['role'] == 'user')):
        return None
    weak = route in _WEAK or open_ended_chat._SOFT_ROUTES.fullmatch(route)
    old_forecast = route == 'chat/open-ended-consequence'
    if not (weak or old_forecast):
        return None
    text = messages[-1]['content']
    result = _continuation(messages) if not draft.get('sources') or route == 'chat/topic-pack' else None
    if result is None and not draft.get('sources'):
        proposed = _analyze(text)
        if proposed and (weak or proposed.act == 'forecast') and not _fits(draft, text, proposed):
            result = proposed
    if result:
        return dict(route=f'chat/conversation-grounded-{result.act}', response=result.body,
                    conversation_grounding=dict(act=result.act, subject=result.subject),
                    replaced_route=route)
    return None
