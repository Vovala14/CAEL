"""Goal decomposition for chat (0.4.6, non-neural). "Help me plan moving house", "break learning Spanish in 6 months
into steps", "how do I prepare for a marathon in 12 weeks?".

The goal and its time span are read from the message. The goal is matched to a schema of ordered phases; each phase
has a share of the time and concrete steps. Unknown goals get a general project schema filled with the goal's own
words. When a time span is given, every phase gets its dates (weeks or days); the plan ends with one first step that
can be done today. Nothing is guessed about the person: when a schema needs a fact (a current running base, a
moving date), the plan says what it assumed.
"""
import re

ASK = re.compile(
    r"(?i)\b(?:help me (?:plan|organi[sz]e|prepare(?: for)?|get ready for|break down)|"
    r"(?:make|give me|write|create|draft|build) (?:me )?(?:a |an )?(?:step[- ]by[- ]step )?(?:plan|roadmap|schedule|timeline|checklist)|"
    r"break (?:it|that|this|.{3,60}?) (?:down )?into (?:steps|stages|phases|parts|weeks)|"
    r"(?:can|could|would|will) you (?:help me )?plan\b|\bplan (?:out|my|a|an|what to do) (?!day\b|morning\b|evening\b|nap\b)|"
    r"how (?:do|should|can|would) i (?:prepare|plan|get ready|train) for|"
    r"what (?:are|would be) the steps (?:to|for)|steps (?:to|for) (?:get|becom|learn|start|prepar|mov|writ|launch|build|run)|"
    r"\b(?:a|me a) (?:plan|roadmap|schedule) (?:to|for) )")
TECH = re.compile(r'(?i)\b(?:sql|query plan|execution plan|python|function|code|api|database|kubernetes|terraform|'
                  r'data plan|phone plan|meal plan for (?:my )?(?:dog|cat)|floor ?plan|insurance plan|pension plan)\b')
SPAN = re.compile(r'(?i)\b(?:in|within|over|for|by|next|the next|(?:i|we)(?:\'ve|\s+have)?\s+(?:got\s+)?(?:only\s+|just\s+)?)\s*(?:the next\s+)?(\d+|a|an|one|two|three|four|five|six|seven|'
                  r'eight|nine|ten|eleven|twelve|fifteen|twenty|thirty)\s+(day|week|month|year)s?\b')
WORDS = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8,
         'nine': 9, 'ten': 10, 'eleven': 11, 'twelve': 12, 'fifteen': 15, 'twenty': 20, 'thirty': 30}
DAYS = {'day': 1, 'week': 7, 'month': 30, 'year': 365}
LENGTH = re.compile(r'(?i)\b(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty)[- ]'
                    r'(day|week|month)(?:s)?[- ](?:long\s+)?(?:plan|programme|program|course|schedule|study|revision|challenge|routine|trip|itinerary)\b')

