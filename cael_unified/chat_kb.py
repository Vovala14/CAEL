"""Hand-written answer patterns for everyday chat (0.4.6, 2026-11-30): comparisons, tip lists with a "more" line per
tip, short factual lists, recommendations, health basics, social scripts, simple explanations and city day plans.
Used by chat_tasks.py. Every entry is a fixed, checked text; nothing here is generated or retrieved."""

# ------------------------------------------------------------------------------------------------- comparisons
# key: frozenset of the two sides (lower case); names: display names in that order; each side: who it suits.
COMPARE = [
    (('python', 'javascript'), ('Python', 'JavaScript'),
     'clean, readable syntax; great for automation, data analysis, science and AI; most beginner courses use it',
     'runs in every web browser, so you see results on a web page straight away; needed for front-end web work',
     'If you want to build websites, start with JavaScript. For anything else, or if you are unsure, start with Python: '
     'it is easier to read, and the second language is much quicker to learn once you know one.'),
    (('cats', 'dogs'), ('Cats', 'Dogs'),
     'independent, fine alone during a work day, happy in a small flat, no walks needed',
     'loyal and social, get you outside every day, can be trained to do a lot, but need walks, company and more time',
     'If you are away a lot or live in a small space, a cat usually fits better; if you want an active companion and '
     'have time every day, a dog. Both live 10 to 15 years or more, so think long term.'),
    (('rent', 'buy'), ('Renting', 'Buying'),
     'flexible (easy to move for a job), no big deposit, repairs are the landlord\'s problem',
     'you build equity instead of paying a landlord, stable monthly cost with a fixed mortgage, freedom to change the home',
     'Buying tends to pay off if you will stay at least 5 to 7 years and have a deposit plus an emergency fund. If you '
     'might move within a few years, renting is usually cheaper once fees and selling costs are counted.'),
    (('iphone', 'android'), ('iPhone', 'Android'),
     'simple and consistent, long software updates (about 6 years or more), works best with a Mac, iPad or Apple Watch',
     'huge choice of phones and prices, more customisation, easier file transfer, works well with Google services and Windows',
     'If you already use Apple devices or want the simplest experience, iPhone. If you want choice, a lower price or '
     'more control, Android (a Pixel or Samsung flagship gets long updates too).'),
    (('mac', 'windows'), ('Mac', 'Windows PC'),
     'well built, long battery life on Apple-chip laptops, polished software, popular for design, video and programming',
     'any budget, far more models, best for PC gaming and some business or engineering software, easy to upgrade',
     'For gaming or a tight budget, a Windows PC. For a laptop that lasts all day and just works, a Mac. Check that the '
     'software you need runs on it first.'),
    (('tea', 'coffee'), ('Tea', 'Coffee'),
     'less caffeine (about 30-50 mg a cup), gentler lift, many caffeine-free herbal options',
     'more caffeine (about 80-100 mg a cup), stronger alertness boost, linked in studies with some health benefits in moderation',
     'Both are fine for most adults. Coffee for a stronger kick; tea if caffeine makes you jittery or you drink it late.'),
    (('laptop', 'desktop'), ('Laptop', 'Desktop'),
     'portable, all-in-one, works anywhere',
     'more power for the money, bigger screen, easy to repair and upgrade, better cooling',
     'If you ever work away from one desk, a laptop. For gaming, heavy editing or the best value, a desktop.'),
    (('ebook', 'paper book'), ('E-books', 'Paper books'),
     'hundreds of books in one device, adjustable text size, cheaper titles, read in the dark',
     'no screen, easy to flip and lend, nothing to charge, many people remember more of what they read on paper',
     'For travel and large libraries, e-books; for studying and gifts, paper.'),
    (('gym', 'home workout'), ('Gym', 'Home workouts'),
     'more equipment, heavier weights, classes and a place that gets you in the mood',
     'free, no travel time, no queue for machines, easy to fit into a busy day',
     'The best one is the one you will keep doing. Home workouts are enough for general fitness; a gym helps if you want '
     'to get much stronger.'),
    (('city', 'countryside'), ('City life', 'Country life'),
     'jobs, transport, culture, shops and people close by',
     'space, quiet, nature, usually cheaper housing and cleaner air',
     'If your work and friends are in the city, it is hard to beat; if you work remotely and love quiet, the countryside.'),
    (('ssd', 'hdd'), ('SSD', 'HDD'),
     'many times faster, silent, tougher (no moving parts)',
     'much cheaper per terabyte, good for large backups and archives',
     'Use an SSD for the system and programs, and an HDD if you need lots of cheap storage for files.'),
    (('credit card', 'debit card'), ('Credit card', 'Debit card'),
     'better fraud protection, builds a credit history, rewards; dangerous if you carry a balance (high interest)',
     'spends only money you have, no debt, simple',
     'A credit card paid off in full every month gives the most protection; a debit card if you worry about overspending.'),
    (('morning', 'evening'), ('Morning workouts', 'Evening workouts'),
     'done before the day gets busy, easier to make a habit',
     'body is warmer and usually a bit stronger, good stress release after work',
     'Pick the time you can stick to; consistency matters far more than the hour.'),
    (('xbox', 'playstation'), ('Xbox', 'PlayStation'),
     'Game Pass gives a large library for a monthly fee, good backward compatibility',
     'strong exclusive games, very popular controller and online community',
     'Choose by the games you want to play and the console your friends use.'),
]

# pros and cons of one thing
PROS_CONS = {
    'working from home': (['no commute: more time and less money spent', 'fewer interruptions for focused work',
                           'flexible hours and easier to fit errands or family around work', 'you can live further from the office'],
                          ['can feel lonely; less casual contact with colleagues', 'work and home blur, so it is easy to overwork',
                           'harder to learn from others and be noticed for promotion', 'needs a good desk, chair and internet'],
                          'It suits people who are self-motivated and set clear start and end times; many people like a mix of home and office days.'),
    'electric cars': (['much cheaper to run per kilometre, especially charging at home', 'quiet, smooth and fast to accelerate',
                       'no exhaust emissions on the road', 'fewer moving parts, so less maintenance (no oil changes)'],
                      ['higher price to buy (though the gap is shrinking)', 'charging takes longer than filling a tank, and public chargers can be busy',
                       'range drops in cold weather', 'harder if you cannot charge at home'],
                      'If you can charge at home and mostly drive under 300 km a day, an electric car is usually cheaper overall.'),
    'social media': (['stay in touch with friends and family far away', 'news, communities and learning on almost any topic',
                      'useful for finding jobs and promoting a business'],
                     ['easy to lose hours scrolling', 'comparison with others can hurt mood and self-esteem',
                      'misinformation spreads fast', 'privacy: your data is the product'],
                     'Used on purpose (time limits, following people who add something), it can be positive; endless scrolling rarely is.'),
    'remote work': None,   # alias, filled below
    'online learning': (['learn at your own pace, from anywhere', 'often cheaper or free', 'replay lessons as often as you need'],
                        ['needs self-discipline', 'less contact with teachers and classmates', 'hands-on skills are harder to practise'],
                        'Works well for motivated learners; a study group or fixed schedule helps a lot.'),
    'public transport': (['cheaper than running a car', 'you can read or rest on the way', 'better for the environment and no parking'],
                         ['timetables and delays you cannot control', 'can be crowded', 'poor coverage outside cities'],
                         'In a city with good service it usually beats a car; in the countryside a car is often needed.'),
    'nuclear power': (['very low carbon emissions', 'steady power day and night, whatever the weather', 'small land footprint'],
                      ['expensive and slow to build', 'long-lived radioactive waste needs safe storage', 'rare accidents can be severe'],
                      'Most energy plans weigh its low emissions and reliability against cost and waste.'),
    'solar panels': (['lower electricity bills for 25 years or more', 'little maintenance', 'clean energy'],
                     ['upfront cost', 'output depends on sun and roof direction', 'storing power for the night needs a battery'],
                     'On a sunny, south-facing roof (north-facing in the southern hemisphere) they usually pay for themselves in 6 to 12 years.'),
}
PROS_CONS['remote work'] = PROS_CONS['working from home']
PROS_CONS['work from home'] = PROS_CONS['working from home']
PROS_CONS['electric vehicles'] = PROS_CONS['electric cars']
PROS_CONS['evs'] = PROS_CONS['electric cars']

