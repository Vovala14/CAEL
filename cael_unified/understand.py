"""Understand the conversation before answering it: who has the problem, at what stage of life, what area of life it is
in, and what it is about. Cards (cards.py) are only used when they fit this understanding, so a single keyword can't
pull in the wrong advice ("flexible working" is not stretching, an elderly dog's accidents are not puppy training,
"my boyfriend wants us to move in together" is not about dating apps).

Everything here is read from the user's own words with fixed tables; no model, no learning.
"""
import re
from functools import lru_cache

STOP = set('''a an the and or but if so to of in on at for with about from by as into onto over under than then there here this that
these those it its it's is are was were be been being am do does did done have has had having i i'm i've i'd me my mine we
we're we've our us you your he him his she her they them their what which who whom whose when where why how can could
should would will shall may might must not no yes just really very quite so too also still even ever never always any some
all each every more most much many lot lots bit get got gets getting go goes going went make makes made keep keeps kept
want wants wanted need needs needed like likes thing things way ways one ones time times day days week weeks month months
year years old new good bad sure know think thought feel felt tell told say said ask asked started start starting
become became now today tonight tomorrow yesterday recently lately'''.split())

# who the conversation is about
WHO = [
    ('pet', r"\b(?:my|our|the) (?:\w+ )?(?:dog|dogs|puppy|pup|cat|cats|kitten|rabbit|hamster|guinea pig|parrot|budgie|tortoise|horse|fish)\b"),
    ('baby', r"\b(?:baby|babies|newborn|infant|\d{1,2}[- ](?:week|month)[- ]old)\b"),
    ('teen', r"\b(?:teen\w*|1[3-9][- ]years?[- ]old|(?:he|she)(?:'s| is) 1[3-9]|(?:son|daughter|boy|girl) is 1[3-9]|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen)\b"),
    ('child', r"\b(?:toddler|son|daughter|kids?|children|child|boy|girl|grandson|granddaughter|nephew|niece|(?:[2-9]|1[0-2])[- ]year[- ]old)\b"),
    ('elder', r"\b(?:grandmother|grandfather|grandma|gran|nan|grandad|grandpa|elderly|my (?:mum|mom|dad|mother|father|parents)|in-laws?|aged (?:7|8|9)\d)\b"),
    ('partner', r"\b(?:my (?:partner|husband|wife|boyfriend|girlfriend|fianc\w*|spouse|other half)|we'?ve been (?:dating|together|married))\b"),
    ('work', r"\b(?:my (?:boss|manager|colleague|coworker|team|employer)|at work|my job)\b"),
    ('neighbour', r"\b(?:my |our |the )?neighbou?rs?'?s?\b"),
    ('friend', r"\b(?:my (?:best )?friends?|a friend)\b"),
]

PET_OLD = re.compile(r"(?i)\b(?:(?<!weeks )(?<!months )(?<!week )(?<!month )old|elderly|senior|getting on|ageing|aging|(?:1[0-9]|9)[- ]?(?:years? old|yo)|"
                     r"(?:he|she)(?:'s| is) (?:1[0-9]|9)(?![- ]?(?:weeks?|months?)))\b")   # "he's 12 weeks old" is a puppy
PET_YOUNG = re.compile(r"(?i)\b(?:puppy|pup|kitten|\d{1,2}[- ](?:week|month)[- ]old|young dog|young cat)\b")

