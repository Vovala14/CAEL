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
    from . import day_plan
    span = day_plan.day_span(goal)
    if span and all(d in DAYS for d in span) and re.search(r"(?i)\b(?:mon|tues|wednes|thurs|fri|satur|sun)days?\b|\bweekends?\b", goal) and \
            re.search(r"(?i)\b(?:to|till|until|through)\b|,|\band\b|\bcan'?t\b|\bnot\b|\bweekend\b", goal):
        return span                               # "Monday to Wednesday", "Monday, Wednesday and Friday", less the days ruled out
    if re.search(r"(?i)\b(?:weeknights|weekdays|school (?:days|week|lunches)|work(?:ing)?\s+(?:days|week)|for (?:school|work)|at (?:the\s+)?(?:office|work))\b", goal):
        return DAYS[:5]
    m = re.search(rf"(?i)\b({NUM})[- ]days?\b", goal)
    if m and _n(m[1]) and _n(m[1]) <= 7:
        return DAYS[:_n(m[1])]
    return DAYS


# ------------------------------------------------------------------------------------------------ meals

DISHES = {  # dish: what it contains (for includes and exclusions), then how it is cooked (oven, hob, grill, microwave, kettle, nocook)
    'dinner': [('Chicken and vegetable tray bake with potatoes', 'chicken meat | oven'), ('Lentil bolognese with pasta', 'lentils pasta wheat | hob'),
               ('Salmon, rice and greens', 'salmon fish | oven hob'), ('Chicken fajitas with peppers', 'chicken meat peppers tortilla wheat | hob'),
               ('Black bean chilli with rice', 'beans | hob'), ('Egg fried rice with peas', 'egg rice | hob'),
               ('Beef and broccoli stir-fry with noodles', 'beef meat noodles wheat | hob'), ('Tomato and mozzarella baked gnocchi', 'cheese dairy pasta wheat | oven'),
               ('Chickpea and spinach curry with rice', 'chickpeas | hob'), ('Turkey burgers with salad', 'turkey meat bread wheat | grill hob'),
               ('Peanut noodle stir-fry with tofu', 'peanut nuts tofu soy noodles wheat | hob'),
               ('Jacket potato with baked beans and salad', 'potato beans | microwave'),
               ('Microwave rice with chickpea and spinach curry from a tin', 'rice chickpeas | microwave'),
               ('Couscous with chickpeas, peppers and lemon', 'couscous wheat chickpeas peppers | kettle'),
               ('Bean and sweetcorn burrito bowl with microwave rice', 'beans rice sweetcorn | microwave'),
               ('Lentil and vegetable soup with a jacket potato', 'lentils potato | microwave'),
               ('Rice noodles with tofu, greens and soy', 'rice noodles tofu soy | kettle'),
               ('Pasta with tomato, spinach and white beans', 'beans pasta wheat | hob'),
               ('Mushroom and pea risotto', 'rice dairy | hob')],
    'lunch': [('Cheese and cucumber wrap, apple slices', 'cheese dairy wheat | nocook'), ('Pasta salad with sweetcorn and tuna', 'tuna fish pasta wheat | nocook'),
              ('Hummus and veggie sticks with pitta', 'chickpeas sesame wheat | nocook'), ('Ham and cheese sandwich, grapes', 'ham pork meat cheese dairy wheat | nocook'),
              ('Chicken and rice box with peas', 'chicken meat rice | microwave'), ('Peanut butter and banana sandwich', 'peanut nuts wheat | nocook'),
              ('Cold pizza pinwheels and cherry tomatoes', 'cheese dairy wheat | nocook'), ('Egg muffin bites and a yoghurt', 'egg dairy | nocook'),
              ('Lentil soup heated in the microwave, with an apple', 'lentils | microwave'),
              ('Rice, black bean and salsa bowl', 'rice beans | microwave'),
              ('Jacket potato with beans', 'potato beans | microwave'),
              ('Chickpea, cucumber and tomato salad', 'chickpeas | nocook'),
              ('Cold pasta salad with peppers, sweetcorn and olive oil', 'pasta wheat | nocook'),
              ('Bean and salsa wrap with a banana', 'beans wheat tortilla | nocook'),
              ('Couscous with roasted vegetables and raisins', 'couscous wheat | nocook'),
              ('Crackers, oatcakes and a jam sandwich with an apple', 'wheat | nocook'),
              ('Rice salad with beans, peppers and sweetcorn', 'rice beans | nocook'),
              ('Rice cakes with peanut butter, a banana and a handful of nuts', 'rice peanut nuts | nocook'),
              ('Potato salad with peas, spring onion and an olive oil dressing', 'potato | nocook'),
              ('Quinoa salad with chickpeas, cucumber and lemon', 'quinoa chickpeas | nocook')],
    'breakfast': [('Overnight oats with berries', 'oats dairy | nocook'), ('Scrambled eggs on toast', 'egg wheat | hob'),
                  ('Yoghurt with granola and fruit', 'dairy nuts | nocook'), ('Banana pancakes', 'egg wheat | hob'), ('Porridge with honey', 'oats honey | microwave hob'),
                  ('Oats with plant milk and banana', 'oats | microwave')],
}
KIT = ('oven', 'hob', 'grill', 'microwave', 'kettle')
# what a diet rules out, by what a dish contains
DIET_OUT = {'vegan': 'meat chicken beef turkey ham pork salmon tuna fish egg cheese dairy honey',
            'vegetarian': 'meat chicken beef turkey ham pork salmon tuna fish',
            'pescatarian': 'meat chicken beef turkey ham pork',
            'dairy-free': 'cheese dairy', 'gluten-free': 'wheat pasta noodles bread tortilla couscous',
            'nut-free': 'nuts peanut', 'egg-free': 'egg', 'halal': 'pork ham', 'kosher': 'pork ham'}


