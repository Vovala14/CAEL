"""Everyday situations and the questions people ask about them (0.4.6 round 8, 2026-12-01).

The statement reader (chat_reader.py) reads news into an event frame. Many everyday turns still ended in "Got it: ..."
or an honest refusal, because they are not news but a *situation* the person is in, followed by a short question that
only makes sense against it:

    "I haven't seen my brother in five years." ... "Should I reach out?"
    "My friend never replies to my messages." ... "Should I give up on her?"
    "I burned my hand on the oven." ... "What should I put on it?"

This module recognises a small number of broad situation classes (injury, plant trouble, money worry, hurt by someone,
estrangement, someone struggling, a milestone birthday, growing an audience) and three general kinds of question:

    decision    "Should I <verb> ...?"  answered by the verb's family (reach out, say something, give up, confront, ...)
                and the situation, with a concrete low-risk first step
    validation  "Am I overreacting?" / "Is it normal to feel ...?"
    help        "What can I do?" / "Any suggestions?" / "What should I put on it?"

Like the reader it runs after the main pipeline and only replaces a weak reply, or a soft one when it has a specific
answer. Silent on crisis, heavy news, limits and requests not to be advised.
"""
import re

from .chat_dialogue import CRISIS, HEAVY, LIMITS, out
from .chat_reader import NO_ASK, PERSON, SOFT, WEAK, WORDNUM

ROUTE = 'chat/life-situation'
SOFT_TOO = re.compile(r'plus-view|plus-talk|chat/thinking\b|core-reflect|dialogue-slot')


def _users(messages):
    return [m.get('content', '') for m in messages if m.get('role') == 'user']


def _pron(person):
    p = (person or '').lower()
    if re.search(r"son|dad|father|husband|boyfriend|brother|grandpa|grandfather|uncle|boy\b", p):
        return 'he', 'him', 'his'
    if re.search(r"daughter|mom|mum|mother|wife|girlfriend|sister|grandma|grandmother|aunt|girl\b", p):
        return 'she', 'her', 'her'
    return 'they', 'them', 'their'


def _subject_pron(text, person):
    """Pronouns for the person: what the user called them later ("give up on her") wins over the noun."""
    if re.search(r"(?i)\b(?:she|her)\b", text):
        return 'she', 'her', 'her'
    if re.search(r"(?i)\b(?:he|him|his)\b", text):
        return 'he', 'him', 'his'
    return _pron(person)


