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
    r"(?:can|could|would|will) you (?:help me )?plan\b|\bplan (?:out|my|a|an) (?!day\b|morning\b|evening\b|nap\b)|"
    r"how (?:do|should|can|would) i (?:prepare|plan|get ready|train) for|"
    r"what (?:are|would be) the steps (?:to|for)|steps (?:to|for) (?:get|becom|learn|start|prepar|mov|writ|launch|build|run)|"
    r"\b(?:a|me a) (?:plan|roadmap|schedule) (?:to|for) )")
TECH = re.compile(r'(?i)\b(?:sql|query plan|execution plan|python|function|code|api|database|kubernetes|terraform|'
                  r'data plan|phone plan|meal plan for (?:my )?(?:dog|cat)|floor ?plan|insurance plan|pension plan)\b')
SPAN = re.compile(r'(?i)\b(?:in|within|over|for|by|next|the next)\s+(?:the next\s+)?(\d+|a|an|one|two|three|four|five|six|seven|'
                  r'eight|nine|ten|eleven|twelve|fifteen|twenty|thirty)\s+(day|week|month|year)s?\b')
WORDS = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8,
         'nine': 9, 'ten': 10, 'eleven': 11, 'twelve': 12, 'fifteen': 15, 'twenty': 20, 'thirty': 30}
DAYS = {'day': 1, 'week': 7, 'month': 30, 'year': 365}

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
    ('event', r'\b(wedding|party|birthday|conference|event|celebration)\b', [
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


def span_days(text):
    m = SPAN.search(text)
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
    t = re.sub(r'(?i)\b(?:i want to|i\'d like to|i need to)\s+', '', t)
    t = re.sub(r'(?i)[,.]?\s*(?:can you|could you|please|would you).*$', '', t)
    t = re.sub(r'(?i)[,.]?\s*(?:and )?(?:make|give|write|create|draft|build) (?:me|us) (?:a |an )?(?:plan|roadmap|schedule).*$', '', t)
    t = SPAN.sub('', t)
    t = NEXT.sub('', t)
    t = re.sub(r'(?i)\b(?:\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|twelve)[- ](?:day|week|month)s?[- ]', '', t)
    t = re.sub(r'(?i)\bmy\b', 'your', t)
    t = re.sub(r'(?i)\b(?:me|myself)\b', 'you', t)
    t = re.sub(r'\s+', ' ', t).strip(' ?.!,')
    return t[:80] or 'your goal'


def plan(text):
    """(schema name, plan text) or None when the message is not a planning request."""
    if not ASK.search(text) or TECH.search(text):
        return None
    low = text.lower()
    days, span = span_days(text)
    goal = goal_text(text)
    name, phases, assume, first = 'general', GENERAL, None, 'write one sentence saying what "done" looks like for ' + goal
    for n, trig, ph, a, f in SCHEMAS:
        if re.search(trig, low):
            name, phases, assume, first = n, ph, a, f
            break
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
            head += f' ({u} {a + 1})' if b - a == 1 else f' ({u}s {a + 1}-{b})'
        lines.append(head)
        lines += [f'   - {s.format(goal=goal)}' for s in steps]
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