# (name, trigger, [(phase, share of time, [steps])], assumption or None, first step today)
SCHEMAS = [
    ('language', r'\b(?:learn|study|speak|pick up)\b.{0,30}\b(spanish|french|german|italian|portuguese|japanese|chinese|'
                 r'mandarin|korean|arabic|russian|hebrew|dutch|hindi|turkish|polish|greek|swedish|a (?:new )?language)\b', [
        ('Foundations', 0.25, ['Learn pronunciation and the alphabet or script', 'The 300 most common words, with spaced-repetition cards',
                               'Present tense of the 20 most used verbs', '15-30 minutes every day, not one long session a week']),
        ('Everyday use', 0.35, ['Past and future tenses', 'Short dialogues: shopping, directions, introducing yourself',
                                'Listen daily to slow podcasts or easy videos', 'Write five sentences a day about your day']),
        ('Conversation', 0.25, ['Weekly conversation with a tutor or exchange partner', 'Grow the word list to about 1,500 words',
                                'Shadow native audio: repeat sentences right after the speaker']),
        ('Consolidation', 0.15, ['Read simple books or news', 'A practice test or a long conversation to find the gaps',
                                 'Plan how you will keep practising afterwards'])],
     None, 'set up a spaced-repetition deck and learn your first 20 words'),
    ('race', r'\b(marathon|half[- ]marathon|10 ?k|5 ?k|triathlon|ultra)\b', [
        ('Base building', 0.3, ['Easy runs 3-4 times a week at a pace where you can talk', 'One longer run a week, growing about 10% a week',
                                'Strength and mobility twice a week']),
        ('Build', 0.4, ['One workout a week at goal pace or faster', 'Long run grows toward its peak distance',
                        'Practise race-day food and drink on long runs', 'Every fourth week a lighter recovery week']),
        ('Peak', 0.15, ['Longest long run', 'A tune-up race or time trial', 'Settle shoes, kit and race plan']),
        ('Taper and race', 0.15, ['Cut volume by about 40-60% and keep a little speed', 'Sleep and eat well',
                                  'Race day: start slower than goal pace'])],
     'This assumes you can already run about 30 minutes without stopping; if not, start with run-walk intervals and check with a doctor if you have health concerns.',
     'do an easy 20-30 minute run (or run-walk) and note how it felt'),
    ('move', r'\b(mov(?:e|ing)|relocat\w*)\b.{0,40}\b(house|home|apartment|flat|city|country|place)\b|\bmoving (?:out|in)\b', [
        ('Decide and book', 0.25, ['Fix the moving date', 'Get two or three quotes from movers, or book a van and helpers',
                                   'Give notice on the current place if renting', 'Set a budget for the move']),
        ('Sort and pack', 0.4, ['Sell, donate or throw away what you will not take', 'Collect boxes, tape and markers',
                                'Pack rarely used rooms first; label each box with its room and contents',
                                'Keep an essentials box: documents, chargers, medicines, a change of clothes']),
        ('Admin', 0.2, ['Change your address: bank, employer, doctor, subscriptions', 'Set up or transfer electricity, water, internet',
                        'Arrange mail forwarding']),
        ('Moving day and after', 0.15, ['Photograph meter readings and the empty old place', 'Unpack the essentials box and the bed first',
                                        'Check everything arrived; deal with deposit and final bills'])],
     None, 'write down the moving date and three movers or van-rental options to call'),
    ('interview', r'\binterview', [
        ('Research', 0.25, ['Read the job description and list the skills it asks for', 'Learn what the company does and its recent news']),
        ('Stories', 0.35, ['Prepare a short story with a result for each key skill',
                           'Prepare answers to: tell me about yourself, why this job, a weakness']),
        ('Practise', 0.3, ['Answer out loud and timed, or with a friend', 'Prepare three questions to ask them']),
        ('The day', 0.1, ['Plan the route or call set-up, and clothes', 'Send a short thank-you note afterwards'])],
     None, 'list the five skills the job description asks for most'),
    ('exam', r'\b(exam|test|finals|certification|sat|gre|gmat|ielts|toefl|bar exam|driving test)\b', [
        ('Map the material', 0.15, ['Get the syllabus or the official checklist and list every topic', 'Do one past paper or practice set to find weak spots',
                                    'Rank topics by weight and by how weak you are']),
        ('Learn', 0.45, ['Work through the weak, heavy topics first', 'Short sessions with active recall: close the book and explain it',
                         'Keep a mistakes list and review it weekly']),
        ('Practise', 0.3, ['Timed practice tests in real conditions', 'Review every mistake and redo those questions',
                           'Fill the remaining gaps']),
        ('Final days', 0.1, ['Light review of the mistakes list and summaries', 'Sleep well; plan the route, documents and timing'])],
     None, 'collect the syllabus and do one short practice set to see where you stand'),
    ('job', r'\b(job|career|new role|get hired|job hunt|job search)\b', [
        ('Target', 0.2, ['Decide the role, level and kind of employer you want', 'Collect 10 job ads and list the skills they share']),
        ('Materials', 0.25, ['Update the CV for that role: results with numbers', 'Update your online profile',
                             'Prepare a short story for each key skill']),
        ('Apply and network', 0.4, ['Apply to a few well-matched jobs every week, each with a tailored CV',
                                    'Message people at the companies you like', 'Track every application in one list']),
        ('Interviews', 0.15, ['Practise common questions out loud', 'Research each company before its interview',
                              'Send a short thank-you note afterwards'])],
     None, 'write one sentence describing the exact role you want, then save three ads for it'),
    ('writing', r'\b(write|finish|draft)\b.{0,20}\b(book|novel|thesis|dissertation|paper|report)\b', [
        ('Shape', 0.15, ['Write the main idea in two sentences', 'Make an outline of chapters or sections', 'Set a daily word or page target']),
        ('First draft', 0.5, ['Write every day to the target, without editing', 'Mark gaps with [TODO] and keep going']),
        ('Revise', 0.25, ['Read it all through, then fix structure before sentences', 'Get feedback from one or two readers']),
        ('Finish', 0.1, ['Final proofreading', 'Formatting, references and submission or publishing'])],
     None, 'write the main idea in two sentences and a one-page outline'),
    ('trip', r'\b(trip|vacation|holiday|travel(?:ling)? to|visit(?:ing)?)\b', [
        ('Decide', 0.3, ['Dates, budget and who is coming', 'Pick the destination and a rough route', 'Check passports, visas and vaccinations']),
        ('Book', 0.3, ['Flights or trains', 'Places to stay', 'Travel insurance']),
        ('Plan days', 0.25, ['List must-see places and book tickets that sell out', 'Rough day-by-day plan with free time']),
        ('Pack and go', 0.15, ['Packing list; copies of documents', 'Tell your bank; download offline maps'])],
     None, 'fix the dates and the total budget'),
    ('event', r'\b(wedding|party|birthday|conference|event|celebration)\b|'
              r'\b(?:hold|holding|host|hosting|throw|throwing|run|running|put on|putting on)\s+(?:a|an|our|my|the)\s+[a-z]+(?:\s+[a-z]+)?\s+(?:on|this|next|in)\b|'
              r'\b(?:a|an)\s+(?:[a-z]+\s+)?(?:dinner|lunch|brunch|meal|barbecue|bbq|picnic|get-together)\s+for\s+(?:\d+|two|three|four|five|six|seven|eight|nine|ten|twelve)\b', [
        ('Frame', 0.25, ['Date, budget and number of guests', 'Choose and book the venue']),
        ('Book suppliers', 0.3, ['Food and drink', 'Music or entertainment, photos', 'Send invitations']),
        ('Details', 0.3, ['Track replies', 'Decorations, schedule for the day', 'Confirm every supplier a week before']),
        ('The day', 0.15, ['Set-up list and who does what', 'Enjoy it; thank people afterwards'])],
     None, 'fix the date, the budget and a guest count'),
    ('savings', r'\b(save|saving|pay off|budget)\b.{0,30}\b(money|debt|\$|£|€|\d)', [
        ('See the numbers', 0.2, ['Write down monthly income and every expense for one month', 'List debts with their interest rates']),
        ('Set the plan', 0.2, ['Choose a monthly saving amount and automate it on payday', 'Cut or renegotiate the three biggest optional costs']),
        ('Build up', 0.5, ['Start with a small emergency fund', 'Pay extra on the highest-interest debt first',
                           'Review progress every month']),
        ('Keep it going', 0.1, ['Raise the automatic amount when income rises', 'Set the next goal'])],
     None, 'list last month\'s income and spending in one sheet'),
    # getting ready for something the user has to do on a date (a talk, a pitch, a performance, a match): any such thing
    ('prepare', r'\b(?:get(?:ting)?\s+ready\s+for|prepar(?:e|ing)\s+for|prep(?:ping)?\s+for)\b', [
        ('Pin it down', 0.15, ['Write down what it is, how long it lasts and what a good result looks like', 'Find out who will be there and what they care about']),
        ('Make it', 0.4, ['Draft the content: the main point first, then two or three supports', 'Make what you need to show or hand over']),
        ('Practise', 0.3, ['Run through it out loud, timed, and cut what runs over', 'Do one run-through in front of someone and ask what was unclear']),
        ('Final checks', 0.15, ['Check the place, the kit and the timings the day before', 'Sleep well and arrive early'])],
     None, 'write down what it is, how long it lasts and what a good result looks like'),
]

