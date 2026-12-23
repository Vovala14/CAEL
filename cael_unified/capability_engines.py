"""Capability engines (non-neural): answers defined by what is computed, not by how the question is worded.

- code: "what does this print / output / return" for Python given in backticks or a code block, run in CAEL's bounded
  Python machine (codegen/python_vm.py: no exec, no imports, step limits).
- numbers: a list of numbers with a statistic (mean, median, mode, range, sum, min, max), and checking a claimed value,
  including which statistic the claimed value really is.
- money: a price followed by discounts, vouchers, fees, tax and tips, applied in the order stated, with one line of
  working.
- note: "use only this note/text/email": answers strictly from the quoted text, computes durations between its times,
  and says plainly when the text does not say something.
Each engine answers only when the whole question fits it; otherwise it is silent.
"""
import re
import statistics
from fractions import Fraction


def out(text, kind):
    return {'response': text, 'route': f'chat/engine-{kind}', 'confidence': 0.85}


# ---------------------------------------------------------------- code
ASK_CODE = re.compile(r'(?i)\bwhat (?:does|will|would)\b.*\b(?:print|output|show|return|display|evaluate to)\b|'
                      r'\bwhat is the output\b|\bwhat gets printed\b|\bwhat(?:\'s| is) printed\b')


def code_engine(q):
    if not ASK_CODE.search(q):
        return None
    block = re.search(r'```(?:python|py)?\s*\n(.*?)```', q, re.S)
    if block:
        src = block.group(1).strip()
    else:
        snippets = re.findall(r'`([^`\n]+)`', q)
        if not snippets:
            return None
        lines = []
        for s in snippets:
            s = s.strip()
            try:
                compile(s, '<q>', 'exec')
            except SyntaxError:
                return None
            lines.append(s)
        last = lines[-1]
        if not re.match(r'^\s*print\s*\(', last):
            try:
                compile(last, '<q>', 'eval')
                lines[-1] = f'print({last})'
            except SyntaxError:
                pass
        src = '\n'.join(lines)
    if 'print' not in src:
        return None
    from .codegen.python_vm import run_script
    r = run_script(src, steps=20000)
    if r.get('status') == 'error':
        return out(f"It raises an error: **{r.get('error')}**: {r.get('message')}", 'code')
    if r.get('status') != 'ok':
        return None
    printed = r['printed'].rstrip('\n')
    text = f'It prints:\n\n```\n{printed}\n```'
    if re.search(r'\[\s*\[[^\]]*\]\s*\]\s*\*\s*\d', src):
        text += ('\n\n`[[...]] * n` makes n references to the **same** inner list, so changing one changes them all. '
                 'To get separate lists, use a comprehension, e.g. `[[0] for _ in range(3)]`.')
    elif re.search(r'^\s*(\w+)\s*=\s*(\w+)\s*$', src, re.M) and re.search(r'\.(?:append|extend|insert|pop|remove|clear|update)\(', src):
        text += '\n\nAssigning one list or dict to another name does not copy it: both names refer to the same object.'
    return out(text, 'code')


# ---------------------------------------------------------------- numbers
STATS = ('mean', 'average', 'median', 'mode', 'range', 'sum', 'total', 'minimum', 'maximum', 'min', 'max', 'standard deviation')


def _list(q):
    n = r'-?\d+(?:\.\d+)?'
    m = re.search(rf'({n}(?:\s*,\s*{n})+(?:\s*,?\s*(?:and|or)\s+{n})?)', q)
    if not m:
        return None
    return [Fraction(x) for x in re.findall(r'-?\d+(?:\.\d+)?', m.group(1))]


def _fmt(v):
    v = Fraction(v)
    return str(v.numerator) if v.denominator == 1 else f'{float(v):.2f}'.rstrip('0').rstrip('.')


def _stats(xs):
    s = sorted(xs)
    counts = {x: xs.count(x) for x in set(xs)}
    top = max(counts.values())
    modes = sorted(x for x, c in counts.items() if c == top) if top > 1 else []
    return {'mean': Fraction(sum(xs)) / len(xs), 'median': Fraction(statistics.median(s)), 'mode': modes,
            'range': max(xs) - min(xs), 'sum': sum(xs), 'minimum': min(xs), 'maximum': max(xs)}


