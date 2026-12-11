"""Everyday chat tasks, part 3 (0.4.6, 2026-11-30). Non-neural; each reader is silent unless the whole message fits.

Probe 5 (67 turns) found about 35 bad replies. The largest group ignored something said earlier in the conversation:
"I am vegetarian." then "What should I cook?"; "I have a job interview tomorrow." then "What should I wear?"; a $500
budget then "Suggest a laptop."; "What is the capital of Spain?" then "What language do they speak there?". Others
were follow-ups on the previous request ("Now one about the sun.", "Make it vegan.", "I already read that one.",
"That was not funny.") and plain gaps (calories, symptoms, tie a tie, tipping, 401(k), phrases in other languages,
famous plots, "in 100 days", "25 degrees Celsius in Fahrenheit", bios, product descriptions, quotes, gift ideas).
"""
import datetime as _dt
import re
import zlib

from . import chat_kb as KB
from . import chat_kb2 as KB2
from . import chat_kb3 as K
from . import chat_kb4 as K4
from . import chat_tasks as T

out = T.out


def _users(messages):
    return [m.get('content', '') for m in messages if m.get('role') == 'user']


def _earlier(messages):
    """Earlier user turns, newest first (not the current one)."""
    return list(reversed(_users(messages)[:-1]))


def _bullets(items):
    return '\n'.join('- ' + x for x in items)


def _steps(items):
    return '\n'.join(f'{i}. {x}' for i, x in enumerate(items, 1))


# ============================================================================================= conversions and dates

TEMP_Q = re.compile(r'(?i)^\s*(?:what(?:\'s| is)\s+|convert\s+|how much is\s+)?(?P<v>-?\d+(?:\.\d+)?)\s*(?:°\s*|degrees?\s+|deg\s+)?(?P<a>celsius|centigrade|fahrenheit|kelvin|c|f|k)\b'
                    r'\s*(?:in|to|into|as|=)\s*(?:degrees\s+)?(?P<b>celsius|centigrade|fahrenheit|kelvin|c|f|k)\b\s*[.?!]*\s*$')


def temperature(text, messages):
    m = TEMP_Q.match(text)
    if not m:
        return None
    unit = lambda u: {'c': 'C', 'celsius': 'C', 'centigrade': 'C', 'f': 'F', 'fahrenheit': 'F', 'k': 'K', 'kelvin': 'K'}[u.lower()]
    a, b, v = unit(m['a']), unit(m['b']), float(m['v'])
    if a == b:
        return None
    c = v if a == 'C' else (v - 32) * 5 / 9 if a == 'F' else v - 273.15
    r = c if b == 'C' else c * 9 / 5 + 32 if b == 'F' else c + 273.15
    fmt = lambda x: ('%.2f' % x).rstrip('0').rstrip('.')
    how = {('C', 'F'): f'{fmt(v)} × 9/5 + 32', ('F', 'C'): f'({fmt(v)} − 32) × 5/9', ('C', 'K'): f'{fmt(v)} + 273.15', ('K', 'C'): f'{fmt(v)} − 273.15'}.get(
        (a, b), f'via Celsius: {fmt(c)} °C')
    sign = lambda u: '°' + u if u != 'K' else ' K'
    return out(f'{fmt(v)}{sign(a)} = **{fmt(r)}{sign(b)}**\n\nWorking: {how} = {fmt(r)}.', 'chat/task-convert', 'Converted exactly (checked).')


DATE_Q = re.compile(r'(?i)^\s*(?:what|which)\s+(?:day|date)(?:\s+of\s+the\s+week)?\s+(?:will it be|is it|would it be|was it)\s+(?P<n>\d{1,4})\s+(?P<u>days?|weeks?)\s*(?P<d>from (?:now|today)|ago|later)?\s*[.?!]*\s*$'
                    r'|^\s*(?:what|which)\s+(?:day|date)(?:\s+of\s+the\s+week)?\s+(?:will it be|is it|would it be)\s+in\s+(?P<n2>\d{1,4})\s+(?P<u2>days?|weeks?)\s*[.?!]*\s*$'
                    r'|^\s*(?:what(?:\'s| is| was)\s+)?(?:the\s+)?(?:day|date)\s+(?P<n3>\d{1,4})\s+(?P<u3>days?|weeks?)\s+(?P<d3>from (?:now|today)|ago)\s*[.?!]*\s*$'
                    r'|^\s*(?:what\s+)?(?:day|date)\s+(?:is it|will it be)\s+(?P<n4>\d{1,4})\s+(?P<u4>days?|weeks?)\s+(?P<d4>from (?:now|today)|ago)\s*[.?!]*\s*$')


def date_shift(text, messages):
    m = DATE_Q.match(text)
    if not m:
        return None
    n = int(m['n'] or m['n2'] or m['n3'] or m['n4'])
    u = (m['u'] or m['u2'] or m['u3'] or m['u4']).lower()
    d = (m['d'] or m['d3'] or m['d4'] or '').lower()
    days = n * (7 if u.startswith('week') else 1)
    today = T._today()
    target = today - _dt.timedelta(days=days) if d == 'ago' else today + _dt.timedelta(days=days)
    when = 'ago' if d == 'ago' else 'from today'
    return out(f'{n} {u} {when} {"was" if d == "ago" else "is"} **{T._fmt_date(target)}** (today is {T._fmt_date(today)}).',
               'chat/task-date-shift', 'Date arithmetic from today\'s date (checked).')


# ============================================================================================= knowledge tables

CAL_Q = re.compile(r'(?i)^\s*how many (?:calories|kcal|cals?)\s+(?:are\s+)?(?:there\s+)?(?:in|does)\s+(?:an?\s+|one\s+|a medium\s+|a large\s+|a small\s+)?(?P<x>[a-z ]+?)(?:\s+(?:have|has|contain))?\s*\??\s*$'
                   r'|^\s*(?:calories|kcal) (?:in|of) (?:an?\s+)?(?P<y>[a-z ]+?)\s*\??\s*$')