PERISHABLE = 'cheese dairy egg meat chicken ham turkey tuna salmon fish yoghurt'


def _contains(dish):
    return dish[1].split('|')[0]


def _cooked_by(dish):
    return set((dish[1].split('|') + [''])[1].split()) or {'hob'}


def kitchen(text):
    """The cooking kit the user has: "I only have a microwave and a kettle" keeps those; "no oven" drops one."""
    have = set(KIT)
    only = re.search(r"(?i)\b(?:only|just)\s+(?:have|got|has|a|an)\b[^.;]*|\b(?:there'?s|there\s+is)\s+only\b[^.;]*|\bonly\s+(?:a|an)\s+\w+[^.;]*", text)
    if only:
        named = {k for k in KIT if re.search(rf"(?i)\b{k}s?\b", only[0])}
        if named:
            have = named
    for m in re.finditer(r"(?i)\b(?:no|without|don'?t\s+have\s+(?:a|an|any)?|haven'?t\s+got\s+(?:a|an|any)?)\s*(?:\w+\s+or\s+)?(oven|hob|stove|grill|microwave|kettle)s?\b", text):
        have.discard({'stove': 'hob'}.get(m[1].casefold(), m[1].casefold()))
    for m in re.finditer(r"(?i)\bno\s+(oven|hob|stove|grill|microwave)\s+or\s+(oven|hob|stove|grill|microwave)\b", text):
        for k in (m[1], m[2]):
            have.discard({'stove': 'hob'}.get(k.casefold(), k.casefold()))
    return have


def diet_words(text):
    """What the user's own diet or intolerance rules out ("I'm vegan", "I can't have dairy")."""
    out = set()
    from .plan_frame import read, DIETS
    for n, diet in read(text)['diets']:
        if n is None:
            out |= set(DIET_OUT.get(diet, '').split())
    for m in re.finditer(r"(?i)(?<!\bnot\s)(?<!\bno\s)\b(vegan|vegetarian|pescatarian|dairy-free|gluten-free|nut-free|egg-free|halal|kosher)\b", text):
        if not re.search(r"(?i)\b(?:my|our|his|her|their)\s+\w+\s+(?:is|are)\s+$", text[:m.start()][-40:]):
            out |= set(DIET_OUT.get(m[1].casefold(), '').split())
    for m in re.finditer(r"(?i)\b(?:i|we)\s+(?:can'?t|cannot|don'?t|do\s+not)\s+(?:have|eat)\s+(?:any\s+)?([a-z]+)", text):
        word = m[1].casefold()
        out |= set(DIET_OUT.get({'dairy': 'dairy-free', 'gluten': 'gluten-free', 'nuts': 'nut-free', 'eggs': 'egg-free', 'meat': 'vegetarian'}.get(word, ''), word).split())
    return out


def meal_shopping(text):
    """Compose a meal and its quantities from compatible ingredient roles."""
    if not (re.search(r'(?i)\b(?:meal|lunch(?:es)?|dinner|picnic|breakfast)\b',text)
            and re.search(r'(?i)\b(?:shopping|grocery|ingredient) list\b',text)):
        return
    if re.search(r'(?i)\b(?:using only|only use|only have|allerg(?:y|ic)|intoleran\w*|medical|baby|infant)\b',text):
        return
    from .plan_frame import read
    frame=read(text)
    # The requested output quantity takes precedence over quantities
    # attached to dietary subgroups ("one of us is vegetarian").
    portions=re.search(rf'(?i)\b({NUM})\s+(?:packed\s+)?(?:meals?|lunch(?:es)?|dinners?|breakfasts?|servings?|portions?)\b',text)
    count=_n(portions[1]) if portions else frame['people']
    if not count or count>30:
        return
    shelf=bool(re.search(r'(?i)\b(?:no|without|don.t have|can.t use)\s+(?:a\s+|the\s+)?(?:fridge|refrigerator|refrigeration|cooler)\b',text))
    supported={'vegetarian','vegan','dairy-free','gluten-free','nut-free'}
    diets={diet for _,diet in frame['diets']}
    diets.update(word for word in supported if re.search(r'\b'+re.escape(word)+r'\b',text,re.I))
    if diets-supported:
        return
    excluded=set(frame['dislikes'])
    for match in re.finditer(r'(?i)\b(?:no|without|avoid)\s+([a-z]+)(?:\s+or\s+([a-z]+))?',text):
        excluded.update(w.casefold() for w in match.groups() if w)
    # Each ingredient fills a distinct role. The label covers its storage
    # requirement as sold, and per-serving quantities scale together.
    components=(
        (('whole-grain crackers','individual portion',{'wheat','gluten'},True),
         ('plain rice cakes','individual portion',set(),True)),
        (('ready-to-eat chickpeas','single-serving sealed pouch',{'chickpeas','beans','legumes'},True),
         ('ready-to-eat lentils','single-serving sealed pouch',{'lentils','legumes'},True),
         ('tuna','single-serving sealed can',{'fish','tuna'},True),
         ('hummus','individual portion',{'chickpeas','sesame','legumes'},False)),
        (('whole apple','piece',{'apple','apples','fruit'},True),
         ('whole orange','piece',{'orange','oranges','fruit'},True),
         ('whole banana','piece',{'banana','bananas','fruit'},True)),
    )
    if diets&{'vegetarian','vegan'}:
        excluded.update(('fish','meat'))
    if 'gluten-free' in diets:
        excluded.update(('wheat','gluten'))
    if 'dairy-free' in diets or 'vegan' in diets:
        excluded.add('dairy')
    if 'nut-free' in diets:
        excluded.update(('nut','nuts','peanut','peanuts'))
    picked=[]
    for choices in components:
        eligible=[item for item in choices if not (item[2]&excluded) and (item[3] or not shelf)]
        if not eligible:
            return
        picked.append(eligible[0])
    names=', '.join(item[0] for item in picked[:-1])+' and '+picked[-1][0]
    lines=[f"Meal for {count} "+('person' if count==1 else 'people')+f": {names}.",
           "\nShopping list"]
    for name,unit,_,_ in picked:
        if unit=='piece':
            lines.append(f"- {count} {name if count==1 else name+'s'}")
        else:
            plural=unit+('es' if unit.endswith(('ch','sh','s','x')) else 's')
            lines.append(f"- {count} {unit if count==1 else plural} of {name}")
    lines.append("\nPack one portion of each item per person. Serve the ready-to-eat protein with the crackers or rice cakes and the whole fruit on the side.")
    if shelf:
        lines.append("Choose unopened products labelled for room-temperature storage. Open them at mealtime and discard opened leftovers if refrigeration is unavailable.")
    lines.append("Check ingredient and storage labels on the products you buy.")
    return tuple(lines)


