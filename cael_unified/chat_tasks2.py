"""Everyday chat tasks, part 2 (0.4.6, 2026-11-30). Non-neural; each reader is silent unless the whole message fits.

Probe 3 (74 everyday turns) found about 31 bad replies. Many had a good answer already in CAEL (world_facts.py,
dictionary.py) that ran too late, after a canned or retrieved answer had taken the question; others had none:
- early exact engines: world facts and dictionary forms (meaning, synonyms, opposites, plurals, example sentences);
- numbers: mean, median, mode, range, sum of a list; rounding to decimal places or to the nearest ten/hundred;
- creative: topic jokes, limericks, two-sentence scary stories, slogans, toasts, pet and team names (with "more unusual");
- more how-to topics (credit score, breakups, confidence, CV, plants, car prices, marathon, ...) through chat_tasks.tips,
  so "tell me more about the third one" works on them too;
- follow-ups: "give me an example" after an explanation; "when did it sink?" after "tell me about the Titanic";
- CAEL about itself (feelings, comparisons with other assistants, limits), light opinions, the meaning of life,
  homework help, weekend ideas, and a kind reply to a rough day.
"""
import re
import statistics
import zlib
from decimal import Decimal, ROUND_HALF_UP

from . import chat_kb as KB
from . import chat_kb2 as KB2
from . import chat_tasks as T

out = T.out


def _users(messages):
    return [m.get('content', '') for m in messages if m.get('role') == 'user']


def _count_prior(messages, marker):
    return sum(1 for m in messages[:-1] if m.get('role') == 'assistant' and marker in m.get('content', ''))


# ============================================================================================= early exact engines

LEX = re.compile(r"(?i)\b(?:synonyms?|another word|other words? for|antonyms?|opposite of|plural|singular of|past tense of|use [\"'“]?\w+[\"'”]? in a sentence|"
                 r"what does [\"'“]?[a-z\-]+[\"'”]? mean|meaning of (?:the word )?[\"'“]?[a-z\-]+|define [\"'“]?[a-z\-]+[\"'”]?\s*[.?!]*$|definition of)\b")


def engines(text, messages):
    from . import world_facts
    # "why ..." and "how does ..." keep the fuller explanations of the later routes; the fact table still backs them up there
    fact = None if re.match(r'(?i)\s*(?:why|how (?:do|does|did|is|are))\b', text) else world_facts.reply(text)
    if fact:
        return fact
    if LEX.search(text) and len(text) < 120:
        from . import dictionary
        r = dictionary.reply(text)
        if r and re.search(r'dictionary-(?:synonyms|antonyms|forms|sentence|define|tense)', str(r.get('route', ''))):
            return r
    return None


# ============================================================================================= numbers

NUMS = r'(-?\d+(?:\.\d+)?(?:\s*(?:,|and|&)\s*-?\d+(?:\.\d+)?)+)'
STAT_Q = re.compile(r'(?i)^\s*(?:what(?:\'s| is)|calculate|find|work out|give me|compute)?\s*(?:the\s+)?(?P<stat>average|mean|median|mode|range|sum|total)\s+(?:of\s+)?(?:the numbers\s+)?' + NUMS + r'\s*[.?!]*\s*$')
ROUND_Q = re.compile(r'(?i)^\s*(?:please\s+)?round\s+(?P<x>-?\d+(?:\.\d+)?)\s+(?:off\s+)?to\s+(?:the\s+)?(?:(?P<dp>\d+|one|two|three|four|five)\s+decimal(?:\s+places?|s)?|(?:nearest\s+)?(?P<unit>whole number|integer|ten|hundred|thousand|tenth|hundredth|thousandth|\d+))\s*[.?!]*\s*$')


def _fmt(x):
    d = Decimal(str(x)).normalize()
    s = format(d, 'f')
    return s.rstrip('0').rstrip('.') if '.' in s else s


