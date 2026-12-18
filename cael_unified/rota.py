"""Rotas: people take turns at tasks, week by week (non-neural; read from the request's shape).

"Make a cleaning rota for 3 flatmates: kitchen, bathroom, hoovering and bins, weekly" gives one table: each week every
task has someone, and each person moves on to the next task the following week. Later turns edit the same rota:
- "Sam's away the first week, leave him off that week": that week is shared between the others;
- "add Priya" / "there are 4 of us now": the rota is rebuilt for the new people;
- "make it fortnightly": the turn length changes.
"""
import re

WORDS = {'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6}
ORD = {'first': 1, '1st': 1, 'second': 2, '2nd': 2, 'third': 3, '3rd': 3, 'fourth': 4, '4th': 4, 'last': -1}


def _n(t):
    return int(t) if t.isdigit() else WORDS.get(t.lower())


def _request(text):
    m = re.search(r"(?i)\b(?:rota|roster|chore\s+chart|cleaning\s+schedule)\b", text)
    if not m or not re.search(r"(?i)\b(?:make|create|write|draw\s+up|set\s+up|do|give|need|want)\b", text):
        return None
    people = re.search(r"(?i)\bfor\s+(?P<n>\d|two|three|four|five|six)\s+(?P<who>[a-z]+)\b", text)
    names = re.search(r"(?i)\b(?:between|for|with)\s+((?-i:[A-Z])[a-z]+(?:\s*,\s*(?-i:[A-Z])[a-z]+)*\s*(?:,\s*)?(?:and|&)\s+(?-i:[A-Z])[a-z]+)\b", text)
    tasks = re.search(r":\s*([^.?!]+?)(?:,\s*(?:weekly|fortnightly|monthly|every\s+\w+)|[.?!]|$)", text)
    if not tasks:
        return None
    task_list = [t.strip() for t in re.split(r"\s*,\s*|\s+and\s+", tasks[1]) if t.strip()]
    if len(task_list) < 2:
        return None
    if names:
        who = [w.strip() for w in re.split(r"\s*,\s*|\s+(?:and|&)\s+", names[1]) if w.strip()]
    elif people:
        n = _n(people['n'])
        noun = people['who'].rstrip('s').capitalize()
        who = [f"{noun} {i + 1}" for i in range(n)]
    else:
        return None
    period = 'Fortnight' if re.search(r"(?i)fortnight", text) else 'Week'
    return dict(people=who, tasks=task_list, period=period)


def _table(r, away=None):
    people, tasks = r['people'], r['tasks']
    rounds = len(people)                      # one turn each, then it repeats
    rows = []
    for w in range(rounds):
        here = [p for p in people if not (away and away.get(w + 1) == p)]
        jobs = {p: [] for p in here}
        for i, t in enumerate(tasks):
            jobs[here[(i + w) % len(here)]].append(t)
        cells = '; '.join(f"**{p}**: {', '.join(j) if j else 'a week off'}" for p, j in jobs.items())
        off = f" ({away[w + 1]} away)" if away and w + 1 in away else ''
        rows.append(f"- **{r['period']} {w + 1}**{off}: {cells}")
    tail = f"Then it starts again from {r['period'].lower()} 1, so everyone does every job in turn."
    return '\n'.join(rows) + '\n\n' + tail


def reply(messages):
    users = [str(m.get('content', '')) for m in messages if isinstance(m, dict) and m.get('role') == 'user']
    if not users:
        return None
    start = next((k for k in range(len(users) - 1, -1, -1) if _request(users[k])), None)
    if start is None:
        return None
    r = _request(users[start])
    away = {}
    for t in users[start + 1:]:
        name = re.search(r"(?i)\b(?P<who>(?-i:[A-Z])[a-z]+)(?:'s|\s+is|\s+will\s+be)\s+(?:away|off|on\s+holiday|not\s+around|out)\b", t)
        week = re.search(r"(?i)\b(?P<o>first|1st|second|2nd|third|3rd|fourth|4th|last)\s+(?:week|fortnight)\b|\b(?:week|fortnight)\s+(?P<d>\d)\b", t)
        if name and week:
            who = name['who']
            if who not in r['people']:
                # the user names someone the rota only counted: the first unnamed place becomes them
                slot = next((i for i, p in enumerate(r['people']) if re.match(r"[A-Z][a-z]+ \d$", p)), None)
                if slot is None:
                    return None
                r['people'][slot] = who
            w = ORD[week['o'].lower()] if week['o'] else int(week['d'])
            away[len(r['people']) if w == -1 else w] = who
            continue
        more = re.search(r"(?i)\badd\s+(?P<who>(?-i:[A-Z])[a-z]+)\b|\bthere(?:'s|\s+are)\s+(?P<n>\d|two|three|four|five|six)\s+of\s+us\b", t)
        if more:
            if more['who']:
                r['people'].append(more['who'])
            else:
                n = _n(more['n'])
                base = re.sub(r"\s\d+$", '', r['people'][0]) if re.match(r".+ \d+$", r['people'][0]) else 'Person'
                r['people'] = (r['people'] + [f"{base} {i + 1}" for i in range(len(r['people']), n)])[:n]
            continue
        if re.search(r"(?i)\bfortnightly|every\s+(?:two|2)\s+weeks\b", t):
            r['period'] = 'Fortnight'
    head = f"**{r['period']}ly rota: {', '.join(r['tasks'])}**" if r['period'] == 'Week' else f"**Fortnightly rota: {', '.join(r['tasks'])}**"
    return dict(route='chat/rota', response=head + '\n\n' + _table(r, away), sources=[], independent_checked=True)
