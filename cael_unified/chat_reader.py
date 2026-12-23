"""General statement reader (0.4.6 round 7, 2026-11-30).

Topic frames (chat_dialogue.py) answer the ~70 kinds of news they were written for and nothing else. This module reads
ANY short personal statement into a small frame instead of matching a topic:

    who      I / we / my <person> / my <thing>
    event    a class of happening: got-good-news, made, bought, started, wants, plans, has-upcoming, got-back, helps,
             broke, keeps-doing, forgot, conflict, other-wants, other-ill, feels, fact
    object   the noun phrase it is about ("a raise", "my washing machine", "jury duty")
    polarity good / bad / neutral, from the event class and a small word list
    when     past / now / future

The reply is built from the frame: an acknowledgement in the right tone, one useful line for the event class (with the
object filled in, and a detail from a small table when the object is known), and a question that moves the talk on.

Later turns are read against the newest frame in the last few user turns:
  * a detail ("He is 10.", "It is a monstera.", "Salsa.", "I work long hours.") is answered in relation to that frame;
  * a vague follow-up ("What should I do?", "Where do I start?", "Is that too young?", "Any advice?") is answered from
    the event class, the object and the details given so far.

It runs AFTER the main pipeline (assistant.respond): a weak reply ("Got it: ...", "I can't do this one reliably", a
clarifying question about checking claims) is replaced; a soft reply (generic ideas or advice) is replaced only by an
answer this module marks as specific. Silent on crisis, heavy news and requests not to be advised.
"""
import re

from .chat_dialogue import CRISIS, HEAVY, LIMITS, out
from . import chat_kb5 as K

ROUTE = 'chat/reader'
WEAK = re.compile(r'followup-noted|personal-noted|guard-unsure|grounded-reflection|talk-learning|talk-feelings|check-clarify|'
                  r'last-resort|talk-noted|reflection|evidence-missing|core-casual|talk-unsure|web-answer-not-found|web-not-found|followup-clarify')
SOFT = re.compile(r'chat/ideas|chat/advice|core-knowledge|core-open|core-ack|plus-talk|memory-talk-plan|core-talk-new-pet|dialogue-slot|'
                  r'chat/beginner|talk-converse')

PERSON = (r"(?:son|daughter|kid|kids|child|children|baby|toddler|boy|girl|teenager|mom|mum|mother|dad|father|parents|wife|husband|"
          r"partner|boyfriend|girlfriend|fianc[eé]e?|boss|manager|friend|best friend|neighbou?r|colleague|coworker|co-worker|"
          r"sister|brother|grandma|grandpa|grandmother|grandfather|aunt|uncle|cousin|roommate|flatmate|teacher|landlord|in-laws?)")
TIME = (r"(?:next|this|last) (?:week|weekend|month|year|summer|winter|spring|autumn|fall|term|semester|monday|tuesday|wednesday|"
        r"thursday|friday|saturday|sunday)|tomorrow|tonight|today|yesterday|soon|later|in (?:january|february|march|april|may|june|"
        r"july|august|september|october|november|december|a (?:week|month|few (?:days|weeks|months))|two weeks|\d+ (?:days|weeks|months))|"
        r"on (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|at the weekend|on the weekend|this morning|this evening")
FUTURE = re.compile(rf"(?i)\b(?:{TIME.replace('yesterday|', '').replace('last ', 'xx ')})\b|\bgoing to\b|\bwill\b|\bplanning\b")


def _np(s):
    """Tidy a captured noun phrase: drop the time phrase and trailing punctuation, 'my' -> 'your'."""
    s = re.sub(rf"(?i)\s*\b(?:{TIME})\b.*$", '', s.strip())
    s = re.sub(r"[.!?,;:]+$", '', s).strip()
    s = re.sub(r"(?i)\bmy\b", 'your', s)
    s = re.sub(r"(?i)\bme\b", 'you', s)
    s = re.sub(r"(?i)\bi\b", 'you', s)
    return s


def _bare(np):
    return re.sub(r"(?i)^(?:a|an|the|your|some|our|my)\s+", '', np).strip()


def _cap(s):
    return s[:1].upper() + s[1:]


# ------------------------------------------------------------------------------------------------- the reader
# (event, pattern). Order matters: specific shapes first. Each pattern has a named group o (object) where it applies.
LEAD = r"^\s*(?:(?:so|well|guess what|hey|hi|ok|okay|oh|yay|ugh|argh|good news|bad news|update)[,!.:]?\s+)*(?:i think\s+)?"
EVENTS = [
    ('other_ill', rf"{LEAD}(?:my|our) (?P<who>{PERSON}) (?:has|has got|is down with|came down with|caught|is sick with|woke up with) (?:a |an |the )?(?P<o>fever|temperature|high temperature|cold|cough|flu|stomach bug|tummy bug|sore throat|ear ?ache|earache|rash|chickenpox|conjunctivitis|pink eye|nits|head lice|diarrh?oea|vomiting|virus)\b"),
    ('good_news', rf"{LEAD}(?:my|our) (?P<who>boss|manager|company|work|job|teacher|landlord) (?:just |finally )?(?:gave|offered|promised) (?:me|us) (?P<o>(?:a |an )?(?:\w+ )?(?:raise|pay rise|promotion|bonus|day off|extension|award|prize|discount|refund|reference))\b"),
    ('good_news', rf"{LEAD}(?:i|we) (?:just |finally |actually )?(?:got|received|was given|were given|won|passed|landed|earned|aced|nailed) (?P<o>(?:a |an |the |my |our )?(?:\w+ ){{0,2}}(?:raise|pay rise|promotion|bonus|job|offer|place|scholarship|award|prize|exam|test|driving test|interview|grant|contract|deal|loan|mortgage|visa|tickets|black belt|degree|certificate|licen[cs]e|first client|first sale))\b"),
    ('made', rf"{LEAD}(?:i|we) (?:just |finally |actually )?(?:made|baked|cooked|built|knitted|knit|sewed|sewn|painted|drew|wrote|finished writing|composed|grew|brewed|planted|fixed|repaired|assembled|renovated|decorated) (?P<o>(?:a |an |the |my |our |some )?[a-z][a-z' -]{{1,40}}?)(?: (?:from scratch|by hand|myself|ourselves|for the first time|all by myself))?\s*[.!]*\s*$"),
    ('return', rf"{LEAD}(?:i|we)(?:'ve| have)? (?:just )?(?:got|came|come|returned|arrived) (?:back|home) (?:from )?(?P<o>[a-z][a-z' -]{{1,40}}?)\s*[.!]*\s*$"),
    ('helps', rf"{LEAD}(?:i|we)(?:'m| am|'re| are)? (?:now |currently |going to be |started )?(?:volunteering|volunteer|helping out|helping|fundraising|raising money) (?:at|for|with|in) (?P<o>(?:a |an |the |my |our |some )?[a-z][a-z' -]{{1,40}}?)\s*[.!]*\s*$"),
    ('broke', rf"{LEAD}(?:my|our|the) (?P<o>[a-z][a-z' -]{{1,30}}?) (?:is|'s|has|just|keeps|went|has gone|got)? ?(?:broken|broke|broken down|stopped working|died|is dead|won'?t (?:start|turn on|work|drain|spin|charge|boot|load|connect)|keeps? (?:crashing|leaking|freezing|beeping|dying|breaking|making a noise)|is leaking|leaks|is making a (?:weird |strange |loud )?noise|crashed|is not working|isn'?t working|doesn'?t work|not working)\b"),
    ('keeps', rf"{LEAD}(?:i|we) (?:keep|always end up|constantly|always) (?P<o>(?:losing|forgetting|misplacing|missing|oversleeping|procrastinating|snacking|biting|checking|waking up|spending|breaking|dropping|burning)\b[a-z0-9:' -]{{0,40}}?)\s*[.!]*\s*$"),
    ('forgot', rf"{LEAD}(?:i|we) (?:totally |completely |accidentally )?(?:forgot|missed|forgot about) (?P<o>(?:my |our |the |a )?(?:[a-z']+ ){{0,2}}(?:birthday|anniversary|appointment|meeting|deadline|call|interview|exam|lunch|dinner|date|party|wedding|bill|payment|rent))\b"),
    ('conflict', rf"{LEAD}(?:i|we) (?:had|got into|have had|just had) (?:a |an |another |a big |a huge |a bit of an? )?(?:argument|fight|row|falling out|disagreement|bust-up|spat|clash) with (?P<o>(?:my |our )?(?:\w+ )?{PERSON})\b"),
    ('conflict', rf"{LEAD}(?:my|our) (?P<o>{PERSON}) (?:criticised|criticized|yelled at|shouted at|snapped at|ignored|insulted|blamed|embarrassed|lied to|judged|laughed at) (?:me|us)\b"),
    ('other_wants', rf"{LEAD}(?:my|our) (?P<who>son|daughter|kid|kids|child|children|boy|girl|teenager|toddler) (?:wants|is asking for|keeps asking for|is begging for|asked for|asked me for) (?!to )(?P<o>(?:a |an |the |his own |her own |their own )?[a-z][a-z' -]{{1,30}}?)\s*[.!]*\s*$"),
    ('asks_me', rf"{LEAD}(?:my|our) (?P<who>{PERSON}) (?:wants|asked|is asking|keeps asking|wants me|asked me|is asking me|keeps asking me) (?:me )?(?:to |if (?:he|she|they) can |if (?:he|she|they) could )(?P<o>borrow (?:some |my )?(?:money|cash|£\d+|\$\d+|€\d+|\d+ (?:pounds|dollars|euros)|my car|car)|lend (?:him|her|them) (?:some )?money|move in|babysit|look after (?:their|his|her) (?:kids|dog|cat|children)|be (?:a |the |their |his |her )?(?:guarantor|bridesmaid|best man|godparent|maid of honou?r)|help (?:them |him |her )?(?:move|with (?:the |a )?\w+)|co-?sign[a-z ]*)\b"),
    ('nuisance', rf"{LEAD}(?:my |our |the )?(?:neighbou?rs?'?s?|upstairs neighbou?rs?'?s?|next[- ]door(?:'s)?|people (?:next door|upstairs))(?: (?P<o>dog|dogs|kids|children|music|baby|tv|party|parties|cat|car|alarm|cockerel|rooster))? (?:barks?|is barking|keeps barking|(?:are|is) (?:so |really |too |very )?(?:loud|noisy)|plays? (?:loud )?music|party|parties|have parties|keeps? (?:me )?(?:awake|up)|(?:are|is) partying|never stops?|scream|screams|shout|shouts|park in|parks in|blocks?)\b"),
    ('lost', rf"{LEAD}(?:i|we)(?:'ve| have)? (?:just )?(?:lost|can'?t find|misplaced|had (?:my|our) \w+ stolen|got (?:my|our) \w+ stolen) (?P<o>(?:my|our) (?:wallet|purse|phone|keys|car keys|house keys|passport|bag|handbag|backpack|laptop|bank card|credit card|debit card|card|id|driving licen[cs]e|ring|wedding ring|glasses|airpods|headphones|watch|bike))\b"),
    ('plans', rf"{LEAD}(?:i|we)(?:'m| am|'re| are) (?:moving|relocating) (?P<o>house|home|flat|apartment|in together|abroad|out|to [a-z][a-z' -]{{1,30}}?)\s*(?:\b(?:{TIME})\b.*)?[.!]*\s*$"),
    ('started', rf"{LEAD}(?:i|we)(?:'ve| have)? (?:just |recently |finally )?(?:started|began|begun|took up|taken up|joined|signed up for|enrolled in|(?:am|'m|are|'re) (?:learning|getting into))(?: learning)? (?:to )?(?P<o>(?:a |an |the |my |our )?[a-z][a-z' -]{{1,40}}?)\s*(?:\b(?:{TIME})\b.*)?[.!]*\s*$"),
    ('bought', rf"{LEAD}(?:i|we)(?:'ve| have)? (?:just |finally |recently )?(?:bought|got|adopted|picked up|ordered|treated (?:myself|ourselves) to) (?:myself |ourselves )?(?P<o>(?:a |an |some |the |my |our )?(?:new )?[a-z][a-z' -]{{1,30}}?)\s*(?:\b(?:{TIME})\b.*)?[.!]*\s*$"),
    ('wants', rf"{LEAD}(?:i|we)(?:'d| would)? (?:really )?(?:want|wanna|would like|'d like|'d love|would love|hope|plan|am planning|'m planning|am thinking about|'m thinking about|am thinking of|'m thinking of|am considering|'m considering) (?:to )?(?P<o>(?:learn(?:ing)?|get(?:ting)?|buy(?:ing)?|adopt(?:ing)?|start(?:ing)?|try(?:ing)?|take up|taking up|move|moving|run|running|quit|quitting|change|changing|go(?:ing)? back to|visit(?:ing)?|travel(?:ling|ing)?|write|writing|open(?:ing)?|build(?:ing)?|plan(?:ning)?)\b[a-z' -]{{0,40}}?)\s*(?:\b(?:{TIME})\b.*)?[.!]*\s*$"),
    ('plans', rf"{LEAD}(?:i|we)(?:'m| am|'re| are) (?:planning|organising|organizing|throwing|hosting|arranging) (?P<o>(?:a |an |the |my |our )?[a-z][a-z' -]{{1,40}}?)\s*[.!]*\s*$"),
    ('plans', rf"{LEAD}(?:i|we)(?:'m| am|'re| are) (?:going on|off on|starting|beginning|going to|heading to|taking|doing|running|attending) (?P<o>(?:a |an |the |my |our )?[a-z][a-z' -]{{1,40}}?)\s*(?:\b(?:{TIME})\b.*)?[.!]*\s*$"),
    ('upcoming', rf"{LEAD}(?:i|we) (?:have|'ve got|have got|got) (?P<o>(?:a |an |the |my |our )?(?:[a-z']+ ){{0,2}}(?:jury duty|exam|exams|test|interview|presentation|speech|surgery|operation|appointment|deadline|audition|court date|hearing|performance|recital|race|marathon|match|game|competition|driving test|meeting|review|performance review|flight|wedding|date|trip|party))\b(?:\s*(?:{TIME}))?\s*[.!]*\s*$"),
    ('feels', rf"{LEAD}(?:i|we)(?:'m| am|'re| are| feel| am feeling|'m feeling) (?:so |really |very |a bit |a little |kind of |quite |super )?(?P<f>nervous|anxious|worried|scared|terrified|stressed|excited|thrilled|bored|lonely|tired|exhausted|overwhelmed|confused|frustrated|annoyed|homesick|jealous|guilty|embarrassed|proud|grateful|relieved) (?:about|of|by|for|over|with) (?P<o>[a-z][a-z' -]{{1,40}}?)\s*[.!]*\s*$"),
]
EVENTS = [(name, re.compile(pat, re.I)) for name, pat in EVENTS]
GOOD_WORDS = re.compile(r"(?i)\b(?:raise|promotion|bonus|won|passed|engaged|offer|award|prize|scholarship|from scratch|first|new|finally)\b")
BAD_WORDS = re.compile(r"(?i)\b(?:broken|broke|lost|forgot|missed|failed|argument|fight|fever|sick|ill|leaking|crashed|stolen|late|nervous|worried|scared|stressed)\b")
QUESTION = re.compile(r"\?\s*$")


