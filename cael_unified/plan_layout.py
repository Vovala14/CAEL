"""Lay out a plan from the task record: the units the user asked for (days, weeks, months), the things that fill them
(the user's own items first), what must be in it and what must not.

Each builder reads the request and the edits already applied to it (deliverable.apply_edits), and returns the plan text or
None. Nothing here keys on a particular phrasing: units come from counts and day names, items from the user's list or a
short general set for the kind of plan, people from names, amounts from money with their role (target or monthly rate).
"""
import math
import re

DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
NUM_WORDS = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
             'eleven': 11, 'twelve': 12}
NUM = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"


def _n(word):
    return int(word) if word.isdigit() else NUM_WORDS.get(word.casefold())


def days_of(goal, ops):
    """The days the plan covers: an edit's day range wins, then "weeknights"/"weekdays", then a week."""
    picked = next((op[1] for op in ops if op[0] == 'days'), None)
    if picked:
        return picked
    if re.search(r"(?i)\b(?:weeknights|weekdays|school (?:days|week|lunches)|work(?:ing)? days|for school)\b", goal):
        return DAYS[:5]
    m = re.search(rf"(?i)\b({NUM})[- ]days?\b", goal)
    if m and _n(m[1]) and _n(m[1]) <= 7:
        return DAYS[:_n(m[1])]
    return DAYS


# ------------------------------------------------------------------------------------------------ meals

DISHES = {  # dish: what it contains (for includes and exclusions)
    'dinner': [('Chicken and vegetable tray bake with potatoes', 'chicken'), ('Lentil bolognese with pasta', 'lentils pasta'),
               ('Salmon, rice and greens', 'salmon fish'), ('Chicken fajitas with peppers', 'chicken peppers tortilla'),
               ('Black bean chilli with rice', 'beans'), ('Egg fried rice with peas', 'egg rice'),
               ('Beef and broccoli stir-fry with noodles', 'beef noodles'), ('Tomato and mozzarella baked gnocchi', 'cheese pasta'),
               ('Chickpea and spinach curry with rice', 'chickpeas'), ('Turkey burgers with salad', 'turkey bread'),
               ('Peanut noodle stir-fry with tofu', 'peanut tofu noodles')],
    'lunch': [('Cheese and cucumber wrap, apple slices', 'cheese wheat'), ('Pasta salad with sweetcorn and tuna', 'tuna fish pasta'),
              ('Hummus and veggie sticks with pitta', 'chickpeas sesame wheat'), ('Ham and cheese sandwich, grapes', 'ham pork cheese wheat'),
              ('Chicken and rice box with peas', 'chicken rice'), ('Peanut butter and banana sandwich', 'peanut wheat'),
              ('Cold pizza pinwheels and cherry tomatoes', 'cheese wheat'), ('Egg muffin bites and a yoghurt', 'egg dairy')],
    'breakfast': [('Overnight oats with berries', 'oats dairy'), ('Scrambled eggs on toast', 'egg wheat'),
                  ('Yoghurt with granola and fruit', 'dairy nuts'), ('Banana pancakes', 'egg wheat'), ('Porridge with honey', 'oats')],
}


