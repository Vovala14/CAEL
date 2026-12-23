"""Everyday chat tasks (0.4.6, 2026-11-30). Non-neural; each reader stays silent unless the whole message fits it.

A probe of 68 everyday requests found about 30 bad replies; these readers cover them by family, not by wording:
- rewrite: "make this more professional / polite / casual / shorter / simpler: <text>" by phrase and contraction rules,
  with the list of changes;
- days until: "how many days until Christmas / 14 February / New Year?" counted from today's date;
- SQL: common query shapes (newest N, count per group, filters, totals, duplicates), each run in SQLite on an empty
  sample table before it is shown;
- code: "what does <python expression> do / return?" explained from its syntax tree and run in a restricted evaluator;
- list follow-ups: "tell me more about the second one" picks that item of the last reply;
- tips (honouring "3 tips"), short factual lists, comparisons ("X or Y?", pros and cons, differences),
  recommendations, health basics, social scripts, simple explanations (chat_kb.py);
- cooking from the ingredients the user has; beginner workout plans; city day plans; haiku in 5-7-5; emails for
  common purposes.
"""
import ast
import datetime as _dt
import os
import re
import sqlite3
import zlib

from . import chat_kb as KB
from . import chat_kb4 as _KB4  # noqa: F401  (adds the extra comparisons and pros and cons to chat_kb)

WORD_NUM = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
            'a couple of': 2, 'a couple': 2, 'a few': 3}
NUMW = r'(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)'


def _int(s):
    s = (s or '').lower().strip()
    return int(s) if s.isdigit() else WORD_NUM.get(s)


def out(text, route, details='', steps=None):
    d = dict(response=text, route=route, details=details or 'An authored everyday-chat pattern (chat_tasks.py).')
    if steps:
        d['helper_reasoning'] = {'steps': steps}
    return d


def _clean(text):
    return re.sub(r'\s+', ' ', text.strip())


def _last_assistant(messages):
    for m in reversed(messages[:-1]):
        if m.get('role') == 'assistant':
            return m.get('content', '')
    return ''


def _pick(key, options, salt=0):
    return options[(zlib.crc32(key.encode()) + salt) % len(options)]


def _today():
    v = os.environ.get('CAEL_TODAY')
    if v:
        return _dt.date.fromisoformat(v)
    return _dt.date.today()


def _sentence_case(text):
    text = text.strip()
    text = re.sub(r'(^|[.!?]\s+)([a-z])', lambda m: m[1] + m[2].upper(), text)
    if text and text[-1] not in '.!?':
        text += '.'
    return text


# ============================================================================================= 1. rewrites

TRANSFORM = re.compile(r'(?is)^\s*(?:(?:can|could|would) you\s+|please\s+)*(?P<verb>rewrite|reword|rephrase|make|turn|shorten|condense|'
                       r'simplify|polish|tighten)\b(?P<mid>[^:\n]{0,70}?)\s*[:\n]\s*(?P<body>\S.*)$')
SHORTEN_HEAD = re.compile(
    r"(?i)^(?:(?:can|could|would) you\s+|please\s+)*"
    r"(?:(?:shorten|condense|tighten)(?:\s+(?:it|this|that|(?:this|the|my) (?:message|text|email|note|reply)))?"
    r"|make\s+(?:it|this|that|(?:this|the|my) (?:message|text|email|note|reply))\s+(?:shorter|more concise))"
    r"\s*[.!?]*\s*(?:[:\n]\s*|$)")
PASTE_TO_SHORTEN = 'Paste the message you want shortened.'


def shortening_reply(text, messages):
    """Handle a short edit request, a supplied message, or a missing source."""
    text = text.strip()
    match = SHORTEN_HEAD.match(text)
    preceding = messages[-2] if len(messages) >= 2 else {}
    if match:
        body = text[match.end():].strip().strip('"“”').strip()
        if not body and preceding.get('role') == 'assistant':
            last = preceding['content']
            if re.match(r'(?i)^(?:Hi|Hey|Dear|Hello)\b', last):
                body = last
            elif last.startswith(('Here is a shorter version', 'That is already concise')):
                quoted = re.search(r'(?m)^> (.+)', last)
                body = quoted[1] if quoted else ''
        if not body and len(messages) >= 3 and messages[-3].get('role') == 'user':
            supplied = re.fullmatch(r'(?is)\s*(?:my |the )?(?:message|email|note|draft|text)\s*:\s*(\S.*)',
                                    messages[-3]['content'])
            if supplied:
                body = supplied[1].strip().strip('"“”').strip()
        if not body:
            try:                                  # "make it shorter" about an explanation or plan in progress: that task's edit
                from . import deliverable as _D
                frame = _D.goal_and_edits(messages)
            except Exception:
                frame = None
            if len(messages) >= 3 and frame and frame.get('kind') in ('explain', 'plan', 'choose'):
                return None
            return out(PASTE_TO_SHORTEN, 'chat/task-rewrite-missing')
    elif preceding.get('role') == 'assistant' and preceding['content'] == PASTE_TO_SHORTEN and not text.endswith('?'):
        body = text
    else:
        return None
    return rewrite('Shorten this:\n' + body, messages) or out(
        'I have the message, but I couldn’t shorten it reliably while keeping its meaning.', 'chat/task-rewrite-unavailable')
COMMON = [(r"\bdont\b", "don't"), (r"\bcant\b", "can't"), (r"\bdidnt\b", "didn't"), (r"\bdoesnt\b", "doesn't"), (r"\bisnt\b", "isn't"),
          (r"\bwasnt\b", "wasn't"), (r"\barent\b", "aren't"), (r"\bcouldnt\b", "couldn't"), (r"\bshouldnt\b", "shouldn't"),
          (r"\bwouldnt\b", "wouldn't"), (r"\bim\b", "I'm"), (r"\bive\b", "I've"), (r"\bthats\b", "that's"), (r"\bwhats\b", "what's"),
          (r"\bu\b", 'you'), (r"\bur\b", 'your'), (r"\bpls\b|\bplz\b", 'please'), (r"\bthx\b", 'thanks'), (r"\bi\b", 'I')]
EXPAND = [(r"\bdon't\b", 'do not'), (r"\bcan't\b", 'cannot'), (r"\bwon't\b", 'will not'), (r"\bI'm\b", 'I am'), (r"\bit's\b", 'it is'),
          (r"\bwe're\b", 'we are'), (r"\byou're\b", 'you are'), (r"\bthey're\b", 'they are'), (r"\bisn't\b", 'is not'),
          (r"\baren't\b", 'are not'), (r"\bdidn't\b", 'did not'), (r"\bdoesn't\b", 'does not'), (r"\bI'll\b", 'I will'),
          (r"\bwe'll\b", 'we will'), (r"\bthat's\b", 'that is'), (r"\bI've\b", 'I have'), (r"\bwasn't\b", 'was not'),
          (r"\bcouldn't\b", 'could not'), (r"\bshouldn't\b", 'should not'), (r"\bwouldn't\b", 'would not')]
CONTRACT = [(b, a) for a, b in EXPAND if "'" in a and a not in ("can't",)] + [(r'\bcannot\b', "can't"), (r'\bwill not\b', "won't")]
FORMAL = [(r"(?i)^(?:hey|hi|yo|hiya)\s+(?:guys|all|everyone|folks|team|y'?all|everybody)\b[\s,!.]*", 'Hello everyone, '),
          (r"(?i)^(?:hey|hi|yo|hiya)\b[\s,!]*", 'Hello, '), (r"(?i)\bcan you\b", 'could you please'),
          (r"(?i)\bdon'?t be late\b", 'please be on time'), (r'(?i)\basap\b', 'as soon as possible'), (r'(?i)\bgonna\b', 'going to'),
          (r'(?i)\bwanna\b', 'want to'), (r'(?i)\bgotta\b', 'have to'), (r'(?i)\bkinda\b', 'somewhat'), (r'(?i)\byeah\b', 'yes'),
          (r'(?i)\bthanks\b', 'thank you'), (r'(?i)\bget back to me\b', 'let me know'), (r'(?i)\bis moved to\b', 'has been moved to'),
          (r'(?i)\bmoved to (\d{1,2})\b(?![:.\d]| ?(?:am|pm))', r'moved to \1:00'), (r'(?i)\bstuff\b', 'items'),
          (r'(?i)\bguys\b', 'everyone'), (r'(?i)\bok\b|\bokay\b', 'all right'), (r'(?i)\bbtw\b', 'by the way'), (r'(?i)\bfyi\b', 'for your information')]
POLITE_LEAD = re.compile(r"(?i)^(send|give|tell|call|bring|fix|do|get|come|make|check|finish|email|reply|update|show|help|stop|move|"
                         r"close|open|pay|return|write|read|sign|book|let)\b")
CASUAL = [(r'(?i)\bwe regret to inform you that\b', 'sorry, but'), (r'(?i)\bplease be advised that\s*', ''),
          (r'(?i)\bi am writing to (?:inform|let) you (?:know )?that\b', 'just a heads-up:'), (r'(?i)\bhas been cancell?ed\b', 'is off'),
          (r'(?i)\bhas been postponed\b', 'is pushed back'), (r'(?i)\bat your earliest convenience\b', 'when you can'),
          (r'(?i)\bpurchase\b', 'buy'), (r'(?i)\bassist\b', 'help'), (r'(?i)\brequire\b', 'need'), (r'(?i)\bcommence\b', 'start'),
          (r'(?i)\binform\b', 'tell'), (r'(?i)\bapproximately\b', 'about'), (r'(?i)\bregarding\b', 'about'), (r'(?i)^hello\b', 'Hi'),
          (r'(?i)^dear\b', 'Hi'), (r'(?i)\bkind regards\b|\bbest regards\b|\byours sincerely\b', 'Cheers'), (r'(?i)\bhowever\b', 'but'),
          (r'(?i)\btherefore\b', 'so'), (r'(?i)\bsufficient\b', 'enough'), (r'(?i)\battempt\b', 'try'), (r'(?i)\bnumerous\b', 'lots of'),
          (r'(?i)\bobtain\b', 'get'), (r'(?i)\bwe apologi[sz]e for\b', 'sorry for'), (r'(?i)\bthank you\b', 'thanks')]
SHORT = [(r'(?i)\bdue to the fact that\b', 'because'), (r'(?i)\bin order to\b', 'to'), (r'(?i)\bmade the decision to\b', 'decided to'),
         (r'(?i)\bmake the decision to\b', 'decide to'), (r'(?i)^(?:i )?(?:just )?wanted to (?:let you know|say|tell you) that\s*', ''),
         (r'(?i)\bi would like to (?:inform you|let you know) that\s*', ''), (r'(?i)\bwill not be able to\b', "can't"),
         (r"(?i)\bwon't be able to\b", "can't"), (r'(?i)\b(?:am|is|are) not able to\b', "can't"), (r'(?i)\bat this point in time\b', 'now'),
         (r'(?i)\bat the present time\b', 'now'), (r'(?i)\bfor the whole day\b', 'all day'), (r'(?i)\bfor the purpose of\b', 'for'),
         (r'(?i)\bin the event that\b', 'if'), (r'(?i)\ba large number of\b', 'many'), (r'(?i)\bthe majority of\b', 'most'),
         (r'(?i)\b(?:in spite|despite) of the fact that\b|\bdespite the fact that\b', 'although'),
         (r'(?i)\bit is important to note that\s*', ''), (r'(?i)\beach and every\b', 'every'), (r'(?i)\bfirst and foremost\b', 'first'),
         (r'(?i)\buntil such time as\b', 'until'), (r'(?i)\bwith regard to\b', 'about'), (r'(?i)\b(?:is|are) able to\b', 'can'),
         (r'(?i)\bhas the ability to\b', 'can'), (r'(?i)\bprior to\b', 'before'), (r'(?i)\bin my opinion,? i think\b', 'I think'),
         (r'(?i)\b(?:basically|actually|really|very|just|quite|totally|literally),?\s+', ''), (r'(?i)\bat all times\b', 'always'),
         (r'(?i)\bin the near future\b', 'soon'), (r'(?i)\bon a daily basis\b', 'daily'), (r'(?i)\bis going to\b', 'will'),
         (r'(?i)\bthe reason (?:why )?is because\b', 'because'), (r'(?i)\bwhether or not\b', 'whether'),
         (r'(?i)\bfor a period of\b', 'for'), (r'(?i)\bgive consideration to\b', 'consider'), (r'(?i)\bcome to the conclusion\b', 'conclude')]
PLAIN = [(r'(?i)\butili[sz]e\b', 'use'), (r'(?i)\bcommence\b', 'start'), (r'(?i)\bapproximately\b', 'about'), (r'(?i)\bpurchase\b', 'buy'),
         (r'(?i)\bassist(?:ance)?\b', 'help'), (r'(?i)\brequire\b', 'need'), (r'(?i)\bsufficient\b', 'enough'), (r'(?i)\bterminate\b', 'end'),
         (r'(?i)\bobtain\b', 'get'), (r'(?i)\bnumerous\b', 'many'), (r'(?i)\bdemonstrate\b', 'show'), (r'(?i)\bfacilitate\b', 'help'),
         (r'(?i)\bsubsequently\b', 'later'), (r'(?i)\bindividuals\b', 'people'), (r'(?i)\bendeavou?r\b', 'try'), (r'(?i)\bascertain\b', 'find out'),
         (r'(?i)\bcommunicate\b', 'talk'), (r'(?i)\bin addition\b', 'also'), (r'(?i)\bconsequently\b', 'so')] + SHORT