def calories(text, messages):
    m = CAL_Q.match(text)
    if not m:
        return None
    x = (m['x'] or m['y']).strip().lower()
    x = {'bananas': 'banana', 'apples': 'apple', 'eggs': 'egg', 'oranges': 'orange', 'potatoes': 'potato', 'carrots': 'carrot', 'tomatoes': 'tomato',
         'a slice of pizza': 'slice of pizza', 'slice of bread': 'slice of bread', 'glass of milk': 'milk', 'can of coke': 'coke', 'pint of beer': 'beer',
         'avocados': 'avocado', 'pears': 'pear', 'cup of rice': 'rice', 'bowl of rice': 'rice', 'cup of oatmeal': 'oatmeal', 'bowl of porridge': 'porridge'}.get(x, x)
    entry = K.CALORIES.get(x)
    if not entry:
        return None
    serving, kcal = entry
    return out(f'About **{kcal} calories** (kcal) in {serving}. Exact numbers vary with size and variety; packaged food lists them on the label.', 'chat/task-calories')


SYM_Q = re.compile(r'(?i)\b(?:symptoms?|signs?)\s+of\s+(?:the\s+|a\s+|an\s+)?(?P<x>flu|influenza|cold|common cold|hay ?fever|pollen allergy|dehydration|food poisoning)\b'
                   r'|^\s*(?:how do i know if i have|do i have)\s+(?:the\s+|a\s+)?(?P<y>flu|cold|hay fever|food poisoning)\b')


def symptoms(text, messages):
    m = SYM_Q.search(text)
    if not m or len(text) > 160:
        return None
    x = (m['x'] or m['y']).lower()
    x = {'influenza': 'flu', 'common cold': 'cold', 'hayfever': 'hay fever', 'pollen allergy': 'hay fever'}.get(x, x)
    return out(K.SYMPTOMS[x], 'chat/task-health')


HOW_Q = re.compile(r"(?i)^\s*(?:ok(?:ay)?,?\s+|so\s+)?(?:how (?:do|can|should|could|would) (?:i|you|one|we)|how to|what(?:'s| is) the best way to|best way to|"
                   r"any (?:advice|tips) (?:on|for)|i (?:need|want) to|help me|what are (?:some )?(?:good )?ways to)\s+(?P<topic>.+?)\s*[.?!]*\s*$")


def howto3(text, messages):
    m = HOW_Q.match(text)
    if not m or len(text) > 150:
        return None
    topic = m['topic'].lower()
    if re.match(r'(?:choose|decide|pick|compare)\b', topic):
        return None   # "help me choose between law or medicine" is a decision, not a how-to topic
    for name, (pat, title, steps) in K.HOWTO3.items():
        if re.fullmatch(rf'(?:.{{0,20}}\b)?(?:{pat})(?:\b.{{0,25}})?', topic):
            return out(f'**{title}**\n\n{_steps(steps)}', 'chat/task-howto')
    for name, (pat, entries) in KB.TIPS.items():          # "what is the best way to learn Spanish?" uses the tips too
        if re.fullmatch(rf'(?:.{{0,20}}\b)?(?:{pat})(?:\b.{{0,25}})?', topic):
            body = '\n'.join(f'{i}. **{t}.** {more.split(". ")[0].rstrip(".")}.' for i, (t, more) in enumerate(entries[:6], 1))
            return out(f'Ways {T.TIP_LABEL.get(name, "to " + name)}:\n\n{body}\n\nWant more detail on any of these?', 'chat/task-tips')
    return None


FIN_Q = re.compile(r"(?i)^\s*(?:can you\s+)?(?:what(?:'s| is| are)|explain|how (?:does|do)|tell me about|define)\s+(?:an?\s+|the\s+)?(?P<x>401 ?\(?k\)?s?|index funds?|etfs?|roth iras?|credit cards?|credit scores?|"
                   r"mortgages?|interest rates?|stocks?|shares|bonds?)(?:\s+work)?\s*(?:simply|in simple terms)?\s*[.?!]*\s*$")


def finance(text, messages):
    m = FIN_Q.match(text)
    if not m:
        return None
    x = re.sub(r'[\s()]', '', m['x'].lower())
    key = {'401k': '401k', '401ks': '401k', 'indexfund': 'index fund', 'indexfunds': 'index fund', 'etf': 'etf', 'etfs': 'etf', 'rothira': 'roth ira',
           'rothiras': 'roth ira', 'creditcard': 'credit card', 'creditcards': 'credit card', 'creditscore': 'credit score', 'creditscores': 'credit score',
           'mortgage': 'mortgage', 'mortgages': 'mortgage', 'interestrate': 'interest rate', 'interestrates': 'interest rate', 'stock': 'stock', 'stocks': 'stock',
           'shares': 'stock', 'bond': 'bond', 'bonds': 'bond'}.get(x)
    if not key:
        return None
    if key == 'mortgage' and not re.search(r'(?i)\bhow\b', text):
        return None          # "What is a mortgage?" already has a good short answer; "how does a mortgage work?" gets this one
    return out(K.FINANCE[key], 'chat/task-finance')


TIP_Q = re.compile(r"(?i)\bhow much (?:should|do|would) (?:i|you|we|people) tip\b|\bhow much (?:to )?tip\b|\btipping (?:in|etiquette|culture|rules)\b|\bwhat(?:'s| is) (?:a )?(?:good|normal|standard|usual) tip\b|\bdo (?:you|i) (?:have to )?tip in\b")


def tipping(text, messages):
    if TIP_Q.search(text) and len(text) < 140:
        return out(K.TIPPING, 'chat/task-tipping')
    return None


LANGS = {'spanish': 'Spanish', 'french': 'French', 'german': 'German', 'italian': 'Italian', 'portuguese': 'Portuguese', 'japanese': 'Japanese',
         'dutch': 'Dutch', 'russian': 'Russian'}
PHRASE_Q = [re.compile(r'(?i)^\s*how (?:do|would|can) (?:you|i) say\s+["“\']?(?P<p>[^"”?]+?)["”\']?\s+in\s+(?P<l>[a-z]+)\s*[.?!]*\s*$'),
            re.compile(r'(?i)^\s*(?:please\s+)?translate\s+["“\']?(?P<p>[^"”]+?)["”\']?\s+(?:in)?to\s+(?P<l>[a-z]+)\s*[.?!]*\s*$'),
            re.compile(r'(?i)^\s*what(?:\'s| is)\s+["“\'](?P<p>[^"”]+?)["”\']\s+in\s+(?P<l>[a-z]+)\s*[.?!]*\s*$'),
            re.compile(r'(?i)^\s*(?P<p>[a-z ]{2,20}?)\s+in\s+(?P<l>spanish|french|german|italian|portuguese|japanese|dutch|russian)\s*\??\s*$')]


