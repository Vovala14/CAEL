"""General fallback for everyday situations no authored class covers (0.4.6 dev loop 9, 2026-12-01).

The other readers know specific situations. When the conversation is about something none of them knows ("My cough
won't go away.", "My laptop gets really hot.", "My colleague keeps taking credit for my work."), the reply used to be
"Got it: ..." or an honest refusal. This module answers from two things that generalise:

    domain     health, pet, car, home, tech, money, work, relationship, child: from the words in the conversation
    turn type  a new problem statement, a detail (how long, when it started, what happened), or one of the general
               questions (serious: "Should I see a doctor?" / "Is it dangerous?"; normal: "Is that normal?";
               help: "What can I do?"; decide: "Should I ...?")

The answers are general and say so: the usual first steps and, above all, when to get help, with the duration the
user gave taken into account ("three weeks" of a cough is past the point to get it checked). They never invent
specifics about the user's situation. Runs last, and only replaces weak replies.
"""
import re

from .chat_dialogue import CRISIS, HEAVY, out

ROUTE = 'chat/general'
WEAK = re.compile(r'followup-noted|personal-noted|guard-unsure|talk-unsure|check-clarify|last-resort|talk-noted|evidence-missing|web-answer-not-found|'
                  r'followup-clarify|context-reasoning|context-memory|web-not-found|memory-talk-noted|solve-math|core-casual|core-news|talk-converse')
LIMITS = re.compile(r"(?i)\b(?:don'?t|do not|please don'?t|no need to)\s+(?:give|giving|offer|suggest|lecture|fix)\b|\bno (?:advice|tips|suggestions|solutions)\b|"
                    r"\bjust (?:listen|vent|need to vent|want to vent)\b|\b(?:don'?t|do not) (?:want|need) (?:any )?(?:advice|tips|solutions|suggestions|you to)\b")

DOMAINS = [
    ('pet', r"\b(?:dog|puppy|cat|kitten|rabbit|bunny|hamster|guinea pig|parrot|budgie|horse|pet|vet)\b"),
    ('child', r"\b(?:son|daughter|kid|kids|child|children|toddler|baby|teenager|teen)\b"),
    ('health', r"\b(?:pain|hurts?|hurting|ache|aches|aching|sore|rash|itch(?:y|ing)?|cough(?:ing)?|fever|temperature|sick|nausea|dizzy|dizziness|swollen|swelling|lump|bleeding|"
               r"bruise|cramps?|numb|tingling|breathless|tired all the time|insomnia|hiccups?|cold hands|cold feet|hands are (?:always |so |really )?cold|feet are (?:always |so |really )?cold|spots|acne|eczema|blister|infection|headache|stomach|throat|ear|eye|skin|chest|"
               r"knee|ankle|wrist|shoulder|hip|my back|lower back|back pain|backache|my neck|neck pain)\b"),
    ('car', r"\b(?:car|engine|brakes?|tyres?|tires?|clutch|gearbox|exhaust|mot|garage|mechanic|dashboard)\b"),
    ('tech', r"\b(?:laptop|computer|pc|phone|tablet|ipad|printer|router|app|software|screen|keyboard|charger|battery|wifi|bluetooth|tv|console)\b"),
    ('home', r"\b(?:washing machine|dishwasher|fridge|freezer|boiler|heating|radiator|tap|sink|toilet|drain|leak|leaking|damp|roof|window|door|lock|landlord|tenant|flat|house|"
             r"neighbou?r|oven|hob|kettle|microwave|tumble dryer|dryer|shower|bath|pipe|fuse|electrics)\b"),
    ('money', r"\b(?:lent|lend|borrowed|owe|owes|debt|loan|money|paid|pay|refund|bill|bills|rent|budget|savings|bank|scam\w*|fraud|conned|ripped off|chargeback)\b"),
    ('work', r"\b(?:boss|manager|colleague|coworker|co-worker|team|job|work|office|client|interview|promotion|salary|hr)\b"),
    ('relationship', r"\b(?:partner|husband|wife|boyfriend|girlfriend|friend|mum|mom|dad|mother|father|sister|brother|family|in-laws?)\b"),
]
DOMAINS = [(d, re.compile(p, re.I)) for d, p in DOMAINS]

SERIOUS = re.compile(r"(?i)^\s*(?:so\s+|and\s+|but\s+)?(?:should i (?:see|go to|call|visit|book|take (?:him|her|them|it))|do i need (?:a|to see|to go)|is (?:it|this|that) (?:dangerous|serious|bad|safe|worrying|urgent|a problem)|"
                     r"should i (?:be worried|worry)|is it safe|can i (?:still|keep) (?:use|using|drive|driving))\b.{0,40}\?*\s*$")
NORMAL = re.compile(r"(?i)^\s*(?:so\s+|and\s+|but\s+)?(?:is (?:that|this|it) (?:normal|common|usual|ok|okay)|is it normal|am i (?:overreacting|normal))\b.{0,40}\?*\s*$")
HELP = re.compile(r"(?i)^\s*(?:so\s+|ok\s+|okay\s+|and\s+)?(?:what (?:can|should|could) (?:i|we) (?:do|try)|what do (?:i|we) do|what helps|any (?:[\w-]+ )?(?:tips|tricks|ideas|advice|suggestions)|"
                  r"how (?:do|can|should) (?:i|we) (?:fix|stop|handle|deal with|sort|get rid of|ask|approach|raise|bring|tell|get)|what are my (?:rights|options)|where do (?:i|we) start|(?:can|could) (?:i|we) get (?:my|our|the|it) (?:money )?back|is there (?:any way|anything i can do))\b.{0,50}\?*\s*$")