def numbers(text, messages):
    m = STAT_Q.match(text)
    if m:
        xs = [float(v) for v in re.findall(r'-?\d+(?:\.\d+)?', m.group(2))]
        stat = m['stat'].lower()
        shown = ', '.join(_fmt(v) for v in xs)
        if stat in ('average', 'mean'):
            v = sum(xs) / len(xs)
            body = f'**{_fmt(round(v, 6))}**\n\nWorking: ({" + ".join(_fmt(x) for x in xs)}) ÷ {len(xs)} = {_fmt(sum(xs))} ÷ {len(xs)} = {_fmt(round(v, 6))}.'
        elif stat == 'median':
            s = sorted(xs)
            v = statistics.median(s)
            mid = f'the middle value' if len(s) % 2 else f'the average of the two middle values, {_fmt(s[len(s)//2 - 1])} and {_fmt(s[len(s)//2])}'
            body = f'**{_fmt(v)}**\n\nWorking: sorted, the numbers are {", ".join(_fmt(x) for x in s)}; the median is {mid}.'
        elif stat == 'mode':
            counts = {x: xs.count(x) for x in xs}
            top = max(counts.values())
            if top == 1:
                return out(f'There is **no mode**: each of {shown} appears once.', 'chat/task-numbers', 'Counted exactly (checked).')
            modes = [x for x in counts if counts[x] == top]
            body = f'**{", ".join(_fmt(x) for x in modes)}** (appears {top} times).'
        elif stat == 'range':
            body = f'**{_fmt(max(xs) - min(xs))}**\n\nWorking: largest {_fmt(max(xs))} − smallest {_fmt(min(xs))}.'
        else:
            body = f'**{_fmt(sum(xs))}**\n\nWorking: {" + ".join(_fmt(x) for x in xs)} = {_fmt(sum(xs))}.'
        return out(body, 'chat/task-numbers', 'Computed exactly from the listed numbers (checked).')
    m = ROUND_Q.match(text)
    if m:
        x = Decimal(m['x'])
        if m['dp']:
            dp = T._int(m['dp'])
            q = Decimal(1).scaleb(-dp)
            v = x.quantize(q, rounding=ROUND_HALF_UP)
            how = f'{dp} decimal place{"s" if dp != 1 else ""}'
        else:
            unit = m['unit'].lower()
            step = {'whole number': 1, 'integer': 1, 'ten': 10, 'hundred': 100, 'thousand': 1000, 'tenth': Decimal('0.1'),
                    'hundredth': Decimal('0.01'), 'thousandth': Decimal('0.001')}.get(unit) or (Decimal(unit) if unit.isdigit() else None)
            if not step:
                return None
            step = Decimal(str(step))
            v = (x / step).quantize(Decimal(1), rounding=ROUND_HALF_UP) * step
            how = f'the nearest {unit}'
            if step >= 1:
                v = v.quantize(Decimal(1))
        return out(f'**{v}** ({m["x"]} rounded to {how}; halves round up).', 'chat/task-numbers', 'Rounded exactly with decimal arithmetic (checked).')
    return None


# ============================================================================================= creative

JOKE_Q = re.compile(r'(?i)^\s*(?:please\s+|can you\s+|could you\s+)?(?:tell|give|write|share)\s+(?:me\s+|us\s+)?(?:a\s+|another\s+|one\s+more\s+|some\s+)?(?:good\s+|funny\s+|short\s+|bad\s+|dad\s+)?jokes?\s+(?:about|on|with|involving)\s+(?:a\s+|an\s+|the\s+)?(?P<t>[a-z \-]{2,30}?)\s*[.?!]*\s*$'
                    r"|^\s*(?:do you know|got|have you got)\s+(?:a|any)\s+(?P<t2>[a-z]{2,20})\s+jokes?\s*\??\s*$")