# differences between two terms
DIFFERENCE = {
    ('weather', 'climate'): '**Weather** is what the air is doing now or this week: rain, sun, wind, temperature today. '
        '**Climate** is the average pattern of weather in a place over many years (usually 30 or more). '
        'A cold day says nothing about the climate; decades of temperatures do. "Climate is what you expect, weather is what you get."',
    ('speed', 'velocity'): '**Speed** is how fast something moves (50 km/h). **Velocity** is speed with a direction (50 km/h north). '
        'Running a full lap of a track at constant speed, your velocity keeps changing because your direction does.',
    ('mass', 'weight'): '**Mass** is how much matter something has, in kilograms; it is the same everywhere. **Weight** is the force '
        'of gravity on that mass, in newtons; on the Moon you would weigh about a sixth as much, with the same mass.',
    ('affect', 'effect'): 'Usually **affect** is the verb (the rain affected the game) and **effect** is the noun (the rain had an effect). '
        'Memory trick: **A**ffect is the **A**ction, **E**ffect is the **E**nd result.',
    ('then', 'than'): '**Than** compares (taller than me). **Then** is about time or order (we ate, then we left).',
    ('its', "it's"): "**It's** means it is or it has (it's raining). **Its** shows ownership, like his or her (the dog wagged its tail).",
    ('who', 'whom'): '**Who** is a subject, like he (who called? he called). **Whom** is an object, like him (to whom did you write? to him). '
        'If "him" fits, use whom.',
    ('alligator', 'crocodile'): 'Crocodiles have a narrower, V-shaped snout and their lower teeth show when the mouth is closed; '
        'alligators have a wider, U-shaped snout and mostly hidden lower teeth. Alligators live mainly in the USA and China, '
        'crocodiles across the tropics, and crocodiles cope with salt water better.',
    ('frog', 'toad'): 'Frogs usually have smooth, moist skin and long legs for jumping and live near water; toads have dry, '
        'bumpy skin, shorter legs (they walk or hop) and can live further from water. Toads are a kind of frog.',
    ('hurricane', 'tornado'): 'A **hurricane** is a huge storm hundreds of kilometres wide that forms over warm oceans and lasts days. '
        'A **tornado** is a narrow spinning column of air, usually under a few hundred metres wide, that forms from a thunderstorm over land and lasts minutes.',
    ('ram', 'storage'): '**RAM** is short-term working memory: fast, cleared when the computer turns off, and it decides how many things '
        'run smoothly at once. **Storage** (SSD or hard drive) keeps your files and programs permanently.',
    ('http', 'https'): '**HTTPS** is HTTP with encryption (TLS): what you send and receive cannot be read or changed on the way, and the '
        'site proves who it is with a certificate. Never type a password on a plain HTTP page.',
    ('git', 'github'): '**Git** is the version-control program on your computer that records the history of your code. **GitHub** is a '
        'website that hosts Git repositories online so people can share and work on them together.',
    ('ai', 'machine learning'): '**AI** is the broad goal of making computers do things that need intelligence. **Machine learning** is one '
        'way of doing it: the program learns patterns from data instead of following hand-written rules.',
    ('mean', 'median'): 'The **mean** is the average: add the values and divide by how many there are. The **median** is the middle value '
        'when they are sorted. For 1, 2, 3, 4 and 100 the mean is 22 but the median is 3, so the median resists outliers.',
    ('latitude', 'longitude'): '**Latitude** says how far north or south of the equator a place is (0 to 90 degrees). **Longitude** says '
        'how far east or west of the Greenwich meridian it is (0 to 180 degrees). Latitude lines run flat, like the rungs of a ladder.',
    ('empathy', 'sympathy'): '**Empathy** is feeling with someone: imagining yourself in their place. **Sympathy** is feeling for someone: '
        'pity or concern from the outside.',
    ('introvert', 'extrovert'): 'An **introvert** recharges with time alone and prefers small groups; an **extrovert** gets energy from '
        'being with people. It is about where energy comes from, not shyness, and most people are somewhere in between.',
    ('stocks', 'bonds'): 'A **stock** is a small share of ownership in a company: it can grow a lot, or fall. A **bond** is a loan to a '
        'company or government that pays fixed interest: usually steadier, with lower returns.',
    ('virus', 'bacteria'): '**Bacteria** are tiny single-celled living organisms that can live on their own; most are harmless or helpful, '
        'some cause illness, and antibiotics can kill them. **Viruses** are much smaller, are not cells, and can only multiply inside '
        'a host\'s cells; antibiotics do not work on them, but vaccines and some antiviral drugs do.',
    ('list', 'tuple'): 'In Python both hold an ordered sequence. A **list** `[1, 2]` can be changed (append, remove, assign); a **tuple** '
        '`(1, 2)` cannot, so it can be a dictionary key and signals data that should stay fixed.',
    ('compiler', 'interpreter'): 'A **compiler** translates the whole program into machine code before it runs (C, Rust). An '
        '**interpreter** reads and runs the program step by step (Python, mostly). Compiled programs usually run faster.',
    ('wifi', 'ethernet'): '**Ethernet** (a cable) is faster, more stable and has lower delay; **Wi-Fi** is wireless and convenient. '
        'For gaming or video calls on a desk computer, a cable is better.',
    ('jam', 'jelly'): 'In the US, **jelly** is made from fruit juice and is smooth, while **jam** is made from crushed fruit and has pieces. '
        'In the UK, "jelly" means the wobbly dessert (US: Jell-O).',
    ('baking soda', 'baking powder'): '**Baking soda** is pure sodium bicarbonate and needs an acid in the recipe (buttermilk, yogurt, lemon). '
        '**Baking powder** is baking soda with the acid already mixed in, so it works on its own.',
}