def meals(goal, ops, banned=()):
    m = re.search(r"(?i)\b(dinners?|suppers?|lunch(?:es|box(?:es)?)?|breakfasts?|meals?)\b", goal)
    if not m or not re.search(r"(?i)\b(?:plan|menu|week|ideas|each day|every day|days?)\b", goal):
        return None
    word = m[1].casefold()
    slot = 'dinner' if word.startswith(('dinner', 'supper', 'meal')) else 'lunch' if word.startswith('lunch') else 'breakfast'
    days = days_of(goal, ops)
    excluded = set(b.casefold() for b in banned) | {op[1].casefold() for op in ops if op[0] in ('exclude', 'removed')}
    words = lambda x: set(re.findall(r"[a-z]+", x.casefold()))
    ok = [d for d in DISHES[slot] if not any(words(e) & (words(d[0]) | set(d[1].split())) or
                                             any(w.rstrip('s') in d[1] or w.rstrip('s') in d[0].casefold() for w in words(e))
                                             for e in excluded)]
    wanted = [(op[1].casefold(), op[2]) for op in ops if op[0] == 'include']
    order = []
    for item, how in wanted:
        times = 2 if re.search(r"(?i)\btwice|two\b", how) else 3 if re.search(r"(?i)\bthree|3\b", how) else 1
        with_item = [d for d in ok if item.rstrip('s') in d[0].casefold() or item.rstrip('s') in d[1]]
        order += (with_item * times)[:times]
    rest = [d for d in ok if d not in order]
    order += rest
    plan = []
    for i, day in enumerate(days):           # spread the asked-for dishes out instead of bunching them
        pick = order[(i * 2) % len(order)] if len(order) > len(days) * 2 else order[i % len(order)]
        if wanted and i < len(order) and order[i] in plan:
            pick = next((d for d in order if d not in plan), pick)
        plan.append(pick)
    for item, how in wanted:                   # the include holds even after spreading
        need = 2 if re.search(r"(?i)\btwice|two\b", how) else 1
        have = [k for k, d in enumerate(plan) if item.rstrip('s') in d[0].casefold() or item.rstrip('s') in d[1]]
        spare = [d for d in ok if item.rstrip('s') in d[0].casefold() or item.rstrip('s') in d[1]]
        k = len(plan) - 1
        while len(have) < need and spare and k >= 0:
            if k not in have:
                plan[k] = spare[len(have) % len(spare)]
                have.append(k)
            k -= 2
    title = {'dinner': 'Dinner plan', 'lunch': 'Lunch plan', 'breakfast': 'Breakfast plan'}[slot]
    span = f"{days[0]} to {days[-1]}" if len(days) > 1 else days[0]
    lines = [f"**{title}, {span}**", '']
    lines += [f"- **{day}**: {dish[0]}" for day, dish in zip(days, plan)]
    note = []
    if excluded:
        note.append(f"Nothing here contains {', '.join(sorted(excluded))}; still check labels on bought items.")
    if wanted:
        note.append(f"{wanted[0][0].capitalize()} is in {sum(wanted[0][0].rstrip('s') in d[0].casefold() for d in plan)} of the {len(days)} days.")
    note.append("Shop once from this list and cook anything that keeps poorly early in the week.")
    return '\n'.join(lines + [''] + [' '.join(note)])


# ------------------------------------------------------------------------------------------------ money

def _money(text):
    return [(float(m[1].replace(',', '')), m.start(), m.end()) for m in re.finditer(r"[$£€]\s?(\d[\d,]*(?:\.\d+)?)", text)]


