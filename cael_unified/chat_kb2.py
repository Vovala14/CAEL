"""Hand-written answer patterns, part 2 (0.4.6, 2026-11-30): topic jokes, limericks, two-sentence scary stories,
slogans, toasts, names, more how-to topics, CAEL's own view of itself, and worked examples for follow-ups.
Used by chat_tasks2.py. Fixed, checked texts only."""

JOKES = {
    'programmer': (r'programm(?:er|ers|ing)|coders?|coding|developers?|software|computers?|code|sql|python', [
        'Why do programmers prefer dark mode? Because light attracts bugs.',
        "How many programmers does it take to change a light bulb? None. That's a hardware problem.",
        "A SQL query walks into a bar, goes up to two tables and asks: \"Can I join you?\"",
        "There are 10 kinds of people in the world: those who understand binary and those who don't."]),
    'cat': (r'cats?|kittens?|kitty', [
        'Why was the cat sitting on the computer? To keep an eye on the mouse.',
        'What do you call a pile of kittens? A meowtain.',
        "Why don't cats play poker in the jungle? Too many cheetahs."]),
    'dog': (r'dogs?|pupp(?:y|ies)', [
        'What do you call a dog magician? A labracadabrador.',
        "Why did the dog sit in the shade? He didn't want to be a hot dog.",
        "What do you call a dog that can tell the time? A watchdog."]),
    'math': (r'maths?|mathematics|numbers?|algebra', [
        'Why was six afraid of seven? Because seven eight nine.',
        "Parallel lines have so much in common. It's a shame they'll never meet.",
        'Why did the student wear glasses in maths class? To improve di-vision.']),
    'science': (r'science|chemistry|physics|scientists?|atoms?|biology', [
        "I'd tell you a chemistry joke, but I know I wouldn't get a reaction.",
        'Never trust an atom. They make up everything.',
        "What did the biologist wear on a first date? Designer genes."]),
    'food': (r'food|cooking|chefs?|pizza|vegetables?|fruit|cheese|bread', [
        "I'm on a seafood diet. I see food and I eat it.",
        'Why did the tomato blush? It saw the salad dressing.',
        "What do you call cheese that isn't yours? Nacho cheese."]),
    'music': (r'music|musicians?|piano|guitar|songs?|bands?', [
        "Why couldn't the string quartet find their composer? He was Haydn.",
        "What's a skeleton's favourite instrument? The trom-bone.",
        "Why did the pianist keep banging his head on the keys? He was playing by ear."]),
    'school': (r'school|teachers?|students?|homework|class', [
        'Why did the student eat his homework? The teacher said it was a piece of cake.',
        "Why was the maths book sad? It had too many problems.",
        'What do you call a teacher who never says your name right? Miss Pronounce.']),
    'doctor': (r'doctors?|nurses?|hospital|medicine', [
        "\"Doctor, I feel like a pair of curtains.\" \"Well, pull yourself together.\"",
        "\"Doctor, I've broken my arm in two places.\" \"Then stop going to those places.\""]),
    'space': (r'space|astronauts?|planets?|moon|stars?|sun|nasa', [
        'How do you organise a space party? You planet.',
        "Why did the Sun go to school? To get brighter.",
        "What did the astronaut say when he crashed into the Moon? \"I Apollo-gise.\""]),
    'coffee': (r'coffee|tea|espresso|latte', [
        'How does a coffee bean say goodbye? "See you latte!"',
        "Why did the coffee file a police report? It got mugged."]),
    'work': (r'work|office|boss|jobs?|meetings?|mondays?', [
        "I told my boss three companies were after me and I needed a raise. He asked which ones. I said: gas, electricity and water.",
        "Why did the scarecrow get a promotion? He was outstanding in his field."]),
    'animal': (r'animals?|cows?|bears?|fish|birds?|elephants?|ducks?|frogs?', [
        'What do you call a sleeping bull? A bulldozer.',
        "Why do fish live in salt water? Because pepper makes them sneeze.",
        "What do you call a bear with no teeth? A gummy bear."]),
    'history': (r'history|historians?|kings?|knights?|medieval|romans?', [
        "Why were the Middle Ages called the Dark Ages? Because there were so many knights.",
        "Why did the Romans build straight roads? So their soldiers wouldn't go around the bend."]),
}