def meals(goal, ops, banned=()):
    # what is being planned is named in the request sentence; a later fact ("she naps after lunch") only adds to it
    request = re.split(r"(?<=[.!?])\s+", goal.strip())[0]
    m = re.search(r"(?i)\b(dinners?|suppers?|lunch(?:es|box(?:es)?)?|breakfasts?|meals?)\b", request)
    if not m or not re.search(r"(?i)\b(?:plan|menu|week|ideas|each day|every day|days?)\b", request):
        return None
    if re.search(r"(?i)\b(?:a|one|the)\s+(?:\w+\s+)?(?:dinner|supper|lunch)\s+(?:party\s+)?for\b", request) \
            and not re.search(r"(?i)\b(?:week|days|each|every|nights)\b", request):
        return None                               # one dinner for some friends is an occasion, not a week of meals
    word = m[1].casefold()
    slot = 'dinner' if word.startswith(('dinner', 'supper', 'meal')) else 'lunch' if word.startswith('lunch') else 'breakfast'
    days = days_of(goal, ops)
    excluded = set(b.casefold() for b in banned) | {op[1].casefold() for op in ops if op[0] in ('exclude', 'removed')}
    diet_out = diet_words(goal)
    have = kitchen(goal)
    cap = re.search(r"(?i)\b(?:under|less\s+than|within|no\s+more\s+than|max(?:imum)?|in)\s+(\d+)\s*(?:minutes?|mins?)\b|\b(\d+)\s*(?:minutes?|mins?)\s+(?:or\s+less|max(?:imum)?)\b", goal)
    quick = bool(cap and int(cap[1] or cap[2]) < 40)
    if quick:
        have = have - {'oven'}                    # a bake takes longer than the time allowed
    packed = slot == 'lunch' and re.search(r"(?i)\b(?:packed|lunch\s*box(?:es)?)\b", request)
    if packed:
        have = have & {k for k in KIT if re.search(rf"(?i)\b{k}\b", goal)}    # a packed lunch is eaten away from the kitchen
    excluded -= set(KIT) | {'stove', 'cooker', 'slow', 'fridge', 'freezer'}
    cold = not re.search(r"(?i)\b(?:no|without|(?:don'?t|doesn'?t)\s+have\s+(?:a|an|any)?|haven'?t\s+got\s+(?:a|an|any)?|there'?s\s+no)\s*(?:(?:a|an)\s+)?(?:[a-z]+\s*(?:,|\bor\b|\band\b|\bnor\b)\s*(?:(?:a|an)\s+)?){0,3}fridge\b", goal)
    keeps = lambda d: cold or not (set(_contains(d).split()) & set(PERISHABLE.split()))
    words = lambda x: set(re.findall(r"[a-z]+", x.casefold()))
    ok = [d for d in DISHES[slot] if not any(words(e) & (words(d[0]) | set(_contains(d).split())) or
                                             any(w.rstrip('s') in _contains(d) or w.rstrip('s') in d[0].casefold() for w in words(e))
                                             for e in excluded)
          and not (set(_contains(d).split()) & diet_out)
          and (_cooked_by(d) & (have | {'nocook'})) and keeps(d)]
    if not ok:
        return None
    wanted = [(op[1].casefold(), op[2]) for op in ops if op[0] == 'include']
    order = []
    for item, how in wanted:
        times = 2 if re.search(r"(?i)\btwice|two\b", how) else 3 if re.search(r"(?i)\bthree|3\b", how) else 1
        with_item = [d for d in ok if item.rstrip('s') in d[0].casefold() or item.rstrip('s') in _contains(d)]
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
        have_it = [k for k, d in enumerate(plan) if item.rstrip('s') in d[0].casefold() or item.rstrip('s') in _contains(d)]
        spare = [d for d in ok if item.rstrip('s') in d[0].casefold() or item.rstrip('s') in _contains(d)]
        k = len(plan) - 1
        while len(have_it) < need and spare and k >= 0:
            if k not in have_it:
                plan[k] = spare[len(have_it) % len(spare)]
                have_it.append(k)
            k -= 2
    title = {'dinner': 'Dinner plan', 'lunch': 'Lunch plan', 'breakfast': 'Breakfast plan'}[slot]
    if packed:
        title = 'Packed lunch plan'
    span = f"{days[0]} to {days[-1]}" if len(days) > 1 else days[0]
    lines = [f"**{title}, {span}**", '']
    lines += [f"- **{day}**: {dish[0]}" for day, dish in zip(days, plan)]
    note = []
    if excluded:
        heads = sorted(w for w in excluded if w in ('meat', 'fish', 'pork', 'beef', 'chicken', 'lamb', 'seafood', 'shellfish', 'turkey',
                                                    'nuts', 'nut', 'peanut', 'dairy', 'egg', 'eggs', 'gluten', 'tomato', 'tomatoes'))
        shown = heads if len(excluded) > 6 and heads else sorted(excluded)[:6]
        note.append(f"Nothing here contains {', '.join(shown)}; still check labels on bought items.")
    if quick:
        note.append(f"Each is a hob, microwave or kettle dish that fits in about {int(cap[1] or cap[2])} minutes; nothing needs the oven.")
    if wanted:
        note.append(f"{wanted[0][0].capitalize()} is in {sum(wanted[0][0].rstrip('s') in d[0].casefold() for d in plan)} of the {len(days)} days.")
    if diet_out:
        from .plan_frame import read
        diets = [d for n, d in read(goal)['diets'] if n is None]
        note.append(f"Every meal here is {' and '.join(diets)}." if diets else f"Nothing here contains {', '.join(sorted(diet_out)[:4])}.")
    if not cold:
        note.append("Everything here keeps without a fridge until lunchtime; an ice pack in the bag still helps on warm days.")
    if have != set(KIT) and not (packed and not have):
        kit = sorted(have & set(KIT))
        note.append(f"Everything can be made with {' and '.join('a ' + k for k in kit)}." if kit else "Nothing here needs cooking.")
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
    if money_plan(goal) is None and re.search(r"(?i)\b(?:save|saving|savings|pay (?:it )?(?:off|down|back)|debt|balance|owe|clear)\b", goal) \
            and _money(goal) and re.search(r"(?i)\b(?:plan|want|need|trying|would like|'d like|owe|goal|aim)\b", goal):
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
    if not weeks and re.search(r"(?i)\b\d+[- ]?(?:minutes?|mins?)\b", goal):
        return _one_session(goal, ops)
    if not weeks or not re.search(r"(?i)\b(?:exercise|fitness|fitter|workout|training|walk|walking|swim|run|cycle|yoga|strength|"
                                  r"stretch|get fit|cardio|gym)\w*\b", goal):
        return None                               # "practise guitar 20 minutes a day" is practice, not exercise
    n = _n(weeks[1])
    per = re.search(rf"(?i)\b({NUM})\s+(?:days|times|sessions)\s+(?:a|per|each)\s+week\b", goal)
    per = _n(per[1]) if per else 3
    removed = [op[1].casefold() for op in ops if op[0] == 'removed']
    listed = re.search(r"(?i)\bwith\s+([^.]+?)(?:,\s*(?:\w+\s+)?(?:\d+|one|two|three|four|five)\s+(?:days|times)|\.|$)", goal)
    items = []
    if listed:
        items = [re.sub(r"(?i)^(?:and|some|a bit of|a little)\s+", '', x.strip()) for x in re.split(r",|\band\b", listed[1]) if x.strip()]
        items = [x for x in items if x and not any(r.split()[-1] in x.casefold() for r in removed)]
    one = re.findall(r"(?i)\b(swim|run|jog|cycl|walk|row|yoga)\w*", goal)
    if not items and len({x.casefold() for x in one}) == 1:
        # one named activity ("a swimming plan"): its sessions vary the activity itself, not a general fitness mix
        act = {'swim': 'swimming', 'run': 'running', 'jog': 'jogging', 'cycl': 'cycling', 'walk': 'walking', 'row': 'rowing',
               'yoga': 'yoga'}[one[0].casefold()]
        items = [f"easy {act}, stopping whenever you need", f"{act} technique: short stretches with rests between",
                 f"longer steady {act} at a pace you can keep"]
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