LIM_Q = re.compile(r'(?i)^\s*(?:please\s+|can you\s+)?(?:write|compose|give me|make|tell me)\s+(?:me\s+)?(?:a\s+|another\s+)?limerick\s+(?:about|on|for)\s+(?:a\s+|an\s+|the\s+|my\s+)?(?P<t>[a-z \-]{2,30}?)\s*[.?!]*\s*$')
HORROR_Q = re.compile(r'(?i)\b(?:two|2)[- ]sentences?\s+(?:horror|scary|creepy|spooky)\s+(?:story|stories|tale)\b|\b(?:horror|scary|creepy)\s+story\s+in\s+(?:two|2)\s+sentences\b')
SLOGAN_Q = re.compile(r'(?i)\b(?:slogans?|taglines?|mottos?|catchphrases?)\s+(?:for|about)\s+(?:a\s+|an\s+|my\s+|our\s+|the\s+)?(?P<t>[a-z \-éè]{2,40}?)\s*[.?!]*\s*$')
TOAST_Q = re.compile(r'(?i)\b(?:toast|speech)\b.{0,40}\b(?:for|at)\b(?P<t>.+)$')
NAMES_Q = re.compile(r'(?i)^\s*(?:please\s+|can you\s+)?(?:suggest|give me|recommend|need|help me (?:pick|choose|find)|what(?:\'s| is| are)(?: some| a)? good|come up with|any)\s+(?:me\s+)?(?:a\s+|some\s+|a few\s+|\d+\s+|good\s+|cute\s+|funny\s+|unique\s+|creative\s+)*(?:names?|name ideas)\s+(?:for\s+)?(?:a\s+|an\s+|my\s+|our\s+|the\s+)?(?:new\s+|male\s+|female\s+|boy\s+|girl\s+|little\s+)?(?P<t>[a-z \-]{2,25}?)\s*[.?!]*\s*$')
MORE_Q = re.compile(r'(?i)^\s*(?:something|some|give me|any|more|other|can you give me|got any)?\s*(?:more\s+)?(?:unusual|unique|original|creative|different|uncommon|rare|quirky|funny|funnier|cooler)\s*(?:ones?|names?|options?|ideas?)?(?:\s+please)?\s*[.?!]*\s*$|^\s*(?:give me |any )?(?:more|other) (?:unusual |unique |different )?(?:names|ones|options)\s*[.?!]*\s*$')


def _lookup(table, topic):
    for key, value in table.items():
        if re.fullmatch(rf'(?:{value[0]})', topic.strip().lower()):
            return key, value
    return None, None


def creative(text, messages):
    t = text.strip()
    m = JOKE_Q.match(t)
    if m:
        key, entry = _lookup(KB2.JOKES, m['t'] or m['t2'])
        if not entry:
            return None
        jokes = entry[1]
        prev = [j for j in jokes if any(j in x.get('content', '') for x in messages[:-1] if x.get('role') == 'assistant')]
        fresh = [j for j in jokes if j not in prev] or jokes
        return out(fresh[zlib.crc32(t.encode()) % len(fresh)], 'chat/task-joke')
    m = LIM_Q.match(t)
    if m:
        key, entry = _lookup(KB2.LIMERICKS, m['t'])
        if entry:
            return out(f'*{m["t"].strip().title()}: a limerick*\n\n{entry[1]}\n\n(AABBA: lines 1, 2 and 5 rhyme, and so do 3 and 4.)', 'chat/task-limerick')
        return None
    if HORROR_Q.search(t) and len(t) < 120:
        seen = [h for h in KB2.HORROR if any(h in x.get('content', '') for x in messages[:-1])]
        fresh = [h for h in KB2.HORROR if h not in seen] or KB2.HORROR
        return out(fresh[zlib.crc32(t.encode()) % len(fresh)], 'chat/task-horror')
    m = SLOGAN_Q.search(t)
    if m and len(t) < 140:
        key, entry = _lookup(KB2.SLOGANS, re.sub(r'\b(?:business|company|shop|store)$', lambda x: x[0], m['t']))
        if not entry:
            key, entry = next(((k, v) for k, v in KB2.SLOGANS.items() if re.search(rf'\b(?:{v[0]})\b', m['t'].lower())), (None, None))
        if entry:
            lines = '\n'.join(f'{i}. "{s}"' for i, s in enumerate(entry[1], 1))
            return out(f'A few slogan ideas for a {key}:\n\n{lines}\n\nTell me the name or what makes it special and I can make them more personal.', 'chat/task-slogan')
        return None
    m = TOAST_Q.search(t)
    if m and re.search(r'(?i)\b(?:write|give|help|need|draft|make|prepare)\b', t) and len(t) < 160:
        topic = m['t'].lower()
        for key, (pat, body) in KB2.TOASTS.items():
            if re.search(rf'\b(?:{pat})\b', topic):
                return out(f'Here is a short {key} toast you can adapt (about a minute out loud):\n\n> {body}\n\n'
                           'Fill in the [brackets]. Tip: keep it under two minutes, one story is enough, and end by raising your glass.', 'chat/task-toast')
        return None
    m = NAMES_Q.match(t)
    if m:
        key, entry = _lookup(KB2.NAMES, m['t'])
        if entry:
            unusual = bool(re.search(r'(?i)\b(?:unique|unusual|creative|funny|quirky)\b', t))
            names = entry[2] if unusual else entry[1]
            return out(f'Some {"more unusual " if unusual else ""}{key} name ideas:\n\n' + '\n'.join('- ' + n for n in names) +
                       '\n\nWant ' + ('classic ones instead?' if unusual else 'more unusual ones?'), 'chat/task-names')
        return None
    if MORE_Q.match(t):
        prev = T._last_assistant(messages)
        mm = re.match(r'Some (?:more unusual )?(\w[\w ]*?) name ideas:', prev)
        if mm and mm[1] in KB2.NAMES:
            names = KB2.NAMES[mm[1]][2]
            return out(f'Some more unusual {mm[1]} name ideas:\n\n' + '\n'.join('- ' + n for n in names) + '\n\nAny of those feel right?', 'chat/task-names')
        if prev.startswith('A few slogan ideas'):
            return None
    return None