LIMERICKS = {
    'cat': (r'cats?|kittens?', 'There once was a cat known as Lou,\nWho slept in a size-seven shoe.\nWhen her owner came near,\nShe would flatten one ear\nAnd say, "This is mine now, not you."'),
    'dog': (r'dogs?|pupp(?:y|ies)', 'A dog who adored chasing balls\nWould bounce them off ceilings and walls.\nHe would fetch them once more,\nTrack the mud on the floor,\nThen nap through the family\'s calls.'),
    'coffee': (r'coffee|espresso|caffeine', 'A woman who lived on espresso\nSaid, "Mornings are hard, I confess so.\nWithout my first cup\nI can\'t even get up,\nAnd with six I am more of a mess, though."'),
    'programmer': (r'programm(?:er|ing)|coders?|coding|developers?|computers?|bugs?', 'A coder who worked through the night\nSwore the bug would be gone before light.\nWhen the sun had come up\nAnd she\'d drained her fifth cup,\nShe found one missing bracket. Just right.'),
    'sea': (r'sea|ocean|sailors?|boats?|ships?', 'A sailor set out on the sea\nWith a kettle, a map and some tea.\nWhen the waves grew too tall,\nHe said, "Never mind all,\nThere is nowhere I\'d rather be."'),
    'rain': (r'rain|rainy|storms?|weather', 'A girl who was fond of the rain\nWould dance down the length of the lane.\nWhen her friends ran inside,\nShe just laughed and replied,\n"I\'m not sugar, I won\'t melt again!"'),
    'bird': (r'birds?|parrots?|owls?|flying', 'A bird who was learning to fly\nTook a look at the wide, open sky.\nShe flapped once or twice,\nSaid, "Well, this is nice!"\nAnd was off with a cheerful goodbye.'),
}

HORROR = [
    'Every night I still set two plates, out of habit, for my husband who died in March. Tonight, someone had eaten from the second one.',
    'The new smart lock texts me whenever the front door opens. It has just sent me three messages, and I am on holiday abroad.',
    'I finally finished the thousand-piece puzzle of our house. The last piece shows a face in my bedroom window.',
    'My reflection blinked a moment after I did. Then it smiled, and I did not.',
    'The babysitter called to ask when we would be home, because the kids keep asking about the man upstairs. We live in a bungalow.',
]

SLOGANS = {
    'bakery': (r'bak(?:ery|eries|er|ed goods)|cakes?|bread shop|patisserie', ['Baked fresh, loved fast.', 'Rise and shine, the ovens are on.', 'Every crumb, made from scratch.']),
    'gym': (r'gym|fitness|workout|crossfit', ['Stronger every visit.', 'Show up. Sweat. Repeat.', 'Your best self starts here.']),
    'coffee shop': (r'coffee|caf[eé]|espresso bar', ['Good mornings, poured daily.', 'Life happens, coffee helps.', 'Brewed for the moments in between.']),
    'restaurant': (r'restaurant|diner|bistro|food truck', ['Come hungry, leave happy.', 'Made like home, served like a treat.', 'Good food, good company.']),
    'bookstore': (r'book ?(?:store|shop)|library', ['Find your next favourite story.', 'Lost in a good book? We have the map.', 'Pages for every kind of reader.']),
    'cleaning company': (r'cleaning|cleaners?|maid', ['We clean, you relax.', 'Spotless, every time.', 'Come home to clean.']),
    'florist': (r'florist|flower shop|flowers', ['Say it with something blooming.', 'Fresh flowers for every feeling.', 'Little bunches of happiness.']),
    'pet shop': (r'pet ?(?:shop|store)|pets|dog groom\w*|vet', ['Happy pets, happy homes.', 'Everything for your best friend.', 'Tails will wag.']),
    'tech startup': (r'tech|startup|software|app|it company', ['Simple tools for big ideas.', 'Technology that just works.', 'Built for what\'s next.']),
    'hair salon': (r'hair|salon|barber', ['Leave looking like yourself, only better.', 'Good hair days, every day.', 'Cut, colour, confidence.']),
    'ice cream shop': (r'ice ?cream|gelato|frozen yogh?urt', ['Life is short, get the extra scoop.', 'Cool treats, warm smiles.', 'One scoop is never enough.']),
    'pizza place': (r'pizz(?:a|eria)', ['Hot, fresh and by the slice.', 'Pizza the way it should be.', 'Every slice, a little happiness.']),
    'yoga studio': (r'yoga|pilates|meditation', ['Breathe in, slow down.', 'Find your balance.', 'Strength, calm, and room to stretch.']),
    'car wash': (r'car wash|car cleaning|detailing', ['Drive in dirty, roll out shining.', 'Your car will thank you.', 'Shine time.']),
}