# ------------------------------------------------------------------------------------------------- situation classes
WHO = rf"(?:my|our) (?:best |old |close |new |)(?P<who>{PERSON})"
SITUATIONS = [
    ('injury', r"(?i)\b(?:i|i've|i have|he|she|my (?:son|daughter|kid|child|toddler|baby)) (?:just |accidentally |)(?:burn(?:ed|t)|scald(?:ed)?|cut|sliced|nicked|twisted|sprained|rolled|banged|bumped|hit|trapped|got stung|was stung|been stung|stung)\b(?: (?:my|his|her|their) (?P<part>[a-z]+))?"),
    ('plant', r"(?i)\b(?:my|our|the) (?:plant'?s |tree'?s |)(?P<plant>[a-z ]{0,20}?(?:plants?|tomato(?:es)?|basil|herbs?|cucumbers?|peppers?|chillies|roses?|lawn|grass|seedlings?|monstera|fern|orchid|succulents?|cactus|tree|hedge|leaves))(?: plants?)? (?:has|have|is|are|keeps?|got|'s|'re) (?:got |getting |turning |going |)(?P<sym>yellow|brown|black|white|spotty|spots|wilting|wilted|droopy|drooping|dying|dead|limp|curling|curled|holes|mouldy|moldy|crispy|dropping|leggy|aphids|bugs|greenfly|mildew)"),
    ('money', r"(?i)\b(?:i|we) (?:spent|have spent|'ve spent) (?:way |far |)too much\b|\b(?:can'?t|cannot|won'?t be able to) (?:afford|pay|make) (?:the |my |our )?(?:rent|bills?|mortgage|loan|card)\b|\bworried about (?:rent|money|bills|the bills|paying|my debt|debt|my finances)\b|\b(?:i'm|i am|we're|we are) (?:in debt|overdrawn|broke|skint)\b"),
    ('forgot_me', rf"(?i){WHO} (?:completely |totally |)forgot (?:about )?(?:our|my) (?P<what>anniversary|birthday|date|plans|dinner|day|wedding|party|graduation|leaving do|baby shower|engagement party)"),
    ('ignored', rf"(?i){WHO} (?:never|rarely|doesn'?t|won'?t|stopped|has stopped) (?:replies|reply|replying|answers|answer|answering|texts?|texting|calls?|calling|gets? back to me|responds?|responding|messages)\b"),
    ('ignored', rf"(?i){WHO} (?:keeps |always |)(?:ignores?|ignoring|ghosted|is ghosting|cancels?|cancelled|canceled|cancelling) (?:me|my|on me|plans)"),
    ('estranged', rf"(?i)\b(?:i|we) (?:haven'?t|have not|hasn'?t) (?:seen|spoken to|talked to|heard from|been in touch with) (?:my|our) (?:\w+ )?(?P<who>{PERSON})\b(?: (?:in|for) (?P<n>\d+|{'|'.join(WORDNUM)}|a few|several|many) (?P<unit>years?|months?))?|\b(?:i|we) (?:fell out|had a falling out|stopped talking|don'?t talk(?: anymore)?|cut (?:him|her|them) off)\b"),
    ('struggling', rf"(?i){WHO} (?:cries|is crying|keeps crying|has been crying|seems (?:really |very |)(?:down|sad|depressed|stressed|low|off|unhappy)|is (?:always |really |very |)(?:stressed|sad|down|struggling|lonely|depressed)|has been (?:really |very |)(?:down|sad|quiet|withdrawn|struggling))\b"),
    ('birthday', r"(?i)\b(?:i'm|i am|i'll be|i will be) turning (?P<n>\d{2}|thirty|forty|fifty|sixty|seventy|eighty)\b|\bmy (?P<n2>\d{2})(?:th|st|nd|rd) (?:birthday )?is (?:next|this|coming)"),
    ('audience', r"(?i)\b(?:get|gain|grow|find|attract|build|reach)\s+(?:more\s+|new\s+|my first\s+|an?\s+|my\s+|our\s+)?(?:[a-z]+\s+)?(?:listeners|viewers|readers|subscribers|followers|audience)\b"),
    ('study', r"(?i)^\s*(?:he|she|they)(?:'s|'re| is| are) going to (?:study|do|read) (?P<subj>[a-z ]{3,30}?)(?: at [a-z ]+)?\s*[.!]*\s*$"),
]
SITUATIONS = [(n, re.compile(p)) for n, p in SITUATIONS]


def situation(text):
    for name, rx in SITUATIONS:
        m = rx.search(text)
        if m:
            return dict(kind=name, m=m.groupdict(), raw=text)
    return None


def context_situation(messages, lookback=4):
    """The newest situation in the user's earlier turns, plus all their earlier text (for details like durations)."""
    users = _users(messages)[:-1][-lookback:]
    for u in reversed(users):
        s = situation(u)
        if s and s['kind'] not in ('audience', 'study'):
            s['all'] = ' '.join(users)
            return s
    return None