LIMITS = [  # a sore or injured part, and the moves that load it, with what to do instead
    (r"knee", ['jump', 'lunge', 'squat', 'burpee', 'high knees', 'mountain climber', 'step-up', 'calf raise'],
     ['glute bridges', 'straight-leg raises', 'clamshells', 'wall sit (shallow)', 'seated leg extensions']),
    (r"back", ['burpee', 'deadlift', 'superman', 'sit-up', 'crunch', 'kettlebell', 'toe touch'],
     ['bird dog', 'dead bug', 'glute bridges', 'cat-cow', 'side-lying leg raises']),
    (r"shoulder", ['push-up', 'press', 'dip', 'plank', 'burpee', 'mountain climber'],
     ['band pull-aparts (or towel pulls)', 'wall slides', 'glute bridges', 'squats', 'standing march']),
    (r"wrist", ['push-up', 'plank', 'dip', 'burpee', 'mountain climber'],
     ['forearm plank', 'squats', 'glute bridges', 'standing march', 'dead bug']),
]


def _one_session(goal, ops):
    """One workout or stretch session of the minutes given, with moves that spare a sore part the user names."""
    kind = re.search(r"(?i)\b(workout|exercise|training|strength|stretch\w*|yoga|mobility|cardio|hiit)\b", goal)
    if not kind:
        return None
    mins = int(re.search(r"(?i)\b(\d+)[- ]?(?:minutes?|mins?)\b", goal)[1])
    stretch = re.search(r"(?i)stretch|yoga|mobility", kind[1])
    moves = (['neck rolls', 'shoulder rolls', 'cat-cow', "child's pose", 'knee-to-chest', 'figure-four stretch', 'hamstring stretch',
              'lying twist'] if stretch else
             ['squats', 'push-ups (knees if needed)', 'glute bridges', 'lunges', 'plank', 'dead bug', 'jumping jacks', 'standing march'])
    spared = []
    for part, bad, good in LIMITS:
        if re.search(rf"(?i)\b(?:bad|sore|injured|weak|dodgy|stiff|painful|hurt\w*|problem\w*\s+with\s+(?:my|a))\s+(?:\w+\s+)?{part}s?\b|\b{part}s?\s+(?:is|are|hurts?|injury|pain|problems?)\b", goal):
            spared.append(part)
            moves = [m for m in moves if not any(b in m.casefold() for b in bad)] + [g for g in good if g not in moves]
    warm, cool = (3, 2) if mins < 20 else (5, 5)
    work = max(4, mins - warm - cool)
    each = 40 if mins >= 15 else 30
    rounds = max(1, round(work * 60 / (len(moves[:5]) * (each + 20))))
    lines = [f"**{mins}-minute {'stretch routine' if stretch else 'home workout'}"
             + (f", easy on the {' and '.join(spared)}" if spared else '') + "**", '',
             f"- **Warm-up ({warm} min)**: march on the spot, arm circles, gentle hip circles"]
    if stretch:
        per = max(30, round(work * 60 / len(moves[:6])))
        lines += [f"- **{m.capitalize()}**: {per} seconds, breathing slowly" for m in moves[:6]]
    else:
        lines.append(f"- **Main ({work} min)**: {rounds} rounds of {each} s on, 20 s rest:")
        lines += [f"  - {m}" for m in moves[:5]]
    lines.append(f"- **Cool-down ({cool} min)**: slow walk, then stretch whatever feels tight")
    tail = ["Stop any move that hurts (dull effort is fine, sharp pain is not)."]
    if spared:
        tail.append(f"If the {spared[0]} pain is new or getting worse, get it checked by a GP or physio before training on it.")
    return '\n'.join(lines + [''] + tail)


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