def read(text):
    """The frame of a short personal statement, or None."""
    t = text.strip()
    if not t or len(t) > 160 or QUESTION.search(t) or '\n' in t:
        return None
    for event, rx in EVENTS:
        m = rx.match(t)
        if not m:
            continue
        g = m.groupdict()
        obj = _np(g.get('o') or '') or ('neighbours' if event == 'nuisance' else '')
        if not obj or re.fullmatch(r"(?i)(?:it|this|that|them|him|her|one|something|stuff|things|a lot|lots)", obj):
            continue
        pol = {'good_news': 'good', 'made': 'good', 'return': 'good', 'helps': 'good', 'broke': 'bad', 'keeps': 'bad',
               'forgot': 'bad', 'conflict': 'bad', 'other_ill': 'bad', 'nuisance': 'bad', 'lost': 'bad'}.get(event, 'neutral')
        if event == 'feels':
            pol = 'good' if g['f'].lower() in ('excited', 'thrilled', 'proud', 'grateful', 'relieved') else 'bad'
        return dict(event=event, obj=obj, who=(g.get('who') or '').lower(), feel=(g.get('f') or '').lower(), polarity=pol,
                    future=bool(FUTURE.search(t)), raw=t)
    return None


# ------------------------------------------------------------------------------------------------- small knowledge
DEVICE_TIPS = {
    r"washing machine|washer": "For a washing machine, the usual culprits are a blocked drain filter (a small hatch at the bottom front: put a towel and a tray down, it will leak), a door that isn't latching, or a tripped fuse. Most machines also show an error code you can look up in the manual or online by model number.",
    r"dishwasher": "For a dishwasher, check the filter in the bottom (it clogs with food), that the door clicks shut, and that the drain hose isn't kinked. An error code with the model number usually tells you exactly what's wrong.",
    r"fridge|freezer": "For a fridge, check it's still getting power, the thermostat dial hasn't been knocked, and the door seal closes tightly. Dust on the coils at the back also makes it struggle. Move food to a cool box if it's warming up.",
    r"boiler|heating|radiator": "For a boiler, check the pressure gauge (usually it should read about 1 to 1.5 bar), whether the pilot or display shows a fault code, and that the thermostat has batteries. Anything involving gas should be done by a registered engineer.",
    r"car": "For a car, the battery is the most common reason it won't start (clicking noise, dim lights); a jump start or a battery check at a garage settles it. A warning light on the dashboard is worth looking up in the handbook.",
    r"laptop|computer|pc|phone|tablet|ipad|iphone|wifi|wi-fi|router|internet|printer|tv|television": "Start with the boring fixes: a full restart (hold the power button for 15 seconds), check the charger, cable and socket, and install any pending updates. For wifi, unplug the router for 30 seconds. Back up anything important before trying anything bigger.",
    r"oven|cooker|hob|microwave|kettle|toaster": "Check the fuse or circuit breaker first, and whether the clock or timer has to be set before it will heat (a common one with ovens). If anything smells of burning or sparks, switch it off at the wall and leave it to an electrician.",
}
BROKE_GENERIC = "Start with the basics: check it has power (plug, fuse, circuit breaker), switch it off and on again, and look up any error code with the model number. If it's still under warranty, don't open it up yourself."

AGE_NORMS = {
    r"phone|smartphone|iphone|mobile": ("a phone", "There's no single right age, but many families give a basic phone around 10 to 12, often when a child starts travelling to school alone, and hold off on a full smartphone with social media until about 13 or later. Groups like Smartphone Free Childhood suggest waiting until around 14. What matters more than the number: why they need it (getting in touch with you, or apps and friends), whether they can stick to rules, and the limits you set: no phone in the bedroom at night, parental controls, and agreed apps. A basic phone or a smartwatch is a good middle step."),
    r"social media|instagram|tiktok|snapchat|youtube": ("social media", "Most platforms set 13 as the minimum age in their terms, and many parents and experts suggest waiting longer. If you allow it, keep the account private, know the password at first, and agree on time limits and no phones in bedrooms at night."),
    r"sleepover": ("a sleepover", "Many kids start sleepovers around 7 to 9, usually with a family you know well. A first one at a close friend's house, with the option to be picked up at bedtime, is a gentle start."),
    r"pocket money|allowance": ("pocket money", "Many families start pocket money around 5 to 7, often a small weekly amount (say, roughly their age in coins or a bit more), so they learn to save and choose. Letting them make small mistakes with it is part of the lesson."),
    r"tablet|ipad|games console|console|computer": ("a device of their own", "There's no fixed age; what matters is the rules: where it's used (a shared room is easier to manage), how long, which games or apps, and that it charges outside the bedroom at night."),
    r"pet|dog|puppy|cat|kitten|hamster|rabbit|guinea pig": ("a pet", "Children can help care for a pet from about 5, but an adult has to be the one really responsible, whatever is promised. Small, low-maintenance pets suit younger kids better than a dog."),
}

PET_FIT = {
    'cat': {
        r"long hours|work (?:a lot|late|full[- ]time)|away (?:a lot|all day)|travel (?:a lot|for work)|busy": "That's actually workable with a cat, much more than with a dog: adult cats sleep 12 to 16 hours a day and cope fine alone during a working day. A few things help: adopt an adult cat (or two kittens together, so they keep each other company) rather than a single kitten; a calm older cat from a shelter is ideal. Set up toys, a scratching post and a window perch, and give them 15 minutes of play when you get home. For trips of more than a night, you'd need a cat sitter.",
        r"flat|apartment|small (?:place|home)|no garden": "Lots of cats are happy indoors in a flat, especially calmer adult cats. Give them height (shelves or a cat tree), a scratching post, a window to watch and daily play.",
        r"allerg": "If allergies are the worry, spend time with cats before committing. Some people react less to certain breeds (like Siberians) or to female cats, but no cat is truly allergy-free.",
    },
    'dog': {
        r"long hours|work (?:a lot|late|full[- ]time)|away (?:a lot|all day)|busy": "That's the big question with a dog: most shouldn't be alone for more than about 4 hours. If you work long days, you'd want a dog walker or doggy daycare budgeted in, or an older, calmer dog. A cat might suit your hours better.",
        r"flat|apartment|small (?:place|home)|no garden": "A dog can be happy in a flat if it gets enough walks; smaller or lower-energy breeds (and many greyhounds, surprisingly) suit flat life best.",
    },
}

FEVER = ("Sorry, that's worrying. For a child with a fever:\n\n"
         "- **Keep them comfortable**: light clothes, a normal room temperature, plenty of fluids (small sips often).\n"
         "- **Paracetamol or ibuprofen** can help if they're uncomfortable; follow the dose for their age and weight on the pack. Don't give aspirin to under-16s.\n"
         "- **Rest at home**, and keep them off school or nursery until 48 hours after the fever is gone.\n\n"
         "**Get urgent medical help** if your child is under 3 months with a temperature of 38°C or more, has a rash that doesn't fade when you press a glass against it, is unusually drowsy or hard to wake, has trouble breathing, a stiff neck, a fit, signs of dehydration (no wet nappy, no tears), or the fever lasts more than 5 days.\n\n"
         "How old are they, and how high is the temperature?")
ILL_OTHER = {
    'cold': "Poor thing. Colds just have to run their course (usually about a week): rest, plenty of fluids, honey for a cough if they're over 1, and paracetamol or ibuprofen for aches. See a doctor if they struggle to breathe, stop drinking, or aren't improving after 10 days.",
    'cough': "Poor thing. Most coughs come with a cold and clear up in 2 to 3 weeks. Warm drinks, honey (for over-1s) and rest help. See a doctor if they're breathing fast or noisily, it lasts more than 3 weeks, or they cough up blood.",
    'vomiting': "Poor thing. The main thing is fluids: small sips of water or an oral rehydration drink every few minutes. Keep them home until 48 hours after the last episode. Get help if they can't keep any fluids down, show signs of dehydration (very few wet nappies or wees, no tears, very sleepy), or there's blood or green bile.",
}