GENERAL = [('Define done', 0.1, ['Write what finished looks like, in one sentence', 'Decide how you will measure progress']),
           ('Break it up', 0.15, ['List the parts of {goal}', 'Order them: what has to come first?', 'Find what you need: time, money, people, tools']),
           ('Do the work', 0.6, ['Work on the first part in short, regular sessions', 'Check progress against the plan every week',
                                 'Adjust the plan when something takes longer']),
           ('Finish and review', 0.15, ['Finish the last parts', 'Look back: what worked, what to change next time'])]


VERBS = {'learn', 'save', 'start', 'write', 'build', 'get', 'run', 'lose', 'find', 'move', 'finish', 'launch', 'become',
         'pay', 'buy', 'open', 'make', 'prepare', 'train', 'read', 'organize', 'organise', 'clean', 'renovate', 'grow',
         'study', 'pass', 'quit', 'change', 'improve', 'create', 'plan', 'host', 'travel', 'visit', 'apply', 'speak'}
NEXT = re.compile(r'(?i)\b(?:next|this coming) (week|month|year)\b|\btomorrow\b')


def _until(text):
    """Days from today to a date the user named: "on the 28th", "by Friday", "on Monday", "at the end of the month"."""
    import datetime
    today = datetime.date.today()
    m = re.search(r"(?i)\b(?:on|by|before|for)\s+(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)\b", text)
    if m:
        day = int(m[1])
        if 1 <= day <= 31:
            year, month = today.year, today.month
            if day <= today.day:
                month += 1
                if month > 12:
                    year, month = year + 1, 1
            try:
                return (datetime.date(year, month, day) - today).days
            except ValueError:
                return None
    names = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
    m = re.search(r"(?i)\b(?:on|by|this|next|from)\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", text)
    if m:
        gap = (names.index(m[1].casefold()) - today.weekday()) % 7 or 7
        return gap + (7 if re.search(r"(?i)\bnext\s+" + m[1], text) and gap < 7 else 0)
    if re.search(r"(?i)\b(?:end of (?:the|this) year|by new year|by christmas)\b", text):
        end = datetime.date(today.year, 12, 25 if re.search(r"(?i)christmas", text) else 31)
        return max((end - today).days, 1)
    months = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december']
    m = re.search(r"(?i)\b(?:by|before|until)\s+(?:the\s+(?:start|beginning)\s+of\s+|the\s+end\s+of\s+)?(" + '|'.join(months) + r")\b", text)
    if m:
        month = months.index(m[1].casefold()) + 1
        year = today.year + (1 if month <= today.month else 0)
        if re.search(r"(?i)\bend\s+of\s+" + m[1], text):
            day = (datetime.date(year + (month == 12), month % 12 + 1, 1) - datetime.timedelta(days=1))
        else:
            day = datetime.date(year, month, 1)
        return max((day - today).days, 1)
    if re.search(r"(?i)\bend of (?:the|this) month\b", text):
        nxt = (today.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)
        return (nxt - datetime.timedelta(days=1) - today).days or 1
    return None