# ============================================================================================= how-to breadth (as tips)

HOW_Q = re.compile(r"(?i)^\s*(?:ok(?:ay)?,?\s+|so\s+)?(?:how (?:do|can|should|could|would) (?:i|you|one|we)|how to|what(?:'s| is) the best way to|best way to|"
                   r"any (?:advice|tips) (?:on|for)|what should i do to|i want to|i need to|help me|i(?:'m| am) trying to)\s+(?P<topic>.+?)\s*[.?!]*\s*$")


def howto(text, messages):
    m = HOW_Q.match(text)
    if not m or len(text) > 150:
        return None
    topic = m['topic'].lower()
    if re.match(r'(?:choose|decide|pick|compare)\b', topic):
        return None   # a decision, not a how-to topic
    if re.search(r'\b(?:in|of|for) (?:my|the|our|your|this) (?:code|data|model|program|app|script|function|database)\b', topic):
        return None   # "build confidence in my code" is a programming question, not a life one
    for name, (pat, entries) in list(KB2.TIPS_MORE.items()):
        if re.fullmatch(rf'(?:.{{0,20}}\b)?(?:{pat})(?:\b.{{0,25}})?', topic):
            body = '\n'.join(f'{i}. **{t}.** {more.split(". ")[0].rstrip(".")}.' for i, (t, more) in enumerate(entries[:6], 1))
            return out(f'How to {name}:\n\n{body}\n\nWant more detail on any of these?', 'chat/task-tips')
    return None


# ============================================================================================= follow-ups

EXAMPLE_Q = re.compile(r'(?i)^\s*(?:ok(?:ay)?,?\s+|and\s+)?(?:can you\s+|could you\s+)?(?:give|show)\s+(?:me\s+)?(?:an|one|another|a real(?:-life)?|a concrete|some)\s+examples?(?:\s+(?:of that|please))?\s*[.?!]*\s*$'
                       r'|^\s*(?:for )?example\s*\??\s*$|^\s*like what\s*\??\s*$|^\s*such as\s*\??\s*$')
ABOUT = re.compile(r"(?i)^\s*(?:can you\s+|please\s+)?(?:tell me (?:a bit |more )?about|what (?:is|was|are|were)|what's|explain|describe|who (?:is|was)|how does|how do)\s+(?:an?\s+|the\s+)?(?P<x>.+?)(?:\s+work)?\s*(?:simply|in simple terms|to a beginner)?\s*[.?!]*\s*$")


def _subject(messages):
    for u in reversed(_users(messages)[:-1]):
        m = ABOUT.match(u)
        if m:
            return m['x'].strip().lower()
    return None