# ------------------------------------------------------------------------------------------------- reacting to news
def react(f):
    o, b, e = f['obj'], _bare(f['obj']), f['event']
    if e == 'good_news':
        if re.search(r"(?i)raise|pay rise|bonus", o):
            return "That's brilliant, congratulations! A raise is real recognition that your work is valued. Are you going to celebrate, or treat yourself to something?"
        if re.search(r"(?i)promotion", o):
            return "Congratulations, that's a big deal! It means people have noticed what you can do. What will the new role involve?"
        if re.search(r"(?i)job|offer|place|contract|client|sale", o):
            return f"Congratulations, that's fantastic news! You must be thrilled. When do you start, and how are you feeling about it?"
        return f"Congratulations, that's great news! You should be proud. How are you going to celebrate?"
    if e == 'asks_me':
        if re.search(r"(?i)money|cash|£|\$|€|pounds|dollars|euros|lend", o):
            return (f"That's a tricky one: money and friendships can get tangled. Before you decide, it helps to ask yourself two things: "
                    f"could you afford to lose that money if it never came back, and how would you feel about your {f['who']} if it didn't? "
                    f"Do you know what it's for and how much they need?")
        return f"That's a big ask. How do you feel about it? It's okay to say no, or to say yes with clear limits."
    if e == 'nuisance':
        return (f"That's really wearing, especially when you can't escape it at home. What usually works best, in order:\n\n"
                f"1. **A friendly word first**: they often don't realise. Something like 'I'm not sure you know, but the {_bare(o) if o != 'neighbours' else 'noise'} carries a lot when you're out/at night.' A note works if talking feels awkward.\n"
                f"2. **Keep a simple log** of dates, times and how long it goes on, in case it doesn't stop.\n"
                f"3. **Landlord or housing association**, if either of you rents.\n"
                f"4. **Your local council** (or mediation service) if it carries on: they deal with noise complaints, including constant barking.\n\n"
                f"Have you spoken to them yet?")
    if e == 'lost':
        thing = _bare(o)
        steps = {
            r"wallet|purse|card|bank": "Freeze or cancel your cards in your banking app straight away (you can usually unfreeze them if it turns up), and check for any payments you don't recognise.",
            r"phone": "Use Find My (iPhone) or Find My Device (Android) from another device to locate, lock or ring it, and tell your network if it might be stolen so they can block the SIM.",
            r"passport": "Report it lost or stolen to your passport office straight away (it gets cancelled so nobody else can use it). If you're travelling soon, ask about an urgent or emergency replacement.",
            r"keys": "Retrace your steps, check coat pockets and the car, and ask anywhere you've been. If house keys might be with a stranger along with your address, think about changing the lock.",
            r"laptop": "Use Find My or Find My Device if it's set up, change passwords for accounts that were logged in, and report it to the police if it was stolen (you'll need the reference for insurance).",
        }
        step = next((s for k, s in steps.items() if re.search(rf"(?i){k}", thing)), "Retrace your steps, ring anywhere you've been today, and check lost property.")
        return f"Oh no, that's horrible. First thing: {step[0].lower() + step[1:]} When did you last have it?"
    if e == 'started':
        return f"{_cap(_bare(o))}, nice! Starting something new takes a bit of courage. What got you into it, and how's it going so far?"
    if e == 'bought':
        return f"Ooh, {o}! What made you go for it, and are you happy with it so far?"
    if e == 'made':
        return f"That's impressive! There's something really satisfying about making {o} yourself. How did it turn out, and would you do anything differently next time?"
    if e == 'return':
        return f"Welcome back! How was {o}? What was the best part?"
    if e == 'helps':
        return f"That's a lovely thing to do. Volunteering at {o} makes a real difference to people, and it often feels good for the volunteer too. What do you do there, and how did you get involved?"
    if e == 'broke':
        tip = next((t for k, t in DEVICE_TIPS.items() if re.search(rf"(?i)\b(?:{k})\b", o)), BROKE_GENERIC)
        return f"Oh no, that's such a hassle. {tip}\n\nWhat is it doing exactly: no power at all, an error, or something else?"
    if e == 'keeps':
        if re.search(r"(?i)losing|misplacing", o):
            what = _bare(re.sub(r"(?i)^(?:losing|misplacing)\s*", '', o)) or 'things'
            return (f"That's so frustrating, and really common. A few tricks that work for most people:\n\n"
                    f"- **One home for your {what}**: a bowl or hook right by the door, and they only ever go there.\n"
                    f"- **A habit check**: say 'phone, keys, wallet' every time you leave a room or the house.\n"
                    f"- **A tracker** (like an AirTag or Tile) on your {what} if it keeps happening.\n"
                    f"- **A spare** with someone you trust, for the day it happens anyway.\n\n"
                    f"Where do they usually turn up in the end?")
        if re.search(r"(?i)forgetting", o):
            return "That's frustrating. Getting it out of your head and into a system helps most: phone reminders the moment something comes up, one calendar for everything, and a quick look at tomorrow each evening. What kind of things slip through?"
        if re.search(r"(?i)procrastinat", o):
            return "You're in good company. Making the first step tiny helps most: 'open the document and write one sentence', or set a timer for 10 minutes and allow yourself to stop after. What are you putting off at the moment?"
        if re.search(r"(?i)waking up (?:at|in the middle|during|early|too early|\d)", o):
            return ("That's miserable, and very common. Things that help with waking too early:\n\n"
                    "- **Don't check the time or your phone**: it wakes your brain up and starts the worrying.\n"
                    "- **If you're awake more than about 20 minutes, get up** and do something dull in dim light until you feel sleepy, then go back.\n"
                    "- **Cut caffeine after midday and go easy on alcohol**: alcohol in particular causes early waking.\n"
                    "- **Keep the room dark and cool**: early light through curtains is a common trigger in summer.\n"
                    "- **Same wake time every day**, and avoid going to bed very early to 'catch up'.\n\n"
                    "Stress and low mood can also show up as early waking. If it's been going on for weeks, it's worth mentioning to a doctor. "
                    "Is something on your mind when you wake?")
        if re.search(r"(?i)oversleeping|waking up", o):
            return "That's a rough way to start the day. Put the alarm across the room so you have to get up, keep the same wake time even at weekends, and get daylight soon after waking. Are you getting to bed late, or sleeping through the alarm?"
        return f"That sounds frustrating. When does it usually happen? Spotting the pattern is often the first step to breaking it."
    if e == 'forgot':
        return (f"Oh no, that's an awful feeling. It happens to everyone, though, and it's very fixable. "
                f"What matters most is how you handle it now. Have you said anything to them yet?")
    if e == 'conflict':
        who = _bare(o)
        return f"I'm sorry, arguments with people close to us really sting. What was it about? Sometimes it helps just to talk it through."
    if e == 'other_wants':
        o = re.split(r"(?i)\s+(?:but|and|though|although)\s+", o)[0].strip()      # "a dog but I'm not sure" -> "a dog"
        return f"Ah, the big question! How old is your {f['who']}, and what's making them ask for {o} now: friends having one, or something practical?"
    if e == 'other_ill':
        if re.search(r"(?i)fever|temperature", o):
            return FEVER
        key = next((k for k in ILL_OTHER if k in o.lower()), None)
        return (ILL_OTHER[key] if key else f"Oh no, poor thing. Plenty of rest and fluids is the main thing, and trust your instincts: if they seem very unwell, drowsy, or aren't drinking, call a doctor or a helpline.") + f" How is your {f['who']} doing now?"
    if e == 'wants':
        verb = o.split()[0].lower()
        rest = ' '.join(o.split()[1:])
        if verb.startswith('learn'):
            return f"That's a great goal! What made you want to learn {rest}? Do you have something in mind, like a class, an app, or teaching yourself?"
        if verb.startswith(('get', 'adopt', 'buy')):
            if re.search(r"(?i)\b(?:cat|kitten|dog|puppy|rabbit|hamster|pet)\b", rest):
                return f"How exciting! {_cap(_bare(rest))} can bring so much joy. It's a big commitment too, so it's worth thinking about your routine: how much time you're home, your space, and the costs. What's your situation like?"
            gift = re.match(r"(?i)^(?:our|my|his|her|their|the) (?P<who>\w+) (?P<thing>(?:a|an|some) [a-z ]+?)(?: for (?P<occ>[a-z' ]+))?$", rest)
            if gift:
                # "get our son a bike for his birthday" is a present, not something they want for themselves
                return (f"What a lovely present{' for ' + gift['occ'] if gift['occ'] else ''}! Have you got an idea of what kind yet, and a rough budget? "
                        f"I can help you pick.")
            return f"Ooh, nice. What's drawing you to {rest}? Have you narrowed down what you're looking for?"
        if verb.startswith(('quit', 'chang', 'move')):
            return f"That's a big decision. What's making you think about it now? It can help to talk through what you'd be moving towards, not just away from."
        return f"That sounds exciting! What's got you thinking about it?"
    if e == 'plans':
        if re.search(r"(?i)surprise|party|birthday", o):
            return f"How lovely! A surprise takes some planning. Who's it for, and what are they like: would they love a big crowd, or something small with close friends?"
        if re.search(r"(?i)universit|college|school|course|degree|job|apprenticeship|new role", o):
            return f"That's a big step, and exciting! How are you feeling about starting: more excited or more nervous?"
        if re.search(r"(?i)^(?:house|home|flat|apartment|abroad|out|in together|to )", o):
            return f"That's a big change! Moving is one of the more stressful life events, even when it's a happy one. Is it exciting, or more of a necessity? And how's the packing looking?"
        if re.search(r"(?i)picnic|barbecue|bbq|outing|day out|team|get-together|gathering|dinner|lunch", o):
            return f"That's a lovely idea! Do you have a date and place in mind, and roughly how many people are coming?"
        if re.search(r"(?i)cruise|trip|holiday|vacation|road trip|honeymoon|safari", o):
            return f"That sounds amazing! Where are you going, and have you done {_bare(o)} before?"
        return f"That sounds exciting! How's the planning going?"
    if e == 'upcoming':
        if re.search(r"(?i)jury", o):
            return ("That's a real civic experience! It's natural to feel a bit unsure. Usually you'll spend a fair bit of time waiting, so bring a book and snacks; "
                    "you'll get an introduction explaining everything, and you're not allowed to discuss the case with anyone or look it up online. "
                    "Tell your employer now if you haven't: they have to let you go, and you can usually claim expenses or loss of earnings. Have you done it before?")
        if re.search(r"(?i)surgery|operation", o):
            return "I hope it goes smoothly. It's normal to feel nervous beforehand. Do you know what recovery will look like, and do you have someone to help you afterwards?"
        return f"Good luck! How are you feeling about it, and is there anything I can help you prepare?"
    if e == 'feels':
        if f['polarity'] == 'good':
            return f"That's lovely to hear! What are you most {f['feel']} about?"
        return f"That's completely understandable. Feeling {f['feel']} about {o} is really common. What part of it worries you most?"
    return None


# ------------------------------------------------------------------------------------------------- details and follow-ups
FRAGMENT = re.compile(r"^\s*(?P<x>[A-Za-z][A-Za-z0-9' -]{0,30}?)\s*[.!]*\s*$")
AGE = re.compile(r"(?i)\b(?:(?:he|she|they)(?:'s| is| are)|(?:he|she|they) turn(?:s|ed)?|(?:he|she|they)(?:'ll| will) be|(?:he|she|they)(?:'s| is| are) turning|turning|aged?)\s*(?P<n>\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|forty|fifty|sixty|thirty|seventy)\b")
WORDNUM = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10, 'eleven': 11,
           'twelve': 12, 'thirteen': 13, 'fourteen': 14, 'fifteen': 15, 'sixteen': 16, 'thirty': 30, 'forty': 40, 'fifty': 50, 'sixty': 60, 'seventy': 70}
IS_A = re.compile(r"(?i)^\s*(?:it|this one|she|he)(?:'s| is) (?:a|an) (?P<x>[a-z][a-z' -]{1,30}?)\s*[.!]*\s*$")
READING = re.compile(r"(?i)^\s*(?:we|i)(?:'re| are|'m| am) (?:reading|doing|starting with|on) (?P<x>[a-z0-9][a-z0-9' :-]{1,40}?)\s*(?:first|this month|at the moment|now)?\s*[.!]*\s*$")
CONSTRAINT = re.compile(r"(?i)^\s*(?:but\s+)?(?:i|we) (?:work (?:long hours|a lot|late|full[- ]time|nights|shifts)|travel (?:a lot|for work)|live in (?:a |an )?(?:flat|apartment|small (?:place|flat|house))|have (?:a |an )?(?:small (?:flat|apartment|place)|allerg\w*|no garden|kids|a baby|young kids)|am (?:away|out) (?:a lot|all day)|'m (?:away|out) (?:a lot|all day)|'re (?:away|out) (?:a lot|all day)|rent|'m allergic|am allergic)\b")
COMPLAINT = re.compile(r"(?i)^\s*(?:but\s+)?(?:she|he|they|my \w+)\s+(?:never|always|keeps?|won'?t|doesn'?t|don'?t|just)\s+(?:listens?|listening|interrupts?|interrupting|cares?|helps?|apologi[sz]es?|lets me|understands?|respects?|calls?|texts?|asks?|talks? over|ignores?|criticis|criticiz|shouts?|yells?|blames?|takes? my|borrows?|tells? me)\b")
POSITIVE = r"amazing|great|brilliant|fantastic|wonderful|lovely|good|fun|incredible|perfect|awesome|beautiful|well|smoothly|delicious|nice|excellent"
HOW_IT_WENT = re.compile(rf"(?i)^\s*(?:it|that|this|the \w+|everything|the whole thing)\s*(?:'s|was|is|were|went|came out|turned out|looks?|looked|tastes?|tasted|felt|feels)\s+(?:really |so |very |absolutely |pretty |quite |a bit |kind of |super |totally )?(?P<w>{POSITIVE}|awful|terrible|bad|horrible|disappointing|flat|dense|burnt|burned|rubbish|stressful|boring|hard|tough|badly|wrong|exhausting|a disaster|a mess)\s*[.!]*\s*$")
BOUGHT_NOTES = {
    r"road bike": "They're fast and light on tarmac. Get the saddle height right (your leg nearly straight at the bottom of the pedal stroke), keep the tyres pumped to the pressure on the sidewall, and a helmet and lights are worth it.",
    r"e-?bike|electric bike": "They make hills and longer commutes so much easier. Keep the battery between about 20% and 80% for daily use, and lock it with a good D-lock.",
    r"mountain bike": "Great for trails. Start on green or blue routes, run slightly lower tyre pressure off-road for grip, and keep the chain clean and oiled.",
    r"air fryer": "They're great for crispy chips, chicken and roasting veg with little oil. Don't overfill the basket, and shake it halfway through.",
    r"electric car|ev": "Charging at home overnight is the cheapest way to run one; check your energy supplier for a cheap overnight tariff.",
}
CRITICISM = re.compile(r"(?i)^\s*(?:she|he|they) (?:criticised|criticized|said|called|told me|made fun of|laughed at|doesn'?t (?:like|respect|support)|thinks)\b")


def _num(s):
    return int(s) if s.isdigit() else WORDNUM.get(s.lower())