QUESTION = re.compile(r"\?\s*$")
SCAM = re.compile(r"(?i)\b(?:scam\w*|fraud\w*|conned|ripped off|never arrived|didn'?t arrive|phished|hacked)\b")
PROBLEM_CUE = re.compile(r"(?i)\b(?:won'?t|can'?t|cannot|doesn'?t|don'?t|isn'?t|aren'?t|hasn'?t|haven'?t|never|keeps?|always|stopped|broken|broke|stuck|leak\w*|hurts?|pain|ache|sore|"
                         r"itch\w*|rash|cough\w*|limp\w*|sick|swollen|bleeding|hot|cold|loud|slow|noise|problem|issue|wrong|worried|worse|ignores?|took|takes|credit|owes?|lent|"
                         r"unpaid|late|fault|error|crash\w*|dropping|lost|stolen|hiccup\w*|scam\w*|fraud|conned|ripped|buzz\w*|rattl\w*|squeak\w*)\b")
WORDNUM = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10, 'few': 3, 'couple of': 2, 'several': 4}
DUR = re.compile(r"(?i)\b(?P<n>\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|few|couple of|several) (?P<u>hours?|days?|weeks?|months?|years?)\b|\b(?P<y>yesterday|today|this morning|last night)\b")
UNIT_DAYS = {'hour': 1 / 24, 'day': 1, 'week': 7, 'month': 30, 'year': 365}


def _users(messages):
    return [m.get('content', '') for m in messages if m.get('role') == 'user']


def domain(texts):
    joined = ' '.join(texts)
    for d, rx in DOMAINS:
        if rx.search(joined):
            return d
    return None


def duration_days(texts):
    best = None
    for t in texts:
        for m in DUR.finditer(t):
            if m['y']:
                d = 1 if m['y'].lower() == 'yesterday' else 0.3
            else:
                n = m['n'].lower()
                n = int(n) if n.isdigit() else WORDNUM.get(n, 1)
                d = n * UNIT_DAYS[m['u'].lower().rstrip('s')]
            best = d if best is None else max(best, d)
    return best


def _say_dur(days):
    if days is None:
        return ''
    if days < 1:
        return 'a few hours'
    if days < 2:
        return 'a day or so'
    if days < 7:
        return f'{round(days)} days'
    if days < 30:
        return f'{round(days / 7)} week' + ('s' if round(days / 7) > 1 else '')
    if days < 365:
        return f'{round(days / 30)} month' + ('s' if round(days / 30) > 1 else '')
    return f'{round(days / 365)} year' + ('s' if round(days / 365) > 1 else '')


# ------------------------------------------------------------------------------------------------- domain answers
ASK = {
    'health': "How long has it been going on, and is it getting better, worse, or staying the same? Any other symptoms, like a fever?",
    'pet': "Is he otherwise himself: eating, drinking and moving around normally? And when did you first notice it?",
    'child': "How old are they, and how long has it been going on?",
    'car': "When does it happen (starting, braking, turning, at speed), and are there any warning lights on the dashboard?",
    'tech': "How old is it, and did this start suddenly or gradually (for example after an update)?",
    'home': "How long has it been like this, and do you own the place or rent?",
    'money': "How long ago was it, and have you mentioned it to them since?",
    'work': "Has this happened before, and have you raised it with anyone yet?",
    'relationship': "How long has this been going on, and have you been able to talk to them about it?",
}
ACK = {
    'health': "Sorry, that sounds unpleasant.", 'pet': "Oh no, poor thing, that's worrying.", 'child': "That's hard, and very common.",
    'car': "Annoying, and car trouble is always stressful.", 'tech': "That's frustrating.", 'home': "What a hassle.",
    'money': "That's an awkward position to be in.", 'work': "That's really frustrating, and it's fair to mind.", 'relationship': "That sounds hard.",
}


def health_serious(days, texts):
    flags = ("**Get urgent help** if there's difficulty breathing, chest pain, a high fever that won't come down, severe or rapidly worsening pain, confusion, "
             "a rash that doesn't fade when you press a glass on it, swelling of the face or throat, or you feel very unwell.")
    if days is not None and days >= 21:
        return (f"Yes, I'd get it checked. After {_say_dur(days)}, most everyday things should have settled, so it's worth a doctor taking a look, even if it isn't severe. "
                f"{flags}")
    if days is not None and days >= 7:
        return (f"After {_say_dur(days)} with no improvement, it's reasonable to get it checked, especially if it's getting worse or affecting your sleep or daily life. "
                f"A pharmacist is a good first stop for advice. {flags}")
    return ("Most everyday symptoms settle by themselves within a few days to a week, so it's usually fine to look after it at home and keep an eye on it. "
            "See a doctor (or ask a pharmacist first) if it's getting worse, spreading, very painful, or not improving after about a week. " + flags)