def span_days(text):
    first = re.search(r"(?i)\b(?:my|our|the|your)\s+first\s+(day|week|month)\b", text)
    if first:
        if first[1].lower() == 'week' and re.search(r"(?i)\b(?:job|work|role|school|college|uni|placement|internship)\b", text):
            return 5, 'first working week'     # a working week: Monday to Friday
        return DAYS[first[1].lower()], f'first {first[1].lower()}'
    m = SPAN.search(text)
    if not m and not NEXT.search(text):
        until = _until(text)
        if until:
            return until, f'{until} day{"s" if until != 1 else ""}'
    m = SPAN.search(text) or LENGTH.search(text)     # "over 3 weeks" or "a 3-week plan"
    if not m:
        n = NEXT.search(text)
        if n:
            unit = (n.group(1) or 'day').lower()
            return DAYS[unit], f'1 {unit}'
        return None, None
    n = int(m.group(1)) if m.group(1).isdigit() else WORDS[m.group(1).lower()]
    return n * DAYS[m.group(2).lower()], f'{n} {m.group(2).lower()}{"s" if n != 1 else ""}'


def goal_text(text):
    t = re.sub(r'(?i)^.*?\b(?:help me (?:plan|organi[sz]e|prepare(?: for)?|get ready for)|'
               r'(?:can|could|would|will) you (?:help me )?plan|plan (?:for|out)|'
               r'how (?:do|should|can|would) i (?:prepare|plan|get ready|train) for|steps (?:to|for)|'
               r'(?:a |an )?(?:plan|roadmap|schedule|timeline) (?:to|for))\s*', '', text.strip())
    if re.fullmatch(r"(?i)\s*(?:it|this|that|them|one)\s*[?.!]*\s*", t):
        t = text.strip()                          # "..., can you plan it?": the goal is what came before the ask
    t = re.sub(r'(?i)\b(?:i want to|i\'d like to|i need to)\s+', '', t)
    t = re.sub(r'(?i)[,.;]?\s*(?:and\s+)?(?:please\s+)?plan\s+(?:it|this|that|them)\s+out\b.*$', '', t)     # "..., plan it out"
    t = re.sub(r"(?i)^(?:i|we)(?:'ve|\s+have)?\s+(?:got\s+)?(?:only\s+)?(?:(?:\d+|a|an|one|two|three|four|five|six|ten)\s+(?:days?|weeks?|months?)\s+)?to\s+", '', t)
    t = re.sub(r"(?i)^(?:i'?m|i am|we'?re|we are)\s+", '', t)
    t = re.sub(r"(?i)^(?:help\s+(?:you|me|us)\s+)?(?:work|figure)\s+out\s+what\s+to\s+", '', t)        # "work out what to plant": the planting
    t = re.sub(r"(?i)^(?:i|we)\s+(start|begin)\s+", r'\1 ', t)
    t = re.sub(r'(?i)[,.]?\s*(?:can you|could you|please|would you).*$', '', t)
    t = re.sub(r'(?i)[,.]?\s*(?:and )?(?:make|give|write|create|draft|build) (?:me|us) (?:a |an )?(?:plan|roadmap|schedule).*$', '', t)
    t = SPAN.sub('', t)
    t = NEXT.sub('', t)
    t = re.sub(r'(?i)\b(?:\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|twelve)[- ](?:day|week|month)s?[- ]', '', t)
    t = re.sub(r'(?i)\bmy\b', 'your', t)
    t = re.sub(r'(?i)\b(?:me|myself)\b', 'you', t)
    t = re.sub(r'\s+', ' ', t).strip(' ?.!,')
    t = re.sub(r'(?i)^to\s+', '', t)
    t = re.sub(r'(?i)[,.;]\s*(?:we|i|it|it\'s|my|our|the)\b.*$', '', t)      # "moving flat, we move on the 28th": the goal only
    t = re.sub(r'(?i)\s+(?:on|by|before)\s+(?:the\s+)?(?:\d{1,2}(?:st|nd|rd|th)|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b.*$', '', t)
    t = re.sub(r'(?i)\s+(?:over|in|within|for|during)(?:\s+the)?(?:\s+next)?\s*$', '', t)      # "over the next week" with the span gone
    t = re.sub(r"(?i)^what\s+(?:should|can|do)\s+(?:i|we)\s+", '', t)               # "what should I plant on ...": the doing itself
    return t[:80] or 'your goal'