# ------------------------------------------------------------------------------------------------- tips
# topic -> (regex for the topic, [(tip, more)])
TIPS = {
    'save money': (r'sav(?:e|ing) (?:more )?money|saving tips|spend less|budget(?:ing)?\b', [
        ('Track every expense for one month', 'Write down or use your bank app to tag every purchase for 30 days. Most people find two or three categories (food delivery, subscriptions, impulse buys) that take far more than they thought; those are where to cut first.'),
        ('Pay yourself first', 'Set an automatic transfer to a savings account on payday, before you can spend it. Start with whatever feels painless, even 5% of your pay, and raise it each time you get a raise. Because it happens automatically, you never have to decide to save.'),
        ('Cancel subscriptions you do not use', 'Go through your bank statement and list every recurring payment: streaming, apps, gym, cloud storage. Cancel anything you have not used in the last month; you can always rejoin.'),
        ('Plan meals and cook at home', 'Plan the week\'s dinners, shop with a list and cook bigger batches for lunches. Food bought on impulse and takeaways are usually the biggest everyday leak.'),
        ('Use a 48-hour rule for non-essentials', 'When you want something that is not a need, wait two days before buying it. Many urges pass, and you buy what you actually want.'),
        ('Build an emergency fund', 'Aim for three to six months of essential costs in an easy-access savings account. It stops a broken boiler or a lost job from turning into debt.'),
        ('Compare bills once a year', 'Phone, internet, energy and insurance prices usually rise for loyal customers. Checking a comparison site and asking your provider for a better deal once a year often saves a lot for an hour of work.'),
    ]),
    'study': (r'stud(?:y|ying)|learn(?:ing)? (?:better|faster)|exams?\b|revis(?:e|ion)', [
        ('Test yourself instead of re-reading', 'Close the book and write down or say what you remember, or use flashcards and past papers. Recalling information (active recall) makes it stick far better than reading it again.'),
        ('Space your study sessions', 'Review a topic after a day, then after a few days, then a week. Spaced repetition beats one long session the night before; apps like Anki do the scheduling for you.'),
        ('Work in focused blocks', 'Try 25 to 50 minutes of focused work with the phone in another room, then a 5 to 10 minute break (the Pomodoro technique). It is easier to start, and attention stays fresh.'),
        ('Explain it in simple words', 'Teach the topic to a friend or pretend to explain it to a child (the Feynman technique). Wherever you get stuck is exactly what you do not understand yet.'),
        ('Sleep well', 'Memory is consolidated during sleep, so an all-nighter usually costs more than it gains. Seven to nine hours makes the next day\'s studying more effective too.'),
        ('Mix up topics and problem types', 'Alternate between different kinds of problems instead of doing twenty of the same kind in a row (interleaving). It feels harder but trains you to choose the right method, which is what exams test.'),
    ]),
    'sleep better': (r'sleep (?:better|well)|fall asleep|insomnia|can\'?t sleep', [
        ('Keep a steady wake-up time', 'Get up at about the same time every day, weekends included, even after a bad night. A fixed wake time anchors your body clock, and sleepiness at night follows.'),
        ('Wind down for 30 to 60 minutes', 'Dim the lights and do something calm: reading, stretching, a warm shower. Your brain needs a runway before sleep.'),
        ('Limit screens late at night', 'Bright screens and engaging content keep the brain alert. Try putting the phone away (or out of the bedroom) half an hour before bed.'),
        ('Cut caffeine after midday', 'Caffeine has a half-life of about five hours, so an afternoon coffee is still partly active at bedtime.'),
        ('Keep the bedroom cool, dark and quiet', 'Around 16 to 19 °C suits most people; blackout curtains or an eye mask and earplugs help.'),
        ('Get up if you cannot sleep', 'After about 20 minutes awake, get up and do something quiet in dim light until you feel sleepy. It stops the bed from becoming a place for worrying.'),
    ]),
    'job interview': (r'(?:job )?interviews?\b', [
        ('Research the company', 'Read their website, recent news and the job description, and know what they make or do and who their customers are. Being able to say why you want this job, there, makes a strong impression.'),
        ('Prepare stories with the STAR method', 'For common questions (a challenge, a conflict, a success) prepare short stories: the Situation, your Task, the Action you took and the Result. Three or four good stories cover most questions.'),
        ('Practise out loud', 'Answer likely questions out loud or with a friend. It feels awkward, but it is the difference between knowing an answer and saying it well.'),
        ('Prepare questions to ask them', 'Have two or three ready, such as "What does success look like in the first six months?" or "What do you enjoy most about working here?"'),
        ('Plan the logistics', 'Know the route or test your video setup, arrive 10 minutes early, and have a copy of your CV and the job description at hand.'),
        ('Follow up', 'Send a short thank-you email the same day, mentioning something specific you discussed.'),
    ]),
    'productivity': (r'(?:be )?more productive|productivity|get more done|focus better|stay focused|concentrat(?:e|ion)', [
        ('Pick your top three tasks each day', 'Decide the night before or first thing which three things matter most, and do the hardest one first, before email.'),
        ('Work in time blocks', 'Block time in your calendar for focused work, 25 to 90 minutes, with notifications off. Treat the block like a meeting.'),
        ('Remove distractions', 'Phone in another room or face down, one browser tab, and website blockers if needed. Every interruption costs minutes of refocusing.'),
        ('Batch small tasks', 'Answer messages and email at set times, two or three times a day, instead of all day.'),
        ('Take real breaks', 'Short walks or stretches between blocks keep your attention fresh; working without breaks lowers quality by the afternoon.'),
    ]),
    'stress': (r'stress|anxious|anxiety|calm down|relax', [
        ('Breathe slowly', 'Breathe in for 4 seconds and out for 6 to 8, for a couple of minutes. A long out-breath calms the nervous system quickly.'),
        ('Move your body', 'A brisk 10 to 20 minute walk lowers stress hormones and clears your head; regular exercise is one of the best long-term stress reducers.'),
        ('Write it down', 'List what is worrying you and, next to each item, one small next step or "not in my control". It turns a cloud of worry into a plan.'),
        ('Talk to someone', 'Telling a friend or family member how you feel usually makes things lighter. If stress or anxiety lasts for weeks or affects daily life, a doctor or therapist can help.'),
        ('Protect sleep and limit caffeine', 'Tiredness and too much coffee both make anxiety worse.'),
    ]),
    'public speaking': (r'public speaking|presentations?\b|giving a speech|speak in public', [
        ('Know your opening by heart', 'The first minute is the most nerve-racking; once it goes well you relax. Learn just the opening lines word for word.'),
        ('Rehearse out loud several times', 'Run through the whole talk standing up, ideally in front of someone or a camera. Time it.'),
        ('Use few words on slides', 'Slides should support you, not be read out: one idea and a picture or a few words per slide.'),
        ('Slow down and pause', 'Nerves make people rush. Pauses feel long to you but sound confident to the audience.'),
        ('Focus on a few friendly faces', 'Look at different people who are nodding; it feels like a conversation.'),
    ]),
    'learn a language': (r'learn(?:ing)? (?:a (?:new |foreign )?language|spanish|french|german|italian|japanese|english|chinese|korean)', [
        ('Practise a little every day', '15 to 30 minutes daily beats a long session once a week. Apps like Anki or Duolingo help keep the habit.'),
        ('Learn the most common words first', 'The 1,000 most frequent words cover most everyday conversation; learn them in phrases, not alone.'),
        ('Listen a lot', 'Podcasts, series and music in the language, with subtitles in that language when you can follow.'),
        ('Speak early', 'Find a conversation partner or tutor (online language exchanges are free) and speak from the first weeks, mistakes included.'),
        ('Make it about your life', 'Learn to describe your day, work and hobbies first; you will use those words immediately.'),
    ]),
    'drink more water': (r'drink more water|stay hydrated|hydrat(?:e|ion)', [
        ('Keep a bottle in sight', 'A refillable bottle on your desk or in your bag is the single most effective trick.'),
        ('Tie it to habits', 'A glass when you wake up, with every meal and after brushing your teeth.'),
        ('Flavour it', 'Lemon, cucumber, mint or frozen berries make water more appealing; sparkling water counts too.'),
        ('Eat water-rich food', 'Fruit, vegetables and soups add to your intake.'),
    ]),
    'stop procrastinating': (r'procrastinat(?:e|ing|ion)|stop putting things off|get started on', [
        ('Make the first step tiny', 'Commit to just 5 minutes, or to opening the document and writing one sentence. Starting is the hardest part; momentum does the rest.'),
        ('Break the task down', 'Write the task as concrete next actions ("draft the intro", "email Sam for the numbers") instead of a vague "do the report".'),
        ('Remove the easy escape', 'Put your phone in another room and block distracting sites during work time.'),
        ('Set a deadline and tell someone', 'An external deadline or a friend who checks in makes it real.'),
        ('Be kind to yourself', 'Guilt makes procrastination worse; forgiving yourself for yesterday makes starting today easier.'),
    ]),
    'healthy eating': (r'eat (?:more )?health(?:y|ier)|healthy (?:eating|diet)|eat better|diet tips', [
        ('Fill half your plate with vegetables', 'At lunch and dinner, aim for half the plate as vegetables or salad, a quarter protein and a quarter whole grains or potatoes.'),
        ('Cook more at home', 'You control the salt, sugar and portion size, and it is cheaper.'),
        ('Choose whole foods', 'Whole grains, beans, nuts, fruit, fish and lean meat over ultra-processed snacks and sugary drinks.'),
        ('Keep healthy snacks around', 'Fruit, yogurt, nuts or hummus with carrots, so the easy choice is a good one.'),
        ('Do not ban foods', 'Strict rules often backfire. Aim for mostly good choices and enjoy treats sometimes.'),
    ]),
    'make friends': (r'make (?:new )?friends|meet (?:new )?people|lonely', [
        ('Join a regular activity', 'A club, class, sports team or volunteering group. Seeing the same people every week is how friendships form.'),
        ('Say yes to invitations', 'Even when you are tired; each one is a chance to know people better.'),
        ('Take the first step', 'Suggest a coffee or a walk to someone you get on with. Most people are happy to be asked.'),
        ('Ask questions and listen', 'People enjoy talking with someone who is curious about them.'),
        ('Keep in touch', 'Friendship needs repeated contact: a message, a shared link, a plan for next time.'),
    ]),
    'lose weight': (r'lose weight|weight loss|lose fat', [
        ('Aim for a small, steady calorie deficit', 'About 0.5 kg a week is realistic and sustainable; crash diets usually rebound.'),
        ('Eat plenty of protein and vegetables', 'They keep you full for longer on fewer calories.'),
        ('Cut sugary drinks and snacks', 'Liquid calories are easy to drink and do not fill you up.'),
        ('Move more every day', 'Walking 7,000 to 10,000 steps and strength training two or three times a week help keep muscle while you lose fat.'),
        ('Sleep enough', 'Short sleep increases hunger and cravings. Check with a doctor if you have a health condition.'),
    ]),
    'pack for travel': (r'pack(?:ing)? (?:for (?:a )?(?:trip|travel|holiday|vacation)|light)|packing tips|travel tips', [
        ('Make a list', 'Write a packing list a few days before and tick items off; reuse it for every trip.'),
        ('Plan outfits that mix', 'Pick clothes in two or three colours that all go together; roll them to save space.'),
        ('Carry essentials in your hand luggage', 'Passport, medicines, chargers, a change of clothes and valuables.'),
        ('Use travel-size toiletries', 'Or buy them at your destination.'),
        ('Leave some space', 'For things you buy on the way.'),
    ]),
}

