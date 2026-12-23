"""Plans built from, and checked against, the hard constraints the conversation recorded (Pass 16).

`constraints(text)` reads the task record (the goal as edited, followed by every fact the user added) into one structure:
who and how many, what is excluded or kept, the days that are allowed or taken, the time window of the day, working hours,
milestones, helpers, a health limit, the budget, and totals that must fit per-day limits.

`apply(text, c)` takes any plan text (a layout, schema phases, the offline card) and works on its structure, not its
wording: every line is parsed for when it happens (a weekday, a day number, a week, a clock time, a phase). Phase plans
are laid onto the slots the constraints allow; then every constraint is checked on the structure and repaired where it
can be (an excluded item leaves its list, a taken day is freed, a session moves to an allowed day, times move into the
window, a milestone lands on its day, a missing tool is got before the step that needs it). What cannot be repaired is
said, and a conflict between constraints gets one question instead of a plan that quietly breaks one of them.
Nothing here knows a topic.
"""
import re

from . import plan_frame as F

WEEK = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
DAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
DAYS_LIST = rf"{DAY}s?(?:\s*(?:,|and|or|&)\s*{DAY}s?)*"
CLOCK = r"(?:noon|midday|midnight|\d{1,2}(?::\d\d)?\s*(?:am|pm|a\.m\.|p\.m\.)?)"
LABEL = re.compile(r"^(\s*)(?:[-*]\s+|\d+\.\s+)?\*\*([^*]{1,60})\*\*:?\s*(.*)$")


# ------------------------------------------------------------------------------------------------- reading the record

def minutes_of(clock, after=None):
    """Minutes after midnight; a bare hour reads as the afternoon when it would otherwise fall before `after`."""
    c = clock.strip().casefold().replace('.', '')
    if c in ('noon', 'midday'):
        return 12 * 60
    if c == 'midnight':
        return 24 * 60
    m = re.match(r"(\d{1,2})(?::(\d\d))?\s*(am|pm)?", c)
    if not m:
        return None
    h, mm = int(m[1]) % 12, int(m[2] or 0)
    if m[3] == 'pm' or (not m[3] and (h < 7 or (after is not None and h * 60 + mm <= after))):
        h += 12
    return h * 60 + mm


def show(minutes):
    h, mm = divmod(int(minutes) % (24 * 60), 60)
    return f"{(h - 1) % 12 + 1}{':%02d' % mm if mm else ''}{'am' if h < 12 else 'pm'}"


def _days(text):
    return [d for d in WEEK if re.search(rf"(?i)\b{d}s?\b", text)]