def _step(point):
    """An advice point as one step: its first clause, as an instruction."""
    s = re.split(r"(?<=[a-z0-9)])(?:;|\.)\s+|,?\s+(?:rather than|so that|because)\s+", point.strip())[0].strip(' .,;:')
    return s[:1].upper() + s[1:]


def _base_verb(word):
    """The base form of a verb in -ing ("repainting" -> "paint", "getting" -> "get"), without a "re-" prefix."""
    w = word.casefold()
    if w.endswith('ing') and len(w) > 5:
        stem = w[:-3]
        if len(stem) > 2 and stem[-1] == stem[-2] and stem[-1] not in 'lsz':
            stem = stem[:-1]                      # getting -> get, running -> run
        elif re.search(r"[^aeiou][aeiou][^aeiouwxy]$", stem) and not re.search(r"(?:en|er|on|it)$", stem):
            stem += 'e'                           # making -> make, preparing -> prepare
        w = stem
    if w.startswith('re') and len(w) > 6 and w[2] not in 'aeiou':
        w = w[2:]                                 # repaint -> paint, redecorate -> decorate
    return w


# everyday phrasal verbs and the plain verb the offline cards are written with (a dictionary, read by sentence shape)
PHRASAL = [(r"\b(?:clear(?:ing)?|sort(?:ing)?|tid(?:y|ying))\s+(?:out|up)\b", 'declutter'),
           (r"\b(?:get(?:ting)?\s+rid\s+of\s+(?:stuff|things|clutter))\b", 'declutter'),
           (r"\b(?:look(?:ing)?\s+after|babysit(?:ting)?|mind(?:ing)?|watch(?:ing)?)\b(?=\s+(?:my|our|the|a)\s+\w+)", 'entertain'),
           (r"\b(?:brush(?:ing)?\s+up\s+on)\b", 'learn'), (r"\b(?:cut(?:ting)?\s+down\s+on)\b", 'reduce'),
           (r"\b(?:do(?:ing)?|fix(?:ing)?)\s+up\b", 'renovate'), (r"\b(?:tak(?:e|ing)\s+up)\b", 'start')]
KIN = r"\b(?:niece|nephew|grand(?:son|daughter|child|kids)|son|daughter|kids?|little\s+one|toddler|stepson|stepdaughter)\b"


def _card_queries(goal):
    """Plainer forms of a goal to look a card up by: the verb in its base form, without numbers and time phrases;
    a phrasal verb as the plain verb; a young relative as "a child"."""
    plain = goal
    for pat, verb in PHRASAL:
        plain = re.sub(rf"(?i){pat}", verb, plain)
    plain = re.sub(rf"(?i)\b(?:my|our|the|a)\s+(?:\w+\s+)?{KIN}", 'a child', plain)
    plain = re.sub(r"(?i)^\s*(?:i'?m|i\s+am|we'?re|we\s+are)\s+", '', plain)
    if plain != goal:
        return [q for q in dict.fromkeys(_card_queries_plain(plain) + _card_queries_plain(goal)) if q]
    return _card_queries_plain(goal)


def _card_queries_plain(goal):
    g = re.sub(r"(?i)\b(?:by|before|in|over|within|for)\s+(?:the\s+)?(?:end\s+of\s+)?(?:the\s+)?(?:next\s+)?(?:\d+\s+)?(?:days?|weeks?|months?|year|weekend)\b|"
               r"\b(?:on|this|next)\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|weekend)\b", '', goal)
    words = g.split()
    if words:
        words[0] = _base_verb(words[0])
    out = [' '.join(words)]
    out.append(re.sub(r"\s+", ' ', re.sub(r"\b\d[\d,]*\b", '', out[0])).strip())
    out.append(' '.join(w for w in out[-1].split() if w.casefold() not in ('a', 'an', 'the', 'my', 'our', 'some')))
    return [q for q in dict.fromkeys(out) if q and q != goal]


# words that say nothing about what the task is
PLAIN = set("""help plan make want need next week weeks days month months year years this that these those with your their
there here start basic best good time over about around after before every each some minutes hours today tomorrow weekend
morning evening night spring summer autumn winter really just only also into from what when where which should could would
will them they have having getting going doing done able much many more most less than then once twice daily weekly
monthly first last other another thing things stuff ready ahead able like love end""".split())


def _norm(w):
    w = w.casefold()
    if w.endswith('ing') and len(w) > 5:
        w = _base_verb(w)
    for end in ('ies', 'es', 's', 'ed', 'e'):
        if w.endswith(end) and len(w) - len(end) >= 4:
            w = w[:-len(end)] + ('y' if end == 'ies' else '')
            break
    return w


def _stem_match(a, b):
    return len(a) >= 4 and len(b) >= 4 and _norm(a) == _norm(b)


_IDF = {}