# areas of life, voted on by every turn (the first turn counts more)
AREAS = {
    'work': r"\b(?:job|jobs|work|working|boss|manager|colleagues?|coworkers?|employer|employee|office|career|salary|pay rise|"
            r"redundan\w*|interview|promotion|contract|hours|shift|notice|resign\w*|hr|flexible working|part[- ]time|full[- ]time|"
            r"team|client|freelanc\w*|business|workplace)\b",
    'child': r"\b(?:son|daughter|kids?|children|child|toddler|baby|teen\w*|school|nursery|homework|parenting|discipline|tantrum\w*|"
             r"sleepover|playground|classmates?)\b",
    'pet': r"\b(?:dog|dogs|puppy|cat|cats|kitten|pet|pets|vet|rabbit|hamster|fish tank|litter|lead|leash|walkies)\b",
    'health': r"\b(?:pain|ache\w*|hurt\w*|sore|sick|ill|illness|doctor|gp|symptoms?|headaches?|sleep\w*|tired|anxi\w*|"
              r"depress\w*|stress\w*|medication|diet|weight|blood|skin|rash|fever|cough|infection|injur\w*|burn\w*|memory|"
              r"forget\w*|dizzy|pregnan\w*|period|teeth|tooth|eyes?)\b",
    'people': r"\b(?:friend\w*|partner|boyfriend|girlfriend|husband|wife|relationship|dating|married|wedding|family|sister|"
              r"brother|mum|mom|dad|parents|in-laws?|neighbou?rs?|lonely|argu\w*|move in together|break ?up|divorce)\b",
    'home': r"\b(?:house|home(?! (?:remed\w*|treatments?|cures?|tests?|kits?))|flat|apartment|kitchen|bathroom|bedroom|sink|toilet|boiler|heating|radiator|roof|damp|mould|"
            r"leak\w*|landlord|rent|tenant|neighbou?rs?|diy|wall|floor|window|door|garden|appliance|washing machine|fridge|"
            r"oven|smell\w*|clean\w*)\b",
    'money': r"\b(?:money|pay|paid|debt|loan|savings?|save|budget|bank|bills?|tax|pension|mortgage|credit|afford|cost|price|"
             r"refund|insurance|guarantor|invest\w*)\b",
    'car': r"\b(?:car|van|engine|tyres?|brakes?|mot|garage|driv\w*|petrol|diesel|motorway)\b",
    'tech': r"\b(?:laptop|computer|pc|phone|iphone|android|app|apps|wifi|internet|email|printer|password|fan|screen|"
            r"software|update|windows|mac)\b",
    'food': r"\b(?:cook\w*|bak\w*|recipe|food|eat\w*|meal\w*|dinner|lunch|bread|cake|sugar|coffee|tea|kitchen|fridge|"
            r"vegetarian|vegan)\b",
    'travel': r"\b(?:travel\w*|trip|holiday|flight|airport|hotel|abroad|visa|passport|road trip|route|tour\w*)\b",
    'fitness': r"\b(?:gym|exercise|workout|running|run|fitness|muscle|stretch\w*|yoga|training|push-?ups?|weights)\b",
    'learning': r"\b(?:learn\w*|study\w*|students?|course|university|uni|college|exam\w*|hobby|podcast|class|lesson\w*|vocab\w*|grammar|"
                r"french|spanish|german|italian|japanese|mandarin|revis\w*)\b",
}
# a wider everyday lexicon per area: weaker evidence (half a vote) that still lets CAEL tell what area of life an unseen
# question is about, so an area-level answer can be given when no specific card fits
LEXICON = {
    'health': r"\b(?:migraine|stomach|tummy|chest|throat|ears?|nose|knees?|neck|shoulders?|ankles?|wrists?|foot|feet|legs?|arms?|"
              r"hips?|skin|spots|acne|itch\w*|swollen|swelling|lumps?|bruis\w*|bleed\w*|vomit\w*|cramps?|breath\w*|tablets|"
              r"pharmacist|hospital|nurse|appointment|menopause|flu|temperature|allerg\w*|asthma|eczema|sweat\w*|bloat\w*|"
              r"constipat\w*|vitamins?|mole|wart|cyst|sprain\w*|bitten|sting)\b",
    'child': r"\b(?:newborn|nappy|nappies|potty|teething|reception|pupil|teacher|siblings?|stepson|stepdaughter|grandchild\w*|"
             r"twins|preschool|playdate|bedtime|pocket money)\b",
    'pet': r"\b(?:guinea pig|budgie|parrot|tortoise|horse|aquarium|fish|groom\w*|fleas|worming|kennel|cattery|litter tray)\b",
    'home': r"\b(?:ceiling|carpet|sofa|curtains|blinds|shed|fence|loft|attic|gutters?|pipes?|taps?|plumber|electrician|builder|"
            r"tradesman|paint\w*|decorat\w*|wallpaper|furniture|mattress|lights?|sockets?|fuse|spiders|mice|wasps|ants|"
            r"clutter\w*|storage|stairs|doorbell|lock|keys|neighbourhood|garage door|dishwasher|microwave|hoover|vacuum|"
            r"stain\w*|laundry|washing|limescale|grime|grease|dust\w*|bleach|lawn|grass|plants?|flowers?|hedge|trees?|"
            r"shrubs?|roses?|weeds?|seeds?|pots|compost|herbs?|soil|pond|allotment|greenhouse|mow\w*|wood|wooden|drill\w*|"
            r"screws?|glue|sand\w*|varnish\w*|plaster\w*|drywall|studs?|tiles?|tiling|grout|joists?|beams?|bevel|saw|"
            r"chisel|clamp\w*|hooks?|brackets?|shelves|shelf|mount\w*|clay|kiln|resin|epoxy)\b",
    'food': r"\b(?:recipe|ingredients|chicken|rice|pasta|potato\w*|soup|eggs?|leftovers|freezer|portions?|snacks?|sauce|"
            r"curry|roast|steak|vegetables|veg|fruit|breakfast|takeaway|gluten|dairy)\b",
    'money': r"\b(?:spend\w*|salary|wages|account|overdraft|council tax|benefits|universal credit|invest\w*|fees?|bill|"
             r"expensive|cheap\w*|scam\w*|fraud|refund)\b",
    'work': r"\b(?:meetings?|deadlines?|rota|probation|cv|resume|employer|colleague|staff|zoom|networking|maternity|"
            r"redundancy|tribunal|appraisal|overtime)\b",
    'people': r"\b(?:friendship|marriage|ex|stepmum|stepdad|in-law\w*|funeral|apologi[sz]\w*|row|fell out|date|propos\w*|"
              r"boundaries|grandma|grandad|nan|cousin|aunt|uncle)\b",
    'car': r"\b(?:windscreen|clutch|gearbox|parking|park|dashboard|mot|exhaust|steering|headlights?|reversing|motorbike|"
           r"learner|driving lessons?)\b",
    'tech': r"\b(?:tablet|ipad|tv|telly|smart speaker|alexa|router|broadband|website|account|instagram|facebook|whatsapp|"
            r"tiktok|youtube|bluetooth|headphones|charger|battery|keyboard|mouse|download\w*|backup|icloud|google|terminal|"
            r"sudo|linux|ubuntu|usb|drive|files?|folders?|install\w*|settings|browser|chrome|firefox|safari|os|ios|macos|"
            r"macbook|update|notifications?|gmail|outlook|excel|word|spreadsheet|server|programs?|apps?|devices?|"
            r"ota|root\w*|maps|hangouts|messages?)\b",
    'travel': r"\b(?:airline|luggage|suitcase|airbnb|camping|train|cruise|jet lag|ferry|backpack\w*|itinerary|booking|"
              r"resort|beach|abroad)\b",
    'fitness': r"\b(?:reps|squats?|plank|stretch\w*|pilates|cycling|swim\w*|steps|marathon|5k|10k|treadmill|dumbbells?|"
               r"kettlebells?|sore muscles|personal trainer)\b",
    'learning': r"\b(?:degree|revise|revision|reading|maths|math|instrument|piano|guitar|violin|drawing|writing|essay|"
                r"dissertation|coding|code|programming|tutor|qualification\w*)\b",
}
# more everyday words per area (body parts, symptoms, rooms, fixtures, routines, roles), joined onto the lexicon above
MORE = {
    'health': r"toes?|toenails?|nails?|fingers?|thumbs?|heels?|soles?|calf|calves|thighs?|groin|hand|palm|elbow|jaw|gums?|"
              r"mouth|lips?|tongue|ulcers?|eyelids?|eyesight|vision|blurry|glasses|contact lenses|hearing|earwax|sinus\w*|"
              r"phlegm|mucus|wheez\w*|hiccups?|heartburn|indigestion|nausea|sickness|diarrh\w*|piles|haemorrhoids|"
              r"bladder|kidneys?|liver|thyroid|hormones?|verruca|warts?|blisters?|splinters?|corns?|bunions?|cuts?|grazes?|"
              r"scars?|stitches|plasters?|bandage|painkillers?|paracetamol|ibuprofen|antibiotics|prescription|dentist|"
              r"optician|physio\w*|surgery|operation|x-?ray|scan|diagnos\w*|condition|chronic|insomnia|nightmares?|"
              r"night terrors|moods?|mood swings|panic|anxious|anxiety|stressed|overwhelmed|lonely|grief|grieving|"
              r"perfectionis\w*|self-esteem|confidence|therapy|counselling|counsellor|mental health|burnout|exhausted|"
              r"fatigue|dizz\w*|faint\w*|numb\w*|tingl\w*|jabs?|vaccin\w*|flu jab|palpitations|heart rate|cholesterol",
    'child': r"toddlers?|babies|infant|dummy|pacifier|thumb|bottle|weaning|formula|cot|crib|pram|buggy|car seat|"
             r"potty|sleep training|nap|naps|tantrums?|meltdowns?|tween|teenagers?|gcses?|a-?levels|sats|secondary school|"
             r"primary school|year \d+|class|classmates|homework|parents evening|school run|childcare|childminder|"
             r"babysitter|nanny|grandkids|kid's|children's|daughter's|son's|parenting",
    'pet': r"vet\w*|paws?|claws?|fur|coat|tail|whiskers|bark\w*|meow\w*|purr\w*|growl\w*|hiss\w*|lead|harness|collar|"
           r"crate|kennel|litter|kibble|treats|chew toys?|walkies|neuter\w*|spay\w*|microchip\w*|flea\w*|ticks?|worms?|"
           r"breed|labrador|spaniel|terrier|collie|poodle|retriever|hamsters?|gerbils?|guinea pigs?|ferrets?|chickens|hens",
    'home': r"rooms?|hallway|landing|living room|lounge|bedroom|bathroom|kitchen|utility|conservatory|porch|driveway|"
            r"floorboards?|skirting|ceilings?|walls?|windows?|doors?|frames?|sills?|radiators?|boiler|thermostat|"
            r"heating|insulation|draughts?|condensation|damp|mould|leaks?|drips?|pipes?|plumbing|drains?|gutters?|"
            r"roof|tiles?|chimney|fireplace|loft|attic|cellar|basement|garage|shed|fences?|gates?|patio|decking|"
            r"doorbell|alarm|smoke alarm|carbon monoxide|electrics|wiring|sockets?|switches|bulbs?|fuse box|"
            r"appliances?|washing machine|tumble dryer|dryer|fridge|freezer|oven|hob|dishwasher|kettle|shower|bath|"
            r"toilet|sink|taps?|landlord|tenant|tenancy|lease|letting agent|mortgage|moving house|neighbou?rs?",
    'food': r"cook\w*|bak\w*|roast\w*|fry\w*|boil\w*|grill\w*|stew|casserole|bread|dough|flour|yeast|cakes?|biscuits?|"
            r"cookies?|pastry|pies?|sauces?|gravy|stock|seasoning|spices?|salt|sugar|butter|cheese|milk|yoghurt|meat|"
            r"beef|pork|lamb|mince|sausages?|fish|salmon|tuna|tofu|beans|lentils|noodles|pizza|sandwich\w*|salad|"
            r"lunchbox|packed lunch|dinner|tea time|snacks?|desserts?|leftovers|freez\w*|defrost\w*|thaw\w*|"
            r"use-?by|best before|expired|mouldy food|picky|fussy|vegetarian|vegan|diet|calories|protein|recipes?",
    'money': r"money|cash|wages?|salary|income|budget\w*|savings?|saving|isa|interest|loans?|credit|debt|overdraft|"
             r"mortgage|bills?|council tax|energy bills?|water bill|rent|bank|card|payments?|direct debit|"
             r"subscriptions?|insurance|pension|tax|refunds?|charges?|fees?|fines?|benefits|universal credit|"
             r"spending|overspend\w*|afford|price|cost|expensive|cheap\w*|bargain|scam\w*|fraud\w*",
    'work': r"jobs?|work|workplace|office|commute|commuting|boss|manager|colleagues?|coworkers?|team|staff|employer|"
            r"employee|hr|contract|hours|shifts?|rota|overtime|salary|pay rise|promotion|appraisal|annual review|"
            r"performance review|interview|cv|cover letter|application|recruiter|notice|resign\w*|redundan\w*|"
            r"probation|maternity|paternity|part[- ]time|full[- ]time|freelanc\w*|self-employed|clients?|meetings?|"
            r"deadlines?|projects?|emails|workload|toxic|micromanag\w*|cover for|career",
    'people': r"friends?|friendship|best friend|partner|boyfriend|girlfriend|husband|wife|fianc\w*|ex|relationship|"
              r"dating|date|marriage|married|wedding|divorce\w*|separat\w*|family|parents|mum|mom|dad|mother|father|"
              r"sister|brother|siblings|in-laws?|cousin|aunt|uncle|grandparents?|grandma|grandad|nan|stepkids|"
              r"stepson|stepdaughter|new partner|neighbou?rs?|housemates?|flatmates?|argu\w*|row|fell out|"
              r"apologi[sz]\w*|forgive|trust|cheat\w*|jealous\w*|lonely|invite\w*|party|birthday|funeral|"
              r"condolences|put (?:our|my) (?:dog|cat) down",
    'car': r"cars?|van|engine|tyres?|brakes?|clutch|gears?|gearbox|battery|exhaust|oil|coolant|temperature gauge|"
           r"gauge|dashboard|warning light|wipers?|windscreen|headlights?|indicators?|bonnet|boot|mot|service|"
           r"garage|mechanic|petrol|diesel|electric car|charging|parking|park|driving|driver|licence|license|"
           r"learner|lessons?|motorway|speed\w*|car insurance|breakdown|tow\w*|car windows",
    'tech': r"phones?|smartphone|iphone|android|samsung|ipad|tablet|laptop|computer|pc|mac|tv|smart tv|router|wifi|"
            r"wi-fi|internet|broadband|signal|bluetooth|headphones|earbuds|speaker|alexa|echo|doorbell|camera|"
            r"printer|scanner|apps?|email|account|password|login|log in|hacked|virus|malware|update|software|"
            r"screen|battery|charger|storage|cloud|backup|photos|offline|online|website|calls|texts|spam|"
            r"nuisance calls|whatsapp|facebook|instagram|tiktok|youtube|netflix|streaming|smart home|gadget",
    'travel': r"holiday|holidays|trip|travel\w*|flights?|airport|airline|plane|luggage|suitcase|baggage|passport|"
              r"visa|hotel|airbnb|hostel|resort|cruise|ferry|train|eurostar|coach|car hire|rental car|road trip|"
              r"abroad|overseas|travel insurance|jet lag|time difference|itinerary|sightseeing|backpack\w*|"
              r"camping|caravan|tent|euros|currency|sun cream|beach|pet passport|travel alone|solo travel",
    'fitness': r"exercis\w*|work ?out|gym|fitness|fit|unfit|running|run|jogging|5k|10k|marathon|parkrun|cycling|"
               r"bike ride|swimming|swim|front crawl|lengths|yoga|pilates|stretch\w*|flexib\w*|strength|weights|"
               r"lifting|squats?|press-?ups|push-?ups|plank|core|abs|cardio|hiit|steps|walking|hike|hiking|stitch|"
               r"sore muscles|doms|warm up|cool down|personal trainer|plateau",
    'learning': r"learn\w*|study\w*|studying|revis\w*|exams?|tests?|course|courses|online course|class|classes|"
                r"lessons?|tutor\w*|teacher|school|college|university|uni|degree|qualification|language|"
                r"vocabulary|grammar|spanish|french|german|italian|japanese|piano|guitar|instrument|music|"
                r"drawing|draw|painting|art|writing|reading|books?|typing|type faster|coding|programming|"
                r"maths|memory|memoris\w*|remember\w*|concentrat\w*|focus|skills?|hobby|hobbies",
}
for _a, _rx in MORE.items():
    LEXICON[_a] = LEXICON[_a][:-3] + '|' + _rx + r')\b'