def _apply(text, rules, changes, label=None):
    for pat, rep in rules:
        new = re.sub(pat, rep, text)
        if new != text:
            found = re.search(pat, text)
            changes.append(label or (f'"{found[0].strip()}" -> "{re.sub(pat, rep, found[0]).strip()}"' if found else 'reworded'))
            text = new
    return text


def rewrite(text, messages):
    m = TRANSFORM.match(text)
    if not m:
        return None
    verb, mid, body = m['verb'].lower(), m['mid'].lower(), m['body'].strip()
    if not re.search(r'\b(?:this|it|the following|that|the text|the sentence|the message|my (?:email|message|text))\b', mid) and verb in ('make', 'turn'):
        if not re.search(r'\b(?:more|less|shorter|formal|polite|casual|professional|simpler|friendlier)\b', mid):
            return None
    style = ('short' if verb in ('shorten', 'condense', 'tighten') or re.search(r'\bshort(?:er)?\b|\bconcise\b|\bbrief(?:er)?\b|\bfewer words\b', mid)
             else 'formal' if re.search(r'\bprofessional\b|\bformal\b|\bbusiness\b', mid)
             else 'polite' if re.search(r'\bpolite\b|\bnicer\b|\bkind(?:er)?\b|\bsofter\b|\bless rude\b|\bfriendl(?:y|ier)\b', mid)
             else 'casual' if re.search(r'\bcasual(?:ly)?\b|\binformal(?:ly)?\b|\brelaxed\b|\bless formal\b|\bchill\b', mid)
             else 'plain' if verb == 'simplify' or re.search(r'\bsimpl(?:e|er|y)\b|\bplain\b|\beasier\b', mid)
             else None)
    if style is None:
        return None
    body = body.strip().strip('"“”\'').strip()
    if len(body.split()) < 3 or len(body) > 1500:
        return None
    changes = []
    t = _apply(body, COMMON, changes, 'fixed missing apostrophes and capitals')
    if style == 'formal':
        t = _apply(t, FORMAL, changes)
        t = re.sub(r',\s*(please be on time|please\b)', lambda x: '. ' + x[1][0].upper() + x[1][1:], t)
        t = _apply(t, EXPAND, changes, 'wrote out contractions (do not, it is)')
    elif style == 'polite':
        t = re.sub(r'(?i)\b(?:right now|now|immediately|asap)\b', 'when you have a moment', t)
        if t != body and 'when you have a moment' in t:
            changes.append('"now" -> "when you have a moment"')
        t = _apply(t, [(r'(?i)^give me\b', 'Could I please have'), (r'(?i)^i want\b', 'I would like'), (r'(?i)^you need to\b', 'Could you please'),
                       (r'(?i)^can you\b', 'Could you please')], changes)
        lead = POLITE_LEAD.match(t)
        if lead:
            t = 'Could you please ' + t[0].lower() + t[1:]
            changes.append('turned the order into a request ("Could you please ...")')
        t = t.rstrip(' .!')
        if t.lower().startswith('could'):
            t += '?'
        t = _sentence_case(t) + ' Thank you!'
        changes.append('added a thank-you')
    elif style == 'casual':
        t = _apply(t, CASUAL, changes)
        t = _apply(t, CONTRACT, changes, 'used contractions (we\'re, it\'s)')
    elif style == 'short':
        t = _apply(t, SHORT, changes)
        t = re.sub(r'\s{2,}', ' ', t)
    elif style == 'plain':
        t = _apply(t, PLAIN, changes)
    t = _sentence_case(re.sub(r'\s+([,.!?])', r'\1', re.sub(r'\s{2,}', ' ', t)))
    if _clean(t.lower()) == _clean(body.lower()) or not changes:
        return out(f'That is already {"concise" if style == "short" else "fine for that tone"}; I could not find anything to change '
                   'without changing the meaning:\n\n> ' + body, 'chat/task-rewrite-unchanged')
    label = dict(formal='a more professional version', polite='a more polite version', casual='a more casual version',
                 short='a shorter version', plain='a simpler version')[style]
    extra = ''
    if style == 'short':
        extra = f' ({len(body.split())} words -> {len(t.split())})'
    lines = '\n'.join('- ' + c for c in dict.fromkeys(changes))
    return out(f'Here is {label}{extra}:\n\n> {t}\n\nWhat I changed:\n{lines}', f'chat/task-rewrite-{style}',
               'Rewritten by phrase and contraction rules (chat_tasks.py).')


# ============================================================================================= 2. days until

MONTHS = {m: i for i, m in enumerate(['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september',
                                      'october', 'november', 'december'], 1)}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
MONTHS['sept'] = 9
DAYS_Q = re.compile(r"(?i)^\s*(?:how many|how much)\s+(?P<unit>days|weeks|sleeps|months)\s+(?:are there\s+|is it\s+|are left\s+|left\s+|do we have\s+)?"
                    r"(?P<dir>until|till|til|to|before|since|from)\s+(?P<what>.+?)\s*\??\s*$|^\s*how long (?:is it )?(?P<dir2>until|till|since|before)\s+(?P<what2>.+?)\s*\??\s*$"
                    r"|^\s*(?P<what3>.+?)\s+is in how many days\s*\??\s*$")


def _easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return _dt.date(y, month, day)


def _nth_weekday(y, month, weekday, n):
    d = _dt.date(y, month, 1)
    d += _dt.timedelta(days=(weekday - d.weekday()) % 7)
    return d + _dt.timedelta(weeks=n - 1)


HOLIDAYS = [
    (r"christmas eve", 'Christmas Eve', lambda y: _dt.date(y, 12, 24)),
    (r"(?:christmas|xmas)(?: day)?", 'Christmas', lambda y: _dt.date(y, 12, 25)),
    (r"new year'?s eve", "New Year's Eve", lambda y: _dt.date(y, 12, 31)),
    (r"(?:the )?new year(?:'?s)?(?: day)?", "New Year's Day", lambda y: _dt.date(y, 1, 1)),
    (r"halloween", 'Halloween', lambda y: _dt.date(y, 10, 31)),
    (r"valentine'?s(?: day)?", "Valentine's Day", lambda y: _dt.date(y, 2, 14)),
    (r"(?:st\.? |saint )?patrick'?s day", "St Patrick's Day", lambda y: _dt.date(y, 3, 17)),
    (r"(?:the )?(?:fourth|4th) of july|independence day", 'Independence Day (US)', lambda y: _dt.date(y, 7, 4)),
    (r"easter(?: sunday)?", 'Easter Sunday', _easter),
    (r"(?:us |american )?thanksgiving", 'Thanksgiving (US)', lambda y: _nth_weekday(y, 11, 3, 4)),
    (r"(?:the )?summer solstice", 'the summer solstice (northern hemisphere, usually 20 or 21 June)', lambda y: _dt.date(y, 6, 21)),
    (r"(?:the )?winter solstice", 'the winter solstice (northern hemisphere, usually 21 or 22 December)', lambda y: _dt.date(y, 12, 21)),
]


def _parse_date(what, today):
    w = what.lower().strip().strip('.').strip()
    w = re.sub(r'^(?:the\s+)', '', w)
    for pat, name, fn in HOLIDAYS:
        if re.fullmatch(pat, w):
            return name, fn, True
    m = (re.fullmatch(r'(?P<d>\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m>[a-z]+)\.?(?:,?\s+(?P<y>\d{4}))?', w)
         or re.fullmatch(r'(?P<m>[a-z]+)\.?\s+(?P<d>\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(?P<y>\d{4}))?', w))
    if m and m['m'] in MONTHS:
        mon, day = MONTHS[m['m']], int(m['d'])
        try:
            _dt.date(2000, mon, day)
        except ValueError:
            return None
        if m['y']:
            y = int(m['y'])
            return None, (lambda _y, y=y: _dt.date(y, mon, day)), False
        return None, (lambda y: _dt.date(y, mon, day)), True
    m = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})', w)
    if m:
        try:
            d = _dt.date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
        return None, (lambda _y, d=d: d), False
    return None


def _fmt_date(d):
    return f'{d:%A}, {d.day} {d:%B %Y}'


def days_until(text, messages):
    m = DAYS_Q.match(text)
    if not m:
        return None
    unit = (m['unit'] or 'days').lower()
    direction = (m['dir'] or m['dir2'] or 'until').lower()
    what = m['what'] or m['what2'] or m['what3']
    today = _today()
    parsed = _parse_date(what, today)
    if not parsed:
        return None
    name, fn, yearly = parsed
    since = direction in ('since', 'from')
    target = fn(today.year)
    if yearly:
        if since and target > today:
            target = fn(today.year - 1)
        elif not since and target < today:
            target = fn(today.year + 1)
    n = (today - target).days if since else (target - today).days
    label = name or _fmt_date(target)
    when = _fmt_date(target)
    if n == 0:
        return out(f'{label} is **today** ({when})!', 'chat/task-days-until', 'Counted from today\'s date (checked by date arithmetic).')
    if n < 0:
        return out(f'{label} ({when}) was {-n} days ago.' if not since else f'{label} ({when}) is still {-n} days away.',
                   'chat/task-days-until', 'Counted from today\'s date (checked by date arithmetic).')
    if unit == 'weeks':
        main = f'**{n // 7} weeks and {n % 7} days**' if n % 7 else f'**{n // 7} weeks**'
        main += f' ({n} days)'
    elif unit == 'sleeps':
        main = f'**{n} sleeps**'
    elif unit == 'months':
        months = (target.year - today.year) * 12 + target.month - today.month - (target.day < today.day)
        main = f'**about {months} months** ({n} days)' if not since else f'**{n} days**'
    else:
        main = f'**{n} day{"s" if n != 1 else ""}**'
        if n >= 14:
            main += f' (about {n // 7} weeks and {n % 7} days)' if n % 7 else f' ({n // 7} weeks)'
    head = f'{main} since {label}' if since else f'{main} until {label}'
    if name:
        head += f' ({when})'
    return out(f'{head}, counting from today, {_fmt_date(today)}.', 'chat/task-days-until',
               'Counted from today\'s date (checked by date arithmetic).', [f'today = {today.isoformat()}', f'target = {target.isoformat()}', f'difference = {n} days'])


# ============================================================================================= 3. SQL

SQL_ASK = re.compile(r'(?i)\b(?:sql|query)\b')
ENTITY = {'customer', 'user', 'product', 'category', 'author', 'department', 'store', 'employee', 'order', 'student', 'course',
          'supplier', 'account', 'post', 'team', 'city', 'shop', 'client', 'manager', 'book', 'movie', 'project'}
SQL_SHAPES = [
    ('newest', re.compile(r'(?i)\b(?:the\s+)?(?P<n>\d+|' + '|'.join(k for k in WORD_NUM if ' ' not in k) + r')?\s*(?P<ord>newest|latest|most recent|oldest|last|first|earliest)\s+(?P<table>[a-z_]+)')),
    ('count_per', re.compile(r'(?i)\bcount(?:s|ing)?\s+(?:of\s+)?(?:the\s+|all\s+)?(?:number of\s+)?(?P<table>[a-z_]+)\s+(?:per|by|for each|for every|grouped by|in each)\s+(?P<group>[a-z_]+)')),
    ('count_per', re.compile(r'(?i)\b(?:number|how many) of\s+(?P<table>[a-z_]+)\s+(?:per|by|for each|each)\s+(?P<group>[a-z_]+)')),
    ('agg_per', re.compile(r'(?i)\b(?P<agg>total|sum|average|avg|mean|max(?:imum)?|min(?:imum)?)\s+(?:of\s+)?(?:the\s+)?(?P<col>[a-z_]+)\s+(?:of|from|in)\s+(?:the\s+|all\s+)?(?P<table>[a-z_]+)\s+(?:per|by|for each|grouped by)\s+(?P<group>[a-z_]+)')),
    ('agg', re.compile(r'(?i)\b(?P<agg>total|sum|average|avg|mean|max(?:imum)?|min(?:imum)?)\s+(?:of\s+)?(?:the\s+)?(?P<col>[a-z_]+)\s+(?:of|from|in)\s+(?:the\s+|all\s+)?(?P<table>[a-z_]+)\s*$')),
    ('count', re.compile(r'(?i)\bcount\s+(?:the\s+|all\s+)?(?:number of\s+)?(?P<table>[a-z_]+)\s*$')),
    ('dupes', re.compile(r'(?i)\bduplicates?\s+(?P<col>[a-z_]+?)s?\s+(?:in|from)\s+(?:the\s+)?(?P<table>[a-z_]+)|\bduplicate\s+(?P<col2>[a-z_]+?)s?\s*$')),
    ('cmp', re.compile(r'(?i)\b(?:all\s+|the\s+)?(?P<table>[a-z_]+)\s+(?:that (?:are|cost)\s+|which (?:are|cost)\s+|costing\s+|priced\s+)?(?P<cmp>cheaper than|less than|under|below|more expensive than|more than|over|above|greater than|older than|younger than)\s+\$?(?P<v>\d+(?:\.\d+)?)')),
    ('where_from', re.compile(r'(?i)\b(?:all\s+|the\s+)?(?P<table>[a-z_]+)\s+(?:from|in|who live in|based in|located in)\s+(?P<val>(?-i:[A-Z])[\w ]+?)\s*$')),
    ('all', re.compile(r'(?i)\b(?:get|select|show|list|fetch|return|find)\s+(?:all|every)\s+(?P<table>[a-z_]+)\s*$')),
]