def _idf(word):
    """How rare a word is across the deck: a word most cards use ("prepare", "start") says little about the task."""
    from . import cards
    if not _IDF:
        deck = [c for c in cards.deck()]
        counts = {}
        for c in deck:
            for w in {_norm(x) for x in _card_words(c)}:
                counts[w] = counts.get(w, 0) + 1
        import math
        _IDF['_n'] = len(deck)
        _IDF.update({w: math.log((len(deck) + 1) / (n + 0.5)) for w, n in counts.items()})
    return _IDF.get(_norm(word), math.log(_IDF['_n'] + 1) if (math := __import__('math')) else 1.0)


def _content(text):
    plain = text
    for pat, verb in PHRASAL:
        plain = re.sub(rf"(?i){pat}", verb, plain)
    plain = re.sub(rf"(?i){KIN}", 'child', plain)
    words = [w for w in re.findall(r"[a-z]{4,}", plain.casefold()) if w not in PLAIN]
    return [_base_verb(w) if w.endswith('ing') else w for w in words]


_DECK_WORDS = {}


def _card_words(card):
    got = _DECK_WORDS.get(card.id)
    if got is None:
        text = ' '.join([card.id.replace('.', ' ').replace('-', ' '), ' '.join(card.yes), ' '.join(card.points), ' '.join(card.goal)])
        got = _DECK_WORDS[card.id] = set(re.findall(r"[a-z]{4,}", text.casefold()))
    return got


def card_fit(goal, card):
    """How well a card fits what the task is: (score, words matched). The task's action counts more than a shared noun,
    and a word in the card's own name counts more than one buried in its points: "sort out the garage" fits the
    decluttering card, not the car-repair one that also says "garage"."""
    words = _content(goal)
    if not words:
        return 0.0, []
    name = set(re.findall(r"[a-z]{4,}", card.id.replace('.', ' ').replace('-', ' ').casefold()))
    asked = set(re.findall(r"[a-z]{4,}", ' '.join(card.yes).casefold()))   # what people ask when this card fits
    body = _card_words(card)
    verb = words[0]
    hits, score = [], 0.0
    for w in dict.fromkeys(words):
        in_name = any(_stem_match(w, b) for b in name)
        in_asked = in_name or any(_stem_match(w, b) for b in asked)
        in_body = in_asked or any(_stem_match(w, b) for b in body)
        if in_body:
            hits.append(w)
            # the task's own action named by the card ("read" in "reading-habit") says most about the fit
            score += (3.0 if in_name else 1.5 if in_asked else 0.5) * _idf(w)   # a card about the word, not one that mentions it
    # a card covering more of the task (the action and what it is done to) beats one that only names the action
    total = len(dict.fromkeys(words))
    return score * (1 + len(hits)) / (1 + total), hits


GENERIC_VERBS = {'give', 'make', 'have', 'take', 'prepare', 'plan', 'start', 'sort', 'organise', 'organize', 'host', 'hold',
                 'throw', 'run', 'want', 'need', 'help', 'finish', 'complete', 'manage', 'handle', 'book', 'arrange', 'entertain'}


def best_card(goal, text=''):
    """The offline card that fits the task, or None: candidates from the card finder and from the whole deck, kept only
    when they match the task's action or two of its words, the best fit first."""
    from . import cards
    bare = re.sub(r"(?i)^(?:to|your|my|the)\s+|\b(?:this|next)\s+(?:spring|summer|autumn|fall|winter|year|month|week)\b", '', goal).strip()
    whole = re.split(r"(?<=[.!?])\s+|,\s+(?=(?:help|can|could|please|plan)\b)", text.strip())[0] if text else ''
    whole = re.sub(r"(?i)^\s*(?:help me plan|help me|can you|could you|please)\s+", '', whole)
    whole = re.sub(r"(?i)\b(?:work|figure)\s+out\s+what\s+to\s+", '', whole)   # deciding what to plant is not a workout
    found = []
    for q in [f"how do I {bare}", bare] + [f"how do I {x}" for x in _card_queries(bare) + (_card_queries(whole) if whole and whole != bare else [])]:
        try:
            c = cards.find([q])
        except Exception:
            c = None
        if c is not None and c not in found:
            found.append(c)
    task = bare + ' ' + whole
    plain = task
    for pat, verb in PHRASAL:
        plain = re.sub(rf"(?i){pat}", verb, plain)
    plain = re.sub(r"(?i)\bre(?=(?:paint|grout|seal|decorat|tile|plant|pot|wir|carpet|roof|upholster)\w*)", '', plain)
    task = f"{task} . {plain}" if plain != task else task      # "sort out" is decluttering, "repainting" is painting
    words = list(dict.fromkeys(_content(task)))
    verb = words[0] if words and words[0] not in GENERIC_VERBS else ''
    best, best_key = None, None
    for c in cards.deck():
        if c.tier == 2 or c.id.startswith('fallback.') or c.urgent or len(c.points) < 3 or not c.needs or c.needs[0] is None:
            continue
        # the card's own topic signal must be in the task: the card is about this thing, not one that mentions a word of it
        topic = c.needs[0].search(task)
        if not topic or any(a.search(task) for a in c.avoid):
            continue
        context = sum(1 for n in c.needs[1:] if n is None or n.search(task))
        full = context == len(c.needs) - 1
        score, hits = card_fit(task, c)
        if len(set(hits) | {topic[0].casefold()}) < 2 and c not in found:
            continue                              # one shared word ("trip" in a kayaking trip, an electrical trip) is a coincidence
        acts = bool(verb) and (verb in hits or any(_stem_match(verb, w) for w in re.findall(r"[a-z]{4,}", topic[0].casefold())))
        # the thing worked on named by the card's own topic ("fence") beats a card only about the action ("painting")
        thing = any(_stem_match(w, x) for w in words[1:] for x in re.findall(r"[a-z]{3,}", topic[0].casefold()))
        key = (full, context + (1 if acts else 0) + (1 if thing else 0), c in found, score, context)
        if best_key is None or key > best_key:
            best, best_key = c, key
    if best is not None and not best_key[0] and best_key[4] == 0 and best not in found:
        return None                               # only the topic word, nothing else the card needs: too weak to use
    return best