def phrases(text, messages):
    for pat in PHRASE_Q:
        m = pat.match(text)
        if not m:
            continue
        p = re.sub(r'[!.?,]+$', '', m['p'].strip().lower())
        p = {'thanks': 'thank you', 'hi': 'hello', 'bye': 'goodbye', 'good bye': 'goodbye', 'goodnight': 'good night', 'i love u': 'i love you',
             "i'm sorry": 'sorry', 'i am sorry': 'sorry', 'how are you doing': 'how are you'}.get(p, p)
        lang = m['l'].lower()
        if p in K.PHRASES and lang in LANGS:
            return out(f'"{m["p"].strip()}" in {LANGS[lang]} is **{K.PHRASES[p][lang]}**.', 'chat/task-phrase')
        return None
    return None


ONE_Q = re.compile(r'(?i)^\s*(?:can you\s+|please\s+)?(?:explain|describe|define|what is|what\'s|summari[sz]e)\s+(?:an?\s+|the\s+)?(?P<x>[a-z0-9 \-]+?)\s+in\s+(?:one|a single|1|a)\s+(?:short\s+)?(?:sentence|line)\s*[.?!]*\s*$')


def one_sentence(text, messages):
    m = ONE_Q.match(text)
    if not m:
        return None
    x = m['x'].lower().strip()
    if x in K.SIMPLE_MORE:
        body = K.SIMPLE_MORE[x]
    elif x in KB.SIMPLE:
        body = KB.SIMPLE[x]
    elif x in KB2.EXAMPLES:
        return None
    else:
        return None
    first = re.split(r'(?<=[.!?])\s+', body.replace('**', ''))[0]
    return out(first, 'chat/task-one-sentence')


PLOT_Q = re.compile(r'(?i)^\s*(?:can you\s+|please\s+)?(?:summari[sz]e|give me (?:a |the )?(?:summary|plot|synopsis) of|what(?:\'s| is) the (?:plot|story|summary) of|tell me the (?:plot|story) of|'
                    r'what happens in|what is .{0,3}(?P<pre>[a-z0-9 \'-]+?).{0,3} about)\s+(?:the (?:plot|story|book|play|novel) (?:of\s+)?)?["“]?(?P<x>[a-z0-9 \'-]*?)["”]?\s*[.?!]*\s*$')


def plots(text, messages):
    m = PLOT_Q.match(text)
    if not m:
        return None
    x = (m['x'] or m['pre'] or '').lower().strip()
    x = re.sub(r'^(?:the plot of|the story of)\s+', '', x)
    x = {'nineteen eighty-four': '1984', 'nineteen eighty four': '1984', 'the odyssey': 'the odyssey', 'odyssey': 'the odyssey', 'gatsby': 'the great gatsby',
         'great gatsby': 'the great gatsby', 'lord of the rings': 'the lord of the rings', 'hobbit': 'the hobbit', 'moby-dick': 'moby dick',
         "harry potter and the philosopher's stone": 'harry potter', "harry potter and the sorcerer's stone": 'harry potter', 'the first harry potter': 'harry potter'}.get(x, x)
    if x not in K.PLOTS:
        return None
    title, author, plot = K.PLOTS[x]
    return out(f'**{title}** ({author}): {plot}', 'chat/task-plot')


QUOTE_Q = re.compile(r'(?i)\b(?:motivational|inspiring|inspirational|uplifting|positive|encouraging)\s+(?:quotes?|sayings?|lines?)\b|\bquotes?\s+(?:to|that will|that)\s+(?:motivate|inspire|encourage)\b')


def quote(text, messages):
    if not QUOTE_Q.search(text) or len(text) > 120:
        return None
    seen = sum(1 for x in messages[:-1] if x.get('role') == 'assistant' and x.get('content', '').startswith('> "'))
    q, who = K.QUOTES[(zlib.crc32(text.encode()) + seen) % len(K.QUOTES)]
    return out(f'> "{q}"\n\n({who})', 'chat/task-quote')


GIFT_Q = re.compile(r'(?i)\b(?:gifts?|presents?|gift ideas?)\b.{0,30}?\b(?:for|to get)\s+(?:my\s+|a\s+|our\s+|the\s+)?(?P<r>mom|mum|mother|dad|father|friend|best friend|boyfriend|girlfriend|wife|husband|partner|teacher|kid|child|son|daughter|nephew|niece|coworker|colleague|boss|grandma|grandmother|granny|grandpa|grandfather|sister|brother)\b'
                    r'|\bwhat (?:should|can) i (?:get|buy|give)\s+(?:my\s+)?(?P<r2>mom|mum|mother|dad|father|friend|boyfriend|girlfriend|wife|husband|partner|teacher|sister|brother|grandma|son|daughter)\b')


def gifts(text, messages):
    m = GIFT_Q.search(text)
    if not m or len(text) > 160:
        return None
    r = (m['r'] or m['r2']).lower()
    key = K.GIFT_ALIAS.get(r, r)
    items = K.GIFTS.get(key)
    if not items:
        return None
    return out(f'Some gift ideas for your {r}:\n\n{_bullets(items)}\n\nTell me what they enjoy, the occasion and your budget, and I can narrow it down.', 'chat/task-gifts')


# ============================================================================================= writing from the user's details

BIO_Q = re.compile(r'(?i)\b(?:write|create|draft|make|help me write)\b.{0,30}\b(?:bio|biography|about me|profile summary|about section|summary for my linkedin)\b')