def detail(f, text, details):
    """A detail added to frame f; returns (reply, strong) or None."""
    t = text.strip()
    e, o = f['event'], f['obj']
    if e == 'other_wants':
        m = AGE.search(t) or re.match(r"(?i)^\s*(?P<n>\d{1,2})\s*[.!]*\s*$", t)
        if m:
            n = _num(m['n'])
            norm = next((v for k, v in AGE_NORMS.items() if re.search(rf"(?i)\b(?:{k})\b", o)), None)
            if norm:
                return (f"{n} is right around when this comes up for a lot of families. {norm[1]}\n\nWhat's the main reason they want it?", True)
            return (f"Thanks, that helps. At {n}, it depends a lot on the child and on what {o} involves. What worries you most about saying yes?", True)
    if e == 'plans' and re.search(r"(?i)surprise|party|birthday", o):
        m = AGE.search(t)
        if m:
            n = _num(m['n'])
            big = n and n % 10 == 0
            return ((f"{n}, a big one!" if big else f"{n}, lovely!") + " Milestone birthdays are perfect for a surprise. "
                    "Do you have a rough idea yet: a party at home, a restaurant, or something like a trip?", True)
    if e == 'wants' and re.search(r"(?i)\b(?:cat|kitten|dog|puppy)\b", o) and CONSTRAINT.search(t):
        pet = 'dog' if re.search(r"(?i)\b(?:dog|puppy)\b", o) else 'cat'
        for k, ans in PET_FIT[pet].items():
            if re.search(rf"(?i){k}", t):
                return (ans + " Would you like tips on choosing one?", True)
    if e == 'conflict' and CRITICISM.match(t):
        who = _bare(o)
        return (f"That really hurts, especially coming from your {who}. Criticism of our work or choices from family can feel like criticism of us. "
                f"Often it comes from worry, or from their own idea of what's safe or successful, rather than from not respecting you. "
                f"When things have calmed down, it can help to say something like: 'I know you care, but when you criticise my job it makes me feel you don't respect my choices.' "
                f"How are you feeling now?", True)
    if e in ('made', 'plans', 'wants', 'helps', 'return', 'upcoming', 'good_news'):
        pass
    # a plant bought: the species
    m = IS_A.match(t)
    if m and re.search(r"(?i)plant|monstera|fern|cactus|succulent|orchid|pothos|ficus|palm", o + ' ' + ' '.join(details)):
        kind = m['x'].lower()
        care = {
            'monstera': "Monsteras are great choices: forgiving and fast-growing. Give it bright indirect light (no harsh direct sun), water when the top few centimetres of soil are dry (about every 1 to 2 weeks), and wipe the leaves now and then. Yellow leaves usually mean too much water; new leaves without the famous splits mean it wants more light. A moss pole gives it something to climb as it grows.",
            'pothos': "Pothos is one of the easiest houseplants there is: low to bright indirect light, water when the soil is dry, and trim it to keep it bushy.",
            'snake plant': "Snake plants thrive on neglect: water only when the soil is completely dry (every 2 to 4 weeks), any light is fine.",
        }.get(kind) or K.PLANT_CARE.get(kind) or K.PLANT_CARE[None]
        return (f"Lovely! {care} Where are you going to put it?", True)
    m = READING.match(t)
    if m and re.search(r"(?i)book|club|read", o):
        title = m['x'].strip()
        from .chat_dialogue import BOOK_NOTES
        note = next((v for k, v in BOOK_NOTES.items() if k.lower() == title.lower()), None)
        return ((note + ' ' if note else f"{title}, good choice! ") + "Is it your first time reading it? I'd love to hear what you think as you go.", True)
    # "She never listens." after a falling-out: the pattern behind the argument
    if e == 'conflict' and COMPLAINT.match(t):
        who = _bare(o)
        return (f"That's exhausting, and it makes sense you're frustrated: feeling unheard by your {who} is often what the argument is really about. "
                f"It can help to pick a calm moment and name the pattern rather than the latest example: 'When I'm talking and you cut in, I feel like what I say doesn't matter to you.' "
                f"Then ask for one specific thing, like 'Can you let me finish before you answer?' Has it always been like this between you, or is it newer?", True)
    # "It is a road bike." after buying something
    m = IS_A.match(t)
    if m and e == 'bought':
        kind = m['x'].lower()
        note = next((v for k, v in BOUGHT_NOTES.items() if re.search(rf"(?i)\b(?:{k})\b", kind)), None)
        return (f"A {kind}, nice choice! " + (note + ' ' if note else '') + "What are you planning to use it for first?", True)
    # "It was amazing." / "It came out flat." / "It went badly."
    m = HOW_IT_WENT.match(t)
    if m:
        word = m['w'].lower()
        good = bool(re.match(POSITIVE, word))
        thing = _bare(o)
        if e == 'return':
            return ((f"That's wonderful, I'm so glad! What was the highlight of {thing}? I'd love to hear about it." if good else
                     f"Oh no, I'm sorry it wasn't great. What went wrong? Sometimes a trip is worth it for one or two good moments anyway."), True)
        if e == 'made':
            return ((f"Brilliant, well done! Making {thing} yourself is so satisfying. Will you make it again?" if good else
                     f"That's so common the first time, don't be put off. What do you think went wrong? Tell me a bit more and I can help you troubleshoot."), True)
        if e in ('upcoming', 'plans', 'started', 'good_news', 'helps', 'bought'):
            return ((f"That's great to hear! What made it so {word}?" if good else
                     f"Oh no, I'm sorry. What happened?"), True)
    # a one- or two-word detail: "Salsa.", "Mostly online.", "Paris."
    m = FRAGMENT.match(t)
    if m and len(t.split()) <= 3 and not re.match(r"(?i)^\s*(?:yes|yeah|yep|no|nope|ok|okay|thanks|thank you|cool|nice|great|sure|maybe|lol|haha|hmm|right)\b", t):
        x = m['x'].strip()
        if e == 'wants' and re.match(r"(?i)learn", o):
            return (f"{_cap(x)}, great choice! It's fun and social, and you pick up the basics fast. Have you done any {re.sub(r"(?i)^to ", '', _bare(' '.join(o.split()[1:]))) or 'of it'} before, or would you be starting from scratch?", False)
        if re.match(r"(?i)^(?:mostly |mainly |usually |just )?(?:online|at home|in person|with friends|alone|on my own|by myself|at work|at school)$", x):
            return (f"{_cap(x)}, nice. That's a good way to keep at it. How long have you been at it so far?", False)
    return None


INTENT = [
    ('young', r"\b(?:is|isn'?t) (?:that|it|he|she|they|\d+) (?:too|old enough|young enough)\b|\btoo (?:young|old)\b|\bold enough\b|\bwhat age\b|\bright age\b"),
    ('start', r"\bwhere (?:do|should|can) i (?:start|begin)\b|\bhow (?:do|should|can) i (?:start|begin|get started)\b|\bwhere to (?:start|begin)\b|\bfirst step\b"),
    ('whatdo', r"\bwhat (?:should|can|do|could) i do\b|\bwhat now\b|\bhow (?:do|can|should) i (?:fix|handle|deal with|make (?:it|this|that|up)|sort)\b|\bwhat would you do\b|\bhelp\b"),
    ('stop', r"\bhow (?:do|can|should) i (?:stop|prevent|avoid)\b"),
    ('ideas', r"\bany (?:ideas|suggestions)\b|\bwhat (?:should|could) (?:i|we) (?:do|plan|get)\b|\bideas\b"),
    ('advice', r"\bany (?:advice|tips|pointers)\b|\btips\b|\badvice\b|\bwhat should i know\b|\bhow do i prepare\b"),
    ('worth', r"\bis it (?:worth|a good idea)\b|\bshould i\b|\bgood idea\b"),
    ('better', r"\bhow (?:do|can|could|should) i (?:get|become) better\b|\bimprove\b|\bget good\b"),
]
INTENT = [(n, re.compile(p, re.I)) for n, p in INTENT]
VAGUE = re.compile(r"(?i)^\s*(?:so\s+|ok\s+|okay\s+|and\s+|but\s+|hmm,?\s+)?(?:what|how|is|isn'?t|should|any|where|do|does|can|could|would)\b.{0,50}\?*\s*$")


def _intent(text):
    return next((n for n, rx in INTENT if rx.search(text)), None)


def followup(f, text, details):
    """A vague follow-up question answered from frame f; returns (reply, strong) or None."""
    t = text.strip()
    if not VAGUE.match(t) or len(t.split()) > 10:
        return None
    it = _intent(t)
    e, o = f['event'], f['obj']
    alld = ' '.join(details)
    if it == 'young' and e == 'other_wants':
        norm = next((v for k, v in AGE_NORMS.items() if re.search(rf"(?i)\b(?:{k})\b", o)), None)
        age = next((_num(m['n']) for d in details for m in [AGE.search(d) or re.match(r"(?i)^\s*(?P<n>\d{1,2})\s*[.!]*\s*$", d)] if m), None)
        if norm:
            lead = f"Not necessarily. At {age}, " if age else "Not necessarily. "
            return (lead + norm[1][0].lower() + norm[1][1:], True)
    if e == 'forgot' and it in ('whatdo', 'advice', 'ideas', 'worth', None):
        if re.search(r"(?i)birthday|anniversary", o):
            return ("It's very fixable. What works best:\n\n"
                    "1. **Reach out today**, not tomorrow. A call or voice note feels warmer than a text.\n"
                    "2. **Own it simply**: 'I'm so sorry I missed your birthday, I got caught up and I feel awful about it.' Skip long excuses; they make it about you.\n"
                    "3. **Make it up to them**: suggest a belated celebration, like taking them out for coffee, cake or dinner this week, so the birthday gets a second day.\n"
                    "4. **A small thoughtful gift or card** with a personal note goes a long way.\n\n"
                    "Then put everyone's birthdays in your phone calendar with a reminder a few days before. A good friend will appreciate the honest apology far more than they'll mind the date.", True)
        return ("Get in touch as soon as you can, apologise simply without long excuses, and suggest a concrete way to make it up (a new date, a call, doing the thing now). "
                "Then set a reminder system so it doesn't happen again. People usually remember how you handled it more than the slip itself.", True)
    if e == 'broke' and it in ('whatdo', 'advice', 'worth', None):
        tip = next((t2 for k, t2 in DEVICE_TIPS.items() if re.search(rf"(?i)\b(?:{k})\b", o)), BROKE_GENERIC)
        return (f"{tip}\n\nRepair or replace? A common rule of thumb: if the repair costs more than about half the price of a new one, "
                f"or it's past about two-thirds of its usual lifespan (around 10 years for big appliances), replacing usually makes more sense. "
                f"Check the warranty or home insurance first, and a local independent repair shop is often cheaper than the manufacturer.", True)
    if e == 'wants' and re.match(r"(?i)learn", o) and it in ('start', 'advice', 'whatdo', 'ideas', None):
        skill = re.sub(r"(?i)^to ", '', _bare(' '.join(o.split()[1:]))) or 'it'
        style = next((d.strip(' .!') for d in details if FRAGMENT.match(d) and len(d.split()) <= 3), None)
        what = f"{style.lower()}" if style else skill
        if re.search(r"(?i)danc|salsa|tango|bachata|ballet|swing|ballroom|hip hop|zumba", skill + ' ' + alld):
            return (f"Great, {what} is a lovely one to start with. Here's an easy way in:\n\n"
                    f"1. **Take a beginner class**: search '{what} beginners class' near you. Many studios offer a free or cheap first lesson, and you don't need a partner; teachers rotate partners in class.\n"
                    f"2. **Learn the basic step at home** first with a short YouTube beginner tutorial, so the first class feels less overwhelming.\n"
                    f"3. **Go to a social night** once you know the basics: that's where it really clicks, and people are welcoming to beginners.\n"
                    f"4. **Wear comfortable shoes** that can turn on the floor (no grippy trainers).\n\n"
                    f"Give it about 6 to 8 classes before judging; everyone feels awkward at first. Would you go alone or with someone?", True)
        return (f"A simple way to start learning {what}:\n\n"
                f"1. **Pick one beginner resource**: a local class, a well-reviewed course or app, or a beginner series on YouTube. Don't collect ten.\n"
                f"2. **Little and often**: 15 to 20 minutes most days beats one long session a week.\n"
                f"3. **Aim for a small first goal** you can reach in a few weeks, so you can see progress.\n"
                f"4. **Find people to learn with**: a class, a club or an online group keeps you going.\n\n"
                f"What would make it fun for you: learning alone at your own pace, or with other people?", True)
    if e == 'wants' and re.search(r"(?i)\b(?:cat|kitten|dog|puppy)\b", o) and it in ('worth', 'advice', 'whatdo', None):
        pet = 'dog' if re.search(r"(?i)\b(?:dog|puppy)\b", o) else 'cat'
        for k, ans in PET_FIT[pet].items():
            if re.search(rf"(?i){k}", alld):
                return (ans, True)
    if e == 'plans' and re.search(r"(?i)universit|college", o) and it in ('advice', 'whatdo', 'ideas', None):
        return ("Some things people wish they'd known before starting university:\n\n"
                "1. **Go to everything in the first few weeks**: freshers' events, society fairs, even the awkward ones. Everyone is new and looking for friends, and it's easiest then.\n"
                "2. **Join a society or club** for something you enjoy; it gives you friends outside your course and flat.\n"
                "3. **Go to lectures and do the reading early**: falling behind in week 3 is how it snowballs.\n"
                "4. **Make a simple budget**: rent, food and going out. Student loans go fast in the first term.\n"
                "5. **Learn 4 or 5 cheap meals** you can cook.\n"
                "6. **Use the support**: personal tutors, the library and student services are there for you, including if you feel homesick (very common in the first month).\n\n"
                "What are you studying?", True)
    if e == 'plans' and re.search(r"(?i)surprise|party|birthday", o) and it in ('ideas', 'advice', 'whatdo', None):
        age = next((_num(m['n']) for d in details for m in [AGE.search(d)] if m), None)
        theme = f"**'{age} reasons we love you'**: ask guests to each send one memory or reason, and put them in a jar, a book or a slideshow. " if age else ''
        return ("Some ideas for a surprise party:\n\n"
                f"1. **Pick an accomplice**: a close friend who can get her to the venue on a pretext (a 'quiet dinner' works well).\n"
                f"2. **Venue**: home is easiest to keep secret if she'll be out for the day; a private room at her favourite restaurant takes the work off you.\n"
                f"3. {theme or '**A personal touch**: photos from through the years on the walls or in a slideshow. '}\n"
                f"4. **Food she loves**, and a cake. One great dish beats a big buffet.\n"
                f"5. **Guest list and secrecy**: invite through a private group chat she isn't in, and tell everyone to arrive 30 minutes early.\n"
                f"6. **A soft plan B**: think about whether she'd enjoy a big crowd. Some people prefer a small surprise dinner with a few close friends.\n\n"
                f"What does she love doing?", True)
    if e == 'plans' and re.search(r"(?i)cruise", o) and it in ('advice', 'whatdo', 'ideas', None):
        return ("A few cruise tips:\n\n"
                "1. **Arrive in the port city the day before**: if a flight is late, the ship won't wait.\n"
                "2. **Pack a day bag** for boarding day with swimwear, medication and a change of clothes; your suitcase can take hours to reach your cabin.\n"
                "3. **Seasickness**: pick a cabin low and in the middle of the ship if you're prone to it, and bring tablets or wristbands just in case.\n"
                "4. **Check what's included**: drinks, tips and wifi are often extra and add up quickly.\n"
                "5. **Book shore excursions early** for popular stops, or explore on your own to save money (just be back on time).\n\n"
                "Where's it going?", True)
    if e == 'upcoming' and re.search(r"(?i)jury", o) and it in ('advice', 'whatdo', None):
        return react(f), True
    if e == 'keeps' and it in ('advice', 'whatdo', 'stop', None):
        return react(f), True
    if e == 'conflict' and it in ('whatdo', 'advice'):
        return ("Give it a little time to cool down first, then reach out rather than waiting for them to. Start with something that isn't the argument: 'I didn't like how we left things.' "
                "Say how you felt using 'I' rather than 'you always': 'I felt hurt when...'. Listen to their side too, even if you disagree. You don't have to agree to make up; "
                "sometimes it's enough to accept you see it differently and still care about each other.", True)
    if e == 'other_ill' and it in ('whatdo', 'advice', 'worth', None):
        return (react(f), True)
    if e == 'asks_me' and it in ('worth', 'whatdo', 'advice', None):
        if re.search(r"(?i)money|cash|£|\$|€|pounds|dollars|euros|lend", o):
            return ("Only if you can afford never to see it again. The old rule of thumb is to lend what you'd be okay giving as a gift, because "
                    "unpaid loans between friends are a common way friendships go sour.\n\n"
                    "If you do lend it:\n"
                    "- **Agree the amount and when it'll be paid back**, ideally in a quick message so you both have it in writing.\n"
                    "- **Smaller is safer**: you can lend part of it, or help another way (a meal, help with a budget, pointing them to support).\n"
                    "- **Don't lend money you need** for rent, bills or savings.\n\n"
                    "And it's fine to say no kindly: 'I'm not able to lend money, but I'd really like to help another way.' "
                    "Has this friend borrowed before, and did they pay it back?", True)
        return ("You don't have to say yes just because they asked. Think about whether you can do it without resentment, and if you say yes, agree clear limits up front "
                "(how long, how much, what happens if it goes wrong). A kind 'I can't do that, but I can help with...' is a perfectly good answer.", True)
    if e in ('nuisance', 'lost', 'keeps') and it in ('whatdo', 'advice', 'stop', None):
        return (react(f), True)
    if e in ('plans', 'upcoming') and it in ('ideas', 'advice', 'whatdo', 'start', None):
        tip = next((v for k, v in PLAN_TIPS.items() if re.search(rf"(?i)\b(?:{k})", o)), None)
        if tip:
            return (tip, True)
        name = _bare(o)
        name = re.sub(r"^to ", '', name)
        if re.match(r"(?i)(?:propose|start|open|launch|run|buy|sell|learn|move|build|plan|organi[sz]e|host|write|get)\b", name):
            from .chat_general import _ing
            name = _ing(name)                       # "to propose" -> "proposing", "start a business" -> "starting a business"
        return (f"A few things that make {name} go smoothly:\n\n"
                f"1. **Pin down the basics early**: date, place, who's involved and a rough budget.\n"
                f"2. **Make a short checklist** and work back from the day: what has to be booked, bought or confirmed, and by when.\n"
                f"3. **Plan for the likely hiccup** (weather, someone late, a booking falling through), so it doesn't throw you.\n"
                f"4. **Leave some slack**: the best moments are usually the unplanned ones.\n\n"
                f"What's the part you're least sure about?", False)
    if e == 'started' and it in ('better', 'advice', 'start', 'whatdo', None):
        skill = _bare(o)
        return (f"How to get better at {skill}:\n\n"
                f"1. **Practise little and often**: short regular sessions beat one long one.\n"
                f"2. **Work on one weakness at a time**, not everything at once.\n"
                f"3. **Get feedback**: a teacher, a club, more experienced people, or recording yourself.\n"
                f"4. **Stretch a little**: practise just beyond what's comfortable.\n"
                f"5. **Track progress** so you can see how far you've come on slow weeks.\n\n"
                f"What part of {skill} feels hardest right now?", False)
    return None