# ------------------------------------------------------------------------------------------------- knowledge
FIRST_AID = {
    'burn': ("Ouch! Do this straight away: **cool it under cool (not ice-cold) running water for a full 20 minutes**, even if it already feels better. "
             "Take off any rings or watches near the burn before it swells.\n\n"
             "Don't use ice, butter, toothpaste or creams on it. Afterwards, cover it loosely with cling film or a clean non-fluffy dressing, "
             "and take paracetamol or ibuprofen if it hurts.\n\n"
             "Get it seen today if it's bigger than your palm, it's on your face, hands, feet, joints or genitals, the skin looks white, leathery or charred, "
             "or it blisters badly."),
    'cut': ("Press on it firmly with a clean cloth or tissue for 10 minutes without peeking, and raise it above your heart if you can. "
            "Once it stops bleeding, rinse it under clean water, pat it dry and cover it with a plaster or dressing.\n\n"
            "Get help if it won't stop bleeding after 10 to 15 minutes of pressure, it's deep or gaping, there's something stuck in it, "
            "or it was dirty and your tetanus jab isn't up to date."),
    'sprain': ("For a twist or sprain, the first two days: **rest** it, put **ice** wrapped in a towel on it for about 20 minutes every few hours, "
               "use a **compression** bandage if you have one, and keep it **raised**. Paracetamol helps with pain.\n\n"
               "Get it checked if you can't put any weight on it, it looks misshapen, it's numb, or it isn't improving after a few days."),
    'sting': ("Scrape the sting out sideways with a fingernail or card if it's still in (don't squeeze it), wash the area, and hold something cold on it. "
              "An antihistamine helps with itching and swelling.\n\n"
              "**Call emergency services straight away** if there's swelling of the face, lips or throat, trouble breathing, dizziness or a fast heartbeat."),
    'bump': ("Hold something cold, wrapped in a cloth, on the bump for 10 minutes and take it easy for the rest of the day.\n\n"
             "For a head bump, get urgent help if there's vomiting, drowsiness, confusion, a headache that keeps getting worse, "
             "blood or clear fluid from the nose or ears, or the person was knocked out."),
}
FIRST_AID_PUT = {
    'burn': ("For a minor burn: after the 20 minutes of cool running water, nothing fancy. A plain moisturiser or aloe vera gel can soothe it once it has cooled, "
             "and cling film or a non-fluffy dressing keeps it clean. **Don't** put on butter, oil, toothpaste or ice, and don't pop any blisters. "
             "Paracetamol or ibuprofen helps with the sting."),
    'cut': "Once it's clean and has stopped bleeding, a plaster or a non-stick dressing is all it needs. Antiseptic is optional; clean water does most of the work.",
    'sprain': "An ice pack wrapped in a towel for 20 minutes at a time, and a compression bandage if you have one. Ibuprofen gel can help after the first day.",
    'sting': "Something cold, then an antihistamine tablet or a hydrocortisone cream for the itching and swelling.",
    'bump': "Just something cold wrapped in a cloth, for about 10 minutes at a time.",
}


def _injury_kind(text):
    t = text.lower()
    if re.search(r"burn|scald", t):
        return 'burn'
    if re.search(r"\bcut\b|slic|nick", t):
        return 'cut'
    if re.search(r"twist|sprain|rolled", t):
        return 'sprain'
    if re.search(r"sting|stung", t):
        return 'sting'
    return 'bump'


PLANT = {
    'yellow': ("Yellow leaves are usually one of these:\n\n"
               "1. **Watering**: too much (soggy soil, yellow and limp) or too little (dry, yellow and crispy). Check the soil a finger deep before watering.\n"
               "2. **Hungry plant**: older, lower leaves going yellow first often means it needs feeding. For tomatoes, a tomato feed once a week once flowers appear.\n"
               "3. **Natural ageing**: a few bottom leaves yellowing on a big plant is normal; just pick them off.\n"
               "4. **Disease**: yellow with brown spots or rings that spread upwards can be blight or leaf spot. Remove affected leaves and water the soil, not the leaves."),
    'brown': ("Brown tips or edges usually mean dry air, underwatering, or too much fertiliser; brown soft patches more often mean overwatering or a fungal problem. "
              "Check the soil moisture first, and trim off the damaged parts."),
    'wilting': ("Wilting usually means the roots can't supply enough water: either the soil is dry (water deeply), or it's waterlogged and the roots are rotting "
                "(let it dry out and check the pot drains). On a hot day some wilting in the afternoon that recovers by evening is normal."),
    'pests': ("For aphids and small bugs: squash or rinse them off with a strong spray of water, repeat every few days, and encourage ladybirds. "
              "A weak solution of washing-up liquid in water works too. Check the undersides of leaves."),
    'white': ("A white powdery coating is usually powdery mildew. Remove the worst leaves, improve air flow around the plant, water the soil rather than the leaves, "
              "and avoid watering in the evening."),
}
POTS = ("Pots change things a lot: they dry out much faster than the ground and run out of nutrients sooner. In warm weather check them every day, "
        "water until it runs out of the bottom, make sure there are drainage holes, and feed regularly. Tomatoes in pots really do need weekly feed once they flower, "
        "and a bigger pot (at least 20 litres for a tomato) makes watering much easier.")