def _table(word):
    w = word.lower()
    if w.endswith('ies') or w.endswith('s'):
        return w
    if w.endswith('y') and w[-2:-1] not in 'aeiou':
        return w[:-1] + 'ies'
    return w + 's'


def _singular(word):
    w = word.lower()
    return w[:-3] + 'y' if w.endswith('ies') else w[:-1] if w.endswith('s') and not w.endswith('ss') else w


def _group_col(g):
    s = _singular(g)
    return s + '_id' if s in ENTITY else s


def _sql_check(sql, table, cols):
    con = sqlite3.connect(':memory:')
    try:
        con.execute(f'CREATE TABLE {table} (id INTEGER PRIMARY KEY, ' + ', '.join(f'{c} NUMERIC' for c in cols if c != 'id') + ')')
        con.execute(sql.replace('\n', ' ').rstrip(';'))
        return True
    except sqlite3.Error:
        return False
    finally:
        con.close()


def sql(text, messages):
    if not SQL_ASK.search(text) or len(text) > 220:
        return None
    if not re.search(r'(?i)\b(?:write|give|create|show|need|make|get|find|select|list|count|sql (?:to|for|that)|query (?:to|for|that)|how (?:do|can|would) i)\b', text):
        return None
    body = re.sub(r'(?i)^.*?\b(?:sql|query)\b\s*(?:query\s*)?(?:to|for|that|which)?\s*', '', text).strip(' ?.!')
    body = re.sub(r'(?i)^(?:get|find|select|show|list|fetch|return|gives?|shows?)\s+(?=(?:the|\d|one|two|three|four|five|six|seven|eight|nine|ten|newest|latest|most|oldest|first|last|earliest)\b)', '', body)
    body = re.sub(r'(?i)^(?:get|find|select|show|list|fetch|return|gives?|shows?)\s+(?=all\b)', '', body)
    for kind, pat in SQL_SHAPES:
        m = pat.search(body)
        if not m:
            continue
        g = m.groupdict()
        table = _table(g.get('table') or 'users') if kind != 'dupes' else _table(g.get('table') or 'users')
        if table in ('alls', 'thes', 'rows', 'records', 'entries', 'datas') and kind not in ('dupes',):
            table = 'items'
        assumes, cols = [], []
        if kind == 'newest':
            n = _int(g['n']) or (1 if not g['n'] and g['ord'] in ('newest', 'latest', 'oldest', 'last', 'first', 'earliest') and re.search(r'(?i)\bthe\s+(?:newest|latest|oldest|last|first|earliest)\s+[a-z_]+?(?<!s)\b', body) else 10)
            desc = g['ord'].lower() in ('newest', 'latest', 'most recent', 'last')
            query = f'SELECT *\nFROM {table}\nORDER BY created_at {"DESC" if desc else "ASC"}\nLIMIT {n};'
            cols, assumes = ['created_at'], [f'a `created_at` date/time column on `{table}`']
            say = f'the {n} {"newest" if desc else "oldest"} rows of `{table}`'
        elif kind == 'count_per':
            col = _group_col(g['group'])
            query = f'SELECT {col}, COUNT(*) AS {_singular(table)}_count\nFROM {table}\nGROUP BY {col}\nORDER BY {_singular(table)}_count DESC;'
            cols, assumes = [col], [f'a `{col}` column on `{table}`']
            say = f'how many `{table}` each `{col}` has, largest first'
        elif kind in ('agg_per', 'agg'):
            fn = {'total': 'SUM', 'sum': 'SUM', 'average': 'AVG', 'avg': 'AVG', 'mean': 'AVG'}.get(g['agg'].lower(), 'MAX' if g['agg'].lower().startswith('max') else 'MIN')
            col = _singular(g['col']) if g['col'].lower() not in ('sales', 'orders', 'items') else 'amount'
            if kind == 'agg_per':
                gc = _group_col(g['group'])
                query = f'SELECT {gc}, {fn}({col}) AS {fn.lower()}_{col}\nFROM {table}\nGROUP BY {gc};'
                cols, say = [col, gc], f'the {g["agg"].lower()} `{col}` for each `{gc}`'
            else:
                query = f'SELECT {fn}({col}) AS {fn.lower()}_{col}\nFROM {table};'
                cols, say = [col], f'the {g["agg"].lower()} `{col}` over all `{table}`'
            assumes = [f'a `{col}` column on `{table}`']
        elif kind == 'count':
            query = f'SELECT COUNT(*) AS {_singular(table)}_count\nFROM {table};'
            say = f'the number of rows in `{table}`'
        elif kind == 'cmp':
            c = g['cmp'].lower()
            col = 'age' if c in ('older than', 'younger than') else 'price'
            op = '<' if c in ('cheaper than', 'less than', 'under', 'below', 'younger than') else '>'
            if c in ('more than', 'less than', 'over', 'under', 'above', 'below', 'greater than') and table in ('users', 'people', 'persons', 'customers', 'employees', 'students'):
                return None   # "users over 30": age? orders? spend? too ambiguous
            query = f'SELECT *\nFROM {table}\nWHERE {col} {op} {g["v"]};'
            cols, assumes = [col], [f'a `{col}` column on `{table}`']
            say = f'every row of `{table}` whose `{col}` is {"below" if op == "<" else "above"} {g["v"]}'
        elif kind == 'where_from':
            val = g['val'].strip()
            query = f"SELECT *\nFROM {table}\nWHERE country = '{val}';"
            cols, assumes = ['country'], [f'a `country` column on `{table}` (use `city` if {val} is a city)']
            say = f'every row of `{table}` from {val}'
        elif kind == 'dupes':
            col = _singular(g.get('col') or g.get('col2') or 'email')
            if not g.get('table'):
                table = 'users'
            query = f'SELECT {col}, COUNT(*) AS copies\nFROM {table}\nGROUP BY {col}\nHAVING COUNT(*) > 1;'
            cols, assumes = [col], [f'a `{col}` column on `{table}`']
            say = f'every `{col}` that appears more than once in `{table}`'
        elif kind == 'all':
            query = f'SELECT *\nFROM {table};'
            say = f'every row of `{table}`'
        else:
            continue
        if not _sql_check(query, table, cols):
            return None
        note = 'Assumes ' + (' and '.join([f'{"an" if table[0] in "aeiou" else "a"} `{table}` table'] + assumes)) + '; rename them to match your schema.'
        if 'LIMIT' in query:
            note += ' In SQL Server, use `SELECT TOP n` instead of `LIMIT`.'
        return out(f'```sql\n{query}\n```\n\nThis returns {say}. {note}\n\n(I ran it in SQLite on an empty sample table to check that it is valid.)',
                   'chat/task-sql', 'SQL built from the request\'s shape and checked by running it in SQLite (chat_tasks.py).')
    return None


# ============================================================================================= 4. what does this code do?

CODE_Q = [re.compile(r'(?is)^\s*(?:what does|what will|what would|explain|can you explain)\s+(?:this|the following|this python|the python)\s*(?:code|line|snippet|expression|python)?\s*(?:do|return|print|output|mean|evaluate to)?\s*[?:]\s*`*(?P<code>.+?)`*\s*$'),
          re.compile(r'(?is)^\s*(?:what does|what will|what would)\s+`?(?P<code>[^`]+?)`?\s+(?:do|return|print|output|give|evaluate to|produce)(?:\s+in python)?\s*\??\s*$'),
          re.compile(r'(?is)^\s*what(?: is|\'s) the (?:output|result|value) of\s+`?(?P<code>[^`]+?)`?(?:\s+in python)?\s*\??\s*$')]
SAFE_FUNCS = {'len', 'sum', 'min', 'max', 'sorted', 'reversed', 'list', 'tuple', 'set', 'dict', 'str', 'int', 'float', 'abs', 'round',
              'range', 'enumerate', 'zip', 'map', 'filter', 'any', 'all', 'bool', 'chr', 'ord', 'print', 'type', 'divmod', 'pow'}
SAFE_METHODS = {'upper', 'lower', 'title', 'capitalize', 'strip', 'lstrip', 'rstrip', 'split', 'join', 'replace', 'count', 'find',
                'index', 'startswith', 'endswith', 'isdigit', 'isalpha', 'isupper', 'islower', 'format', 'keys', 'values', 'items',
                'get', 'swapcase', 'zfill', 'center', 'ljust', 'rjust'}
DESCRIBE_FN = {'len': 'the length of', 'sum': 'the sum of', 'min': 'the smallest of', 'max': 'the largest of', 'sorted': 'a sorted list of',
               'reversed': 'the items in reverse order of', 'list': 'a list of', 'set': 'the set (no duplicates) of', 'tuple': 'a tuple of',
               'str': 'the text form of', 'int': 'the whole number from', 'float': 'the decimal number from', 'abs': 'the absolute value of',
               'round': 'the rounded value of', 'any': 'whether any is true among', 'all': 'whether all are true among', 'print': 'prints',
               'enumerate': 'index-item pairs of', 'zip': 'pairs taken side by side from', 'bool': 'the truth value of', 'type': 'the type of',
               'ord': 'the character code of', 'chr': 'the character with code'}
DESCRIBE_METHOD = {'upper': 'in upper case', 'lower': 'in lower case', 'title': 'with each word capitalised', 'capitalize': 'with the first letter capitalised',
                   'strip': 'with spaces trimmed from both ends', 'split': 'split into a list of words', 'replace': 'with a replacement made',
                   'count': 'counted', 'join': 'joined into one string', 'startswith': 'checked for how it starts', 'endswith': 'checked for how it ends',
                   'find': 'searched (position of the first match, or -1)', 'isdigit': 'checked for being all digits'}


class _Unsafe(Exception):
    pass


def _check_tree(tree):
    bound = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.comprehension):
            for t in ast.walk(node.target):
                if isinstance(t, ast.Name):
                    bound.add(t.id)
        if isinstance(node, ast.Lambda):
            for a in node.args.args:
                bound.add(a.arg)
    for node in ast.walk(tree):
        ok = isinstance(node, (ast.Expression, ast.Constant, ast.Name, ast.Load, ast.Store, ast.BinOp, ast.UnaryOp, ast.BoolOp,
                               ast.Compare, ast.IfExp, ast.List, ast.Tuple, ast.Set, ast.Dict, ast.ListComp, ast.SetComp, ast.DictComp,
                               ast.GeneratorExp, ast.comprehension, ast.Call, ast.Attribute, ast.Subscript, ast.Slice, ast.keyword,
                               ast.Lambda, ast.arguments, ast.arg, ast.JoinedStr, ast.FormattedValue, ast.operator, ast.unaryop,
                               ast.boolop, ast.cmpop, ast.expr_context))
        if not ok:
            raise _Unsafe(type(node).__name__)
        if isinstance(node, ast.Name) and node.id not in bound and node.id not in SAFE_FUNCS and node.id not in ('True', 'False', 'None'):
            raise _Unsafe('name ' + node.id)
        if isinstance(node, ast.Attribute) and (node.attr.startswith('_') or node.attr not in SAFE_METHODS):
            raise _Unsafe('attr ' + node.attr)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and abs(node.value) > 10 ** 6:
            raise _Unsafe('big number')
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) > 200:
            raise _Unsafe('long string')
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Pow, ast.Mult, ast.LShift)):
            if isinstance(node.op, (ast.Pow, ast.LShift)) and not (isinstance(node.right, ast.Constant) and isinstance(node.right.value, int) and abs(node.right.value) <= 64):
                raise _Unsafe('pow')
            if isinstance(node.op, ast.Mult):
                sides = (node.left, node.right)
                consts = [x.value for x in sides if isinstance(x, ast.Constant) and isinstance(x.value, int)]
                if not consts and not all(isinstance(x, (ast.Name, ast.Constant, ast.BinOp, ast.Call)) for x in sides):
                    raise _Unsafe('sequence times sequence')
                if any(c > 1000 for c in consts) and any(not isinstance(x, ast.Constant) or isinstance(x.value, str) for x in sides):
                    raise _Unsafe('big repetition')
    return bound


def _run(code):
    tree = ast.parse(code, mode='eval')
    _check_tree(tree)
    printed = []
    env = {name: __builtins__[name] if isinstance(__builtins__, dict) else getattr(__builtins__, name) for name in SAFE_FUNCS if name != 'print'}
    real_range = env['range']

    def safe_range(*a):
        r = real_range(*a)
        if len(r) > 100000:
            raise _Unsafe('range too large')
        return r
    env['range'] = safe_range
    env['print'] = lambda *a, **k: printed.append(' '.join(str(x) for x in a))
    budget = [0]

    def tracer(frame, event, arg):          # an opcode budget, so a nested loop cannot hang the chat
        frame.f_trace_opcodes = True
        budget[0] += 1
        if budget[0] > 300000:
            raise _Unsafe('too long')
        return tracer
    import sys
    old = sys.gettrace()
    sys.settrace(tracer)
    try:
        value = eval(compile(tree, '<cael>', 'eval'), {'__builtins__': {}}, env)
    finally:
        sys.settrace(old)
    if isinstance(value, (map, filter, zip, enumerate, reversed, type(x for x in ()))):
        value = ('lazy', list(value)[:50])
    return tree, value, printed