def bio(text, messages):
    if not BIO_Q.search(text) or len(text) > 400:
        return None
    joined = ' '.join(_users(messages)[-3:])
    m = re.search(r"(?i)\bi(?:'m| am)\s+(?:a|an)\s+(?P<role>[a-z ]{3,40}?)(?:\s+with\s+(?P<y>\d{1,2})\s+years?(?:\s+of)?\s+experience)?(?:\s+(?:in|at|specialising in|specializing in)\s+(?P<f>[a-z ,]{3,40}?))?(?:[.,]|$)", joined)
    if not m:
        return out('Happy to. Tell me three things and I will write it: your job or field, roughly how many years of experience you have, and one '
                   'thing you are proud of or want to be known for (and whether it should be in the first person, "I", or the third, "she/he").', 'chat/task-bio-ask')
    role = m['role'].strip()
    years = f' with {m["y"]} years of experience' if m['y'] else ''
    field = f' in {m["f"].strip()}' if m['f'] else ''
    a = 'an' if role[0] in 'aeiou' else 'a'
    linkedin = re.search(r'(?i)linkedin|cv|resume', text)
    first = (f'I am {a} {role}{years}{field}. I care about [what matters most to you in this work], and I am known for [a strength: for example calm under '
             f'pressure, clear communication or attention to detail]. Recently I [one concrete achievement]. I am always happy to connect with others in the field.')
    third = (f'[Your name] is {a} {role}{years}{field}. [She/He/They] [one sentence on what makes your work distinctive], and clients and colleagues value '
             f'[a strength]. When not working, [your name] enjoys [a hobby or detail that makes you human].')
    lead = 'Here is a LinkedIn summary (first person) you can adapt:' if linkedin else 'Here is a short bio you can adapt, in two styles:'
    body = f'> {first}' if linkedin else f'**First person (for LinkedIn or a CV):**\n\n> {first}\n\n**Third person (for a website):**\n\n> {third}'
    return out(f'{lead}\n\n{body}\n\nFill in the [brackets]; one real achievement with a number makes it much stronger.', 'chat/task-bio')


PRODUCT_Q = re.compile(r'(?i)\b(?:write|create|draft|give me)\b.{0,20}\bproduct description\b\s+(?:for|of)\s+(?:a |an |the |our |my )?(?P<p>[a-z0-9 \-]{3,50}?)\s*[.?!]*\s*$')


def product(text, messages):
    m = PRODUCT_Q.search(text)
    if not m:
        return None
    p = m['p'].strip()
    title = ' '.join(w.capitalize() for w in p.split())
    return out(f'**{title}**\n\nMeet the {p} you will actually want to use every day. [Main benefit in one line: for example "keeps drinks cold for 24 hours".] '
               f'Made from [material], it is [two qualities: durable, lightweight, easy to clean], so it fits [where and how people use it].\n\n'
               f'- **[Feature 1]:** [what it means for the buyer]\n- **[Feature 2]:** [what it means for the buyer]\n- **[Feature 3]:** [what it means for the buyer]\n\n'
               f'[Size, capacity or colours.] [A line about guarantee, sustainability or what is in the box.]\n\n'
               'Fill in the [brackets] with real details; specific numbers (hours, grams, litres) sell better than adjectives.', 'chat/task-product')


BLOG_Q = re.compile(r'(?i)\bnames?\b.{0,25}\b(?:for\s+)?(?:my\s+|a\s+|our\s+|the\s+)?(?:new\s+)?(?P<kind>blog|podcast|youtube channel|channel|newsletter|instagram(?: account| page)?|website)\b(?:\s+(?:about|on|for)\s+(?P<topic>[a-z ]{3,30}?))?\s*[.?!]*\s*$'
                    r'|\bname (?:my|our|a) (?P<kind2>blog|podcast|channel|newsletter)\b(?:\s+(?:about|on)\s+(?P<topic2>[a-z ]{3,30}?))?\s*[.?!]*\s*$')
BLOG_WORDS = {
    'cooking': ['Kitchen', 'Table', 'Spoon', 'Skillet', 'Pantry', 'Simmer'], 'food': ['Kitchen', 'Table', 'Fork', 'Plate', 'Pantry', 'Bite'],
    'baking': ['Crumb', 'Oven', 'Dough', 'Butter', 'Rise'], 'travel': ['Compass', 'Passport', 'Road', 'Horizon', 'Atlas', 'Wander'],
    'fitness': ['Rep', 'Stride', 'Pulse', 'Strong', 'Move'], 'tech': ['Byte', 'Circuit', 'Code', 'Pixel', 'Signal'],
    'books': ['Page', 'Shelf', 'Chapter', 'Ink', 'Bookmark'], 'parenting': ['Nest', 'Little Ones', 'Family', 'Bedtime', 'Lunchbox'],
    'money': ['Penny', 'Budget', 'Wallet', 'Coin', 'Ledger'], 'finance': ['Penny', 'Budget', 'Wallet', 'Coin', 'Ledger'],
    'photography': ['Lens', 'Frame', 'Shutter', 'Focus', 'Light'], 'gardening': ['Soil', 'Seed', 'Sprout', 'Bloom', 'Garden'],
    'music': ['Note', 'Chord', 'Vinyl', 'Beat', 'Track'], 'gaming': ['Level', 'Pixel', 'Respawn', 'Controller', 'Quest'],
}
BLOG_FORMS = ['The {A} Diaries', '{A} & {B}', 'Salt and {A}' , 'The Little {A}', 'Notes from the {A}', '{A} Stories', 'Everyday {A}', 'The {A} Edit']


def blog_names(text, messages):
    m = BLOG_Q.search(text)
    if not m or len(text) > 140:
        return None
    kind = (m['kind'] or m['kind2']).lower()
    topic = (m['topic'] or m['topic2'] or '').lower().strip()
    if not topic:
        t2 = re.search(r'(?i)\b(?:about|on)\s+([a-z]+)', text)
        topic = t2[1].lower() if t2 else ''
    topic = re.sub(r'^(?:my\s+|the\s+)', '', topic)
    key = next((k for k in BLOG_WORDS if topic.startswith(k) or k in topic.split()), None)
    if not key:
        return None
    words = BLOG_WORDS[key]
    forms = [f for f in BLOG_FORMS if not (f.startswith('Salt') and key not in ('cooking', 'food', 'baking'))]
    names, i = [], 0
    for f in forms:
        names.append(f.format(A=words[i % len(words)], B=words[(i + 1) % len(words)]))
        i += 1
    return out(f'Some name ideas for your {key} {kind}:\n\n{_bullets(names[:8])}\n\nBefore you choose, check that the name is free as a domain and on the social sites you want.', 'chat/task-names')


# ============================================================================================= context from earlier turns

WEAR_Q = re.compile(r'(?i)\bwhat (?:should|do|can|shall) i wear\b|\bwhat to wear\b|\bwhat(?:\'s| is) the dress code\b|\bhow should i dress\b')
EVENTS = [('job interview', r'\binterview\b'), ('wedding', r'\bwedding\b'), ('first date', r'\b(?:first )?date\b'), ('funeral', r'\bfuneral\b'),
          ('party', r'\bparty\b')]