def _plant_kind(text):
    t = text.lower()
    if re.search(r"yellow", t):
        return 'yellow'
    if re.search(r"brown|black|crisp", t):
        return 'brown'
    if re.search(r"wilt|droop|limp|dying|dead", t):
        return 'wilting'
    if re.search(r"aphid|bug|greenfly|holes", t):
        return 'pests'
    if re.search(r"white|mildew|mould|mold", t):
        return 'white'
    return 'yellow'


MONEY_HELP = ("Here's a calm way to get on top of it:\n\n"
              "1. **Rent first.** List what's due before your next payday: rent, energy, council tax and any loan payments come before everything else.\n"
              "2. **See the gap.** Compare that with what's in your account now. Knowing the real number is less scary than guessing.\n"
              "3. **Cut back hard until payday**: pause takeaways, subscriptions and non-essential shopping, and plan simple meals from what's in the cupboard.\n"
              "4. **If you'll be short, tell your landlord early**, before the rent is late. Most would rather agree a few days' delay than chase arrears.\n"
              "5. **Avoid payday loans** and high-interest credit to plug the gap.\n"
              "6. **Free help exists**: a free debt or money advice service can help you make a plan, and it's confidential.\n\n"
              "Then next month, a simple budget set on payday stops it happening again.")
AUDIENCE = ("How people usually grow a podcast or channel from zero:\n\n"
            "1. **Be specific**: a clear niche (like local history of one town) is easier to find and recommend than a general show.\n"
            "2. **Publish on a regular schedule**, and make the first minute of each episode good. People decide fast.\n"
            "3. **Go where your listeners already are**: local Facebook groups, history societies, museums, libraries and local news love local stories.\n"
            "4. **Guests bring their own audience**: invite local historians or long-time residents, and ask them to share the episode.\n"
            "5. **Short clips** on social media with a striking fact or old photo drive people to the full episode.\n"
            "6. **Ask listeners to share and review**: word of mouth is still the biggest source of new listeners.\n\n"
            "Growth is slow at first for almost everyone; consistency over months matters more than any single trick.")


def _years(text):
    m = re.search(rf"(?i)\b(?:in|for) (?P<n>\d+|{'|'.join(WORDNUM)}|a few|several|many) (?P<unit>years?|months?)\b", text)
    if not m:
        return ''
    return f"{m['n']} {m['unit']}"


def _cause(text):
    m = re.search(r"(?i)\bfell out (?:over|about|because of) (?P<c>[a-z ]{2,30}?)\s*[.!]*\s*$", text, re.M)
    if m:
        return m['c']
    m = re.search(r"(?i)\bfell out (?:over|about|because of) (?P<c>[a-z ]{2,30}?)[.!,]", text)
    return m['c'] if m else ''


def _person(s):
    who = (s.get('m') or {}).get('who') or ''
    if not who:
        m = re.search(rf"(?i)\b(?:my|our) (?:\w+ )?(?P<who>{PERSON})\b", s.get('all', s['raw']))
        who = m['who'] if m else ''
    return who.lower()