# within home, the sub-area an area-level answer should come from
SUBAREA = {
    'garden': r"\b(?:garden\w*|lawn|grass|plants?|flowers?|hedge|trees?|shrubs?|roses?|weeds?|seeds?|compost|herbs?|soil|"
              r"pond|allotment|greenhouse|mow\w*|pots)\b",
    'cleaning': r"\b(?:clean\w*|stain\w*|laundry|wash\w*|limescale|grime|grubby|grease|greasy|dust\w*|bleach|smell\w*|"
                r"marks?|mould|hoover|vacuum|scrub\w*|polish\w*)\b",
}
# phrases whose words change meaning together: strong evidence for one area, whatever a single word suggests
# ("flexible working" is about work, not stretching; "running out of data" is about a phone, not running)
COMPOUNDS = {
    'work': r"\b(?:flexible working|working hours|working from home|part[- ]time|full[- ]time|day off|time off|sick (?:leave|pay|note)|"
            r"maternity leave|paternity leave|annual leave|notice period|pay rise|performance review|cover letter|job (?:fair|offer|hunt\w*))\b",
    'tech': r"\b(?:mobile data|running out of (?:data|storage|space)|screen time|cloud storage|battery life|phone signal)\b",
    'money': r"\b(?:running out of money|cost of living|credit card|direct debit|standing order|council tax|pocket money)\b",
    'people': r"\b(?:move in together|moving in together|cold feet|get back together|break(?:ing)? up with|fall(?:en|ing)? out with)\b",
    'home': r"\b(?:power cut|fuse box|stop ?cock|boiler pressure)\b",
    'health': r"\b(?:panic attack|heart attack|blood pressure|cold sore|sore throat|hay fever|pins and needles)\b",
}
# card areas that belong to a wider area of life
AREA_OF = {'cleaning': 'home', 'garden': 'home', 'lifestyle': 'health', 'bike': 'travel', 'law': 'money', 'learning': 'learning'}
NEAR = {'home': {'money', 'food', 'people'}, 'people': {'child', 'home', 'money', 'work'}, 'child': {'people', 'health', 'learning', 'tech'},
        'health': {'fitness', 'child', 'food', 'people'}, 'fitness': {'health'}, 'food': {'health', 'home'},
        'work': {'money', 'people', 'learning', 'child'}, 'money': {'work', 'home', 'people', 'travel', 'car', 'learning', 'child'},
        'travel': {'money', 'car'}, 'tech': {'work', 'learning', 'child', 'people'}, 'car': {'money', 'travel'}, 'pet': {'home', 'health'},
        'learning': {'work', 'child', 'tech'}}