TOASTS = {
    'wedding': (r'wedding|bride|groom|married|marriage', 'Good evening, everyone. For those I haven\'t met, I\'m [your name], and I\'ve been [name]\'s friend for [number] years. '
                'In that time I\'ve seen [name] at their best and at 3 a.m. after a missed train, and I can tell you that I have never seen them as happy as they are with [partner]. '
                '[One short, warm story about the couple.] [Partner], thank you for loving my friend the way you do. '
                'So please raise your glasses: to [name] and [partner], to a lifetime of laughter, patience and adventures together. Cheers!'),
    'anniversary': (r'anniversary', 'Could everyone raise a glass? [Number] years ago, [names] promised to share their lives, and they have done it with more patience, kindness and humour than anyone could ask for. '
                    'They showed us what love looks like on ordinary days, not only special ones. [One short memory.] '
                    'To [names]: thank you for everything you have given us. Here\'s to many more years together. Cheers!'),
    'birthday': (r'birthday|turning \d+|\d+(?:st|nd|rd|th) birthday', 'Can I have everyone\'s attention for a moment? We\'re here for [name], who makes every room [warmer / louder / funnier] just by walking in. '
                 '[One short story that shows who they are.] [Name], may this year bring you everything you\'ve been working for, and a few surprises too. '
                 'Everyone, to [name]! Happy birthday!'),
    'retirement': (r'retire\w*', 'Tonight we celebrate [name], who has spent [number] years [making this place better / keeping us all sane]. '
                   '[One thing they did that people will remember.] We\'ll miss your [quality], but we\'re happy you finally get time for [hobby]. '
                   'Please raise your glasses: to [name], and a long, happy retirement!'),
    'graduation': (r'graduat\w*|degree', 'To [name]: all those late nights, deadlines and cups of coffee led to today. We are so proud of you. '
                   'Wherever you go next, keep that curiosity and determination. To the graduate!'),
}

NAMES = {
    'dog': (r'dogs?|pupp(?:y|ies)', ['Max', 'Luna', 'Charlie', 'Bella', 'Cooper', 'Daisy', 'Milo', 'Rosie'],
            ['Biscuit', 'Pickle', 'Waffles', 'Juniper', 'Atlas', 'Clementine', 'Mochi', 'Ziggy', 'Pretzel', 'Odin']),
    'cat': (r'cats?|kittens?', ['Luna', 'Oliver', 'Milo', 'Bella', 'Leo', 'Chloe', 'Simba', 'Lily'],
            ['Miso', 'Pumpernickel', 'Saffron', 'Tofu', 'Marmalade', 'Pixel', 'Wasabi', 'Ottoline', 'Sir Purrcival', 'Nutmeg']),
    'fish': (r'fish|goldfish|betta', ['Bubbles', 'Nemo', 'Goldie', 'Finn'], ['Captain Flounder', 'Sushi', 'Gill Bates', 'Splash', 'Neptune']),
    'hamster': (r'hamsters?|guinea pigs?|rabbits?|bunn(?:y|ies)', ['Peanut', 'Nibbles', 'Hazel', 'Coco'], ['Biscotti', 'Mr Whiskers', 'Toffee', 'Pippin', 'Dumpling']),
    'boat': (r'boats?|yachts?', ['Sea Breeze', 'Serenity', 'Wanderer', 'Freedom'], ['Knot Working', 'Seas the Day', 'Reel Therapy', 'Unsinkable II', 'Wave Runner']),
    'team': (r'team|squad|quiz team|trivia team', ['The Thunderbolts', 'The Trailblazers', 'The Mavericks', 'Team Phoenix'],
             ['Quizteama Aguilera', 'The Smarty Plants', 'Les Quizerables', 'Know It Owls', 'The Fact Hunt']),
    'band': (r'band|music group', ['The Midnight Signal', 'Paper Lanterns', 'Velvet Static', 'North of June'],
             ['The Velvet Hours', 'Copper Moon', 'Glass Animals of Tuesday', 'Static Bloom', 'The Lost Radios']),
    'plant': (r'plants?|succulents?|cactus', ['Fernando', 'Leafy', 'Spike', 'Groot'], ['Planty McPlantface', 'Aloe Vera Wang', 'Kale Mary', 'Sprout Springsteen', 'Fern Gully']),
}

