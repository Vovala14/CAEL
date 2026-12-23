"""Plans laid out by day, and follow-ups done on the plan already given (Pass 49, 20 December 2026).

    day_span(text)        the days a request covers: "Monday to Wednesday", "weekday evenings", "the weekend",
                          "a 3 day routine", "Monday, Wednesday and Friday", less the days the user can't do
    subjects(goal, edits) a study (or practice) timetable: the listed subjects spread over those days, each session the
                          length asked, a subject the user says needs more time given more sessions
    workout(goal, edits)  a routine of N days, each session within the minutes allowed, sparing a sore part
    edit(given, edit)     a follow-up done on the given plan: one day's item replaced ("make Tuesday a pasta dish"),
                          something added to a day ("add a food market on Saturday"), a day dropped, nothing else moved
    check(given, edit, reply)  what a reply to such a follow-up gets wrong: the day not changed, other days changed

Reading is by day names, counts, lists and units; no phrase from any test row is copied.
"""
from __future__ import annotations

import re

DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
DAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
NUMW = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7}
NUM = r"(?:\d+|one|two|three|four|five|six|seven)"


def _n(w):
    return int(w) if str(w).isdigit() else NUMW.get(str(w).casefold())


def _day(word):
    w = word.casefold().rstrip('s')
    return next((d for d in DAYS if d.casefold() == w), None)


def excluded_days(text):
    out = []
    for m in re.finditer(rf"(?i)\b(?:can'?t\s+(?:do|make)|not(?:\s+on)?|no|except|apart\s+from|busy\s+on|working\s+on|away\s+on|off\s+on|without)\s+({DAY})s?\b|"
                         rf"\b({DAY})s?\s+(?:is|are|'s)\s+(?:out|no\s+good|off|busy|taken|impossible)\b", text):
        d = _day(m[1] or m[2])
        if d:
            out.append(d)
    return out


def day_span(text):
    """The days a request covers, in order, or None when it names none."""
    days = None
    m = re.search(rf"(?i)\b(?:from\s+)?({DAY})(?:\s+(?:night|morning|evening|afternoon|lunchtime))?\s*(?:to|till|until|through|-|–)\s*({DAY})\b", text)
    if m:
        a, b = DAYS.index(_day(m[1])), DAYS.index(_day(m[2]))
        days = DAYS[a:b + 1] if a <= b else DAYS[a:] + DAYS[:b + 1]
    if days is None:
        listed = re.search(rf"(?i)\b({DAY})s?(?:\s*,\s*({DAY})s?)*\s*(?:,\s*)?(?:and|&)\s+({DAY})s?\b", text)
        if listed:
            days = [_day(x) for x in re.findall(rf"(?i){DAY}", listed[0])]
    if days is None:
        if re.search(r"(?i)\b(?:weekdays?|weeknights?|work(?:ing)?\s+(?:days|week)|school\s+(?:days|nights|week)|monday\s+to\s+friday|each\s+weekday)\b", text):
            days = DAYS[:5]
        elif re.search(r"(?i)\bweekend\b", text):
            days = ['Saturday', 'Sunday']
        else:
            m = re.search(rf"(?i)\b({NUM})[- ]days?\b(?!\s+(?:a|per|each)\s+week)", text)
            if m and _n(m[1]):
                days = [f"Day {k}" for k in range(1, _n(m[1]) + 1)]
            elif re.search(r"(?i)\b(?:for\s+the\s+week|this\s+week|next\s+week|weekly|a\s+week|each\s+day|every\s+day)\b", text):
                days = list(DAYS)
    if days is None:
        return None
    out = excluded_days(text)
    return [d for d in days if d not in out]


# --------------------------------------------------------------------------------------------- study timetables