_SIGHTS = [  # what a short city break is usually made of; each tagged by what it is, so a disliked kind is left out
    ('walk', "a walk through the old town or main square to get your bearings"),
    ('food', "lunch somewhere local (ask for the regional dish)"),
    ('views', "the best viewpoint: a hill, tower or rooftop, ideally near sunset"),
    ('museum', "one museum or gallery the city is known for"),
    ('market', "a local market or food hall"),
    ('park', "a park, river or seafront stroll"),
    ('shopping', "independent shops and cafés in the liveliest neighbourhood"),
    ('night', "dinner, then a bar, live music or a show"),
    ('tour', "a short guided walking or boat tour"),
]


def _clock(text):
    m = re.search(r"(?i)\b(noon|midday|midnight|\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\b", text)
    if not m:
        return None
    word = m[1].casefold()
    if word in ('noon', 'midday'):
        return 12
    if word == 'midnight':
        return 0
    h = int(re.match(r"\d+", word)[0])
    if 'pm' in word and h < 12:
        h += 12
    elif 'am' not in word and h < 8:
        h += 12                                   # "leave at 5": afternoon
    return h


# things to do sitting down, for someone who can't walk far
_SEATED = ['a bus or boat tour of the main sights', 'a long lunch somewhere with a view', 'a matinee show or concert',
           'afternoon tea in a café near the centre', 'one museum with lifts and benches (ask for a wheelchair if it helps)']