def _src(node):
    return ast.unparse(node)


def _range_desc(node):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'range':
        try:
            vals = list(eval(compile(ast.Expression(node), '<r>', 'eval'), {'__builtins__': {}}, {'range': range}))
        except Exception:
            return f'`{_src(node)}`'
        if not vals:
            return f'`{_src(node)}` (which is empty)'
        shown = ', '.join(map(str, vals)) if len(vals) <= 6 else f'{vals[0]}, {vals[1]}, ... {vals[-1]}'
        return f'`{_src(node)}` ({shown})'
    return f'`{_src(node)}`'


def _cond_desc(cond, var):
    s = _src(cond).replace(' ', '')
    if re.fullmatch(rf'{var}%2==0', s):
        return f'`{var}` is even'
    if re.fullmatch(rf'{var}%2(?:==1|!=0)', s):
        return f'`{var}` is odd'
    return f'`{_src(cond)}` is true'


def _comp_desc(node):
    gen = node.generators[0]
    var = _src(gen.target)
    where = ''.join(f', keeping only items where {_cond_desc(c, var)}' for c in gen.ifs)
    loops = f'for each `{var}` in {_range_desc(gen.iter)}{where}'
    if isinstance(node, ast.DictComp):
        return f'builds a dictionary mapping `{_src(node.key)}` to `{_src(node.value)}` {loops}'
    kind = {ast.ListComp: 'a list', ast.SetComp: 'a set', ast.GeneratorExp: 'a sequence'}[type(node)]
    elt = _src(node.elt)
    what = f'`{elt}`' if elt != var else f'`{var}` itself'
    return f'builds {kind} of {what}, {loops}'


def _describe(tree):
    node = tree.body
    if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
        return 'It ' + _comp_desc(node) + '.'
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in DESCRIBE_FN:
        fn = node.func.id
        if node.args and isinstance(node.args[0], (ast.ListComp, ast.GeneratorExp, ast.SetComp)):
            inner = re.sub(r'^builds (?:a sequence|a list|a set) of ', '', _comp_desc(node.args[0]))
            verb = {'sum': 'adds up', 'min': 'finds the smallest', 'max': 'finds the largest', 'len': 'counts', 'any': 'checks whether any is true:',
                    'all': 'checks whether all are true:', 'sorted': 'sorts', 'list': 'collects into a list', 'set': 'collects the distinct values of',
                    'tuple': 'collects into a tuple'}.get(fn, 'uses')
            return f'It {verb} {inner}.'
        key = next((k.value for k in node.keywords if k.arg == 'key'), None)
        if fn in ('sorted', 'min', 'max') and key is not None and node.args:
            by = 'length' if _src(key) == 'len' else f'the value of `{_src(key)}` for each item'
            if fn == 'sorted':
                rev = any(k.arg == 'reverse' for k in node.keywords)
                return f'It sorts `{_src(node.args[0])}` by {by}, {"largest" if rev else "smallest"} first.'
            return f'It finds the {"largest" if fn == "max" else "smallest"} item of `{_src(node.args[0])}` by {by}.'
        if fn == 'sorted' and any(k.arg == 'reverse' for k in node.keywords):
            return f'It sorts `{_src(node.args[0])}` in reverse (largest first).' if node.args else None
        args = ', '.join(_src(a) for a in node.args)
        if fn == 'print':
            return f'It prints `{args}`.'
        if fn == 'range':
            return f'It makes the numbers {_range_desc(node)}.'
        return f'It gives {DESCRIBE_FN[fn]} `{args}`.'
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        m = node.func.attr
        return f'It calls the `.{m}()` method on `{_src(node.func.value)}`' + (f', giving it {DESCRIBE_METHOD[m]}.' if m in DESCRIBE_METHOD else '.')
    if isinstance(node, ast.Subscript):
        if isinstance(node.slice, ast.Slice):
            s = node.slice
            if s.step is not None and _src(s.step) == '-1' and s.lower is None and s.upper is None:
                return f'It reverses `{_src(node.value)}` with the slice `[::-1]`.'
            return f'It takes a slice of `{_src(node.value)}`: from index {_src(s.lower) if s.lower else "the start"} up to (not including) {_src(s.upper) if s.upper else "the end"}' + (f', every {_src(s.step)}th item' if s.step else '') + '.'
        return f'It looks up index/key `{_src(node.slice)}` in `{_src(node.value)}` (indexes start at 0).'
    if isinstance(node, ast.BinOp):
        ops = {ast.Add: 'adds', ast.Sub: 'subtracts', ast.Mult: 'multiplies', ast.Div: 'divides (always giving a float)',
               ast.FloorDiv: 'divides and rounds down (floor division)', ast.Mod: 'takes the remainder (modulo)', ast.Pow: 'raises to a power'}
        return f'It {ops.get(type(node.op), "combines")}: `{_src(node)}`.'
    if isinstance(node, ast.Compare):
        return f'It compares the values and gives True or False: `{_src(node)}`.'
    if isinstance(node, ast.IfExp):
        return f'It is a conditional expression: `{_src(node.body)}` if `{_src(node.test)}` is true, otherwise `{_src(node.orelse)}`.'
    if isinstance(node, ast.Lambda):
        return None
    return None


def code_explain(text, messages):
    for pat in CODE_Q:
        m = pat.match(text.strip())
        if not m:
            continue
        code = m['code'].strip().strip('`').strip()
        code = re.sub(r'(?i)^python\s*:?\s*', '', code)
        if not re.search(r'[\[\](){}+\-*/%<>=.]', code) or len(code) > 300:
            return None
        try:
            tree, value, printed = _run(code)
        except (SyntaxError, _Unsafe, ValueError, TypeError, ZeroDivisionError, IndexError, KeyError, AttributeError, OverflowError, MemoryError) as e:
            if isinstance(e, (ZeroDivisionError, IndexError, KeyError, TypeError)):
                try:
                    ast.parse(code, mode='eval')
                except SyntaxError:
                    return None
                return out(f'Running `{code}` raises **{type(e).__name__}**: {e}.', 'chat/task-code-explain',
                           'Run in a restricted Python evaluator (checked).')
            return None
        desc = _describe(tree)
        if desc is None:
            return None
        if printed:
            result = 'Output:\n```\n' + '\n'.join(printed) + '\n```'
        elif isinstance(value, tuple) and len(value) == 2 and value[0] == 'lazy':
            result = f'It gives a lazy iterator; turned into a list it is `{value[1]!r}`'
        else:
            r = repr(value)
            result = f'Result: `{r if len(r) < 300 else r[:300] + " ..."}`'
        return out(f'{desc}\n\n{result}\n\n(I ran it in a restricted Python evaluator to check.)', 'chat/task-code-explain',
                   'Explained from the syntax tree and run in a restricted Python evaluator (checked).')
    return None


# ============================================================================================= 5. "tell me more about the second one"

ORD = {'first': 1, '1st': 1, 'second': 2, '2nd': 2, 'third': 3, '3rd': 3, 'fourth': 4, '4th': 4, 'fifth': 5, '5th': 5,
       'sixth': 6, '6th': 6, 'seventh': 7, '7th': 7, 'last': -1}
ITEM_Q = re.compile(r'(?i)^\s*(?:ok(?:ay)?,?\s+|and\s+|so\s+)?(?:can you |could you |please )?(?:tell me (?:more|a bit more)(?: about)?|explain|expand on|more on|'
                    r'elaborate on|more about|go deeper (?:on|into)|say more about|what do you mean by|what about|details on)\s+'
                    r'(?:the\s+)?(?:(?P<ord>first|second|third|fourth|fifth|sixth|seventh|last|1st|2nd|3rd|4th|5th|6th|7th)(?:\s+(?:one|tip|point|idea|item|step|option|suggestion|day))?'
                    r'|(?:number|no\.?|#|tip|point|step|item|option|idea|day)\s*(?P<num>\d+))\s*(?:one\s*)?(?:please)?\s*[.?!]*\s*$')


def _items(reply):
    items = []
    for line in reply.splitlines():
        m = re.match(r'^\s*(?:\d+[.)]|[-*•])\s+(.+)$', line)
        if m:
            items.append(m[1].strip())
    return items


def list_followup(text, messages):
    m = ITEM_Q.match(text)
    if not m:
        return None
    items = _items(_last_assistant(messages))
    if not items:
        return None
    k = ORD.get((m['ord'] or '').lower()) or int(m['num'] or 0)
    if k == 0 or k > len(items):
        return out(f'My last reply only had {len(items)} item{"s" if len(items) != 1 else ""}. Which one did you mean?', 'chat/task-item-missing')
    item = items[k - 1] if k > 0 else items[-1]
    plain = re.sub(r'\*\*', '', item)
    title = re.split(r'[.:]\s', plain, maxsplit=1)[0].strip(' .:')
    from . import chat_kb2
    for _, (pat, tips) in list(KB.TIPS.items()) + list(chat_kb2.TIPS_MORE.items()):
        for tip, more in tips:
            if tip.lower() in plain.lower() or title.lower() == tip.lower():
                return out(f'**{tip}.** {more}', 'chat/task-item-more')
    low = title.lower()
    for key, simple in KB.SIMPLE.items():
        if re.search(rf'\b{re.escape(key)}\b', low):
            return out(simple, 'chat/task-item-more')
    which = {1: 'first', 2: 'second', 3: 'third', 4: 'fourth', 5: 'fifth', 6: 'sixth', 7: 'seventh'}.get(k if k > 0 else len(items), 'last')
    return out(f'The {which} one was: **{title}**.\n\n{plain if plain != title else ""}\n\nI don\'t have more written down about it than that. '
               'Ask me something specific about it and I\'ll try.'.replace('\n\n\n\n', '\n\n'), 'chat/task-item-restated')


# ============================================================================================= 6. tips

TIPS_Q = re.compile(r'(?i)^\s*(?:please\s+)?(?:can you\s+|could you\s+)?(?:give me|share|list|suggest|what are|tell me|i need|i want|any|some|got any)?\s*'
                    r'(?:some\s+|a few\s+|the\s+|your\s+)?(?:(?P<n>\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\s+)?'
                    r'(?:good\s+|quick\s+|simple\s+|easy\s+|useful\s+|practical\s+|top\s+|best\s+|great\s+)*'
                    r'(?:tips|ways|tricks|ideas|strategies|suggestions|pieces of advice|advice)\s+(?:to|for|on|about|how to|that help(?: me)?)\s+'
                    r'(?:(?:help me|me|my|a|an|the|better|how to)\s+)*(?P<topic>.+?)\s*[.?!]*\s*$')


TIP_LABEL = {'job interview': 'for a job interview', 'study': 'for studying', 'productivity': 'to be more productive',
             'stress': 'for handling stress', 'public speaking': 'for public speaking', 'healthy eating': 'for eating more healthily',
             'pack for travel': 'for packing'}


def tips(text, messages):
    m = TIPS_Q.match(text)
    if not m:
        return None
    topic = m['topic'].lower()
    for name, (pat, entries) in KB.TIPS.items():
        if re.fullmatch(rf'(?:.{{0,25}}\b)?(?:{pat})(?:\b.{{0,25}})?', topic):
            n = _int(m['n']) or 5
            n = max(1, min(n, len(entries)))
            body = '\n'.join(f'{i}. **{t}.** {more.split(". ")[0].rstrip(".")}.' for i, (t, more) in enumerate(entries[:n], 1))
            head = f'Here {"is" if n == 1 else "are"} {n} tip{"s" if n != 1 else ""} {TIP_LABEL.get(name, "to " + name)}:'
            extra = f' (I have {len(entries)} written down; ask for more.)' if _int(m['n']) and _int(m['n']) > len(entries) else ''
            return out(f'{head}{extra}\n\n{body}\n\nWant more detail on any of them?', 'chat/task-tips')
    return None


# ============================================================================================= 7. short factual lists

LIST_Q = re.compile(r'(?i)^\s*(?:please\s+|can you\s+|could you\s+)?(?P<verb>list|name|give me|tell me|what are|which are|show me)\s+'
                    r'(?:(?P<n>\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\s+)?(?:of\s+)?(?:the\s+)?(?:some\s+|a few\s+|all\s+(?:the\s+)?)?'
                    r'(?:examples of\s+)?(?:types of\s+|kinds of\s+)?(?P<what>.+?)\s*[.?!]*\s*$')
CLOSED = {'planets', 'continents', 'oceans', 'primary colours', 'noble gases', 'days of the week', 'months of the year',
          'colours of the rainbow', 'Seven Wonders of the Ancient World'}


