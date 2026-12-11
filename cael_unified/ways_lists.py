"""Ways on request (authored, no model): "Suggest three simple ways to make a hotel room feel cosy", "Give me five
small habits that make sharing a bathroom painless", "Suggest a simple way to store pots in a tiny kitchen".

item_lists answers requests for things (snacks, gifts, stretches). This module answers requests for ways, tips, habits
or steps towards a goal. The goal, not the object, picks a family: "make <any space> feel cosy", "add flavour to <any
plain food>", "keep <children> busy while waiting", "check a used <anything> before buying". So one family answers
many objects, and an object no family knows still gets the family's points, which are written to fit any of them.

The request is read as: ask verb, how many, the kind of answer (ways, tips, habits ...), the goal. Points carry tags
for limits the request may set ("without rewiring" drops points that need an electrician, "without draining my phone"
drops phone-based ones). Too few points left means no list: the caller falls back to its general answer.
"""
import re

ASK = re.compile(r"(?is)^\s*(?:please\s+|can you\s+|could you\s+)?(?:suggest|recommend|give me|list|share|"
                 r"what are (?:some|a few|good|the best))\s+(?:me\s+)?"
                 r"(?P<n>a few|a couple of|a|an|one|two|three|four|five|six|seven|[1-7])?\s*"
                 r"(?P<adj>(?:[\w'-]+,?\s+){0,3}?)"
                 r"(?P<kind>ways?|tips?|tricks?|habits?|ideas?|methods?|steps?|strateg(?:y|ies)|approach(?:es)?|"
                 r"hacks?|(?:prep |evening |morning )?tasks?|things|rules?)\s+"
                 r"(?P<link>to|for|that|i can|you can|which|on how to|of how to)\s+(?P<goal>.+)$")
COUNTS = {'a': 4, 'an': 4, 'one': 4, 'a few': 3, 'a couple of': 2, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
          'six': 6, 'seven': 7}

# limits read from the whole request: points with the tag are left out
LIMITS = [
    (r"\bwithout (?:\w+ )?(?:rewiring|wiring|drilling|painting|installing|an electrician|renovat\w*)|\brent(?:al|ing|ed)?\b|"
     r"\blandlord\b|\bhotel\b|\btemporary\b|\bcan'?t (?:paint|drill|change)", 'install'),
    (r"\bwithout (?:\w+ ){0,2}(?:phones?|screens?|devices?|tablets?)|\bscreen[- ]free\b|\bno (?:phones?|screens?)\b|"
     r"\boffline\b|\bdrain\w* (?:my |the |your )?(?:phone|battery)", 'screen'),
    (r"\bwithout (?:buying|spending|money)|\bfor free\b|\bno (?:money|budget)\b|\bzero budget\b|\bfree\b", 'buy'),
    (r"\b(?:zero|no|without) (?:\w+ )?(?:gear|equipment|kit)\b", 'gear'),
    (r"\bno[- ]cook|\bwithout (?:cooking|an oven|a stove|the oven)", 'cook'),
    (r"\bwithout (?:a |any )?(?:heavy )?sauces?\b", 'sauce'),
]
LIMITS = [(re.compile(p, re.I), tag) for p, tag in LIMITS]