# life stages a card's own text is written for
STAGE_WORDS = {
    'young-pet': r"\b(?:puppy|puppies|kitten|kittens)\b",
    'old-pet': r"\b(?:older (?:pets?|dogs?|cats?)|senior|elderly|old age|arthritis)\b",
    'baby': r"\b(?:baby|babies|newborn|infant|nappy|nappies|weaning)\b",
    'teen': r"\b(?:teen\w*|festival|curfew|talk honestly about alcohol)\b",
}


class Understanding:
    __slots__ = ('who', 'stage', 'areas', 'area', 'topic', 'first', 'wide_area')

    def __repr__(self):
        return f'Understanding(who={self.who}, stage={self.stage}, area={self.area}, topic={sorted(self.topic)[:6]})'


# irregular forms people use for the same thing ("the pipes froze" is about frozen pipes)
IRREGULAR = {'froze': 'freez', 'frozen': 'freez', 'freeze': 'freez', 'broke': 'break', 'broken': 'break', 'ran': 'run',
             'went': 'go', 'gone': 'go', 'bit': 'bite', 'bitten': 'bite', 'ate': 'eat', 'eaten': 'eat', 'fell': 'fall',
             'fallen': 'fall', 'threw': 'throw', 'thrown': 'throw', 'stole': 'steal', 'stolen': 'steal', 'swam': 'swim',
             'slept': 'sleep', 'lost': 'lose', 'bought': 'buy', 'kept': 'keep', 'felt': 'feel', 'hurt': 'hurt',
             'stuck': 'stick', 'stung': 'sting', 'woke': 'wake', 'woken': 'wake', 'grew': 'grow', 'grown': 'grow',
             'mice': 'mouse', 'teeth': 'tooth', 'feet': 'foot', 'children': 'child', 'kids': 'kid', 'wives': 'wife',
             'leaves': 'leaf', 'knives': 'knife', 'shelves': 'shelf', 'fewer': 'few', 'worse': 'bad', 'worst': 'bad'}


