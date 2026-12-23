"""The facts of a plan, each in its own role, and a check that the finished plan keeps every one of them (Pass 15).

The task record keeps a plan request as the goal sentence followed by the facts given in later turns ("help me plan
revision for my maths exam in 3 weeks. I'm weakest at algebra. I can do 30 minutes a day."). `read` sorts that text into
roles: people, diets, dislikes, the time window, session length, focus, needs, what the user has to do without, limits,
fixed appointments, space and age. `fit` takes any plan text (from a layout, a schema or the offline cards) and makes
it keep those facts: lines naming something excluded go, a diet gets an option on the food line, an appointment goes on
its day, and the plan ends with one line listing what it was checked against. Nothing here knows a topic; every rule
reads the shape of a fact.
"""
import re

NUM = r"(?:\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty)"
WORDS = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9,
         'ten': 10, 'eleven': 11, 'twelve': 12, 'fifteen': 15, 'twenty': 20, 'thirty': 30}
DAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
DIETS = {'vegan': 'vegan', 'vegetarian': 'vegetarian', 'veggie': 'vegetarian', 'gluten-free': 'gluten-free', 'gluten free': 'gluten-free',
         'coeliac': 'gluten-free', 'celiac': 'gluten-free', 'halal': 'halal', 'kosher': 'kosher', 'dairy-free': 'dairy-free',
         'lactose intolerant': 'dairy-free', 'nut allergy': 'nut-free', 'allergic to nuts': 'nut-free', 'pescatarian': 'pescatarian'}
DIET_NOTE = {'vegan': 'no meat, fish, dairy or eggs', 'vegetarian': 'no meat or fish', 'gluten-free': 'no wheat, barley or rye',
             'halal': 'halal meat or a vegetarian dish', 'kosher': 'kosher or vegetarian', 'dairy-free': 'no milk, butter or cheese',
             'nut-free': 'no nuts, and check labels', 'pescatarian': 'fish but no meat'}
# what doing without a common resource usually means for a plan
WITHOUT = {'car': 'book a van, a delivery or a lift for anything heavy or far',
           'garden': 'use pots, window boxes or a shared space', 'oven': 'use the hob, a slow cooker or a microwave',
           'printer': 'use a library, a print shop or send it digitally', 'laptop': 'use a phone, tablet or library computer',
           'internet': 'download what you need beforehand', 'money': 'start with the free options'}
FOOD_LINE = re.compile(r"(?i)\b(?:food|menu|meal|meals|snack|snacks|lunch|dinner|breakfast|cake|starter|main|dessert|eat|picnic|buffet|bbq|barbecue)\b")
ITEM = re.compile(r"^\s*(?:[-*]|\d+\.|\*\*)")


def _n(word):
    word = word.casefold()
    return int(word) if word.isdigit() else WORDS.get(word)