def trip(goal, situation='', excluded=()):
    """A short trip to a named place ("a weekend in Edinburgh"), laid out from the arrival to the departure the user gave,
    leaving out what they dislike."""
    if not re.search(r"(?i)\b(?:weekend|trip|break|holiday|day|days|getaway|city break|visit)\b", goal):
        return None
    if re.search(r"(?i)\b(?:save|saving|put\s+(?:money\s+)?aside|pay\s+(?:off|for)|afford|budget\s+for)\b[^.?!]*[$£€]\s?\d|[$£€]\s?\d[^.?!]*\b(?:save|saving)\b",
                 re.split(r"(?<=[.!?])\s+", goal.strip())[0]):
        return None                               # saving up for a holiday is a money plan, not the itinerary
    if re.search(r":\s*\S|\b(?:one|a|two)\s+(?:museum|market|day trip|beach|hike|show|tour|gallery)s?\s*,", goal):
        return None                               # the user listed what the trip holds: the itinerary reader keeps their list
    place = re.search(r"\b(?:in|to|around|of)\s+((?:[A-Z][a-z]+)(?:\s+[A-Z][a-z]+)?)", goal)
    if not place or place[1] in DAYS or place[1].casefold() in ('january', 'february', 'march', 'april', 'may', 'june', 'july', 'august',
                                                                 'september', 'october', 'november', 'december', 'spring', 'summer',
                                                                 'autumn', 'winter', 'christmas', 'easter'):
        return None                               # "by the end of March": a date, not a place to visit
    both = goal + '. ' + situation
    hated = {x.casefold().rstrip('s') for x in excluded}
    for m in re.finditer(r"(?i)\b(?:hates?|doesn'?t like|don'?t like|not into|no|avoid|skip|can'?t stand)\s+([a-z]+)", both):
        hated.add(m[1].casefold().rstrip('s'))
    hated |= {'museum'} if hated & {'gallery', 'galleries', 'galler'} else set()
    unable = {m[1].casefold() for m in re.finditer(r"(?i)\b(?:can'?t|cannot|can\s+not|unable\s+to|struggles?\s+to|doesn'?t|don'?t)\s+"
                                                   r"(walk|climb|stand|hike)\b(?:\s+(?:far|much|long|well|for\s+long|up\s+\w+))?", both)}
    if re.search(r"(?i)\b(?:can'?t|cannot|can\s+not|unable\s+to|struggles?\s+(?:with|to)|doesn'?t|don'?t)\s+(?:do|manage|use|take|climb|go\s+up)?\s*(?:the\s+|any\s+|many\s+|a\s+lot\s+of\s+)?(?:stairs|steps|hills)\b|\bno\s+(?:stairs|steps)\b", both):
        unable |= {'climb'}                        # "she can't do stairs": no towers, hills or climbs
    if re.search(r"(?i)\b(?:wheelchair|mobility\s+scooter|walking\s+frame|zimmer|crutches|walking\s+stick|cane|"
                 r"walks?\s+(?:with|using)\s+(?:a\s+)?(?:stick|frame|walker)|uses?\s+a\s+(?:stick|walker|frame))\b", both):
        unable |= {'walk', 'climb'}                # a wheelchair user: the same low-walking day, step-free
    if re.search(r"(?i)\bkeep\s+(?:the\s+)?walking\s+(?:short|light|down|to\s+a\s+minimum|minimal)|\b(?:no|not\s+much|little|less|minimal|without\s+much)\s+walking\b|"
                 r"\b(?:bad|sore|sprained|injured|weak|dodgy|broken|healing)\s+(?:ankle|knee|hip|foot|feet|leg|back)s?\b|\b(?:ankle|knee|hip|foot|leg)\s+(?:is|are|'s)\s+(?:bad|sore|sprained|injured|weak|playing\s+up)\b", both):
        unable |= {'walk', 'climb'}                # a bad ankle or "keep walking short": low walking, no hills
    car = re.search(r"(?i)\b(?:have|bring|bringing|take|taking|hire|hiring|rent|renting|drive|driving\s+up\s+in)\s+(?:a|the|our|my|their)\s+(?:own\s+)?car\b|\bby\s+car\b|\bwe'?(?:re|ll\s+be)\s+driving\b", both)
    from .request_state import forbidden_in
    sights = [(k, t) for k, t in _SIGHTS if not any(h in (k + ' ' + t).casefold() for h in hated)
              and not any(u in t.casefold() or forbidden_in(u, t) for u in unable)
              and not (unable & {'walk', 'climb', 'hike'} and re.search(r"(?i)\b(?:hill|tower|rooftop|climb|hike)\b", t))]
    if unable:
        day_sights = [x for x in sights if x[0] not in ('night', 'food')]
        rest = [x for x in sights if x[0] in ('night', 'food')]
        sights = [x for pair in zip(day_sights + [None] * len(_SEATED), [('sit', t) for t in _SEATED]) for x in pair if x] + rest
    weekend = re.search(r"(?i)\bweekend\b", goal)
    m = re.search(rf"(?i)\b({NUM})[- ](?:day|night)s?\b", goal)
    n = min(_n(m[1]) or 2, 5) if m else (2 if weekend else 1 if re.search(r"(?i)\bday\b", goal) else 3)
    arrive = re.search(r"(?i)\b(?:arrive|arriving|get\s+in|land|landing|from)\b[^.,;]*", both)
    leave = re.search(r"(?i)\b(?:leave|leaving|depart|departing|fly\s+(?:home|back)|train\s+home|until|till|to)\b[^.,;]*", situation) \
        or re.search(r"(?i)\b(?:leave|leaving|depart|departing)\b[^.,;]*", goal)
    start = _clock(arrive[0]) if arrive else None
    end = _clock(leave[0]) if leave else None
    days = DAYS[5:7] if weekend else [f"Day {k}" for k in range(1, n + 1)]
    names = re.findall(rf"(?i)\b({'|'.join(DAYS)})\b", both)
    if names and not weekend:
        first = DAYS.index(names[0].title())
        days = [DAYS[(first + k) % 7] for k in range(n)]
    slots = [('Morning', 9, 12), ('Afternoon', 13, 17), ('Evening', 18, 22)]
    lines = [f"**{'Weekend' if weekend else f'{n}-day trip'} in {place[1]}**", '']
    k = 0
    for d, day in enumerate(days):
        parts = []
        for label, a, b in slots:
            if d == 0 and start is not None and b <= start:
                continue
            if d == len(days) - 1 and end is not None and a >= end:
                continue
            if d == 0 and start is not None and a < start < b:
                label = f"From {start % 12 or 12}{'pm' if start >= 12 else 'am'}"
            if d == len(days) - 1 and end is not None and a < end <= b:
                label = f"{label} (until {end % 12 or 12}{'pm' if end >= 12 else 'am'})"
            what = 'night' if label.startswith('Evening') and any(x == 'night' for x, _ in sights) else None
            pick = next(((x, t) for x, t in sights if x == what), None) or sights[k % len(sights)]
            if label.startswith('Morning') and pick[0] in ('food', 'night'):
                k += 1
                pick = sights[k % len(sights)]       # lunch and nights out are not morning things
            if pick[0] != 'night':
                k += 1
            parts.append(f"{label}: {pick[1]}")
        if d == len(days) - 1 and end is not None:
            parts.append(f"back to the car and set off by {end % 12 or 12}{'pm' if end >= 12 else 'am'}" if car else
                         f"head to the station or airport by {(end - 1) % 12 or 12}{'pm' if end - 1 >= 12 else 'am'}")
        lines.append(f"- **{day}**: " + '; '.join(parts))
    tail = []
    if hated:
        tail.append(f"No {', '.join(sorted(h + 's' for h in hated))} in this plan.")
    if unable:
        wheels = re.search(r"(?i)\b(?:wheelchair|mobility\s+scooter)\b", both)
        tail.append(("Kept step-free: no towers, hill climbs or long stairs; ask for the lift at museums and stations."
                     if unable == {'climb'} else "Kept to little walking: " + ("short hops by car between stops" if car else "take a taxi or bus between stops") + ", no hill climbs, and seats booked where you can.")
                    + (" Check step-free access and accessible toilets before you go, and book wheelchair spaces on tours." if wheels else ''))
    if car:
        tail.append("With the car: drive between stops and use a car park close to each one (central parking fills up, so book a space ahead); "
                    + ("park as near as you can so the walk from the car stays short." if unable & {'walk'} else "leave it parked for the parts best seen on foot."))
    tail.append("Book anything with timed tickets ahead, and keep one slot loose in case you find somewhere you love.")
    return '\n'.join(lines + [''] + tail)