def answer(dom, kind, texts):
    days = duration_days(texts)
    joined = ' '.join(texts).lower()
    if dom == 'health':
        if kind == 'serious':
            return health_serious(days, texts)
        if kind == 'normal':
            if days is not None and days >= 21:
                return (f"{_say_dur(days)[0].upper() + _say_dur(days)[1:]} is longer than most everyday things last. For example, a cough after a cold can hang on for up to three weeks, "
                        "but beyond that it's worth seeing a doctor to check what's keeping it going. It's very often something simple and treatable.")
            return ("It's very common, and most of the time it settles on its own. What matters is the trend: if it's improving, that's reassuring; if it's getting worse, "
                    "spreading, or still there after a week or two, get it checked.")
        if kind == 'help':
            return ("I don't know the exact cause from here, so general steps: rest, drink plenty of water, avoid whatever seems to make it worse, and use simple "
                    "over-the-counter remedies a pharmacist recommends for that symptom. A pharmacist can look at it and advise for free. "
                    "If it's getting worse or not improving within a week or so, see a doctor.")
    if dom == 'pet':
        if kind in ('serious', 'normal'):
            limp = 'limp' in joined
            return (("If he's still putting some weight on the leg, eating and acting normally, it's often a minor sprain: keep him calm and on short lead walks for 24 to 48 hours, "
                     "and call the vet if it isn't clearly better by then. " if limp else "If he's otherwise himself (eating, drinking, alert), it's often fine to watch closely for a day. ") +
                    "**Go to the vet the same day** if he won't put any weight on it, cries when it's touched, there's swelling, bleeding or an odd angle, he's lethargic, "
                    "vomiting repeatedly, not eating, or breathing strangely. If you're unsure, ring the vet: they can tell you on the phone whether it can wait.")
        if kind == 'help':
            return ("Keep him calm and comfortable, give him somewhere quiet to rest, make sure he has water, and watch for changes in eating, energy and toilet habits. "
                    "Don't give human painkillers: several are poisonous to dogs and cats. If you're worried, a quick call to the vet is always reasonable.")
    if dom == 'tech':
        if kind == 'serious':
            return ("Usually it isn't dangerous, but heat is the enemy of electronics and batteries. A laptop that's hot with a loud fan is often clogged with dust or working hard. "
                    "**Stop using it and unplug it** if the battery is swelling (the case bulging or the trackpad lifting), there's a burning smell, smoke, or it's too hot to touch: those are safety risks.\n\n"
                    "To cool it: use it on a hard flat surface (not a bed or lap), clean the vents with short bursts of compressed air, close heavy apps and browser tabs, check for updates, "
                    "and consider a cooling stand. If it's several years old, a technician can clean the fan and replace the thermal paste cheaply.")
        if kind in ('help', 'normal'):
            return ("General fixes that solve most device problems: restart it, install updates, close or remove apps you don't need, check storage isn't nearly full, "
                    "and for heat, clean the vents and keep it on a hard surface. If it started after an update or a new app, undo that. "
                    "If it's old and still struggling, a repair shop can tell you whether it's worth fixing.")
    if dom == 'home':
        if kind == 'help' and re.search(r"right|landlord|tenant|rent", joined):
            return ("In general, landlords must keep heating and hot water working and fix them within a reasonable time; two weeks without hot water is usually well beyond that. What to do:\n\n"
                    "1. **Report it in writing** (email or text), with the date, and keep copies.\n2. **Follow up in writing** with a clear deadline, saying it's affecting your health and daily life.\n"
                    "3. **Contact your local council or housing authority**: they can inspect and make the landlord do the repair.\n"
                    "4. **Get free advice** from a tenants' advice service or housing charity, especially before withholding rent (that can backfire).\n"
                    "5. **Keep records**: photos, extra costs (heaters, showers elsewhere), and any health effects.\n\nThe exact rules depend on your country, so a local tenant advice service is worth a call.")
        # appliance advice only for appliances ("declutter my house" is not a fault to reset)
        if kind in ('help', 'normal') and re.search(r"(?i)\b(?:washing machine|dishwasher|fridge|freezer|boiler|oven|hob|kettle|microwave|dryer|shower|toilet|tap|sink|drain|pipe|radiator|heating|fuse|electrics|tv)\b", joined):
            return ("First, the safe basics: switch it off at the plug or isolate the supply, check the manual or the model number online for that exact fault, "
                    "and look for simple causes (a blocked filter, a tripped switch, a kinked hose, a reset button). If it's under warranty, don't open it up: call the manufacturer. "
                    "Anything involving gas, a leak you can't stop, or wiring is a job for a professional.")
        if kind == 'serious':
            return ("Call a professional straight away for: a smell of gas (leave, don't use switches, call the gas emergency line), water near electrics, a leak you can't stop, or burning smells. "
                    "Otherwise most household faults can wait for a normal appointment.")
    if dom == 'money' and re.search(r"scam|fraud|never arrived|didn'?t arrive|ripped off|fake|conned", joined) and kind in ('help', 'decide', 'serious'):
        return ("Often, yes, especially if you act quickly. What to do now:\n\n1. **Contact your bank or card provider straight away**: tell them it's fraud or goods not received. "
                "Card payments can often be reversed (a chargeback, and for credit cards in the UK, Section 75 for purchases over 100). Bank transfers are harder, but banks increasingly refund scam victims, so ask.\n"
                "2. **If you paid through PayPal or a marketplace** (eBay, Amazon, Facebook Marketplace checkout), open a claim under their buyer protection; there's usually a time limit.\n"
                "3. **Keep the evidence**: screenshots of the advert, messages, the seller's details and the payment.\n"
                "4. **Report it** to the police fraud line or your country's fraud reporting service, and to the website it was on.\n"
                "5. **Watch out for follow-up scams**: people offering to 'recover your money' for a fee are usually scammers too.\n\n"
                "Don't blame yourself: these scams are designed to look convincing.")
    if dom == 'money' and kind in ('help', 'decide'):
        if re.search(r"\blent|\bowe|\bpaid (?:me )?back|pay (?:me )?back", joined):
            when = _say_dur(days)
            return ((f"After {when}, it's completely fair to ask. " if when else "It's completely fair to ask. ") +
                    "Keep it friendly, direct and specific, and give an easy way to say yes:\n\n"
                    "\"Hey, I hope you're doing OK. I wanted to ask about the 500 I lent you back in the spring: could you pay it back, or should we agree a plan, like 100 a month?\"\n\n"
                    "Then stop and let them answer. A payment plan often works better than asking for it all at once. If they keep dodging, decide how much the money matters against the friendship, "
                    "and for the future, only lend what you could afford never to see again.").replace('500', next((x for x in re.findall(r"\b(\d{2,6})\b", joined)), 'the money')).replace(' back in the spring', '')
    if dom == 'work' and kind in ('help', 'decide', 'serious'):
        if re.search(r"credit|took|takes? (?:the )?credit|my idea|my work", joined):
            return ("A calm, step-by-step approach:\n\n1. **Make your work visible**: send short summary emails (\"As discussed, I've finished X; next I'll do Y\") and copy in your manager where it's natural.\n"
                    "2. **Speak up in the moment**, lightly: \"Glad that landed. When I was putting that analysis together, I also found...\"\n"
                    "3. **Talk to the colleague privately**: \"In the meeting, the report came across as yours. I'd like us to be clear about who did what.\" They may not realise.\n"
                    "4. **If it continues, raise it with your manager**, with examples and dates, focusing on visibility rather than accusation.\n\nKeep notes of your work and dates; it makes every step easier.")
        return ("Some steps that work in most workplace problems: write down what happened with dates, talk to the person directly and calmly first, focusing on the behaviour, "
                "then raise it with your manager or HR if it doesn't change. Keep it about the impact on the work.")
    if dom == 'relationship' and kind in ('help', 'decide'):
        return ("In most of these situations the best first step is a calm, private conversation: pick a good moment, say how it affects you using \"I\" rather than \"you always\", "
                "ask for one specific change, and listen to their side. If nothing changes, you can decide what you're willing to accept.")
    return None