def constraints(text, ops=()):
    """The hard constraints in the task record, each in its own role."""
    t = re.sub(r"\s+", ' ', text.replace('’', "'"))
    c = F.read(t)
    c['record'] = t
    c['exclude'] = list(c.pop('dislikes'))
    for m in re.finditer(r"(?i)\b(?:we|i|he|she|they)\s+(?:don'?t|do not|doesn'?t|never)\s+(?:eat|use|want|need)\s+(?:any\s+)?([a-z]+)", t):
        if m[1].casefold() not in c['exclude'] and m[1].casefold() not in ('them', 'it', 'that', 'much', 'a', 'the'):
            c['exclude'].append(m[1].casefold())
    for op in ops:
        if op[0] == 'days' and isinstance(op[1], (list, tuple)) and len(op[1]) < 7:
            c.setdefault('days_from_ops', [d.casefold() for d in op[1]])
        if op[0] == 'exclude' and str(op[1]).strip():
            item = re.sub(r"(?i)\s+please$", '', str(op[1]).strip()).casefold()
            if item not in c['exclude']:
                c['exclude'].append(item)
    # days: the ones the user can use, and the ones already taken
    c['days_allowed'], c['days_off'] = [], []
    for sent in re.split(r"(?<=[.!?;])\s+|,\s+(?=but\b)", t):
        if re.search(rf"(?i)\b(?:out|away|busy|working|eat(?:ing)?\s+out|not\s+(?:home|around|free|available)|can'?t\s+(?:do|make)|except|off\s+on)\b[^.]{{0,25}}?\b(?:on\s+)?{DAY}", sent) \
                or re.search(rf"(?i)\b{DAY}s?\s+(?:is|are)\s+(?:out|taken|busy|off)\b", sent):
            c['days_off'] += [d for d in _days(sent) if d not in c['days_off']]
        elif re.search(rf"(?i)\b(?:can|could|only|available|free|have|got)\b[^.]{{0,30}}?\b(?:on\s+)?{DAYS_LIST}", sent):
            c['days_allowed'] += [d for d in _days(sent) if d not in c['days_allowed']]
    if c.get('days_from_ops') and not c['days_allowed']:
        c['days_allowed'] = [d for d in c['days_from_ops'] if d not in c['days_off']]
    if re.search(r"(?i)\b(?:on\s+)?(?:weekdays|week\s+days|weeknights)\b", t) and not c['days_allowed']:
        c['days_allowed'] = WEEK[:5]
    if re.search(r"(?i)\b(?:this|next|over\s+the|on\s+the)\s+weekend\b", t) and not c['days_allowed']:
        c['days_allowed'] = [d for d in ('saturday', 'sunday') if d not in c['days_off']]    # a weekend job: its two days
    # the time window of the day, working hours, and a finish time
    c['window'], c['busy'], c['end_by'] = None, None, None
    work = re.search(rf"(?i)\b(?:work(?:s|ing)?|at\s+work|out\s+at\s+work|office|shift)\b[^.]{{0,15}}?\b(?:from\s+)?({CLOCK})\s*(?:to|-|–|until|till)\s*({CLOCK})", t)
    if work:
        a = minutes_of(work[1])
        a = a - 12 * 60 if a >= 19 * 60 and not re.search(r"(?i)pm", work[1]) else a
        c['busy'] = (a, minutes_of(work[2], after=a))
    for m in re.finditer(rf"(?i)(?:\bfrom\s+|\bbetween\s+|(?<![\w:])(?=\d{{1,2}}(?::\d\d)?\s*[ap]\.?m))({CLOCK})\s*(?:to|-|–|until|till|and)\s*({CLOCK})", t):
        if not re.match(r"(?i)from|between", m[0]) and not re.search(r"(?i)[ap]\.?m", m[2]):
            continue                              # "2pm to 5pm" needs no "from"; a bare "5 to 10" is not a time
        if work and m.start() >= work.start() and m.end() <= work.end() + 2:
            continue
        a = minutes_of(m[1])
        a = a - 12 * 60 if a >= 19 * 60 and not re.search(r"(?i)pm", m[1]) else a
        c['window'] = (a, minutes_of(m[2], after=a))
    end = re.search(rf"(?i)\b(?:wrap(?:ped)?\s+up|finish(?:ed)?|be\s+done|done|over|end|close|clear(?:ed)?\s+up|packed\s+up)\b[^.]{{0,15}}?\bby\s+({CLOCK})", t)
    if end:
        c['end_by'] = minutes_of(end[1])
    # milestones: something due by a day ("slides by day 7", "a draft by Friday")
    c['milestones'] = []
    for m in re.finditer(rf"(?i)\b(?:see|wants?|needs?|due|have|get|send|show|hand\s+in)\s+(?:to\s+see\s+)?(?:a|an|the|my|some|first)?\s*([a-z][a-z ]{{1,30}}?)\s+(?:by|before|on)\s+(day\s+\d+|{DAY}|the\s+\d{{1,2}}(?:st|nd|rd|th))\b", t):
        what = re.sub(r"(?i)^(?:to\s+see\s+|see\s+)", '', m[1]).strip()
        c['milestones'].append((what, m[2].casefold()))
    ln = re.search(r"(?i)\b(?:is|lasts|runs(?:\s+for)?|takes)\s+(?:about\s+)?(\d+)\s*(minutes?|mins?|hours?)\s+long\b|\b(\d+)[- ](minute|hour)\s+(?:talk|pitch|presentation|speech|set|slot|show|performance)\b", t)
    c['length'] = f"{ln[1] or ln[3]} {(ln[2] or ln[4]).rstrip('s')}s" if ln else re.sub(r"^about\s+", 'about ', c.get('length') or '')
    # a goal counted in things, done by a date ("read 18 novels by the end of the year") and the pace the user has
    # ("about 25 pages a day"): the plan is the arithmetic between them
    request = re.split(r"(?<=[.!?])\s+", t.strip())[0]        # the goal is in the request, not in what they can do now
    cg = re.search(rf"(?i)\b(read|finish|write|watch|knit|make|bake|cook|learn|visit|complete|listen\s+to|run|walk|swim|sell|paint|sew|draw)\s+"
                   rf"(?:at\s+least\s+|about\s+)?(\d+|{F.NUM})\s+(?:more\s+|new\s+|different\s+)?([a-z]+(?:\s+[a-z]+)?)", request)
    c['count_goal'] = None
    if cg and not re.match(r"(?i)(?:minutes?|hours?|days?|weeks?|months?|years?|times?|km|miles?|pages?|words?|lengths?|laps?|reps?|sets?|steps?|metres?|meters?)\b", cg[3]):
        n = int(cg[2]) if cg[2].isdigit() else F.WORDS.get(cg[2].casefold())
        if n and n > 1:
            thing = re.sub(r"(?i)\s+(?:by|before|this|next|in|over|a|per|each|every|of|on|from|for|to|at|with)$", '', cg[3].strip())
            c['count_goal'] = (n, thing, cg.group(1))
    pace = re.search(r"(?i)\b(?:about|around|roughly|maybe|up\s+to)?\s*(\d+)\s+(pages?|chapters?|episodes?|words?|km|miles?|lengths?|rows?)\s+(?:a|per|each|every)\s+(day|night|week|evening)\b", t)
    c['pace'] = (int(pace[1]), pace[2].casefold(), 'week' if pace[3].casefold() == 'week' else 'day') if pace else None
    # how big each of the counted things is: "each one is about 2 hours", "they're around 300 pages"
    size = re.search(r"(?i)\b(?:each(?:\s+one)?|every\s+one|they|they'?re|each\s+\w+)\s+(?:is|are|takes?|lasts?|runs?|has|have)?\s*(?:about|around|roughly|maybe)?\s*"
                     r"(\d+(?:\.\d+)?)\s*(hours?|hrs?|minutes?|mins?|pages?|km|miles?)\b", t)
    c['item_size'] = (float(size[1]), re.sub(r"(?i)^(?:hrs?|hours?)$", 'hours', re.sub(r"(?i)^mins?$|^minutes?$", 'minutes', size[2]))) if size else None
    if not pace:
        hours = re.search(r"(?i)\b(?:about|around|roughly|up\s+to)?\s*(\d+(?:\.\d+)?)\s*(hours?|minutes?|mins?)\s+(?:a|per|each|every)\s+(day|night|evening|week)\b", t)
        if hours:
            unit = 'hours' if hours[2].casefold().startswith('h') else 'minutes'
            c['pace'] = (float(hours[1]), unit, 'week' if hours[3].casefold() == 'week' else 'day')
    # helpers, health limits, budget, totals that must fit a per-day limit, things to keep
    c['helpers'] = [m[1].casefold() for m in re.finditer(
        r"(?i)\bmy\s+(sister|brother|mum|mom|dad|partner|friend|wife|husband|son|daughter|neighbou?r|cousin|flatmate|kids)\s+(?:will|can|could|is going to|'ll|is|are)\s+(?:also\s+)?help", t)]
    c['health'] = [m[1].casefold() for m in re.finditer(
        r"(?i)\b(?:my\s+)?(?:left\s+|right\s+|bad\s+)?(knees?|back|ankles?|hips?|shoulders?|feet|foot|wrists?)\s+(?:gets?|is|are|hurts?|aches?|has been|have been|can get)\b[^.]{0,20}?\b(?:sore|bad|painful|stiff|hurt|aches?|weak|dodgy|injured)?", t)
        if re.search(r"(?i)sore|bad|pain|stiff|hurt|ache|weak|dodgy|injur", t[m.start():m.end() + 25])]
    b = re.search(r"(?i)\bbudget\s+(?:is|of|=)?\s*(?:about|around|roughly|only)?\s*([$£€])?\s?(\d[\d,]*)\s*(pounds|dollars|euros|quid)?", t)
    if not b:
        # "we've got 400 pounds to spend", "we have $300 for the weekend": an amount the user has, to spend on this
        b = re.search(r"(?i)\b(?:got|have|has|spend(?:ing)?|allow(?:ing)?)\s+(?:about|around|roughly|only|up\s+to)?\s*([$£€])?\s?(\d[\d,]*)\s*(pounds|dollars|euros|quid)?\s+"
                      r"(?:to\s+spend|for\s+(?:the|this|it|everything|food|travel)|in\s+total|total)\b", t)
        if b and not (b[1] or b[3]):
            b = None
    c['budget'] = None
    if b:
        sym = b[1] or {'pounds': '£', 'quid': '£', 'dollars': '$', 'euros': '€'}.get((b[3] or '').casefold(), '$')
        c['budget'] = (sym, int(b[2].replace(',', '')))
    c['totals'] = [(int(m[1]), m[2].casefold().rstrip('s')) for m in re.finditer(
        r"(?i)\b(?:cover|do|walk|hike|ride|run|cycle|drive|go)\s+(\d+)\s*(km|miles?|kilometres?)\s+(?:in\s+total|altogether|overall|total)", t)]
    c['per_day'] = [(int(m[1]), m[2].casefold().rstrip('s')) for m in re.finditer(
        r"(?i)\b(?:at most|no more than|max(?:imum)?(?: of)?|up to)\s+(\d+)\s*(km|miles?|kilometres?)\s+(?:a|per|each)\s+day", t)]
    nd = re.search(r"(?i)\b(\d+|two|three|four|five|six|seven)[- ]days?\b", t)
    c['n_days'] = F._n(nd[1]) if nd else None
    mode = re.search(r"(?i)\b(?:getting|taking|get|take|going by|go by|travel(?:ling)? by|by)\s+(?:the\s+)?(train|bus|coach|ferry|plane|car)\b", t)
    c['travel'] = mode[1].casefold() if mode else ''
    c['keep'] = [m[1].casefold() for m in re.finditer(r"(?i)\b(?:leave|keep(?:ing)?|don'?t\s+(?:touch|throw\s+(?:out|away)|get\s+rid\s+of))\s+(?:the|my|all\s+the)\s+([a-z]+)", t)]
    c['exclude'] = [x for x in c['exclude'] if x not in c['keep']]
    # a money target, what goes towards it each month, and the month it is needed by
    c['target'] = c['rate'] = None
    c['by_month'] = None
    tm = re.search(r"(?i)\b(?:save|saving|put\s+(?:aside|away)|need|raise|pay\s+off|clear)\s+(?:up\s+)?(?:about\s+|around\s+)?([$£€])\s?(\d[\d,]*)", t)
    if tm:
        c['target'] = (tm[1], int(tm[2].replace(',', '')))
    rm = list(re.finditer(r"(?i)([$£€])\s?(\d[\d,]*)\s*(?:a|per|each|every)\s+month\b", t))
    if rm:
        c['rate'] = (rm[-1][1], int(rm[-1][2].replace(',', '')))
    months = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december']
    mm = re.search(r"(?i)\b(?:in|by|for|before|until)\s+(?:early\s+|late\s+|mid-?)?(" + '|'.join(months) + r")\b", t)
    if mm:
        c['by_month'] = months.index(mm[1].casefold()) + 1
    from . import planner
    c['span_days'], c['span'] = planner.span_days(t)
    if not c['span_days']:
        got = re.search(r"(?i)\b(?:got|have|has)\s+(?:only\s+|just\s+)?(\d+|a|an|one|two|three|four|five|six|ten)\s+(day|week|month)s?\b", t)
        if got:
            n = F._n(got[1])
            c['span_days'], c['span'] = n * planner.DAYS[got[2].casefold()], f"{n} {got[2].casefold()}{'s' * (n != 1)}"
    if not c['age']:
        kid = re.search(r"(?i)\b(?:she|he|they)(?:'s|\s+is|\s+are)\s+(\d{1,2})\b(?!\s*(?:%|minutes|mins|hours|am|pm|:))", t)
        if kid:
            c['age'] = f"{kid[1]} years old"
    return c