def read(text):
    """The roles in a plan request and its facts."""
    t = re.sub(r"\s+", ' ', text.replace('’', "'"))
    f = dict(people=None, who='', diets=[], dislikes=[], minutes=None, per_week=None, slots=[], focus=[], needs=[], lacks=[],
             limits=[], appointments=[], size='', age='', date='', length='')
    m = re.search(rf"(?i)\b({NUM})\s+(kids|children|guests|people|adults|friends|of us|families|players|students)\b", t)
    if m:
        f['people'], f['who'] = _n(m[1]), m[2].casefold().replace('of us', 'people')
    elif re.search(r"(?i)\b(?:just\s+)?me and my (?:partner|wife|husband|girlfriend|boyfriend|friend|mum|mom|dad|son|daughter|sister|brother)\b|\bwe both\b", t):
        f['people'], f['who'] = 2, 'people'
    for m in re.finditer(rf"(?i)\b(?:({NUM})\s+(?:of\s+(?:the|them|us)\s+)?(?:\w+\s+)?(?:is|are|guests?\s+(?:is|are))\s+|(?:i'?m|i am|we'?re|we are|he'?s|she'?s|they'?re)\s+)"
                         rf"({'|'.join(map(re.escape, DIETS))})\b", t):
        f['diets'].append((_n(m[1]) if m[1] else None, DIETS[m[2].casefold()]))
    for m in re.finditer(r"(?i)\b(?:allergic to|(?:have|has|got)\s+an?)\s+(nuts?|peanuts?|nut allergy|gluten|dairy|eggs?)\b", t):
        label = {'nut': 'nut-free', 'peanut': 'nut-free', 'gluten': 'gluten-free', 'dairy': 'dairy-free', 'egg': 'egg-free'}.get(
            re.sub(r"s$| allergy$", '', m[1].casefold()), 'nut-free')
        f['diets'].append((None, label))
    for m in re.finditer(r"(?i)\b(?:(?:i|we|he|she|they)\s+(?:don'?t|doesn'?t|do not|does not)\s+(?:like|eat|want|enjoy)|(?:i|we|he|she|they)\s+(?:hate|hates|can'?t stand)|"
                         r"skip(?:ping)?|leave out|not\s+(?:into|keen on)|no)\s+(?:the\s+|any\s+)?([a-z][a-z-]+(?:\s+(?:and|or)\s+[a-z][a-z-]+)?)", t):
        if re.search(r"(?i)\b(?:have|has|got|own|there'?s|with)\s+no\s*$", t[max(0, m.start() - 10):m.start() + 3]):
            continue
        for item in re.split(r"\s+(?:and|or)\s+", m[1].casefold()):
            if item not in ('one', 'more', 'need', 'longer', 'way', 'time', 'idea', 'problem', 'car', 'weekend', 'weekends') and item not in f['dislikes']:
                f['dislikes'].append(item)
    m = re.search(rf"(?i)\b({NUM}|\d+(?:\.\d+)?)\s*(minutes?|mins?|hours?|hrs?)\s+(?:a|per|each|every)\s+(?:day|session|evening|night|morning)\b|"
                  rf"\b(?:about|around|roughly)?\s*(an?|one|\d+(?:\.\d+)?)\s+(hour|hours|minutes)\b(?=[^.]*\b(?:free|spare|a day|each|evenings?|per))", t)
    if not m:
        for sent in re.split(r"(?<=[.!?])\s+", t):
            if re.search(r"(?i)\b(?:free|spare|available|can (?:only |just )?(?:do|spend|give|practi[sc]e|study|train|work|manage)|a day|each day|per day|"
                         r"(?:only|just)\s+(?:have|got)|each (?:evening|morning|night|weekday))\b", sent):
                m = re.search(r"(?i)\b(?:about|around|roughly|only|just)?\s*()()(an?|one|\d+(?:\.\d+)?)\s+(hour|hours|minutes|mins)\b", sent)
                if m:
                    break
        t_m = t if not m else None
    if m and not re.search(r"(?i)\b(?:drive|travel|walk|commute|trip)\b(?:\s+(?:is|takes|of|time))?\s*(?:about|around|roughly)?\s*$", t[:m.start()] if m.string is t else m.string[:m.start()]):
        n, unit = (m[1], m[2]) if m[1] else (m[3], m[4])
        n = float(n) if re.match(r"\d", n) else _n(n)
        f['minutes'] = int(round(n * 60)) if unit.casefold().startswith('h') else int(n)
    m = re.search(rf"(?i)\b({NUM})\s+(?:times|days|evenings|mornings|nights|sessions)\s+(?:a|per|each)\s+week\b", t)
    if m:
        f['per_week'] = _n(m[1])
    for slot in re.findall(r"(?i)\b(evenings?|mornings?|weekends?|lunch(?:time)?s?|nights?)\b(?=[^.]{0,20}\b(?:free|only|off)\b)|\bonly\s+(?:have\s+)?(evenings?|mornings?|weekends?)\b", t):
        word = next(x for x in slot if x)
        if word.casefold() not in f['slots']:
            f['slots'].append(word.casefold())
    for m in re.finditer(r"(?i)\b(?:weakest|worst|weak|struggle(?:s|d)?(?:\s+most)?|struggling|worried|nervous|stuck)\s+(?:at|with|on|about)\s+([a-z][a-z' -]{2,40}?)(?=[,.;!?]|$|\s+and\b)|"
                         r"\b(?:want|wants|would like|'d like|hope|hoping)\s+to\s+(?:see|visit|do|try|focus on|work on|include)\s+([a-z][a-z' ,-]{2,60}?)(?=[.;!?]|$)|"
                         r"\b([a-z][a-z' -]{2,40}?)\s+(?:is|are)\s+(?:my|our|his|her|their)\s+(?:weak\s+spot|weakness|weakest\s+\w+|worst\s+\w+|biggest\s+worry)", t):
        what = re.sub(r"(?i)^(?:and|but|so|the|my|our|definitely|really)\s+", '', (m[1] or m[2] or m[3] or '').strip(' ,'))
        if what not in f['focus']:
            f['focus'].append(what)
    for m in re.finditer(r"(?i)\b(?:need|needs|will need|'ll need|have to get|must get)\s+(?:a|an|some|to (?:hire|book|get) a)\s+([a-z][a-z-]+(?:\s+[a-z]+)?)\b", t):
        f['needs'].append(m[1].casefold())
    for m in re.finditer(r"(?i)\b(?:have|has|got|own)\s+no\s+([a-z]+(?:\s+(?:or|and|nor)\s+(?:a\s+|an\s+|any\s+)?[a-z]+)*)|"
                         r"\b(?:don'?t|doesn'?t|do not)\s+(?:have|own)\s+(?:a|an|any)\s+([a-z]+(?:\s+(?:or|and|nor)\s+(?:a\s+|an\s+|any\s+)?[a-z]+)*)|\bwithout\s+(?:a|an)\s+([a-z]+)", t):
        for item in re.split(r"\s+(?:or|and|nor)\s+(?:a\s+|an\s+|any\s+)?", next(x for x in m.groups() if x).casefold()):
            if item not in f['lacks']:
                f['lacks'].append(item)
    for m in re.finditer(rf"(?i)\b(?:at most|no more than|max(?:imum)?(?: of)?|up to|under)\s+({NUM}|\d+(?:\.\d+)?)\s+(hours?|minutes?|miles?|km|kilometres?)\s+(?:a|per|each)\s+(day|week)\b|"
                         rf"\b({NUM}|\d+)\s+(hours?|miles?|km)\s+(?:a|per)\s+(day)\s+(?:at most|max)\b", t):
        g = m.groups()
        n, unit, per = (g[0], g[1], g[2]) if g[0] else (g[3], g[4], g[5])
        verb = re.search(r"(?i)\b(drive|driving|walk|walking|cycle|cycling|travel|study|work)\w*\b(?=[^.]*$)", t[:m.start()])
        f['limits'].append(f"at most {n} {unit} {('of ' + _gerund(verb[1])) + ' ' if verb else ''}a {per}")
    for m in re.finditer(rf"(?i)\b(?:an?|the|my)\s+([a-z]+(?:\s+[a-z]+)?\s+(?:appointment|meeting|interview|class|lesson|call|exam|match|game))\s+(?:on\s+)?({DAY}|tomorrow)"
                         rf"(?:\s+at\s+(\d{{1,2}}(?::\d\d)?\s*(?:am|pm)?))?", t):
        f['appointments'].append((m[1].casefold(), m[2].title(), _clock(m[3]) if m[3] else ''))
    m = re.search(r"(?i)\b(?:about|around|roughly)?\s*(\d+(?:\.\d+)?)\s*(?:square\s+met(?:re|er)s?|sq\.?\s*m|m2|m²|square\s+feet|sq\s*ft)", t)
    if m:
        f['size'] = m[0].strip()
    if re.search(r"(?i)\b(?:small|tiny|little)\s+(?:balcony|flat|garden|kitchen|room|space|yard)\b", t) and not f['size']:
        f['size'] = re.search(r"(?i)\b(?:small|tiny|little)\s+(?:balcony|flat|garden|kitchen|room|space|yard)\b", t)[0].casefold()
    # how long the thing being made should be: "it should be about 5 minutes", "a 10-minute talk", "2,000 words max"
    m = re.search(r"(?i)\b(?:it|the\s+\w+|this)\s+(?:should|needs?\s+to|has\s+to|must|can)\s+(?:only\s+)?(?:be|last|run)\s+(?:about|around|roughly|at\s+most|under|no\s+more\s+than|up\s+to)?\s*"
                  r"(\d[\d,]*)\s*(minutes?|mins?|words?|pages?|slides?)\b|\b(?:an?|the)\s+(\d+)[- ](minute|word|page|slide)\s+(?:speech|talk|toast|presentation|essay|report|story|letter|piece)\b", t)
    if m:
        n, unit = (m[1], m[2]) if m[1] else (m[3], m[4])
        unit = re.sub(r"(?i)^mins?$", 'minute', unit.rstrip('s'))
        f['length'] = f"about {n} {unit}{'' if n == '1' else 's'}"
    m = re.search(rf"(?i)\b({NUM})\s+(weeks?|months?|years?)\s+old\b", t)
    if m:
        f['age'] = m[0]
    m = re.search(rf"(?i)\b(?:on|by|before)\s+(?:the\s+)?(\d{{1,2}}(?:st|nd|rd|th))\b|\b(?:on|by|this|next)\s+({DAY})\b|\b(end of (?:the|this|next) month)\b", t)
    if m:
        f['date'] = next(x for x in m.groups() if x)
    return f