def stem(w):
    w = w.lower().strip("'")
    w = re.sub(r"'s$", '', w)
    if w in IRREGULAR:
        return IRREGULAR[w]
    for suf, rep in (('ies', 'y'), ('ing', ''), ('ed', ''), ('es', ''), ('s', '')):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[:-len(suf)] + rep
            break
    if len(w) > 4 and w.endswith('e'):
        w = w[:-1]                                     # "drain"/"drained", "freeze"/"freezing", "squeak"/"squeaks" meet
    return w


def content(text):
    return [w for w in re.findall(r"[a-z][a-z'-]+", (text or '').lower()) if w not in STOP and len(w) > 2]


@lru_cache(maxsize=256)
def _understand(turns):
    u = Understanding()
    allt = ' '.join(turns)
    u.who = next((w for w, rx in WHO if re.search(rx, allt, re.I)), 'self')
    u.stage = None
    if u.who == 'pet':
        u.stage = 'old-pet' if PET_OLD.search(allt) else 'young-pet' if PET_YOUNG.search(allt) else None
    elif u.who in ('baby', 'teen'):
        u.stage = u.who
    elif u.who == 'child':
        u.stage = 'child'
    votes = {}
    for i, t in enumerate(turns):
        for a, rx in AREAS.items():
            n = len(re.findall(rx, t, re.I))
            if n:
                votes[a] = votes.get(a, 0) + n * (1.5 if i == 0 else 1.0)
        for a, rx in COMPOUNDS.items():
            if re.search(rx, t, re.I):
                votes[a] = votes.get(a, 0) + 3.0
    u.areas = votes
    u.area = max(votes, key=votes.get) if votes else None
    # the wider lexicon, for an area-level answer when no specific card fits (it never decides between cards)
    wide = dict(votes)
    for i, t in enumerate(turns):
        for a, rx in LEXICON.items():
            n = len(re.findall(rx, t, re.I))
            if n:
                wide[a] = wide.get(a, 0) + n * (1.0 if i == 0 else 0.5)
    if re.search(r"(?i)\brun\w* (?:a |an |the |my |this )?(?:scripts?|commands?|programs?|terminal|\.\w+|files?|apps?|power|"
                 r"cables?|wires?|business|errands|out of)\b|\b(?:terminal|command line|script)\b", allt):
        wide.pop('fitness', None)                      # "run a script in Terminal" is not exercise
    if re.search(r"(?i)\b(?:bike|bikes|bicycle\w*|cycling|derailleur|chain ?ring|spokes?)\b", allt):
        wide.pop('car', None)                          # bike brakes are not a car question
    ranked = sorted(wide.values(), reverse=True)
    # a clear area only: strong enough, and well ahead of the next ("run terminal in sudo mode" is not fitness)
    clear = bool(ranked) and ranked[0] >= 1.0 and (len(ranked) < 2 or ranked[0] - ranked[1] >= 0.5)
    u.wide_area = max(wide, key=wide.get) if clear else None
    if u.who == 'pet' and wide.get('pet'):
        u.wide_area = 'pet'                            # "my cat's skin twitches" is a pet question, not a health one
    elif u.who in ('child', 'baby', 'teen') and wide.get('child') and ranked and wide['child'] >= ranked[0] - 0.5:
        u.wide_area = 'child'                          # "my son sleepwalks": about the child, even with sleep words in it
    if u.wide_area == 'home':
        sub = {k: len(re.findall(rx, allt, re.I)) for k, rx in SUBAREA.items()}
        best_sub = max(sub, key=sub.get)
        if sub[best_sub] and sub[best_sub] >= len(re.findall(AREAS['home'], allt, re.I)):
            u.wide_area = best_sub
    first = next((t for t in turns if content(t)), turns[0] if turns else '')
    u.first = first
    who_words = {stem(w) for w in re.findall(r"[a-z]+", ' '.join(re.findall('|'.join(rx for _, rx in WHO), first, re.I)).lower())}
    u.topic = {stem(w) for w in content(first)} - who_words
    return u