def numbers_engine(q):
    ql = q.lower()
    asked = [w for w in STATS if re.search(rf'\b{w}\b', ql)]
    if not asked:
        return None
    xs = _list(q)
    if not xs or len(xs) < 3:
        return None
    st = _stats(xs)
    norm = {'average': 'mean', 'total': 'sum', 'min': 'minimum', 'max': 'maximum'}
    asked = list(dict.fromkeys(norm.get(w, w) for w in asked))
    if 'standard deviation' in asked:
        return None
    claim = re.search(r'(?i)\b(mean|average|median|mode|range|sum|total)\b[^.?!]{0,25}?\b(?:is|was|of|=)\s*(-?\d+(?:\.\d+)?)', q)
    lines = []
    if claim:
        stat, val = norm.get(claim.group(1).lower(), claim.group(1).lower()), Fraction(claim.group(2))
        if stat == 'mode':
            right = val in st['mode']
        else:
            right = st[stat] == val
        if right:
            lines.append(f"**Yes.** The {stat} is {_fmt(val)}.")
        else:
            real = ', '.join(_fmt(m) for m in st['mode']) or 'none (no value repeats)' if stat == 'mode' else _fmt(st[stat])
            lines.append(f"**No.** The {stat} is {real}, not {_fmt(val)}.")
            other = [k for k in ('mean', 'median', 'range', 'sum', 'maximum', 'minimum') if k != stat and st[k] == val]
            if other:
                k = other[0]
                why = f' ({_fmt(st["sum"])} / {len(xs)})' if k == 'mean' else ''
                lines.append(f"{_fmt(val)} is the **{k}**{why}" + (', pulled by the outlier ' + _fmt(max(xs) if max(xs) - st['median'] > st['median'] - min(xs) else min(xs)) if k == 'mean' and abs(st['mean'] - st['median']) > (st['range'] / 4) else '') + '.')
    for stat in asked:
        if claim and norm.get(claim.group(1).lower(), claim.group(1).lower()) == stat:
            continue
        if stat == 'mode':
            lines.append('Mode: ' + (', '.join(_fmt(m) for m in st['mode']) if st['mode'] else 'none (no value repeats)') + '.')
        else:
            lines.append(f"{stat.capitalize()}: {_fmt(st[stat])}.")
    s = sorted(xs)
    lines.append('Sorted: ' + ', '.join(_fmt(x) for x in s) + f'; mean = {_fmt(st["sum"])} / {len(xs)} = {_fmt(st["mean"])}; median = {_fmt(st["median"])}.')
    return out('\n'.join(lines), 'numbers')


# ---------------------------------------------------------------- money
CUR = r'(?:[$€£₪¥]|USD|EUR|GBP|ILS)'
AMT = rf'{CUR}\s?(\d[\d,]*(?:\.\d+)?)|(\d[\d,]*(?:\.\d+)?)\s?(?:{CUR}|dollars|euros|pounds|shekels)'