# more how-to topics: same shape as chat_kb.TIPS (pattern, [(tip, more)])
TIPS_MORE = {
    'improve your credit score': (r'(?:improve|raise|boost|build|increase|fix|repair)\s+(?:my |your |a )?credit(?: score| rating)?|credit score', [
        ('Pay every bill on time', 'Payment history is the biggest part of most credit scores. Set up automatic minimum payments so nothing is ever late, then pay more by hand.'),
        ('Keep card balances low', 'Use well under 30% of your credit limits (under 10% is better). Paying the balance before the statement date lowers the reported use.'),
        ('Check your credit report for errors', 'Get your free reports (in the US at annualcreditreport.com; in the UK from Experian, Equifax or TransUnion) and dispute anything wrong.'),
        ('Keep old accounts open', 'A longer credit history helps; closing your oldest card can shorten it and raise your usage ratio.'),
        ('Apply for new credit sparingly', 'Each application can cause a small, temporary dip. Space them out.'),
        ('Register to vote (UK) or become an authorised user (US)', 'In the UK being on the electoral roll helps lenders confirm who you are; in the US being added to a trusted person\'s old card can add history.'),
    ]),
    'get over a breakup': (r'(?:get over|deal with|cope with|recover from|move on from|handle|survive)\s+(?:a |my |the )?(?:break ?up|ex\b|divorce)|heart ?broken|broken heart|breakup', [
        ('Let yourself feel it', 'Sadness, anger and relief can all come at once. Crying or being low for a while is normal and does not mean you are stuck.'),
        ('Limit contact for a while', 'Mute or unfollow them for now and avoid checking their profiles; every look reopens the wound.'),
        ('Lean on your people', 'Spend time with friends and family, even when you do not feel like it. Saying how you feel out loud helps.'),
        ('Look after the basics', 'Sleep, regular meals, a daily walk or exercise. They make a real difference to mood.'),
        ('Do something that is just yours', 'Pick up a hobby, a class or a project you put off. It rebuilds a sense of who you are on your own.'),
        ('Give it time and get help if needed', 'It usually gets easier week by week. If you feel hopeless for weeks or it stops you functioning, talk to a doctor or counsellor.'),
    ]),
    'be more confident': (r'(?:be|feel|become|get)\s+more confident|(?:build|boost|improve|gain|increase|have)\s+(?:my |more |your )?(?:self[- ])?confidence(?! in (?:my|the|our|your) (?:code|data|model|results))|self[- ]esteem|confidence(?!(?:in (?:my|the|our|your) (?:code|data|model|results|estimate)|interval|level|score))', [
        ('Keep small promises to yourself', 'Confidence grows from evidence. Set small goals (a walk, a page, one call) and do them; each one is proof you can rely on yourself.'),
        ('Practise the scary thing in small steps', 'Speak up once in a meeting, then twice. Avoiding things keeps the fear big; doing them in doses shrinks it.'),
        ('Watch your self-talk', 'Notice harsh thoughts like "I always mess up" and answer them the way you would answer a friend.'),
        ('Use confident body language', 'Stand tall, keep your head up, slow your speech and make eye contact. It changes how others react, which feeds back into how you feel.'),
        ('Prepare well', 'Much confidence is preparation: rehearse the presentation, know your facts, plan what to say.'),
        ('Stop comparing yourself with others', 'Compare yourself with who you were last year instead; that is a race you can win.'),
    ]),
    'write a good CV': (r'(?:write|improve|make|update|fix)\s+(?:a |my |your )?(?:good |better |strong )?(?:cv|resume|résumé)|(?:cv|resume|résumé)', [
        ('Keep it short and clear', 'One to two pages, a clean layout, consistent fonts and dates. Recruiters often skim a CV in under a minute.'),
        ('Start with a short profile', 'Two or three lines on who you are, your main skills and the job you want.'),
        ('Show results, not duties', 'Write "cut response times by 30%" rather than "responsible for customer service". Start lines with strong verbs and use numbers.'),
        ('Tailor it to each job', 'Mirror the key skills and words from the job advert; many companies use software that scans for them.'),
        ('List the most recent experience first', 'With job title, employer, dates and two to five achievement bullets each.'),
        ('Proofread and get a second opinion', 'Typos cost interviews. Read it aloud and ask someone else to check it.'),
    ]),
    'write a cover letter': (r'(?:write|improve)\s+(?:a |my )?(?:good )?cover letter|cover letter', [
        ('Address a real person', 'Find the hiring manager\'s name if you can; "Dear Hiring Manager" is the fallback.'),
        ('Open with why this job', 'One or two sentences on the role and why it excites you at this company specifically.'),
        ('Give two or three proof points', 'Short examples of results that match what they need, with numbers where possible.'),
        ('Keep it to one page', 'Three or four short paragraphs is plenty.'),
        ('End with a clear next step', 'Say you would welcome an interview and thank them for their time.'),
    ]),
    'care for a succulent or cactus': (r'(?:care for|take care of|look after|keep alive|grow)\s+(?:a |my |your )?(?:succulents?|cact(?:us|i|uses)|aloe(?: vera)?)|(?:succulents?|cact(?:us|i|uses)) care', [
        ('Give it lots of light', 'A bright, sunny window is best (south-facing in the northern hemisphere). Stretching, pale growth means it needs more light.'),
        ('Water deeply but rarely', 'Soak the soil, then let it dry out completely before watering again: about every one to two weeks in summer, every three to four weeks in winter. Overwatering kills more succulents than anything else.'),
        ('Use a pot with a drainage hole', 'Water must be able to escape; sitting in water rots the roots.'),
        ('Use gritty, fast-draining soil', 'Cactus and succulent compost, or ordinary compost mixed with plenty of grit or perlite.'),
        ('Feed lightly in the growing season', 'A diluted cactus fertiliser once a month in spring and summer is enough; none in winter.'),
    ]),
    'look after houseplants': (r'(?:care for|take care of|look after|keep alive)\s+(?:my |your )?(?:house ?plants?|indoor plants?|plants?)|keep (?:my )?plants alive', [
        ('Match the plant to the light', 'Check whether your plant wants bright direct light, bright indirect light or shade, and place it accordingly.'),
        ('Water when the top of the soil is dry', 'Push a finger 2 to 3 cm into the soil; if it is dry, water until it runs out of the drainage hole. Most plants die from too much water, not too little.'),
        ('Use pots with drainage holes', 'Empty the saucer after watering so roots do not sit in water.'),
        ('Feed in spring and summer', 'A liquid houseplant fertiliser every two to four weeks while the plant is growing.'),
        ('Watch the leaves', 'Yellow, soggy leaves usually mean too much water; crispy brown edges mean too little water or dry air.'),
    ]),
    'negotiate a lower price on a car': (r'negotiat\w*\s+(?:a |the )?(?:lower |better )?(?:price|deal)?\s*(?:on|for)?\s*(?:a |my |the )?(?:new |used )?car|car (?:price )?negotiat\w*|haggle\b.{0,20}\bcar', [
        ('Know the real market price', 'Look up what the same model, year and mileage sells for on several sites, and get quotes from more than one dealer.'),
        ('Arrange financing first', 'A pre-approved loan from your bank or credit union lets you compare with the dealer\'s offer and stops them hiding costs in the monthly payment.'),
        ('Negotiate the total price, not the monthly payment', 'Ask for the out-the-door price including all fees. A low monthly payment can hide a long, expensive loan.'),
        ('Treat the trade-in separately', 'Get a price for your old car elsewhere first, and only discuss it after agreeing the new price.'),
        ('Be ready to walk away', 'Politely leaving is your strongest move; dealers often call back with a better offer. The end of the month or quarter can help too.'),
    ]),
    'prepare for a marathon': (r'(?:prepare|train|get ready)\s+for\s+(?:a |my |the )?(?:first )?(?:marathon|half[- ]marathon)|marathon training', [
        ('Build a base first', 'Be able to run comfortably for about 30 to 45 minutes, several times a week, before starting a marathon plan.'),
        ('Follow a 16 to 20 week plan', 'Increase your weekly distance gradually (about 10% a week), with an easier week every third or fourth week.'),
        ('Do one long run a week', 'Slowly build it up to about 30 to 32 km a few weeks before the race, at an easy, conversational pace.'),
        ('Practise race-day fuel', 'Try gels, drinks and breakfast during long runs, never something new on race day.'),
        ('Taper and rest', 'Cut your training back over the last two to three weeks so you start fresh. Get proper running shoes, and see a doctor first if you have health concerns.'),
    ]),
    'meditate': (r'(?:start |learn (?:to |how to )?|begin )?meditat(?:e|ing|ion)', [
        ('Start with five minutes', 'Sit comfortably, set a timer and begin small; daily beats long.'),
        ('Focus on your breath', 'Notice the air going in and out. When your mind wanders, which it will, gently bring it back. That return is the practice.'),
        ('Use a guided session', 'Free apps and videos (Insight Timer, Medito, or YouTube) talk you through it.'),
        ('Pick a regular time', 'After waking or before bed, so it becomes a habit.'),
    ]),
    'wake up early': (r'wake up (?:early|earlier)|get up (?:early|earlier)|become a morning person', [
        ('Move your wake-up time gradually', 'Shift it 15 minutes earlier every few days instead of all at once.'),
        ('Go to bed earlier, not just set the alarm earlier', 'Keep seven to nine hours of sleep.'),
        ('Get light straight away', 'Open the curtains or go outside; morning light resets your body clock.'),
        ('Put the alarm across the room', 'You have to get up to switch it off.'),
        ('Give yourself a reason', 'A good breakfast, exercise or quiet time you look forward to.'),
    ]),
    'quit smoking': (r'(?:quit|stop|give up)\s+(?:smoking|cigarettes|vaping|nicotine)', [
        ('Set a quit date', 'Pick a day in the next two weeks and tell friends and family.'),
        ('Use nicotine replacement or medication', 'Patches, gum or prescribed medicines roughly double your chances; ask a pharmacist or doctor.'),
        ('Get free support', 'Stop-smoking services and quitlines (in the UK the NHS, in the US 1-800-QUIT-NOW) greatly improve success.'),
        ('Know your triggers', 'Coffee, alcohol, stress or breaks with smokers; plan what you will do instead.'),
        ('Expect cravings to pass', 'Most last only a few minutes; drink water, walk or chew gum until they fade. A slip is not failure: just start again.'),
    ]),
    'first date': (r'first date|go on a date|date tips', [
        ('Pick an easy setting', 'Coffee, a walk or a drink: somewhere you can talk and leave easily if needed.'),
        ('Ask open questions and listen', 'What they love doing, where they grew up, what they are looking forward to.'),
        ('Be yourself, a bit curious', 'You are finding out whether you like each other, not passing a test.'),
        ('Put the phone away', 'Full attention is attractive.'),
        ('Stay safe', 'Meet in public, tell a friend where you are, and arrange your own way home.'),
    ]),
    'keep a conversation going': (r'(?:keep|make) (?:a |the )?conversation(?:s)? (?:going|flowing)|small talk|better at (?:talking|conversation)', [
        ('Ask open questions', 'Questions starting with what, how or why invite more than a yes or no.'),
        ('Follow up on what they said', 'Pick up one detail: "You said you just got back from Spain, what was the best part?"'),
        ('Share a little about yourself', 'Then hand the conversation back with a question.'),
        ('Listen more than you talk', 'People remember feeling heard.'),
    ]),
    'learn to code': (r'learn (?:to |how to )?(?:code|program|programming)|start (?:coding|programming)|become a programmer', [
        ('Pick one language and stick with it', 'Python is the easiest start for most people; JavaScript if you want to build websites.'),
        ('Use a free structured course', 'CS50 from Harvard, freeCodeCamp, or the official Python tutorial.'),
        ('Code every day, even 30 minutes', 'Typing and running code teaches far more than watching videos.'),
        ('Build small projects early', 'A to-do list, a quiz game, a tip calculator. Projects make the ideas stick.'),
        ('Learn to read error messages', 'They usually tell you the line and the problem. Search the exact message when stuck.'),
    ]),
    'stay motivated': (r'(?:stay|get|be|keep) motivated|motivation|feel unmotivated|lack of motivation', [
        ('Make the goal concrete', '"Run 5 km by June" works better than "get fit".'),
        ('Rely on habits more than feelings', 'Motivation comes and goes; a fixed time and place keeps you going on low days.'),
        ('Start tiny', 'Five minutes is enough to begin; action often creates the motivation.'),
        ('Track your progress', 'Ticking days off a calendar makes progress visible and satisfying.'),
        ('Reward yourself', 'Pair the hard thing with something you enjoy.'),
    ]),
    'write an essay': (r'write (?:a |an |my )?(?:good |better )?essay|essay writing', [
        ('Answer the actual question', 'Underline the key words of the question and make sure every paragraph serves it.'),
        ('Plan before writing', 'Write your main argument in one sentence, then list three or four points that support it.'),
        ('Use a clear structure', 'An introduction with your argument, one point per paragraph with evidence, and a conclusion that ties it together.'),
        ('Back points with evidence', 'Quotes, data or examples, each followed by a sentence explaining why it matters.'),
        ('Edit after a break', 'Read it aloud the next day; cut repetition and fix unclear sentences.'),
    ]),
    'deal with grief': (r'(?:deal with|cope with|handle|get through)\s+(?:grief|loss|the death|losing)|grieving', [
        ('There is no right way to grieve', 'Waves of sadness, numbness, anger or guilt are all normal, and they can come back on anniversaries.'),
        ('Talk about the person', 'Sharing memories with people who knew them can be comforting.'),
        ('Accept help', 'Let friends bring food or help with tasks; people usually want to.'),
        ('Keep some routine', 'Regular meals, sleep and short walks help you get through the days.'),
        ('Reach out for support', 'Bereavement services, support groups or a counsellor can help. If you have thoughts of harming yourself, contact a doctor or a crisis line straight away.'),
    ]),
    'get rid of hiccups': (r'(?:get rid of|stop|cure)\s+(?:the |my )?hiccups', [
        ('Hold your breath', 'Breathe in, hold for about 10 seconds, then breathe out slowly. Repeat a few times.'),
        ('Sip cold water slowly', 'Or drink a glass of water while bending forward.'),
        ('Swallow a teaspoon of sugar', 'The grainy texture may reset the nerve involved.'),
        ('Breathe into a paper bag', 'Slowly, for a short while (never a plastic bag). Hiccups lasting more than 48 hours are worth seeing a doctor about.'),
    ]),
}