def _vocab(card):
    """The things a card is about, from its own topic signal: "fence|fence post|shed|decking|gate" -> those words."""
    raw = card.raw_needs[0] if card.raw_needs and card.raw_needs[0] else ''
    raw = re.sub(r"\\[bBwWsSdD]|\(\?[:!=i-]+|[()?*+|\\\[\]{}^$.]", ' ', raw)
    return {_norm(w) for w in re.findall(r"[a-z]{4,}", raw.casefold()) if w not in PLAIN}


def _points_for(card, task):
    """The card's points that apply to this task: a point about another thing the card covers ("decking", "a rotten
    post" when the task is painting a fence) is left out."""
    said = {_norm(w) for w in re.findall(r"[a-z]{3,}", task.casefold())}
    words = _content(task)
    verb = words[0] if words else ''
    vocab = _vocab(card)
    if not verb or verb in GENERIC_VERBS or any(_stem_match(verb, v) or _norm(verb) == v for v in vocab):
        if not (said & vocab):
            return list(card.points)              # a card about the action itself: all of it applies
        # "prepare a toast": the card also covers eulogies; points about those are not about this task
        things = vocab - said
        kept = [p for p in card.points if not ({_norm(w) for w in re.findall(r"[a-z]{3,}", p.casefold())} & things)]
        return kept if len(kept) >= 2 else list(card.points)
    things = vocab - said
    return [p for p in card.points if not ({_norm(w) for w in re.findall(r"[a-z]{3,}", p.casefold())} & things)]


def card_phases(goal, text=''):
    """Ordered phases for a goal with no schema, made from the offline card on the topic: the points that set things up
    first, the points to repeat, then a review. None when no specific card covers the goal."""
    try:
        card = best_card(goal, text)
    except Exception:
        return None
    if not card or getattr(card, 'tier', 2) == 2 or str(getattr(card, 'id', '')).startswith('fallback.') or len(card.points) < 3:
        return None
    steps = [_step(p) for p in _points_for(card, goal + ' ' + (text or ''))]
    if len(steps) < 2:
        return None
    setup = [s for s in steps if re.search(r"(?i)\b(?:prepar\w*|before you|start|get|book|register|buy|set up|choose|pick|find|basics|plan|check|"
                                           r"sort|list|write down|ask)\b", s)]
    setup = sorted(setup, key=lambda s: 0 if re.search(r"(?i)\bprepar|\bbefore you\b|^start\b", s) else 1)[:2] or \
        [s for s in steps if re.search(r"(?i)\bfirst\b", s)][:1] or steps[:1]
    rest = [s for s in steps if s not in setup]
    target = re.sub(r"(?i)^(?:to|your|my|the)\s+", '', goal).strip()
    phases = [('Get set up', 0.2, setup), ('Do it regularly', 0.6, rest or steps[1:]),
              ('Finish and check', 0.2, [f'Check where you are against the goal ({target}) and give the weakest part the last sessions'])]
    return phases, setup[0][:1].lower() + setup[0][1:]