def money_plan(goal, ops=()):
    """Save or pay off a target at a monthly amount: months = target / rate, laid out month by month."""
    if not re.search(r"(?i)\b(?:save|saving|savings|pay (?:off|down|back)|clear|debt|balance|loan)\b", goal):
        return None
    cur = (re.search(r"[$£€]", goal) or [None])[0] or '$'
    target = rate = months = None
    for value, s, e in _money(goal):
        after = goal[e:e + 25]
        if re.match(r"(?i)\s*(?:a|per|each|every|/)\s*(?:month|mo)\b|\s*monthly\b", after):
            rate = value
        elif target is None:
            target = value
    m = re.search(rf"(?i)\b(?:in|within|over|by)\s+({NUM})\s+months?\b", goal)
    if m:
        months = _n(m[1])
    if target is None:
        return None
    fmt = lambda v: f"{cur}{v:,.0f}" if v == int(v) else f"{cur}{v:,.2f}"
    paying = bool(re.search(r"(?i)\bpay|debt|balance|loan|clear\b", goal))
    if rate is None and months is None:
        return None                                # the one missing fact: plan_missing asks for it
    if rate is None:
        rate = math.ceil(target / months)
    months = math.ceil(target / rate)
    lines = [f"**Plan to {'pay off' if paying else 'save'} {fmt(target)} at {fmt(rate)} a month: {months} months**", '']
    left = target
    for k in range(1, months + 1):
        step = min(rate, left)
        left -= step
        lines.append(f"- **Month {k}**: {'pay' if paying else 'put aside'} {fmt(step)}; "
                     + (f"{fmt(left)} left to pay" if paying else f"{fmt(target - left)} saved so far"))
        if months > 14 and k == 6:
            lines.append(f"- ... the same {fmt(rate)} each month ...")
            break
    if months > 14:
        lines.append(f"- **Month {months}**: the last {fmt(target - rate * (months - 1))}")
    tips = ["Set up an automatic transfer on payday so the amount moves before you can spend it."]
    if paying and not re.search(r"(?i)ignore interest|no interest|0%|interest[- ]free", goal):
        tips.append("This ignores interest; with interest the balance takes a little longer, so pay a bit more if you can.")
    if not paying:
        tips.append("Keep it in a separate savings account so it isn't mixed with everyday money.")
    return '\n'.join(lines + [''] + [' '.join(tips)])


def money_missing(goal):
    if money_plan(goal) is None and re.search(r"(?i)\b(?:save|saving|savings|pay (?:off|down|back)|debt|balance)\b", goal) \
            and _money(goal) and re.search(r"(?i)\bplan\b", goal):
        return "How much can you put towards it each month?"
    return None


# ------------------------------------------------------------------------------------------------ people and jobs

JOBS = [  # (job, easy enough for a young child)
    ('Set and clear the table', True), ('Feed the pet / water the plants', True), ('Tidy toys and their own room', True),
    ('Put clean laundry away', True), ('Match socks and fold towels', True),
    ('Load or unload the dishwasher', False), ('Vacuum the living room', False), ('Take out the bins and recycling', False),
    ('Wipe the bathroom sink and mirror', False), ('Sweep or mop the kitchen floor', False), ('Clean the kitchen worktops and hob', False),
]


def rota(goal, ops):
    """Jobs shared between people over the week: a chore chart or a cleaning rota."""
    if not re.search(r"(?i)\b(?:chores?|rota|roster|chart|split (?:the )?(?:jobs|cleaning|housework)|cleaning schedule)\b", goal):
        return None
    names = [n for n in re.findall(r"\b[A-Z][a-z]+\b", goal) if n not in ('Make', 'Create', 'Write', 'Give', 'Can', 'Could', 'Help', 'Please', 'Plan',
                                                                       'I', 'My', 'Me') and n not in DAYS]
    if re.search(r"(?i)\b(?:me|myself|i)\s+and\b|\band\s+me\b", goal):
        names = ['You'] + names
    if len(names) < 2:
        return None
    ages = {}
    for op in ops:
        if op[0] in ('situation', 'fact'):
            for nm, age in re.findall(rf"\b([A-Z][a-z]+)\s+(?:is|'s)\s+({NUM})\b", op[1]):
                ages[nm] = _n(age)
    kids = bool(re.search(r"(?i)\b(?:kids|children|sons?|daughters?|boys|girls)\b", goal))
    young = [nm for nm in names if ages.get(nm) is not None and ages[nm] < 9]
    older = [nm for nm in names if nm not in young]
    easy = [j for j, e in JOBS if e]
    hard = [j for j, e in JOBS if not e]
    if not kids:
        easy, hard = [], [j for j, e in JOBS if not e] + ['Change the bed sheets', 'Do the food shop']
    lines = [f"**Weekly {'chore chart' if kids else 'cleaning rota'}**", '']
    for nm in names:
        if nm in young:
            jobs = easy[young.index(nm)::len(young)][:3]
        elif young:
            jobs = hard[older.index(nm)::len(older)][:4]
        else:
            jobs = (easy + hard)[older.index(nm)::len(older)][:4] if kids else hard[older.index(nm)::len(older)][:4]
        lines.append(f"**{nm}**{f' (age {ages[nm]}, easier jobs)' if nm in young else ''}:")
        lines += [f"- {j}" for j in jobs]
        lines.append('')
    if not kids:
        lines.append("Swap lists each week so nobody always gets the bathroom.")
    else:
        lines.append("Tick each job off on the chart; a small weekly reward for a full row keeps it going.")
    return '\n'.join(lines).strip()