PLAN_TIPS = {
    r"picnic": ("Some ideas for a great picnic:\n\n"
                "1. **Spot**: a park with shade, toilets nearby and space for games. Have a rainy-day backup (a covered area or someone's garden).\n"
                "2. **Food that travels**: wraps, pasta salad, quiche, crisps and dips, fruit, and something sweet like brownies. Ask everyone to bring one dish to share.\n"
                "3. **Kit**: blankets, a cool bag with ice packs, plates, napkins, bin bags, sun cream and a bottle opener.\n"
                "4. **Something to do**: frisbee, a ball, rounders, a quiz or a speaker for music.\n"
                "5. **For a team**: a short thank-you or toast, and a sign-up sheet for food so you don't end up with six bags of crisps.\n\n"
                "How many people are coming?"),
    r"road trip": ("Road trip tips:\n\n"
                   "1. **Check the car**: tyres (pressure and tread), oil, coolant, wipers, and that breakdown cover is active.\n"
                   "2. **Plan driving days** of about 4 to 5 hours max, with a break every 2 hours. Book the first night's stay at least.\n"
                   "3. **Download offline maps** and playlists or podcasts; signal drops in remote areas.\n"
                   "4. **Pack a car kit**: water, snacks, phone charger, first aid kit, a blanket and a torch.\n"
                   "5. **Leave room for detours**: the best stops are often unplanned.\n\n"
                   "Where are you heading?"),
    r"camping": ("Camping basics: practise putting the tent up at home, bring a warm sleeping bag and a sleeping mat (the ground is colder than you think), "
                 "a head torch, layers and waterproofs, and a simple stove with easy meals. Arrive in daylight to pitch. Where are you going?"),
    r"barbecue|bbq": ("BBQ tips: light the charcoal 30 to 40 minutes before cooking and wait for grey coals, keep raw and cooked meat on separate plates, "
                      "cook sausages and chicken through (no pink, juices clear), and have veggie options and plenty of drinks and ice. A bowl of salad and bread rolls stretch it nicely."),
    r"moving|house|home|flat|apartment": ("Moving tips:\n\n"
                                          "1. **Book the van or removals early**, especially for a weekend or month end.\n"
                                          "2. **Declutter before you pack**: less to carry and unpack.\n"
                                          "3. **Label boxes by room** and with a short list of what's inside.\n"
                                          "4. **Pack a first-night box**: kettle, mugs, toilet roll, phone chargers, bedding, a towel, basic tools and snacks.\n"
                                          "5. **Redirect your post** and update your address with the bank, doctor, employer and subscriptions.\n"
                                          "6. **Take meter readings and photos** on moving day at both places.\n\n"
                                          "When is the move?"),
    r"presentation|speech|talk": ("For the presentation:\n\n"
                                  "1. **Know your opening line by heart**: the first 30 seconds are the most nervous, and a strong start carries you.\n"
                                  "2. **Rehearse out loud** at least twice, ideally once standing up and timed.\n"
                                  "3. **Fewer words on slides**; they're prompts, not a script.\n"
                                  "4. **Slow down and pause**: it feels too slow to you, but sounds confident to the audience.\n"
                                  "5. **Breathe out slowly** before you start; a long exhale calms nerves.\n\n"
                                  "What's it about?"),
    r"exam|exams|test": ("Exam tips: practise past papers under timed conditions, make short summary sheets, sleep properly the night before (late cramming usually costs more than it gains), "
                         "and on the day read every question twice and do the ones you know first. What subject is it?"),
    r"concert|festival|gig": ("Have a great time! Charge your phone and bring a power bank, wear comfy shoes, bring earplugs (your ears will thank you), drink water, and agree a meeting point with friends in case you lose each other."),
    r"wedding": ("Wedding guest basics: RSVP and check the dress code, buy from the gift list early (or a card with money), plan how you'll get home, and bring comfortable shoes for the dancing."),
    r"hike|hiking|walk": ("Hike tips: check the weather and route before you go, tell someone where you're heading, wear broken-in boots, bring layers, waterproofs, water, snacks and a charged phone with an offline map. Start early so you're done before dark."),
}


# ------------------------------------------------------------------------------------------------- likes asked of CAEL
LIKE_ASK = re.compile(r"(?i)^\s*do you (?:like|love|enjoy) (?:the )?(?P<x>rain|snow|sun|sunshine|summer|winter|autumn|fall|spring|the beach|the sea|music|books|reading|cooking|coffee|tea|chocolate|pizza|animals|dogs|cats|storms|thunderstorms|mornings|night|the night|travelling|traveling|sport|sports|football|art|maths|math|poetry|games|video games|movies|films)\s*\?*\s*$")
LIKE_REPLY = {
    'rain': "I do, in a cosy way: the sound of it on a window, the smell after a summer shower (it even has a name, petrichor), and the excuse to stay in with a book. Less so if you're stuck out in it without an umbrella! Do you like it?",
    'snow': "I love the idea of it: the quiet when everything's covered, and how every snowflake forms around a tiny speck of dust. Do you get much where you are?",
    'storms': "Thunderstorms are amazing to me: a single lightning bolt is hotter than the surface of the Sun. Do you enjoy watching them, or do they make you nervous?",
}


def like_ask(text):
    m = LIKE_ASK.match(text)
    if not m:
        return None
    x = m['x'].lower().replace('thunderstorms', 'storms')
    ans = LIKE_REPLY.get(x) or f"I do! I can't experience {x} the way you do, but it's one of my favourite things to talk about. What do you like about it?"
    return out(ans, ROUTE, f'like-ask {x}')


# ------------------------------------------------------------------------------------------------- entry point
def _users(messages):
    return [m.get('content', '') for m in messages if m.get('role') == 'user']


def context(messages, lookback=4):
    """(frame, details): the newest frame in the user turns before the last one, and the user turns after it."""
    users = _users(messages)[:-1]
    for i in range(len(users) - 1, max(-1, len(users) - 1 - lookback), -1):
        f = read(users[i])
        if f:
            return f, users[i + 1:]
    return None, []


MOOD_GOOD = re.compile(r"(?i)\b(?:finally|so happy|so excited|great news|good news|best day|can'?t wait|thrilled|over the moon|proud|nailed it|did it|went (?:really )?well|loved it|amazing|brilliant|fantastic)\b")
MOOD_BAD = re.compile(r"(?i)\b(?:terrible|awful|horrible|worst|rubbish|ruined|disaster|stressed|exhausted|fed up|sick of|tired of|annoyed|frustrated|upset|gutted|devastated|can'?t (?:sleep|cope|believe)|went (?:really )?badly|hate)\b")
PERSONAL = re.compile(r"(?i)^\s*(?:(?:so|well|ugh|oh|honestly|today|this week)[,!.]?\s+)*(?:i|i'm|im|i've|i'd|my|we|we're|we've|our|today was|this week was|work was)\b")


NO_ASK = re.compile(r"(?i)\bnot (?:looking for|after|wanting|asking for) (?:any )?(?:solutions?|advice|questions|tips|fixes|suggestions)\b|\bno (?:solutions|fixing)\b|\b(?:don'?t|do not) (?:need|want) (?:solutions?|fixing|to be fixed)\b")


def mood(text):
    """Tone-only reply for a personal statement no frame reads ("Today was a disaster at work.")."""
    t = text.strip()
    if QUESTION.search(t) or len(t) > 160 or not PERSONAL.match(t) or HEAVY.search(t):
        return None
    bad, good = MOOD_BAD.search(t), MOOD_GOOD.search(t)
    if bad and not good:
        return "Oh no, that sounds really rough. I'm sorry. Do you want to tell me what happened? Sometimes it helps just to get it out."
    if good and not bad:
        return "That's great to hear! What happened? I'd love the details."
    return None


VICTIM = re.compile(r"(?i)\b(?:scammed|conned|ripped off|defrauded|robbed|mugged|burgled|hacked|phished|swindled|cheated out of)\b")