# ------------------------------------------------------------------------------------------------- reacting to a statement
def react(s):
    k, m = s['kind'], s['m']
    if k == 'injury':
        return FIRST_AID[_injury_kind(s['raw'])]
    if k == 'plant':
        what = (m.get('plant') or 'plant').strip()
        return f"{PLANT[_plant_kind(s['raw'])]}\n\nAre your {what} in pots or in the ground, and how often do you water them?"
    if k == 'money':
        return ("That happens to almost everyone at some point, and noticing it now is the important part. "
                "Was it one or two big things, or lots of small ones adding up?")
    if k == 'forgot_me':
        what = m.get('what') or 'day'
        he = _pron(m.get('who'))[0]
        lead = (f"Ouch, that stings. An {what} is about feeling remembered, so it's natural to be hurt." if what[:1] in 'aeiou'
                else f"Ouch, that stings. It's natural to be hurt when your {what} gets forgotten.")
        return f"{lead} {'Have they' if he == 'they' else 'Has ' + he} realised yet, or haven't you said anything?"
    if k == 'ignored':
        who = m.get('who') or 'friend'
        return (f"That's hurtful, and it's hard not to take it personally. Has something changed between you, or is your {who} like that with everyone? "
                f"Sometimes people go quiet because of something going on in their own life.")
    if k == 'estranged':
        who = m.get('who')
        if who:
            n = f"{m['n']} {m['unit']}" if m.get('n') else 'a long time'
            return (f"{n[0].upper() + n[1:]} is a long time. How do you feel about it: do you miss your {who.lower()}, "
                    f"or has the distance been a relief? Do you know what caused it?")
        cause = _cause(s['raw'])
        return ((f"Falling out over {cause} is really common, and it can stay painful for years, because both sides usually feel they were wronged. " if cause else
                 "Falling-outs like that are really common, and they can stay painful for a long time. ") + "Do you miss them?")
    if k == 'struggling':
        who = m.get('who') or 'friend'
        return (f"That sounds hard to see, and it's kind of you to notice. Do you know your {who} well, "
                f"and do you have any idea what's behind it?")
    if k == 'birthday':
        n = m.get('n') or m.get('n2') or ''
        return f"Happy almost-birthday! {n.capitalize() if not n.isdigit() else n} is a big one. Are you doing anything to celebrate, and how are you feeling about it?"
    if k == 'audience':
        return AUDIENCE
    if k == 'study':
        subj = m['subj'].strip()
        first = s['raw'].strip().split()[0].lower().split("'")[0]
        pron = first if first in ('he', 'she') else 'they'
        verb = 'feel' if pron == 'they' else 'feel'
        return (f"{subj[0].upper() + subj[1:]}, wow! That's a demanding course, and getting a place is an achievement in itself. You must be really proud. "
                f"How does {pron} {verb} about starting?" if pron != 'they' else
                f"{subj[0].upper() + subj[1:]}, wow! That's a demanding course, and getting a place is an achievement in itself. You must be really proud. "
                f"How do they feel about starting?")
    return None


