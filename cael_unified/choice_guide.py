"""Weighing two options for a purpose: "Which is better for studying, a laptop or a tablet?", "Should I choose a gas
or an induction hob for cooking?", "A cat or a dog for a small flat: what do you think?".

The request is read into the two options and the purpose. The purpose says what matters (a family of four: how much
it holds; a small flat: space and noise; travelling: weight and fees; a bad back: how gentle it is; heating a house:
running and fitting costs ...). The answer sets the two options side by side on those points, adds the points that
decide most choices (total cost, how it fits the routine, trying first) and ends with one question about what matters
most. It asserts nothing about the products themselves that it can't know. Authored rules; no model.
"""
import re

OPT = r"(?:an? |the |some )?[\w'-]+(?: [\w'-]+){0,2}?"
FORMS = [
    re.compile(r"(?i)^\s*which (?:is|would be|'s) (?:better|best|the better (?:choice|option))(?: for (?P<c>[^,?]{2,50}))?,?\s*(?P<a>" + OPT + r") or (?P<b>" + OPT + r")(?: for (?P<c2>[^?]{2,50}))?\s*\?*\s*$"),
    re.compile(r"(?i)^\s*(?:should|shall|would) (?:i|we) (?:choose|pick|get|buy|go for|use|take|opt for|try|do|have)\s+(?P<a>" + OPT + r") or (?P<b>" + OPT + r")(?: for (?P<c>[^?]{2,50}))?\s*\?*\s*$"),
    re.compile(r"(?i)^\s*(?P<a>" + OPT + r") or (?P<b>" + OPT + r") for (?P<c>[^:?]{2,50})\s*(?::|,|-|\?)\s*(?:what do you (?:think|reckon|suggest|recommend)|which(?: one)?(?: is better)?|thoughts|any thoughts)?\s*\?*\s*$"),
    re.compile(r"(?i)^\s*(?:is|are) (?P<a>" + OPT + r") or (?P<b>" + OPT + r") better for (?P<c>[^?]{2,50})\s*\?*\s*$"),
]
NOT_CHOICE = re.compile(r"(?i)\b(?:true|false|yes|no|right|wrong|heads|tails|odd|even|left|right|this|that|more|less|now|later|either|neither)\b$")

PURPOSE = [
    (r"\bfamily|\bkids|\bchildren|\b(?:two|three|four|five|six) (?:people|of us)|\bguests?\b|\bbatch", 'How much each holds or makes at once, and whether you would need to cook or use it twice to feed everyone'),
    (r"\bsmall (?:flat|home|house|kitchen|space|room)|\bflat\b|\bapartment|\bstudio", 'Space, noise and mess in a small home, and whether your lease or building allows it'),
    (r"\bholiday|\btravel\w*|\babroad|\btrip\b|\bplane|\bflight", 'Weight and bulk to carry, what happens if it is lost or damaged, and any fees or charging you need on the way'),
    (r"\bbeginner|\blearn\w*|\bfirst\b|\bnew to", 'How easy it is to start with, and how much help, guides and community support each has for a beginner'),
    (r"\bstud\w*|\bwork\b|\bschool|\buni\b|\bcollege|\bessays?|\bnotes", 'Whether it runs the software or does the tasks you need, and how comfortable it is for long sessions of typing or reading'),
    (r"\bback\b|\bjoints?|\bknees?|\binjur\w*|\bpain", 'How gentle each is on the sore area; ask a GP or physio which suits your back or joints before starting'),
    (r"\blos(?:e|ing) weight|\bfitness|\bget fit|\bstamina|\bhealth\b", 'Which one you would actually keep doing several times a week; that matters more than which burns a little more per session'),
    (r"\bheat\w*|\bwarm\w*|\bwinter|\bcold\b", 'Running cost through a whole winter, how fast it warms up, and the cost of fitting or replacing it, including any grants'),
    (r"\bsav(?:e|ing) (?:water|energy|money)|\bbills?\b|\bcheap\w*|\bbudget|\bcost", 'Total cost over a year: the price now plus what each costs to run, refill or maintain'),
    (r"\bcommut\w*|\bkm\b|\bmiles?\b|\bjourney|\bdrive|\bget to work", 'Door-to-door time, cost per trip (fuel, fares, parking), and what you can do on the way'),
    (r"\bmortgage|\bloan|\brate\b|\binterest", 'Certainty against flexibility: a fixed payment you can plan around, or one that can move with interest rates, plus any exit fees'),
    (r"\bslump|\benergy\b|\bfocus|\bconcentrat\w*|\bafternoon|\bmorning", 'How much of a lift each gives, how long it lasts, and whether it affects your sleep later'),
    (r"\bcook\w*|\bkitchen|\bmeals?\b|\bbak\w*", 'How fast and evenly each cooks the things you make most, how easy it is to clean, and the cost to run'),
    (r"\bpets?\b|\bcat\b|\bdog\b", 'Time each day (walks, play, grooming), time left alone, and the yearly cost of food, insurance and care'),
    (r"\bread\w*|\bbooks?", 'How it feels to read for long spells, what it costs per book, and whether you need charging or light'),
]