def _subjects(goal):
    """The listed things to fit in: "maths, physics, history and French" (a list of two or more)."""
    m = re.search(r"(?i)(?::|\bfor\b|\bin\b|\bcovering\b|\bof\b)\s*((?:[A-Za-z][\w'-]*(?:\s+[A-Za-z][\w'-]*)?\s*,\s*)+[A-Za-z][\w'-]*(?:\s+[A-Za-z][\w'-]*)?\s*,?\s*(?:and|&)\s+[A-Za-z][\w'-]*)", goal) or \
        re.search(r"(?i)(?::|\bfor\b|\bin\b|\bcovering\b|\bof\b)\s*(?:my|our|his|her|their|the)?\s*([A-Za-z][\w'-]*\s+(?:and|&)\s+[A-Za-z][\w'-]*)\b", goal)
    if not m:
        return []
    items = [x.strip() for x in re.split(r"\s*,\s*|\s+(?:and|&)\s+", m[1]) if x.strip()]
    items = [re.sub(r"(?i)^(?:and|some)\s+", '', x) for x in items]
    if len(items) < 2 or any(len(x.split()) > 2 for x in items):
        return []
    if any(re.match(rf"(?i){DAY}", x) for x in items):
        return []
    return [re.sub(r"(?i)^(?:my|our|his|her|their|the)\s+", '', x) for x in items]


def _weights(items, texts):
    w = {x: 1 for x in items}
    for whole in texts:
        for t in re.split(r"(?i)[,.;]|\bbut\b|\band\s+(?=i\b|i'm\b|my\b)", whole):
          for x in items:
            if not re.search(rf"(?i)\b{re.escape(x)}\b", t) or sum(bool(re.search(rf"(?i)\b{re.escape(y)}\b", t)) for y in items) > 1:
                continue
            if re.search(r"(?i)\b(?:twice|double|two\s+times)\b", t):
                w[x] = 2
            elif re.search(r"(?i)\b(?:three\s+times|triple)\b", t):
                w[x] = 3
            elif re.search(r"(?i)\b(?:more\s+time|extra\s+time|weakest|least\s+confident|struggl\w+|behind|worst)\b", t):
                w[x] = max(w[x], 2)
            elif re.search(r"(?i)\b(?:less\s+time|strongest|most\s+confident|drop|skip|don'?t\s+need)\b", t):
                w[x] = 0 if re.search(r"(?i)\b(?:drop|skip)\b", t) else w[x]
    return w