def _gerund(verb):
    v = verb.casefold()
    return v if v.endswith('ing') else (v[:-1] if v.endswith('e') else v) + 'ing'


def _clock(text):
    m = re.match(r"(?i)(\d{1,2})(?::(\d\d))?\s*(am|pm)?", text.strip())
    if not m:
        return text
    h = int(m[1])
    ampm = (m[3] or ('am' if 7 <= h <= 11 else 'pm')).lower()
    return f"{h}{':' + m[2] if m[2] else ''}{ampm}"


def _mentions(line, word):
    stem = re.escape(word.rstrip('s'))
    return re.search(rf"(?i)\b{stem}(?:s|es)?\b", line) is not None


def fit(text, frame, food_words=None):
    """The plan made to keep every recorded fact, ending with the list of facts it was checked against."""
    lines = text.split('\n')
    kept, gaps = [], []
    # 1. things the user excluded: a step naming one goes (a heading stays)
    banned = list(frame['dislikes']) + list(food_words or [])
    if banned:
        out = []
        for ln in lines:
            before = ln
            for b in banned:
                # an excluded item inside a list ("beans and tomatoes") leaves the list; the rest of the step stays
                stem = re.escape(b.rstrip('s'))
                ln = re.sub(rf"(?i),\s*{stem}(?:s|es)?\b(?=\s*(?:,|\band\b|\bor\b))|(?:,\s*|\s+)(?:and|or)\s+{stem}(?:s|es)?\b|\b{stem}(?:s|es)?,\s*", lambda m: '' if m[0].startswith((',', ' ')) else '', ln)
            if ln != before and not re.search(r"\b(?:and|or)\b[^,;:]*$", ln):
                ln = re.sub(r",\s+([a-z][a-z ]*?)\s*([.;]?)\s*$", r" and \1\2", ln)     # the list keeps its "and"
            hit = next((b for b in banned if _mentions(ln, b)), None)
            if hit and ITEM.match(ln) and not re.match(r"^\s*\d+\.\s+\*\*[^*]+\*\*\s*(?:\([^)]*\))?\s*$", ln):
                continue
            out.append(ln)
        lines = out
        kept.append('left out what you asked me to leave out') if frame['dislikes'] else None   # the item is not named again
    # 2. a diet: an option on the first food line, or a line of its own
    for n, diet in frame['diets']:
        who = f"the {n} {diet} {frame['who'] or 'guests'}" if n else f"anyone {diet}"
        if n == 1:
            who = f"the {diet} {(frame['who'] or 'guests').rstrip('s')}"
        note = f"include a {diet} option for {who} ({DIET_NOTE.get(diet, 'check labels')})"
        if any(diet in ln.casefold() and ('option' in ln.casefold() or 'for' in ln.casefold() or 'every meal' in ln.casefold()) for ln in lines):
            kept.append(f"{diet} option")
            continue
        at = next((i for i, ln in enumerate(lines) if ITEM.match(ln) and FOOD_LINE.search(ln)), None)
        if at is not None:
            lines[at] = lines[at].rstrip(' .') + f"; {note}"
        else:
            lines.append(f"- Food: {note}")
        kept.append(f"{diet} option for {who.replace('the ', '')}")
    # 3. session length: written on every step that has a length, or once at the top
    if frame['minutes']:
        mins = frame['minutes']
        said = f"{mins // 60} hour{'s' if mins >= 120 else ''}" if mins % 60 == 0 and mins >= 60 else f"{mins} minutes"
        changed = False
        for i, ln in enumerate(lines):
            # only a schedule line's own length ("Monday: practice, 20 min"), never a number inside advice text
            if ITEM.match(ln) and re.search(r"(?i)(?:[:,]\s*|\()\d+\s*(?:min|minutes)\)?\s*(?:[;.]|$)", ln) and not re.search(r"(?i)warm|cool|rest|break|before bed|a day,", ln):
                lines[i] = re.sub(r"\b\d+(\s*)(min|minutes)\b", rf"{mins}\1\2", ln)
                changed = True
        lines = [ln for ln in lines if not re.match(r"(?i)\s*each session: about", ln)]
        if not changed:
            head = next((i for i, ln in enumerate(lines) if ln.strip()), 0)
            lines.insert(head + 1, f"\nEach session: {said}" + (f", {frame['per_week']} times a week" if frame['per_week'] else '')
                         + (f", in the {' and '.join(frame['slots'])}" if frame['slots'] else '') + '.')
        kept.append(said + (' a session' if frame['per_week'] else ' a day'))
    elif frame['per_week'] or frame['slots']:
        head = next((i for i, ln in enumerate(lines) if ln.strip()), 0)
        when = (f"{frame['per_week']} sessions a week" if frame['per_week'] else '') + \
               (f"{', ' if frame['per_week'] else ''}in the {' and '.join(frame['slots'])}" if frame['slots'] else '')
        lines.insert(head + 1, f"\nWhen: {when}.")
        kept.append(when)
    # 4. a weak spot or a wish: it leads the first working step and gets its own line
    for what in frame['focus']:
        if not any(_mentions(ln, what.split()[-1]) for ln in lines):
            at = next((i for i, ln in enumerate(lines) if ITEM.match(ln) and re.search(
                r"(?i)\b(?:practi[sc]e|work|learn|topics?|questions|sessions?|drive|visit|see|day\s*\d|week\s*\d)\b", ln)), None)
            line = f"Focus on {what}: start each session with it and give it about a third of the time." \
                if not re.search(r"(?i)\b(?:and|,)\b", what) or frame['minutes'] else f"Build the days around {what}."
            if at is not None:
                lines.insert(at, f"- {line}")
            else:
                lines.append(f"- {line}")
        kept.append(f"focus on {what}")
    # 5. fixed appointments go on their day, or as a line of their own
    for what, day, clock in frame['appointments']:
        tag = f"{what} {('at ' + clock) if clock else ''}".strip()
        at = next((i for i, ln in enumerate(lines) if re.search(rf"(?i)\b{day}\b", ln) and ITEM.match(ln)), None)
        if at is not None:
            lines[at] = lines[at].rstrip(' .') + f"; {tag} (keep that time free)"
        else:
            lines.append(f"- {day}: {tag}; keep that time free and plan the day around it.")
        kept.append(f"{what} on {day}")
    # 6. needs and things to do without
    for need in frame['needs']:
        if not any(_mentions(ln, need.split()[-1]) and re.search(r"(?i)\b(?:book|hire|get|arrange)\b", ln) for ln in lines):
            at = next((i for i, ln in enumerate(lines) if ITEM.match(ln)), len(lines))
            lines.insert(at, f"- Book the {need} early; they get busy near weekends and month-ends.")
        kept.append(f"{need} needed")
    for lack in frame['lacks']:
        how = WITHOUT.get(lack, f"plan the steps that would need a {lack} around not having one")
        lines.append(f"- No {lack}: {how}.")
        kept.append(f"no {lack}")
    for limit in frame['limits']:
        lines.append(f"- Keep to {limit}; if a day would go over, split it or drop the furthest stop.")
        kept.append(limit)
    if frame['size']:
        lines.append(f"- Space: {frame['size']}, so choose compact options and start with a few things.")
        kept.append(frame['size'])
    if frame['length']:
        unit = frame['length'].split()[-1]
        how = 'time it on each practice run and cut until it fits' if unit.startswith('minute') else 'check the count at each draft and cut to fit'
        lines.append(f"- Length: {frame['length']}; {how}.")
        kept.append(f"{frame['length']} long")
    if frame['age']:
        kept.append(frame['age'])
    if frame['people'] and not re.search(rf"\b{frame['people']}\b", '\n'.join(lines)):
        kept.append(f"{frame['people']} {frame['who']}")
    # 7. check: nothing excluded is left in a step
    left = [b for b in frame['dislikes'] if any(_mentions(ln, b) and ITEM.match(ln) and not re.search(r"(?i)\bno\b", ln) for ln in lines)]
    if left:
        gaps.append(f"I couldn't take out every mention of {', '.join(left)}")
    text = re.sub(r"\n{3,}", '\n\n', '\n'.join(lines)).rstrip()
    if kept:
        text += '\n\nChecked against what you told me: ' + '; '.join(dict.fromkeys(kept)) + '.'
    if gaps:
        text += ' ' + '. '.join(gaps) + '.'
    return text


def any_facts(frame):
    return any(frame[k] for k in ('diets', 'dislikes', 'minutes', 'per_week', 'slots', 'focus', 'needs', 'lacks', 'limits',
                                  'appointments', 'size', 'length'))