# ------------------------------------------------------------------------------------------------- short lists
LISTS = [
    (r'fruits? (?:high|rich) in vitamin c|vitamin c (?:rich )?fruits?|fruits? with (?:the most |a lot of )?vitamin c',
     'fruits high in vitamin C (per 100 g)',
     ['Guava (about 230 mg)', 'Blackcurrants (about 180 mg)', 'Kiwi (about 90 mg)', 'Strawberries (about 60 mg)', 'Papaya (about 60 mg)',
      'Oranges (about 53 mg)', 'Lemons (about 53 mg)', 'Pineapple (about 48 mg)', 'Mango (about 36 mg)']),
    (r'vegetables? (?:high|rich) in iron|iron[- ]rich vegetables?|vegetables? with (?:the most |a lot of )?iron',
     'vegetables rich in iron (plant iron is absorbed better with vitamin C)',
     ['Spinach', 'Swiss chard', 'Kale', 'Beet greens', 'Peas', 'Broccoli', 'Brussels sprouts', 'Potatoes with the skin']),
    (r'foods? (?:high|rich) in protein|protein[- ]rich foods?|high[- ]protein foods?|sources? of protein',
     'foods high in protein',
     ['Chicken breast', 'Eggs', 'Greek yogurt', 'Fish such as tuna and salmon', 'Lentils and beans', 'Tofu', 'Cottage cheese', 'Peanuts and almonds']),
    (r'planets?(?: in (?:our|the) solar system)?', 'planets, in order from the Sun',
     ['Mercury', 'Venus', 'Earth', 'Mars', 'Jupiter', 'Saturn', 'Uranus', 'Neptune']),
    (r'continents?', 'continents, from largest to smallest', ['Asia', 'Africa', 'North America', 'South America', 'Antarctica', 'Europe', 'Australia (Oceania)']),
    (r'oceans?', 'oceans, from largest to smallest', ['Pacific', 'Atlantic', 'Indian', 'Southern', 'Arctic']),
    (r'primary colou?rs?', 'primary colours (for paint; for light they are red, green and blue)', ['Red', 'Yellow', 'Blue']),
    (r'noble gases', 'noble gases', ['Helium', 'Neon', 'Argon', 'Krypton', 'Xenon', 'Radon']),
    (r'programming languages?', 'widely used programming languages', ['Python', 'JavaScript', 'Java', 'C#', 'C++', 'Go', 'Rust', 'TypeScript', 'SQL']),
    (r'(?:days of the week|weekdays)', 'days of the week', ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']),
    (r'months?(?: of the year)?', 'months of the year', ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
                                                         'September', 'October', 'November', 'December']),
    (r'colou?rs? of the rainbow|rainbow colou?rs?', 'colours of the rainbow', ['Red', 'Orange', 'Yellow', 'Green', 'Blue', 'Indigo', 'Violet']),
    (r'(?:largest|biggest) countries(?: by area)?', 'largest countries by area', ['Russia', 'Canada', 'China', 'United States', 'Brazil', 'Australia', 'India', 'Argentina']),
    (r'(?:wonders of the (?:ancient )?world)', 'Seven Wonders of the Ancient World', ['Great Pyramid of Giza', 'Hanging Gardens of Babylon', 'Statue of Zeus at Olympia',
      'Temple of Artemis at Ephesus', 'Mausoleum at Halicarnassus', 'Colossus of Rhodes', 'Lighthouse of Alexandria']),
    (r'(?:healthy )?snacks?', 'healthy snacks', ['An apple with peanut butter', 'Greek yogurt with berries', 'A handful of nuts', 'Carrot sticks and hummus',
      'A boiled egg', 'Popcorn (air-popped)', 'A banana', 'Cottage cheese with fruit']),
    (r'(?:hobbies|hobby ideas)', 'hobbies to try', ['Hiking', 'Cooking new recipes', 'Drawing or painting', 'Learning an instrument', 'Gardening',
      'Photography', 'Reading', 'Running', 'Board games', 'Knitting']),
    (r'(?:mammals?)', 'mammals', ['Dog', 'Whale', 'Bat', 'Elephant', 'Human', 'Dolphin', 'Horse', 'Kangaroo']),
    (r'(?:fruits?)', 'fruits', ['Apple', 'Banana', 'Orange', 'Strawberry', 'Mango', 'Grapes', 'Pineapple', 'Kiwi']),
    (r'(?:vegetables?|veggies)', 'vegetables', ['Carrot', 'Broccoli', 'Spinach', 'Tomato', 'Onion', 'Pepper', 'Cucumber', 'Potato']),
]