# ------------------------------------------------------------------------------------------------ sessions over weeks

def sessions(goal, ops):
    """Activities spread over weeks, a set number of days a week, building up gently: an exercise or practice plan."""
    weeks = re.search(rf"(?i)\b({NUM})[- ]weeks?\b", goal)
    if not weeks and re.search(rf"(?i)\b{NUM}[- ]days?\b[^.]*\bweek\b|\b{NUM}\s+(?:days|times|sessions)\s+(?:a|per|each)\s+week\b", goal):
        return _one_week(goal, ops)
    if not weeks or not re.search(r"(?i)\b(?:exercise|fitness|fitter|workout|training|walk|walking|swim|run|cycle|yoga|strength|"
                                  r"practi[sc]e|stretch)\w*\b", goal):
        return None
    n = _n(weeks[1])
    per = re.search(rf"(?i)\b({NUM})\s+(?:days|times|sessions)\s+(?:a|per|each)\s+week\b", goal)
    per = _n(per[1]) if per else 3
    removed = [op[1].casefold() for op in ops if op[0] == 'removed']
    listed = re.search(r"(?i)\bwith\s+([^.]+?)(?:,\s*(?:\w+\s+)?(?:\d+|one|two|three|four|five)\s+(?:days|times)|\.|$)", goal)
    items = []
    if listed:
        items = [re.sub(r"(?i)^(?:and|some|a bit of|a little)\s+", '', x.strip()) for x in re.split(r",|\band\b", listed[1]) if x.strip()]
        items = [x for x in items if x and not any(r.split()[-1] in x.casefold() for r in removed)]
    if not items:
        items = ['brisk walking', 'strength work (squats, push-ups, rows)', 'easy cycling or a swim']
        items = [x for x in items if not any(r.split()[-1].rstrip('ming') in x.casefold() for r in removed)]
    slots = {1: ['Wednesday'], 2: ['Tuesday', 'Saturday'], 3: ['Monday', 'Wednesday', 'Saturday'],
             4: ['Monday', 'Tuesday', 'Thursday', 'Saturday'], 5: DAYS[:5]}.get(per, DAYS[:per])
    lines = [f"**{n}-week plan, {per} days a week**", '']
    for w in range(1, n + 1):
        minutes = 20 + round(15 * (w - 1) / max(1, n - 1))
        day_plan = []
        for k, day in enumerate(slots):
            what = items[(k + w - 1) % len(items)]
            day_plan.append(f"{day}: {what}, {minutes} min")
        lines.append(f"- **Week {w}**: " + '; '.join(day_plan))
    lines += ['', "Start easy enough to finish each session, add a few minutes each week, and take a rest day between harder sessions."]
    return '\n'.join(lines)