def wear(text, messages):
    if not WEAR_Q.search(text) or len(text) > 160:
        return None
    for turn in [text] + _earlier(messages)[:4]:
        for key, pat in EVENTS:
            if re.search(rf'(?i){pat}', turn):
                return out(K.WEAR[key], 'chat/task-context-wear', 'Answered for the occasion mentioned in the conversation (chat_tasks3.py).')
    return None


PET_STATE = re.compile(r"(?i)\bmy (?P<pet>cat|dog|puppy|kitten|rabbit|hamster)\b.{0,25}?\b(?P<s>(?:is|has been|seems|looks)\s+(?:sick|ill|unwell|poorly|lethargic|not well)|"
                       r"(?:is not|isn'?t|won'?t|doesn'?t|is not|has stopped|stopped)\s+eating|off (?:its|his|her) food|not eating|throwing up|vomiting)")
DO_Q = re.compile(r"(?i)\bwhat (?:should|do|can|shall) (?:i|we) do\b|\bshould i (?:worry|be worried|take (?:him|her|it) to (?:the )?vet)\b|\bwhat now\b|\bany advice\b|\bhelp\b")


def pets(text, messages):
    if len(text) > 200:
        return None
    for turn in [text] + _earlier(messages)[:3]:
        m = PET_STATE.search(turn)
        if m and (DO_Q.search(text) or turn is text):
            pet = m['pet'].lower()
            kind = 'not eating' if re.search(r'(?i)eat|food', m['s']) else 'sick'
            pron = 'they' if pet in ('rabbit', 'hamster') else 'she' if pet in ('cat', 'kitten') else 'he'
            obj, poss = {'they': ('them', 'their'), 'she': ('her', 'her'), 'he': ('him', 'his')}[pron]
            cat_note = 'for cats and rabbits even a day matters, as not eating can quickly cause liver or gut problems' if pet in ('cat', 'kitten', 'rabbit') \
                else 'or sooner if anything else seems wrong'
            body = K.PETS[kind].format(pet=pet, pron=pron, obj=obj, poss=poss, cat_note=cat_note)
            return out(body, 'chat/task-context-pet', 'Answered for the pet and the problem mentioned in the conversation (chat_tasks3.py).')
    return None


DIET = re.compile(r"(?i)\bi(?:'m| am)\s+(?:a\s+)?(?:strict\s+)?(?P<d>vegetarian|vegan|gluten[- ]free|on (?:a )?keto(?: diet)?|keto|coeliac|celiac)\b|\bi (?:don'?t|do not) eat (?P<m>meat|animal products)\b")
MEAL_Q = re.compile(r'(?i)\bwhat (?:should|can|could|shall) (?:i|we) (?:cook|make|eat|have)\b(?:\s+for\s+(?P<meal>breakfast|lunch|dinner|tea|supper))?|\b(?:dinner|lunch|breakfast|meal|recipe) ideas?\b|\bwhat(?:\'s| is) (?:a )?good (?:breakfast|lunch|dinner)\b')


def diet(text, messages):
    q = MEAL_Q.search(text)
    if not q or len(text) > 200:
        return None
    for turn in [text] + _earlier(messages)[:5]:
        m = DIET.search(turn)
        if m:
            d = (m['d'] or ('vegetarian' if (m['m'] or '').lower() == 'meat' else 'vegan')).lower()
            d = 'vegan' if d == 'vegan' else 'gluten-free' if 'gluten' in d or d in ('coeliac', 'celiac') else 'keto' if 'keto' in d else 'vegetarian'
            meal = (q['meal'] or ('breakfast' if re.search(r'(?i)breakfast', text) else 'dinner')).lower()
            key = f'{d} breakfast' if meal == 'breakfast' and f'{d} breakfast' in K.DIETS else d
            return out(f'Some {d} {meal} ideas:\n\n{_bullets(K.DIETS[key])}\n\nWant a recipe for one of them?', 'chat/task-context-diet',
                       'Ideas for the diet mentioned in the conversation (chat_tasks3.py).')
    return None


BUDGET = re.compile(r'(?i)(?:budget (?:is|of)|spend|up to|under|around|max(?:imum)?|i have)\s*(?:about\s+|around\s+)?[$£€]\s?(?P<a>\d[\d,]*)|[$£€]\s?(?P<b>\d[\d,]*)\s*(?:budget|max|or less|tops)|(?P<c>\d[\d,]*)\s*(?:dollars|pounds|euros|bucks)\b')
ITEM_Q = re.compile(r'(?i)\b(?:suggest|recommend|which|what|good|best|buy|get|need)\b.{0,25}\b(?P<i>laptop|notebook|phone|smartphone|tv|television|headphones|earbuds)\b')


def budget(text, messages):
    q = ITEM_Q.search(text)
    if not q or len(text) > 200:
        return None
    for turn in [text] + _earlier(messages)[:4]:
        m = BUDGET.search(turn)
        if m:
            amount = int((m['a'] or m['b'] or m['c']).replace(',', ''))
            item = {'notebook': 'laptop', 'smartphone': 'phone', 'television': 'tv', 'earbuds': 'headphones'}.get(q['i'].lower(), q['i'].lower())
            band = next(t for lim, t in K.BUDGET_ITEMS[item] if amount <= lim)
            return out(f'With about ${amount:,} for a {item}: {band}\n\nTips: read two or three recent reviews of the exact model, buy from a shop with a good '
                       'return policy, and check last year\'s models on sale; they are often the best value.', 'chat/task-context-budget',
                       'Advice for the budget mentioned in the conversation (chat_tasks3.py).')
    return None


CLIMATE_Q = re.compile(r'(?i)\b(?:weather|climate|temperature|how (?:cold|hot|warm)|does it (?:snow|rain))\b.{0,40}\b(?P<s>winter|summer|december|january|february|july|august|june)\b'
                       r'|\b(?P<s2>winter|summer)\b.{0,30}\b(?:weather|cold|hot|warm|like)\b')
LIVE = re.compile(r"(?i)\bi (?:live|am living|'m living) in (?P<c>[a-z .]+?)(?:[.,!]|$)|\b(?:in|of|for) (?P<c2>london|paris|new york|tokyo|berlin|sydney|madrid|rome|moscow|toronto|chicago|los angeles|dublin|amsterdam)\b")