# name: (goal pattern, [(point, {tags})], note added after the list or '')
FAMILIES = {
    'cosy': (r"\bfeel (?:more |less |a bit |really )?(?:cos[yi]\w*|coz[yi]\w*|homel[yi]\w*|homey|warm(?:er)?|inviting|"
             r"welcoming|sterile|bare|like home|personal|lived[- ]in)|\b(?:cos[yi]|coz[yi])(?:er)? up\b|"
             r"\bpersonali[sz]e\b|\bmore (?:personal|homely|inviting)\b", [
        ('Change the light: switch off the harsh overhead light and use a lamp or two with warm-white bulbs; a string of '
         'battery fairy lights works anywhere, even in a rented or hotel room.', set()),
        ('Add something soft: a throw, a cushion, a small rug, or the spare blanket draped over a chair to make a reading '
         'corner.', set()),
        ('Bring a few things that are yours: a photo, a favourite mug, a book, your own pillowcase. A few personal things '
         'do more than a lot of stuff.', set()),
        ('Give it a smell you like: a travel candle where allowed, a small diffuser, fresh flowers, or just fresh air first '
         'thing.', set()),
        ('Add something living: a small plant or a few stems in a glass.', {'buy'}),
        ('Clear the surfaces except for one or two chosen things, and unpack properly so it feels lived in, not like a '
         'waiting room.', set()),
        ('Make one comfortable spot for what you do most there (reading, working, winding down), with a light and a blanket '
         'within reach.', set()),
        ('Fill the quiet: soft music, a familiar podcast or the radio in the evening makes a room feel less empty.',
         {'screen'}),
    ], ''),
    'brighter': (r"\b(?:brighter|lighter|more light|less (?:dark|gloomy|dingy)|feel (?:bigger|larger|more spacious|airier|"
                 r"more open|wider)|dark (?:hallway|room|corner|flat|basement|bedroom|kitchen|stairs?))\b", [
        ('Use mirrors: hang one opposite or beside a window or lamp so the light bounces further into the space.', set()),
        ('Swap the bulbs in your existing fittings for brighter LEDs; no wiring needed, and a cooler white reads as daylight.',
         set()),
        ('Add plug-in or battery lights: a floor lamp in the darkest corner, or stick-on LED strips or motion-sensor lights '
         'along a hallway or stairs.', set()),
        ('Go pale with things you can move: a light rug or runner, light throws and frames reflect far more light than '
         'dark ones.', set()),
        ('Paint the walls and ceiling a pale, warm white with a slight sheen; it is the biggest single change.',
         {'install'}),
        ('Clear the floor and walls: fewer dark or bulky pieces make a narrow space look wider and lighter.', set()),
        ('Let the daylight in: clean the windows, tie curtains well back, and swap heavy curtains for sheer ones.', set()),
    ], ''),
    'freshen': (r"\b(?:air (?:out|it out)|stuffy|musty|stale air|freshen(?: up)?|ventilat\w*|no (?:cross[- ]?)?breeze|"
                r"smells? (?:damp|stale|musty)|fresh air (?:in|into))\b", [
        ('Open the windows wide for 10 to 15 minutes twice a day, even in cold weather; a short, wide opening changes the '
         'air faster than a crack left open all day.', set()),
        ('With no cross-breeze, make one: put a fan in the window or doorway blowing outwards, and open a door or window '
         'on the other side so fresh air is pulled through.', set()),
        ('If it is damp, run a dehumidifier or the extractor fan; aim for 40 to 60 percent humidity, and dry washing '
         'somewhere else.', set()),
        ('Find the source of the smell (a damp wall, an old carpet, boxes of paper, a drain) and clean or remove it '
         'rather than covering it up.', set()),
        ('Leave bowls of bicarbonate of soda or activated charcoal in a small closed room to soak up stale smells.', set()),
        ('Pull furniture a few centimetres away from outside walls so air can move behind it and mould does not start.',
         set()),
    ], ''),
    'flavour': (r"\b(?:add (?:more |some )?flavou?rs?|(?:taste|tasting) (?:better|exciting|less boring|more interesting|"
                r"of something)|more (?:flavou?rful|exciting|interesting)|jazz(?:ing)? up|liven(?:ing)? up|less (?:boring|"
                r"bland)|boring|bland|plain (?:\w+ ){0,2}(?:rice|beans|pasta|vegetables|veg|chicken|tofu|potatoes|oats|"
                r"porridge|yog(?:h)?urt|noodles|lentils|grains?|quinoa|eggs?))\b", [
        ('Finish with something sharp: a squeeze of lemon or lime or a splash of vinegar just before eating wakes up '
         'almost anything.', set()),
        ('Warm spices in a spoonful of oil first (cumin, chilli flakes, paprika, garlic) and stir it through; a quick '
         'flavoured oil goes a long way.', {'cook'}),
        ('Add fresh herbs at the end: parsley, coriander, basil, mint or sliced spring onions.', set()),
        ('Use a savoury booster: a dash of soy sauce, a little miso, grated parmesan or a spoon of tomato purée.', set()),
        ('Add crunch and contrast: toasted seeds or nuts, crispy onions, chopped pickles or a few raw vegetables.', set()),
        ('Cook it in stock instead of water, or with a bay leaf, a garlic clove or a strip of lemon peel.', {'cook'}),
        ('Roast or char instead of boiling: high heat and a little oil brown vegetables and bring out their sweetness.',
         {'cook'}),
        ('Season properly with salt and taste as you go; too little salt is the most common reason food tastes flat.',
         set()),
    ], ''),
    'leftovers': (r"\bleft[- ]?overs?\b", [
        ('Wrap it: shred it into tortillas with salad, salsa and a spoon of yoghurt for quick wraps or tacos.', set()),
        ('Stir-fry it with noodles or rice, vegetables, soy sauce, garlic and ginger.', set()),
        ('Turn it into soup: simmer with stock, a tin of beans or some lentils, and whatever vegetables need using.',
         set()),
        ('Make a pasta bake: mix with a sauce and pasta, top with cheese and bake until bubbling.', set()),
        ('Curry it: warm it through in a quick sauce of onion, spices and tinned tomatoes or coconut milk.', set()),
        ('Chop it small and fry it into a hash, fritters or fried rice until crisp.', set()),
        ('Use it cold in a grain bowl or salad with a sharp dressing.', set()),
    ], 'Keep cooked leftovers in the fridge, eat them within two to three days, and reheat them until piping hot only '
       'once.'),
    'storage': (r"\b(?:store|storing|storage|organi[sz]e|organi[sz]ing|fit|stash)\b.{0,60}\b(?:tiny|small|little|"
                r"cramped|narrow|one (?:cabinet|cupboard|closet|drawer)|studio|limited (?:space|storage)|no (?:space|"
                r"room|closet|cupboard|storage)|(?:tiny|small) closets?)\b", [
        ('Go vertical: shelf risers, stackable boxes, over-the-door hooks and wall rails use the height that usually goes '
         'to waste.', set()),
        ('Nest things that fit inside each other, and stand flat things (lids, trays, boards) on edge in a rack or file '
         'holder so you can pull one out.', set()),
        ('Use the hidden spaces: under the bed, on top of wardrobes and cupboards, the backs of doors, behind the sofa.',
         set()),
        ('Squash soft things (blankets, pillows, out-of-season clothes) into vacuum bags or roll them tightly.', set()),
        ('Make furniture store things: a storage ottoman, a bench or trunk with a lid, a bed with drawers.', {'buy'}),
        ('Keep only what you use: clear out duplicates and anything unused for a year before you buy any storage.',
         set()),
        ('Put everyday things at the front at arm’s height; seasonal and rarely used things go high or at the back.',
         set()),
    ], ''),
    'track': (r"\b(?:remember where|keep track of|stop losing|losing (?:my |things|stuff)|lose (?:my |things|stuff)|"
              r"misplac\w*|find (?:my |your )?(?:keys|things|stuff|wallet|passports?|glasses|documents)\b)", [
        ('Give each thing one home and always put it back there: a hook for keys, one folder or drawer for passports and '
         'documents.', set()),
        ('Keep a short list in your phone or a notebook of what is where ("passports: blue folder, desk drawer").', set()),
        ('Label boxes clearly and take a photo of what is inside before you close them.', set()),
        ('Keep seasonal things together in one marked box, and note on your list where the box went.', set()),
        ('Put things away straight away, not "for now"; most lost things were put down somewhere temporary.', set()),
        ('Use a tracker tag on things that move around: keys, a wallet, a bag.', {'buy'}),
    ], ''),
    'names': (r"\bremember(?:ing)? (?:\w+ ){0,2}(?:names?|people|faces|details about|birthdays)", [
        ('Use the name straight away ("Nice to meet you, Sam") and once more before you part.', set()),
        ('Link it to something: someone you know with the same name, a rhyme, or a picture in your head.', set()),
        ('Write it down soon after: the name and one or two details (children, team, hobby) in a note in your phone.',
         set()),
        ('Ask a follow-up question; details stick when you are interested, and people like being asked.', set()),
        ('Look over your notes before you see them again, for example before a meeting.', set()),
        ('If you forget, ask again early and lightly ("Remind me of your name?"); it is far less awkward than avoiding '
         'it.', set()),
    ], ''),
    'routine': (r"\b(?:week|workweek|work week|weekday|monday|tuesday|wednesday|thursday|friday|sunday|morning|mornings|"
                r"evening|derail\w*|panic|on track|calm(?:er)?|less (?:rushed|stressful|chaotic)|start the week)\b", [
        ('Look at the next few days: check your calendar and note the two or three things that matter most.', set()),
        ('Lay out what you will need the night before: clothes, bag, keys, lunch, and anything to sign or post.', set()),
        ('Plan the next few meals and prepare one thing ahead: a batch of rice, chopped vegetables, overnight oats.',
         set()),
        ('Do a ten-minute reset: clear the kitchen, the desk and the hallway so the day starts without mess.', set()),
        ('Write down your first task for the next day so you can start without deciding.', set()),
        ('Check in midweek: what has slipped, what can be dropped or moved, and what needs help.', set()),
        ('Protect your sleep: a set bedtime, with screens off half an hour before.', set()),
        ('Charge your devices and check the weather and travel the evening before.', set()),
    ], ''),
    'sharing': (r"\b(?:shar(?:e|ing) (?:a |an |the |my |our )?(?:\w+ )?(?:bathroom|kitchen|flat|house|apartment|room|"
                r"bedroom|space|home|car)|roommates?|room-mates?|flatmates?|housemates?|living (?:together|with (?:a |my )?"
                r"(?:partner|friend|roommate|flatmate)))\b", [
        ('Agree a few simple rules out loud: cleaning, guests, noise and shared food; small things cause most rows.',
         set()),
        ('Use a rota for chores and for busy times, such as who uses the bathroom first on weekdays.', set()),
        ('Give each person their own space: a shelf, a basket or a caddy, so nothing gets mixed up.', set()),
        ('Clean up straight after yourself: wipe the sink, hang the towel, put things back.', set()),
        ('Keep a shared list for things that run out (toilet roll, soap, washing-up liquid) and take turns to buy them.',
         set()),
        ('Have a short check-in every few weeks, so small annoyances are raised early, kindly and specifically.', set()),
    ], ''),
    'bills': (r"\bsplit\w* (?:\w+ ){0,2}(?:bills?|costs?|rent|expenses|groceries|utilities)\b", [
        ('Equal halves: simplest, and fair when you earn and use about the same.', set()),
        ('In proportion to income: if one of you earns 60 percent of the total, they pay 60 percent of the shared bills.',
         set()),
        ('By use: the bigger room pays more rent, and whoever uses more of something pays more of it.', set()),
        ('A joint account for shared bills, with each person paying in their agreed share every month.', set()),
        ('Write down what you agreed and look at it again when someone’s income or the bills change.', set()),
    ], ''),
    'group_trip': (r"\b(?:road[- ]?trip\w*|travel\w* with (?:friends|family|others|a group|kids|my partner)|group (?:trip|"
                   r"holiday)|holiday with friends|trip with friends)\b", [
        ('Agree the plan and the budget before you go: rough route, stops, and how costs are split.', set()),
        ('Share the driving and the dull jobs in turns, swapping about every two hours.', set()),
        ('Take turns choosing the music or podcast; a simple rule like "the driver picks" saves arguments.', set()),
        ('Stop regularly for food, toilets and a stretch, before anyone gets hungry or tired.', set()),
        ('Keep a shared kitty or an expenses app so nobody has to chase money afterwards.', set()),
        ('Leave room for some time apart; not every minute has to be spent together.', set()),
        ('Keep snacks, water and chargers within reach of everyone.', set()),
    ], ''),
    'kids_busy': (r"\b(?:keep|keeping) (?:\w+ ){0,2}(?:kids?|children|toddlers?|little ones|baby|son|daughter|"
                  r"grandchildren)\b.{0,30}\b(?:busy|entertained|happy|quiet|occupied|amused|calm)|\b(?:entertain|"
                  r"occupy|amuse) (?:\w+ ){0,2}(?:kids?|children|toddlers?|little ones)", [
        ('Pack a small bag of "only for outings" things: stickers, a mini colouring pad and crayons, a couple of small toys '
         'they have not seen for a while.', set()),
        ('Play quick talking games: I spy, guess the animal, count the red things, find something round.', set()),
        ('Give them a job: sorting sugar packets by colour, folding a napkin, helping to order or to set the table.',
         set()),
        ('Bring a snack to bridge the wait so hunger does not take over.', set()),
        ('Take a short walk outside or around the room when they get restless.', set()),
        ('Choose timing and seats that help: go early, sit by a window or in a booth, order their food first.', set()),
        ('Keep a screen with headphones as a last resort, once everything else is used up.', {'screen'}),
    ], ''),
    'kids_home': (r"\b(?:keep|keeping) (?:\w+ ){0,2}(?:kids?|children|toddlers?|little ones|son|daughter|grandchildren)"
                  r"\b.{0,30}\b(?:busy|entertained|happy|occupied|amused)|\b(?:entertain|occupy|amuse) (?:\w+ ){0,2}(?:kids?|"
                  r"children|toddlers?|little ones)", [
        ('Build a den: blankets over chairs or the table, cushions inside, a torch and a few books.', set()),
        ('Make things from paper: paper planes and a contest for the longest flight, snowflakes, fortune tellers, '
         'paper-plate masks.', set()),
        ('Set up a treasure hunt: hide a few small things around the house with picture or rhyming clues.', set()),
        ('Bake or make something simple together: biscuits, pizza toast, a fruit salad they chop with a blunt knife.',
         set()),
        ('Make an indoor obstacle course with cushions to jump, a chair tunnel and a line of tape to walk along.', set()),
        ('Do small experiments: what sinks and floats in a bowl of water, or which paper plane flies furthest.', set()),
        ('Put music on for a dance party or musical statues.', set()),
        ('Play a classic game: hide and seek, Simon says, or a homemade board game drawn on paper.', set()),
    ], ''),
    'journey': (r"\b(?:(?:long|hour[- ]long|\d+[- ]hours?|overnight) (?:\w+ )?(?:train|bus|coach|car|flight|plane|ride|"
                r"journey|drive|trip|commute|ferry|crossing|voyage)|(?:train|bus|coach|plane|car|ferry|boat) (?:ride|"
                r"journey|trip|crossing)|commute)\b", [
        ('Bring a book, a magazine or a puzzle book (crosswords, sudoku, word searches).', set()),
        ('Download podcasts, an audiobook or music before you leave so they play offline.', {'screen'}),
        ('Write: a journal, a letter, or plans for the next month.', set()),
        ('Look out of the window with a notebook and plan the rest of the trip or the week ahead.', set()),
        ('Learn a little: a few phrases from a pocket phrasebook, or sketch what you see.', set()),
        ('Break the time into chunks: read for an hour, have a snack, stretch your legs, then something else.', set()),
        ('Sleep: a neck pillow, an eye mask and earplugs make it much easier.', set()),
        ('Bring a small craft that fits on your lap, such as knitting or crochet.', set()),
    ], ''),
    'break': (r"\b(?:lunch ?break|lunch hour|(?:short|coffee|work|tea) break|break (?:at|from) work|\d+[- ]minute break)\b", [
        ('Get away from your desk and screen completely, even for ten minutes.', set()),
        ('Go outside for a brisk 10 to 15 minute walk in daylight; it lifts energy more than scrolling does.', set()),
        ('Eat properly and slowly, away from work; protein and vegetables help avoid the afternoon slump.', set()),
        ('Talk to someone about something other than work.', set()),
        ('Do a few stretches, or breathe slowly (in for four, out for six) for two minutes.', set()),
        ('Take a 10 to 20 minute nap if you can, but no longer, or you will wake up groggy.', set()),
        ('Spend ten minutes on something you enjoy: a chapter of a book, a puzzle, some music.', set()),
    ], ''),
    'engaging': (r"\b(?:workshop|meeting|webinar|training|class|lesson|lecture|session|call|zoom|seminar)\b.{0,40}\b(?:"
                 r"interactive|engaging|less boring|more interesting|fun|lively|participat\w*)|\b(?:interactive|engag\w* "
                 r"(?:people|attendees|the audience|students|participants))\b", [
        ('Get everyone doing something in the first five minutes: a quick poll, or a one-word check-in in the chat.',
         set()),
        ('Break it into chunks of 10 to 15 minutes with a task, question or discussion in between.', set()),
        ('Use small breakout groups of three or four with one clear question and a time limit, then hear one point from '
         'each group.', set()),
        ('Ask questions people can answer in the chat or with a reaction, and call on a few answers by name.', set()),
        ('Use a shared whiteboard or document that everyone adds to.', set()),
        ('Plan a real break every hour: cameras off for five to ten minutes.', set()),
        ('Keep the slides to a few words each, so people listen and talk instead of reading.', set()),
    ], ''),
    'slides': (r"\b(?:slides?|presentation|deck|powerpoint|keynote)\b.{0,40}\b(?:clean\w*|tid(?:y|ier)|professional|"
               r"better|simpler|clearer|look|modern|polished)", [
        ('One idea per slide, with a headline that states the point as a short sentence.', set()),
        ('Cut the text to a few words per slide; the detail goes in what you say.', set()),
        ('Use one or two fonts and a small, consistent set of colours.', set()),
        ('Leave plenty of empty space, and line everything up to the same margins.', set()),
        ('Use one large, good-quality picture instead of several small ones.', set()),
        ('Keep charts simple: one message each, labels on the data, no 3D effects.', set()),
        ('Use the same layout for the same kind of slide all the way through.', set()),
    ], ''),
    'used': (r"\b(?:used|second[- ]?hand|pre-?owned|refurbished)\b.{0,60}\b(?:works?|working|damage\w*|before (?:"
             r"buying|you buy|handing|paying|hiring)|faults?|condition|problems?|broken)\b", [
        ('Ask to see it working: switched on and run through its main functions for a few minutes, not just powered up.',
         set()),
        ('Look closely for damage: cracks, dents, rust, scorch marks, loose or missing parts and screws.', set()),
        ('Check the parts that wear or break first: buttons, keys, strings, hinges, seals, cables and plugs.', set()),
        ('Listen and smell: rattling, grinding, buzzing or a burning smell are warning signs.', set()),
        ('Ask about its history: how old it is, why they are selling, any repairs, and whether there is a receipt or '
         'manual.', set()),
        ('Look up the model online for recalls, common faults and a fair price before you agree.', set()),
        ('Pay in a way that gives you some protection, and meet where you can test it properly.', set()),
    ], ''),
    'compare_areas': (r"\b(?:compar\w+|choos\w+|decid\w+ between|pick\w*) (?:\w+ ){0,3}(?:neighbou?rhoods?|areas|towns|"
                      r"suburbs|places to live|districts|parts of town)\b", [
        ('Visit at different times: a weekday morning, an evening and a weekend; noise, parking and how safe it feels '
         'all change.', set()),
        ('Do your real commute from each one at rush hour.', set()),
        ('Walk around: shops, parks, cafés, and how well kept the streets and buildings are.', set()),
        ('Check the numbers online: rents or prices, local taxes, crime maps, flood risk and school reports.', set()),
        ('Talk to people who live there: a shopkeeper, a neighbour, or local online groups.', set()),
        ('List what matters most to you (quiet, transport, schools, nightlife) and score each area against it.', set()),
    ], ''),
    'backlog': (r"\b(?:sort(?:ing)? (?:through|out)|go(?:ing)? through|clear(?:ing)? (?:out )?|declutter\w*|tackl\w*|"
                r"deal(?:ing)? with)\b.{0,50}\b(?:papers?|paperwork|documents|emails?|newsletters?|inbox|files|photos|"
                r"mail|boxes|receipts)\b|\bunread (?:emails?|newsletters?|messages)", [
        ('Set a timer and decide each item once: keep, act on, or bin. No "maybe" pile.', set()),
        ('Sort by type or sender first (bank, tax, house, medical), so similar things are decided together.', set()),
        ('For email: search by sender or for "unsubscribe", select everything from one sender and archive or delete it in '
         'one go, then unsubscribe from what you never read.', set()),
        ('Know what to keep: tax records and payslips for as long as the rules require, property, pension and insurance '
         'papers, and warranties for things you still own. Most old statements and letters can go.', set()),
        ('Shred anything with your name, address, account numbers or signature; recycle the rest.', set()),
        ('Scan or photograph the few things you want to keep but do not need on paper.', set()),
        ('Stop it building up again: one place for new papers, and a ten-minute clear-out each week.', set()),
    ], ''),
    'memories': (r"\b(?:document\w*|record\w*|preserv\w*|captur\w*|keep\w*|sav(?:e|ing))\b.{0,40}\b(?:memories|first "
                 r"year|milestones?|travels?|trips?|holidays?|childhood|growing up)\b|\bmemories\b", [
        ('Keep it small and regular: one photo and one line a week, or a short note on the same date each month.', set()),
        ('Pick your best few photos soon after, and delete the rest so the good ones do not get buried.', set()),
        ('Make a photo book or print an album once a year or after each trip.', set()),
        ('Keep a memory box for tickets, maps, a first drawing or a hospital band.', set()),
        ('Write captions while you still remember: who, where, and what was funny.', set()),
        ('Put the year’s short video clips together into one film.', set()),
        ('Frame one or two favourites so you see them every day.', set()),
    ], ''),
    'far_celebrate': (r"\bcelebrat\w*\b.{0,60}\b(?:from (?:afar|a distance|across|abroad|another)|long[- ]distance|far "
                      r"away|remotely|across the (?:country|world))|\b(?:long[- ]distance|far away) (?:friend|family)", [
        ('Send something to their door on the day: a card, flowers, a cake or a meal delivery.', {'buy'}),
        ('Set up a video call party with friends and raise a toast at an agreed time.', set()),
        ('Collect messages or short videos from friends and family and give them as one surprise.', set()),
        ('Post a care package of things that mean something: favourite snacks, a photo, a handwritten note.', set()),
        ('Plan a visit and send the plan or the tickets as the present.', set()),
        ('Watch the same film or play an online game together at the same time.', set()),
    ], ''),
    'save_uneven': (r"\bsav\w+\b.{0,60}\b(?:irregular|variable|var(?:y|ies)|uneven|freelanc\w*|self-employed|gig|"
                    r"commission|fluctuat\w*|unpredictable)|\b(?:irregular|variable|uneven|unpredictable) (?:income|pay)",
                    [
        ('Budget from your lowest normal month, not your average one.', set()),
        ('Save a percentage of every payment as it arrives (say 10 percent), rather than a fixed sum.', set()),
        ('Build a buffer account holding a month of essential bills, and pay yourself a steady amount from it.', set()),
        ('Move the savings the day money arrives, before you can spend it.', set()),
        ('In good months, put most of the extra aside before you spend any of it.', set()),
        ('If you are self-employed, keep the tax money in a separate account.', set()),
    ], ''),
    'cold_feet': (r"\b(?:warm(?:ing)? (?:up )?(?:my |your |cold )?(?:feet|hands|toes)|cold (?:feet|hands|toes))\b", [
        ('Put on thick socks (wool is best) for a while before bed, and take them off if you get too hot.', set()),
        ('Soak your feet in warm, not hot, water for ten minutes, then dry them well.', set()),
        ('Put a hot-water bottle or wheat bag in its cover at the foot of the bed.', set()),
        ('Move a little: walk around, rise up and down on your toes, or rub your feet briskly.', set()),
        ('Have a warm drink and keep the bedroom comfortably warm.', set()),
    ], 'If your feet are often cold, numb or change colour, mention it to a doctor; and if you have diabetes or numb '
       'feet, do not use hot-water bottles on them.'),
    'more_veg': (r"\b(?:more (?:fib(?:re|er)|veg\w*|greens|vegetables|fruit|whole ?grains?|plants)|fib(?:re|er) and greens|"
                 r"greens (?:in|into))\b", [
        ('Add a handful of spinach or frozen peas to what you already cook: pasta sauce, curry, soup, eggs.', set()),
        ('Swap to wholegrain: brown rice, wholemeal bread and pasta, oats for breakfast.', set()),
        ('Add beans or lentils to stews, wraps and salads, or serve them as a side; tinned ones are fine.', set()),
        ('Blend greens into smoothies, sauces or pesto.', set()),
        ('Snack on fruit, carrot sticks with hummus, or a small handful of nuts.', set()),
        ('Fill half your plate with vegetables first, roasted, stir-fried or steamed.', set()),
        ('Keep frozen vegetables and berries in; they are cheap, they keep, and they are just as nutritious.', set()),
    ], 'Add fibre gradually and drink enough water, or it can cause bloating.'),
}
FAMILIES = {k: (re.compile(rx, re.I), pts, note) for k, (rx, pts, note) in FAMILIES.items()}