def _one_week(goal, ops):
    """One week of sessions ("a 4-day workout week, 30 minutes a session, no equipment"): the days, the length the user
    gave, and only what their limits allow."""
    kind = re.search(r"(?i)\b((?:exercise|fitness|workout|training|strength|yoga|stretch|cardio|hiit)\w*)\b", goal)
    if not kind:
        return None
    per = re.search(rf"(?i)\b({NUM})[- ]days?\b|\b({NUM})\s+(?:days|times|sessions)\s+(?:a|per|each)\s+week\b", goal)
    per = min(_n(per[1] or per[2]) or 3, 7)
    mins = re.search(r"(?i)\b(\d+)\s*(?:minutes?|mins?)\b", goal)
    mins = int(mins[1]) if mins else 30
    bare = re.search(r"(?i)\b(?:no|without(?: any)?)\s+(?:equipment|gym|weights)\b|\bbodyweight\b|\bat home\b", goal)
    removed = [op[1].casefold() for op in ops if op[0] == 'removed']
    kinds = [('Lower body', 'squats, lunges, glute bridges, calf raises' if bare else 'goblet squats, lunges, deadlifts'),
             ('Upper body and core', 'push-ups (knees if needed), chair dips, plank, superman holds' if bare else 'dumbbell press, rows, plank'),
             ('Cardio intervals', 'jumping jacks, high knees, mountain climbers, 40 s on and 20 s off' if bare else 'bike or rower intervals'),
             ('Full body and mobility', 'burpees, squat to reach, bird dog, long stretches' if bare else 'kettlebell swings, step-ups, stretches')]
    kinds = [k for k in kinds if not any(r.split()[-1] in (k[0] + ' ' + k[1]).casefold() for r in removed)] or kinds
    slots = {1: ['Wednesday'], 2: ['Tuesday', 'Saturday'], 3: ['Monday', 'Wednesday', 'Saturday'],
             4: ['Monday', 'Tuesday', 'Thursday', 'Saturday'], 5: DAYS[:5]}.get(per, DAYS[:per])
    warm, cool = (5, 5) if mins >= 25 else (3, 2)
    lines = [f"**{per}-day {kind[1].casefold()} week, {mins} minutes a session" + (", no equipment" if bare else '') + "**", '']
    for k, day in enumerate(slots):
        name, moves = kinds[k % len(kinds)]
        lines.append(f"- **{day}: {name}** ({mins} min): {warm} min warm-up, {mins - warm - cool} min of {moves} in rounds, "
                     f"{cool} min cool-down")
    lines += ['', "Rest or walk on the other days. Stop any move that hurts, and add a round once a session feels easy."]
    return '\n'.join(lines)


# ------------------------------------------------------------------------------------------------ tips into a checklist

def as_checklist(text):
    """Turn advice bullets or numbered steps into a checklist the user can tick off."""
    items = []
    for line in text.split('\n'):
        m = re.match(r"\s*(?:[-*•]|\d+[.)])\s+(.+)$", line)
        if m:
            item = re.sub(r"\*\*", '', m[1]).strip()
            items.append(item)
    if len(items) < 3:
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", re.sub(r"\s*\n+\s*", ' ', text)) if len(s.split()) > 3]
        items = sentences
    if len(items) < 3:
        return None
    return '\n'.join(['**Checklist**', ''] + [f"- [ ] {i}" for i in items])