def climate(text, messages):
    q = CLIMATE_Q.search(text)
    if not q or len(text) > 160:
        return None
    season = (q['s'] or q['s2']).lower()
    season = 'winter' if season in ('winter', 'december', 'january', 'february') else 'summer'
    for turn in [text] + _earlier(messages)[:5]:
        m = LIVE.search(turn)
        if m:
            city = (m['c'] or m['c2']).lower().strip()
            if city in K.CLIMATE:
                note = ' (southern hemisphere: winter is June to August)' if city == 'sydney' else ''
                return out(f'In {city.title()}, {season} is usually {K.CLIMATE[city][season]}{note}. Those are long-term averages; check a forecast for specific days.',
                           'chat/task-context-climate', 'Typical climate for the city mentioned in the conversation (chat_tasks3.py).')
    return None


PARTY_AGE = re.compile(r'(?i)\b(?P<n>\d{1,2})[- ]?(?:year[- ]?old|yo)\b|\bturning (?P<n2>\d{1,2})\b')
PARTY = {(1, 5): ['Simple party games: musical statues, pass the parcel, bubbles', 'A short craft: decorating cupcakes or crowns', 'A soft-play centre or a garden picnic',
                  'Keep it to about 2 hours, with a nap-friendly time'],
         (6, 8): ['A theme the child loves (dinosaurs, superheroes, unicorns)', 'A treasure hunt with clues', 'A mini Olympics or obstacle course',
                  'A pizza-making or cupcake-decorating table', 'A party at a trampoline park or bowling alley'],
         (9, 12): ['A sleepover with a film and popcorn', 'Laser tag, bowling, trampoline or climbing', 'A cooking or pizza challenge in teams',
                   'A scavenger hunt around the neighbourhood', 'A gaming tournament or karaoke', 'Let them choose a theme and help plan it'],
         (13, 19): ['Escape room', 'A small get-together with food and games', 'A trip to a theme park or concert', 'Ask them; teenagers usually have firm opinions']}


def party(text, messages):
    users = _users(messages)
    joined = ' '.join(users[-3:])
    if not re.search(r'(?i)\b(?:birthday|party)\b', joined):
        return None
    m = PARTY_AGE.search(text) if len(users) > 1 else None
    if not m:
        return None
    n = int(m['n'] or m['n2'])
    ideas = next((v for (lo, hi), v in PARTY.items() if lo <= n <= hi), None)
    if not ideas:
        return None
    return out(f'For a {n}-year-old\'s birthday, ideas that usually go down well:\n\n{_bullets(ideas)}\n\n'
               'Plan around 2 to 3 hours, invite roughly as many children as their age plus one (a common rule of thumb), and have a simple timetable: '
               'arrival game, main activity, food and cake, one last game, goodie bags.', 'chat/task-context-party')


COUNTRY_Q = re.compile(r"(?i)\bwhat (?:language|languages)\b.{0,25}\b(?:speak|spoken|do they use|is used)\b|\bwhat currency\b|\bwhat (?:money|currency) do they use\b|\bwhich currency\b|\bwhat do they speak\b")
COUNTRY_IN = re.compile(r"(?i)\b(?:in|of|does|do|is)\s+(?:the\s+)?(?P<c>[a-z][a-z ]{1,25}?)(?:\s+(?:use|speak|have))?\s*\??\s*$")


def country(text, messages):
    if not COUNTRY_Q.search(text) or len(text) > 120:
        return None
    want = 'currency' if re.search(r'(?i)currency|money', text) else 'language'
    names = sorted(K.COUNTRIES, key=len, reverse=True)
    found = next((c for c in names if re.search(rf'(?i)\b{re.escape(c.strip())}\b', text)), None)
    if not found:
        for turn in _earlier(messages)[:3]:
            found = next((c for c in names if re.search(rf'(?i)\b{re.escape(c.strip())}\b', turn)), None)
            if found:
                break
    if not found:
        return None
    lang, money = K.COUNTRIES[found]
    name = found.strip().title() if len(found.strip()) > 3 else found.strip().upper()
    ans = f'In {name} the main language is {lang}.' if want == 'language' else f'{name} uses {money}.'
    return out(ans, 'chat/task-country')


# ============================================================================================= follow-ups on the previous request

RECIPE_Q = re.compile(r'(?i)^\s*(?:can you\s+)?(?:give me|share|i need|do you have|what(?:\'s| is))?\s*(?:a\s+|an\s+|the\s+)?(?:good\s+|easy\s+|simple\s+|quick\s+)?recipe\s+for\s+(?:a\s+|an\s+|some\s+)?(?:good\s+|easy\s+)?(?P<x>[a-z ]+?)\s*[.?!]*\s*$'
                      r'|^\s*how (?:do|can) (?:i|you) make\s+(?:a\s+|an\s+|some\s+)?(?P<y>tomato soup|lentil soup|chicken soup|chicken noodle soup|vegetable soup|soup|pancakes|an omelette|omelette|omelet|scrambled eggs|french toast|guacamole)\s*[.?!]*\s*$')


def _recipe_text(key, vegan=False):
    r = K.RECIPES[key]
    ing = [r['vegan'].get(i, i) for i in r['ing']] if vegan else r['ing']
    title = r['title'] + (' — vegan version' if vegan else '')
    return f'**{title}**\n\n**Ingredients**\n{_bullets(ing)}\n\n**Method**\n{_steps(r["steps"])}'


def recipe(text, messages):
    m = RECIPE_Q.match(text)
    if m:
        x = (m['x'] or m['y']).lower().strip()
        x = {'soup': K.SOUP_DEFAULT, 'chicken noodle soup': 'chicken soup', 'pancake': 'pancakes', 'vegan soup': 'vegetable soup', 'an omelette': 'omelette',
             'omelet': 'omelette', 'an omelet': 'omelette'}.get(x, x)
        if x in K.RECIPES:
            vegan = bool(re.search(r'(?i)\bvegan\b', text))
            return out(_recipe_text(x, vegan) + '\n\nWant it vegan, spicier, or for more people?', 'chat/task-recipe')
        return None
    v = re.match(r'(?i)^\s*(?:can you\s+|could you\s+|now\s+|ok,?\s+)?(?:make it|make that|change it to|how about|what about|do it|a)\s+(?P<v>vegan|vegetarian|dairy[- ]free|plant[- ]based)(?:\s+(?:version|instead|one))?(?:\s+please)?\s*[.?!]*\s*$', text)
    if v:
        prev = T._last_assistant(messages)
        key = next((k for k, r in K.RECIPES.items() if r['title'] in prev), None)
        if key:
            return out(_recipe_text(key, vegan=True) + '\n\n(Swapped the animal products for plant-based ones; the method stays the same.)', 'chat/task-recipe-vegan')
    return None