def short_list(text, messages):
    m = LIST_Q.match(text)
    if not m:
        return None
    what = m['what'].lower().strip()
    n = _int(m['n'])
    for pat, label, items in KB.LISTS:
        if re.fullmatch(rf'(?:{pat})', what):
            closed = any(label.startswith(c) for c in CLOSED)
            if m['verb'].lower() in ('what are', 'which are') and not closed:
                return None
            if not n and not closed and m['verb'].lower() not in ('list', 'name', 'give me'):
                return None
            k = min(n or (len(items) if closed else 5), len(items))
            body = '\n'.join(f'{i}. {x}' for i, x in enumerate(items[:k], 1))
            note = f'\n\n(There are only {len(items)}.)' if n and n > len(items) and closed else ''
            head = (f'The {len(items)} {label}:' if k == len(items) and closed else f'{k} {label}:')
            return out(f'{head}\n\n{body}{note}', 'chat/task-list')
    return None


# ============================================================================================= 8. comparisons

ALIASES = {
    'python': 'python', 'javascript': 'javascript', 'js': 'javascript', 'cat': 'cats', 'cats': 'cats', 'a cat': 'cats', 'dog': 'dogs',
    'dogs': 'dogs', 'a dog': 'dogs', 'rent': 'rent', 'renting': 'rent', 'rent a house': 'rent', 'rent a home': 'rent',
    'rent an apartment': 'rent', 'buy': 'buy', 'buying': 'buy', 'buy a house': 'buy', 'buy a home': 'buy', 'buy an apartment': 'buy',
    'buying a house': 'buy', 'renting a house': 'rent', 'own': 'buy', 'iphone': 'iphone', 'an iphone': 'iphone', 'ios': 'iphone',
    'android': 'android', 'an android': 'android', 'android phone': 'android', 'an android phone': 'android', 'mac': 'mac', 'a mac': 'mac',
    'macbook': 'mac', 'a macbook': 'mac', 'macos': 'mac', 'windows': 'windows', 'pc': 'windows', 'a pc': 'windows', 'windows pc': 'windows',
    'a windows pc': 'windows', 'windows laptop': 'windows', 'tea': 'tea', 'coffee': 'coffee', 'laptop': 'laptop', 'a laptop': 'laptop',
    'desktop': 'desktop', 'a desktop': 'desktop', 'desktop pc': 'desktop', 'ebook': 'ebook', 'ebooks': 'ebook', 'e-book': 'ebook',
    'e-books': 'ebook', 'kindle': 'ebook', 'a kindle': 'ebook', 'e-reader': 'ebook', 'paper book': 'paper book', 'paper books': 'paper book',
    'physical books': 'paper book', 'physical book': 'paper book', 'printed books': 'paper book', 'real books': 'paper book',
    'gym': 'gym', 'the gym': 'gym', 'going to the gym': 'gym', 'home workout': 'home workout', 'home workouts': 'home workout',
    'working out at home': 'home workout', 'at home': 'home workout', 'city': 'city', 'the city': 'city', 'living in the city': 'city',
    'countryside': 'countryside', 'the countryside': 'countryside', 'the country': 'countryside', 'living in the countryside': 'countryside',
    'ssd': 'ssd', 'an ssd': 'ssd', 'hdd': 'hdd', 'an hdd': 'hdd', 'hard drive': 'hdd', 'a hard drive': 'hdd', 'credit card': 'credit card',
    'a credit card': 'credit card', 'debit card': 'debit card', 'a debit card': 'debit card', 'xbox': 'xbox', 'an xbox': 'xbox',
    'playstation': 'playstation', 'a playstation': 'playstation', 'ps5': 'playstation', 'a ps5': 'playstation',
    'morning': 'morning', 'in the morning': 'morning', 'evening': 'evening', 'in the evening': 'evening', 'at night': 'evening',
    'mornings': 'morning', 'evenings': 'evening', 'netflix': 'netflix', 'disney+': 'disney+', 'disney plus': 'disney+', 'disney': 'disney+',
}
DIFF_ALIASES = {'bacterium': 'bacteria', 'viruses': 'virus', 'a virus': 'virus', 'lists': 'list', 'a list': 'list', 'tuples': 'tuple',
                'a tuple': 'tuple', 'wi-fi': 'wifi', 'crocodiles': 'crocodile', 'alligators': 'alligator', 'frogs': 'frog', 'toads': 'toad',
                'hurricanes': 'hurricane', 'tornadoes': 'tornado', 'tornados': 'tornado', 'stock': 'stocks', 'bond': 'bonds',
                'a compiler': 'compiler', 'an interpreter': 'interpreter', 'introverts': 'introvert', 'extroverts': 'extrovert',
                'artificial intelligence': 'ai', 'ml': 'machine learning', 'memory': 'ram', 'disk space': 'storage', 'the weather': 'weather',
                'the climate': 'climate', 'a crocodile': 'crocodile', 'an alligator': 'alligator', 'a frog': 'frog', 'a toad': 'toad',
                'a hurricane': 'hurricane', 'a tornado': 'tornado', 'it\'s': "it's", 'it is': "it's"}
COMPARE_Q = [
    re.compile(r'(?i)^\s*(?:which is better[,:]?\s+|what\'?s better[,:]?\s+|which (?:one )?should i (?:choose|pick|get)[,:]?\s+)?(?P<a>[\w\- ]{2,30}?)\s+(?:or|vs\.?|versus)\s+(?P<b>[\w\- ]{2,30}?)(?:\s+for\s+(?:a\s+|an\s+)?(?:programming|coding|work|school|university|college|students?|beginners?|gaming|me|travel|a student))?(?:[,:]?\s+(?:which is better|which one|what do you think|first))?\s*\??\s*$'),
    re.compile(r'(?i)^\s*should i\s+(?:learn|get|buy|choose|pick|use|go with|adopt|have|start with|work out|exercise|train)?\s*(?P<a>[\w\- ]{2,30}?)\s+or\s+(?P<b>[\w\- ]{2,30}?)(?:\s+first)?\s*\??\s*$'),
    re.compile(r'(?i)^\s*(?:compare|comparison of|comparing)\s+(?P<a>[\w\-+ ]{2,30}?)\s+(?:and|with|to|vs\.?|versus)\s+(?P<b>[\w\-+ ]{2,30}?)\s*[.?!]*\s*$'),
    re.compile(r'(?i)^\s*is (?:it )?better to\s+(?P<a>[\w\- ]{2,30}?)\s+or\s+(?P<b>[\w\- ]{2,30}?)\s*\??\s*$'),
]
PROS_Q = re.compile(r'(?i)^\s*(?:what are\s+)?(?:the\s+)?(?:some\s+)?(?:pros and cons|advantages and disadvantages|benefits and drawbacks|upsides and downsides)\s+(?:of|to|about|for)\s+(?P<x>.+?)\s*[.?!]*\s*$')
DIFF_Q = [re.compile(r'(?i)^\s*(?:what\'?s|what is|whats|explain)?\s*the difference between\s+(?P<a>.+?)\s+and\s+(?P<b>.+?)\s*[.?!]*\s*$'),
          re.compile(r'(?i)^\s*how (?:is|are|do|does)\s+(?:an?\s+|the\s+)?(?P<a>.+?)\s+(?:different from|differ from)\s+(?:an?\s+|the\s+)?(?P<b>.+?)\s*[.?!]*\s*$'),
          re.compile(r'(?i)^\s*(?P<a>[\w\'\- ]{2,25}?)\s+vs\.?\s+(?P<b>[\w\'\- ]{2,25}?)\s*[.?!]*\s*$')]


def _canon(x, table):
    x = re.sub(r'\s+', ' ', x.lower().strip(' ?.!,"\'')).replace('learning ', '').replace('learn ', '')
    return table.get(x, x)


def compare(text, messages):
    t = text.strip()
    for pat in DIFF_Q:
        m = pat.match(t)
        if m:
            a, b = _canon(m['a'], DIFF_ALIASES), _canon(m['b'], DIFF_ALIASES)
            for (x, y), ans in KB.DIFFERENCE.items():
                if {a, b} == {x, y}:
                    return out(ans, 'chat/task-difference')
    m = PROS_Q.match(t)
    if m:
        x = _canon(m['x'], {})
        x = re.sub(r'^(?:having |owning |using |getting |an? |the )', '', x)
        entry = KB.PROS_CONS.get(x)
        if entry:
            pros, cons, verdict = entry
            return out(f'**Pros of {x}**\n' + '\n'.join('- ' + p for p in pros) + f'\n\n**Cons**\n' + '\n'.join('- ' + c for c in cons)
                       + f'\n\n**Bottom line:** {verdict}', 'chat/task-pros-cons')
        return None
    if len(t) > 90:
        return None
    for pat in COMPARE_Q:
        m = pat.match(t)
        if not m:
            continue
        a, b = _canon(m['a'], ALIASES), _canon(m['b'], ALIASES)
        if {a, b} <= {'morning', 'evening'} and not re.search(r'(?i)work ?out|exercise|train|gym|run', t):
            return None
        for (x, y), names, pa, pb, verdict in KB.COMPARE:
            if {a, b} == {x, y}:
                return out(f'It depends on what you want:\n\n- **{names[0]}**: {pa}.\n- **{names[1]}**: {pb}.\n\n**My take:** {verdict}',
                           'chat/task-compare')
    return None


# ============================================================================================= 9. recommendations

REC_Q = re.compile(r"(?i)\b(?:recommend|suggest|recommendation|suggestion|what (?:should|can) i (?:read|watch)|any good|give me|i need|looking for|what(?:'s| is| are) (?:a |some )?(?:good|great))\b.{0,40}?\b(?P<kind>books?|novels?|movies?|films?|series|tv shows?|shows?)\b")
NOT_REC = re.compile(r'(?i)\b(?:write|summari[sz]e|review|plot of|who wrote|author of|how to|cook|recipe|price)\b')

_COUNTED = re.compile(
    rf'(?:please\s+)?(?:(?:can|could|would) you\s+)?(?:please\s+)?'
    rf'(?:recommend|suggest|name|list|give me|show me)\s+(?:exactly\s+)?{NUMW}\s+(.+?)[.!?]*', re.I)
_MEDIA = re.compile(
    r'(?:(?P<genre>[\w -]+?) )?(?P<kind>books?|novels?|movies?|films?|series|tv shows?|shows?)'
    r'(?: (?:released )?(?P<op>before|after|in) (?P<year>[0-9]{4}))?', re.I)


def counted_catalog(text, messages):
    """Select from the local catalog only when the whole description can be checked."""
    match = _COUNTED.fullmatch(_clean(text))
    if not match:
        return None
    count, subject = _int(match[1]), match[2].casefold()
    if not 1 <= count <= 99:
        return None
    for pattern, label, items in KB.LISTS:
        if re.fullmatch(pattern, subject):
            # A catalog's introductory label can qualify the meaning of its items.
            return _catalog_list(label, items, count)
    media = _MEDIA.fullmatch(subject)
    if not media:
        return None
    kind = media['kind']
    kind = 'book' if kind.startswith(('book', 'novel')) else 'movie' if kind.startswith(('movie', 'film')) else 'series'
    groups = KB.RECOMMEND[kind]
    genre = next((name for name, pattern in KB.GENRES.items() if re.fullmatch(pattern, media['genre'] or '')), None)
    if (media['genre'] and genre not in groups) or (media['year'] and kind != 'movie'):
        return None
    if media['kind'].startswith('novel') and (genre == 'nonfiction' or genre is None):
        return None  # The catalog identifies books by genre, not all fiction as novels.
    said = ' '.join(m['content'] for m in messages[:-1] if m.get('role') == 'assistant')
    seen = set()
    items = []
    pools = [groups[genre]] if genre else groups.values()
    for pool in pools:
        for entry in pool:
            title, *metadata, reason = entry
            if title in seen or f'**{title}**' in said:
                continue
            if media['year']:
                year = int(media['year'])
                actual = metadata[0]
                if not {'in': actual == year, 'before': actual < year, 'after': actual > year}[media['op']]:
                    continue
            seen.add(title)
            detail = f' ({metadata[0]})' if metadata else ''
            items.append(f'**{title}**{detail} — {reason}.')
    return _catalog_list(subject, items, count)


def _catalog_list(label, items, count):
    selected = items[:count]
    if len(selected) < count:
        heading = f'I can give {len(selected)} of the {count} requested from my catalog ({label}).'
    else:
        heading = label[:1].upper() + label[1:] + ':'
    lines = [f'{i}. {item}' for i, item in enumerate(selected, 1)]
    return out('\n'.join([heading, *lines]), 'chat/catalog-list', 'Selected from the authored catalog with the requested count and filters.')