def money_engine(q):
    if not re.search(r'(?i)\bhow much\b|\btotal\b|\bwhat do (?:i|you|we) pay\b|\bfinal (?:price|cost)\b|\bwhat does it cost\b', q):
        return None
    if not re.search(CUR + r'|dollars|euros|pounds|shekels', q):
        return None
    symbol = (re.search(r'[$€£₪¥]', q) or [None])[0] if re.search(r'[$€£₪¥]', q) else ''
    events = []
    for m in re.finditer(rf'(?i){AMT}|(\d+(?:\.\d+)?)\s?%', q):
        events.append((m.start(), m))
    if not events:
        return None
    value = None
    steps = []
    used_money = 0
    total_money = 0
    cut = r'[.,;!?]|\band\b|\bthen\b'
    for pos, m in events:
        before = re.split(cut, q[:pos].lower())[-1]
        after = re.split(cut, q[m.end():].lower())[0]
        if m.group(3):                                   # a percentage
            p = Fraction(m.group(3))
            ctx = before + ' ' + after
            if value is None:
                return None
            if re.search(r'off|discount|reduc|sale|cheaper|less', ctx):
                value = value * (1 - p / 100)
                steps.append(f'− {_fmt(p)}%')
            elif re.search(r'tax|vat|tip|gratuity|service|interest|markup|surcharge|more', ctx):
                value = value * (1 + p / 100)
                steps.append(f'+ {_fmt(p)}%')
            else:
                return None
            continue
        total_money += 1
        amt = Fraction((m.group(1) or m.group(2)).replace(',', ''))
        if value is None:
            value = amt
            steps.append(_fmt(amt))
            used_money += 1
            continue
        ctx = before + ' ' + after
        if re.search(r'voucher|coupon|gift card|credit|rebate|refund|deposit paid|cashback|off\b', ctx):
            value -= amt
            steps.append(f'− {_fmt(amt)}')
        elif re.search(r'shipping|delivery|postage|fee|charge|handling|plus|added|extra', ctx):
            value += amt
            steps.append(f'+ {_fmt(amt)}')
        else:
            return None
        used_money += 1
    if value is None or len(steps) < 2 or used_money != total_money:
        return None
    working = ' '.join(steps)
    v = round(float(value), 2)
    total = f'{v:,.0f}' if v == int(v) else f'{v:,.2f}'
    return out(f'**{symbol}{total}**\n\nWorking (in the order given): {working} = {symbol}{total}', 'money')


# ---------------------------------------------------------------- note reading
NOTE = re.compile(r'(?is)\b(?:use only|using only|according to|based (?:only )?on)\s+(?:this|the following|the)\s+'
                  r'(?:note|text|email|message|passage|log|report)\s*:?\s*[\"“](.+?)[\"”]\s*(.*)$')


def _minutes(t):
    h, m = map(int, t.split(':'))
    return h * 60 + m


def _dur(a, b):
    d = (_minutes(b) - _minutes(a)) % (24 * 60)
    return f'{d} minutes' if d < 60 else f'{d // 60} h {d % 60} min ({d} minutes)'


WHO_STOP = {'did', 'does', 'was', 'were', 'is', 'the', 'it', 'a', 'an', 'this', 'that', 'performed', 'perform', 'do',
            'carried', 'out', 'made', 'make', 'had', 'has', 'have', 'of', 'to', 'in', 'on'}
NOT_NAMES = {'The', 'A', 'An', 'It', 'This', 'That', 'They', 'He', 'She', 'We', 'I', 'Order', 'Ticket', 'Server'}


def _agent(note, question):
    """The person the note names as doing the asked action, or None when the note does not say."""
    keys = [w.lower() for w in re.findall(r'[A-Za-z]+', question)[1:] if w.lower() not in WHO_STOP]
    stems = [re.sub(r'(?:ed|d|ing|s)$', '', k)[:5] for k in keys if len(k) > 2]
    for sentence in re.split(r'(?<=[.!?;])\s+', note):
        words = re.findall(r"[A-Za-z']+", sentence)
        for i, w in enumerate(words):
            if not any(s and w.lower().startswith(s) for s in stems):
                continue
            if i + 2 < len(words) and words[i + 1] == 'by' and words[i + 2][:1].isupper() and words[i + 2] not in NOT_NAMES:
                return words[i + 2]
            for j in (i - 1, i - 2):
                if j >= 0 and words[j][:1].isupper() and words[j] not in NOT_NAMES:
                    return words[j]
    return None