# ------------------------------------------------------------------------------------------------- details about a situation
def detail(s, text):
    k, t = s['kind'], text.strip()
    if QUESTION.search(t):
        return None
    if k == 'injury' and _injury_kind(s['raw']) == 'burn' and re.search(r"(?i)\b(?:red|sting|stinging|sore|hurts|painful|throbbing|hot)\b", t):
        if re.search(r"(?i)blister|white|black|charred|leathery|numb", t):
            return ("Blisters or white, leathery or numb skin mean a deeper burn. Keep cooling it, don't pop any blisters, cover it loosely, "
                    "and get it looked at today: a pharmacist, urgent care or minor injuries unit can check it.")
        return ("Red and stinging, without blisters, sounds like a minor (first-degree) burn, which usually heals by itself in about a week. "
                "If you haven't yet, keep it under cool running water until you've done the full 20 minutes; it really does reduce the damage. "
                "Then keep it clean and covered loosely, and take a painkiller if it throbs. If blisters appear or it gets worse rather than better, get it checked.")
    if k == 'plant' and re.search(r"(?i)peace lil", t) and _plant_kind(s['raw']) == 'wilting':
        return ("Peace lilies are famous for this: they droop dramatically when they're thirsty, then perk up within a few hours of a good drink. "
                "Water it thoroughly until it runs out of the bottom, let it drain, and it should stand back up. If the soil is already wet and it's still drooping, "
                "the opposite is likely: overwatering or a pot without drainage, so let it dry out. Keep it out of direct sun.")
    if k == 'plant' and re.search(r"(?i)\bpots?\b|containers?|grow ?bags?|planters?|balcony|patio|window ?sill", t):
        return POTS
    if k == 'plant' and re.search(r"(?i)\bwater(?:ing)?\b|every (?:day|morning|evening|other day|week)|twice|once", t):
        if re.search(r"(?i)every day|daily|twice|every morning|every evening", t):
            return ("Daily watering can be right in hot weather for plants in pots, but if the soil stays wet, ease off: soggy roots also turn leaves yellow. "
                    "Push a finger into the soil and water only when the top couple of centimetres are dry.")
        return ("Once a week is often too little in warm weather, especially in pots. Check the soil every day or two, and water deeply when the top few centimetres are dry.")
    if k == 'money' and re.search(r"(?i)\b(?:lots of small|small things|takeaways?|eating out|coffee|online shopping|subscriptions|little things)\b", t):
        return ("That's the most common way it happens: small things don't feel like spending until they add up. "
                "A simple fix is a weekly spending allowance moved to a separate account or card; when it's gone, it's gone. Is anything due soon that you're worried about?")
    if k == 'money' and re.search(r"(?i)\brent\b|\bbills?\b|\bmortgage\b", t):
        return ("That's understandable: rent is the one that really matters. The good news is there's usually more room than it feels like. "
                "How far short do you think you'll be, roughly?")
    if k == 'birthday' and re.search(r"(?i)\bhaven'?t (?:achieved|done|accomplished)|not where i|behind|wasted|nothing to show|failure", t):
        n = s['m'].get('n') or s['m'].get('n2') or ''
        return ("Lots of people feel exactly that before a milestone birthday. Round numbers make us compare ourselves with a timeline that doesn't really exist. "
                "It helps to write down what you've actually done in the last ten years: jobs, people you've helped, things you've learned, hard times you got through. "
                "It's usually much more than it feels like. And " + (n if n else 'this age') + " is young: plenty of people change career, start families or find their thing later. "
                "What would you like the next few years to look like?")
    if k == 'estranged' and re.search(r"(?i)\bfell out\b|\bargument\b|\bover (?:money|an inheritance|a loan|the will|a girl|a guy|politics)\b", t):
        cause = _cause(t)
        return ((f"Money is one of the most common reasons families fall out, and one of the most fixable, because the hurt is often bigger than the amount. " if cause == 'money' else
                 f"Falling out over {cause or 'something like that'} is really common, and it often hurts long after the cause itself matters. ") +
                "Do you miss them?")
    if k in ('ignored', 'forgot_me') and re.search(r"(?i)\b(?:months|weeks|years|ages|a long time|always|every time|again)\b", t):
        return ("That's a long time to keep reaching out without much back, and it's understandable that it's wearing you down. "
                "How do you feel about the friendship now: do you want to try once more, or are you ready to step back?")
    return None


# ------------------------------------------------------------------------------------------------- questions about a situation
DECIDE = re.compile(r"(?i)^\s*(?:so\s+|and\s+|but\s+)?(?:should|do you think i should|would you|is it (?:a good idea|worth it|ok|okay) to)\s+(?:i\s+)?(?P<v>.{2,60}?)\s*\?+\s*$")
VALIDATE = re.compile(r"(?i)^\s*(?:am i (?:over ?reacting|being (?:silly|dramatic|unreasonable|too sensitive|petty|stupid|selfish))|is (?:it|that) (?:wrong|silly|weird|normal|ok|okay|unreasonable) (?:to|that i|for me to) (?:feel|be|mind|care)|"
                      r"(?:is it|is that) (?:normal|silly|weird) to feel (?:this|that) way|is it (?:silly|petty|stupid) that i(?:'m| am) (?:upset|hurt|annoyed))\b.*\??\s*$")