def as_steps(text):
    """An explanation as numbered steps, one idea each, in the order the text gives them."""
    bullets = [re.sub(r"\*\*", '', m[1]).strip() for m in re.finditer(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+(.+)$", text)]
    if len(bullets) >= 2:
        return '\n'.join(f"{k}. {b[:1].upper() + b[1:]}" for k, b in enumerate(bullets[:8], 1))
    flat = re.sub(r"\*\*|__", '', re.sub(r"\s*\n+\s*", ' ', text)).strip()
    flat = re.sub(r"(?i)^(?:here'?s what (?:generally |tends to )?helps?:?|a couple of things that usually help:?)\s*", '', flat)
    flat = re.sub(r"\s+-\s+", ' ', flat)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", flat) if len(s.split()) >= 4]
    sentences = [s for s in sentences if not re.match(r"(?i)(?:want me|would you like|let me know|i can|happy to)\b", s)]
    if len(sentences) < 3:
        parts = [p.strip() for p in re.split(r";\s+|,\s+(?:then|and then)\s+", flat) if len(p.split()) >= 3]
        sentences = parts if len(parts) >= 3 else sentences
    if len(sentences) < 2:
        return None
    return '\n'.join(f"{k}. {s[:1].upper() + s[1:]}" for k, s in enumerate(sentences[:8], 1))


# ------------------------------------------------------------------------------------------------ partial plans

def partial(goal, question):
    """What can be laid out before the one missing fact arrives, so the user gets a plan and one question."""
    fmt = lambda v: f"${v:,.0f}"
    if re.search(r"(?i)month", question):
        target = next((v for v, s, e in _money(goal)), None)
        if target:
            rates = [r for r in (50, 100, 150, 200, 250, 300, 500, 1000) if target / r <= 36][:4] or [math.ceil(target / 12)]
            lines = [f"**How long {fmt(target)} takes at different monthly amounts**", '']
            lines += [f"- {fmt(r)} a month: {math.ceil(target / r)} months" for r in rates]
            return '\n'.join(lines)
    if re.search(r"(?i)where", question):
        m = re.search(rf"(?i)\b({NUM})[- ](?:day|night)s?\b", goal)
        n = min(_n(m[1]) or 2, 7) if m else (2 if re.search(r"(?i)weekend", goal) else 3)
        lines = [f"**{n}-day outline** (I'll fill in places once I know where)", '']
        shape = [("Morning", "arrive, drop bags, walk the centre to get your bearings"),
                 ("Afternoon", "the one sight you most want to see, booked ahead if it needs tickets"),
                 ("Evening", "dinner somewhere local, booked for two")]
        later = [("Morning", "a slower start: breakfast out, then a market, park or viewpoint"),
                 ("Afternoon", "a museum, a short hike or a boat trip, depending on the place"),
                 ("Evening", "a relaxed last night; pack before bed")]
        for d in range(1, n + 1):
            parts = shape if d == 1 else later
            lines.append(f"- **Day {d}**: " + '; '.join(f"{a}: {b}" for a, b in parts))
        return '\n'.join(lines)
    return None


_PEOPLE_WORDS = r"(?:people|persons|adults|guests|of us|friends|kids|children)"
_SHARES = {
    # what a spending budget usually goes on, as shares of the total (rounded guides, not rules)
    'food': [('Staples (bread, rice, pasta, oats, tins)', .20), ('Fruit and vegetables', .25), ('Protein (eggs, beans, meat or fish)', .25),
             ('Dairy or alternatives', .12), ('Snacks, drinks and treats', .10), ('Buffer for top-ups', .08)],
    'general': [('Needs (rent, bills, food, transport)', .50), ('Wants (eating out, hobbies, subscriptions)', .30),
                ('Savings or paying down debt', .20)],
}


def _people(text):
    counts = [_n(m[1]) for m in re.finditer(rf"(?i)\b({NUM})\s+(?:\w+\s+)?{_PEOPLE_WORDS}\b|\b({NUM})\s+of\s+us\b", text) if m[1]]
    counts += [_n(m[1]) for m in re.finditer(rf"(?i)\b({NUM})\s+of\s+us\b", text)]
    return counts[-1] if counts else None


def budget_split(goal, situation=''):
    """A spending budget ("a weekly grocery budget of $120 for two adults") split into the usual categories, per person when
    the people are given; a later fact (a new baby) adds its own line."""
    if not re.search(r"(?i)\bbudget\b", goal) or re.search(r"(?i)\b(?:save|saving|pay (?:off|down)|debt)\b", goal):
        return None
    money = _money(goal)
    if not money:
        return None
    total = money[0][0]
    cur = (re.search(r"[$£€]", goal) or ['$'])[0]
    fmt = lambda v: f"{cur}{v:,.0f}" if abs(v - round(v)) < 0.01 else f"{cur}{v:,.2f}"
    period = (re.search(r"(?i)\b(weekly|monthly|daily|yearly|week|month|day|year)\b", goal) or [None, 'month'])[1].casefold()
    period = {'weekly': 'week', 'monthly': 'month', 'daily': 'day', 'yearly': 'year'}.get(period, period)
    kind = 'food' if re.search(r"(?i)\b(?:grocer\w*|food|shopping|meals?)\b", goal) else 'general'
    both = goal + ' ' + situation
    people = _people(both)
    shares = list(_SHARES[kind])
    extra = re.search(r"(?i)\b(baby|newborn|toddler|puppy|kitten|dog|cat)\b", situation)
    if extra:
        word = extra[1].casefold()
        label = {'baby': 'Baby (nappies, wipes, formula or baby food)', 'newborn': 'Baby (nappies, wipes, formula or baby food)',
                 'toddler': 'Toddler food and nappies'}.get(word, f"Pet food for the {word}")
        shares = [(name, share * 0.85) for name, share in shares] + [(label, 0.15)]
    lines = [f"**{period.title()}ly budget: {fmt(total)}**" if period != 'day' else f"**Daily budget: {fmt(total)}**"]
    if people:
        lines[0] += f" for {people} ({fmt(total / people)} a person)"
    lines.append('')
    lines += [f"- **{name}**: about {fmt(total * share)}" for name, share in shares]
    tips = ["Write the shopping list from a meal plan before you shop, and check the cupboards first.",
            "Keep a running total on your phone as you shop, and move anything left at the end into next "
            f"{period}'s buffer."] if kind == 'food' else \
           ["Pay the needs and the savings first, on payday, and spend from what is left.",
            "Check your bank app once a week against these numbers and move money between lines if one runs over."]
    if extra and kind == 'food':
        tips.insert(0, f"With the {extra[1].casefold()} the total stays {fmt(total)}, so the other lines each give up a little.")
    return '\n'.join(lines + [''] + [f"- {t}" for t in tips])


def menu(goal, situation=''):
    """A menu for the guests given, with the dietary needs in the request or a later turn covered."""
    if not re.search(r"(?i)\bmenu\b", goal):
        return None
    both = goal + ' ' + situation
    people = _people(both)
    veg = re.search(rf"(?i)\b(?:({NUM})\s+(?:of\s+(?:them|us)\s+)?(?:are|is)\s+|)(vegetarian|vegan)s?\b", both)
    gluten = re.search(r"(?i)\b(?:gluten[- ]free|coeliac|celiac)\b", both)
    head = f"**Dinner menu for {people}**" if people else "**Dinner menu**"
    main = "**Main**: a slow-roast chicken or a lamb shoulder, carved at the table"
    if veg:
        who = f"{veg[1]} {'vegans' if veg[2].casefold() == 'vegan' else 'vegetarians'}" if veg[1] else f"the {veg[2].casefold()} guests"
        main += (f", plus a {veg[2].casefold()} main for {who}: a roasted vegetable and chickpea tagine or a mushroom and lentil "
                 "pie that everyone can share")
    lines = [head, '',
             "- **Starter**: a seasonal soup or a salad with a sharp dressing; both can be made the day before" +
             (" (keep it vegetarian so everyone can have it)" if veg else ''),
             f"- {main}",
             "- **Sides**: roast potatoes or rice, one green vegetable, and a big salad",
             "- **Dessert**: something made ahead, like a fruit crumble or a chocolate mousse, with cream or ice cream",
             "- **Drinks**: water on the table, one red, one white, and a good non-alcoholic option"]
    if gluten:
        lines.append("- **Gluten-free**: thicken sauces with cornflour, serve rice or potatoes rather than bread, and check stock cubes")
    if people:
        lines += ['', f"Cook for {people + 1}: a little extra means no one goes short, and leftovers keep for the next day."]
    lines += ["Do as much as you can the day before, so on the night you only roast the main and finish the sides."]
    return '\n'.join(lines)