COFFEE_Q = re.compile(r'(?i)\b(?:french press|cafeti[eè]re|pour[- ]?over|moka pot|stovetop espresso|cold brew|espresso machine)\b')


def coffee(text, messages):
    m = COFFEE_Q.search(text)
    if not m or len(text) > 140:
        return None
    if not (re.search(r'(?i)\b(?:how|make|brew|use|what about|with)\b', text) and (re.search(r'(?i)coffee', text) or any(re.search(r'(?i)coffee', u) for u in _earlier(messages)[:2]))):
        return None
    key = m[0].lower().replace('cafetière', 'french press').replace('cafetiere', 'french press').replace('pourover', 'pour over').replace('pour-over', 'pour over')
    key = {'stovetop espresso': 'moka pot', 'espresso machine': 'espresso'}.get(key, key)
    if key not in K.COFFEE:
        return None
    title, steps = K.COFFEE[key]
    return out(f'**Coffee with a {title}**\n\n{_steps(steps)}', 'chat/task-coffee')


SWAP_Q = re.compile(r'(?i)^\s*(?:ok(?:ay)?,?\s+|great,?\s+|nice,?\s+|cool,?\s+|and\s+)?(?:now\s+|can you\s+(?:do|write|make)\s+|could you\s+(?:do|write|make)\s+|do\s+|write\s+|make\s+)?'
                    r'(?:one|another(?: one)?|a new one|the same(?: thing)?|same)\s+(?:but\s+)?(?:about|on|for|with)\s+(?:a\s+|an\s+|the\s+|my\s+)?(?P<t>[a-z \-]{2,30}?)\s*(?:please|now|instead|too)?\s*[.?!]*\s*$')
CREATIVE = re.compile(r'(?i)\b(?:haiku|limerick|poem|joke|story|slogan|toast|riddle|song)\b.*?\b(?:about|on|for|with)\s+(?:a\s+|an\s+|the\s+|my\s+)?(?P<t>[a-z \-]{2,40}?)\s*[.?!]*\s*$')


def topic_swap(text, messages):
    m = SWAP_Q.match(text)
    if not m:
        return None
    for prev in _earlier(messages)[:3]:
        c = CREATIVE.search(prev)
        if c:
            new = prev[:c.start('t')] + m['t'].strip() + prev[c.end('t'):]
            hist = messages[:-1] + [dict(role='user', content=new)]
            from . import chat_tasks, chat_tasks2, story_compose
            for skill in (chat_tasks, chat_tasks2, story_compose):
                r = skill.reply(new, hist)
                if r is not None:
                    return dict(r, rewritten=new)
            return None
    return None


JOKES_MORE = ["I'm reading a book about anti-gravity. It's impossible to put down.", 'Why did the scarecrow win an award? He was outstanding in his field.',
              "I used to hate facial hair, but then it grew on me.", "Why don't eggs tell jokes? They'd crack each other up.",
              'What do you call a fake noodle? An impasta.', "I would tell you a construction joke, but I'm still working on it."]


def joke_feedback(text, messages):
    prev = T._last_assistant(messages)
    if not prev or not re.search(r'\?\s', prev[:200]) and 'joke' not in prev.lower():
        return None
    neg = re.match(r"(?i)^\s*(?:that|it|this)?\s*(?:was(?:n'?t| not)|is(?:n'?t| not))\s+(?:very\s+|that\s+|even\s+)?funny|^\s*(?:not funny|lame|boring|meh|bad joke|terrible joke|that was bad|ugh)\b", text)
    pos = re.match(r"(?i)^\s*(?:ha(?:ha)+|lol|lmao|haha|hehe|good one|nice one|that'?s funny|funny)[!. ]*(?:another(?: one)?|more|again)?[!.?]*\s*$", text)
    if not (neg or pos):
        return None
    used = [j for j in JOKES_MORE if any(j in x.get('content', '') for x in messages)]
    fresh = [j for j in JOKES_MORE if j not in used] or JOKES_MORE
    lead = 'Fair enough, tough crowd! Let me try a better one:\n\n' if neg else 'Glad you liked it! Here\'s another:\n\n'
    return out(lead + fresh[zlib.crc32(text.encode()) % len(fresh)], 'chat/task-joke')


def seen_it(text, messages):
    if not re.match(r"(?i)^\s*(?:i(?:'ve| have)?\s+already\s+(?:read|seen|watched)|i(?:'ve| have) (?:read|seen|watched) (?:that|it|those)|already (?:read|seen|watched))\b", text):
        return None
    for prev in _earlier(messages)[:2]:
        if T.REC_Q.search(prev):
            hist = list(messages[:-1])
            r = T.recommend(prev, hist + [dict(role='user', content=prev)])
            if r:
                return dict(r, response='Then try one of these instead:\n\n' + r['response'].split('\n\n', 1)[1])
    return None


# ============================================================================================= fun facts, riddles, people

FACT_Q = re.compile(r"(?i)^\s*(?:tell me|give me|share|got|know|what(?:'s| is))\s+(?:me\s+)?(?:a|an|some|one|another|something)\s+(?:fun|cool|interesting|random|surprising|weird|amazing)?\s*(?:fact|facts|thing)?\s*(?:about|on)\s+(?:the\s+)?(?P<t>[a-z ]{2,30}?)\s*[.?!]*\s*$"
                    r"|^\s*(?:fun|interesting|cool) facts? (?:about|on) (?:the\s+)?(?P<t2>[a-z ]{2,30}?)\s*[.?!]*\s*$")