# ------------------------------------------------------------------------------------------------- recommendations
RECOMMEND = {
    'book': {
        'sci-fi': [('Project Hail Mary', 'Andy Weir', 'a lone astronaut solving science puzzles to save Earth; funny and gripping'),
                   ('Dune', 'Frank Herbert', 'politics, religion and ecology on a desert planet; the classic epic'),
                   ('The Left Hand of Darkness', 'Ursula K. Le Guin', 'an envoy on a planet whose people have no fixed gender'),
                   ('Foundation', 'Isaac Asimov', 'a mathematician plans to shorten a galactic dark age'),
                   ('Children of Time', 'Adrian Tchaikovsky', 'humans meet a civilisation of evolved spiders'),
                   ('The Martian', 'Andy Weir', 'stranded on Mars, an astronaut uses science to survive')],
        'fantasy': [('The Name of the Wind', 'Patrick Rothfuss', 'a legendary hero tells his own story; beautiful prose'),
                    ('Mistborn: The Final Empire', 'Brandon Sanderson', 'a heist against an immortal emperor, with a clever magic system'),
                    ('The Hobbit', 'J. R. R. Tolkien', 'the cosy adventure that started modern fantasy'),
                    ('A Wizard of Earthsea', 'Ursula K. Le Guin', 'a young mage and the shadow he unleashes; short and timeless'),
                    ('The Lies of Locke Lamora', 'Scott Lynch', 'con artists in a Venice-like city; witty and sharp')],
        'mystery': [('The Murder of Roger Ackroyd', 'Agatha Christie', 'a classic with one of the most famous twists'),
                    ('The Thursday Murder Club', 'Richard Osman', 'retirees solving murders; warm and funny'),
                    ('The Big Sleep', 'Raymond Chandler', 'the hard-boiled detective novel at its best')],
        'thriller': [('Gone Girl', 'Gillian Flynn', 'a marriage, a disappearance and unreliable narrators'),
                     ('The Silent Patient', 'Alex Michaelides', 'a woman who stops speaking after a crime'),
                     ('The Day of the Jackal', 'Frederick Forsyth', 'a meticulous assassination plot')],
        'classic': [('Pride and Prejudice', 'Jane Austen', 'sharp, funny and romantic'),
                    ('To Kill a Mockingbird', 'Harper Lee', 'justice and childhood in the American South'),
                    ('1984', 'George Orwell', 'the surveillance-state novel everyone quotes')],
        'nonfiction': [('Sapiens', 'Yuval Noah Harari', 'a sweeping history of humankind'),
                       ('Thinking, Fast and Slow', 'Daniel Kahneman', 'how our two systems of thinking fool us'),
                       ('Atomic Habits', 'James Clear', 'practical, small-step habit building')],
        'horror': [('The Shining', 'Stephen King', 'a family snowed in at a haunted hotel'),
                   ('The Haunting of Hill House', 'Shirley Jackson', 'the classic haunted-house novel')],
        'romance': [('Pride and Prejudice', 'Jane Austen', 'the original enemies-to-lovers'),
                    ('The Rosie Project', 'Graeme Simsion', 'a socially awkward professor\'s scientific search for a wife')],
        'general': [('Project Hail Mary', 'Andy Weir', 'science-fiction adventure, funny and hard to put down'),
                    ('The Thursday Murder Club', 'Richard Osman', 'a warm, funny mystery'),
                    ('Sapiens', 'Yuval Noah Harari', 'big-picture history of humankind'),
                    ('The Midnight Library', 'Matt Haig', 'a woman explores the lives she could have lived')],
    },
    'movie': {
        'sci-fi': [('Interstellar', 2014, 'space, time and a father\'s promise'), ('Arrival', 2016, 'a linguist talks to aliens'),
                   ('The Matrix', 1999, 'reality is a simulation'), ('Blade Runner 2049', 2017, 'a stunning, slow-burn sequel')],
        'comedy': [('The Grand Budapest Hotel', 2014, 'Wes Anderson\'s colourful caper'), ('Superbad', 2007, 'teen comedy classic'),
                   ('Groundhog Day', 1993, 'a man relives the same day'), ('Paddington 2', 2017, 'kind, clever and very funny for all ages')],
        'animated': [('Spirited Away', 2001, 'Studio Ghibli\'s magical masterpiece'), ('Up', 2009, 'an old man\'s balloon-powered adventure'),
                     ('Spider-Man: Into the Spider-Verse', 2018, 'stylish and heartfelt'), ('Coco', 2017, 'music and family in the Land of the Dead')],
        'thriller': [('Parasite', 2019, 'class satire that turns into a thriller'), ('Gone Girl', 2014, 'a disappearance with twists'),
                     ('Prisoners', 2013, 'a father searches for his missing daughter')],
        'drama': [('The Shawshank Redemption', 1994, 'hope and friendship in prison'), ('Whiplash', 2014, 'a drummer and a brutal teacher'),
                  ('Good Will Hunting', 1997, 'a janitor-genius and his therapist')],
        'horror': [('Get Out', 2017, 'a visit to the girlfriend\'s parents goes very wrong'), ('The Conjuring', 2013, 'old-school haunted-house scares'),
                   ('A Quiet Place', 2018, 'survive by staying silent')],
        'family': [('Paddington 2', 2017, 'warm and funny for all ages'), ('Toy Story', 1995, 'the toys come alive'),
                   ('My Neighbor Totoro', 1988, 'gentle Ghibli magic')],
        'action': [('Mad Max: Fury Road', 2015, 'a non-stop desert chase'), ('John Wick', 2014, 'stylish action'),
                   ('Top Gun: Maverick', 2022, 'spectacular flying')],
        'general': [('Paddington 2', 2017, 'warm and funny, for anyone'), ('Parasite', 2019, 'clever, tense and darkly funny'),
                    ('Interstellar', 2014, 'big, emotional science fiction'), ('The Grand Budapest Hotel', 2014, 'stylish comedy caper')],
    },
    'series': {
        'general': [('Breaking Bad', 'a chemistry teacher turns drug maker'), ('The Office (US)', 'mockumentary office comedy'),
                    ('Planet Earth II', 'breathtaking nature documentary'), ('Ted Lasso', 'a kind, funny football coach'),
                    ('Chernobyl', 'gripping five-part drama about the disaster')],
    },
}
GENRES = {
    'sci-fi': r'sci-?fi|science[- ]fiction|space', 'fantasy': r'fantasy', 'mystery': r'myster(?:y|ies)|detective|crime',
    'thriller': r'thrillers?|suspense', 'classic': r'classics?|classic literature', 'nonfiction': r'non-?fiction|history|science book',
    'horror': r'horror|scary', 'romance': r'romance|romantic|love stor', 'comedy': r'comed(?:y|ies)|funny|laugh',
    'animated': r'animated|animation|cartoon|anime', 'drama': r'drama', 'family': r'family|kids?|children', 'action': r'action',
}