HELP = re.compile(r"(?i)^\s*(?:so\s+|ok\s+|okay\s+|and\s+|hmm,?\s+)?(?:what (?:can|should|could) (?:i|we) (?:do|try|put on it|use|put on)|any (?:suggestions|ideas|tips|advice)|"
                  r"what do (?:i|we) do(?: now)?|how (?:do|can) (?:i|we) (?:fix|help|treat|sort|stop|save) (?:it|this|that|them)|what should i put on it|"
                  r"what do you (?:suggest|recommend)|where do (?:i|we) (?:start|begin)|help)\b.{0,30}\??\s*$")
QUESTION = re.compile(r"\?\s*$")

REACH = re.compile(r"(?i)^(?:reach out|contact|message|text|call|write to|get in touch|apologi[sz]e|say sorry|make (?:the )?first move|try (?:again|to fix it)|invite)")
SAY = re.compile(r"(?i)^(?:say something|talk to|speak to|tell|bring it up|mention|ask (?:her|him|them) if|check (?:on|in)|confront|have a word)")
GIVEUP = re.compile(r"(?i)^(?:give up|let (?:it|her|him|them) go|stop (?:trying|texting|messaging|calling|reaching out)|cut (?:her|him|them) off|end (?:it|the friendship)|move on|walk away|unfollow|block)")
SEE = re.compile(r"(?i)^(?:see a doctor|go to (?:a&e|the doctor|hospital|urgent care|the er)|get it (?:checked|looked at)|worry)")


def decision(s, verb, text):
    k = s['kind']
    who = _person(s)
    he, him, his = _subject_pron(text, who)
    whoname = f"your {who}" if who else him
    if k == 'injury' and SEE.match(verb):
        return ("For a small burn or cut that's red and sore but improving, home care is usually enough. Do get it checked if it's bigger than your palm, "
                "on your face, hands, joints or genitals, blistering badly, showing signs of infection (spreading redness, pus, fever), or not better in a week.")
    if REACH.match(verb):
        span = _years(s.get('all', ''))
        cause = _cause(s.get('all', ''))
        return ((f"If you miss {him}, I think it's worth it, as long as you go in with low expectations. " +
                 (f"{span[0].upper() + span[1:]} " if span else "Time ") + (f"and a fall-out over {cause} " if cause else "") + "don't have to be permanent. "
                 f"Keep the first message short and warm, with no going over old arguments: something like 'I've been thinking about you and I miss you. "
                 f"Would you be up for a coffee sometime?'" + (f" Leave the {cause} out of the first message." if cause else "") +
                 f" If {he} doesn't reply, you've still done your part and left the door open, and that's worth something too."))
    if SAY.match(verb):
        if k == 'struggling':
            return (f"If you get on reasonably well, a quiet, private check-in is kind and usually welcome: 'I've noticed you've seemed to be having a hard time. "
                    f"Are you OK? No pressure to talk.' Do it one to one, not in front of others, and don't push for details or try to fix it; just listen. "
                    f"If {he} opens up, you can mention support like a manager, HR or an employee assistance line. If you're not close, quietly telling a manager you're worried is fine too.")
        return (f"Usually yes: things said calmly early are much easier than things said after months of resentment. Pick a private, calm moment, "
                f"talk about how it affected you rather than what {he} always does, and then listen to {his} side.")
    if GIVEUP.match(verb):
        return (f"You don't have to decide all at once. Try one clear, no-blame message first: 'I miss you and I've noticed we haven't really been in touch. "
                f"Is everything OK?' If you still hear nothing, it's OK to stop chasing and put your energy into people who show up for you. "
                f"That isn't really giving up on {him}: it's letting {him} come back when {he}'s ready. People sometimes go quiet because of something in their own life, "
                f"so try not to read it as a verdict on you.")
    return None