def recommend(text, messages):
    if len(text) > 160 or NOT_REC.search(text):
        return None
    m = REC_Q.search(text)
    if not m:
        return None
    if _COUNTED.fullmatch(_clean(text)):
        return counted_catalog(text, messages)
    kind = m['kind'].lower()
    kind = 'book' if kind.startswith(('book', 'novel')) else 'movie' if kind.startswith(('movie', 'film')) else 'series'
    genre = 'general'
    for g, pat in KB.GENRES.items():
        if re.search(rf'(?i)\b(?:{pat})', text) and g in KB.RECOMMEND[kind]:
            genre = g
            break
    if genre == 'general' and re.search(r'(?i)\b(?:about|on|for learning|to learn|for my|for a \w+ (?:class|course))\s+\w+', text) \
            and not re.search(r'(?i)\bfor (?:tonight|today|the weekend|a rainy day|date night|me)\b', text):
        return None   # "a book about Python": a topic these lists do not cover
    said = ' '.join(x.get('content', '') for x in messages[:-1] if x.get('role') == 'assistant')
    pool = list(KB.RECOMMEND[kind][genre]) + [p for g, ps in KB.RECOMMEND[kind].items() if g != genre for p in ps]
    seen_titles, fresh = set(), []
    for p in pool:          # never repeat a title already suggested in this conversation, nor the same title twice
        if p[0] not in seen_titles and f'**{p[0]}**' not in said:
            fresh.append(p)
            seen_titles.add(p[0])
    chosen = fresh[:3] or list(KB.RECOMMEND[kind][genre])[:3]
    if kind == 'book':
        lines = [f'{i}. **{t}** by {a}: {why}.' for i, (t, a, why) in enumerate(chosen, 1)]
    elif kind == 'movie':
        lines = [f'{i}. **{t}** ({y}): {why}.' for i, (t, y, why) in enumerate(chosen, 1)]
    else:
        lines = [f'{i}. **{t}**: {why}.' for i, (t, why) in enumerate(chosen, 1)]
    label = {'general': '', 'sci-fi': 'science-fiction ', 'nonfiction': 'non-fiction '}.get(genre, genre + ' ')
    noun = {'book': 'books', 'movie': 'films', 'series': 'series'}[kind]
    return out(f'A few {label}{noun} worth {"reading" if kind == "book" else "watching"}:\n\n' + '\n'.join(lines)
               + f'\n\nTell me one you loved and I can suggest something closer to it.', 'chat/task-recommend')


# ============================================================================================= 10-12. health, social, simple explanations

def howto(text, messages):
    if len(text) > 200:
        return None
    for pat, ans in KB.HOWTO:
        if re.search(rf'(?i){pat}', text):
            return out(ans, 'chat/task-howto')
    return None


def health(text, messages):
    if len(text) > 200:
        return None
    for pat, ans in KB.HEALTH:
        if re.search(rf'(?i){pat}', text):
            return out(ans, 'chat/task-health')
    return None


SOCIAL_ASK = re.compile(r'(?i)\b(?:how (?:do|can|should|would) i|how to|what should i say|what do i say|help me|tips (?:on|for)|any advice|best way to)\b')


def social(text, messages):
    if len(text) > 220 or not SOCIAL_ASK.search(text):
        return None
    if re.search(r'(?i)\bin (?:spanish|french|german|italian|portuguese|japanese|chinese|russian|arabic|korean|dutch|hindi|another language)\b|\btranslat', text):
        return None
    for pat, title, steps, script in KB.SOCIAL:
        if re.search(rf'(?i){pat}', text):
            body = '\n'.join(f'{i}. {s}' for i, s in enumerate(steps, 1))
            return out(f'**{title}**\n\n{body}\n\nSomething you could say:\n\n> {script}', 'chat/task-social')
    return None


SIMPLE_Q = re.compile(r"(?i)^\s*(?:can you\s+|could you\s+|please\s+)?(?P<verb>explain|describe|what is|what's|whats|what are|define|tell me what)\s+(?:an?\s+|the\s+)?"
                      r"(?P<x>[a-z][a-z \-]{1,30}?)\s*(?:is\s+)?(?P<style>simply|in simple (?:terms|words)|like i'?m (?:five|5|a child|a kid)|like i am (?:five|5|a child)|"
                      r"to (?:a |an )?(?:beginner|child|kid|5[- ]year[- ]old|five[- ]year[- ]old|non-?programmer)|for (?:a )?(?:beginners?|kids|dummies)|in plain english|eli5)?\s*[.?!]*\s*$")
TECH = {'recursion', 'api', 'algorithm', 'database', 'blockchain', 'machine learning', 'encryption', 'dns', 'ip address', 'git',
        'compiler', 'operating system', 'solar panel', 'solar panels', 'idiom', 'metaphor', 'simile', 'compound interest'}   # words with an everyday sense (bug, server, cloud, loop) need "explain" or "simply"


def simple(text, messages):
    m = SIMPLE_Q.match(text)
    if not m:
        hw = re.match(r'(?i)^\s*how (?:do|does) (?:an? |the )?(?P<x>solar panels?|compound interest|recursion|encryption|dns|blockchain|git|an? api|machine learning) work\s*\??\s*$', text)
        if hw:
            key = hw['x'].lower().replace('an api', 'api').replace('a api', 'api')
            return out(KB.SIMPLE[key], 'chat/task-explain-simple') if key in KB.SIMPLE else None
        return None
    x = m['x'].lower().strip()
    x = {'an api': 'api', 'apis': 'api', 'the cloud': 'cloud', 'cloud computing': 'cloud', 'black holes': 'black hole', 'vaccines': 'vaccine',
         'algorithms': 'algorithm', 'databases': 'database', 'servers': 'server', 'loops': 'loop', 'functions': 'function',
         'variables': 'variable', 'bugs': 'bug'}.get(x, x)
    if x not in KB.SIMPLE:
        return None
    if not (m['style'] or m['verb'].lower() == 'explain' or x in TECH):
        return None
    return out(KB.SIMPLE[x], 'chat/task-explain-simple')


# ============================================================================================= 13. cooking from what you have

ING = {
    'protein': ['chicken', 'beef', 'pork', 'mince', 'ground beef', 'turkey', 'fish', 'salmon', 'tuna', 'shrimp', 'prawns', 'tofu', 'eggs',
                'chickpeas', 'beans', 'lentils', 'sausages', 'bacon', 'ham', 'lamb', 'cod'],
    'carb': ['rice', 'pasta', 'spaghetti', 'noodles', 'potatoes', 'bread', 'tortillas', 'wraps', 'couscous', 'quinoa', 'sweet potatoes'],
    'veg': ['broccoli', 'spinach', 'carrots', 'peppers', 'onions', 'tomatoes', 'mushrooms', 'zucchini', 'courgette', 'peas', 'cabbage',
            'kale', 'garlic', 'cauliflower', 'corn', 'green beans', 'aubergine', 'eggplant', 'lettuce', 'cucumber', 'avocado', 'leeks', 'celery'],
    'dairy': ['cheese', 'milk', 'cream', 'yogurt', 'yoghurt', 'butter', 'feta', 'mozzarella', 'parmesan', 'cheddar'],
    'extra': ['coconut milk', 'curry paste', 'soy sauce', 'lemon', 'ginger', 'stock', 'olive oil', 'chili', 'herbs', 'canned tomatoes'],
}
ING_ALIAS = {'egg': 'eggs', 'potato': 'potatoes', 'tomato': 'tomatoes', 'carrot': 'carrots', 'pepper': 'peppers', 'bell peppers': 'peppers',
             'onion': 'onions', 'mushroom': 'mushrooms', 'sausage': 'sausages', 'tortilla': 'tortillas', 'wrap': 'wraps', 'bean': 'beans',
             'chicken breast': 'chicken', 'chicken breasts': 'chicken', 'chicken thighs': 'chicken', 'minced beef': 'mince', 'shrimps': 'shrimp',
             'prawn': 'prawns', 'courgettes': 'zucchini', 'courgette': 'zucchini', 'eggplants': 'eggplant', 'aubergines': 'aubergine',
             'sweet potato': 'sweet potatoes', 'noodle': 'noodles', 'leek': 'leeks', 'cheddar cheese': 'cheese', 'grated cheese': 'cheese',
             'yoghurt': 'yogurt', 'chickpea': 'chickpeas', 'lentil': 'lentils', 'tinned tomatoes': 'canned tomatoes', 'salmon fillet': 'salmon',
             'some cheese': 'cheese', 'cheeses': 'cheese', 'a tomato': 'tomatoes'}
COOK_Q = re.compile(r'(?i)(?:what\s+(?:can|could|should|shall)\s+i\s+(?:cook|make|eat|prepare|do)\b|'
                    r'(?:recipe|recipes|dinner|lunch|meal|something)\s+(?:idea\s+|ideas\s+)?(?:with|using|from)\b|'
                    r'(?:cook|make)\s+(?:something\s+|dinner\s+|lunch\s+)?(?:with|using|from)\b|i (?:only )?(?:have|got)\b.{3,90}\b(?:what|cook|make|dinner|recipe|meal|ideas?)\b)')


def _ingredients(text):
    t = text.lower()
    m = (re.search(r'(?:with|using|from)\s+(?:some\s+|my\s+|the\s+|only\s+|just\s+)?(?P<x>[a-z ,\-]+?)(?:\s*(?:\?|\.|!|$|\bfor\b|\btonight\b|\bin\b))', t)
         or re.search(r'i (?:only )?(?:have|got)\s+(?:some\s+|only\s+|just\s+)?(?P<x>[a-z ,\-]+?)(?:\s*(?:\?|\.|!|$|\bwhat\b|\bin\b|\bat\b))', t))
    if not m:
        return None, None
    raw = [w.strip() for w in re.split(r',|\band\b|\bplus\b|&', m['x']) if w.strip()]
    found, unknown = [], []
    known = {i: c for c, lst in ING.items() for i in lst}
    for w in raw:
        w = re.sub(r'^(?:a|an|some|two|three|four|a few|leftover|fresh|frozen|canned|tinned|cooked|half an?|a bag of|a can of|a tin of)\s+', '', w).strip()
        w = ING_ALIAS.get(w, w)
        if w in known:
            found.append(w)
        elif w.endswith('s') and w[:-1] in known:
            found.append(w[:-1])
        else:
            unknown.append(w)
    return found, unknown


def _veg_text(vs):
    return vs[0] if len(vs) == 1 else ', '.join(vs[:-1]) + ' and ' + vs[-1]


# dish shapes by what kind of ingredient it is: "{x}" is the ingredient
_ONE = {
    'carb': {'rice': ['Egg fried rice with peas and spring onion', 'Rice and bean bowl with salsa and cheese', 'Stuffed peppers baked with rice, tomato and cheese'],
             'pasta': ['Pasta with garlic, olive oil and cheese', 'Pasta bake with tomato sauce and cheese', 'Cold pasta salad with peppers and sweetcorn'],
             'potatoes': ['Jacket potatoes with beans and cheese', 'Potato and onion hash with a fried egg', 'Roast potatoes with whatever meat or veg you have'],
             'bread': ['Cheese on toast or a toastie', 'Bread and butter pudding', 'Croutons or breadcrumbs for soup and pasta'],
             '*': ['{X} bowl with fried veg and an egg', '{X} salad with chopped veg and a dressing', '{X} as a side with a simple stew']},
    'protein': {'eggs': ['Omelette or frittata with any veg you have', 'Egg fried rice', 'Shakshuka: eggs poached in a spiced tomato sauce'],
                'chickpeas': ['Chickpea curry with tomato and spinach', 'Hummus with pitta and veg sticks', 'Roasted chickpeas with spices as a snack or salad topping'],
                'beans': ['Beans on toast or in a jacket potato', 'Bean chilli with rice', 'Bean and veg soup'],
                'lentils': ['Red lentil dal with rice', 'Lentil bolognese with pasta', 'Lentil and vegetable soup'],
                '*': ['{X} stir-fry with rice or noodles', '{X} and vegetable tray bake', '{X} wraps with salad']},
    'veg': {'*': ['{X} soup', '{X} stir-fry with rice or noodles', 'Roasted {x} as a side or in a pasta']},
    'dairy': {'*': ['Pasta or a bake with {x}', 'Toasties with {x}', 'An omelette with {x}']},
}


def _one_ingredient(item, text):
    kind = next((c for c in ING if item in ING[c]), None)
    if kind not in _ONE:
        return None
    ideas = _ONE[kind].get(item) or _ONE[kind]['*']
    one = re.sub(r"oes$", 'o', item) if item.endswith('oes') else item[:-1] if kind in ('veg', 'protein') and re.search(r"[^su]s$", item) else item
    ideas = [d.replace('{X}', one[:1].upper() + one[1:]).replace('{x}', item) for d in ideas]     # "Mushroom soup", "roasted mushrooms"
    lines = [f"A few things you can make with {item}:", ''] + [f"- {d}" for d in ideas]
    if item == 'rice' and re.search(r"(?i)\bleftover|cooked\b", text):
        lines += ['', "Leftover rice: keep it in the fridge, use it within a day, and reheat it until piping hot all the way through."]
    return out('\n'.join(lines), 'chat/task-cook', 'ideas by ingredient kind')