def spend_cut(goal, situation=''):
    """Bring a regular cost down: from what is spent now to the target, as a weekly budget and four weeks of steps."""
    both = goal + '. ' + situation
    now = re.search(r"(?i)\b(?:spend|spending|spent|pay|paying|costs?\s+(?:us|me))\s+(?:about\s+|around\s+|roughly\s+)?[$£€]\s?([\d,]+)\s*(?:a|per|each)?\s*(month|week)?", both)
    target = re.search(r"(?i)\b(?:get\s+it\s+(?:down\s+)?to|down\s+to|cut\s+(?:it\s+)?to|reduce\s+(?:it\s+)?to|bring\s+it\s+(?:down\s+)?to|target(?:\s+of)?|under)\s+[$£€]\s?([\d,]+)", both)
    if not now or not target:
        return None
    sym = re.search(r"[$£€]", both)[0]
    x, y = int(now[1].replace(',', '')), int(target[1].replace(',', ''))
    per = (now[2] or 'month').casefold()
    if y >= x:
        return None
    what = re.search(r"(?i)\b(grocer(?:y|ies)|food|takeaways?|energy|bills?|eating out|shopping|petrol|fuel|subscriptions?)\b", both)
    thing = (what[1].casefold() if what else 'spending').replace('groceries', 'grocery')
    weekly = y / 4.33 if per == 'month' else y
    people = re.search(r"(?i)\b(\d+|two|three|four|five|six)\s+of\s+us\b|\bfamily\s+of\s+(\d+|two|three|four|five|six)\b", both)
    n = _n(people[1] or people[2]) if people else None
    lines = [f"**Plan to bring {thing} from {sym}{x:,} to {sym}{y:,} a {per}**", '',
             f"- The cut: {sym}{x - y:,} a {per} ({round(100 * (x - y) / x)}% less).",
             f"- Weekly budget: about {sym}{weekly:,.0f}" + (f", which is about {sym}{weekly / n:,.0f} a person" if n else '') + '.']
    if thing in ('grocery', 'food'):
        steps = ['Week 1: keep every receipt and note the three biggest costs; do not change anything yet',
                 f'Week 2: plan the week\'s meals, shop once from a list, and stop at {sym}{weekly:,.0f}',
                 'Week 3: switch staples to own-brand, cook one batch meal to cover two nights, and use what is already in the cupboard',
                 f'Week 4: compare the week with {sym}{weekly:,.0f}; keep what worked and cut the next biggest cost']
    else:
        steps = ['Week 1: list every payment for this cost and note the three biggest',
                 f'Week 2: set a weekly limit of {sym}{weekly:,.0f} and track against it',
                 'Week 3: cancel, switch or renegotiate the biggest item',
                 f'Week 4: compare with {sym}{weekly:,.0f} a week and adjust']
    lines += ['', '**Four weeks**', ''] + [f"- {x_}" for x_ in steps]
    return '\n'.join(lines)


def road_trip(goal, situation='', limit=None):
    """A road trip that starts and ends at home ("from Denver"): a loop over the days given, each day's driving kept to the
    user's limit, the things they want to see placed on the middle days."""
    both = goal + '. ' + situation
    if not re.search(r"(?i)\broad\s*trip|\bdrive\b|\bdriving\s+(?:trip|holiday)", both):
        return None
    home = re.search(r"\bfrom\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", both)
    if not home:
        return None
    m = re.search(rf"(?i)\b({NUM})[- ]days?\b", goal)
    n = min(_n(m[1]) or 3, 7) if m else 2 if re.search(r"(?i)\bweekend\b", goal) else 7 if re.search(r"(?i)\ba\s+week\b", goal) else 3
    wants = re.search(r"(?i)\b(?:see|visit|do|include)\s+([a-z][a-z ,]+?)(?=[.;!?]|$)", situation or goal)
    sights = [w.strip() for w in re.split(r"\s*,\s*|\s+and\s+", wants[1])] if wants else []
    cap = re.search(r"(?i)\b(?:at most|no more than|max(?:imum)?(?: of)?|up to|under)\s+(\d+|one|two|three|four|five|six)\s+hours?", both)
    hours = f"{cap[1]} hours" if cap else '3 to 4 hours'
    lines = [f"**{n}-day road trip from {home[1]} (a loop)**", '']
    for d in range(1, n + 1):
        sight = sights[(d - 1) % len(sights)] if sights else 'the main scenic stop on the route'
        if d == 1:
            lines.append(f"- **Day 1**: leave {home[1]} after breakfast; drive no more than {hours} to the first base, with a stop for {sight} on the way")
        elif d == n:
            lines.append(f"- **Day {d}**: a morning at {sight}, then drive back to {home[1]} (keep it within {hours})")
        else:
            lines.append(f"- **Day {d}**: a short drive (well under {hours}) and a full day for {sight}; same base or the next one")
    lines += ['', f"Pick the first base by drive time from {home[1]}: anywhere within {hours} on the map is in range. "
              "Book the nights before you go, and check road and weather conditions the evening before each drive."]
    return '\n'.join(lines)