# ------------------------------------------------------------------------------------------------- health basics
HEALTH = [
    (r'(?:healthy|safe|ok|okay|bad|good)\b.{0,30}\bcoffee\b.{0,20}\b(?:every ?day|daily)|coffee (?:every ?day|daily)|how much coffee',
     'For most healthy adults, moderate coffee is fine and may even be linked with some health benefits. Health authorities '
     'such as the US FDA and the European EFSA consider up to about **400 mg of caffeine a day** safe, roughly 3 to 4 cups of '
     'brewed coffee. Pregnant people are advised to stay under about 200 mg. Cut down if it makes you jittery, upsets your '
     'stomach or hurts your sleep, and avoid it late in the day.'),
    (r'coffee (?:at|before) (?:night|bed)|coffee in the evening|caffeine (?:at night|before bed)',
     'It is usually not a good idea. Caffeine has a half-life of about **5 hours**, so half of an evening coffee is still in '
     'your body around bedtime, and it can make it harder to fall asleep and reduce deep sleep even if you do sleep. A common '
     'rule is no caffeine in the **6 to 8 hours before bed**. Decaf or herbal tea are good evening swaps.'),
    (r'stretch(?:es|ing)?\b.{0,30}\b(?:lower back|back pain|back)|(?:lower )?back pain\b.{0,30}\bstretch',
     'Gentle stretches that often help a stiff or sore lower back:\n\n'
     '1. **Knee-to-chest**: lie on your back, pull one knee gently towards your chest, hold 20 to 30 seconds, then the other.\n'
     '2. **Cat-cow**: on hands and knees, slowly round your back up, then let it dip, 10 times.\n'
     '3. **Child\'s pose**: kneel, sit back on your heels and stretch your arms forward on the floor, hold 30 seconds.\n'
     '4. **Pelvic tilt**: on your back with knees bent, flatten your lower back into the floor by tightening your stomach, hold 5 seconds, 10 times.\n\n'
     'Move slowly and stop if a stretch causes sharp pain. See a doctor if the pain follows an injury, lasts more than a few '
     'weeks, or comes with numbness, leg weakness, or problems passing urine.'),
    (r'stretch(?:es|ing)?\b.{0,30}\bneck|neck pain\b.{0,30}\bstretch|stiff neck',
     'Gentle stretches for a stiff neck:\n\n'
     '1. **Chin tuck**: sitting tall, gently draw your chin straight back (a double chin), hold 5 seconds, 10 times.\n'
     '2. **Side stretch**: tilt your ear towards your shoulder until you feel a stretch on the other side, hold 20 to 30 seconds each side.\n'
     '3. **Slow turns**: turn your head to look over each shoulder, slowly, 5 times each way.\n'
     '4. **Shoulder rolls**: roll your shoulders backwards 10 times.\n\n'
     'Keep movements slow and painless, and check your screen is at eye level. See a doctor if the pain follows an injury, '
     'spreads down an arm with numbness or weakness, or comes with fever or a severe headache.'),
    (r'how much water should i drink|how much water (?:a|per) day',
     'A common guide is about **1.5 to 2 litres of fluid a day** for many adults (around 6 to 8 glasses), more in hot weather '
     'or when you exercise. Tea, coffee and water-rich food count too. Pale-yellow urine is a good sign you are drinking enough.'),
    (r'how much sleep (?:do i need|should i get|does an adult need)',
     'Most adults need **7 to 9 hours** a night. Teenagers need about 8 to 10, and school-age children 9 to 12.'),
    (r'how many steps (?:a|per) day|how many steps should i',
     'About **7,000 to 10,000 steps a day** is a good target for most adults; studies find health benefits rising up to around '
     '7,000 to 8,000 steps, and any increase from a low base helps.'),
]

# ------------------------------------------------------------------------------------------------- social scripts
SOCIAL = [
    (r'(?:say|tell (?:him|her|them)) no\b|turn down|decline (?:an? )?(?:invitation|request|favou?r)|without hurting (?:his|her|their)',
     'Saying no kindly',
     ['Be quick and clear: a vague "maybe" usually hurts more later than an honest no now.',
      'Thank them or show you value them first.', 'Give a short reason if you want to, but you do not owe a long excuse.',
      'Offer an alternative if you genuinely want to help another way.'],
     '"Thanks so much for thinking of me. I can\'t make it this time, but I\'d love to catch up next week if you\'re free."'),
    (r'tell my (?:boss|manager)\b.{0,30}\b(?:overworked|too much work|workload|burn(?:ed|t)? out|stressed)|(?:overworked|workload)\b.{0,30}\b(?:boss|manager)',
     'Talking to your manager about workload',
     ['Ask for a short meeting rather than raising it in passing.', 'Bring facts: list your current tasks, deadlines and how many hours they really take.',
      'Focus on the shared goal (good work, met deadlines) rather than complaining.',
      'Ask them to help prioritise: what can wait, be shared or be dropped?', 'Agree on a next step and check back in two weeks.'],
     '"I want to keep doing good work, and right now I have more than I can do well. Here is what is on my plate. '
     'Could we look together at what matters most and what can move or be shared?"'),
    (r'ask (?:for )?a (?:raise|pay rise|salary increase)|ask my (?:boss|manager) for (?:a )?(?:raise|more money)',
     'Asking for a raise',
     ['Know your market rate (salary surveys, job ads for the same role).', 'List your results from the last year, with numbers where possible.',
      'Time it well: after a success or near a review, not in a crisis.', 'Ask for a specific figure or range, then pause and listen.',
      'If the answer is no, ask what you would need to achieve to get there, and by when.'],
     '"Over the past year I have taken on X and delivered Y. Based on that and the market rate for this role, I would like to '
     'discuss raising my salary to Z."'),
    (r'apologi[sz]e (?:to|for)|say sorry (?:to|for)|how (?:do|can|should) i apologi[sz]e',
     'Apologising well',
     ['Say sorry without "but": name what you did.', 'Acknowledge how it affected them.', 'Say what you will do differently, and do it.',
      'Give them time; an apology is not a demand to be forgiven at once.'],
     '"I\'m sorry I missed your birthday dinner. I know it mattered to you and I let you down. Next time I\'ll put it in my '
     'calendar the moment you tell me, and I\'d love to take you out this week to make up for it."'),
    (r'(?:deal with|handle) (?:a )?(?:rude|difficult|annoying|toxic) (?:co-?worker|colleague|neighbou?r|person|boss)',
     'Dealing with a difficult person',
     ['Stay calm and do not answer in the moment if you are angry.', 'Talk privately, describe the specific behaviour and how it affects you.',
      'Keep a short written record of incidents, with dates.', 'Set clear boundaries and follow through.',
      'If it continues at work, involve your manager or HR.'],
     '"When you interrupt me in meetings, I can\'t finish my point. I\'d appreciate it if you\'d let me finish first."'),
    (r'set (?:healthy )?boundaries|boundaries with (?:my )?(?:parents|family|friends|partner)',
     'Setting boundaries',
     ['Decide what you need first (time, space, topics you will not discuss).', 'Say it calmly and early, in "I" statements.',
      'Keep it short; you do not need to justify it at length.', 'Repeat it consistently, and follow through if it is crossed.'],
     '"I love seeing you, and I need Sunday evenings to myself to get ready for the week. Let\'s meet Saturday instead."'),
    (r'(?:end|break up|breaking up)\b.{0,20}\b(?:relationship|with (?:my )?(?:boyfriend|girlfriend|partner))',
     'Ending a relationship kindly',
     ['Do it in person (or a call for a long-distance relationship), somewhere private.', 'Be clear and honest; do not leave false hope.',
      'Take responsibility for your feelings instead of listing their faults.', 'Expect strong emotions and let them speak.',
      'Give each other space afterwards.'],
     '"I care about you, and this is hard to say. I\'ve realised I don\'t see a future for us, and I think it\'s fairer to both of us to end it."'),
]