def cooking(text, messages):
    if len(text) > 240 or not COOK_Q.search(text):
        return None
    found, unknown = _ingredients(text)
    if found and len(found) == 1 and not unknown:
        return _one_ingredient(found[0], text)
    if not found or len(found) < 2 or len(unknown) > len(found):
        return None
    kinds = {c: [i for i in found if i in ING[c]] for c in ING}
    protein = [p for p in kinds['protein'] if p != 'eggs']
    eggs = 'eggs' in found
    veg, carbs, dairy = kinds['veg'], kinds['carb'], kinds['dairy']
    vt = _veg_text(veg) if veg else ''
    dishes = []
    rice_or_noodle = next((c for c in carbs if c in ('rice', 'noodles')), None)
    if (protein or eggs) and veg and rice_or_noodle:
        p = protein[0] if protein else 'eggs'
        dishes.append((3 + len(veg), f'{p.capitalize()} and {vt} stir-fry with {rice_or_noodle}', [
            f'Cook the {rice_or_noodle} ({"about 12-15 minutes" if rice_or_noodle == "rice" else "as the packet says"}).',
            (f'Cut the {p} into bite-size pieces and fry in a hot pan with a little oil for 5-7 minutes until cooked through; set aside.'
             if p not in ('eggs', 'tofu', 'shrimp', 'prawns') else
             f'Fry the {p} in a hot pan with a little oil {"until golden, about 5 minutes" if p == "tofu" else "for 2-3 minutes until pink and cooked" if p in ("shrimp", "prawns") else "as a quick scramble"}; set aside.'),
            f'Stir-fry the {vt} (cut small) for 3-4 minutes so {"they stay" if len(veg) > 1 or veg[0].endswith("s") else "it stays"} a little crisp.',
            f'Put the {p} back, season with soy sauce, garlic or chilli if you have them, and serve over the {rice_or_noodle}.']))
    if 'rice' in carbs and (eggs or protein) and veg:
        dishes.append((2 + len(veg) + eggs, f'Fried rice with {_veg_text(([protein[0]] if protein else []) + (["egg"] if eggs else []) + veg)}', [
            'Day-old cooked rice works best; if it is fresh, spread it on a plate to cool and dry for a few minutes.',
            (f'Fry the {protein[0]} in small pieces until cooked, then push it to the side.' if protein else 'Heat a little oil in a large pan.'),
            f'Add the {vt} (chopped small) and stir-fry for 2-3 minutes.',
            ('Push everything aside, scramble the eggs in the gap, then ' if eggs else '') + 'add the rice and fry for 3-4 minutes, stirring, with soy sauce to taste.']))
    if eggs and (veg or dairy):
        fill = _veg_text(veg + dairy)
        dishes.append((2 + len(veg) + len(dairy), f'{"Frittata" if len(veg) + len(dairy) > 1 else "Omelette"} with {fill}', [
            'Beat 2-3 eggs per person with salt and pepper.',
            (f'Soften the {vt} in a pan with a little oil or butter for a few minutes{" (spinach just needs a minute to wilt)" if "spinach" in veg else ""}.' if veg else 'Heat a little butter in a non-stick pan.'),
            'Pour in the eggs and cook gently until almost set' + (f', scattering the {_veg_text(dairy)} on top' if dairy else '') + '.',
            'Finish under a hot grill for 2 minutes (or fold it over), and serve with bread or salad.']))
    pasta = next((c for c in carbs if c in ('pasta', 'spaghetti')), None)
    if pasta and (veg or protein or dairy):
        dishes.append((2 + len(veg) + len(protein) + len(dairy), f'{pasta.capitalize()} with {_veg_text((protein[:1]) + veg + dairy)}', [
            f'Boil the {pasta} in well-salted water as the packet says; keep a cup of the cooking water.',
            (f'Meanwhile cook the {protein[0]} in a pan until done.' if protein else
             f'Meanwhile gently fry the {_veg_text([v for v in veg if v in ("garlic", "onions")])} in olive oil for a minute or two.' if any(v in ("garlic", "onions") for v in veg)
             else 'Meanwhile heat some olive oil or butter in a pan.'),
            (f'Add the {_veg_text([v for v in veg if v not in ("garlic", "onions")] or veg)} and cook for a few minutes until tender.' if veg else 'Add any herbs or seasoning you like.'),
            f'Toss in the drained {pasta} with a splash of the cooking water' + (f' and the {_veg_text(dairy)}' if dairy else '') + '.']))
    if protein and (veg or 'potatoes' in carbs or 'sweet potatoes' in carbs):
        sides = veg + [c for c in carbs if c in ('potatoes', 'sweet potatoes')]
        dishes.append((2 + len(sides), f'One-tray {protein[0]} with roasted {_veg_text(sides)}', [
            'Heat the oven to 200 °C (180 °C fan).',
            f'Cut the {_veg_text(sides)} into even chunks, toss with oil, salt and pepper on a tray, and roast {"20 minutes first" if any(c in sides for c in ("potatoes", "sweet potatoes")) else "for 10 minutes"}.',
            f'Add the {protein[0]}, seasoned, and roast another {"20-25" if protein[0] in ("chicken", "pork", "sausages", "lamb") else "12-15"} minutes until cooked through'
            + (' (chicken has no pink left inside).' if protein[0] == 'chicken' else '.'),
            'Squeeze over lemon or add herbs if you have them.']))
    if ('tortillas' in carbs or 'wraps' in carbs) and dairy:
        dishes.append((2 + len(veg) + len(protein), f'Quesadillas with {_veg_text(dairy + protein[:1] + veg)}', [
            'Scatter cheese on half of a tortilla, add the other fillings, and fold it over.',
            'Cook in a dry pan for 2-3 minutes each side until golden and the cheese melts.', 'Cut into wedges.']))
    if len(veg) >= 2 and not dishes:
        dishes.append((len(veg), f'{_veg_text(veg).capitalize()} soup', [
            'Soften an onion (if you have one) in a pot with a little oil.', f'Add the {vt}, chopped, and cover with stock or water with a stock cube.',
            'Simmer 15-20 minutes until soft, season, and blend smooth or leave chunky.']))
    if eggs and 'bread' in carbs and not dishes:
        dishes.append((2, 'Eggs on toast', ['Toast the bread.', 'Fry, scramble or poach the eggs.', 'Season and serve on the toast.']))
    if not dishes:
        return None
    dishes.sort(key=lambda d: -d[0])
    seen, chosen = set(), []
    for d in dishes:
        if d[1] not in seen:
            chosen.append(d)
            seen.add(d[1])
    parts = []
    for score, name, steps in chosen[:2]:
        parts.append(f'**{name}**\n' + '\n'.join(f'{i}. {s}' for i, s in enumerate(steps, 1)))
    lead = f'With {_veg_text(found)}, here {"is a good option" if len(chosen) == 1 else "are two good options"}:'
    tail = f'\n\n(I left out {_veg_text(unknown)}, which I don\'t know how to use here.)' if unknown else ''
    return out(lead + '\n\n' + '\n\n'.join(parts[:2]) + tail, 'chat/task-cook',
               'Dishes chosen from the ingredients named, with authored steps (chat_tasks.py).')


# ============================================================================================= 14. workout plan

WORKOUT_Q = re.compile(r'(?i)\b(?:make|create|give me|write|design|build|plan|suggest|need|want)\b.{0,30}?\b(?:(?P<n>\d|two|three|four|five|six|seven)[- ](?:day|days)\s+(?:a week\s+|per week\s+)?)?'
                       r'(?:weekly\s+|week(?:ly)?\s+|beginners?\s+|simple\s+|easy\s+|home\s+|full[- ]body\s+)*(?:workout|exercise|training|fitness|gym)\s+(?:plan|routine|schedule|program(?:me)?)')
STRENGTH_A = ['Squats: 3 sets of 10', 'Push-ups (on your knees or against a table if needed): 3 sets of 8-10',
              'Glute bridges: 3 sets of 12', 'Rows with dumbbells or a filled backpack: 3 sets of 10', 'Plank: 3 x 20-30 seconds']
STRENGTH_B = ['Lunges: 3 sets of 8 per leg', 'Shoulder press with dumbbells or water bottles: 3 sets of 10',
              'Romanian deadlifts with dumbbells or a backpack: 3 sets of 10', 'Superman (lying back raises): 3 sets of 10', 'Side plank: 2 x 20 seconds each side']
CARDIO = '25-30 minutes of brisk walking, easy cycling or jog-walk intervals (1 minute jogging, 2 minutes walking), at a pace where you can still talk'
MOBILITY = '15 minutes of gentle stretching or yoga, plus a relaxed walk'
LAYOUT = {2: ['A', 'rest', 'rest', 'B', 'rest', 'walk', 'rest'], 3: ['A', 'walk', 'B', 'rest', 'A', 'walk', 'rest'],
          4: ['A', 'C', 'rest', 'B', 'C', 'rest', 'rest'], 5: ['A', 'C', 'B', 'M', 'A', 'rest', 'rest'],
          6: ['A', 'C', 'B', 'C', 'A', 'M', 'rest'], 7: ['A', 'C', 'B', 'M', 'A', 'C', 'M']}
WEEK = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']


def workout(text, messages):
    m = WORKOUT_Q.search(text)
    if not m or len(text) > 200:
        return None
    stated = m['n'] or (re.search(r'(?i)\b(\d|two|three|four|five|six|seven)[- ]days?\b', text) or [None, None])[1]
    n = _int(stated) or 3                      # "a weekly workout plan: 4 days" states the count after the plan
    if not 2 <= n <= 7:
        return None
    lines = []
    # "20 minutes each": a session that must fit a set time gets fewer sets and cardio of that length
    mins = re.search(r'(?i)\b(\d{1,3})[- ]?(?:minutes?|mins?)\b(?:\s+(?:each|a day|per (?:day|session)|a session|every day))?', text)
    mins = int(mins[1]) if mins else None
    short = mins is not None and mins < 30
    fit = (lambda x: re.sub(r'\b3 sets\b', '2 sets', re.sub(r'3 x ', '2 x ', x))) if short else (lambda x: x)
    cardio = (f'{mins} minutes of brisk walking, easy cycling or jog-walk intervals (1 minute jogging, 2 minutes walking), at a pace '
              'where you can still talk') if mins else CARDIO
    for day, kind in zip(WEEK, LAYOUT[n]):
        if kind == 'A':
            lines.append(f'**{day}: strength A**\n' + '\n'.join('- ' + fit(x) for x in STRENGTH_A))
        elif kind == 'B':
            lines.append(f'**{day}: strength B**\n' + '\n'.join('- ' + fit(x) for x in STRENGTH_B))
        elif kind == 'C':
            lines.append(f'**{day}: cardio**: {cardio}.')
        elif kind == 'M':
            lines.append(f'**{day}: mobility**: {MOBILITY}.')
        elif kind == 'walk':
            lines.append(f'**{day}: active rest**: a 20-30 minute walk.')
        else:
            lines.append(f'**{day}: rest**')
    trains = sum(1 for k in LAYOUT[n] if k in 'ABCM' and k != 'rest' and len(k) == 1)
    length = f', about {mins} minutes each' if mins else ''
    return out(f'A {n}-day beginner plan ({trains} training days{length}, the rest easy). No gym needed:\n\n' + '\n\n'.join(lines) +
               '\n\n**How to use it**\n- Warm up for 5 minutes first (marching on the spot, arm circles, a few slow squats).\n'
               '- Rest 60-90 seconds between sets. The last 2 reps of a set should feel hard but keep good form.\n'
               '- Each week add a rep or two, or a little weight. After 4-6 weeks, make the exercises harder.\n'
               '- Sore muscles are normal at first; sharp pain is not, so stop and check with a doctor if you have an injury or health condition.',
               'chat/task-workout-plan')


# ============================================================================================= 15. city day plans

TRIP_Q = re.compile(r'(?i)\b(?:plan|itinerary|what (?:should|can) (?:i|we) (?:do|see)|things to do|make|create|give me|suggest)\b')


def trip(text, messages):
    if len(text) > 200 or not TRIP_Q.search(text):
        return None
    low = text.lower()
    city = next((c for c in KB.CITIES if re.search(rf'\b{c}\b', low)), None)
    if not city:
        return None
    if not re.search(r'(?i)\b(?:trip|itinerary|days?|weekend|visit|holiday|vacation|plan|things to do|what (?:should|can) (?:i|we) (?:do|see))\b', text):
        return None
    m = re.search(r'(?i)\b(\d|one|two|three|four|five|six|seven)[- ]days?\b', text)
    n = _int(m[1]) if m else (2 if re.search(r'(?i)\bweekend\b', text) else 7 if re.search(r'(?i)\ba week\b', text) else 3)
    if not n or n > 7:
        return None
    plans = KB.CITIES[city]
    name = city.title()
    lines = []
    for i in range(n):
        if i < len(plans):
            lines.append(f'**Day {i + 1}**: {plans[i]}')
        else:
            lines.append(f'**Day {i + 1}**: a slower day: go back to the area you liked most, shop, or take a day trip out of the city.')
    span = 'A weekend' if n == 2 and re.search(r'(?i)weekend', text) else f'{n} day{"s" if n > 1 else ""}'
    return out(f'**{span} in {name}**\n\n' + '\n'.join(lines) +
               '\n\n**Tips**\n- Book the big sights ahead; queues and sold-out slots are common.\n- Group each day by area so you walk, not commute.\n'
               '- Leave the evenings loose for food and wandering.\n\nWant it adjusted for kids, a budget, food, or museums?', 'chat/task-trip')


# ============================================================================================= 16. haiku (5-7-5, counted)