def _hour(text):
    m = re.match(r"(?i)(\d{1,2})(?::(\d\d))?\s*(am|pm)?", text.strip())
    h = int(m[1]) % 12 + (12 if (m[3] or '').lower() == 'pm' else 0)
    if not m[3] and h < 7:
        h += 12                                   # "work 9 to 5": 5 is the afternoon
    return h + (int(m[2]) / 60 if m[2] else 0)


def _at(h):
    hh, mm = int(h), int(round((h - int(h)) * 60))
    return f"{(hh - 1) % 12 + 1}:{mm:02d}{'am' if hh < 12 else 'pm'}"


# what each kind of animal needs from a daily routine (a dictionary of needs, not a script per case)
ANIMAL = {
    'dog': dict(toilet='straight outside for a toilet break', play='a walk or play', settle='settle in a safe space with water and a chew',
                visit='a dog walker, neighbour or friend', alone=4, train=True, senior=8),
    'cat': dict(toilet='check and clean the litter tray', play='10 minutes of play with a wand or ball toy', settle='fresh water, a quiet spot and a toy left out',
                visit=None, alone=10, train=False, senior=11),
    'rabbit': dict(toilet='clean the litter corner and refresh the hay', play='time out of the hutch to run and explore', settle='fresh hay and water in a safe enclosure',
                   visit=None, alone=10, train=False, senior=6),
}
ANIMAL.update(puppy=dict(ANIMAL['dog'], alone=2), kitten=dict(ANIMAL['cat'], alone=4))


def care_routine(goal, situation=''):
    """A daily routine for an animal to look after, laid around the carers' working hours from what that kind of animal
    needs: before they leave, the middle of the day, when they get back and at bedtime; young and old animals get the
    extra care their age calls for."""
    both = goal + '. ' + situation
    who = re.search(r"(?i)\b(puppy|dog|kitten|cat|rabbit)\b", both)
    if not who or not re.search(r"(?i)\b(?:routine|schedule|day plan|daily plan)\b", goal):
        return None
    name = who[1].casefold()
    need = ANIMAL[name]
    work = re.search(r"(?i)\bwork(?:s|ing)?\s+(?:from\s+)?(\d{1,2}(?::\d\d)?\s*(?:am|pm)?)\s*(?:to|-|until|till)\s*(\d{1,2}(?::\d\d)?\s*(?:am|pm)?)", both)
    lunch = re.search(r"(?i)\b(?:home|back|pop (?:home|back)|come home)\s+(?:at|for|over)\s+lunch|\blunch(?:time)?\s+at\s+home\b", both)
    age = re.search(r"(?i)\b(\d+)[- ](weeks?|months?|years?)[- ]old\b", both)
    young = bool(age and ((age[2].startswith('week') and int(age[1]) < 20) or (age[2].startswith('month') and int(age[1]) < 5))) or name in ('puppy', 'kitten')
    old = bool(age and age[2].startswith('year') and int(age[1]) >= need['senior'])
    lines = [f"**Daily routine for your {name}**" + (f" ({age[0]})" if age else ''), '']
    meal = 'a small breakfast' if young or old else 'breakfast'
    if work:
        a, b = _hour(work[1]), _hour(work[2])
        lines += [f"- **{_at(a - 1.5)}**: {need['toilet']}, then {meal} and {need['play']}",
                  f"- **{_at(a - 0.5)}**: {need['settle']} before you leave"]
        away = b - a
        if lunch:
            lines.append(f"- **{_at(12.5)}** (home at lunch): {need['toilet']}, a small meal and a short play")
        elif away > need['alone'] or young:
            lines.append(f"- **Midday**: you're out for {away:.0f} hours, longer than a {name} should be alone, so arrange a visit"
                         + (f" ({need['visit']})" if need['visit'] else ' (a neighbour or a pet sitter)'))
        lines += [f"- **{_at(b + 0.5)}**: home again; {need['toilet']}, dinner, then {need['play']}"
                  + (" and 5 minutes of training" if need['train'] else ''),
                  f"- **{_at(b + 3)}**: calm time together",
                  f"- **{_at(b + 5)}**: a last check of water and " + ('a last toilet break, then bed' if name in ('dog', 'puppy') else 'food, then bed')]
        if lunch:
            gaps = [(a - 0.5, 12.5), (12.5, b + 0.5)]
            lines += ['', f"The longest stretch alone is about {max(e - s_ for s_, e in gaps):.1f} hours."]
    else:
        lines += [f"- **Morning**: {need['toilet']}, {meal}, {need['play']}", "- **Midday**: fresh water, a rest",
                  f"- **Afternoon**: {need['play']}, then quiet time", "- **Evening**: dinner, calm time and bed"]
    if young:
        lines.append(f"\nWhile it's young, keep spells alone short and build them up slowly; ask your vet how long yours can be left and how many meals a day it needs.")
    if old:
        lines.append(f"\nAt {age[1]} your {name} is older: smaller meals more often, a warm bed that is easy to get into, and a vet check "
                     "every six months. Watch for drinking more, eating less or weight loss, and see the vet if you notice them.")
    return '\n'.join(lines)