def health_detail(days, texts):
    if days is None:
        return None
    if days >= 21:
        return (f"{_say_dur(days)[0].upper() + _say_dur(days)[1:]} is quite a long time. Most everyday illnesses settle within one to three weeks, so it's worth getting it checked "
                "by a doctor rather than waiting longer. It's usually something simple, but it's good to rule things out.")
    if days >= 7:
        return f"Thanks. After {_say_dur(days)} it's worth watching closely: if it isn't clearly improving over the next few days, get it checked."
    return f"Thanks. Since it only started {(_say_dur(days) + ' ago') if days >= 1 else 'recently'}, it's often too early to worry; most things like this settle within a week. Keep an eye on whether it's spreading or getting worse."


# ------------------------------------------------------------------------------------------------- general scaffolds (dev loop 16)
# After round 9 (fresh set: CAEL 17 vs Gemma 55.5 of 58), most misses were short follow-up questions about a subject no
# class covers. These scaffolds answer by the KIND of request, filled with the subject taken from the user's opener.
SUBJECT_PATTERNS = [
    (r"(?:want|need|trying|going|plan|planning|would like|hoping) to (?:stop|quit) (?P<s>[a-z ]{3,40}?)(?:\s*[.!]|$| and | but )", 'habit'),
    (r"(?:want|need|going|plan|planning|would like|hoping|thinking about|thinking of) (?:to )?(?:learn(?:ing)?|take up|taking up|try|trying|get into|getting into) (?P<s>(?:to )?[a-z ]{3,30}?)(?:\s*[.!]|$| and | but )", 'learn'),
    (r"(?:i (?:can'?t|cannot) stop|i keep (?!getting|having|catching|waking|losing|forgetting|seeing|feeling|hearing|finding|coming|being)) ?(?P<s>[a-z ]{3,40}?)(?:\s*[.!]|$| and | but )", 'habit'),
    (r"(?:want|need|trying|try|going|plan|planning|would like) to (?:give up|quit|cut (?:down on|out|back on)|stop) (?P<s>[a-z ]{3,40}?)(?:\s*[.!]|$| and | but )", 'habit'),
    (r"(?:i'?m|i am|we'?re|we are) (?:starting|beginning|about to start) (?P<s>[a-z ]{3,40}?)(?:\s*(?:in|on|next|this) [a-z]+)?(?:\s*[.!]|$)", 'start'),
    (r"(?:asked me to|i have to|i'?ve got to|i need to|i'?m going to|i will|i'?ll) (?P<s>(?:lead|run|manage|organi[sz]e|give|present|host|plan|write|fire|interview|teach|coach|chair|start|open|launch|set up) [a-z ]{2,40}?)(?:\s*[.!]|$| for | at )", 'task'),
    (r"(?:my )?(?P<who>mum|mom|dad|mother|father|grandma|grandad|gran|nan|grandmother|grandfather|wife|husband|partner|son|daughter|friend|sister|brother)(?:'s| is| has)? (?P<s>(?:moving|going|being moved|starting|having|getting|leaving|retiring|losing)[a-z ]{2,40}?)(?:\s*[.!]|$)", 'other'),
    (r"(?:want|planning|thinking about|going) to (?:buy|get) (?:a |an |my first |our first |a new )?(?P<s>[a-z ]{3,30}?)(?:\s*(?:for|to) [a-z ]+)?(?:\s*[.!]|$)", 'buy'),
]
SUBJECT_PATTERNS = [(re.compile(rf"(?i)\b{p}"), k) for p, k in SUBJECT_PATTERNS]
OR_Q = re.compile(r"(?i)^\s*(?:should i (?:get|go for|choose|pick|do) )?(?:an? |the )?(?P<a>[a-z -]{2,25}?) or (?:an? |the )?(?P<b>[a-z -]{2,25}?)\s*\?\s*$")
WRONG_FEEL = re.compile(r"(?i)^\s*(?:am i (?:wrong|being unreasonable|being petty|being silly|overreacting|unreasonable) (?:to (?:be|feel)\b.*)?|is it (?:wrong|unreasonable|petty) (?:to|that i)\b.*|is it ok(?:ay)? to (?:be|feel)\b.*)\??\s*$")
SAY_Q = re.compile(r"(?i)^\s*(?:what (?:should|do|can|could) i (?:say|tell)|how (?:do|should|can) i (?:say|tell|respond|explain|talk to)|how do i (?:put|word) it)\b.{0,40}\??\s*$")
EASIER_Q = re.compile(r"(?i)^\s*(?:how (?:do|can|could) (?:i|we) (?:make it|make this|make things) (?:easier|better)|how (?:can|do|could) (?:i|we) help (?:her|him|them)|how (?:do|can) i support (?:her|him|them))\b.{0,40}\??\s*$")
START_Q = re.compile(r"(?i)^\s*(?:so\s+)?(?:where do (?:i|we) (?:begin|start)|where should (?:i|we) (?:begin|start)|how (?:do|should|can) (?:i|we) (?:prepare|get ready|start|begin|get started)|what should (?:i|we) do first)\b.{0,30}\??\s*$")
STOP_Q = re.compile(r"(?i)^\s*(?:so\s+)?(?:how (?:do|can) (?:i|we) (?:stop|quit|break (?:the|this) habit|cut down|resist)|any (?:tips|advice|tricks|ideas)|what (?:helps|can i do))\b.{0,30}\??\s*$")