# families whose goal words have other senses: the request must also name the kind of thing they are for ("feel
# calmer" is about a person unless a room is named; "boring" is about food only when food is named)
SPACE = (r"\b(?:room|bedroom|living room|lounge|flat|apartment|house|home|space|office|desk|workspace|corner|hallway|"
         r"hall|landing|stairs|studio|dorm|cabin|tent|kitchen|bathroom|basement|cellar|loft|attic|nook|balcony|garden|"
         r"porch|caravan|airbnb|rental)s?\b")
FOOD = (r"\b(?:rice|beans|pasta|veg\w*|chicken|turkey|tofu|potato\w*|oats|porridge|yog\w*|noodles|lentils|grains?|quinoa|"
        r"eggs?|salads?|soups?|meals?|food|dish\w*|dinners?|lunch\w*|breakfasts?|sandwich\w*|fish|meat|chickpeas|"
        r"broccoli|cauliflower|greens|steamed|boiled|roasted|sauce|stew|curry|bread|toast|cooking)\b")
TRAVEL = r"\b(?:train|bus|coach|car|flight|plane|ride|journey|drive|trip|commute|ferry|boat|crossing|voyage)\b"
OUT = (r"\b(?:waiting|wait|restaurants?|caf[eé]s?|queues?|in line|appointments?|doctor'?s?|dentist|airports?|flights?|"
       r"planes?|trains?|car|journey|church|wedding|shops?|shopping|outings?|pubs?|eating out|meal out)\b")