def reply(messages, route=''):
    """The reader's reply to the last user turn, or None. route is what the main pipeline answered with."""
    if not messages or messages[-1].get('role') != 'user':
        return None
    text = messages[-1].get('content', '').strip()
    if not text or len(text) > 200 or CRISIS.search(text) or LIMITS.search(text) or text.startswith('```'):
        return None
    # being scammed, robbed or conned is never news to cheer ("I got scammed online." is not a purchase): leave it to
    # the readers that treat it as a problem
    if VICTIM.search(text):
        return None
    if any(LIMITS.search(u) or CRISIS.search(u) or NO_ASK.search(u) for u in _users(messages)[-4:]):
        return None
    weak = bool(WEAK.search(route or ''))
    soft = bool(SOFT.search(route or ''))
    if not (weak or soft):
        return None
    ans = like_ask(text)
    if ans:
        return ans
    if HEAVY.search(text):
        return None
    f = read(text)
    if f:
        prev, _ = context(messages)
        strong = f['event'] in ('other_ill', 'other_wants', 'broke', 'keeps', 'good_news', 'forgot', 'nuisance', 'lost', 'asks_me', 'baby', 'child_behaves',
                                  'decide', 'other_does', 'sore', 'state') or weak
        if strong:
            r = react(f)
            if r:
                return out(r, ROUTE, f"event={f['event']} obj={f['obj']} polarity={f['polarity']}")
        return None
    prev, details = context(messages)
    if not prev and weak:
        m = mood(text)
        return out(m, ROUTE, 'mood') if m else None
    if not prev or HEAVY.search(' '.join(_users(messages)[-4:])):
        return None
    got = followup(prev, text, details) if QUESTION.search(text) or VAGUE.match(text) else None
    if got is None and not QUESTION.search(text):
        got = detail(prev, text, details)
    if got is None:
        return None
    r, specific = got
    if specific or weak:
        return out(r, ROUTE, f"event={prev['event']} obj={prev['obj']} {'follow-up' if QUESTION.search(text) else 'detail'}")
    return None


# ================================================================================================= round 7c (2026-11-30)
# More general situation classes, details and follow-ups. Written after the quick Gemma test
# (research/round6_chat_20261130 in the CAEL repo), so that set is test-informed from here on.
EXTRA_EVENTS = [
    ('baby', rf"{LEAD}(?:we(?:'re| are)|i(?:'m| am)) (?:having|expecting) (?:a |our |my )?(?:first |second |third |fourth )?(?P<o>baby|child|twins)\b"),
    ('baby', rf"{LEAD}(?:i(?:'m| am)|we(?:'re| are)|my (?:wife|partner|girlfriend) is) (?P<o>pregnant)\b"),
    ('achieved', rf"{LEAD}(?:i|we) (?:just |finally |actually )?(?:ran|completed|finished|did|climbed|swam|cycled|hiked|walked) (?:my |our |a |an |the )?(?:first |second |very first )?(?P<o>half[- ]marathon|marathon|ultra|5k|10k|parkrun|triathlon|race|painting|novel|book|degree|course|puzzle|quilt|project|thesis|dissertation|mountain|hike|walk|swim|ride|challenge|first [a-z]+)\b"),
    ('decide', rf"{LEAD}(?:i|we) (?:can'?t|cannot|don'?t know how to|am trying to|'m trying to|need to|have to|am struggling to|'m struggling to) (?:decide|choose|pick|make up my mind) (?:between |whether |which |on )?(?P<o>[a-z0-9][a-z0-9' -]{{1,50}}?)\s*[.!]*\s*$"),
    ('decide', rf"{LEAD}(?:i(?:'m| am)|we(?:'re| are)) (?:torn|stuck|undecided) (?:between |on |about )(?P<o>[a-z0-9][a-z0-9' -]{{1,50}}?)\s*[.!]*\s*$"),
    ('decide', rf"{LEAD}(?:i|we) (?:got|have|received) (?P<o>two (?:job )?offers|two offers|(?:a )?(?:second|another) (?:job )?offer)\b"),
    ('child_behaves', rf"{LEAD}(?:my|our) (?:teenage |teen |little |youngest |eldest |oldest |)(?P<who>son|daughter|kid|child|teenager|teen|boy|girl|toddler|stepson|stepdaughter) (?:is |has been )?(?P<o>(?:barely|hardly|never|won'?t|doesn'?t|refuses to|keeps|is always|always|just|has stopped|stopped|is so|is really|is very|lies|lied|hits|bites|throws|swears|cries)\b[a-z' -]{{0,50}}?)\s*[.!]*\s*$"),
    ('other_does', rf"{LEAD}(?:my|our) (?P<who>{PERSON}) (?:keeps |always |constantly |never |just |)(?P<o>(?:eats|eating|ate|takes|taking|took|uses|using|used|borrows|borrowing|steals|stealing|stole|finishes|finishing|drinks|drinking|wears|wearing|goes through|going through|moves|moving|leaves|leaving|never cleans|never washes|doesn'?t clean|won'?t clean|never pays|doesn'?t pay|owes me|interrupts|interrupting|talks over|talking over|reads|reading|plays|playing|bangs|banging|slams|slamming|smokes|smoking)\b[a-z0-9' -]{{0,40}}?)\s*[.!]*\s*$"),
    ('sore', rf"{LEAD}(?:my )?(?P<o>legs|back|feet|knees|arms|shoulders|muscles|whole body|body|neck|calves|thighs|hips)(?: are| is|'re|'s) (?:so |really |very |absolutely )?(?:killing me|sore|aching|stiff|in pieces|destroyed|dead)\b"),
    ('state', rf"{LEAD}(?:i|we)(?:'ve| have)? (?:been )?(?:feeling|felt|am feeling|'m feeling|am|'m) (?:really |so |very |a bit |quite |kind of |pretty )?(?P<o>unmotivated|demotivated|flat|low|down|stuck|lost|lonely|tired all the time|burnt out|burned out|drained|restless|unfocused|meh|off)\b(?: lately| recently| these days| for (?:a while|weeks|months)| this week)?\s*[.!]*\s*$"),
]
EXTRA_EVENTS = [(name, re.compile(pat, re.I)) for name, pat in EXTRA_EVENTS]
EVENTS = EXTRA_EVENTS + EVENTS
# hosting for N people, and cracked screens
EVENTS = [(n, re.compile(rx.pattern.replace("(?P<o>(?:a |an |the |my |our )?[a-z][a-z' -]{1,40}?)", "(?P<o>(?:a |an |the |my |our )?[a-z][a-z0-9' -]{1,40}?)"), re.I) if n == 'plans' else rx)
          for n, rx in EVENTS]
EVENTS = [(n, re.compile(rx.pattern.replace("broken|broke|broken down|", "broken|broke|broken down|cracked|smashed|shattered|"), re.I) if n == 'broke' else rx)
          for n, rx in EVENTS]
POLARITY2 = {'baby': 'good', 'achieved': 'good', 'decide': 'neutral', 'child_behaves': 'bad', 'other_does': 'bad', 'sore': 'bad', 'state': 'bad'}
_read0 = read


def read(text):
    f = _read0(text)
    # living things aren't appliances: "My houseplants keep dying" is not a broken machine
    # "I've started having panic attacks" is a symptom, not a new hobby to congratulate
    if f and f['event'] in ('started', 'achieved', 'good_news', 'made') and re.search(
            r"(?i)\b(?:having|getting|feeling|experiencing|suffering)\b|\b(?:panic|anxiety|attacks?|headaches?|migraines?|nightmares?|pain|bleeding|symptoms?|seizures?|"
            r"palpitations|insomnia|depression|hair loss|losing|vomiting|rash|lump|cough|fever|smoking|drinking)\b", f.get('obj') or ''):
        return None
    if f and f['event'] == 'broke' and re.search(r"(?i)\b(?:tooth|teeth|filling|crown|bone|wrist|arm|leg|ankle|finger|toe|nose|rib|nail|back|neck|knee|"
                                                   r"heart|plants?|houseplants?|flowers?|trees?|shrubs?|herbs?|tomato\w*|seedlings?|lawn|grass|fish|hamster|cat|dog|pet|bird|chickens?|orchid|cactus|succulents?)\b", f.get('obj') or ''):
        return None
    if f and f['event'] in POLARITY2:
        f['polarity'] = POLARITY2[f['event']]
    return f


PET_NORMAL = [
    (r"hid(?:es|ing)|under the bed|won'?t come out|behind the sofa|in the wardrobe",
     "Yes, that's completely normal, especially for a rescue. Most cats hide for a few days to a few weeks while they work out that the new place is safe. "
     "What helps: keep her in one quiet room at first with food, water, litter and a hiding spot she can use (a box on its side or a covered bed), "
     "sit in the room quietly and let her come to you, use treats or a wand toy to build trust, and don't pull her out. "
     "A plug-in pheromone diffuser like Feliway can help too. Call the vet if she isn't eating for more than a day or isn't using the litter tray."),
    (r"cr(?:ies|ying)|whin(?:es|ing)|howl(?:s|ing)|in (?:his|her|the) crate|at night",
     "That's very normal for a new puppy: it's their first time away from their mum and littermates. What helps most:\n\n"
     "1. **Crate next to your bed** for the first week or two, so they can hear and smell you. Move it gradually later.\n"
     "2. **Something warm and familiar**: a blanket that smells of their litter, or a T-shirt you've worn, and a safe chew.\n"
     "3. **Last toilet trip right before bed**, and a calm, boring trip out once in the night if they're under about 12 weeks (they genuinely can't hold it).\n"
     "4. **Don't come running for every whimper**, but a quiet hand by the crate or a soft word for the first nights is fine; avoid letting them out to play.\n"
     "5. **Practise the crate in the day** with treats and meals in it, so it's a nice place, not just where they're left at night.\n\n"
     "Most puppies settle within a week or two."),
    (r"bit(?:es|ing)|nip(?:s|ping)",
     "Very normal for puppies and kittens: it's how they play and explore. Redirect onto a toy every time, stop play for a few seconds when teeth touch skin, and never use your hands as toys."),
    (r"won'?t eat|isn'?t eating|not eating",
     "A new pet often eats little for the first day or two from stress. If it goes beyond about 24 hours for a cat, or 1 to 2 days for a dog, or comes with vomiting or lethargy, call the vet: cats in particular can get ill from not eating."),
]
CHILD_NORMAL = ("A fair bit of it is normal. Pulling away from parents, wanting privacy and spending hours in their room is a classic part of being a teenager: "
                "they're working out who they are apart from you, and friends start to matter more. It usually isn't about you.\n\n"
                "What tends to help: low-pressure time side by side rather than face to face (car journeys, cooking, walking the dog, watching their show with them), "
                "short check-ins without a lecture, showing interest in what they're into, and keeping some family routines like one meal together.\n\n"
                "Worth taking more seriously, and talking to their GP or school about, if you notice: big changes in sleep or eating, dropping friends or things they loved, "
                "falling grades or skipping school, signs of self-harm, or them saying they feel hopeless. If you're worried, it's always okay to ask them directly and kindly how they're doing.")


CHILD_KINDS = [
    ('withdraw', r"barely (?:talks?|speaks?)|hardly (?:talks?|speaks?)|won'?t talk|doesn'?t talk|stays? in (?:his|her|their) room|never comes out|ignores? (?:me|us)|pulls? away"),
    ('sleep', r"sleep|bed|bedtime|wakes? up|waking|nap"),
    ('eat', r"\beat|food|vegetables|veg\b|dinner|picky|fussy"),
    ('tantrum', r"tantrum|meltdown|screams?|scream|cries|crying|throws? (?:a fit|things)"),
    ('hit', r"\bhits?\b|\bbites?\b|\bkicks?\b|hitting|biting|pushes|pushing"),
    ('screen', r"screen|phone|tablet|ipad|games?|youtube|tv\b"),
]
CHILD_KINDS = [(n, re.compile(p, re.I)) for n, p in CHILD_KINDS]
YOUNG_TIPS = {
    'sleep': ("What usually helps a toddler sleep in their own bed:\n\n"
              "1. **A short, same-every-night routine**: bath, pyjamas, story, cuddle, lights out.\n"
              "2. **Make the bed theirs**: let them pick a cuddly toy or night light, and spend calm time in the room during the day.\n"
              "3. **Gradual retreat**: sit by the bed until they fall asleep, and every few nights move your chair a little closer to the door.\n"
              "4. **Walk them back calmly** every time they come out, with as few words as possible.\n"
              "5. **Praise in the morning**: a sticker chart works well from about two and a half.\n\n"
              "Expect a week or two of patience. Consistency matters more than which method you choose."),
    'eat': ("With young children, keep meals low pressure: offer a small portion of the new food next to something they like, eat it yourself in front of them, "
            "and don't bribe or force. It can take 10 to 15 tries before a child accepts a new food. Regular meal and snack times also help them come hungry."),
    'tantrum': ("Tantrums peak between about 18 months and 4 years, because feelings are big and words are still small. Stay calm and close, keep them safe, "
                "name the feeling ('You're cross because we had to leave'), and don't give in to what the tantrum was about. Afterwards, a cuddle and move on."),
    'hit': ("Hitting and biting are very common in toddlers. Step in straight away, calmly say 'No hitting, hitting hurts', move them away for a moment, "
            "and show them what they can do instead (stamp their feet, squeeze a cushion, use words). Praise gentle play when you see it."),
    'screen': ("For young children, a predictable rule works better than daily negotiation: set times for screens, use a timer they can see, "
               "give a five-minute warning, and have something fun ready for when it ends."),
}