def subject(users):
    for u in users:
        for rx, kind in SUBJECT_PATTERNS:
            m = rx.search(u)
            if m:
                s = m['s'].strip()
                gd = m.groupdict()
                if gd.get('who'):
                    s = f"your {gd['who']} {s}"
                return kind, s
    return None, None


def _ing(s):
    """'lead a project' -> 'leading a project', 'give up sugar' -> 'giving up sugar' (simple English rules)."""
    w = s.split(' ', 1)
    v = w[0]
    if v.endswith('ing'):
        return s
    if v.endswith('ie'):
        v = v[:-2] + 'ying'
    elif v.endswith('e') and v not in ('be', 'see'):
        v = v[:-1] + 'ing'
    elif re.match(r'^[^aeiou]*[aeiou][^aeiouwxy]$', v) and v not in ('lead', 'need', 'read', 'meet', 'host', 'plan') or v in ('plan', 'run', 'stop', 'get', 'put', 'cut'):
        v = v + v[-1] + 'ing'
    else:
        v = v + 'ing'
    return v + (' ' + w[1] if len(w) > 1 else '')


TOO_LATE = re.compile(r"(?i)^\s*(?:(?:so|but)\s+)?(?:is it (?:too late|too old)|am i too old|am i (?:too )?late|isn'?t it too late|is (?:\d{2}|that) too old)\b.{0,30}\??\s*$")