# ------------------------------------------------------------------------------------------------- simple explanations
SIMPLE = {
    'recursion': ('Recursion is when a function solves a problem by **calling itself on a smaller version of the same problem**, '
                  'until it reaches a case so small it can answer directly (the base case).\n\n'
                  'Picture Russian nesting dolls: to count them, open the outer doll and count the rest the same way, until you '
                  'reach the smallest doll, which has nothing inside.\n\n'
                  '```python\ndef countdown(n):\n    if n == 0:          # base case: stop here\n        print("Liftoff!")\n'
                  '    else:\n        print(n)\n        countdown(n - 1)  # the same problem, one smaller\n```\n\n'
                  'Without a base case the function would call itself forever (in Python you get a RecursionError).'),
    'api': ('An API (application programming interface) is **a menu that one program offers to other programs**.\n\n'
            'Think of a restaurant: you do not go into the kitchen; you order from the menu and the waiter brings your food. '
            'An app does the same: a weather app sends a request like "weather for Paris" to a weather service\'s API, and gets '
            'back just the answer, without needing to know how the service works inside.'),
    'algorithm': ('An algorithm is **a step-by-step recipe for solving a problem**. A cake recipe is an algorithm for cake; '
                  'a computer algorithm might be the steps to sort a list or find the shortest route on a map.'),
    'database': ('A database is **an organised place to store information so it can be found quickly**, like a huge, '
                 'super-fast filing cabinet. A shop\'s database might have a table of customers and a table of orders, and '
                 'it can answer questions like "all orders from Anna this year" in a fraction of a second.'),
    'cloud': ('"The cloud" means **using someone else\'s computers over the internet** instead of your own. When your photos '
              'are in the cloud, they are stored on a company\'s servers in a data centre, so you can reach them from any device.'),
    'blockchain': ('A blockchain is **a shared record book that many computers keep copies of**. New entries are added in '
                   'blocks, each linked to the one before with a cryptographic fingerprint, so changing an old entry would '
                   'break the chain and the other copies would disagree. That makes it hard to cheat without a central boss.'),
    'machine learning': ('Machine learning is **teaching computers by example instead of by rules**. Instead of writing '
                         '"a cat has pointy ears and whiskers", you show the program thousands of labelled photos of cats '
                         'and dogs, and it finds the patterns itself, so it can label new photos.'),
    'internet': ('The internet is **a giant network of computers that agree on how to pass messages to each other**. Your '
                 'message is cut into small packets, each packet hops from router to router towards its address, and they '
                 'are put back together at the other end.'),
    'encryption': ('Encryption is **scrambling a message with a secret key so only someone with the right key can read it**. '
                   'Like a locked box: anyone can carry it, but only the key holder can open it. It is why your passwords and '
                   'card numbers are safe on HTTPS sites.'),
    'variable': ('A variable is **a labelled box that holds a value** in a program. `age = 12` puts 12 in a box called age; '
                 'later you can read it (`print(age)`) or put something new in (`age = 13`).'),
    'function': ('A function is **a named, reusable set of instructions**. You write it once, like a recipe called '
                 '`make_tea`, and then just say `make_tea()` whenever you need it, maybe with ingredients (arguments) '
                 'like `make_tea(sugar=2)`.'),
    'loop': ('A loop **repeats instructions** so you do not have to write them many times. `for i in range(3): print("hi")` '
             'prints hi three times; a `while` loop repeats as long as something is true.'),
    'dns': ('DNS is **the internet\'s phone book**. You type a name like example.com, and DNS looks up the number '
            '(the IP address) of the computer that hosts it, so your browser knows where to connect.'),
    'ip address': ('An IP address is **the address of a device on a network**, like a street address for your computer, '
                   'so data knows where to go. It looks like 192.168.1.10 (IPv4) or a longer string of hex numbers (IPv6).'),
    'server': ('A server is **a computer whose job is to serve things to other computers**: web pages, files, emails or '
               'game worlds. When you open a website, your browser asks a server for the page, and the server sends it.'),
    'operating system': ('An operating system (like Windows, macOS, Android or Linux) is **the main program that runs the '
                         'computer** and lets other programs share its screen, memory, files and keyboard without fighting.'),
    'bug': ('A bug is **a mistake in a program** that makes it do something wrong or crash. The name became popular after '
            'engineers found a real moth stuck in a Harvard computer in 1947.'),
    'git': ('Git is **a time machine for your code**: it saves snapshots (commits) of your project, so you can see what '
            'changed, go back to an older version, and work on new ideas in branches without breaking the main version.'),
    'compiler': ('A compiler is **a translator that turns code people write into instructions the computer\'s processor '
                 'can run**, all at once before the program starts.'),
    'photosynthesis': ('Photosynthesis is **how plants make their own food from sunlight**. Leaves take in carbon dioxide '
                       'from the air and water from the roots, and use the energy of light to turn them into sugar, '
                       'giving off oxygen as a by-product. That oxygen is what we breathe.'),
    'gravity': ('Gravity is **the pull that every object with mass has on every other**. The Earth is so big that its pull '
                'keeps us on the ground and the Moon in orbit; the more mass, and the closer you are, the stronger the pull.'),
    'electricity': ('Electricity is **the flow of tiny charged particles called electrons** through a wire, like water '
                    'through a pipe. A battery or power station pushes them along, and they power whatever they flow through.'),
    'inflation': ('Inflation means **prices in general go up over time**, so the same money buys less. If inflation is 3%, '
                  'a basket of shopping that cost 100 last year costs about 103 now.'),
    'black hole': ('A black hole is **a place where so much mass is squeezed into such a small space that its gravity '
                   'lets nothing escape, not even light**. They form when very big stars collapse at the end of their lives.'),
    'dna': ('DNA is **the instruction manual inside every living cell**. It is a long, twisted ladder-shaped molecule whose '
            '"rungs" spell out a code in four letters (A, T, C, G); the code tells the cell which proteins to build.'),
    'vaccine': ('A vaccine is **a safe practice run for your immune system**. It shows your body a harmless piece or copy of '
                'a germ, so it learns to recognise it and can fight the real germ quickly if you ever meet it.'),
    'stock market': ('The stock market is **a marketplace for buying and selling small pieces of companies** (shares). If the '
                     'company does well, its shares usually become worth more; if it does badly, less.'),
    'climate change': ('Climate change is **the long-term warming of the Earth**, mainly because burning coal, oil and gas adds '
                       'carbon dioxide to the air, which traps heat like a blanket. It brings more heatwaves, rising seas and '
                       'changing weather patterns.'),
}