PERSONA = [
    (r'\b(?:do|can) you (?:have |feel |experience )?(?:feelings|emotions|feel (?:anything|pain|sad|happy|lonely))\b|\bare you (?:conscious|sentient|alive|self[- ]aware|real|a real person|human)\b|\bdo you (?:ever )?dream\b',
     'No. I\'m CAEL, a program built from rules, hand-written knowledge, small exact solvers and search, with no neural network. '
     'I don\'t feel, experience or want anything. When I say "I like" something, it\'s a friendly manner of speaking, not a feeling. '
     'I\'m happy to talk about consciousness itself, though: it\'s one of the most interesting open questions there is.'),
    (r'\bare you (?:better|smarter|cleverer|more intelligent|as good|as smart) (?:than|as) (?P<rival>chat ?gpt|gpt|siri|alexa|gemini|claude|copilot|google|llama|bard|a person|humans?)\b|\b(?:chat ?gpt|siri|alexa|gemini) (?:or|vs\.?) (?:you|cael)\b',
     None),
    (r'\bwhat is the meaning of life\b|\bwhat\'?s the meaning of life\b|\bmeaning of (?:life|it all)\b|\bwhy are we here\b',
     'There\'s no single agreed answer, which is part of what makes the question good. Some common answers: religions see meaning '
     'given by God; philosophers like Aristotle pointed to flourishing, living well and using your abilities; existentialists '
     'such as Sartre and Camus said we make our own meaning. Many people find it, in practice, in relationships, in work or '
     'craft they care about, in helping others and in curiosity.\n\nAnd according to The Hitchhiker\'s Guide to the Galaxy, it\'s 42.'),
    (r'\b(?:can|could|will) you help (?:me )?(?:with )?(?:my )?(?:homework|assignment|studying|study|revision)\b|\bhelp me (?:study|revise|with (?:my )?(?:homework|exam|test))\b',
     'Yes. Tell me the subject and paste the question. Here is what I can do well:\n\n'
     '- **Maths**: arithmetic, percentages, fractions, equations and word problems, step by step.\n'
     '- **Writing**: check grammar, shorten or rewrite sentences, suggest essay structures.\n'
     '- **Explanations**: science, history and general topics in simple words, with examples.\n'
     '- **Revision**: study techniques, and I can quiz you if you give me the facts to learn.\n\n'
     'I\'ll explain how to get the answer, not only give it, so you can do the next one yourself.'),
    (r'\bwhat (?:can\'?t|cannot|can not) you do\b|\bwhat are your limits\b|\bwhat are your limitations\b',
     'Honest limits: I have no neural network, so I don\'t write long, fluent text on any subject the way large models do. My knowledge is '
     'what is written into me plus what I can look up and check, so on many open questions I\'ll say I don\'t know rather than guess. '
     'I can\'t see images or hear audio, I can\'t act outside this chat, and I only remember what you tell me in the conversation.'),
]
RIVALS = {
    'siri': 'Siri and Alexa are voice assistants built into phones and speakers: they set timers, play music and control your devices, which I can\'t do.',
    'alexa': 'Siri and Alexa are voice assistants built into phones and speakers: they set timers, play music and control your devices, which I can\'t do.',
    'google': 'Google Search covers the whole web; I answer from a much smaller store and checked look-ups.',
    'a person': 'A person understands the world, feels and reasons far beyond anything I do.',
}