def note_engine(q):
    m = NOTE.search(q)
    if not m:
        return None
    note, ask = m.group(1), m.group(2)
    parts = [p.strip() for p in re.split(r'(?i),?\s+and\s+(?=how|who|when|what|where|which)|\?\s*', ask) if p.strip()]
    if not parts:
        return None
    times = re.findall(r'\b(\d{1,2}:\d{2})\b', note)
    answers = []
    for p in parts:
        pl = p.lower()
        if re.search(r'\bhow long\b', pl):
            if len(times) < 2:
                answers.append("The text doesn't give two times to measure how long.")
                continue
            answers.append(f'{_dur(times[0], times[-1])} (from {times[0]} to {times[-1]}).')
        elif pl.startswith('who'):
            name = _agent(note, p)
            if name:
                answers.append(f'{name} (the text says so).')
            else:
                answers.append(f"The text doesn't say who {p[4:].strip().rstrip('?')}.")
        else:
            return None
    if not answers:
        return None
    return out('\n'.join(f'- {a}' for a in answers), 'note')


# ---------------------------------------------------------------- words, counting, logic, clocks
def word_engine(q):
    m = re.search(r"(?i)\b(?:reverse|spell\s+\S+\s+backwards?|write\s+\S+\s+backwards?)\b.*?['\"‘“]([^'\"’”]+)['\"’”]", q) \
        or re.search(r"(?i)^\s*reverse\s+(?:the\s+)?(?:word|string|text)?\s*:?\s*([A-Za-z]+)\s*[.?!]?\s*$", q)
    if m and re.search(r'(?i)\breverse|backwards?\b', q):
        w = m.group(1)
        extra = ' (a palindrome: it reads the same both ways)' if w.lower() == w[::-1].lower() else ''
        return out(f'**{w[::-1]}**{extra}', 'word')
    m = re.search(r"(?i)\bhow many\s+(vowels|consonants|letters|times does (?:the letter )?['\"]?([a-z])['\"]? appear|"
                  r"(?:the )?letter ['\"]?([a-z])['\"]?s?|['\"]?([a-z])['\"]?'?s)\b.*?['\"‘“]([A-Za-z ]+)['\"’”]", q)
    if not m:
        return None
    what, word = m.group(1).lower(), m.group(5)
    letters = [c for c in word.lower() if c.isalpha()]
    if what.startswith('vowel'):
        hits = [c for c in letters if c in 'aeiou']
        label = 'vowels'
    elif what.startswith('consonant'):
        hits = [c for c in letters if c not in 'aeiou']
        label = 'consonants'
    elif what == 'letters':
        hits, label = letters, 'letters'
    else:
        ch = (m.group(2) or m.group(3) or m.group(4)).lower()
        hits = [c for c in letters if c == ch]
        label = f"'{ch}'s"
    shown = ', '.join(hits) if hits else 'none'
    return out(f"**{len(hits)}** {label} in '{word}' ({shown}).", 'word')


def count_engine(q):
    if not re.search(r'(?i)\bhow many (?:different |possible |unique )?(?:outfits|combinations|combos|meals|ways|options|choices|'
                     r'pairings|sandwiches|pizzas|menus|looks)\b', q):
        return None
    if re.search(r'(?i)\b(?:arrange|order|line up|seat|permutation|choose \d+|pick \d+|select \d+|without|at least|at most|repeat)\b', q):
        return None
    words = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10, 'twelve': 12}
    groups = re.findall(r'(?i)\b(\d+|' + '|'.join(words) + r')\s+(?:different\s+|kinds of\s+|types of\s+|pairs of\s+)?([a-z]+)', q)
    skip = {'of', 'each', 'at', 'a', 'the', 'and', 'or', 'from', 'to', 'in', 'is', 'are', 'for'}
    groups = [(int(n) if n.isdigit() else words[n.lower()], thing) for n, thing in groups if thing.lower() not in skip]
    if len(groups) < 2 or len(groups) > 5:
        return None
    total = 1
    for n, _ in groups:
        total *= n
    expr = ' × '.join(f'{n} {t}' for n, t in groups)
    return out(f'**{total}**: each choice is independent, so multiply: {expr} = {total}.', 'count')


def _sing(w):
    w = w.lower()
    if w.endswith('ies') or w.endswith('ie'):
        return w[:-3 if w.endswith('ies') else -2] + 'y'
    if w.endswith('es') and w[:-2].endswith(('s', 'x', 'z', 'ch', 'sh')):
        return w[:-2]
    return w[:-1] if w.endswith('s') and not w.endswith('ss') else w


