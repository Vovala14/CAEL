"""Phrasing: everyday ways of saying a thing, mapped to the plain words the cards understand.

"Turned the key and nothing happened" means the car won't start; "the heating has packed up" means the boiler stopped
working; "it stings when I wee" is a urine infection. Before choosing a card, CAEL reads each turn, recognises the
concepts it expresses (only where they are said as true, read by the scope automaton), and adds their plain wording to
what the cards see. One concept serves every card that needs it.

A fixed table, no learning, no neural model.
"""
import re

from . import scope

# (plain wording the cards recognise, pattern for the ways people say it)
CONCEPTS = [
    # health
    ('headache', r"\bhead (?:is |starts |keeps )?(?:pounding|throbbing|banging|splitting)|\bpounding head\b|\bmy head hurts\b"),
    ('a cold', r"\b(?:full of (?:a )?cold|bunged up|stuffy nose|nose (?:won't stop|keeps) running|streaming nose)\b"),
    ('back pain', r"\bback (?:is killing me|has gone|went|is agony|is sore|is aching)|\bput my back out\b|\bpulled (?:a muscle in )?my back\b"),
    ('heartburn', r"\bburning (?:feeling |sensation )?in (?:my )?(?:chest|throat)\b|\bacid (?:coming )?up\b"),
    ('burnt my hand', r"\b(?:burn(?:t|ed)|scald(?:ed)?) my (?:palm|hand|fingers?|arm|wrist)\b|\bgrabbed a hot\b"),
    ('dizzy', r"\b(?:room|world|everything) (?:spins|is spinning|starts spinning)\b|\bwobbly on my feet\b|\blight-?headed\b"),
    ('tired all the time', r"\b(?:exhausted|shattered|drained|knackered|no energy)\b.{0,40}\b(?:all the time|no matter|every day|constantly)\b|"
                           r"\bno matter how much i sleep\b"),
    ('hearing', r"\b(?:asking people to repeat|can't hear (?:people|what)|turn the tv up|tv (?:is )?too loud for)\b"),
    ('hair falling out', r"\b(?:so much |lots of |clumps of )?hair (?:in the (?:shower|plughole|drain|brush)|coming out)\b|\bthinning on top\b"),
    ('burns when I pee', r"\b(?:stings|burns|hurts) (?:every time |when )?(?:i )?(?:wee|pee)\b|\bwee(?:ing)? a lot\b"),
    ('lose weight', r"\b(?:drop|shed|lose|get rid of) (?:a few |some |\d+ )?(?:kilos|kg|pounds|lbs|stone|weight|belly fat|the baby weight)\b|\bslim down\b"),
    ('quit smoking', r"\b(?:smoked|smoking|smoker)\b.{0,40}\b(?:stop|quit|give up|kick the habit)\b|\bkick the habit\b"),
    ('drinking too much', r"\b(?:a bottle of wine|bottle a night|drinking (?:every|each) (?:night|day)|several pints|drink most nights|"
                          r"wine (?:most|every) nights?)\b"),
    ('diarrhoea', r"\b(?:running to the (?:loo|toilet|bathroom)|on the loo all|upset tummy|dodgy stomach|stomach bug)\b"),
    ('toothache', r"\b(?:back )?tooth (?:is |are )?(?:really )?(?:painful|throbbing|sensitive)|\bteeth (?:are |is )?(?:really )?(?:painful|throbbing)|"
                  r"\bpainful when i (?:chew|bite)\b"),
    ('rash', r"\b(?:red|itchy) (?:bumps|spots|blotches|patches)\b"),
    ('can\'t sleep', r"\blie awake\b|\bcan't (?:drop|nod) off\b|\btoss and turn\b"),
    # mind
    ('low mood', r"\bnothing (?:seems to )?make[s]? me happy\b|\blost interest in (?:everything|things)\b|\bfeel (?:empty|numb|flat)\b|"
                 r"\bwhat's the point (?:of|in) (?:anything|living|life|trying|it all|going on|getting up)\b"),
    ('lonely', r"\b(?:don't (?:really )?have anyone|no one|nobody) to talk to\b|\bon my own all the time\b"),
    ('procrastinate', r"\bleave (?:everything|things|it) (?:to|until|till) the last minute\b|\bkeep putting (?:it|things|everything) off\b"),
    ('nervous making phone calls', r"\b(?:avoid|hate|dread|scared of) (?:ringing|calling|phoning|making calls|the phone)\b"),
    ('anxious', r"\bconstantly on edge\b|\bcan't (?:relax|switch off)\b|\bworried sick\b"),
    ('panic attack', r"\bheart (?:races|starts racing|pounds)\b.{0,40}\b(?:can't breathe|out of nowhere)\b"),
    ('lose my temper', r"\bsnap at (?:everyone|people|the kids|my)\b|\bfly off the handle\b"),
    # children
    ('baby wakes up', r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)[- ]month[- ]old\b.{0,60}\b(?:sleeps?|wakes?|awake)\b"),
    ('wets the bed', r"\bwet nights\b|\bwets? (?:the|his|her) bed\b|\bdry at night\b"),
    ('left out', r"\b(?:nobody|no one) plays with (?:him|her|my \w+)\b|\bno one to play with\b|\bplays (?:on (?:his|her) own|alone) at (?:break|lunch)\b"),
    ('wants a phone', r"\b(?:friends|everyone in (?:his|her|their) class|all the (?:other )?kids) (?:have|has|have got|has got|all have) (?:got )?(?:a )?(?:phones?|smartphones?)\b"),
    ('shy', r"\b(?:so|really|very) quiet around (?:other )?(?:kids|children|people)\b"),
    ('screen time', r"\bon (?:the|their|his|her) (?:ipad|tablet|phone|xbox|switch) all day\b"),
    ('tantrums', r"\bthrows? (?:him|her)self on the floor\b|\bscreams? (?:the place down|in (?:shops|the supermarket))\b"),
    # pets
    ('pulls on the lead', r"\b(?:drags|pulls) (?:me|us) (?:everywhere|along|down the road)\b|\bwalk(?:ing)? (?:my|the) dog is a nightmare\b"),
    ('scratches', r"\b(?:shredding|clawing|destroying) (?:the )?(?:curtains|sofa|carpet|furniture)\b"),
    ('fleas', r"\btiny black (?:specks|dots)\b|\bkeeps scratching\b"),
    ('cries when left alone', r"\b(?:cries|howls|barks|whines) all day while (?:i'm|we're|they're) (?:at work|out)\b"),
    ('accidents in the house', r"\b(?:accidents|wees|pees|poos) on the (?:rug|carpet|floor)\b"),
    ('old', r"\b(?:cat|dog) is (?:1[2-9]|2\d)\b"),
    # home
    ('boiler not working', r"\b(?:heating|hot water|boiler)\b.{0,40}\b(?:packed up|conked out|given up|died|gone off|isn't working|stopped)\b"),
    ('mice seen in the house', r"\b(?:saw|seen|spotted|heard) (?:a |some )?(?:mouse|mice|rats?)\b|\bmouse droppings\b"),
    ('moving house', r"\b(?:get(?:ting)? the keys|keys to our new|completion day|exchange contracts)\b"),
    ('smell gas', r"\b(?:strong )?(?:gas smell|smell(?:s)? of gas|whiff of gas)\b"),
    ('locked out', r"\b(?:left|locked) my keys (?:inside|in the (?:house|flat))\b|\bkeys are inside\b"),
    ('power cut', r"\b(?:lights|electricity|power) (?:just )?(?:went|have gone|has gone) (?:off|out)\b"),
    ('leaking', r"\b(?:brown|water) stain (?:spreading |on the ceiling)|\bdripping from the ceiling\b"),
    ('blocked', r"\b(?:sink|bath|shower) won't drain\b"),
    ('damp mould', r"\bmusty smell\b.{0,40}\bblack spots\b|\bblack spots\b.{0,40}\b(?:wall|wardrobe|ceiling)\b"),
    ('noise', r"\b(?:stomp\w*|banging about|parties) (?:around )?until (?:\d|midnight|late)\b"),
    ('energy bills too high', r"\b(?:gas|electric\w*|energy) (?:and \w+ )?(?:costs|bills?) (?:have )?gone through the roof\b"),
    ('rent increase', r"\brent (?:is )?going up\b"),
    # cleaning and garden
    ('greasy oven', r"\boven is (?:black|filthy|disgusting)\b"),
    ('stain', r"\bgot (?:coffee|wine|ink|grease|paint|blood) (?:all )?(?:over|on) my\b"),
    ('smell', r"\bstill (?:stink|smell)s? after washing\b"),
    ('slugs', r"\b(?:munching|eating) holes in my\b"),
    ('houseplant drooping', r"\b(?:peace lily|plant|monstera|fern|orchid|pothos|spider plant|succulent|cactus) (?:keeps |is |looks |has started )?(?:drooping|wilting|flopping)\b"),
    # food
    ('cheap meals waste food', r"\b(?:spend a fortune on food|waste half (?:of )?(?:it|our food|the food))\b"),
    ('too salty', r"\b(?:too much salt|added too much salt|way too salty)\b"),
    ('sugar cravings', r"\bcan't (?:get through|go) (?:the|an) (?:afternoon|day) without (?:chocolate|sweets|sugar|biscuits)\b"),
    # money and work
    ('budget, where it goes', r"\b(?:never know|don't know|no idea) where (?:my|all my|the) (?:wages|money|salary|pay) (?:goes|go|disappears)\b"),
    ('scam', r"\b(?:pretending to be|claiming to be) (?:my|the) bank\b|\bgave them (?:a|the) code\b"),
    ('redundancy', r"\b(?:cutting jobs|job cuts|offered me a (?:payout|package)|redundancy package)\b"),
    ('guarantor', r"\bguarantee (?:his|her|their|my \w+'s) rent\b"),
    ('debt', r"\bowe (?:about |around )?[£$]?\d[\d,]* on (?:cards|credit cards|loans)\b|\bcan't keep up with (?:the )?(?:payments|repayments)\b"),
    ('takes credit', r"\b(?:presenting|passing off|takes?) my (?:ideas|work) as (?:hers|his|theirs|their own)\b"),
    ('quit my job', r"\bhand(?:ing)? in my notice\b|\bjack (?:it|my job) in\b"),
    ('flexible working', r"\bwork (?:four|4|three|3) days a week\b|\bcompressed hours\b|\bwork from home more\b"),
    ('workload', r"\bdoing the (?:work|job) of (?:two|three|\d) people\b|\bdrowning in work\b"),
    ('job hunting', r"\b(?:been )?unemployed for\b|\bout of work for\b|\bcan't find (?:a |any )?(?:job|work)\b"),
    ('shouts', r"\b(?:manager|boss) shouts at me\b"),
    ('pay rise', r"\bhaven't had a (?:raise|pay rise)\b"),
    # people
    ('make friends', r"\bdon't know a (?:soul|single person)\b|\bjust moved here\b"),
    ('birthday gift ideas', r"\b(?:no idea|don't know) what to (?:buy|get)\b|\b(?:30th|40th|50th|60th|70th) (?:birthday)?\b.{0,40}\b(?:buy|get|present|gift)\b"),
    ('argue', r"\bbicker\w*\b"),
    ('live together', r"\b(?:live|living|move in) together\b"),
    ('break up', r"\b(?:left me|dumped me|ended (?:it|things))\b"),
    ('not speaking', r"\bhasn't spoken to me\b|\bstopped speaking\b"),
    ('friend drifting', r"\b(?:friend|mate) has gone quiet\b"),
    ('forgetting', r"\bkeeps? forgetting\b|\bgets? confused\b"),
    # travel, car, tech, law, learning, fitness
    ('lost luggage', r"\bbag (?:didn't come|never came) (?:off|out)\b|\bnot on the carousel\b"),
    ('lost passport', r"\bcan't find my passport\b"),
    ('road trip', r"\b(?:driving|drive) (?:around|round|across) (?:ireland|scotland|wales|france|italy|spain|europe|the coast|the highlands)\b"),
    ('car won\'t start', r"\bturned the key\b.{0,40}\bnothing\b|\bengine won't turn over\b"),
    ('brakes grinding', r"\bgrinding (?:noise )?when i brake\b"),
    ('MOT', r"\bwon't pass (?:its|the) mot\b"),
    ('parking fine', r"\bpenalty (?:charge )?notice\b|\bparking on a (?:yellow line|double yellow)\b"),
    ('slow computer', r"\btakes ages to (?:start|boot|load)\b"),
    ('wifi drops', r"\binternet keeps cutting out\b"),
    ('hacked', r"\bsomeone got into my\b"),
    ('storage full', r"\bstorage is (?:almost |nearly )?full\b"),
    ('cracked screen', r"\b(?:glass|screen) (?:shattered|smashed)\b"),
    ('small claims', r"\b(?:builder|tradesman|plumber|company) took my money\b|\bnever finished the job\b"),
    ('learn a language', r"\bpick up (?:some )?(?:italian|french|spanish|german|portuguese|japanese|greek)\b"),
    ('learn an instrument', r"\b(?:always )?wanted to (?:learn to )?play the (?:piano|guitar|violin|drums|ukulele)\b"),
    ('chess', r"\blosing at chess\b"),
    ('start exercising', r"\bhaven't (?:exercised|done any exercise) in (?:years|ages)\b"),
    ('half marathon', r"\bsigned up for a (?:half marathon|marathon|10k)\b"),
    ('walk more', r"\bstart walking more\b"),
    ('stomach bug', r"\brunning to the loo\b"),
    # word families (broad everyday ways of saying a thing, not single sentences)
    ('stomach bug, being sick',r"\b(?:throwing up|threw up|been sick|being sick|keep being sick|vomit\w*|puking|can't keep (?:anything|food|water) down)\b"),
    ('dizzy', r"\b(?:feel(?:ing)?|went|go|going) (?:faint|woozy|light-?headed)\b|\bblack out when i stand\b|\bwhen i stand up (?:quickly|too fast)\b"),
    ('tired all the time', r"\b(?:i'm|i am|i feel|feeling|i've been|always|so|totally|completely) (?:so |really |completely |totally )?(?:worn out|run down|wiped out|shattered|knackered|exhausted)\b|\b(?:no energy|always tired|tired all the time)\b"),
    ('lose weight', r"\b(?:put on|gained|piled on) (?:a (?:stone|lot)|weight|\d+ ?(?:kg|kilos|pounds|lbs|stone))\b|\bshift (?:the|this|some|it)\b.{0,20}\b(?:weight|stone|kilos)?\b(?=.*\b(?:put on|gained|weight|stone)\b)"),
    ('drinking too much', r"\b(?:drinking|drink) (?:more than i should|too much|a lot more|every night|to cope)\b"),
    ('low mood', r"\b(?:felt|feel|feeling|been) (?:really |so |very )?(?:down|low|miserable|fed up|hopeless|rubbish about myself)\b"),
    ('lose my temper', r"\b(?:lose it|lose my (?:rag|temper|cool)|blow up|flip out|see red)\b"),
    ('procrastinate', r"\bcan't (?:make myself|get myself to|seem to) (?:start|get started|get going|do)\b|\b(?:no|zero) motivation\b"),
    ('fussy eater', r"\b(?:will|would) only eat\b|\b(?:refuses|won't eat|won't touch) (?:anything|vegetables|veg|her|his|food)\b"),
    ('wets the bed', r"\bwakes? up wet\b|\bwet (?:the|his|her) (?:bed|sheets)\b"),
    ('teenager won\'t talk to us', r"\b(?:barely|hardly|never|won't) (?:says?|speak\w*|talks?) (?:a word )?to (?:us|me)\b|\bjust grunts\b|\bshuts (?:him|her)self (?:away|in)\b"),
    ('bullied at school', r"\b(?:picking on|picked on|being bullied|bullying|mean to|ganging up on|calling (?:him|her) names)\b"),
    ('drain blocked', r"\b(?:not|isn't|won't|doesn't) (?:going down|draining)\b|\b(?:water|it) (?:is )?pooling\b|\bdrains? (?:really )?slow(?:ly)?\b"),
    ('energy bills too high', r"\b(?:electric\w*|gas|energy|heating) bill (?:has |have )?(?:doubled|gone up|shot up|tripled|is huge)\b"),
    ('fuse tripped, electric sockets dead', r"\b(?:sockets?|all the lights|half the lights|fuse|circuit|trip switch|consumer unit)\b.{0,25}\b(?:stopped working|tripp\w*|gone off|blown|dead)\b"),
    ('lawn patchy', r"\blawn\b.{0,20}\b(?:yellow|brown|bald|dead|patch\w*|moss\w*)\b|\b(?:yellow|brown|bald|dead) patches (?:on|in) (?:the|our|my) (?:lawn|grass)\b"),
    ('houseplant leaves going brown', r"\b(?:monstera|peace lily|fern|orchid|pothos|spider plant|fiddle leaf|succulent|cactus|houseplant)\b.{0,30}\b(?:brown|crispy|yellow|curling|spots)\b"),
    ('budget, money runs out', r"\b(?:skint|broke|run out of money|out of money|nothing left) (?:by|before|at|every|halfway)\b"),
    ('scam text', r"\b(?:text|message|email|call)\b.{0,40}\b(?:parcel|delivery|pay a (?:small )?fee|click (?:a|the) link|verify (?:my|your) account|tax refund)\b"),
    ('redundancy', r"\b(?:job (?:is )?at risk|being made redundant|made redundant|restructur\w*|consultation period)\b"),
    ('colleague rude', r"\b(?:colleague|coworker|co-worker|workmate)s?\b.{0,30}\b(?:rude|nasty|bully\w*|undermin\w*|horrible|ignores me|mean)\b"),
    ('workload too much', r"\b(?:\d{2}|sixty|seventy) hours? a week\b|\bcan't keep up\b.{0,20}\b(?:work|job|emails)\b|\b(?:work|job)\b.{0,30}\bcan't keep up\b"),
    ('low mood', r"\b(?:sad|down|low|miserable|flat|empty)\b.{0,20}\b(?:all the time|every day|for (?:weeks|months|ages)|constantly|and (?:i )?don't know why)\b"),
    ('low self-esteem', r"\b(?:no|zero|lost (?:all )?(?:my )?|lack of|lacking|low|hardly any) (?:self-?)?(?:confidence|esteem|self-belief)\b"),
    ('pension, behind on saving for retirement', r"\b(?:haven't got|don't have|have no|never had|no) (?:a |any )?(?:pension|retirement savings)\b"),
    ('job interview questions', r"\b(?:my (?:biggest |greatest )?weakness(?:es)?|tell me about yourself|why do you want this job|where do you see yourself in)\b"),
    ('flight delay compensation', r"\bcompensation for (?:a |the |my |our )?(?:\w+[- ])?(?:hour )?delay\w*\b"),
    ('a cold or flu, with a temperature', r"\b(?:(?:got|have|running|with) a (?:high )?temperature|feverish|come down with (?:something|a bug|a virus))\b"),
    ('insomnia, sleeping badly', r"\b(?:haven't slept (?:properly|well|a wink|right)|not sleeping (?:well|properly)|barely sleep\w*|sleep(?:ing)? (?:really )?badly|can't get (?:to|back to) sleep)\b"),
    ('constipated', r"\bhaven't (?:been to the (?:toilet|loo)|had a poo|been for a poo|pooed) (?:for|in)\b"),
    ('sunburn', r"\bin the sun\b.{0,40}\b(?:burnt|burned|red raw|peeling)\b|\b(?:burnt|burned)\b.{0,30}\bin the sun\b"),
    ('low mood', r"\bcan't be bothered (?:with|to do) (?:anything|everything)\b|\bcan't be bothered any ?more\b"),
    ('possible scam', r"\b(?:said|claimed|claiming|saying) (?:they were|to be|he was|she was|it was) (?:from )?(?:hmrc|the irs|the tax office|the bank|the police|microsoft|amazon|bt|your bank|my bank|the council)\b"),
    ('flickering light bulbs', r"\blights? (?:keep |keeps |are |is |have started )?flicker\w*\b"),
    ('tired all the time', r"\bwake up (?:exhausted|tired|shattered|knackered|drained)\b"),
    ('low mood', r"\b(?:i've been|i have been|i keep|i'm|i am|i just|i) (?:crying|cry)(?: so)? (?:a lot|all the time|every day|for no reason|at everything)\b"),
    ('wifi drops, weak signal', r"\b(?:wifi|wi-fi|internet|broadband|signal)\b.{0,15}\b(?:terrible|awful|rubbish|weak|patchy|slow|useless|dead spot)\b"),
]
COMPILED = [(c, re.compile(rx, re.I)) for c, rx in CONCEPTS]
# people words: these concepts describe a person; about a pet they are left to the pet cards
PERSON_ONLY = {'stomach bug, being sick', 'diarrhoea', 'tired all the time', 'lose weight', 'fussy eater',
               'low mood', 'dizzy', 'rash', 'hair falling out', 'toothache'}