def plan(text):
    """(schema name, plan text) or None when the message is not a planning request."""
    if not ASK.search(text) or TECH.search(text):
        return None
    low = text.lower()
    days, span = span_days(text)
    goal = goal_text(re.split(r"(?<=[.!?])\s+", text.strip())[0])
    name, phases, assume, first = 'general', GENERAL, None, 'write one sentence saying what "done" looks like for ' + goal
    # "a toast at my brother's wedding": the thing being made is the toast; the wedding is only where it happens
    head = re.split(r"(?i)\s+(?:at|during)\s+(?:my|your|our|the|a|an|his|her|their)\b", goal)[0]
    setting = head != goal and best_card(head, head) is not None
    for n, trig, ph, a, f in SCHEMAS:
        if setting and not re.search(trig, head.lower()):
            continue
        if n == 'job' and re.search(r"\b(?:start(?:ing)?|begin(?:ning)?)\s+(?:a|my|the|our)\s+new\s+(?:job|role)\b|\bfirst\s+(?:day|week|month)\b", low):
            continue                              # starting a job is not looking for one
        if re.search(trig, low):
            name, phases, assume, first = n, ph, a, f
            break
    if name == 'event' and re.search(r'\b(?:dinner|lunch|brunch|meal|barbecue|bbq|picnic)\s+for\b', low) and not re.search(r'\b(wedding|party|birthday|conference)\b', low):
        # a meal the user is cooking for guests: menu, shopping and cooking ahead, then the evening itself
        phases = [('Fix the basics', 0.2, ['Confirm the numbers and ask everyone about allergies and diets', 'Choose a menu that can mostly be made ahead']),
                  ('Shop', 0.3, ['Write the shopping list from the menu, with amounts for the number coming', 'Buy what keeps a few days early; fresh things the day before']),
                  ('Cook ahead', 0.3, ['Make the dessert and any sauce the day before', 'Lay the table and chill the drinks in the morning']),
                  ('On the night', 0.2, ['Start the main so it is ready when people sit down', 'Serve, then clear up together'])]
        first = 'confirm the numbers and ask about allergies'
    elif name == 'event' and not re.search(r'\b(wedding|party|birthday|conference|celebration)\b', low):
        # an event the user is putting on, of no named kind: the steps every hosted event shares
        phases = [('Fix the basics', 0.25, ['Pin down the date, the place and the hours', 'List what you need and who can help']),
                  ('Get ready', 0.35, ['Gather, borrow or buy what you need', 'Let people know it is happening (a message, a post or a sign)']),
                  ('The day before', 0.2, ['Lay everything out and check it', 'Agree who does what on the day']),
                  ('The day', 0.2, ['Set up early', 'Clear up and put things back'])]
        first = 'write down the date, the place and the hours'
    if name == 'general':
        known = card_phases(goal, text)
        if known:
            name, phases, first = 'card', known[0], known[1]
    unit = None
    if days:
        unit = 'day' if days <= 21 else 'week' if days <= 200 else 'month'
    verb = goal.split()[0].lower() in VERBS if goal.split() else False
    lines = [f'Here is a plan {"to" if verb else "for"} **{goal}**' + (f' over {span}' if span else '') + ':', '']
    bounds = []
    if days:
        # whole weeks (or days, months) per phase, in order, every phase at least one
        total = max(len(phases), round(days / DAYS[unit]))
        prev, acc = 0, 0.0
        for i, (_, share, _) in enumerate(phases):
            acc += share
            cut = min(max(round(acc * total), prev + 1), total - (len(phases) - 1 - i))
            bounds.append((prev, cut))
            prev = cut
        bounds[-1] = (bounds[-1][0], total)
    u = {'day': 'Day', 'week': 'Week', 'month': 'Month'}.get(unit)
    for i, (phase, share, steps) in enumerate(phases, 1):
        head = f'{i}. **{phase}**'
        if days:
            a, b = bounds[i - 1]
            if unit == 'day' and span and 'week' in span and days >= 14:
                # the user counted in weeks: say which week each phase falls in, with its days
                wa, wb = a // 7 + 1, (b - 1) // 7 + 1
                head += (f' (Week {wa}' if wa == wb else f' (Weeks {wa}-{wb}') + (f', day {a + 1})' if b - a == 1 else f', days {a + 1}-{b})')
            else:
                head += f' ({u} {a + 1})' if b - a == 1 else f' ({u}s {a + 1}-{b})'
        lines.append(head)
        lines += [f'   - {s.format(goal=goal)}' for s in steps]
    start = re.search(r"(?i)\b(?:on|from|starting)\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", text)
    if days and unit == 'day' and days <= 7 and start:
        # a week that starts on a named day: the days get their names, so fixed appointments can go on them
        names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        k0 = names.index(start[1].title())
        label = lambda k: names[(k0 + k - 1) % 7]
        lines = [re.sub(r"\(Days? (\d+)(?:-(\d+))?\)", lambda m: f"({label(int(m[1]))}" + (f" to {label(int(m[2]))})" if m[2] else ')'), ln)
                 for ln in lines]
    lines.append('')
    if assume:
        lines.append(assume)
    if not days:
        lines.append('If you tell me how much time you have, I can put dates on each phase.')
    lines.append(f'First step, today: {first}.')
    return name, '\n'.join(lines)


def reply(messages):
    text = (messages[-1].get('content') or '') if messages else ''
    got = plan(text)
    if got is None:
        return None
    name, body = got
    return {'response': body, 'route': f'chat/plan-{name}', 'confidence': 0.8}