def logic_engine(q):
    facts = re.findall(r'(?i)\b(all|every|no|some)\s+([a-z]+)\s+(?:are|is)\s+(?:a\s+|an\s+)?([a-z]+)', q)
    ask = re.search(r'(?i)\b(?:can|could|is it possible (?:for|that))\s+(?:a|an|any|some)?\s*([a-z]+)\s+(?:be|is)\s+(?:a|an)?\s*([a-z]+)\s*\?', q) \
        or re.search(r'(?i)\b(?:is|are)\s+(?:a|an|every|all)\s+([a-z]+)\s+(?:a|an)?\s*([a-z]+)\s*\?', q)
    if len(facts) < 2 or not ask:
        return None
    every = {}
    never = set()
    for kind, a, b in facts:
        a, b = _sing(a), _sing(b)
        if kind.lower() in ('all', 'every'):
            every.setdefault(a, set()).add(b)
        elif kind.lower() == 'no':
            never.add((a, b)); never.add((b, a))
    def up(x):
        seen, todo = {x}, [x]
        while todo:
            for y in every.get(todo.pop(), ()):
                if y not in seen:
                    seen.add(y); todo.append(y)
        return seen
    x, y = _sing(ask.group(1)), _sing(ask.group(2))
    if x not in every and not any(x in p for p in never):
        return None
    shown = {}
    for word in re.findall(r'[A-Za-z]+', q):
        shown.setdefault(_sing(word), word.lower())
    shown[x], shown[y] = ask.group(1).lower(), ask.group(2).lower()
    def n(k):
        w = shown.get(k, k)
        return w if k in (x, y) else _sing(w) if not w.endswith('ies') else w[:-1]
    ux = up(x)
    if y in ux:
        chain = ' → '.join(n(k) for k in sorted(ux, key=lambda k: len(up(k)), reverse=True))
        return out(f'**Yes**: every {n(x)} is a {n(y)} (chain: {chain}).', 'logic')
    for a in ux:
        for b in up(y):
            if (a, b) in never:
                via = f'Every {n(x)} is a {n(a)}, and no' if a != x else 'No'
                return out(f'**No.** {via} {n(a)} is a {n(b)}' + (f' (and every {n(y)} is a {n(b)})' if b != y else '')
                           + f', so a {n(x)} can never be a {n(y)}.', 'logic')
    return out(f"**Can't tell** from those statements: nothing links {n(x)} to {n(y)} either way.", 'logic')


def clock_engine(q):
    m = re.search(r'(?i)\b(?:leaves|departs|starts|begins|set off|sets off|takes off|at)\s+(?:at\s+)?(\d{1,2}):(\d{2})\b', q)
    d = re.search(r'(?i)\b(?:takes?|lasts?|for|of)\s+(?:(\d+)\s*h(?:ours?|rs?)?)?\s*(?:and\s+)?(?:(\d+)\s*m(?:inutes?|ins?)?)?', q)
    if not m or not d or not (d.group(1) or d.group(2)):
        return None
    if not re.search(r'(?i)\bwhen\b|\bwhat time\b', q) or not re.search(r'(?i)\barriv|\bend|\bfinish|\bland|\bget there|\bdone\b|\bover\b', q):
        return None
    start = int(m.group(1)) * 60 + int(m.group(2))
    add = int(d.group(1) or 0) * 60 + int(d.group(2) or 0)
    end = start + add
    days = end // 1440
    hh, mm = divmod(end % 1440, 60)
    nxt = ' **the next day**' if days == 1 else (f' **{days} days later**' if days > 1 else '')
    return out(f'**{hh:02d}:{mm:02d}**{nxt} ({m.group(1)}:{m.group(2)} + {add // 60} h {add % 60} min).', 'clock')


ENGINES = (code_engine, money_engine, numbers_engine, note_engine, word_engine, count_engine, logic_engine, clock_engine)


def reply(text, messages=None):
    for e in ENGINES:
        try:
            r = e(text)
        except Exception:
            r = None
        if r is not None:
            return r
    return None