def fun_fact(text, messages):
    m = FACT_Q.match(text)
    if not m:
        return None
    t = (m['t'] or m['t2']).strip().lower()
    for key, (pat, facts) in K4.FUN_FACTS.items():
        if re.fullmatch(rf'(?:{pat})', t):
            seen = [f for f in facts if any(f in x.get('content', '') for x in messages[:-1])]
            fresh = [f for f in facts if f not in seen] or facts
            return out(f'Here is one about {key}: {fresh[zlib.crc32(text.encode()) % len(fresh)]}', 'chat/task-fun-fact')
    return None


RIDDLE_Q = re.compile(r"(?i)^\s*(?:can you\s+)?(?:give|tell|ask)\s+(?:me\s+)?(?:a|an|another|one more)\s+(?:good\s+|hard\s+|easy\s+|fun\s+)?riddles?\b(?:\s+(?:with|and)\s+(?:the\s+)?answers?)?\s*[.?!]*\s*$|^\s*(?:another|one more) riddle\s*[.?!]*\s*$")


def riddle(text, messages):
    if not RIDDLE_Q.match(text) or not re.search(r'(?i)answer|another|one more|hard|easy|good|fun', text):
        return None      # a plain "Tell me a riddle." keeps the small-talk riddle route
    seen = [r for r in K4.RIDDLES if any(r[0] in x.get('content', '') for x in messages[:-1])]
    fresh = [r for r in K4.RIDDLES if r not in seen] or K4.RIDDLES
    q, a = fresh[zlib.crc32(text.encode()) % len(fresh)]
    return out(f'Here is one: {q}\n\nThink about it... the answer is **{a[0].lower() + a[1:]}**', 'chat/task-riddle')


WHO_Q = re.compile(r"(?i)^\s*(?:who (?:is|was)|tell me (?:a bit )?about|who's|what do you know about)\s+(?P<p>[a-z .']{3,40}?)\s*[.?!]*\s*$")


def person(text, messages):
    m = WHO_Q.match(text)
    if not m:
        return None
    p = m['p'].lower().strip().rstrip('.')
    key = K4.PEOPLE_ALIAS.get(p, p)
    if key in K4.PEOPLE_BIOS:
        return out(K4.PEOPLE_BIOS[key], 'chat/task-person')
    return None


WEATHER_Q = re.compile(r"(?i)^\s*(?:is it (?:going to|gonna) (?:rain|snow|be (?:sunny|cold|hot|warm))|will it (?:rain|snow|be (?:sunny|cold|hot|warm))|what(?:'s| is| will be) the weather(?: (?:like|going to be like))?|(?:what's|what is) the forecast|do i need an umbrella)\s*(?:today|tomorrow|tonight|this weekend|on \w+)?\s*[.?!]*\s*$")


def weather_where(text, messages):
    """A weather question with no place, and no place earlier in the chat: ask for the place instead of guessing."""
    if not WEATHER_Q.match(text):
        return None
    if any(LIVE.search(u) for u in _users(messages)) or re.search(r"(?i)\bin [A-Z]", text):
        return None
    return out('Which city or town should I check? Tell me where you are (for example "weather in Leeds tomorrow") and I can look up the forecast.',
               'chat/task-weather-where')


# ============================================================================================= decisions between two options

DECIDE_Q = re.compile(r"(?i)^\s*(?:can you\s+)?(?:help me|i need help to|i can'?t|i cannot|i'?m trying to|how do i)\s+(?:choose|decide|pick)\s+(?:between\s+)?(?P<a>[a-z0-9$ ,'\-]{2,60}?)\s+(?:or|and|vs\.?|versus)\s+(?P<b>[a-z0-9$ ,'\-]{2,60}?)\s*[.?!]*\s*$")


def decide(text, messages):
    m = DECIDE_Q.match(text)
    if not m:
        return None
    a, b = m['a'].strip(' ,'), m['b'].strip(' ,')
    a = re.sub(r'(?i)^(?:a |an |the )', '', a)
    purpose = ''
    pm = re.search(r'(?i)\s+(for (?:a |my |the |our )?[a-z]+(?: [a-z]+)?)$', b)
    if pm and not re.search(r'(?i)\bfor\b', a):
        purpose, b = ' ' + pm[1], b[:pm.start()]
    if re.match(r'(?i)(?:the )?one ', b):          # "a job offer with more money and one with better hours"
        head = re.split(r'(?i)\s+(?:with|that|which|in|at|for|from)\s+', a)[0]
        b = re.sub(r'(?i)^(?:the )?one ', head + ' ', b)
    b = re.sub(r'(?i)^(?:a |an |the )', '', b)
    lead = re.match(r'(?i)(studying|doing|taking|buying|moving to|living in|learning|working (?:at|for|in)) ', a)
    if lead and not re.match(r'(?i)(studying|doing|taking|buying|moving to|living in|learning|working)', b):
        b = lead[1] + ' ' + b
    return out(f'Choosing between **{a}** and **{b}**{purpose} is easier with a few concrete questions:\n\n'
               f'1. **Imagine each one:** picture yourself having chosen it, a week in and a year in. Which picture feels better?\n'
               f'2. **The real costs:** time, money, effort and stress, now and later, and what each one makes you give up.\n'
               f'3. **Your strengths and interests:** which one uses what you are good at and curious about?\n'
               f'4. **Ask people who have been there:** one or two who chose {a} and one or two who chose {b}.\n'
               f'5. **Reversibility:** which choice is easier to change your mind about later? If one is hard to undo, test it first.\n'
               f'6. **The coin test:** assign each option a side and flip a coin. Your gut reaction to the result often tells you what you want.\n\n'
               f'If you tell me what matters most to you (money, security, meaning, time, location), I can help you weigh {a} against {b} more specifically.',
               'chat/task-decide')


# ============================================================================================= dispatcher

READERS = (decide, temperature, date_shift, recipe, fun_fact, riddle, person, weather_where, coffee, topic_swap, joke_feedback, seen_it, wear, pets, diet, budget, climate, party, country,
           calories, symptoms, howto3, finance, tipping, phrases, one_sentence, plots, quote, gifts, bio, product, blog_names)


def reply(text, messages):
    if not isinstance(text, str) or not text.strip() or len(text) > 2000:
        return None
    for reader in READERS:
        try:
            answer = reader(text, messages)
        except (RecursionError, ValueError, TypeError, IndexError, KeyError, AttributeError, re.error, ArithmeticError, StopIteration):
            answer = None
        if answer is not None:
            return answer
    return None