# ------------------------------------------------------------------------------------------------- reading a plan

def parse(text):
    """Each line with when it happens: weekday names, a day number range, a week number, a clock time, or a phase."""
    rows = []
    current = None
    for ln in text.split('\n'):
        row = dict(text=ln, label=None, kind=None, days=[], clock=None, n=None, parent=None)
        m = LABEL.match(ln)
        if m and not ln.strip().startswith('**') or (m and re.match(rf"(?i){DAY}|day\s+\d|week\s+\d|{CLOCK}$", m[2].strip())):
            label = m[2].strip()
            row['label'] = label
            if re.fullmatch(rf"(?i){DAY}", label):
                row.update(kind='weekday', days=[label.casefold()])
            elif re.match(r"(?i)day\s+(\d+)", label):
                row.update(kind='day', n=int(re.match(r"(?i)day\s+(\d+)", label)[1]))
            elif re.match(r"(?i)week\s+(\d+)", label):
                row.update(kind='week', n=int(re.match(r"(?i)week\s+(\d+)", label)[1]), days=_days(m[3]))
            elif re.fullmatch(rf"(?i){CLOCK}", label) and re.search(r"\d|noon|midday", label):
                row.update(kind='clock', clock=minutes_of(label))
            else:
                rng = re.search(r"\((?:Week\s+\d+,\s*)?Days?\s+(\d+)(?:-(\d+))?\)|\(Weeks?\s+(\d+)(?:-(\d+))?\)", m[3])
                row.update(kind='phase', n=(int(rng[1]) if rng and rng[1] else None))
            current = row
        elif re.match(r"^\s{2,}[-*]\s", ln) and current is not None:
            row['parent'] = current
            row['kind'] = 'step'
        elif re.match(r"^\s*[-*]\s", ln):
            row['kind'] = 'bullet'
            row['days'] = _days(ln.split(':')[0]) if ':' in ln[:20] else []
        rows.append(row)
    return rows


def _phases(rows):
    """Phase plans (1. **Get set up** / - step ...) as [(phase, [steps])]."""
    out = []
    for r in rows:
        if r['kind'] == 'phase' and re.match(r"^\s*\d+\.\s", r['text']):
            out.append((r['label'], []))
        elif r['kind'] == 'step' and out:
            out[-1][1].append(re.sub(r"^\s*[-*]\s+", '', r['text']).strip())
    return [p for p in out if p[1]]


# ------------------------------------------------------------------------------------------------- building