HAIKU_Q = re.compile(r'(?i)^\s*(?:please\s+|can you\s+|could you\s+)?(?:write|compose|give me|make|create)\s+(?:me\s+)?(?:a\s+|another\s+)?haiku\s+(?:about|on|for|of)\s+(?:the\s+|a\s+|an\s+|my\s+)?(?P<t>[a-z][a-z \-]{1,30}?)\s*[.?!]*\s*$')
SYL = {'ocean': 2, 'autumn': 2, 'fire': 1, 'every': 3, 'evening': 2, 'poem': 2, 'quiet': 2, 'lion': 2, 'science': 2, 'family': 3,
       'flower': 2, 'flowers': 2, 'hour': 1, 'tired': 1, 'business': 2, 'chocolate': 3, 'camera': 3, 'beautiful': 3, 'orange': 2,
       'friends': 1, 'idea': 3, 'piano': 3, 'area': 3, 'video': 3, 'rhythm': 2, 'cookie': 2, 'coffee': 2, 'people': 2, 'little': 2}
LINE1 = {1: ['the {T} at first light', 'first {T} of the year', 'a lone {T} at dawn'],
         2: ['the {T} at night', 'soft {T} morning', 'the {T} is still', '{T} in the dusk', 'under the {T}'],
         3: ['quiet {T}', '{T} at dawn', 'the {T} sleeps'],
         4: ['the {T}', 'oh, {T}'],
         5: ['{T}']}
IMAGERY = {
    'sea': (r'sea|ocean|waves?|beach|shore|tide|coast|lake|bay',
            ['waves fold the light into foam', 'salt wind carries gull voices', 'the tide pulls the sand away'],
            ['the shore holds its breath', 'and then, slowly, back', 'blue without an end']),
    'autumn': (r'autumn|fall|leaves|october|november|harvest|september',
               ['red leaves let go of the branch', 'the wind counts the falling leaves', 'smoke drifts over empty fields'],
               ['the year turns to gold', 'a cold wind, then rest', 'geese call, heading south']),
    'winter': (r'winter|snow|ice|frost|cold|december|january|christmas',
               ['white silence fills the long road', 'breath hangs like smoke in the air'],
               ['the world holds its breath', 'stars sharp as cold glass']),
    'spring': (r'spring|flowers?|blossoms?|bloom|garden|april|may|rain ?bow|tulips?|cherry',
               ['new buds open in the rain', 'birds stitch the morning with song'],
               ['green returns again', 'the cold lets us go']),
    'summer': (r'summer|sun|sunshine|heat|july|august|holiday|vacation',
               ['long light lingers on the grass', 'cicadas sing in the heat'],
               ['the day will not end', 'cool shade, then the stars']),
    'night': (r'night|moon|stars?|midnight|dark|sky|sleep|dreams?',
              ['the moon pours silver on roofs', 'a dog barks once and goes still'],
              ['the stars keep their watch', 'the whole town asleep']),
    'rain': (r'rain|storm|river|water|clouds?|thunder|puddles?',
             ['drops tap a song on the glass', 'the river hums to itself'],
             ['the street shines like glass', 'and the earth drinks deep']),
    'mountain': (r'mountains?|hills?|peaks?|forest|trees?|woods',
                 ['the peak wears a cap of cloud'], ['the path climbs in mist']),
    'city': (r'city|cities|town|streets?|traffic|train|subway|london|paris|tokyo|new york',
             ['horns and footsteps fill the street'], ['one window still lit']),
    'love': (r'love|heart|friendship|friends?|kiss|romance|wedding|mother|father|family',
             ['two cups cooling side by side'], ['no words are needed']),
    'coffee': (r'coffee|tea|breakfast|mornings?|cups?',
               ['steam curls up from the warm cup'], ['the day can begin']),
    'pet': (r'cats?|dogs?|kittens?|puppy|puppies|pets?',
            ['a warm shape curled in the sun'], ['soft paws, gentle dreams']),
}
GENERIC = (['time moves slowly here today', 'the light changes as I watch'], ['and then it is gone', 'I stay, and I see'])


def _syllables(word):
    w = word.lower().strip("'-")
    if w in SYL:
        return SYL[w]
    if not w:
        return 0
    groups = re.findall(r'[aeiouy]+', w)
    n = len(groups)
    if w.endswith('e') and not w.endswith(('le', 'ee', 'ye')) and n > 1:
        n -= 1
    if w.endswith('es') and n > 1 and not re.search(r'(?:ss|sh|ch|x|z|ce|ge|se)es$', w) and not w.endswith(('ies',)):
        n -= 1 if re.search(r'[^aeiouy]es$', w) and not re.search(r'(?:[cgsxz]|sh|ch)es$', w) else 0
    if w.endswith('ed') and n > 1 and not re.search(r'[td]ed$', w):
        n -= 1
    return max(1, n)


def haiku(text, messages):
    m = HAIKU_Q.match(text)
    if not m:
        return None
    topic = re.sub(r'\s+', ' ', m['t'].strip().lower())
    syl = sum(_syllables(w) for w in re.split(r'[\s\-]+', topic) if w)
    if syl not in LINE1:
        return None
    cat = next((v for k, v in IMAGERY.items() if re.search(rf'\b(?:{v[0]})\b', topic)), None)
    mids, ends = (cat[1], cat[2]) if cat else GENERIC
    salt = sum(1 for x in messages[:-1] if x.get('role') == 'assistant' and '(5-7-5' in x.get('content', ''))
    first = _pick(topic, LINE1[syl], salt).replace('{T}', topic)
    second, third = _pick(topic + 'b', mids, salt), _pick(topic + 'c', ends, salt)
    return out(f'*{topic.title()}*\n\n{first[0].upper() + first[1:]}\n{second}\n{third}\n\n(5-7-5 syllables. Ask again for another.)',
               'chat/task-haiku', 'A haiku from counted line patterns: 5, 7 and 5 syllables (checked).')


# ============================================================================================= 17. emails for common purposes

EMAIL_Q = re.compile(r'(?is)^\s*(?:please\s+|can you\s+|could you\s+|help me\s+)?(?:write|draft|compose|create)\s+(?:me\s+)?(?:an?\s+|the\s+)?(?:short\s+|quick\s+|polite\s+|formal\s+|brief\s+|professional\s+)*'
                     r'(?:email|e-mail|mail|message|letter)\b(?P<rest>.*)$')
RECIP = [(r'\b(?:boss|manager|supervisor|line manager)\b', "[Manager's name]", 'Hi'), (r'\blandlord|landlady|property manager\b', "[Landlord's name]", 'Dear'),
         (r'\bprofessor\b', 'Professor [Surname]', 'Dear'), (r'\bteacher\b', "[Teacher's name]", 'Dear'), (r'\bclient|customer\b', "[Client's name]", 'Dear'),
         (r'\bteam\b', 'team', 'Hi'), (r'\b(?:colleague|coworker|co-worker)\b', '[Name]', 'Hi'), (r'\bhr\b|human resources', 'HR team', 'Dear'),
         (r'\bcustomer service|support\b', 'Customer Service team', 'Dear')]
DAYNAMES = r'(monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|next week|next monday|next friday)'


def email(text, messages):
    m = EMAIL_Q.match(text)
    if not m or len(text) > 300:
        return None
    rest = m['rest'].lower()
    name, greet = '[Name]', 'Hi'
    for pat, n, g in RECIP:
        if re.search(pat, rest):
            name, greet = n, g
            break
    sign = 'Thank you,\n[Your name]' if greet == 'Hi' else 'Kind regards,\n[Your name]'
    body = subject = None
    if re.search(r'\b(?:day|days|afternoon|morning|time|week|' + DAYNAMES[1:-1] + r')\s+off\b|\b(?:annual )?leave\b|\bvacation\b|\bholiday\b', rest) and not re.search(r'\bsick\b', rest):
        d = re.search(DAYNAMES + r'\s+off|off\s+(?:on\s+)?' + DAYNAMES, rest)
        day = (d[1] or d[2]).title() if d else '[date]'
        subject = f'Time off request: {day}'
        body = (f'I would like to request {day}{" ([date])" if d and day not in ("Tomorrow", "Next Week") else ""} off. My work is on track, and I will make sure '
                'anything urgent is finished or handed over before then.\n\nPlease let me know if that works for you.')
    elif re.search(r'\b(?:broken|not working|stopped working|leak(?:ing|s)?|faulty|doesn\'?t work|won\'?t work|damaged)\b', rest):
        thing = re.search(r'\b(?:the|my|our)\s+([a-z ]{2,25}?)\s+(?:is|are|has|keeps|isn\'?t|doesn\'?t|won\'?t)\b|\bbroken\s+([a-z]{3,15})\b|\b([a-z]{3,15})\s+(?:is\s+)?(?:broken|leaking)\b', rest)
        item = next((g for g in (thing.groups() if thing else ()) if g), 'the [item]')
        item = re.sub(r'^(?:the|my|our)\s+', '', item)
        urgent = re.search(r'heat|boiler|hot water|leak|toilet|lock|fridge|freezer|electric|power', item + rest)
        subject = f'Repair needed: {item}'
        body = (f'I am writing to let you know that the {item} at [address / flat number] is not working; it stopped working on [date]. '
                + ('As this affects day-to-day living, I would be grateful if it could be repaired as soon as possible. ' if urgent else
                   'Could you please arrange for it to be repaired? ')
                + 'I am available [days and times] to let someone in.\n\nPlease let me know when someone can come.')
    elif re.search(r'\b(?:sick|ill|unwell|not feeling well|doctor)\b', rest) and re.search(r'\b(?:work|day|today|tomorrow|in|off|boss|manager|class)\b', rest):
        subject = 'Off sick today'
        body = ('I am not feeling well today and will not be able to come in. I will rest and hope to be back tomorrow; '
                'I will let you know if that changes. [Optional: Sam can cover X while I am off.]\n\nI am reachable by email for anything urgent.')
    elif re.search(r'\b(?:reschedul\w*|move|postpone|push back)\b.{0,20}\b(?:meeting|call|appointment|interview)\b', rest):
        subject = 'Request to reschedule our meeting'
        body = ('Would it be possible to move our meeting on [date] to another time? Something has come up that I cannot move. '
                'I am free [option 1] or [option 2], or please suggest a time that suits you.\n\nSorry for the inconvenience.')
    elif re.search(r'\b(?:extension|more time)\b', rest):
        subject = 'Request for an extension: [assignment / project]'
        body = ('I am writing to ask for a short extension on [assignment / project], currently due on [date]. [Reason, in one sentence.] '
                'I have completed [what is done so far] and could submit the finished work by [new date].\n\nThank you for considering this.')
    elif re.search(r'\bfollow(?:ing)?[- ]?up\b.{0,30}\binterview\b|\bafter (?:the|my|an) interview\b|\bthank\w*\b.{0,20}\binterview\b', rest):
        subject = 'Thank you: [job title] interview'
        body = ('Thank you for taking the time to meet me today about the [job title] role. I enjoyed learning about [something specific you discussed], '
                'and it made me even more excited about the job. Please let me know if you need anything else from me.\n\nI look forward to hearing from you.')
    elif re.search(r'\bresign\w*\b|\bquit(?:ting)?\b|\bnotice\b', rest):
        subject = 'Resignation: [your name]'
        body = ('Please accept this email as formal notice of my resignation from my position as [job title]. My last day will be [date], '
                'in line with my [notice period].\n\nThank you for the opportunities I have had here. I will do everything I can to make the handover smooth.')
    elif re.search(r'\b(?:refund|complain\w*|complaint)\b', rest):
        subject = 'Complaint: order [number]'
        body = ('I am writing about order [number], placed on [date]. [What went wrong, in one or two sentences.] '
                'I would like [a refund / a replacement / a repair]. I have attached [photos / the receipt].\n\nI look forward to your reply within [14] days.')
    elif re.search(r'\b(?:raise|pay rise|salary)\b', rest):
        subject = 'Request to discuss my salary'
        body = ('Could we find time in the next couple of weeks to discuss my salary? Over the past year I have [two or three results with numbers], '
                'and I would like to talk about my pay reflecting that.\n\nThank you.')
    elif re.search(r'\b(?:running late|be late|i\'?ll be late|will be late)\b', rest):
        subject = 'Running late'
        body = 'I am running about [15] minutes late because of [reason]. Sorry for the delay; I will be there as soon as I can.'
    if not body:
        return None
    hello = f'{greet} {name},' if name != 'team' else 'Hi team,'
    return out(f'Here is an email you could send:\n\n**Subject:** {subject}\n\n{hello}\n\n{body}\n\n{sign}\n\n'
               'Fill in the parts in [brackets]. Want it more formal, friendlier or shorter?', 'chat/task-email')


# ============================================================================================= dispatcher

READERS = (rewrite, days_until, code_explain, sql, list_followup, email, haiku, tips, short_list, compare, recommend, health, howto,
           social, simple, cooking, workout, trip)


def reply(text, messages):
    if not isinstance(text, str) or not text.strip() or len(text) > 2000:
        return None
    for reader in READERS:
        try:
            answer = reader(text, messages)
        except (_Unsafe, RecursionError, ValueError, TypeError, IndexError, KeyError, AttributeError, re.error):
            answer = None
        if answer is not None:
            return answer
    return None