def read(text):
    q = ' '.join((text or '').replace('’', "'").split())
    for rx in FORMS:
        m = rx.match(q)
        if m:
            gd = m.groupdict()
            a, b = m['a'].strip(), m['b'].strip()
            c = (gd.get('c') or gd.get('c2') or '').strip()
            if NOT_CHOICE.search(a) or NOT_CHOICE.search(b) or len(a.split()) > 4 or len(b.split()) > 4:
                return None
            if re.match(r"(?i)(?:i|we|you|it)\b", a):
                return None
            return a, b, c
    return None


def _bare(opt):
    return re.sub(r"(?i)^(?:an?|the|some)\s+", '', opt)


def answer(text):
    got = read(text)
    if not got:
        return None
    a, b, c = got
    # "a fixed or a variable mortgage rate": a describing word on its own takes the thing from the purpose
    if c and len(a.split()) <= 2 and len(b.split()) <= 2 and re.fullmatch(r"(?i)(?:an? )?(?:fixed|variable|electric|manual|automatic|new|used|"
                                                                         r"big|small|cheap|expensive|short|long)", b):
        thing = re.sub(r"(?i)^(?:a|an|the)\s+", '', c)
        a, b, c = f"{a} {thing}", f"{b} {thing}", ''
    A, B = _bare(a), _bare(b)
    points = [p for rx, p in PURPOSE if c and re.search(rx, c, re.I)][:2]
    points += [p for rx, p in PURPOSE if re.search(rx, f"{A} {B}", re.I) and p not in points][:3 - len(points)]
    money = re.search(r"(?i)mortgage|loan|rate|renting|buying|invest|pension|savings|bank|card|cash", f"{A} {B} {c}")
    if not money:
        points.append('Total cost: what each costs now and over a year or two')
    points.append('Which one fits your day-to-day life better; the option you will be happy living with is the better choice')
    lead = f"{A[:1].upper() + A[1:]} or {B}{' for ' + c if c else ''}: it comes down to a few things, so weigh both on each:"
    body = '\n'.join(f'- {p}.' for p in points[:4])
    tried = '' if money else "If you can, try each first (a taster session, borrowing one, or seeing it in a shop) before you commit. "
    tip = (f"\n\n{tried}Which matters most to you here: cost, convenience or {('fit for ' + c) if c else 'how long it lasts'}? "
           "Tell me and I'll say which way that points.")
    return f"{lead}\n\n{body}{tip}"


def reply(text):
    got = answer(text)
    if not got:
        return None
    return dict(route='chat/choice-guide', response=got, sources=[],
                details='Choice guide: the two options weighed on what the stated purpose makes important, with one '
                        'question about what matters most (choice_guide.py, authored rules; no model).')