# ------------------------------------------------------------------------------------------------- city day plans
CITIES = {
    'rome': ['**Ancient Rome**: the Colosseum, the Roman Forum and Palatine Hill (book one combined ticket ahead), then the Capitoline Hill at sunset.',
             '**Vatican**: St Peter\'s Basilica and the Vatican Museums with the Sistine Chapel (book a morning slot), then a walk to Castel Sant\'Angelo and across the river.',
             '**Historic centre**: the Pantheon, Piazza Navona, the Trevi Fountain and the Spanish Steps on foot, with dinner in Trastevere.',
             '**Villa Borghese and the Borghese Gallery** (booking required), then Campo de\' Fiori market and the Jewish Ghetto.'],
    'paris': ['**Classic Paris**: the Eiffel Tower (book a time slot), a Seine boat trip, then the Arc de Triomphe and the Champs-Élysées.',
              '**Art and islands**: the Louvre in the morning (book ahead), the Tuileries Garden, then Île de la Cité with Notre-Dame and Sainte-Chapelle.',
              '**Montmartre and the Marais**: Sacré-Cœur and the artists\' square in the morning, then the Marais for shops, falafel and Place des Vosges.',
              '**Musée d\'Orsay and the Latin Quarter**: Impressionist paintings, then the Luxembourg Gardens and Saint-Germain cafés.'],
    'london': ['**Westminster**: Big Ben, Westminster Abbey, Buckingham Palace and a walk through St James\'s Park to Trafalgar Square.',
               '**The City and South Bank**: the Tower of London, Tower Bridge, Borough Market for lunch, then Tate Modern and the riverside walk.',
               '**Museums**: the British Museum, then Covent Garden and a West End show in the evening.',
               '**Kensington**: the Natural History Museum or V&A (free), Hyde Park, then Notting Hill and Portobello Road.'],
    'barcelona': ['**Gaudí**: the Sagrada Família (book ahead), then Casa Batlló and Casa Milà on Passeig de Gràcia.',
                  '**Old town**: the Gothic Quarter, the cathedral, La Boqueria market, El Born and the Picasso Museum.',
                  '**Park and beach**: Park Güell in the morning (booking needed), then Barceloneta beach and seafood by the sea.',
                  '**Montjuïc**: the castle, the Joan Miró Foundation and the views, with tapas in Poble-sec.'],
    'new york': ['**Midtown**: Times Square, Rockefeller Center (Top of the Rock), Fifth Avenue and Central Park.',
                 '**Downtown**: the 9/11 Memorial, Wall Street, the Staten Island Ferry past the Statue of Liberty (free), then walk the Brooklyn Bridge.',
                 '**Museums and the High Line**: the Met in the morning, then the High Line, Chelsea Market and the West Village.',
                 '**Neighbourhoods**: SoHo, Chinatown and Little Italy, then Williamsburg in Brooklyn for the evening.'],
    'tokyo': ['**East Tokyo**: Senso-ji temple in Asakusa, the Tokyo Skytree, then Akihabara.',
              '**West Tokyo**: Meiji Shrine, Harajuku\'s Takeshita Street, Omotesando, then the Shibuya crossing at night.',
              '**Central**: the Imperial Palace East Gardens, the Tsukiji outer market for breakfast, then Ginza; Shinjuku for the evening.',
              '**Day trip**: Nikko, Kamakura or Hakone, or teamLab and Odaiba if you stay in town.'],
    'berlin': ['**History**: the Brandenburg Gate, the Reichstag dome (free, book online), the Memorial to the Murdered Jews of Europe and Checkpoint Charlie.',
               '**Museum Island and the centre**: the Pergamon or Neues Museum, Berlin Cathedral, then Alexanderplatz and the TV tower.',
               '**The Wall and Kreuzberg**: the East Side Gallery, the Berlin Wall Memorial on Bernauer Strasse, then food in Kreuzberg.',
               '**Charlottenburg Palace** and its gardens, or a day trip to Potsdam\'s Sanssouci palace.'],
    'amsterdam': ['**Canals and centre**: a canal cruise, Dam Square, the Anne Frank House (book weeks ahead) and the Jordaan.',
                  '**Museum Quarter**: the Rijksmuseum and the Van Gogh Museum (book both), then a picnic in Vondelpark.',
                  '**Off-centre**: rent a bike, take the free ferry to Amsterdam Noord, or visit the windmills at Zaanse Schans.'],
    'prague': ['**Old Town**: the Old Town Square, the Astronomical Clock, then cross Charles Bridge early before the crowds.',
               '**Castle district**: Prague Castle, St Vitus Cathedral, Golden Lane, then down through Malá Strana.',
               '**Views and beer**: Petřín Hill or Letná Park for views, the Jewish Quarter, and a traditional beer hall.'],
    'lisbon': ['**Old Lisbon**: tram 28 through Alfama, São Jorge Castle and the viewpoints (miradouros).',
               '**Belém**: the Jerónimos Monastery, the Belém Tower and the original pastéis de Belém.',
               '**Baixa and Bairro Alto**: Praça do Comércio, Chiado, and dinner with fado music in the evening; or a day trip to Sintra.'],
    'vienna': ['**Imperial Vienna**: the Hofburg, St Stephen\'s Cathedral, and coffee and cake in a classic café.',
               '**Schönbrunn Palace** and its gardens, then the Naschmarkt.',
               '**Art**: the Belvedere (Klimt\'s The Kiss) or the Kunsthistorisches Museum, then the Prater and its giant wheel.'],
    'istanbul': ['**Sultanahmet**: Hagia Sophia, the Blue Mosque, the Basilica Cistern and Topkapı Palace.',
                 '**Markets and the Bosphorus**: the Grand Bazaar, the Spice Bazaar, then a Bosphorus ferry ride.',
                 '**Beyoğlu**: İstiklal Avenue, Galata Tower, and the Asian side (Kadıköy) by ferry for dinner.'],
    'madrid': ['**Art**: the Prado in the morning, then Retiro Park and the Crystal Palace.',
               '**Old Madrid**: Puerta del Sol, Plaza Mayor, the Royal Palace and the San Miguel market for tapas.',
               '**More art and nightlife**: the Reina Sofía (Picasso\'s Guernica), then La Latina or Malasaña in the evening.'],
    'florence': ['**Centre**: the Duomo (climb Brunelleschi\'s dome, booking needed), the Baptistery and Piazza della Signoria.',
                 '**Art**: the Uffizi Gallery in the morning and Michelangelo\'s David at the Accademia (book both), then the Ponte Vecchio.',
                 '**Oltrarno**: the Pitti Palace and Boboli Gardens, then sunset at Piazzale Michelangelo.'],
    'venice': ['**St Mark\'s**: St Mark\'s Basilica, the Doge\'s Palace and the bell tower, then get lost in the alleys.',
               '**Grand Canal**: vaporetto line 1 along the Grand Canal, the Rialto market and bridge, and the Accademia gallery.',
               '**Islands**: Murano for glass and Burano for its colourful houses.'],
}

# ------------------------------------------------------------------------------------------------- other how-to answers
HOWTO = [
    (r'(?:make|get)\s+(?:my\s+)?(?:python\s+)?(?:code|script|program)\s+(?:run\s+)?faster(?:\s+in python)?|speed up (?:my\s+)?python|python (?:(?:script|code|program|loop) )?(?:is |runs )?(?:too |really |very |so )?slow|optimi[sz]e (?:my )?python',
     'Ways to make Python code faster, roughly in the order they pay off:\n\n'
     '1. **Measure first**: find the slow part with `python -m cProfile -s cumtime script.py` (or `time.perf_counter()` around a block). Most of the time is usually in one or two places.\n'
     '2. **Use a better algorithm or data structure**: a `set` or `dict` lookup is constant time, while `x in some_list` scans the whole list; avoid nested loops over large data.\n'
     '3. **Use built-ins and the standard library**: `sum()`, `sorted()`, `max()`, list comprehensions, `collections.Counter` and `itertools` run in C and beat hand-written loops.\n'
     '4. **Vectorise numeric work with NumPy or pandas** instead of looping over numbers one by one.\n'
     '5. **Avoid repeated work**: move invariant code out of loops, cache results with `functools.lru_cache`, and join strings with `"".join(parts)` instead of `+=` in a loop.\n'
     '6. **Do I/O in bulk**: read files once, batch database queries, and use `concurrent.futures` or `asyncio` when waiting on the network.\n'
     '7. **Bigger steps if still needed**: PyPy, Numba or Cython for hot loops, or `multiprocessing` to use all CPU cores.'),
]

SIMPLE.update({
    'solar panel': ('Solar panels turn sunlight straight into electricity. Each panel is made of cells of silicon, a material whose electrons '
                    'get knocked loose when light hits it (the photovoltaic effect). The cell is built so those freed electrons can only '
                    'flow one way, which makes a direct current. An inverter then turns it into the alternating current your home uses, '
                    'and any surplus can charge a battery or go to the grid. A typical home panel turns about 20% of the sunlight into electricity.'),
    'idiom': ('An idiom is **a phrase whose meaning is different from its literal words**, which you have to learn as a whole. "It\'s '
              'raining cats and dogs" means it is raining heavily; "break a leg" means good luck; "spill the beans" means reveal a secret.'),
    'metaphor': ('A metaphor **describes something by saying it is something else**, to show a likeness: "time is a thief", "her voice '
                 'was music". A simile does the same with "like" or "as": "as brave as a lion".'),
    'simile': ('A simile **compares two things using "like" or "as"**: "as busy as a bee", "he ran like the wind". A metaphor makes the '
               'comparison without "like" or "as": "he was a rocket off the line".'),
    'compound interest': ('Compound interest is **interest on your interest**. Each year the interest is added to your balance, so next '
                          'year you earn interest on a bigger amount. $1,000 at 5% becomes $1,050 after a year, $1,102.50 after two, and '
                          'about $1,629 after ten. The same works against you on debts, which is why credit card balances grow so fast.'),
})
SIMPLE['solar panels'] = SIMPLE['solar panel']