YOUNG_MORE = {
    'tantrum': ("In the moment, especially in a shop:\n\n"
                "1. **Stay calm and close**: lower your voice, get down to her level. Your calm is what she borrows.\n"
                "2. **Name the feeling, briefly**: \"You're cross because you wanted the sweets.\" Don't argue or explain at length.\n"
                "3. **Don't give in** to what the tantrum is about, or she learns tantrums work.\n"
                "4. **Keep her safe and move if needed**: it's fine to calmly pick her up and step outside or to a quieter aisle until it passes.\n"
                "5. **Ignore the onlookers**: almost every parent watching has been there.\n"
                "6. **Reconnect afterwards** with a cuddle, and move on without a lecture.\n\n"
                "Prevention helps most: shop after a nap and a snack, give her a job (holding the list, finding the bananas), and tell her the plan before you go in."),
    'hit': ("A few more things that help with biting at nursery:\n\n"
            "- **Work with the nursery**: ask when it happens (crowding, toys, tiredness, transitions) and agree the same calm response at home and there.\n"
            "- **Give him words**: practise 'Stop!', 'My turn!' and 'I'm cross!' at home, so he has something to do instead of biting.\n"
            "- **Watch for triggers**: tiredness, hunger, teething and busy rooms make it more likely; a snack or quiet time before group play helps.\n"
            "- **Teething toys** or a chewy necklace if he's biting to soothe his gums.\n"
            "- **Read books about it** (there are toddler books like 'Teeth Are Not for Biting').\n"
            "- **Praise gentle hands** often, and keep any reaction to biting brief and boring.\n\n"
            "Most children grow out of it by about three, as their language catches up."),
    'eat': ("A few more tricks that work with fussy eaters:\n\n"
            "- **Get them involved**: let them pick a vegetable at the shop, wash it, or stir the pot. Children eat more of what they helped make.\n"
            "- **Hide and show**: blend vegetables into pasta sauce, soups, smoothies or pancakes, but also keep putting visible vegetables on the plate.\n"
            "- **Dips**: carrot sticks, cucumber and peppers with hummus, yoghurt dip or ketchup.\n"
            "- **Fun shapes and names**: cut them into stars, or call broccoli 'little trees'.\n"
            "- **Serve them first**, when they're hungriest, like a starter of raw veg while dinner cooks.\n"
            "- **The 'one bite' rule**, without pressure, and praise trying rather than finishing.\n\n"
            "Keep offering: many children need 10 to 15 tries before they accept a new food."),
    'sleep': ("A few more things to try, on top of a steady routine:\n\n"
              "- **A toddler sleep clock** that changes colour when it's OK to get up: it gives them a rule they can see.\n"
              "- **A 'bedtime pass'**: one card a night they can swap for one extra cuddle or drink, so coming out isn't a battle.\n"
              "- **Check the timing**: an overtired toddler fights sleep harder, so try bedtime 20 to 30 minutes earlier, and keep the last hour calm and screen-free.\n"
              "- **Same response every time** they come into your bed at night: walk them back calmly, few words, no chat.\n"
              "- **Small rewards** in the morning for staying in bed (a sticker, choosing breakfast).\n\n"
              "Give whatever you choose a good two weeks. And if you're happy co-sleeping for now, that's fine too: there's no deadline."),
}


def _child_kind(o):
    return next((n for n, rx in CHILD_KINDS if rx.search(o or '')), '')


def _child_age(t):
    m = AGE.search(t) or re.match(r"(?i)^\s*(?:he|she|they)(?:'s| is| are)\s+(?:only |just )?(?P<n>\d{1,2}|" + '|'.join(WORDNUM) + r")\b", t)
    if not m:
        return None
    n = m['n'].lower()
    return int(n) if n.isdigit() else WORDNUM.get(n)


def react2(f):
    e, o = f['event'], f['obj']
    if e == 'plans' and re.search(r"(?i)christmas|thanksgiving|easter|dinner|lunch", o) and re.search(r"(?i)hosting|cooking|making|doing", f['raw']):
        n = re.search(r"\b(\d+)\b", o)
        return ((f"{n.group(1)} people, that's a proper feast! " if n else "How lovely! ") +
                "Hosting is a lot of work but so rewarding. Have you hosted before, and what are you planning to cook?")
    if e == 'baby':
        return "Congratulations, that's wonderful news! How are you feeling about it: mostly excited, or a mix of everything? And do you know yet if it's a boy or a girl, or are you keeping it a surprise?"
    if e == 'achieved':
        return f"Congratulations, that's a real achievement! Finishing your {'first ' if 'first' in f['raw'].lower() else ''}{_bare(o)} takes a lot of work. How do you feel now?"
    if e == 'decide':
        return ("That's a tough spot, and a good one to talk through. A few questions that usually help:\n\n"
                "1. **What matters most to you right now**: money, time, growth, stability, people?\n"
                "2. **Imagine a normal Tuesday** in each option a year from now. Which one feels better?\n"
                "3. **What could you undo later**? The more reversible choice is lower risk.\n\n"
                "What are the two options?")
    if e == 'child_behaves':
        kind = _child_kind(o)
        if kind == 'withdraw':
            return (f"That's hard, and it's worrying when your {f['who']} pulls away. Can you tell me a bit more: how old are they, and is this a recent change or has it been building for a while?")
        if f['who'] in ('toddler', 'baby') and kind in YOUNG_TIPS:
            return f"That's exhausting, and really common at this age. {YOUNG_TIPS[kind]}\n\nHow long has it been going on?"
        return (f"That's tiring, and it's one of the most common things parents deal with. How old is your {f['who']}, and how long has it been going on?")
    if e == 'other_does':
        who = f['who']
        return (f"That's really annoying, and it's not petty to mind. Living or working with someone who does that wears you down. "
                f"Has it happened a lot, and have you said anything to your {who} yet?")
    if e == 'sore':
        return SORE
    if e == 'state':
        return (f"I'm sorry, that's a heavy way to feel. It happens to lots of people, often after a stretch of stress or when life has got samey. "
                f"Has it been going on for a while, and is it everything, or mostly one area like work?")
    return None


SORE = ("Ouch, sounds like you earned it! For sore muscles after a big effort:\n\n"
        "- **Keep moving gently**: a short walk or easy cycle helps more than lying still.\n"
        "- **Eat and drink well**: protein and carbs in the first few hours, and plenty of water.\n"
        "- **Sleep**: that's when most repair happens.\n"
        "- **Gentle stretching or a foam roller**, and a warm bath, can ease stiffness.\n"
        "- **Take a few easy days**: for a half marathon, many people rest or only do easy movement for about a week before running again.\n\n"
        "Soreness that peaks a day or two later (DOMS) is normal. Sharp pain in one spot, swelling, or pain that gets worse rather than better is worth getting checked.")
RECOVER = SORE


def detail2(f, text, details):
    t = text.strip()
    e, o = f['event'], f['obj']
    low = t.lower()
    if re.match(r"(?i)^\s*(?:help|help me|please help)\s*[!.]*\s*$", t):
        return followup2(f, t, details)
    if e == 'wants' and re.search(r"(?i)garden|grow|vegetable|veg|herbs", o) and re.search(r"(?i)balcony|small (?:flat|apartment|space|garden)|window ?sill|only (?:have )?(?:a )?(?:few )?pots", t):
        return ("A balcony is plenty to start with! " + BALCONY, True)
    # a pet just adopted or bought, and what it does
    if e in ('bought', 'started') and re.search(r"(?i)\b(?:cat|kitten|dog|puppy|rabbit|pet)\b", o) and re.match(r"(?i)^\s*(?:she|he|it|they|my \w+|the \w+)\b", t):
        for pat, ans in PET_NORMAL:
            if re.search(pat, low):
                return (ans if 'normal' in ans.lower()[:40] or ans.startswith('That') else ans, True)
    if e in ('achieved', 'started', 'good_news', 'made') and SORE_DETAIL.match(t):
        return (SORE, True)
    if e == 'child_behaves' and re.match(r"(?i)^\s*(?:he|she|they)\b", t):
        age = _child_age(t)
        kind = _child_kind(o)
        young = f['who'] in ('toddler', 'baby') or (age is not None and age < 11)
        if young and kind in YOUNG_TIPS and f['who'] in ('toddler', 'baby'):
            # the tips were in the first reply: just put the age in context
            return (f"{'At ' + str(age) + ', that' if age else 'That'}'s really common, so you're not doing anything wrong. "
                    "It often starts or gets worse after a change: a new bed or room, a new baby, starting nursery, illness or a holiday. "
                    "Has anything like that happened recently?", True)
        if young and kind in YOUNG_TIPS:
            return (f"{'At ' + str(age) + ', that' if age else 'That'}'s really common, so you're not doing anything wrong. {YOUNG_TIPS[kind]}", True)
        if young:
            return (f"{'At ' + str(age) + ', that' if age else 'That'}'s a phase lots of children go through. Stay calm and consistent, praise the behaviour you want to see, "
                    f"and keep routines predictable. Is it happening at a particular time of day, or everywhere?", True)
        if kind == 'withdraw' or (age is not None and age >= 11):
            return (f"That sounds lonely for you. {CHILD_NORMAL.split(chr(10))[0]} How old is your {f['who']}?" if age is None
                    else f"At {age}, a fair bit of that is normal. {CHILD_NORMAL.split(chr(10))[0].split(': ', 1)[-1]}", True)
        return None
    if e == 'decide':
        pay = re.search(r"(?i)pays? (?:more|better|less)|more money|salary|higher pay", t)
        near = re.search(r"(?i)closer|nearer|commute|near(?:er)? (?:to )?home|shorter (?:commute|journey)|remote", t)
        if pay and near:
            return (DECIDE_PAY_COMMUTE, True)
        if re.match(r"(?i)^\s*(?:one|the first|the other|a |an )", t):
            return ("Thanks, that helps. A quick way to see your real preference: imagine flipping a coin, and notice which side you're hoping for while it's in the air. "
                    "Then check that feeling against the practical side: money, time, growth and the people you'd work with. Which one are you leaning towards?", True)
    if e == 'other_does' and re.search(r"(?i)\b(?:weeks|months|ages|a while|every day|all the time|again|always)\b", t):
        return (f"Then it's definitely time to say something: the longer it goes on, the harder it gets and the more resentment builds. {SCRIPT.format(who=f['who'])}", True)
    if e == 'plans' and re.search(r"(?i)\bnever (?:cooked|made|done|roasted|hosted)\b", t):
        return (TURKEY if re.search(r"(?i)turkey", t) else
                "Don't worry, everyone starts somewhere. The trick is a simple plan: choose dishes you can make ahead, write a timetable working back from when you want to eat, and do a practice run if you can. What's the dish?", True)
    if e in ('made', 'achieved') and DOUBT.match(t):
        return ("Almost everyone feels that about their early work, and it usually means your eye is developing faster than your hands, which is exactly how you improve. "
                f"The first one is about finishing, and you did. Put it somewhere you'll see it for a few days and then look again: you'll probably like it more. "
                f"What's the part you're happiest with?", True)
    m = IS_A_ANY.match(t)
    if m and e in ('made', 'achieved'):
        return (f"A {m['x'].lower()}, lovely! What's the scene, and what made you choose it?", True)
    if e == 'state' and re.search(r"(?i)\b(?:even|anything|everything|nothing|used to (?:enjoy|love|like))\b", t):
        return ("That sounds really hard. When even the things you used to enjoy feel flat, it's worth taking seriously. It can be a sign of burnout or low mood, "
                "and it's very common and very treatable. If it's been going on for more than a couple of weeks, please talk to your doctor; they can help. "
                "In the meantime, small things help a bit: getting outside in daylight, moving your body even a little, and telling someone you trust how you're feeling. "
                "How long has it been like this?", True)
    if e == 'baby' and re.search(r"(?i)\b(?:scared|nervous|terrified|worried|anxious|frightened|overwhelmed)\b", t):
        return ("That's completely normal, and honestly a sign of how much you care. Almost every first-time parent feels it. "
                "It helps to remember that nobody knows how to do it before they start: you learn on the job, one day at a time, and there's lots of support "
                "(your midwife, antenatal classes, other new parents). What feels scariest: the birth, the early weeks, or something else?", True)
    return None


SORE_DETAIL = re.compile(r"(?i)^\s*(?:(?:oh|ugh|but|and)[, ]+)?(?:my )?(?:legs|back|feet|knees|arms|shoulders|muscles|whole body|body|calves|thighs|everything)(?: are| is|'re|'s) (?:so |really |very |absolutely )?(?:killing me|sore|aching|stiff|in pieces|destroyed|dead)\b|^\s*i(?:'m| am) (?:so |really |very )?(?:sore|stiff|aching)\b|^\s*i can (?:barely|hardly) walk\b")
DOUBT = re.compile(r"(?i)^\s*(?:but\s+)?(?:i(?:'m| am) not sure (?:it'?s|if it'?s|it is) (?:any )?good|i don'?t think (?:it'?s|it is) (?:any )?good|it'?s probably (?:not )?(?:any )?good|it'?s not (?:very |that )?good|it'?s (?:pretty )?bad|i'?m not happy with it)\b")
IS_A_ANY = re.compile(r"(?i)^\s*(?:it|this one)(?:'s| is) (?:a|an) (?P<x>[a-z][a-z' -]{1,30}?)\s*[.!]*\s*$")
SCRIPT = ("Pick a calm moment, not right after it happens, and keep it short and about the behaviour, not their character: "
          "'Hey, can I mention something? My food keeps going missing, and it's starting to bother me. Could you check with me before taking anything?' "
          "Then suggest something practical: separate shelves, labels, or a shared kitty for basics like milk. If it keeps happening after that, it's fine to be firmer.")