OPINIONS = [
    (r'pineapple on pizza|pineapple pizza|hawaiian pizza',
     'I\'m on team pineapple, as far as a program can be: sweet pineapple with salty ham is the same trick as melon and prosciutto. '
     'It was invented in Canada in 1962 by Sam Panopoulos, and it\'s still one of the great food debates. Where do you stand?'),
    (r'(?:opinion|think) (?:on|of|about) cats|do you like cats|cats\b.{0,10}\bopinion',
     'I think cats are great company: independent, funny and very good at sitting exactly where you need to be. '
     'Do you have one?'),
    (r'(?:opinion|think) (?:on|of|about) dogs|do you like dogs',
     'Dogs are hard not to like: loyal, enthusiastic and always pleased to see you. Do you have one?'),
    (r'(?:opinion|think) (?:on|of|about) (?:ai|artificial intelligence)',
     'AI tools can be very useful for writing, coding and research, but they also make confident mistakes, so it\'s worth checking '
     'what matters. I\'m a small non-neural one myself: I try to show my working and say when I don\'t know.'),
    (r'(?:opinion|think) (?:on|of|about) (?:coffee)',
     'Coffee is one of humanity\'s best ideas, in moderation: a good cup in the morning is hard to beat. How do you take yours?'),
]

WEEKEND = ('A few ideas, depending on your mood:\n\n'
           '**Get outside**\n- A hike or a long walk somewhere new\n- A bike ride or a picnic in the park\n- A farmers\' market or a street market\n\n'
           '**With people**\n- Cook a big dinner or a brunch for friends\n- A board-game or quiz night\n- A local event: a gig, a match or a festival\n\n'
           '**Low-cost and cosy**\n- A film marathon with homemade popcorn\n- Try a new recipe or bake something\n- A free museum or library event\n\n'
           '**Something new**\n- A beginner class (climbing, pottery, dance)\n- A day trip to a nearby town\n- Start a small project you keep putting off\n\n'
           'Tell me what you like doing, and who you\'ll be with, and I can narrow it down.')