NEED = {'cosy': SPACE, 'brighter': SPACE, 'freshen': SPACE, 'flavour': FOOD, 'journey': TRAVEL, 'kids_busy': OUT,
        'routine': r"\b(?:week|workweek|work week|weekdays?|weekends?|mondays?|tuesdays?|wednesdays?|thursdays?|fridays?|"
                   r"saturdays?|sundays?|mornings?|evenings?|bedtime|night before)\b"}
NEED = {k: re.compile(v, re.I) for k, v in NEED.items()}
# the more specific family wins when two match ("store blankets in a tiny studio" is storage, not a cosy room)
ORDER = ['leftovers', 'bills', 'cold_feet', 'more_veg', 'used', 'compare_areas', 'save_uneven', 'far_celebrate',
         'kids_busy', 'kids_home', 'names', 'track', 'backlog', 'storage', 'sharing', 'group_trip', 'break', 'journey', 'engaging',
         'slides', 'memories', 'freshen', 'brighter', 'flavour', 'cosy', 'routine']


def read(text):
    """(family, number wanted, the request after the ask verb) for a request for ways towards a goal, or None."""
    m = ASK.match((text or '').strip())
    if not m:
        return None
    goal = m.group('goal')
    whole = m.group('adj') + ' ' + goal
    fits = lambda f, t: FAMILIES[f][0].search(t) and (f not in NEED or NEED[f].search(text))
    family = next((f for f in ORDER if f != 'routine' and fits(f, goal)), None)
    if family is None and re.match(r"(?i)habit|task|prep|evening|morning|thing|rule", m.group('kind')) \
            and fits('routine', whole):
        family = 'routine'                             # "five small Sunday evening habits": habits for a time of the week
    if family is None:
        return None
    n = (m.group('n') or '').lower()
    want = COUNTS.get(n) or (int(n) if n.isdigit() else 5)
    return family, want, text.strip()[m.start('n') if m.group('n') else m.start('adj'):]