def validate(s):
    k = s['kind']
    if k in ('forgot_me', 'ignored', 'estranged'):
        return ("No, I don't think you are. Being hurt makes sense: it's really about feeling that you matter to someone. "
                "What usually helps is saying how it felt, calmly and without attacking: 'I was really hurt that it was forgotten; it matters to me.' "
                "How the other person responds will tell you much more than the forgetting itself.")
    if k in ('money', 'birthday', 'struggling'):
        return "No, it's a completely understandable thing to feel, and lots of people in your position would feel the same. Feelings aren't right or wrong; it's what you do next that counts."
    return None


def help_for(s, text):
    k = s['kind']
    if k == 'injury':
        kind = _injury_kind(s['raw'])
        return FIRST_AID_PUT[kind] if re.search(r"(?i)\bput on|use\b", text) else FIRST_AID[kind]
    if k == 'plant':
        return PLANT[_plant_kind(s['raw'])] + ("\n\n" + POTS if re.search(r"(?i)\bpots?\b|patio|balcony", s.get('all', '')) else '')
    if k == 'money':
        return MONEY_HELP
    if k == 'struggling':
        return decision(s, 'say something', text)
    if k in ('ignored', 'forgot_me'):
        return ("A few things that help:\n\n1. **Say it once, clearly and kindly**: how it made you feel, not a list of what they did wrong.\n"
                "2. **Listen to their side**: there may be something going on you don't know about.\n"
                "3. **Ask for one specific thing**, like a reply within a day or two, or remembering dates that matter to you.\n"
                "4. **Then watch what they do**, not what they say. If nothing changes, it's fair to invest your energy elsewhere.")
    if k == 'estranged':
        return decision(s, 'reach out', text)
    return None


# ------------------------------------------------------------------------------------------------- entry point
def reply(messages, route=''):
    if not messages or messages[-1].get('role') != 'user':
        return None
    text = messages[-1].get('content', '').strip()
    if not text or len(text) > 200 or CRISIS.search(text) or LIMITS.search(text) or text.startswith('```'):
        return None
    users = _users(messages)[-4:]
    if any(LIMITS.search(u) or CRISIS.search(u) or NO_ASK.search(u) for u in users) or HEAVY.search(' '.join(users)):
        return None
    weak = bool(WEAK.search(route or ''))
    soft = bool(SOFT.search(route or '') or SOFT_TOO.search(route or ''))
    if situation(text) and situation(text)['kind'] == 'audience' and QUESTION.search(text) and not re.match(r'chat/(?:dialogue-advice|task-)', route or ''):
        return out(AUDIENCE, ROUTE, 'situation=audience')     # "listeners" is an audience, whatever matched the word first
    if not (weak or soft):
        return None
    now = situation(text)
    if now and not QUESTION.search(text):
        if now['kind'] == 'study' and not context_situation(messages) and not weak:
            return None
        r = react(now)
        return out(r, ROUTE, f"situation={now['kind']}") if r else None
    if now and now['kind'] == 'audience':
        return out(AUDIENCE, ROUTE, 'situation=audience')
    s = context_situation(messages)
    if not s:
        return None
    m = DECIDE.match(text)
    if m:
        r = decision(s, m['v'].strip(), text)
        return out(r, ROUTE, f"situation={s['kind']} decision") if r else None
    if VALIDATE.match(text):
        r = validate(s)
        return out(r, ROUTE, f"situation={s['kind']} validate") if r else None
    if HELP.match(text):
        r = help_for(s, text)
        return out(r, ROUTE, f"situation={s['kind']} help") if r else None
    r = detail(s, text)
    if r and (weak or soft):
        return out(r, ROUTE, f"situation={s['kind']} detail")
    return None