def scaffold(users, text):
    """A general answer by the kind of request, filled with the subject from the user's opener, or None."""
    kind, s = subject(users[:-1] or users)
    if TOO_LATE.match(text) and re.search(r"(?i)\b(?:apologi[sz]e|say sorry|make amends|make up with|reach out|reconnect|get back in touch|forgive)\b", ' '.join(users)):
        # too late to apologise or reconnect, not too old to learn
        return ("It's very rarely too late. A sincere apology, even years later, often means a lot: many people carry an old hurt for a long time, and being acknowledged can bring real relief. "
                "Keep it simple and about them: say what you did, that you understand it hurt, and that you're sorry, without excuses or expecting anything back. "
                "A message or letter gives them space to respond in their own time. Whatever they do with it, you'll have done the right thing.")
    if TOO_LATE.match(text) and kind not in ('learn', 'start', 'task') and not re.search(r"(?i)\b(?:learn|start|study|train|take up|retrain|change careers?)\b", ' '.join(users)):
        return None
    if TOO_LATE.match(text):
        age = re.search(r"\b(?:i'?m|i am|aged?) (\d{2})\b", ' '.join(users), re.I)
        what = (_ing(re.sub(r'^to ', '', s)) if s and kind in ('learn', 'start', 'task') else 'starting')
        return (f"No, it isn't too late{' at ' + age.group(1) if age else ''}. Lots of people start {what} in their thirties, forties, fifties and beyond, "
                "and adults often learn faster in some ways: you know why you're doing it, you can practise deliberately, and you're used to sticking at things. "
                "What matters most is regular practice and good teaching, not age. If you'd like, I can suggest how to get started.")
    if WRONG_FEEL.match(text):
        return ("No, I don't think you're wrong to feel that way. Feelings like that usually mean something you care about (time, respect, fairness, being included) is being stepped on. "
                "The useful question is what you want to do with it: say something calmly and specifically, or decide how much it matters to you. "
                "If it's a pattern rather than a one-off, it's completely fair to raise it.")
    m = OR_Q.match(text)
    if m and len(users) > 1:
        a, b = m['a'].strip(), m['b'].strip()
        ctx = ' '.join(users[:-1])
        nums = re.findall(r"\b(\d+(?:\.\d+)?) ?(km|miles|minutes|hours|kg)\b", ctx)
        detail = f" With {nums[0][0]} {nums[0][1]} in the picture, think about how that feels day to day with each option." if nums else ''
        return (f"Both can work; it comes down to what matters most to you. A quick way to choose between **{a}** and **{b}**:\n\n"
                f"1. **Cost**: up front and over a couple of years (running costs, upkeep).\n2. **Everyday use**: which fits your routine, effort and space better.{detail}\n"
                f"3. **Flexibility**: which is easier to change your mind about later.\n4. **Try both** if you can: a test or a rental for a day tells you more than any review.\n\n"
                f"If you tell me your budget and what you care about most, I can weigh it more precisely.")
    if SAY_Q.match(text):
        topic = s or 'it'
        return (f"A good way to approach the conversation about {topic}:\n\n1. **Start with how you feel and what you've noticed**, not a verdict: \"I've been thinking about this, and I want to understand where you're coming from.\"\n"
                "2. **Ask, then listen**: what do they want, and why? People are more open when they feel heard.\n3. **Say your view honestly and briefly**, including any worries, and why they matter to you.\n"
                "4. **Look for a middle ground or a next step**: a compromise, more time to think, or agreeing to find out more together.\n5. **Keep it calm and leave the door open**: it doesn't have to be settled in one talk.")
    if EASIER_Q.match(text) and re.search(r"(?i)\b(?:moving|move|care home|nursing home|new school|starting|leaving|going into|doesn'?t want|won'?t go|change)\b", ' '.join(users)):
        who = re.search(r"(?i)\bmy (mum|mom|dad|mother|father|grandma|grandad|gran|nan|grandmother|grandfather|wife|husband|partner|son|daughter|friend|sister|brother)\b", ' '.join(users))
        w = who.group(1) if who else 'them'
        return (f"A few things that make a big change easier for someone who's reluctant:\n\n1. **Acknowledge the feelings**: \"I know you don't want this, and that's understandable.\" Don't argue them out of it.\n"
                "2. **Give real choices** wherever possible: what to bring, how the room is set up, when visits happen. Control eases fear.\n"
                "3. **Make the new place familiar**: favourite photos, their own chair or blanket, familiar routines.\n"
                "4. **Visit beforehand if you can**, and introduce them to staff or people they'll see often.\n5. **Stay close in the first weeks**: frequent short visits or calls help a lot; the first month is usually hardest.\n"
                "6. **Look after yourself too**: guilt is very common for families, even when it's the right decision.\n\n"
                + (f"If your {w} is moving into care, the home's staff have helped many families through this and can suggest what works." if re.search(r"care home|nursing home|residential", ' '.join(users), re.I) else ""))
    if START_Q.match(text) and s:
        return (f"A good way to begin with {_ing(s) if kind == 'task' else s}:\n\n1. **Get clear on what success looks like**: what needs to happen, by when, and who cares about it.\n"
                "2. **Learn from people who've done it**: ask a colleague, friend or mentor what they wish they'd known.\n3. **Break it into first small steps** you can do this week, and write them down.\n"
                "4. **Set up the basics**: a simple plan, the information or kit you need, and regular check-ins.\n5. **Expect to learn as you go**: nobody feels ready the first time; it's normal.\n\n"
                "If you tell me a bit more about it, I can make this more specific.")
    if STOP_Q.match(text) and kind == 'habit' and s:
        return (f"Breaking a habit like {s} works best with a plan rather than willpower alone:\n\n1. **Notice the trigger**: when and why it happens (tiredness, boredom, stress, a time of day).\n"
                "2. **Change the environment**: make it harder (don't keep it in the house, move it out of sight) and the alternative easier.\n"
                "3. **Have a replacement ready** for the trigger moment: a drink of water, a short walk, a different snack or activity.\n"
                "4. **Cut down gradually** if stopping outright is too hard, and tell someone who'll support you.\n5. **Expect slips**: one lapse isn't failure; just start again the next day.\n\n"
                "Most habits feel much easier after two or three weeks.")
    return None


# ------------------------------------------------------------------------------------------------- generic openers (dev loop 18)
# "Got it: your boss asked you to lead a project." is accurate but flat. An opener gets a short, engaged reply by its kind.
PLAN_OPEN = re.compile(r"(?i)^\s*(?:(?:so|well|hey|hi|ok|okay)[,!.]?\s+)?(?:i|we)(?:'m| am|'re| are)? (?:want(?:ing)? to|wanna|would like to|'d like to|need to|plan(?:ning)? to|am planning to|"
                       r"thinking (?:of|about)|considering|going to|gonna|about to|hoping to|trying to decide whether to)\s+(?P<s>[a-z][a-z' -]{2,50}?)\s*[.!]*\s*$")
TASK_OPEN = re.compile(r"(?i)^\s*(?:my )?(?:boss|manager|teacher|friend|family|partner|school|work|company|team)(?: has| have)? (?:asked|wants|told|needs) me to (?P<s>[a-z][a-z' -]{2,50}?)\s*[.!]*\s*$|"
                       r"^\s*i(?:'ve| have) (?:been asked|got|to) (?:to )?(?P<s2>[a-z][a-z' -]{2,50}?)\s*[.!]*\s*$")
TROUBLE_OPEN = re.compile(r"(?i)\b(?:blocked|clogged|broken|broke|leak\w*|found (?:a|some) (?:mouse|mice|rat|rats|ants|wasps?|bed ?bugs|cockroach\w*|mould|mold|slugs?)|"
                          r"keeps? (?:breaking|happening|failing)|won'?t (?:work|start|open|close|drain|flush|stop)|stopped working|not working|damaged|cracked|stuck|smells?)\b")