def understand(turns):
    return _understand(tuple(t for t in turns if t))


GENERIC_VERBS = set('''help start stop try fix deal handle sort manage stay use put take give let mean happen work worry wrong right
able best better worse more less long often usually normal okay fine soon early late enough else other same whole sure
lot little bit much many something anything everything nothing someone anyone'''.split())


def key_words(turns, idf):
    """The few words that say what the whole question is about: the rarest content words of the opening turn and of the
    latest question (CAEL reads the full question before answering, and the answer has to be about these)."""
    turns = [t for t in turns if t]
    if not turns:
        return []
    u = understand(turns)
    words = {}
    for t in (u.first, turns[-1]):
        for w in content(t):
            s = stem(w)
            if s in GENERIC_VERBS or w in GENERIC_VERBS or len(s) < 3 or w.isdigit():
                continue
            words[s] = max(words.get(s, 0), idf(w))
    return [s for s, _ in sorted(words.items(), key=lambda x: -x[1])[:3]]


def restate(turns):
    """The opening turn in the second person: what CAEL understood the conversation to be about."""
    u = understand(turns)
    t = (u.first or '').strip().rstrip('.!?')
    swaps = [(r"\bI'm\b", "you're"), (r"\bI am\b", 'you are'), (r"\bI've\b", "you've"), (r"\bI'd\b", "you'd"), (r"\bI\b", 'you'),
             (r"\bmy\b", 'your'), (r"\bMy\b", 'Your'), (r"\bme\b", 'you'), (r"\bmyself\b", 'yourself'), (r"\bwe're\b", "you're"),
             (r"\bWe're\b", "You're"), (r"\bwe\b", 'you'), (r"\bWe\b", 'You'), (r"\bour\b", 'your'), (r"\bOur\b", 'Your'),
             (r"\bus\b", 'you')]
    for a, b in swaps:
        t = re.sub(a, b, t)
    return t[:1].lower() + t[1:] if t[:2] not in ('I ',) else t