def followup(text, messages):
    if len(_users(messages)) < 2:
        return None
    if EXAMPLE_Q.match(text):
        subj = _subject(messages)
        if subj:
            for key in sorted(KB2.EXAMPLES, key=len, reverse=True):
                if re.search(rf'\b{re.escape(key)}\b', subj):
                    return out(f'An example of {key}: {KB2.EXAMPLES[key]}', 'chat/task-example')
        return None
    if re.search(r'(?i)\b(?:it|they|he|she|its|their)\b', text) and len(text) < 80:
        subj = _subject(messages)
        if subj and len(subj.split()) <= 5:
            rewritten = re.sub(r'(?i)\b(?:it|they|he|she)\b', 'the ' + subj if not subj.startswith('the ') and subj[:1].islower() else subj, text, count=1)
            rewritten = re.sub(r'(?i)\b(?:its|their)\b', 'the ' + subj + "'s", rewritten, count=1)
            from . import world_facts
            r = world_facts.reply(rewritten)
            if r:
                return dict(r, route='chat/task-followup-fact', rewritten=rewritten)
    return None


# ============================================================================================= CAEL itself, opinions, small talk

def persona(text, messages):
    if len(text) > 160:
        return None
    for pat, ans in KB2.PERSONA:
        m = re.search(rf'(?i){pat}', text)
        if not m:
            continue
        if ans is None:
            rival = (m.groupdict().get('rival') or 'chatgpt').lower().replace(' ', '')
            extra = KB2.RIVALS.get(rival, '')
            if rival in ('chatgpt', 'gpt', 'gemini', 'claude', 'copilot', 'llama', 'bard'):
                extra = ('Large neural models like that one know far more than I do and write much more fluently on almost any subject.')
            ans = (f'Not in general, no. {extra} I\'m CAEL, a small assistant with no neural network. Where I can be useful: exact work I '
                   'can check (arithmetic, dates, unit conversions, small Python and SQL that I run before showing), short practical answers, '
                   'and saying plainly when I don\'t know instead of guessing.')
        return out(ans, 'chat/task-persona')
    for pat, ans in KB2.OPINIONS:
        if re.search(rf'(?i){pat}', text):
            return out(ans, 'chat/task-opinion')
    if re.search(r"(?i)^\s*(?:any |some |got any )?(?:ideas?|suggestions?|plans?)?\s*(?:for |on |about )?what (?:should|can|could) (?:i|we) do (?:this |on |at the )?(?:weekend|saturday|sunday|tonight|today|this evening)\b"
                 r"|^\s*(?:any |some )?(?:ideas|suggestions) (?:for|on) (?:what to do |things to do )?(?:this |on |at the )?(?:weekend|saturday|sunday|a day off)\b"
                 r"|^\s*what (?:should|can) i do (?:this|on the) weekend\b|^\s*(?:i'?m|i am) (?:looking for|out of) (?:ideas|things) (?:to do|for the weekend)", text):
        return out(KB2.WEEKEND, 'chat/task-weekend')
    if re.search(r"(?i)^\s*(?:i(?:'ve| have)?|today (?:was|has been)|it(?:'s| has| was) been|(?:just )?had)\s+(?:had\s+|been\s+|a\s+)*(?:really\s+|very\s+|such\s+a\s+|so\s+|a\s+)*(?:terrible|awful|horrible|bad|rough|long|hard|tough|stressful|crappy|exhausting|shitty)\s+(?:day|week|shift|morning)\b", text) \
            and not re.search(r'(?i)\?|\bhow\b|\bwhat\b', text):
        return out(KB2.ROUGH_DAY, 'chat/task-empathy')
    return None


# ============================================================================================= dispatcher

READERS = (engines, numbers, creative, followup, howto, persona)


def reply(text, messages):
    if not isinstance(text, str) or not text.strip() or len(text) > 2000:
        return None
    for reader in READERS:
        try:
            answer = reader(text, messages)
        except (RecursionError, ValueError, TypeError, IndexError, KeyError, AttributeError, re.error, ArithmeticError):
            answer = None
        if answer is not None:
            return answer
    return None