PET = re.compile(r"\b(?:dog|dogs|puppy|cat|cats|kitten|rabbit|pet|hamster|guinea pig|parrot|budgie)\b", re.I)
# about a baby or toddler these adult readings don't apply either (a baby gagging on solids is not a stomach bug)
ADULT_ONLY = {'stomach bug, being sick', 'a cold or flu, with a temperature', 'lose weight', 'tired all the time', 'low mood', 'drinking too much'}
BABY = re.compile(r"\b(?:baby|babies|toddler|newborn|infant|\d+ ?(?:yr|year|month|week)s?[- ]old|"
                  r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)[- ]month[- ]old)\b", re.I)


def enrich(turn):
    """The turn plus the plain wording of every concept it expresses (where said as true)."""
    if not turn:
        return turn
    cells = None
    found = []
    pet = PET.search(turn) is not None
    baby = BABY.search(turn) is not None
    for concept, rx in COMPILED:
        m = rx.search(turn)
        if not m or (pet and concept in PERSON_ONLY) or (baby and concept in ADULT_ONLY):
            continue
        if cells is None:
            cells = scope.read(turn)
        if scope.asserted(cells, m.start(), question=turn.rstrip().endswith('?')):
            found.append(concept)
    if not found:
        return turn
    return turn.rstrip() + ' (' + '; '.join(found) + ').'