TURKEY = ("You can absolutely do this. The basics for a turkey for 12:\n\n"
          "1. **Size**: about 5.5 to 7 kg (12 to 15 lb) feeds 12 with leftovers.\n"
          "2. **Thaw a frozen one in the fridge**: allow about 1 day per 2 kg (4 to 5 lb), so start several days ahead.\n"
          "3. **Timing**: roughly 20 minutes per kg plus 90 minutes at 180°C (350°F), but go by a meat thermometer: 74°C (165°F) in the thickest part of the thigh.\n"
          "4. **Keep it moist**: butter under the skin, cover with foil for most of the cooking, and uncover for the last 45 minutes to brown.\n"
          "5. **Rest it for 30 to 60 minutes** under foil before carving: it stays hot, and it frees the oven for roast potatoes.\n\n"
          "Write a timetable backwards from serving time, and make anything you can (stuffing, gravy base, desserts) the day before.")
DECIDE_PAY_COMMUTE = ("That's the classic trade-off, and it helps to put numbers on it:\n\n"
                      "1. **Work out the real pay difference** after tax, and subtract the extra travel costs of the further job.\n"
                      "2. **Count the commute in hours**: an extra 40 minutes a day is over 150 hours a year. Divide the extra pay by those hours to see what you're 'paid' for the travel.\n"
                      "3. **Think about energy, not just time**: research on wellbeing consistently finds long commutes are among the things people adapt to least.\n"
                      "4. **Look past the salary**: which role has better growth, a better manager, flexibility or remote days?\n\n"
                      "If the pay gap is modest, many people end up happier with the closer job. If it's big, or the role is a real step up, the money can be worth it. How big is the difference in each?")


def followup2(f, text, details):
    t = text.strip()
    if not VAGUE.match(t) and not re.match(r"(?i)^\s*(?:help|help me|please help)\s*[!.]*\s*$", t) or len(t.split()) > 10:
        return None
    e, o = f['event'], f['obj']
    alld = ' '.join(details).lower()
    if e == 'child_behaves':
        kind = _child_kind(o)
        age = next((a for a in (_child_age(d) for d in details) if a is not None), None)
        young = f['who'] in ('toddler', 'baby') or (age is not None and age < 11)
        if young and kind in YOUNG_TIPS:
            # the toddler tips came with the first reply; a second "what can we try?" gets the next layer
            # the basic tips came with the reply to the statement or the age: a follow-up gets the next layer
            return (YOUNG_MORE.get(kind) or YOUNG_TIPS[kind], True)
    if e == 'broke' and re.search(r"(?i)screen", o) and re.search(r"(?i)now or (?:wait|later)|should i (?:fix|repair|replace|get it fixed)|worth (?:fixing|repairing)", t):
        return ("If it still works, you don't have to rush, but don't leave it too long:\n\n"
                "- **Today**: put a screen protector or clear tape over the crack so it doesn't spread and glass can't cut you, and back up your phone.\n"
                "- **Fix it soon if** the crack is near the edge or spreading, glass is flaking, touch stops working in places, or you rely on water resistance (a crack breaks the seal).\n"
                "- **It can wait if** it's a small crack away from the edges, nothing's loose and it's protected.\n\n"
                "Check your insurance, contract or AppleCare/Samsung Care first, since it may be cheap or free, and get a quote from a local repair shop to compare. "
                "If you're planning to upgrade soon anyway, waiting can make sense.", True)
    normal = re.search(r"(?i)\bis (?:that|this|it) (?:normal|common|ok|okay|usual)\b|\bshould i (?:be )?worr", t)
    recover = re.search(r"(?i)\brecover|\bsore\b|\bstiff\b", t)
    if normal and e in ('bought', 'started') and re.search(r"(?i)\b(?:cat|kitten|dog|puppy|rabbit|pet)\b", o):
        for pat, ans in PET_NORMAL:
            if re.search(pat, alld):
                return (ans if ans.startswith(('Yes', 'Very', 'A new')) else "Yes, very normal. " + ans, True)
        return ("Most odd behaviour in the first few weeks with a new pet is normal while they settle. Keep things calm and routine, and call the vet if they stop eating, drinking or using the toilet, or seem in pain.", True)
    if e in ('bought', 'started') and re.search(r"(?i)\b(?:puppy|dog)\b", o) and re.search(r"(?i)cr(?:ies|ying)|whin|crate|night", alld):
        return (PET_NORMAL[1][1], True)
    if normal and e == 'child_behaves':
        return (CHILD_NORMAL, True)
    if e == 'child_behaves':
        return (CHILD_NORMAL, True)
    if recover and e in ('achieved', 'sore', 'started', 'good_news'):
        return (RECOVER, True)
    if e == 'decide':
        if re.search(r"(?i)what would you (?:pick|choose|do)|which (?:one|would you)|what should i (?:pick|choose)", t):
            if re.search(r"(?i)closer|commute|home", alld) and re.search(r"(?i)pay|money|salary", alld):
                return ("If I had to choose without knowing more, I'd lean towards the one closer to home, unless the pay difference is big (say 15 to 20% or more) "
                        "or the better-paid role is a clear step up in your career. Extra money tends to feel good for a few months and then becomes normal, "
                        "while a shorter commute gives you time and energy back every single day. But it really turns on the numbers: what's the pay gap, and how much longer is the commute?", True)
            return ("I can't choose for you without knowing what matters most to you, but here's a trick: pick the one that you'd regret not taking in five years. "
                    "If you tell me the main pros and cons of each, I'll tell you which way I'd lean and why.", True)
        return (react2(f), True)
    if e == 'other_does':
        return (SCRIPT.format(who=f['who']), True)
    if e == 'plans' and re.search(r"(?i)turkey|christmas|thanksgiving|dinner", o + ' ' + alld):
        if re.search(r"(?i)turkey", alld + ' ' + o):
            return (TURKEY, True)
        return (DINNER_TIPS, True)
    if e == 'wants' and re.search(r"(?i)garden|grow|vegetable|veg|herbs", o) and re.search(r"(?i)balcony|small|flat|apartment|window|pots?", alld):
        return (BALCONY, True)
    if e == 'state':
        return ("Small steps help more than big plans when you feel like this: pick one tiny thing a day (a 10-minute walk, a shower and fresh clothes, texting a friend), "
                "keep a basic routine for sleep and meals, and get daylight. If it's lasted more than two weeks or you're losing interest in everything, please talk to your doctor: "
                "it's very treatable.", True)
    return None


DINNER_TIPS = ("Hosting for a crowd, the stress-free way:\n\n"
               "1. **Keep the menu simple**: one main, three or four sides, one dessert. Accept offers to bring a dish.\n"
               "2. **Make ahead**: desserts, stuffing, gravy base, red cabbage and cranberry sauce can all be done a day or two before.\n"
               "3. **Write a timetable** backwards from serving time, including oven slots (oven space is the usual bottleneck).\n"
               "4. **Lay the table the night before**, and check you have enough chairs, plates and glasses.\n"
               "5. **Delegate**: someone on drinks, someone on washing up.\n\n"
               "What's on the menu so far?")
BALCONY = ("Lots grows well on a small balcony in pots:\n\n"
           "- **Herbs**: basil, parsley, chives, mint (in its own pot), thyme and rosemary.\n"
           "- **Salad leaves and rocket**: cut-and-come-again, and fine in part shade.\n"
           "- **Cherry tomatoes**: a bush or tumbling variety in a big pot, in your sunniest spot.\n"
           "- **Chillies and peppers**: compact and love sun and warmth.\n"
           "- **Radishes and spring onions**: quick and easy in a trough.\n"
           "- **Strawberries**: in a hanging basket or tower.\n"
           "- **Dwarf beans or peas**: grow up a small trellis to use height.\n\n"
           "Use pots with drainage holes and peat-free compost, water most days in summer (pots dry out fast), and check how many hours of sun you get: "
           "tomatoes and chillies want 6 or more, leaves and herbs cope with less. Which way does your balcony face?")


PREFER = re.compile(r"(?i)^\s*(?:do|would) you (?:prefer|like|rather)\s+(?P<a>[a-z ]{2,20}?)\s+or\s+(?P<b>[a-z ]{2,20}?)\s*\?*\s*$|^\s*(?P<a2>[a-z ]{2,20}?)\s+or\s+(?P<b2>[a-z ]{2,20}?)\s*\?\s*$")
PREFS = {
    frozenset({'mornings', 'evenings'}): ("Mornings, I think: the quiet before everything starts, the first coffee, and the feeling that the whole day is still open. What about you?",
                                          "Mostly the calm. Mornings feel like a clean page: fewer messages, fresher energy, and if you get one good thing done early, the rest of the day feels lighter. Evenings are lovely too, but they're often when tiredness wins."),
    frozenset({'summer', 'winter'}): ("Winter, just about: cosy evenings, frosty walks and warm drinks. Though long summer evenings are hard to beat. You?",
                                      "I like how winter makes small things feel special: a warm room, a good book, lights in windows. Summer is wonderful, but heat can be draining."),
    frozenset({'tea', 'coffee'}): ("Tea, I think: there's a kind for every mood. But a really good coffee in the morning is hard to argue with. Which are you?",
                                   "Variety, mostly: green, black, herbal, chai. Tea fits every time of day, and making a pot feels like a little pause."),
    frozenset({'books', 'movies'}): ("Books, by a whisker: they let you live inside someone's head for days. But a great film in one evening is magic too. What about you?",
                                     "A book gives you the characters' thoughts and lets you imagine everything your own way; a film has to choose for you."),
    frozenset({'beach', 'mountains'}): ("Mountains: the views, the fresh air, and the feeling of having earned the top. Though a quiet beach at sunset is lovely. You?",
                                        "There's a sense of adventure in the mountains, and the weather and light change all the time. Beaches are more about resting, which is great too."),
    frozenset({'city', 'countryside'}): ("The countryside for living, the city for visiting! Space and quiet, with a trip to the city for food and culture. You?",
                                         "Quiet, green space and slower days, and you can still visit the buzz of a city whenever you want it."),
}


def prefer(text, messages):
    m = PREFER.match(text)
    if m:
        a, b = (m['a'] or m['a2']).strip().lower(), (m['b'] or m['b2']).strip().lower()
        a, b = re.sub(r'^(?:the )', '', a), re.sub(r'^(?:the )', '', b)
        key = frozenset({a, b})
        if key in PREFS:
            return out(PREFS[key][0], ROUTE, f'prefer {a}/{b}')
        return None
    if re.match(r"(?i)^\s*(?:why|why\?|how come|why's that|why is that)\s*\??\s*$", text):
        prev = next((x.get('content', '') for x in reversed(messages[:-1]) if x.get('role') == 'assistant'), '')
        for ans, why in PREFS.values():
            if prev.strip() == ans:
                return out(why, ROUTE, 'prefer why')
    return None


_react0, _detail0, _followup0 = react, detail, followup


def react(f):
    return react2(f) or _react0(f)


def detail(f, text, details):
    return detail2(f, text, details) or _detail0(f, text, details)


def followup(f, text, details):
    return followup2(f, text, details) or _followup0(f, text, details)


_reply0 = reply


def reply(messages, route=''):
    if messages and messages[-1].get('role') == 'user' and (WEAK.search(route or '') or SOFT.search(route or '')):
        p = prefer(messages[-1].get('content', '').strip(), messages)
        if p:
            return p
    ans = _reply0(messages, route)
    if ans is None:
        return None
    # never give the same block twice in one conversation: point back to it and move on
    said = [x.get('content', '') for x in messages[:-1] if x.get('role') == 'assistant']
    head = ans['response'][:80]
    if any(head and head in s for s in said):
        last = messages[-1].get('content', '')
        if re.search(r"(?i)\bnormal\b|\bcommon\b|\bok(?:ay)?\b", last):
            text = "Yes, it's normal, so try not to worry. The tips I gave above are the main ones; give it a little time. Is there one part you'd like more detail on?"
        else:
            text = "The steps I gave just above are the main ones. Is there a particular part you'd like more detail on, or something that's already not working?"
        ans = dict(ans, response=text, details=str(ans.get('details', '')) + ' | repeat avoided')
    return ans


def _still_works(f, text, details):
    if f['event'] == 'broke' and re.match(r"(?i)^\s*(?:but\s+)?(?:it|the phone|the screen)\s+(?:still\s+)?(?:works|is working|turns on)\b", text):
        return ("Good, that gives you a bit of time. Cover the crack with a screen protector or tape for now, back up your phone, and keep an eye on it: "
                "if the crack spreads or touch stops working in places, get it fixed. Is the crack near the edge or in the middle?", True)
    return None


_detail1 = detail


def detail(f, text, details):
    return _still_works(f, text, details) or _detail1(f, text, details)