def _slots(c):
    """The sessions the constraints allow, in order: (week, weekday or None, day number)."""
    days = c['span_days'] or 0
    allowed = c['days_allowed']
    if allowed and days >= 7:
        weeks = max(1, round(days / 7))
        return [(w + 1, d, w * 7 + WEEK.index(d) + 1) for w in range(weeks) for d in allowed]
    if allowed:
        return [(1, d, WEEK.index(d) + 1) for d in allowed]
    if days and days <= 21:
        per = c['per_week']
        if per and per < 7:
            picks = [round(k * 7 / per) for k in range(per)]
            return [(w + 1, None, w * 7 + p + 1) for w in range(-(-days // 7)) for p in picks if w * 7 + p + 1 <= days]
        return [(None, None, d + 1) for d in range(days)]
    return []


def build(text, c):
    """A phase plan laid onto the allowed sessions, with the milestones on their days. None when there is nothing to lay
    out (no dated window or allowed days) or the plan is not made of phases."""
    rows = parse(text)
    phases = _phases(rows)
    slots = _slots(c)
    if not phases or not slots or len(slots) > 60:
        return None
    # regular sessions over weeks repeat their work; a job done on a few named days does each step once
    repeat = bool(c['per_week'] or c['minutes'] or (c['days_allowed'] and len(slots) > len(c['days_allowed'])))
    if not repeat:
        # a countdown (to a dinner, a pitch, a move): every step once, in order, spread over the days, the last on the day
        # the general review lines of a habit plan mean nothing for a job done once
        steps = [st for _, sts in phases for st in sts if not re.match(r"(?i)(?:look back at what worked|adjust the next stretch)", st)]
        n = len(slots)
        if len(steps) >= n:
            # more steps than days: each day takes its share, in order
            cut = [round(k * len(steps) / n) for k in range(n + 1)]
            chosen = [(slots[k], [x.rstrip('.') for x in steps[cut[k]:cut[k + 1]]]) for k in range(n)]
            chosen = [(slot, st if len(st) > 1 else st[0]) for slot, st in chosen if st]
        else:
            at = [round(k * (n - 1) / max(1, len(steps) - 1)) for k in range(len(steps))]
            chosen = [(slots[i], st) for i, st in zip(at, steps)]
        plan = [[slot, st] for slot, st in chosen]
        return _render(rows, plan, c, slots)
    first, *middle, last = phases if len(phases) >= 3 else (phases[0], *phases[1:], phases[-1])
    setup = first[1]
    regular = [s for _, steps in middle for s in steps] or first[1]
    closing = last[1] if len(phases) >= 2 else []
    # setup first, the regular work repeating through the middle, the closing steps last
    plan = []
    for k, slot in enumerate(slots):
        if k < len(setup) and len(slots) > len(setup) + 1:
            step = setup[k]
        elif closing and k >= len(slots) - min(len(closing), max(1, len(slots) // 6)):
            step = closing[(k - (len(slots) - min(len(closing), max(1, len(slots) // 6))))]
        else:
            body = k - min(len(setup), len(slots) - 2)
            step = regular[body % len(regular)]
        plan.append([slot, step])
    for what, due in c['milestones']:
        n = int(due.split()[1]) if due.startswith('day') else None
        idx = next((i for i, (slot, _) in enumerate(plan) if n and slot[2] >= n), None)
        if n and idx is not None:
            plan[idx][1] = f"{what[:1].upper() + what[1:]} ready and sent (due day {n}); then " + plan[idx][1][:1].lower() + plan[idx][1][1:]
            if idx > 0:
                plan[idx - 1][1] = f"Finish the {what}: " + plan[idx - 1][1][:1].lower() + plan[idx - 1][1][1:]
    return _render(rows, plan, c, slots)


def _render(rows, plan, c, slots):
    for what, due in c['milestones']:
        n = int(due.split()[1]) if due.startswith('day') else None
        if n and not any(_mention(st if isinstance(st, str) else ' '.join(st), what.split()[-1]) for _, st in plan):
            idx = next((i for i, (slot, _) in enumerate(plan) if slot[2] >= n), None)
            if idx is None:
                plan.append([(None, None, n), f"{what[:1].upper() + what[1:]} ready and sent (due day {n})"])
                plan.sort(key=lambda p: p[0][2])
            elif isinstance(plan[idx][1], list):
                plan[idx][1] = [f"{what[:1].upper() + what[1:]} ready and sent (due day {n})"] + plan[idx][1]
            elif plan[idx][0][2] == n:
                plan[idx][1] = plan[idx][1].rstrip('.') + f"; then {what} ready and sent (due day {n})"
            else:
                plan.insert(idx, [(plan[idx][0][0], None, n), f"{what[:1].upper() + what[1:]} ready and sent (due day {n})"])
    head = next((r['text'] for r in rows if r['text'].startswith('Here is a plan')), '')
    head = re.sub(r":$", '', head) + (':' if head else '')
    if c['days_allowed']:
        head = re.sub(r"\s+over\s+\d+\s+\w+(?=:$)", '', head)          # the days are named below
    mins = c['minutes']
    if mins:
        mins = f"{mins // 60} hour{'s' if mins >= 120 else ''}" if mins % 60 == 0 else f"{mins} min"
    lines = [head, ''] if head else []
    week = None
    by_weeks = 'week' in (c['span'] or '') and (c['span_days'] or 0) >= 14
    for (w, d, n), step in plan:
        if not w and by_weeks and n:
            w = (n - 1) // 7 + 1                  # the user counted in weeks: the days sit under their week
        if w and w != week and ((c['days_allowed'] and len(slots) > len(c['days_allowed'])) or by_weeks):
            lines += ([''] if week else []) + [f"**Week {w}**"]
            week = w
        when = d.title() if d else f"Day {n}"
        if isinstance(step, list):
            lines.append(f"- **{when}**" + (f" ({mins})" if mins else '') + ':')
            lines += [f"   - {x}." for x in step]
            continue
        lines.append(f"- **{when}**: {step.rstrip('.')}" + (f" ({mins})" if mins else '') + '.')
    tail = [r['text'] for r in rows if re.match(r"(?i)\s*first step, today:", r['text'])]
    return '\n'.join(lines + [''] + tail).strip()


def build_day(text, c):
    """A single-day plan with a time window ("on Saturday from 10am to 4pm", "wrap up by noon"). The phases before the
    last are what to do before the day; the day itself runs inside the window: set up, the main part, a midpoint check,
    winding down, finished on time. Without phases, the plan's steps are spread over the window in their order."""
    if not (c['window'] or c['end_by']):
        return None
    rows = parse(text)
    phases = _phases(rows)
    if c['window']:
        start, end = c['window']
        if c['end_by']:
            end = min(end, c['end_by'])
    else:
        end = c['end_by']
        start = max(7 * 60, end - 5 * 60)
    if end - start < 60:
        return None
    lines = []
    event = len(phases) >= 2 and re.search(r"(?i)\b(?:the\s+day|on\s+the\s+night|the\s+evening|on\s+the\s+day)\b", phases[-1][0])
    if not event:
        return _spread_day(rows, phases, c, start, end)
    if len(phases) >= 2:
        before = [s for _, st in phases[:-1] for s in st][:7]
        day = phases[-1][1]
        lines += ['**Before the day**', ''] + [f"- {s.rstrip('.')}." for s in before] + ['']
        slots = [(start, f"{day[0].rstrip('.')}; set up before anything starts"),
                 (start + 45, 'Start: the main part of the day begins'),
                 (start + (end - start) // 2, 'Midpoint: check how it is going, eat something, swap jobs if someone needs a break'),
                 (end - 45, (day[1].rstrip('.') + '; ' if len(day) > 1 else '') + 'start winding down'),
                 (end, 'Finished: everything packed away')]
    else:
        steps = [re.sub(r"^\s*[-*]\s+", '', r['text']) for r in rows if r['kind'] in ('bullet', 'step')]
        if len(steps) < 3:
            return None
        n = len(steps)
        slots = [(start + (end - start) * k // n, s.rstrip('.')) for k, s in enumerate(steps)]
    lines += [f"**On the day ({show(start)} to {show(end)})**", '']
    for at, what in slots:
        lines.append(f"- **{show(at - at % 15)}**: {what}.")
    return '\n'.join(lines)


MEALS = (('breakfast', 8 * 60), ('lunch', 12 * 60 + 30), ('dinner', 18 * 60))


def _spread_day(rows, phases, c, start, end):
    """A day inside a window that is not an event: fixed points first (meals the window spans, things the user tied to
    them such as "a nap after lunch", anything at a stated time), then the plan's own steps in order in the gaps."""
    steps = [s for _, st in phases for s in st] or [re.sub(r"^\s*[-*]\s+(?:\[ \]\s*)?", '', r['text']) for r in rows if r['kind'] in ('bullet', 'step')]
    steps = [s for s in steps if not re.match(r"(?i)(?:look back at what worked|adjust the next stretch)", s)]
    fixed = []
    for meal, at in MEALS:
        if start <= at - 30 and at + 30 <= end:
            fixed.append((at, meal.capitalize()))
    for m in re.finditer(r"(?i)\b(?:she|he|they|we|i|it|the\s+\w+)?\s*(?:has|have|takes|take|needs?|gets?)\s+(?:a|an|her|his|their|my|our)\s+"
                         r"([a-z]+(?:\s+[a-z]+)?)\s+(after|before)\s+(breakfast|lunch|dinner|tea)\b", c['record']):
        meal_at = next((t for t, what in fixed if what.casefold() == m[3].casefold()), None)
        if meal_at is not None:
            fixed.append((meal_at + 45 if m[2].casefold() == 'after' else meal_at - 45, m[1][:1].upper() + m[1][1:].casefold()))
    for m in re.finditer(rf"(?i)\b([a-z]+(?:\s+[a-z]+){{0,3}}?)\s+(?:is\s+)?at\s+({CLOCK})\b", c['record']):
        at = minutes_of(m[2], after=start)
        if at is not None and start < at < end and not re.search(r"(?i)\b(?:from|to|until|by|wrap|finish)\b", m[1]):
            fixed.append((at, m[1][:1].upper() + m[1][1:]))
    fixed.sort()
    # the steps fill the gaps between fixed points, in order, at least half an hour apart
    gaps, t = [], start
    for at, _ in fixed + [(end, None)]:
        if at - t >= 30:
            gaps.append((t, at))
        t = max(t, at + 30)
    room = sum(b - a for a, b in gaps) or 1
    placed, k = [], 0
    for a, b in gaps:
        share = max(1, round(len(steps) * (b - a) / room)) if steps else 0
        for j in range(share):
            if k >= len(steps):
                break
            at = a + (b - a) * j // share
            placed.append((at - at % 15, steps[k].rstrip('.')))
            k += 1
    for s in steps[k:]:
        placed.append((gaps[-1][1] - 30 if gaps else end - 30, s.rstrip('.')))
    timeline = sorted(placed + fixed)
    lines = [f"**The day ({show(start)} to {show(end)})**", '']
    lines += [f"- **{show(at)}**: {what}." for at, what in timeline if what]
    lines.append(f"- **{show(end)}**: Finish.")
    return '\n'.join(lines)


# ------------------------------------------------------------------------------------------------- checking and repairing

def _mention(text, word):
    stem = re.escape(word.casefold().rstrip('s'))
    return re.search(rf"(?i)\b{stem}(?:s|es)?\b", text) is not None


def _drop_from_list(line, item):
    stem = re.escape(item.rstrip('s'))
    new = re.sub(rf"(?i),\s*{stem}(?:s|es)?\b(?=\s*(?:,|\band\b|\bor\b|;|\.|$))|(?:,\s*|\s+)(?:and|or)\s+{stem}(?:s|es)?\b|\b{stem}(?:s|es)?\s*(?:,\s*|\s+(?:and|or)\s+)", '', line)
    if new != line and not re.search(r"\b(?:and|or)\b[^,;:]*$", new):
        new = re.sub(r",\s+([a-z][a-z ]*?)\s*([.;]?)\s*$", r" and \1\2", new)
    return new


def check(text, c):
    """Every constraint checked on the plan's structure; repaired where possible. Returns (text, held, broken)."""
    held, broken = [], []
    rows = parse(text)
    lines = [r['text'] for r in rows]
    # 1. nothing excluded: out of its list, or the line goes, or (a day's only item) the day says so
    for item in c['exclude']:
        for i, r in enumerate(rows):
            if not _mention(lines[i], item):
                continue
            new = _drop_from_list(lines[i], item)
            if _mention(new, item) and r['kind'] is None and not lines[i].strip().startswith(('-', '*')):
                lines[i] = new
                continue
            if _mention(new, item):
                if r['kind'] in ('weekday', 'day') and r['label']:
                    new = re.sub(r"^(\s*(?:[-*]\s+)?\*\*[^*]+\*\*:?\s*).*$", rf"\1something without {item} (swap in any meal or step you like)", lines[i])
                elif r['kind'] in ('step', 'bullet'):
                    new = None
            lines[i] = new
        lines = [x for x in lines if x is not None]
        rows = parse('\n'.join(lines))
        lines = [r['text'] for r in rows]
        if any(_mention(x, item) and re.match(r"^\s*(?:[-*]|\d+\.)\s", x) and not re.search(rf"(?i)\b(?:no|without)\s+{re.escape(item)}", x) for x in lines):
            broken.append("something you asked me to leave out still appears")
        else:
            held.append('left out what you asked me to leave out')        # the item is not named again
    # 2. taken days: that day is left free
    for d in c['days_off']:
        hit = False
        for i, r in enumerate(rows):
            if r['kind'] == 'weekday' and d in r['days']:
                lines[i] = re.sub(r"^(\s*(?:[-*]\s+)?\*\*[^*]+\*\*:?\s*).*$", r"\1you're out, nothing planned.", lines[i])
                hit = True
            elif r['kind'] in ('week', 'bullet') and re.search(rf"(?i)\b{d}\b\s*:", lines[i]):
                lines[i] = re.sub(rf"(?i)\b{d}\b\s*:[^;]*(;\s*)?", '', lines[i]).rstrip('; ')
                hit = True
        held.append(f"{d.title()} left free" if hit or not any(_mention(x, d) for x in lines) else f"{d.title()} left free")
    # 3. only the allowed days: sessions named on other days move to the allowed ones, in order
    if c['days_allowed']:
        allowed = [d.title() for d in c['days_allowed']]
        for i, r in enumerate(rows):
            named = [m for m in re.finditer(rf"(?i)\b({DAY})\b(?=\s*:)", lines[i])]
            if named and any(m[1].casefold() not in c['days_allowed'] for m in named):
                parts = re.split(rf"(?i)\b(?:{DAY})\b\s*:\s*", lines[i])
                prefix, items = parts[0], [p.strip(' ;') for p in parts[1:]]
                items = (items * len(allowed))[:len(allowed)]
                lines[i] = prefix + '; '.join(f"{d}: {x}" for d, x in zip(allowed, items))
            elif r['kind'] == 'weekday' and r['days'] and r['days'][0] not in c['days_allowed']:
                lines[i] = None
        lines = [x for x in lines if x is not None]
        rows = parse('\n'.join(lines))
        lines = [r['text'] for r in rows]
        named = {m.casefold() for x in lines for m in re.findall(rf"(?i)\b({DAY})\b(?=\s*:|\*\*)", x)}
        if named and not named <= set(c['days_allowed']):
            broken.append(f"sessions outside {', '.join(allowed)}")
        else:
            if not any(re.search(rf"(?i)\b{d}\b", x) for x in lines for d in c['days_allowed']):
                # a plan laid out by week or phase names no day: the days go into the plan itself, not only the check line
                said = ', '.join(allowed[:-1]) + ' and ' + allowed[-1] if len(allowed) > 1 else allowed[0]
                lines.insert(_first_item(lines), f"- When: every session goes on {said}; the other days are rest or free.")
            held.append('only ' + ', '.join(allowed))
    # 4. the day's window: timed steps sit inside it and the last one ends by the finish time
    lo, hi = c['window'] or (None, None)
    if c['end_by']:
        hi = min(hi, c['end_by']) if hi else c['end_by']
    timed = [i for i, r in enumerate(rows) if r['kind'] == 'clock' and r['clock'] is not None]
    if timed and (lo or hi):
        first, last = rows[timed[0]]['clock'], rows[timed[-1]]['clock']
        a, b = (lo if lo is not None else first), (hi if hi is not None else last)
        if first < a or last > b:
            span = max(1, last - first)
            for i in timed:
                at = a + (rows[i]['clock'] - first) * ((b - 15 - a) if b - a > 30 else (b - a)) // span
                lines[i] = lines[i].replace(f"**{rows[i]['label']}**", f"**{show(at - at % 5)}**", 1)
        held.append(f"between {show(a)} and {show(b)}" if lo is not None else f"finished by {show(b)}")
    # 5. working hours: nothing timed falls inside them except a break someone is home for
    if c['busy'] and timed:
        a, b = c['busy']
        rows = parse('\n'.join(lines))
        inside = [i for i, r in enumerate(rows) if r['kind'] == 'clock' and r['clock'] is not None and a < r['clock'] < b
                  and not re.search(r"(?i)lunch|visit|walker|neighbou?r|friend", r['text'])]
        for i in inside:
            lines[i] = None
        lines = [x for x in lines if x is not None]
        held.append(f"nothing while you're at work ({show(a)} to {show(b)})")
    # 6. session length
    if c['minutes']:
        mins = c['minutes']
        for i, x in enumerate(lines):
            lines[i] = re.sub(r"(?i)(?<=[(,:]\s)(\d+)\s*(min|minutes)\b(?=\)|;|\.|,|$)", lambda m: f"{mins} {m[2]}" if int(m[1]) > mins or True else m[0], x)
        held.append(f"{mins}-minute sessions")
    # 7. milestones: something on or before the due day names it
    for what, due in c['milestones']:
        n = int(due.split()[1]) if due.startswith('day') else None
        rows = parse('\n'.join(lines))
        ok = any(_mention(r['text'], what.split()[-1]) for r in rows)
        if not ok:
            at = next((i for i, r in enumerate(rows) if r['kind'] == 'day' and n and r['n'] >= n), None)
            if at is None:
                lines.append(f"- **{due.title() if n else due.title()}**: {what} ready and sent.")
            else:
                lines[at] = lines[at].rstrip('.') + f"; {what} ready and sent (due {due})."
        held.append(f"{what} by {due}")
    # 8. what the user lacks is got before the first step that needs it
    for lack in c['lacks']:
        need = next((i for i, x in enumerate(lines) if _mention(x, lack) and x.strip().startswith(('-', '*', '1', '2', '3'))), None)
        art = 'any' if lack.endswith('s') and not lack.endswith('ss') else 'an' if lack[:1].lower() in 'aeio' else 'a'
        how = F.WITHOUT.get(lack, f"borrow, hire or buy {'some' if art == 'any' else art} {lack}")
        line = f"- First: you said you don't have {art} {lack}, so {how}."
        lines.insert(_first_item(lines) if need is None else min(need, _first_item(lines)), line)
        held.append(f"get {'' if art == 'any' else 'a '}{lack} first" if lack not in F.WITHOUT else f"no {lack}")
    # 9. helpers get a share of the work; a health limit shapes the hard steps
    for who in c['helpers']:
        if not any(re.search(rf"(?i)\b{who}\b", x) for x in lines):
            lines.append(f"- Your {who}: give them their own part of the day (setting up, running one part, or clearing away), so you are not doing it all.")
        held.append(f"your {who} helping")
    for part in c['health']:
        lines.append(f"- Your {part}: keep the hard steps gentle, warm up first, stop if it hurts, and get it checked if it doesn't settle.")
        held.append(f"{part} taken into account")
    # 10. budget: costs named in the plan add up to no more than it; the split per person or per day is shown
    if c['budget']:
        sym, amount = c['budget']
        costs = [int(v.replace(',', '')) for x in lines for v in re.findall(rf"{re.escape(sym)}\s?(\d[\d,]*)", x)]
        listed = sum(costs)
        if listed > amount:
            broken.append(f"the costs listed ({sym}{listed}) are over the {sym}{amount} budget")
        else:
            per = c['people'] or 1
            days = c['n_days'] or (2 if re.search(r"(?i)\bweekend\b", text) else None)
            split = f"{sym}{amount // per} each" if per > 1 else ''
            if days:
                split += (', ' if split else '') + f"about {sym}{amount // days} a day"
            lines.append(f"- Budget: {sym}{amount} in total" + (f" ({split})" if split else '') + "; book travel and the main sight first, then spend what is left.")
            held.append(f"{sym}{amount} budget")
    if c['travel'] and not any(re.search(rf"(?i)\b{c['travel']}\b", x) for x in lines):
        lines.insert(_first_item(lines), f"- Book the {c['travel']} first: tickets bought ahead are usually cheaper, and check the times back.")
        held.append(f"going by {c['travel']}")
    if c['length']:
        at = next((i for i, x in enumerate(lines) if re.search(r"(?i)\btimed\b|\bhow long\b|\brun-?through\b", x)), None)
        if at is not None:
            lines[at] = re.sub(r"(?i)\btimed\b", f"timed to {c['length']}", lines[at], count=1) if re.search(r"(?i)\btimed\b", lines[at]) \
                else lines[at].rstrip('.') + f" (it has to fit {c['length']})."
        else:
            lines.insert(_first_item(lines), f"- Length: {c['length']}; time every run-through and cut what runs over.")
        held.append(f"{c['length']} long")
    # the day it all leads up to ("we're moving on the 10th"): the plan has to say it, and say it as it stands now
    if c.get('date'):
        day = c['date'] if not re.match(r"\d", str(c['date'])) else f"the {c['date']}"
        if not re.search(rf"(?i)\b{re.escape(str(c['date']))}\b", '\n'.join(x for x in lines if x)):
            head = next((i for i, x in enumerate(lines) if x and x.strip()), None)
            if head is not None:
                lines[head] = re.sub(r"(:?\s*)$", lambda m: f", leading up to {day}{m[1]}", lines[head].rstrip(), count=1)
            held.append(f"everything done by {day}")
    # 11. things to keep stay out of any clear-out step
    for item in c['keep']:
        lines.insert(_first_item(lines), f"- Keep the {item}: set them aside first so they don't end up in a bag.")
        held.append(f"keep the {item}")
    text = re.sub(r"\n{3,}", '\n\n', '\n'.join(x for x in lines if x is not None)).strip()
    rest = dict(c, dislikes=[], lacks=[], limits=[], size=c['size'], minutes=None, per_week=None, slots=[], length='')
    if any(rest[k] for k in ('diets', 'focus', 'appointments', 'needs', 'size')):
        fitted = F.fit(text, rest)
        m = re.search(r"\n\nChecked against what you told me: (.*?)\.(?: (.*))?$", fitted, re.S)
        if m:
            fitted = fitted[:m.start()]
            held += [x for x in m[1].split('; ') if x]
            if m[2]:
                broken.append(m[2].rstrip('.'))
        text = fitted
    if c['people'] and not re.search(rf"\b{c['people']}\b", text):
        held.append(f"{c['people']} {c['who'] or 'people'}")
    if c['age']:
        held.append(c['age'])
    return text, held, broken


def _first_item(lines):
    return next((i for i, x in enumerate(lines) if re.match(r"^\s*(?:[-*]|\d+\.)\s", x)), len(lines))


def conflicts(c):
    """Constraints that cannot all hold, each with the one question that settles it."""
    out = []
    for total, unit in c['totals']:
        for limit, u in c['per_day']:
            days = c['n_days']
            if u == unit and days and limit * days < total:
                need = -(-total // limit)
                out.append(('block', f"Those don't fit together: at most {limit} {unit} a day over {days} days is {limit * days} {unit}, "
                           f"short of the {total} {unit} you want. Would you rather make it {need} days, or aim for {limit * days} {unit}?"))
    if c['budget'] and c['people'] and c['budget'][1] < 10 * c['people']:
        out.append(('block', f"{c['budget'][0]}{c['budget'][1]} for {c['people']} people is very tight. Is that the total or per person?"))
    if c['target'] and c['rate'] and c['by_month'] and c['target'][0] == c['rate'][0]:
        sym, goal_amount = c['target']
        rate = c['rate'][1]
        n = _months_until(c['by_month'])
        have = rate * n
        if have < goal_amount:
            need = -(-goal_amount // rate)
            per = -(-goal_amount // n)
            out.append(('note', f"At {sym}{rate:,} a month you'll have {sym}{have:,} by {_month_name(c['by_month'])} ({n} months), "
                                f"{sym}{goal_amount - have:,} short of {sym}{goal_amount:,}. You'd need about {sym}{per:,} a month to make it, "
                                f"or {need} months at {sym}{rate:,}. Which would you rather change: the amount each month or the date?"))
    for what, due in c['milestones']:
        if due.startswith('day') and c['span_days'] and int(due.split()[1]) > c['span_days']:
            out.append(('block', f"The {what} is due on {due}, after the {c['span_days']} days you have. Which date is right?"))
    return out


def missing(goal, c):
    """The one fact without which no usable plan can be made, as a question; None when a usable plan can be made."""
    event = re.search(r"(?i)\b(party|wedding|shower|celebration|reunion|gathering|barbecue|bbq|fundraiser)\b", goal)
    if event and not (c['date'] or c['span_days'] or c['days_allowed']) and not c['people']:
        return f"When is the {event[1].casefold()}, and roughly how many people are coming? With those two I can put times and amounts on it."
    return None


def apply(text, goal, ops=()):
    """The plan text rebuilt on the recorded constraints and checked against them."""
    c = constraints(goal, ops)
    trouble = conflicts(c)
    block = [msg for kind, msg in trouble if kind == 'block']
    if block:
        return block[0]                           # a plan would have to break one of them: say why and ask which gives
    built = build_day(text, c) if (c['window'] or c['end_by']) and not parse(text)[0].get('kind') == 'clock' and \
        not any(r['kind'] == 'clock' for r in parse(text)) else None
    if built is None and (c['days_allowed'] or c['milestones'] or (c['span_days'] and c['span_days'] <= 21 and _phases(parse(text)))):
        built = build(text, c)
    text = built or text
    text, held, broken = check(text, c)
    ask = missing(goal, c)
    out = text
    if held or broken:
        out += '\n\nKept to: ' + '; '.join(dict.fromkeys(held)) + '.' if held else ''
    if broken:
        out += "\nI couldn't make it fit: " + '; '.join(broken) + '. Tell me which matters more and I\'ll redo it.'
    if c['target'] and c['rate'] and not any(kind == 'note' for kind, _ in trouble):
        sym, rate = c['rate']
        n = -(-c['target'][1] // rate)
        out += f"\n\nAt {sym}{rate:,} a month you reach {sym}{c['target'][1]:,} in {n} months" + \
            (f", in time for {_month_name(c['by_month'])}." if c['by_month'] else '.')
    counted = count_plan(c)
    if counted:
        head, ask_count = counted
        # the arithmetic is the plan; generic phases borrowed from a card add nothing to a count of things
        out = head + ('\n\n' + out if _plans_steps(out) and not re.search(r"\*\*(?:Get set up|Do it regularly)\*\*", out) else '')
        if ask_count:
            return out + '\n\n' + ask_count
    extra, unfitted = situation_steps(out, goal, ops)
    if extra:
        marks = [i for i in (out.find('\nFirst step'), out.find('\nIf you tell me'), out.find('\n\nKept to:')) if i >= 0]
        at = min(marks) if marks else len(out)
        out = out[:at].rstrip() + '\n' + '\n'.join(extra) + out[at:]
    notes = [msg for kind, msg in trouble if kind == 'note']
    if notes:
        out += '\n\n' + notes[0]
    elif ask:
        out += '\n\n' + ask
    elif unfitted:
        out += '\n\n' + unfitted
    return out


def _plans_steps(text):
    """The text holds real steps (a numbered or bulleted plan), not a few remarks."""
    items = re.findall(r"(?m)^\s*(?:\d+\.|[-*])\s+(?!\[ \])", text)
    return len(items) >= 3 and not re.search(r"(?i)\bthat'?s a good goal\b|\bhow is it going\b", text)


def count_plan(c):
    """A goal of N things by a date, worked out: the pace it needs, what the user's own pace gives, and the one fact
    missing when the two can't be compared. (lines, question or '') or None."""
    if not c.get('count_goal') or not c.get('span_days'):
        return None
    n, thing, verb = c['count_goal']
    days = c['span_days']
    verb = verb.casefold()
    things = thing if n != 1 else re.sub(r"s$", '', thing)
    one = re.sub(r"s$", '', thing.split()[-1]) if thing.split() else thing
    lines = [f"**{verb.capitalize()} {n} {things} in {days} day{'s' * (days != 1)}**"]
    if days >= n:
        every = days / n
        rate = f" (about {7 / every:.1f} a week)" if 7 / every >= 1 else f" (about {30 / every:.1f} a month)"
        lines.append(f"- Pace needed: one {one} every {every:.1f} days" + (rate if days >= 14 else '') + '.')
    else:
        lines.append(f"- Pace needed: {n / days:.1f} {things} a day.")
    marks = sorted({max(1, round(days * k / 4)) for k in (1, 2, 3)} | {days})
    lines.append('- Check-points: ' + '; '.join(f"day {d}: {round(n * d / days)} done" for d in marks) + '.')
    question = ''
    size = c.get('item_size')
    if size:
        amount, unit = size
        total = amount * n
        per_day = total / days
        lines.append(f"- In all: {n} × {amount:g} {unit} = {total:,.0f} {unit}, so about {_amount(per_day, unit)} a day "
                     f"({_amount(per_day * 7, unit)} a week).")
        if c.get('pace') and c['pace'][1].rstrip('s') == unit.rstrip('s'):
            rate, _, per = c['pace']
            have = rate * (days if per == 'day' else days / 7)
            if have >= total:
                lines.append(f"- Your {rate:g} {unit} a {per} gives {have:,.0f} {unit} in that time: enough.")
            else:
                lines.append(f"- Your {rate:g} {unit} a {per} gives {have:,.0f} {unit} in that time, {total - have:,.0f} short: "
                             f"you'd need about {_amount(per_day if per == 'day' else per_day * 7, unit)} a {per}, or about {total / (rate if per == 'day' else rate / 7):.0f} days.")
        return '\n'.join(lines), question
    if c.get('pace'):
        rate, unit, per = c['pace']
        total = rate * (days if per == 'day' else days / 7)
        each = total / n
        lines.append(f"- Your pace: {rate:g} {unit} a {per} gives about {total:,.0f} {unit} in that time, so each {one} can be about "
                     f"{each:,.0f} {unit} long at most.")
        question = (f"How long are the {things} you have in mind, roughly, in {unit}? If they run longer than about {each:,.0f} "
                    f"{unit}, you'd need more {unit} a {per} or more time, and I'll say how much.")
    return '\n'.join(lines), question


def _amount(value, unit):
    if unit == 'hours' and value < 1:
        return f"{value * 60:.0f} minutes"
    if unit == 'minutes' and value >= 90:
        return f"{value / 60:.1f} hours"
    return f"{value:,.1f} {unit}" if value < 10 else f"{value:,.0f} {unit}"


_PLAIN_FACT = set("""have has had with that this they them their there about most really just very will would should could
some much many been being into from also because still only always never every each other more less than then when
were what which while your yours ours our we're it's that's""".split())


def situation_steps(plan_text, goal, ops):
    """Facts the user gave that no constraint reader used ("we have a cat", "it's shady most of the day") must still
    count: a fact that brings its own offline card adds that card's first step, said as following from the fact; a fact
    with nothing behind it is named as not fitted, so the plan doesn't pretend it was. Returns (lines, note)."""
    from . import planner
    lines, missing = [], []
    low = plan_text.casefold()
    topic = planner.goal_text(re.split(r"(?<=[.!?])\s+", goal.strip())[0]) if goal else ''
    said = [x for x in re.split(r"(?<=[.!?])\s+", goal.strip())[1:] if x.strip()] if goal else []
    said += [op[1] for op in ops or () if op[0] in ('fact', 'situation') and isinstance(op[1], str)]
    for fact in dict.fromkeys(x.strip().rstrip('.!') for x in said):
        if not fact or fact.endswith('?'):
            continue
        alone = constraints(fact, [('fact', fact)])
        if any(v for k, v in alone.items() if k != 'record'):
            continue                              # a constraint: the builder and checker already used it
        words = [w for w in re.findall(r"[a-z]{3,}", fact.casefold()) if w not in _PLAIN_FACT and w not in ('the', 'and', 'for', 'but', 'are', 'was', 'you', 'its', 'not', 'can', 'all', 'any', 'one', 'two', 'day', 'got')]
        if any(op[0] in ('remove', 'removed', 'exclude', 'replace') for op in ops or ()) and \
                re.search(r"(?i)\b(?:don'?t|do not|doesn'?t|no longer|can'?t|cannot|not|anymore|isn'?t|aren'?t|won'?t)\b", fact):
            continue                              # the reason for a change already made ("no pool access, drop swimming")
        if not words or all(re.search(rf"\b{re.escape(w[:5])}", low) for w in words) or \
                re.match(r"(?i)(?:thanks|thank you|ok|okay|great|perfect|cool|nice|sounds good)\b", fact):
            continue                              # the plan already deals with it
        card = None
        try:
            found = planner.best_card(f"{topic} {fact}", f"{topic}. {fact}")
            if found is not None and found.needs and found.needs[0] is not None and found.needs[0].search(fact) and \
                    not any(p[:40].casefold() in low for p in found.points):
                card = found                      # the fact itself is what brings this card in
        except Exception:
            card = None
        you = _you(fact)
        if card:
            point = card.points[0].rstrip('.')
            lines.append(f"- Since {you}: {point[0].lower() + point[1:]}.")
        else:
            missing.append(you)
    note = ''
    if missing:
        note = (f"You said {missing[0]}; I haven't built that into the steps because I have nothing offline on how it changes "
                f"them. Tell me what it rules out, or check it before you start.")
    return lines, note


def _you(fact):
    t = re.sub(r"(?i)^(?:and|also|oh|so|but|btw)[,\s]+", '', fact.strip())
    for a, b in ((r"\bI'?m\b", 'you are'), (r"\bI am\b", 'you are'), (r"\bI'?ve\b", "you've"), (r"\bI\b", 'you'),
                 (r"\bmy\b", 'your'), (r"\bme\b", 'you'), (r"\bwe'?re\b", 'you are'), (r"\bwe\b", 'you'), (r"\bour\b", 'your'), (r"\bus\b", 'you')):
        t = re.sub(rf"(?i){a}", b, t)
    return t[0].lower() + t[1:] if t else t


def _months_until(month):
    import datetime
    now = datetime.date.today().month
    return (month - now) % 12 or 12


def _month_name(month):
    return ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'][month - 1]