ROUGH_DAY = ('I\'m sorry, that sounds like a draining day. Do you want to tell me what happened? Sometimes saying it out loud helps.\n\n'
             'If you\'d rather switch off, a few things that often help after a day like that: something to eat, a short walk or a shower, '
             'a message to a friend, and an early night. Tomorrow is a fresh start.')

EXAMPLES = {
    'gravity': 'Drop a ball and it falls to the ground: Earth\'s gravity pulls it down, speeding it up by about 9.8 m/s every second. '
               'The same pull keeps the Moon circling Earth, and the Sun\'s gravity keeps Earth in its orbit. The Moon\'s gravity pulling on the oceans causes the tides.',
    'photosynthesis': 'A sunflower in a field: its leaves take in carbon dioxide from the air and water drawn up from the roots, and use sunlight '
                      'to turn them into glucose, which it uses to grow taller. The oxygen it releases is part of the air you breathe.',
    'recursion': 'Factorial: 5! = 5 × 4!, and 4! = 4 × 3!, and so on down to 1! = 1 (the base case). In Python:\n\n'
                 '```python\ndef factorial(n):\n    if n == 1:\n        return 1\n    return n * factorial(n - 1)\n\nfactorial(5)  # 120\n```',
    'inflation': 'If a loaf of bread costs $2.00 this year and inflation is 5%, the same loaf costs about $2.10 next year. Your $100 then buys a little less than it did.',
    'compound interest': 'Put $1,000 in an account paying 5% a year. After year 1 you have $1,050. In year 2 you earn 5% on $1,050, not on $1,000, '
                         'so you have $1,102.50. After 10 years it is about $1,629, and after 30 years about $4,322, without adding a cent.',
    'interest': 'Borrow $1,000 at 10% a year for one year and you pay back $1,100; the extra $100 is the interest.',
    'mortgage': 'Buy a $300,000 home with a $60,000 deposit and borrow $240,000. At 5% over 25 years, the monthly payment is about $1,403, '
                'and over the whole term you pay about $181,000 in interest.',
    'api': 'A weather app on your phone does not measure the weather itself. It sends a request like "current weather in Paris" to a '
           'weather service\'s API and gets back data such as {"temp": 14, "sky": "cloudy"}, which it then displays.',
    'algorithm': 'Finding a word in a dictionary: open it in the middle, decide whether the word is before or after, then repeat with that half. '
                 'That step-by-step method is an algorithm (binary search).',
    'supply and demand': 'When a new phone launches and everyone wants one but stock is short, prices on resale sites shoot up. '
                         'Months later, when supply catches up and the hype fades, prices fall.',
    'opportunity cost': 'If you spend Saturday working an extra shift for $150, the opportunity cost is whatever else you gave up: a day at the beach with friends.',
    'metaphor': '"Time is a thief": it says time is a thief (not like one) to show how it takes things from us without our noticing.',
    'simile': '"She was as brave as a lion" or "He ran like the wind": a comparison using "like" or "as".',
    'irony': 'A fire station burning down, or a pilot who is afraid of heights: the opposite of what you would expect.',
    'idiom': '"It\'s raining cats and dogs" means it is raining heavily; "break a leg" means good luck. The meaning is not the literal words.',
    'black hole': 'Sagittarius A*, at the centre of our galaxy, is a black hole about 4 million times the mass of the Sun; in 2022 astronomers released an image of the glowing gas around it.',
    'climate change': 'Since about 1880 the world has warmed about 1.2 °C, and the warmest years on record have all come in the last decade. Mountain glaciers such as those in the Alps have shrunk dramatically.',
    'vaccine': 'The measles vaccine: two doses teach the immune system to recognise the measles virus, protecting about 97% of people for life.',
    'electricity': 'When you switch on a lamp, the switch closes a loop of wire, electrons flow from the socket through the bulb and back, and the bulb\'s filament or LED turns that energy into light.',
    'dna': 'Your eye colour: genes in your DNA carry instructions for how much pigment (melanin) the iris makes, which is why eye colour runs in families.',
    'machine learning': 'Your email spam filter: it learned from millions of emails marked "spam" or "not spam" which words and patterns usually mean spam, and now sorts new emails by itself.',
    'encryption': 'When you shop online over HTTPS, your card number is scrambled with a key before it leaves your computer; anyone intercepting it sees only random-looking characters.',
}