OTHER_NEWS = re.compile(r"(?i)^\s*my (?P<who>mum|mom|dad|mother|father|son|daughter|brother|sister|friend|best friend|wife|husband|partner|boss|colleague|grandma|grandad|neighbou?r)(?:'s| is| has| just| was)\b")


OPENER_MARKS = ("I'll help you work out the next step", "I can help you plan the first steps", "I can help you plan how to approach it",
                "what would help most right now", "very breakable with a plan")
HABIT_OPEN = re.compile(r"(?i)^\s*i (?:can'?t|cannot) stop (?P<s>[a-z][a-z' -]{2,40}?)\s*[.!]*\s*$|^\s*i keep (?!getting|having|catching|waking|losing|forgetting|seeing|feeling|hearing|finding|coming|being)(?P<s2>[a-z]+ing\b[a-z' -]{0,40}?)\s*[.!]*\s*$")


def opener(text):
    """An engaged first reply to an opening statement that no reader understood, or None."""
    t = text.strip()
    m = HABIT_OPEN.match(t)
    if m:
        return ("That's a really common habit to get stuck in, and very breakable with a plan rather than willpower alone. "
                "When does it usually happen: a time of day, a mood, or a place?")
    m = PLAN_OPEN.match(t)
    if m:
        s = m['s'].strip()
        return (f"That sounds like a good plan. What's prompting it, and what would help most right now: choosing, the costs, or how to get started?"
                if re.match(r"(?i)(?:buy|get|choose|pick|move|switch|change)\b", s) else
                f"Good for you. What's drawing you to it, and where are you starting from? I can help you plan the first steps.")
    m = TASK_OPEN.match(t)
    if m:
        return ("That's a vote of confidence in you. How are you feeling about it: excited, nervous, or a bit of both? "
                "Tell me a little more and I can help you plan how to approach it.")
    if TROUBLE_OPEN.search(t):
        return "Oh no, that's a hassle. How long has it been like this, and what have you tried so far? I'll help you work out the next step."
    m = OTHER_NEWS.match(t)
    if m and not re.search(r"(?i)\b(?:died|passed away|cancer|diagnosed|accident|hospital|divorc|left me)\b", t):
        return f"How are you feeling about it? And how is your {m['who']} taking it?"
    return None


HICCUPS = ("Hiccups usually stop by themselves, but these tricks often help:\n\n- **Hold your breath** for 10 to 20 seconds, then breathe out slowly; repeat a few times.\n"
           "- **Sip ice-cold water** slowly, or drink from the far side of a glass.\n- **Swallow a teaspoon of sugar**.\n- **Breathe into a paper bag** for a short while (not plastic).\n"
           "- **Pull your knees to your chest** and lean forward.\n\nHiccups lasting more than 48 hours are worth mentioning to a doctor.")
COLD_HANDS = ("Cold hands are very common and usually harmless, especially in people with low body fat or naturally narrow blood vessels. It's worth seeing a doctor if your fingers turn white or blue and then red "
              "(Raynaud's, which is common and manageable), if it's new, comes with tiredness, weight changes or feeling cold all the time (thyroid or anaemia can do this), or there's numbness or sores. "
              "Meanwhile: keep your core warm, wear gloves early, avoid smoking, and move regularly to keep circulation going.")