@lru_cache(maxsize=2048)
def card_vocab(card):
    """What a card is about: the words of its own signals and example sentences (not its advice, which mentions
    things in passing)."""
    text = ' '.join(n for n in card.raw_needs if '{' not in n and 'toddler|baby|son' not in n) + ' ' + ' '.join(card.yes)
    text = re.sub(r"\\[bwds]|\(\?:|[()?|*+\[\]{}^$\\]", ' ', text)
    return {stem(w) for w in re.findall(r"[a-z][a-z'-]+", text.lower())}


def card_stages(card):
    text = ' '.join(card.points)                       # the advice itself, not the shared trigger patterns
    return {s for s, rx in STAGE_WORDS.items() if re.search(rx, text, re.I)}


def why_not(card, u, turns):
    """None when the card fits what the conversation is about; otherwise a short reason (for tracing and tests)."""
    # 1. area of life: a clear area in the conversation must be the card's area or close to it
    area = AREA_OF.get(card.area, card.area)
    if u.area and u.areas.get(u.area, 0) >= 2 and not u.areas.get(area) and area not in NEAR.get(u.area, set()) \
            and area != u.area:
        return f'area: the conversation is about {u.area}, the card about {card.area}'
    # 2. life stage: a card written for one stage (puppies, teens, babies) doesn't fit another
    stages = card_stages(card)
    if u.stage and stages and u.stage not in stages and not (u.stage == 'child' and stages <= {'baby'}):
        if u.stage in ('old-pet', 'young-pet') and stages & {'old-pet', 'young-pet'}:
            return f'stage: {u.stage} but the card is for {sorted(stages)}'
        if u.stage in ('child',) and 'teen' in stages:
            return 'stage: a child, but the card is for teenagers'
        if u.stage == 'teen' and stages == {'baby'}:
            return 'stage: a teenager, but the card is for babies'
    # 3. what it is about: the card must account for the opening turn, either because its problem signal (not just its
    #    subject: "my grandmother" alone is not loneliness) is there, or because its own words share a topic word with it
    first = u.first
    real = [n for n in card.needs if n is not None]
    if real and real[-1].search(first):
        return None
    # ... or a later turn says who the person is in the situation ("I'm the maid of honour", "I've been asked to be best man")
    if real and any(re.match(r"(?i)\s*(?:i'm|i am|i've been asked to be|i'll be|we're|we are)\b", t) and real[-1].search(t)
                    for t in turns[1:]):
        return None
    if u.topic and not (u.topic & card_vocab(card)):
        return f'topic: the card says nothing about {sorted(u.topic)[:4]}'
    return None