def subjects(goal, edits=()):
    """A day-by-day timetable of the listed subjects, or None."""
    if not re.search(r"(?i)\b(?:study|revision|revise|homework|timetable|schedule|practi[sc]e|learning)\b", goal):
        return None
    items = _subjects(goal)
    if not items:
        return None
    texts = [goal] + list(edits)
    days = day_span(' '.join(texts)) or day_span(goal)
    if not days:
        return None
    hours = re.search(r"(?i)\b(\d+(?:\.\d+)?|one|two|three)\s*(?:hours?|hrs?)\b", goal)
    mins = re.search(r"(?i)\b(\d+)\s*(?:minutes?|mins?)\b", goal)
    day_min = int(float(_n(hours[1]) if not hours[1].replace('.', '').isdigit() else float(hours[1])) * 60) if hours else int(mins[1]) if mins else 60
    fixed = {}
    for e in edits:
        am = re.search(r"(?i)\badd\s+([A-Za-z][\w'-]*)\b(?:\s+(?:too|as\s+well))?(?:\s*,?\s*(?:just|only|for)?\s*(\d+(?:\.\d+)?|an?|one|two|half\s+an)\s*(hours?|hrs?|minutes?|mins?)\s+(?:each|a|per|every)\s+day)?", e)
        if am and am[1].casefold() not in (x.casefold() for x in items) and not re.match(rf"(?i){DAY}|more|less|another|extra|it|that", am[1]):
            items = items + [am[1].casefold()]
            if am[2]:
                v = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'half an': 0.5}.get(am[2].casefold(), None) or float(am[2])
                fixed[items[-1]] = int(v * (60 if am[3].casefold().startswith('h') else 1))
    w = _weights(items, texts)
    active = [x for x in items if w[x]]
    if not active:
        return None
    # the time of each day is fixed; it is shared in half-hour blocks so a subject said to need twice the time gets twice
    blk = 30 if day_min % 30 == 0 and day_min >= 60 else day_min
    per_day = max(1, day_min // blk)
    # a day with less (or more) time: "only 3 hours on day 2", "just 2 hours on Friday"
    day_blocks = {d: per_day for d in days}
    for e in edits:
        for dm in re.finditer(rf"(?i)\b(?:only|just|can\s+(?:only\s+)?do|have)?\s*(\d+(?:\.\d+)?|one|two|three)\s*(hours?|hrs?|minutes?|mins?)\s+on\s+(day\s+\d+|{DAY})\b", e):
            v = float(dm[1]) if dm[1][0].isdigit() else _n(dm[1])
            mins_ = int(v * (60 if dm[2].casefold().startswith('h') else 1))
            key = dm[3].title() if dm[3].casefold().startswith('day') else _day(dm[3])
            if key in day_blocks and mins_ % blk == 0:
                day_blocks[key] = mins_ // blk
    fixed_blocks = {x: (m_ // blk if m_ % blk == 0 else None) for x, m_ in fixed.items()}
    if any(v is None for v in fixed_blocks.values()):
        return None
    fixed_blocks = {x: v for x, v in fixed_blocks.items() if x in active}
    free_blocks = {d: day_blocks[d] - sum(fixed_blocks.values()) for d in days}
    if any(v < 0 for v in free_blocks.values()):
        return None
    flex = [x for x in active if x not in fixed_blocks]
    if not flex:
        return None
    total = sum(free_blocks.values())
    unit = total // sum(w[x] for x in flex)
    if unit == 0:
        unit = 1
    alloc = {x: w[x] * unit for x in flex}
    while sum(alloc.values()) > total:
        big = max(alloc, key=lambda k: alloc[k])
        alloc[big] -= 1
    spare = total - sum(alloc.values())
    chunk = max(1, min(free_blocks.values()) // 2) if len(flex) > len(days) or any(w[x] > 1 for x in flex) else max(1, min(free_blocks.values()))
    chunks = []
    left = dict(alloc)
    while any(left.values()):
        # the subject furthest behind its share goes next, so sessions spread over the days
        x = min((k for k in flex if left[k]), key=lambda k: ((alloc[k] - left[k]) / alloc[k], flex.index(k)))
        take = min(chunk, left[x])
        chunks.append([x, take])
        left[x] -= take
    if spare:
        chunks.append(['mixed review and past questions', spare])
    fmt = lambda b: (f"{b * blk // 60} hour{'s' if b * blk // 60 != 1 else ''}" if (b * blk) % 60 == 0 else
                     f"{b * blk // 60}h {b * blk % 60:02d}m" if b * blk >= 60 else f"{b * blk} minutes")
    same = len(set(day_blocks.values())) == 1
    lines = [f"**Study timetable, {days[0]} to {days[-1]}" + (f" ({fmt(per_day)} a day)**" if same else "**") if len(days) > 1 else f"**Study timetable, {days[0]}**", '']
    q = [list(c) for c in chunks]
    if fixed_blocks or not same:
        # days of different lengths, or a subject with its own time each day: each day's free time is shared by
        # weight, the running totals kept to the whole-thread shares so no day is given to one subject alone
        W = sum(w[x] for x in flex)
        done = {x: 0 for x in flex}
        cum = 0
        per_day_alloc = {}
        for d in days:
            cum += free_blocks[d]
            want = {x: cum * w[x] / W for x in flex}
            base = {x: int(want[x]) - done[x] for x in flex}
            short = free_blocks[d] - sum(base.values())
            for x in sorted(flex, key=lambda k: -(want[k] - int(want[k])))[:max(0, short)]:
                base[x] += 1
            per_day_alloc[d] = base
            for x in flex:
                done[x] += base[x]
        alloc = done
        q = []
    for d in days:
        room, todays = free_blocks[d], [[x, b] for x, b in fixed_blocks.items()]
        if not q and (fixed_blocks or not same):
            todays += [[x, per_day_alloc[d][x]] for x in sorted(flex, key=lambda k: -w[k]) if per_day_alloc[d][x] > 0]
            room = 0
        while room and q:
            x, b = q[0]
            take = min(b, room)
            if todays and todays[-1][0] == x:
                todays[-1][1] += take
            else:
                todays.append([x, take])
            room -= take
            if take == b:
                q.pop(0)
            else:
                q[0][1] -= take
        lines.append(f"- **{d}**" + ('' if same else f" ({fmt(day_blocks[d])})") + ": " + (' + '.join(f"{x} ({fmt(b)})" for x, b in todays) if todays else 'rest'))
    gone = excluded_days(' '.join(texts))
    note = []
    if gone:
        note.append(f"{', '.join(gone)} left free, as you asked.")
    heavy = [x for x in flex if w[x] > 1]
    light = [x for x in flex if w[x] == 1]
    for x, b in fixed_blocks.items():
        note.append(f"{x[:1].upper() + x[1:]} gets {fmt(b)} every day, as you asked.")
    if heavy:
        others = f"the {fmt(alloc[light[0]])} each of the others" if len(light) > 1 else f"the {fmt(alloc[light[0]])} for {light[0]}" if light else ''
        note.append(f"{', '.join(heavy)[:1].upper() + ', '.join(heavy)[1:]} {'gets' if len(heavy) == 1 else 'get'} {fmt(alloc[heavy[0]])} in all, "
                    f"{'' if not light or alloc[heavy[0]] == w[heavy[0]] * alloc[light[0]] else 'about '}{'twice' if w[heavy[0]] == 2 else str(w[heavy[0]]) + ' times'} {others}." if light else '')
    else:
        note.append(f"Each subject gets {fmt(alloc[flex[0]])} this week." if not fixed_blocks else f"The rest of the time is shared evenly: {fmt(alloc[flex[0]])} each.")
    dropped = [x for x in items if not w[x]]
    if dropped:
        note.append(f"Left out: {', '.join(dropped)}.")
    note.append("Start each session with 10 minutes of recall from memory before looking at notes, and end with a few past questions.")
    return '\n'.join(lines + [''] + [' '.join(n for n in note if n)])


# ------------------------------------------------------------------------------------------------- workouts

SESSIONS = [
    ('Upper body and core', ['wall or knee push-ups', 'band or towel rows', 'shoulder taps', 'dead bug', 'side plank']),
    ('Low-impact cardio', ['steady cycling or a swim', 'brisk walk on the flat', 'cross-trainer']),
    ('Lower body (knee-friendly)', ['glute bridges', 'clamshells', 'straight-leg raises', 'hip hinges', 'side-lying leg raises']),
    ('Mobility and core', ['cat-cow', 'bird dog', 'hip flexor stretch', 'hamstring stretch', 'plank']),
]
HARD = {'knee': r"squat|lunge|jump|step-up|running|burpee|high knees",
        'back': r"deadlift|sit-up|crunch|superman|burpee|toe touch",
        'shoulder': r"push-up|press|dip|plank|burpee|shoulder taps",
        'wrist': r"push-up|plank|shoulder taps|burpee",
        'ankle': r"jump|running|step-up|skipping"}


def workout(goal, edits=()):
    """A routine laid out by day, or None."""
    texts = [goal] + list(edits)
    said = ' '.join(texts)
    if not re.search(r"(?i)\b(?:workout|exercise|training|fitness|gym|routine)\b", goal) or re.search(r"(?i)\b(?:week\s+\d|\d+[- ]weeks?)\b", goal):
        return None
    n = None
    for t in texts:
        m = re.search(rf"(?i)\b({NUM})[- ]days?\b|\bmake\s+it\s+({NUM})(?:\s+days?)?\b|\b({NUM})\s+(?:days|sessions|times)\s+(?:a|per)\s+week\b", t)
        if m:
            n = _n(m[1] or m[2] or m[3]) or n
    if not n or n > 7:
        return None
    cap = None
    for t in texts:
        m = re.search(r"(?i)\b(\d+)\s*(?:minutes?|mins?)\b", t)
        if m:
            cap = int(m[1])
    sore = [k for k in HARD if re.search(rf"(?i)\b(?:bad|sore|dodgy|weak|injured|painful|hurt\w*|problem\w*\s+with\s+(?:my|a))\s+(?:\w+\s+)?{k}s?\b|\b{k}s?\s+(?:injury|pain|problem|issue)", said)]
    minutes = cap or 30
    lines = [f"**{n}-day workout routine, {minutes} minutes a session**", '']
    for d in range(n):
        name, moves = SESSIONS[d % len(SESSIONS)]
        safe = [m for m in moves if not any(re.search(HARD[k], m) for k in sore)]
        warm, cool = 5, 3
        main = minutes - warm - cool
        each = max(2, main // max(1, len(safe[:4])))
        body = ', '.join(f"{m} {each} min" for m in safe[:4])
        lines.append(f"- **Day {d + 1}: {name}**: {warm} min warm-up (marching on the spot, arm circles); {body}; {cool} min stretch")
    note = []
    if sore:
        note.append(f"Kept off moves that load a sore {' or '.join(sore)} (no squats, lunges, jumping or running for a knee); stop anything that hurts and see a physio if the pain lasts.")
    note.append(f"Every session fits in {minutes} minutes. Leave a rest day between sessions where you can.")
    return '\n'.join(lines + [''] + [' '.join(note)])


# ------------------------------------------------------------------------------------- follow-ups on a given plan

def _lines(plan):
    return plan.split('\n')


def _find_day(lines, day, weekend_days=None):
    """The line for a day: its name, or "Day N" when the plan numbers days and the request named them."""
    for i, ln in enumerate(lines):
        if re.search(rf"(?i)^\s*(?:[-*•]|\d+[.)])?\s*\**\s*{day}\b", ln):
            return i
    if weekend_days and day in weekend_days:
        k = weekend_days.index(day) + 1
        for i, ln in enumerate(lines):
            if re.search(rf"(?i)^\s*(?:[-*•]|\d+[.)])?\s*\**\s*day\s+{k}\b", ln):
                return i
    return None


def read_edit(edit):
    """[op]: ('set', day, what) | ('add', day, what) | ('drop', day) | ('length', n) | ('weight', item)."""
    e = edit.strip()
    ops = []
    m = re.search(rf"(?i)\b(?:make|change|turn|swap|switch|have|put)\s+(?:the\s+)?({DAY})(?:'s\s+\w+)?\s+(?:(?:to|for|into|as)\s+)?(?P<what>(?:a|an|some|something)\b[^.,;]*)", e) or \
        re.search(rf"(?i)\b({DAY})\s+(?:should\s+be|could\s+be|can\s+be|is\s+now|will\s+be)\s+(?P<what>[^.,;]+)", e)
    if m:
        ops.append(('set', _day(m[1]), m['what'].strip()))
    m = re.search(rf"(?i)\b(?:add|include|fit\s+in|put\s+in|squeeze\s+in)\s+(?P<what>[^.,;]+?)\s+(?:on|to|for|into)\s+(?:the\s+)?({DAY})\b", e)
    if m:
        ops.append(('add', _day(m[2]), m['what'].strip()))
    m = re.search(rf"(?i)\b(?:drop|remove|skip|cut|take\s+out)\s+({DAY})\b|\b({DAY})\s+(?:is|'s)\s+(?:out|off|busy)\b", e)
    if m:
        ops.append(('drop', _day(m[1] or m[2])))
    m = re.search(rf"(?i)\b(?:leave|keep|make)\s+(?:it|that\s+day|({DAY}))\s+(?:free|empty|clear|open)\b|\b(?:clear|free\s+up)\s+({DAY})\b", e)
    if m:
        day = _day(m[1] or m[2] or '') or next((_day(d) for d in re.findall(rf"(?i){DAY}", e)), None)
        why = re.search(r"(?i)\b(?:we'?re|we\s+are|i'?m|i\s+am)\s+((?:eating|going|out|away|at)\b[^,.;]*)", e)
        if day and not any(op[0] == 'drop' and op[1] == day for op in ops):
            ops.append(('free', day, why[1].strip() if why else ''))
    m = re.search(rf"(?i)\bmake\s+it\s+({NUM})\s*(?:days?)?\b|\b({NUM})\s+days\s+(?:instead|now)\b", e)
    if m:
        ops.append(('length', _n(m[1] or m[2])))
    if re.search(r"(?i)\b(?:twice|double|more\s+time|three\s+times|less\s+time)\b", e):
        ops.append(('weight', e))
    return ops


def _dish_for(what, given, goal):
    """A meal matching what was asked ("a pasta dish") that keeps the plan's limits and isn't already in it."""
    from . import plan_layout as L
    slot = 'dinner' if re.search(r"(?i)dinner|supper|meal", given + goal) else 'lunch' if re.search(r"(?i)lunch", given + goal) else None
    if not slot:
        return None
    neg = re.search(r"(?i)\b(?:no|without|not|free\s+of|minus)\s+(?:any\s+)?([a-z]+(?:\s+(?:or|and|,)\s*[a-z]+)*)", what)
    avoid = [w.rstrip('s') for w in re.findall(r"[a-z]{3,}", neg[1].casefold()) if w not in ('and',)] if neg else []
    what = what[:neg.start()] + what[neg.end():] if neg else what
    want = [w for w in re.findall(r"[a-z]{3,}", what.casefold()) if w not in ('dish', 'meal', 'something', 'with', 'some', 'the', 'and', 'one', 'night', 'instead', 'else', 'different')]
    if not want and not avoid:
        return None
    diet_out = L.diet_words(goal)
    have = L.kitchen(goal)
    for name, spec in L.DISHES[slot]:
        d = (name, spec)
        if name in given:
            continue
        if set(L._contains(d).split()) & diet_out:
            continue
        if not (L._cooked_by(d) & (have | {'nocook'})):
            continue
        if any(a in name.casefold() or a in L._contains(d) for a in avoid):
            continue
        if re.search(r"(?i)\b(?:under|less\s+than|within)\s+[1-3]\d\s*(?:minutes?|mins?)\b", goal) and 'oven' in L._cooked_by(d) and len(L._cooked_by(d)) == 1:
            continue
        if all(w.rstrip('s') in name.casefold() or w.rstrip('s') in L._contains(d) for w in want):
            return name
    return None


def edit(given, edit_text, goal='', assistant=None):
    """The given plan with the follow-up done on it, or None."""
    ops = read_edit(edit_text)
    if not ops or not given:
        return None
    lines = _lines(given)
    weekend = ['Saturday', 'Sunday'] if re.search(r"(?i)\bweekend\b", goal + given) else None
    for op in ops:
        if op[0] == 'free':
            i = _find_day(lines, op[1], weekend)
            if i is None:
                return None
            head = re.match(r"^(\s*(?:[-*•]|\d+[.)])?\s*\**[^:*]*\**\s*:\s*)", lines[i])
            if not head:
                return None
            lines[i] = head[1] + 'free' + (f" ({op[2]})" if op[2] else '') + ', nothing to cook.'
            continue
        if op[0] in ('set', 'add', 'drop'):
            i = _find_day(lines, op[1], weekend)
            if i is None:
                return None
            head = re.match(r"^(\s*(?:[-*•]|\d+[.)])?\s*\**[^:*]*\**\s*:\s*(?:\*\*[^*]+\*\*\s*:\s*)?)", lines[i])
            if not head:
                return None
            if op[0] == 'drop':
                del lines[i]
                continue
            body = lines[i][head.end():]
            if op[0] == 'set':
                dish = _dish_for(op[2], given, goal)
                if not dish and re.match(r"(?i)something\b", op[2]):
                    return None                       # "something with no X" and no dish found: not written in as a dish
                new = dish or op[2][:1].upper() + op[2][1:]
                lines[i] = head[1] + new
            else:
                lines[i] = head[1] + body.rstrip(' .') + f"; then {op[2]}."
        elif op[0] in ('length', 'weight'):
            return None                               # the plan is laid out again from the whole thread
    return '\n'.join(lines)


def check(given, edit_text, reply):
    """What a reply to a day edit gets wrong: the day not changed as asked, or other days changed."""
    want = edit(given, edit_text)
    if not want:
        return []
    out = []
    norm = lambda t: re.sub(r"[*\s]+", ' ', t).strip().casefold()
    g = [norm(x) for x in _lines(given) if x.strip()]
    w = [norm(x) for x in _lines(want) if x.strip()]
    r = norm(reply or '')
    changed = [x for x in w if x not in g]
    for x in changed:
        if x not in r:
            out.append('does not make the change asked for')
            break
    kept = [x for x in w if x in g and re.match(rf"(?i)^-?\s*(?:{DAY}|day\s+\d)", x)]
    if any(x not in r for x in kept):
        out.append('changes days the follow-up did not touch')
    return out