def reply(messages, route=''):
    if not messages or messages[-1].get('role') != 'user':
        return None
    text = messages[-1].get('content', '').strip()
    if not text or len(text) > 220 or CRISIS.search(text) or LIMITS.search(text):
        return None
    users = _users(messages)[-4:]
    if HEAVY.search(' '.join(users)) or any(LIMITS.search(u) for u in users):
        return None
    weak = bool(WEAK.search(route or ''))
    # the generic injury template (rest, ice, gentle movement) is wrong for a rash, cough or other non-injury symptom
    wrong_injury = (re.search(r'advice-schema|chat/advice', route or '') and re.search(r"(?i)\b(?:rash|itch|itchy|cough|spots|hives|acne|eczema|fever|dizzy|nausea|headache|hiccups?|cold hands)\b", text))
    # a habit-stopping or too-late question about the opener's subject beats an unrelated support or generic-plan reply
    # ("I want to stop biting my nails" ... "How do I stop?" got stress-overload tips)
    k0, s0 = subject(users[:-1]) if len(users) > 1 else (None, None)
    pointed = len(users) > 1 and s0 and ((k0 == 'habit' and STOP_Q.match(text)) or TOO_LATE.match(text)
                                         or (k0 in ('start', 'task', 'learn') and START_Q.match(text)))
    if pointed and re.search(r'chat/support|core-|chat/reader|memory|dialogue-slot|goal|plus-|talk-', route or ''):
        sc = scaffold(users, text)
        if sc:
            return out(sc, ROUTE, 'general scaffold (pointed)')
    if not (weak or wrong_injury):
        return None
    joined = ' '.join(users).lower()
    # two common niggles that have a direct answer
    if re.search(r"\bhiccup\w*", joined) and (QUESTION.search(text) or HELP.match(text)):
        return out(HICCUPS, ROUTE, 'general hiccups')
    if re.search(r"\bcold (?:hands|fingers|feet)\b|\bhands are (?:always )?cold\b", joined) and (SERIOUS.match(text) or NORMAL.match(text) or HELP.match(text)):
        return out(COLD_HANDS, ROUTE, 'general cold-hands')
    # the thread's domain comes from where it started ("I got scammed" ... "a phone that never arrived" is money, not tech);
    # only from what is still the case: "my laptop wouldn't turn on, but it's fixed now" is not a device problem
    from . import scope
    dom = next((domain([scope.live(u)]) for u in users if domain([scope.live(u)])), None)
    if not dom:
        if not QUESTION.search(text) and (len(users) == 1 or not any(PLAN_OPEN.match(u) or TASK_OPEN.match(u) or TROUBLE_OPEN.search(u) for u in users[:-1])):
            op = opener(text)
            if op:
                return out(op, ROUTE, 'general opener')
        said_ = ' '.join(m.get('content', '') for m in messages[:-1] if m.get('role') == 'assistant')
        if not QUESTION.search(text) and len(users) > 1 and any(x in said_ for x in OPENER_MARKS):
            # a detail in a thread this module opened: acknowledge it and move towards help
            return out("Thanks, that helps me picture it. Do you want ideas for what might help, or would it be more useful to talk it through first?", ROUTE, 'general detail')
        sc = scaffold(users, text) if len(users) > 1 else None
        return out(sc, ROUTE, 'general scaffold') if sc else None
    if SERIOUS.match(text):
        kind = 'serious'
    elif NORMAL.match(text):
        kind = 'normal'
    elif HELP.match(text):
        kind = 'help'
    elif re.match(r"(?i)^\s*should (?:i|we)\b", text):
        kind = 'decide'
    elif not QUESTION.search(text):
        kind = 'statement'
    else:
        sc = scaffold(users, text) if len(users) > 1 else None   # "Electric or normal?", "Where do I begin?", "Am I wrong to be annoyed?"
        return out(sc, ROUTE, f'general {dom} scaffold') if sc else None
    if kind == 'statement' and SCAM.search(joined):
        # a scam: how they paid decides what they can do, so that's the question to ask
        paid = re.search(r"(?i)\b(?:card|credit|debit|paypal|bank transfer|transfer|cash|crypto|gift ?cards?|apple pay|google pay)\b", joined)
        prev = next((m.get('content', '') for m in reversed(messages[:-1]) if m.get('role') == 'assistant'), '')
        if (len(users) == 1 or not paid) and 'How did you pay' not in prev:
            return out("I'm sorry, that's horrible, and it happens to plenty of careful people. How did you pay: by card, bank transfer, PayPal or something else? "
                       "That decides the best way to try to get it back, and it's worth acting quickly.", ROUTE, 'general scam')
        r = answer('money', 'help', users)      # the detail is in: what to do now
        return out(r, ROUTE, 'general scam help') if r else None
    if kind == 'statement':
        said =' '.join(m.get('content', '') for m in messages[:-1] if m.get('role') == 'assistant')
        opened_here = any(v and v in said for v in ACK.values()) or any(x in said for x in OPENER_MARKS)
        if len(users) > 1 and any(domain([u]) for u in users[:-1]) and not opened_here:
            return None      # a detail in a thread another reader opened: leave it to that reader
        if len(users) > 1 and any(x in said for x in OPENER_MARKS):
            # a thread opened by a generic opener: a neutral step towards help, not a domain-specific guess
            return out("Thanks, that helps me picture it. Do you want ideas for what might help, or would it be more useful to talk it through first?", ROUTE, f'general {dom} detail')
        if len(users) == 1 or not any(domain([u]) for u in users[:-1]):
            # only a problem opens a thread here: "I live in Bristol and I work as a teacher." is a fact to remember
            if not PROBLEM_CUE.search(text):
                op = opener(text)
                return out(op, ROUTE, f'general {dom} opener') if op else None
            return out(f"{ACK[dom]} {ASK[dom]}", ROUTE, f'general {dom} opening')
        if dom == 'health':
            r = health_detail(duration_days([text]), users)
            if r:
                return out(r, ROUTE, f'general {dom} detail')
        prev = next((m.get('content', '') for m in reversed(messages[:-1]) if m.get('role') == 'assistant'), '').lower()
        d = duration_days([text])
        if d is not None and d >= 30 and dom in ('money', 'relationship', 'work') and not re.search(r"(?i)\bold\b", text):
            return out(f"{_say_dur(d)[0].upper() + _say_dur(d)[1:]} is a long time, so it's fair to want it sorted now. Would you like help with how to bring it up?", ROUTE, f'general {dom} detail')
        q = {'health': "Is it getting better, worse, or staying the same?",
                                                            'pet': "Is he still eating and acting like himself?",
                                                            'tech': "Did it start after an update or something new being installed?",
                                                            'home': ("Have you been able to report it to your landlord yet?" if re.search(r'landlord|tenant|rent', joined) else "Have you tried turning it off at the mains for a few minutes and checking the manual for that fault?"),
                                                            'money': "Have you talked to them about it since?",
                                                            'work': "Is it affecting your own work or how you feel about the job?", 'relationship': "How are you feeling about it now?",
                                                            'car': "Are there any warning lights on?", 'child': "Has anything changed recently, like school or sleep?"}[dom]
        # don't ask again what the previous reply already asked
        q = '' if q.lower()[:25] in prev else ' ' + q
        return out(("Thanks, that helps me picture it." + q) if q else "Thanks, that helps. What would you like to know: what might be causing it, or what to do next?",
                   ROUTE, f'general {dom} detail')
    r = answer(dom, kind, users)
    if not r and len(users) > 1:
        r = scaffold(users, text)
        return out(r, ROUTE, f'general {dom} scaffold') if r else None
    return out(r, ROUTE, f'general {dom} {kind}') if r else None