def _swap_person(text):
    swaps = {"i'm": "you're", "i've": "you've", "i'd": "you'd", "i": "you", "my": "your", "me": "you", "myself": "yourself",
             "we're": "you're", "we": "you", "our": "your", "us": "you"}
    return re.sub(r"(?i)\b(?:i'm|i've|i'd|i|my|me|myself|we're|we|our|us)\b", lambda m: swaps[m.group(0).lower()], text)


# words of any request for ways, which say nothing about which points fit
COMMON = {w[:5] for w in '''simple simply easy quick fast smart clever reliable realistic small little good best ways
tips habits ideas steps make feel keep without with that this your their there when where what before after into from
have more less very really actually things straightforward method methods creative meaningful practical useful
fun thoughtful gentle store storing storage organise organize organising organizing'''.split()}

WORDS = {1: 'one', 2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven'}


def answer(text):
    """A numbered list of ways for the goal asked about, kept to the request's limits, or None."""
    got = read(text)
    if got is None:
        return None
    family, want, rest = got
    _, points, note = FAMILIES[family]
    gone = {tag for rx, tag in LIMITS if rx.search(text)}
    keep = [p for p, tags in points if not tags & gone]
    if len(keep) < min(want, 3):
        return None
    single = re.match(r"(?i)(?:a|an|one)\s(?!few\b|couple\b)", rest)
    # points that speak to what was named come first ("pots, pans and lids" -> nest them and stand lids on edge;
    # "different room sizes" -> split by use); the authored order breaks ties
    asked = {w[:5] for w in re.findall(r"[a-z]{4,}", rest.lower())} - COMMON
    has = {p: {w[:5] for w in re.findall(r"[a-z]{4,}", p.lower())} for p in keep}
    df = {w: sum(w in s for s in has.values()) for w in asked}
    score = lambda p: sum(1 / df[w] for w in asked & has[p])     # a word few points share says more
    keep = sorted(keep, key=lambda p: -score(p))[:want]
    head = _swap_person(rest.rstrip(' ?.!'))
    if single:
        lead = f"Here's {head}:"                       # "a simple way to store ...": one way, in steps
    else:
        head = re.sub(r"(?i)^(?:a few|a couple of|two|three|four|five|six|seven|[1-7])\b", WORDS.get(len(keep), ''),
                      head).strip()
        lead = f"Here are {head}:"
    out = lead + '\n\n' + '\n'.join(f'{i}. {p}' for i, p in enumerate(keep, 1))
    return out + (f'\n\n{note}' if note else '')
