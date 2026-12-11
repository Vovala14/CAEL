"""Hand-written answer patterns, part 3 (0.4.6, 2026-11-30): nutrition, symptoms, practical how-tos, money terms,
tipping, phrases in other languages, famous plots, quotes, gifts, situations that change an answer (what to wear,
diets, budgets, pets, cities' climate, children's ages), countries' languages and currencies, basic recipes with
variants and coffee methods. Used by chat_tasks3.py. Fixed, checked texts only."""

# typical serving -> (serving, kcal)
CALORIES = {
    'banana': ('a medium banana (about 118 g)', 105), 'apple': ('a medium apple (about 180 g)', 95),
    'orange': ('a medium orange (about 130 g)', 62), 'egg': ('a large egg (about 50 g)', 72), 'boiled egg': ('a large boiled egg', 78),
    'slice of bread': ('a slice of white bread (about 30 g)', 80), 'bread': ('a slice of white bread (about 30 g)', 80),
    'rice': ('a cup of cooked white rice (about 160 g)', 205), 'pasta': ('a cup of cooked pasta (about 140 g)', 220),
    'avocado': ('a whole medium avocado (about 150 g)', 240), 'chicken breast': ('100 g of cooked chicken breast', 165),
    'milk': ('a 250 ml glass of whole milk', 150), 'coke': ('a 330 ml can of cola', 139), 'cola': ('a 330 ml can of cola', 139),
    'slice of pizza': ('a slice of cheese pizza (about 107 g)', 285), 'pizza': ('a slice of cheese pizza (about 107 g)', 285),
    'potato': ('a medium baked potato (about 170 g)', 160), 'olive oil': ('a tablespoon of olive oil', 119),
    'almonds': ('a 28 g handful of almonds (about 23 nuts)', 164), 'beer': ('a pint (568 ml) of 4.5% beer', 215),
    'glass of wine': ('a 150 ml glass of red wine', 125), 'wine': ('a 150 ml glass of red wine', 125),
    'strawberries': ('a cup of strawberries (about 150 g)', 50), 'grapes': ('a cup of grapes (about 150 g)', 104),
    'carrot': ('a medium carrot', 25), 'broccoli': ('a cup of chopped broccoli', 31), 'salmon': ('100 g of cooked salmon', 206),
    'oatmeal': ('a cup of cooked oatmeal', 158), 'porridge': ('a cup of cooked porridge', 158), 'yogurt': ('a cup of plain whole-milk yogurt', 149),
    'cheese': ('28 g (a matchbox-size piece) of cheddar', 115), 'peanut butter': ('a tablespoon of peanut butter', 94),
    'croissant': ('a medium butter croissant', 230), 'donut': ('a medium glazed doughnut', 250), 'doughnut': ('a medium glazed doughnut', 250),
    'cucumber': ('half a cucumber (about 150 g)', 23), 'tomato': ('a medium tomato', 22), 'mango': ('a cup of sliced mango', 99),
    'pear': ('a medium pear', 101), 'watermelon': ('a cup of diced watermelon', 46), 'chocolate': ('a 45 g milk chocolate bar', 235),
}

SYMPTOMS = {
    'flu': ('Flu (influenza) usually comes on **suddenly**: fever or feeling feverish, chills, aching muscles and body, tiredness or '
            'exhaustion, headache, a dry cough and a sore throat; some people, mostly children, also get vomiting or diarrhoea. '
            'Most healthy people recover in about a week with rest, fluids and paracetamol or ibuprofen. Get medical help if you have '
            'trouble breathing, chest pain, confusion, symptoms that get much worse or do not improve after a week, or if you are '
            'elderly, pregnant or have a long-term condition.'),
    'cold': ('A common cold comes on **gradually**: a runny or blocked nose, sneezing, sore throat, a mild cough, and sometimes a '
             'slight temperature or headache. It usually clears up in 7 to 10 days. Rest, drink plenty, and use honey and lemon or '
             'throat sweets for the sore throat. See a doctor if it lasts more than 3 weeks, you have a high fever, or you have trouble breathing.'),
    'hay fever': ('Hay fever (pollen allergy) causes sneezing, a runny or blocked nose, itchy red watery eyes, and an itchy throat, '
                  'mouth, nose or ears, worse on high-pollen days. Antihistamines from a pharmacy help most people; a doctor can help if they do not.'),
    'dehydration': ('Signs of dehydration: feeling thirsty, dark yellow strong-smelling urine, peeing less often, dizziness, tiredness, and a '
                    'dry mouth, lips and eyes. Drink water little and often. Get urgent help for confusion, a fast heartbeat, or no urine all day.'),
    'food poisoning': ('Food poisoning usually causes nausea, vomiting, diarrhoea, stomach cramps and sometimes a fever, starting hours to a '
                       'couple of days after the food. Most cases pass in a few days: sip fluids often to avoid dehydration. Get medical help '
                       'for blood in diarrhoea, signs of dehydration, symptoms lasting more than a few days, or if you are pregnant or elderly.'),
}

HOWTO3 = {
    'tie a tie': (r'tie (?:a |my )?(?:tie|necktie)', 'How to tie a tie (the four-in-hand knot, the easiest)', [
        'Put the tie around your collar with the wide end on your right, hanging about 30 cm lower than the narrow end.',
        'Cross the wide end over the narrow end.', 'Bring the wide end back underneath the narrow end.',
        'Cross it over the front again, from right to left.', 'Bring the wide end up through the loop around your neck from underneath.',
        'Push it down through the front knot you just made.', 'Hold the narrow end and slide the knot up to your collar; the tip should reach your belt buckle.']),
    'change a flat tyre': (r'change (?:a |my |the )?(?:flat )?(?:tire|tyre)|fix (?:a )?flat (?:tire|tyre)|(?:tire|tyre) (?:is )?flat', 'How to change a flat tyre', [
        'Stop somewhere flat and safe, away from traffic, put the hazard lights and handbrake on, and get passengers out.',
        'Get out the spare, the jack and the wheel wrench (usually under the boot floor).',
        'Loosen each wheel nut half a turn while the wheel is still on the ground.',
        'Place the jack at the jacking point shown in your manual and raise the car until the tyre is just off the ground.',
        'Remove the nuts and the wheel, put on the spare, and tighten the nuts by hand.',
        'Lower the car, then tighten the nuts firmly in a star pattern.',
        'Check the spare\'s pressure soon; a thin "space-saver" spare is usually limited to about 80 km/h (50 mph) and short distances.']),
    'jump-start a car': (r'jump[- ]?start (?:a |my |the )?car|jump (?:a |my )?car|car (?:battery )?(?:is )?dead', 'How to jump-start a car', [
        'Park the working car close, both engines off, handbrakes on.',
        'Red cable: clamp one end to the dead battery\'s + terminal, the other to the good battery\'s +.',
        'Black cable: clamp one end to the good battery\'s − terminal, the other to bare metal on the dead car\'s engine block, away from the battery.',
        'Start the working car and let it run for a few minutes.', 'Try to start the dead car. If it starts, leave it running.',
        'Remove the cables in reverse order: black from the engine block, black from the good battery, red from the good battery, red from the dead one.',
        'Drive for at least 20 to 30 minutes to recharge the battery. If it dies again, the battery may need replacing.']),
    'iron a shirt': (r'iron (?:a |my )?(?:shirt|blouse)', 'How to iron a shirt', [
        'Check the label and set the iron to the right heat (cotton hot, synthetics cooler). A slightly damp shirt irons best.',
        'Start with the collar: underside first, then the top, from the points inwards.', 'Do the cuffs, then each sleeve, laid flat along the seam.',
        'Iron the back, then each front panel, working around the buttons, not over them.',
        'Hang it straight away on a hanger and do up the top button.']),
    'lower blood pressure': (r'(?:lower|reduce|bring down|decrease)\s+(?:my |your |high )?blood pressure|high blood pressure', 'Ways to lower blood pressure', [
        'Cut down on salt: aim for under 5 to 6 g a day, and watch bread, cheese, processed meat and ready meals.',
        'Eat more fruit, vegetables, whole grains and pulses (the DASH diet is designed for this).',
        'Be active: about 150 minutes a week of brisk walking, cycling or swimming.', 'Lose weight if you are overweight; even a few kilos helps.',
        'Drink less alcohol and caffeine, and stop smoking.', 'Sleep well and find ways to manage stress.',
        'Check it regularly and see your doctor: high blood pressure often has no symptoms, and some people need medication.']),
    'start a small business': (r'start (?:a |my own |an? )?(?:small )?(?:business|company|side hustle)', 'How to start a small business', [
        'Test the idea cheaply: talk to 10 to 20 possible customers and, if you can, get a few to pay before you build much.',
        'Work out the numbers: costs, price, how many sales you need to break even, and how long your savings last.',
        'Start small and lean: one product or service done well, built from home or part-time if possible.',
        'Register the business and sort out tax and insurance as your country requires; a short session with an accountant saves money later.',
        'Keep business money in a separate account and track every income and expense.',
        'Find customers where they already are: local groups, word of mouth, a simple website and one social channel.',
        'Review every month what sells, what does not, and change course quickly.']),
    'make a budget': (r'make (?:a |my )?budget|create (?:a )?budget|budget (?:my|our) (?:money|income)|start budgeting', 'How to make a budget', [
        'Write down your monthly take-home pay.', 'List fixed costs: rent, bills, loan payments, subscriptions.',
        'Track a month of spending to see the variable costs: food, transport, going out.',
        'Use a simple rule as a starting point, such as 50/30/20: 50% needs, 30% wants, 20% savings and debt.',
        'Pay yourself first: move savings automatically on payday.', 'Check once a week and adjust; a budget is a plan, not a punishment.']),
}

FINANCE = {
    '401k': ('A **401(k)** is a US workplace retirement savings account. You choose a percentage of your pay to go in automatically before '
             'income tax (or after tax, in a Roth 401(k)), it is invested, usually in funds you pick, and it grows tax-free until you withdraw it '
             'in retirement. Many employers add a "match" (for example 50% of what you put in, up to 6% of salary), which is free money worth '
             'taking. Taking money out before age 59½ usually means tax plus a 10% penalty.'),
    'index fund': ('An **index fund** is an investment fund that simply copies a market index, such as the S&P 500 (the 500 biggest US companies) '
                   'or a world index, instead of paying managers to pick stocks. You own a tiny slice of every company in it, so it is widely '
                   'spread, and fees are very low. Over long periods most actively managed funds do worse than the index after fees, which is why '
                   'index funds are popular for long-term saving. Their value still rises and falls with the market.'),
    'etf': ('An **ETF** (exchange-traded fund) is a fund that holds a basket of investments, often copying an index, and trades on the stock '
            'exchange like a single share, so you can buy and sell it during the day. Many are low-cost index funds.'),
    'roth ira': ('A **Roth IRA** is a US individual retirement account you pay into with money that has already been taxed; the investments grow '
                 'tax-free and withdrawals in retirement (after 59½, with the account open 5 years) are tax-free. There are yearly contribution and income limits.'),
    'credit card': ('A **credit card** lets you borrow money from the card company up to a limit each time you pay. Every month you get a statement: '
                    'pay the full balance by the due date and you usually pay **no interest**; pay less and interest (often 20% a year or more) is charged '
                    'on what is left, which grows quickly. You must pay at least the minimum each month. Used well, a card builds your credit history, '
                    'and it gives stronger fraud and purchase protection than a debit card.'),
    'credit score': ('A **credit score** is a number lenders use to judge how likely you are to repay. It is built from your history: paying on time '
                     'raises it, missed payments, high card balances and many new applications lower it.'),
    'mortgage': ('A **mortgage** is a long-term loan to buy a home, with the home as security. You pay a deposit (often 5 to 20%), borrow the rest, and '
                 'repay it monthly over 25 to 30 years; each payment covers interest and part of the loan. With a fixed rate the payment stays the same '
                 'for the fixed period; with a variable rate it moves with interest rates. If you stop paying, the lender can repossess the home.'),
    'interest rate': ('An **interest rate** is the price of money: the percentage charged per year for borrowing, or paid for saving. Central banks '
                      'raise rates to cool inflation and cut them to encourage spending.'),
    'stock': ('A **stock** (or share) is a small piece of ownership in a company. If the company grows and profits, the share usually becomes worth more '
              'and may pay dividends; if it struggles, the share can lose value.'),
    'bond': ('A **bond** is a loan you make to a government or company; they pay you interest and return the money on a set date. Usually steadier than stocks, with lower returns.'),
}

TIPPING = ('In the **United States**, tipping is expected because many service workers rely on it:\n\n'
           '- **Restaurants (table service):** 15 to 20% of the bill before tax; 18 to 20% is common now, more for great service.\n'
           '- **Bars:** about $1 to $2 a drink, or 15 to 20% of the tab.\n- **Taxis and rideshares:** 15 to 20%.\n'
           '- **Food delivery:** 15 to 20%, at least a few dollars.\n- **Hotel housekeeping:** $2 to $5 a night; **porters** $1 to $2 a bag.\n'
           '- **Hairdressers and barbers:** 15 to 20%.\n- **Counter service and coffee shops:** optional, often $1 or 10%.\n\n'
           'Check the bill first: some restaurants already add a service charge, especially for large groups.\n\n'
           'Elsewhere it differs: in the UK and much of Europe about 10% at restaurants (or rounding up) is normal and often already included; '
           'in Japan tipping is not expected and can even confuse people.')

PHRASES = {
    'hello': {'spanish': 'hola', 'french': 'bonjour', 'german': 'hallo', 'italian': 'ciao', 'portuguese': 'olá', 'japanese': 'こんにちは (konnichiwa)', 'dutch': 'hallo', 'russian': 'привет (privet)'},
    'goodbye': {'spanish': 'adiós', 'french': 'au revoir', 'german': 'auf Wiedersehen (or tschüss)', 'italian': 'arrivederci (or ciao)', 'portuguese': 'adeus (or tchau)', 'japanese': 'さようなら (sayōnara)', 'dutch': 'tot ziens', 'russian': 'до свидания (do svidaniya)'},
    'thank you': {'spanish': 'gracias', 'french': 'merci', 'german': 'danke', 'italian': 'grazie', 'portuguese': 'obrigado (said by a man) / obrigada (by a woman)', 'japanese': 'ありがとう (arigatō)', 'dutch': 'dank je', 'russian': 'спасибо (spasibo)'},
    'please': {'spanish': 'por favor', 'french': "s'il vous plaît", 'german': 'bitte', 'italian': 'per favore', 'portuguese': 'por favor', 'japanese': 'お願いします (onegaishimasu)', 'dutch': 'alstublieft', 'russian': 'пожалуйста (pozhaluysta)'},
    'good morning': {'spanish': 'buenos días', 'french': 'bonjour', 'german': 'guten Morgen', 'italian': 'buongiorno', 'portuguese': 'bom dia', 'japanese': 'おはようございます (ohayō gozaimasu)', 'dutch': 'goedemorgen', 'russian': 'доброе утро (dobroye utro)'},
    'good night': {'spanish': 'buenas noches', 'french': 'bonne nuit', 'german': 'gute Nacht', 'italian': 'buonanotte', 'portuguese': 'boa noite', 'japanese': 'おやすみなさい (oyasuminasai)', 'dutch': 'goedenacht (or welterusten)', 'russian': 'спокойной ночи (spokoynoy nochi)'},
    'i love you': {'spanish': 'te quiero (or, more intense, te amo)', 'french': "je t'aime", 'german': 'ich liebe dich', 'italian': 'ti amo (to a partner) / ti voglio bene (to family and friends)', 'portuguese': 'eu te amo', 'japanese': '愛してる (aishiteru), though people often say 好きだよ (suki da yo)', 'dutch': 'ik hou van je', 'russian': 'я тебя люблю (ya tebya lyublyu)'},
    'sorry': {'spanish': 'lo siento (or perdón)', 'french': 'désolé(e) (or pardon)', 'german': 'Entschuldigung (or es tut mir leid)', 'italian': 'scusa (informal) / mi dispiace', 'portuguese': 'desculpa', 'japanese': 'ごめんなさい (gomen nasai) / すみません (sumimasen)', 'dutch': 'sorry (or het spijt me)', 'russian': 'извините (izvinite)'},
    'how are you': {'spanish': '¿cómo estás?', 'french': 'comment ça va ?', 'german': 'wie geht es dir?', 'italian': 'come stai?', 'portuguese': 'como vai? (or tudo bem?)', 'japanese': 'お元気ですか (o-genki desu ka)', 'dutch': 'hoe gaat het?', 'russian': 'как дела? (kak dela)'},
    'happy birthday': {'spanish': 'feliz cumpleaños', 'french': 'joyeux anniversaire', 'german': 'alles Gute zum Geburtstag', 'italian': 'buon compleanno', 'portuguese': 'feliz aniversário', 'japanese': 'お誕生日おめでとう (o-tanjōbi omedetō)', 'dutch': 'gefeliciteerd (or fijne verjaardag)', 'russian': 'с днём рождения (s dnyom rozhdeniya)'},
    'cheers': {'spanish': '¡salud!', 'french': 'santé ! (or à la vôtre !)', 'german': 'Prost!', 'italian': 'cin cin! (or salute!)', 'portuguese': 'saúde!', 'japanese': '乾杯 (kanpai)', 'dutch': 'proost!', 'russian': 'за здоровье! (za zdorovye)'},
    'good luck': {'spanish': 'buena suerte', 'french': 'bonne chance', 'german': 'viel Glück', 'italian': 'buona fortuna (or in bocca al lupo)', 'portuguese': 'boa sorte', 'japanese': '頑張って (ganbatte)', 'dutch': 'veel succes', 'russian': 'удачи (udachi)'},
    'excuse me': {'spanish': 'disculpe (or perdone)', 'french': 'excusez-moi', 'german': 'Entschuldigung', 'italian': 'mi scusi', 'portuguese': 'com licença', 'japanese': 'すみません (sumimasen)', 'dutch': 'pardon', 'russian': 'извините (izvinite)'},
    'yes': {'spanish': 'sí', 'french': 'oui', 'german': 'ja', 'italian': 'sì', 'portuguese': 'sim', 'japanese': 'はい (hai)', 'dutch': 'ja', 'russian': 'да (da)'},
    'no': {'spanish': 'no', 'french': 'non', 'german': 'nein', 'italian': 'no', 'portuguese': 'não', 'japanese': 'いいえ (iie)', 'dutch': 'nee', 'russian': 'нет (nyet)'},
    'welcome': {'spanish': 'bienvenido', 'french': 'bienvenue', 'german': 'willkommen', 'italian': 'benvenuto', 'portuguese': 'bem-vindo', 'japanese': 'ようこそ (yōkoso)', 'dutch': 'welkom', 'russian': 'добро пожаловать (dobro pozhalovat)'},
    'see you later': {'spanish': 'hasta luego', 'french': 'à plus tard (or à tout à l\'heure)', 'german': 'bis später', 'italian': 'a dopo (or ci vediamo)', 'portuguese': 'até logo', 'japanese': 'またね (mata ne)', 'dutch': 'tot later', 'russian': 'до встречи (do vstrechi)'},
}

PLOTS = {
    'romeo and juliet': ('Romeo and Juliet', 'William Shakespeare', 'In Verona, Romeo Montague and Juliet Capulet, children of two feuding families, fall in love at a party and marry in secret with the help of Friar Laurence. '
                         'After Romeo kills Juliet\'s cousin Tybalt in a street fight, he is banished. To avoid an arranged marriage, Juliet takes a potion that makes her seem dead; '
                         'the message explaining the plan never reaches Romeo, who finds her "dead", poisons himself, and Juliet, waking, stabs herself. Their deaths finally end the feud.'),
    'hamlet': ('Hamlet', 'William Shakespeare', 'Prince Hamlet of Denmark learns from his father\'s ghost that his uncle Claudius murdered the king and married Hamlet\'s mother. '
               'Hamlet pretends to be mad while he tests the truth, kills Polonius by mistake, and drives Ophelia to grief and death. In a final duel arranged by Claudius, '
               'Hamlet, his mother, Laertes and Claudius all die, and Fortinbras of Norway takes the throne.'),
    'macbeth': ('Macbeth', 'William Shakespeare', 'Three witches tell the Scottish general Macbeth he will be king. Urged on by Lady Macbeth, he murders King Duncan and takes the crown, '
                'then kills more people to keep it. Guilt drives Lady Macbeth to madness and death, and Macbeth is defeated and killed by Macduff.'),
    'pride and prejudice': ('Pride and Prejudice', 'Jane Austen', 'Elizabeth Bennet, one of five daughters in a family that needs good marriages, takes an instant dislike to the proud, wealthy Mr Darcy. '
                            'Misunderstandings, a disastrous first proposal and a family scandal follow, until Darcy quietly rescues the Bennets\' reputation and each realises their own pride and prejudice. They marry.'),
    '1984': ('Nineteen Eighty-Four', 'George Orwell', 'In Oceania, a totalitarian state ruled by the Party and its leader Big Brother, Winston Smith secretly rebels by keeping a diary and having a forbidden affair with Julia. '
             'They are caught by the Thought Police; under torture in the Ministry of Love, Winston betrays Julia and ends up loving Big Brother.'),
    'the great gatsby': ('The Great Gatsby', 'F. Scott Fitzgerald', 'On Long Island in 1922, Nick Carraway watches his mysterious, rich neighbour Jay Gatsby throw lavish parties in the hope of winning back Daisy Buchanan, now married to Tom. '
                         'The affair ends in disaster: Daisy, driving Gatsby\'s car, kills Tom\'s mistress Myrtle, and Myrtle\'s husband shoots Gatsby, who dies almost alone.'),
    'to kill a mockingbird': ('To Kill a Mockingbird', 'Harper Lee', 'In 1930s Alabama, young Scout Finch watches her father, the lawyer Atticus, defend Tom Robinson, a Black man falsely accused of raping a white woman. '
                              'Despite clear evidence of his innocence, Tom is convicted and later killed. Meanwhile the reclusive neighbour Boo Radley, feared by the children, saves Scout and her brother from an attack.'),
    'frankenstein': ('Frankenstein', 'Mary Shelley', 'Young scientist Victor Frankenstein builds and brings to life a creature, then abandons it in horror. Rejected by everyone, the intelligent creature turns to revenge, killing Victor\'s loved ones; '
                     'Victor pursues it to the Arctic, where he dies, and the creature vanishes into the ice.'),
    'the hobbit': ('The Hobbit', 'J. R. R. Tolkien', 'Bilbo Baggins, a comfort-loving hobbit, is swept by the wizard Gandalf into a quest with thirteen dwarves to win back their treasure from the dragon Smaug. '
                   'On the way he finds a magic ring and grows brave; Smaug is killed, a battle over the treasure is fought, and Bilbo returns home changed.'),
    'the lord of the rings': ('The Lord of the Rings', 'J. R. R. Tolkien', 'The hobbit Frodo inherits the One Ring, which the Dark Lord Sauron needs to rule Middle-earth. With a fellowship of companions, and later only his friend Sam, '
                              'he travels to Mordor to destroy it in Mount Doom while others fight Sauron\'s armies. The Ring is destroyed, Sauron falls, and Aragorn becomes king.'),
    'harry potter': ('Harry Potter and the Philosopher\'s Stone', 'J. K. Rowling', 'Orphan Harry Potter learns on his eleventh birthday that he is a wizard and goes to Hogwarts, where he makes friends with Ron and Hermione. '
                     'They discover that someone is trying to steal the Philosopher\'s Stone to bring back the dark wizard Voldemort, who killed Harry\'s parents, and Harry stops him.'),
    'the odyssey': ('The Odyssey', 'Homer', 'After the Trojan War, the Greek hero Odysseus spends ten years trying to sail home to Ithaca, facing the Cyclops, the witch Circe, the Sirens and the anger of the sea god Poseidon. '
                    'Meanwhile suitors besiege his wife Penelope. He finally returns in disguise, kills the suitors with his son Telemachus, and is reunited with Penelope.'),
    'cinderella': ('Cinderella', 'a traditional fairy tale (best known from Charles Perrault)', 'Cinderella is treated as a servant by her stepmother and stepsisters. With her fairy godmother\'s help she goes to the royal ball, '
                   'where the prince falls for her, but she must leave at midnight and loses a glass slipper. The prince searches the kingdom, the slipper fits only her, and they marry.'),
    'moby dick': ('Moby-Dick', 'Herman Melville', 'The sailor Ishmael joins the whaling ship Pequod, whose Captain Ahab is obsessed with killing the white whale that took his leg. '
                  'After a long voyage they find Moby Dick; in a three-day chase the whale destroys the ship, and Ishmael is the only survivor.'),
    'of mice and men': ('Of Mice and Men', 'John Steinbeck', 'During the Great Depression, two migrant workers, the clever George and the strong but childlike Lennie, dream of owning a small farm. '
                        'On a California ranch Lennie accidentally kills the boss\'s son\'s wife, and George shoots Lennie himself to spare him from a lynch mob.'),
}

QUOTES = [
    ('The only way to do great work is to love what you do.', 'Steve Jobs, Stanford commencement speech, 2005'),
    ('Start where you are. Use what you have. Do what you can.', 'often attributed to Arthur Ashe'),
    ('Small steps every day add up to big changes.', 'a line of my own'),
    ('You don\'t have to feel ready to begin. Beginning is how you get ready.', 'a line of my own'),
    ('The best time to plant a tree was 20 years ago. The second best time is now.', 'a well-known proverb'),
    ('Fall seven times, stand up eight.', 'a Japanese proverb'),
    ('Progress, not perfection.', 'a common saying'),
]

GIFTS = {
    'mom': ['A framed family photo or a photo book of the year', 'A day out together: lunch, a spa morning or a show', 'Her favourite flowers with a handwritten card',
            'A cosy upgrade: a soft blanket, slippers or a good mug with her favourite tea or coffee', 'A class she has mentioned (pottery, painting, cooking)', 'A book by an author she loves'],
    'dad': ['A good tool, gadget or kitchen knife for something he already enjoys', 'An experience: a match, a golf lesson, a brewery or distillery tour',
            'A photo book or framed picture', 'His favourite drink or snack with a note', 'A book or biography on a topic he likes', 'A day doing something together'],
    'friend': ['Something tied to an inside joke', 'A plant and a nice pot', 'A good candle or a cookbook', 'Tickets to something you can do together', 'A small "self-care" box'],
    'partner': ['A planned date doing something new together', 'A handwritten letter with a small meaningful gift', 'Something they keep saying they need but would not buy themselves',
                'A photo book of your favourite moments', 'A weekend away'],
    'teacher': ['A heartfelt card from the student (often valued most)', 'A plant or flowers', 'A good pen or notebook', 'A gift card for a coffee shop or bookshop'],
    'kid': ['Building sets or craft kits', 'A book in a series they love', 'Outdoor toys: a ball, a kite, a scooter', 'A board game for the family', 'An experience: the zoo, a trampoline park'],
    'coworker': ['Good coffee or tea', 'A desk plant', 'Nice chocolates', 'A notebook and pen'],
    'grandma': ['A photo book or a framed picture of the grandchildren', 'A visit with lunch', 'A soft blanket or warm slippers', 'Flowers or a plant'],
}
GIFT_ALIAS = {'mum': 'mom', 'mother': 'mom', 'father': 'dad', 'boyfriend': 'partner', 'girlfriend': 'partner', 'wife': 'partner', 'husband': 'partner',
              'best friend': 'friend', 'colleague': 'coworker', 'boss': 'coworker', 'son': 'kid', 'daughter': 'kid', 'child': 'kid', 'nephew': 'kid', 'niece': 'kid',
              'grandmother': 'grandma', 'granny': 'grandma', 'grandpa': 'dad', 'grandfather': 'dad', 'sister': 'friend', 'brother': 'friend'}

WEAR = {
    'job interview': 'For a job interview, dress **one step smarter than the people who work there**. For an office job: a suit or smart trousers or skirt with a '
                     'shirt or blouse, plain colours (navy, grey, black), and clean, polished shoes. For a creative or casual workplace: smart-casual, such as chinos '
                     'or dark jeans, a neat shirt or top and a blazer. Make sure everything fits and is ironed, keep jewellery and scent light, and lay it all out the night before.',
    'wedding': 'For a wedding, check the invitation for a dress code first. With none given, aim for **smart and festive**: a suit (a tie is usually welcome) or a '
               'dress or smart jumpsuit, in any colour except white or cream, which are traditionally kept for the bride. Wear shoes you can stand and dance in, '
               'and bring a layer for the evening.',
    'first date': 'For a first date, wear **something you feel like yourself in, one notch smarter than everyday**: clean jeans or chinos with a nice shirt or top, '
                  'and comfortable shoes. Dress for the place: smarter for a nice restaurant, casual for coffee or a walk.',
    'funeral': 'For a funeral, wear **dark, plain and modest** clothes: black, navy or dark grey, such as a suit or a simple dress or trousers with a dark top. '
               'Some families ask for colours; check the notice.',
    'party': 'For a party, check if there is a theme or dress code. Otherwise smart-casual works almost everywhere: something you feel good in and can move around in.',
}

PETS = {
    'sick': ('If your {pet} seems unwell, watch closely and **call a vet** for advice; most will tell you on the phone whether it can wait. '
             'Go **straight away** if {pron} has trouble breathing, collapses, has a seizure, repeated vomiting or diarrhoea (especially with blood), '
             'cannot pee, has eaten something poisonous, or is in obvious pain. Meanwhile keep {obj} warm and quiet, offer water, and note the symptoms '
             'and when they started, to tell the vet.'),
    'not eating': ('A {pet} skipping a meal or two can be a passing upset, but it is worth taking seriously. Check for other signs: vomiting, diarrhoea, '
                   'tiredness, drinking much more or less, or pain. Offer fresh water and a little of {poss} usual food (slightly warmed food can help). '
                   '**Call a vet** if {pron} has not eaten for more than a day ({cat_note}), or straight away if there are other symptoms, a puppy or kitten '
                   'is involved, or {pron} might have swallowed something.'),
}

DIETS = {
    'vegetarian': ['Vegetable stir-fry with tofu or eggs and rice', 'Chickpea and spinach curry with rice', 'Mushroom risotto', 'Pasta with tomato, '
                   'roasted vegetables and mozzarella', 'Bean chilli with tortillas', 'Halloumi and vegetable traybake'],
    'vegan': ['Chickpea and spinach curry with coconut milk', 'Lentil bolognese', 'Tofu and vegetable stir-fry with rice', 'Black bean tacos with avocado',
              'Roasted vegetable and hummus wraps', 'Peanut noodles with crunchy vegetables'],
    'vegan breakfast': ['Oats or porridge made with oat or soy milk, topped with fruit and nut butter', 'Tofu scramble with spinach and toast',
                        'Avocado on toast with tomatoes', 'A smoothie with banana, berries, oats and soy yogurt', 'Chia pudding made the night before'],
    'vegetarian breakfast': ['Eggs any way with toast', 'Greek yogurt with granola and fruit', 'Porridge with banana and honey', 'Avocado toast with a poached egg', 'A veggie omelette'],
    'gluten-free': ['Rice bowls with chicken or tofu and vegetables', 'Jacket potatoes with chilli or beans', 'Risotto', 'Omelettes or frittatas', 'Curry with rice',
                    'Salmon with roasted potatoes and greens'],
    'keto': ['Salmon or chicken with buttered green vegetables', 'Omelette with cheese and spinach', 'Burger patties with salad', 'Cauliflower "rice" stir-fry'],
}

BUDGET_ITEMS = {
    'laptop': [(400, 'At under $400, look for a Chromebook or a basic Windows laptop with at least 8 GB of RAM and an SSD (not eMMC); good for web, documents and streaming.'),
               (700, 'Around $500 to $700 you can get a solid all-rounder: a recent Intel Core i5 or AMD Ryzen 5, 8 to 16 GB of RAM, a 512 GB SSD and a 1080p IPS screen.'),
               (1200, 'Around $800 to $1,200: lighter, better-built laptops with longer battery life, such as a MacBook Air or a premium Windows ultrabook, or an entry gaming laptop.'),
               (10 ** 9, 'Above $1,200: high-end machines for heavy creative work or gaming, with powerful graphics and great screens.')],
    'phone': [(250, 'Under $250, a budget Android from Samsung (A series), Motorola or Xiaomi covers the basics well; check how many years of updates it gets.'),
              (500, 'Around $300 to $500: a strong mid-range phone (Google Pixel "a" series, Samsung A5x) with a good camera and long updates.'),
              (10 ** 9, 'Over $500: flagship-level cameras and performance (iPhone, Pixel, Galaxy S), or last year\'s flagship on sale.')],
    'tv': [(400, 'Under $400, a 43 to 55 inch 4K LED TV from a known brand is realistic.'), (1000, 'Up to $1,000: a 55 to 65 inch with better contrast (QLED or mini-LED).'),
           (10 ** 9, 'Over $1,000: OLED for the best picture and contrast.')],
    'headphones': [(100, 'Under $100: good wired or basic wireless earbuds and headphones; look for comfort and reviews of sound.'),
                   (250, 'Around $100 to $250: very good wireless headphones with noise cancelling.'), (10 ** 9, 'Over $250: top noise cancelling and sound (Sony, Bose, Apple).')],
}

CLIMATE = {
    'london': {'winter': 'mild, grey and damp: daytime highs around 8 °C, nights near 2 to 3 °C, frequent drizzle and short days (dark by about 4 pm in December); snow is rare and usually brief',
               'summer': 'mild to warm: highs around 22 to 24 °C, with occasional heatwaves above 30 °C and showers'},
    'paris': {'winter': 'cool and often grey: highs around 7 to 8 °C, nights around 2 to 3 °C, with occasional frost and rare snow',
              'summer': 'warm: highs around 25 °C, sometimes heatwaves above 35 °C'},
    'new york': {'winter': 'cold: highs around 4 °C, nights below freezing, with several snowstorms most winters',
                 'summer': 'hot and humid: highs around 29 °C, often feeling hotter, with thunderstorms'},
    'tokyo': {'winter': 'cool, dry and sunny: highs around 10 °C, nights near 2 °C, little snow',
              'summer': 'hot and very humid: highs around 30 to 31 °C, with a rainy season in June and typhoons possible in late summer'},
    'berlin': {'winter': 'cold and grey: highs around 3 °C, nights below freezing, some snow', 'summer': 'warm: highs around 24 °C'},
    'sydney': {'winter': 'mild (June to August): highs around 17 °C, nights around 8 °C, fairly sunny', 'summer': 'warm to hot (December to February): highs around 26 °C, humid'},
    'madrid': {'winter': 'cool and sunny: highs around 10 °C, cold nights near 0 to 3 °C', 'summer': 'very hot and dry: highs around 32 to 33 °C'},
    'rome': {'winter': 'mild: highs around 12 to 13 °C, nights around 3 to 4 °C, with rainy spells', 'summer': 'hot and dry: highs around 30 to 31 °C'},
    'moscow': {'winter': 'very cold and snowy: highs around −4 °C, nights around −10 °C, colder snaps below −20 °C', 'summer': 'warm: highs around 23 °C'},
    'toronto': {'winter': 'cold and snowy: highs around −1 °C, nights around −8 °C', 'summer': 'warm and humid: highs around 27 °C'},
    'chicago': {'winter': 'cold, windy and snowy: highs around 0 °C, nights around −8 °C', 'summer': 'warm to hot: highs around 28 °C'},
    'los angeles': {'winter': 'mild and sunny: highs around 20 °C, nights around 9 °C, most of the year\'s rain', 'summer': 'warm and dry: highs around 28 to 29 °C'},
    'dublin': {'winter': 'mild, wet and windy: highs around 8 °C, nights around 3 °C', 'summer': 'mild: highs around 19 °C'},
    'amsterdam': {'winter': 'cool, damp and windy: highs around 6 °C, nights around 1 °C', 'summer': 'mild: highs around 22 °C'},
}

COUNTRIES = {
    'spain': ('Spanish (Castilian); Catalan, Galician and Basque are also official in their regions', 'the euro (€)'),
    'france': ('French', 'the euro (€)'), 'germany': ('German', 'the euro (€)'), 'italy': ('Italian', 'the euro (€)'),
    'portugal': ('Portuguese', 'the euro (€)'), 'netherlands': ('Dutch', 'the euro (€)'), 'belgium': ('Dutch (Flemish), French and German', 'the euro (€)'),
    'austria': ('German', 'the euro (€)'), 'ireland': ('English and Irish', 'the euro (€)'), 'greece': ('Greek', 'the euro (€)'),
    'switzerland': ('German, French, Italian and Romansh', 'the Swiss franc (CHF)'), 'united kingdom': ('English (also Welsh, Scottish Gaelic and others)', 'the pound sterling (£)'),
    'uk': ('English', 'the pound sterling (£)'), 'england': ('English', 'the pound sterling (£)'), 'japan': ('Japanese', 'the yen (¥)'),
    'china': ('Mandarin Chinese (Standard Chinese)', 'the renminbi (yuan, ¥)'), 'india': ('Hindi and English officially, with 22 scheduled languages', 'the Indian rupee (₹)'),
    'brazil': ('Portuguese', 'the Brazilian real (R$)'), 'mexico': ('Spanish', 'the Mexican peso'), 'argentina': ('Spanish', 'the Argentine peso'),
    'canada': ('English and French', 'the Canadian dollar'), 'united states': ('English (no official federal language)', 'the US dollar ($)'),
    'usa': ('English (no official federal language)', 'the US dollar ($)'), 'australia': ('English', 'the Australian dollar'),
    'russia': ('Russian', 'the Russian rouble'), 'poland': ('Polish', 'the złoty'), 'sweden': ('Swedish', 'the Swedish krona'), 'norway': ('Norwegian', 'the Norwegian krone'),
    'denmark': ('Danish', 'the Danish krone'), 'turkey': ('Turkish', 'the Turkish lira'), 'egypt': ('Arabic', 'the Egyptian pound'),
    'south korea': ('Korean', 'the South Korean won'), 'thailand': ('Thai', 'the Thai baht'), 'vietnam': ('Vietnamese', 'the Vietnamese đồng'),
    'south africa': ('12 official languages, including Zulu, Xhosa, Afrikaans and English', 'the South African rand'),
    'egypt ': ('Arabic', 'the Egyptian pound'), 'czech republic': ('Czech', 'the Czech koruna'), 'hungary': ('Hungarian', 'the forint'),
    'new zealand': ('English, Māori and New Zealand Sign Language', 'the New Zealand dollar'), 'israel': ('Hebrew (Arabic has a special status)', 'the new shekel'),
    'saudi arabia': ('Arabic', 'the Saudi riyal'), 'indonesia': ('Indonesian', 'the Indonesian rupiah'), 'philippines': ('Filipino and English', 'the Philippine peso'),
    'ukraine': ('Ukrainian', 'the hryvnia'), 'iceland': ('Icelandic', 'the Icelandic króna'), 'finland': ('Finnish and Swedish', 'the euro (€)'),
}

RECIPES = {
    'tomato soup': dict(title='Easy tomato soup (serves 4, about 30 minutes)',
                        ing=['1 onion, chopped', '2 garlic cloves', '2 tbsp olive oil', '2 tins (800 g) chopped tomatoes', '500 ml vegetable stock', '1 tsp sugar',
                             'salt and pepper', 'a splash of cream (optional)'],
                        steps=['Soften the onion in the oil for 8 minutes, add the garlic for 1 minute.', 'Add the tomatoes, stock and sugar; simmer 15 minutes.',
                               'Blend until smooth, season, and stir in the cream if using.'],
                        vegan={'a splash of cream (optional)': 'a splash of oat cream or coconut milk (optional)'}),
    'lentil soup': dict(title='Red lentil soup (serves 4, about 30 minutes)',
                        ing=['1 onion and 2 carrots, chopped', '2 tbsp olive oil', '1 tsp ground cumin', '200 g red lentils, rinsed', '1.2 litres vegetable stock',
                             'juice of half a lemon', 'salt and pepper'],
                        steps=['Soften the onion and carrots in the oil for 8 minutes, stir in the cumin.', 'Add the lentils and stock, simmer 20 minutes until soft.',
                               'Blend some or all of it, add lemon juice and season.'], vegan={}),
    'chicken soup': dict(title='Chicken noodle soup (serves 4, about 40 minutes)',
                         ing=['1 onion, 2 carrots and 2 celery sticks, chopped', '1 tbsp butter or oil', '2 chicken breasts or 4 thighs', '1.5 litres chicken stock',
                              '100 g egg noodles', 'salt, pepper and parsley'],
                         steps=['Soften the vegetables in the butter for 8 minutes.', 'Add the chicken and stock, simmer 20 minutes, then lift out the chicken and shred it.',
                                'Add the noodles for 4 to 5 minutes, return the chicken, season and add parsley.'],
                         vegan={'2 chicken breasts or 4 thighs': '1 tin of chickpeas, drained', '1.5 litres chicken stock': '1.5 litres vegetable stock',
                                '1 tbsp butter or oil': '1 tbsp olive oil', '100 g egg noodles': '100 g egg-free noodles or spaghetti'}),
    'vegetable soup': dict(title='Vegetable soup (serves 4, about 35 minutes)',
                           ing=['1 onion, 2 carrots, 2 celery sticks and 2 potatoes, chopped', '2 tbsp olive oil', '1 tin chopped tomatoes', '1.2 litres vegetable stock',
                                'a handful of green beans or peas', 'salt, pepper and a pinch of dried herbs'],
                           steps=['Soften the onion, carrots and celery in the oil for 8 minutes.', 'Add the potatoes, tomatoes, stock and herbs; simmer 15 minutes.',
                                  'Add the beans or peas for 5 minutes, season, and serve chunky or blended.'], vegan={}),
    'pancakes': dict(title='Simple pancakes (makes about 8, 20 minutes)',
                     ing=['200 g plain flour', '2 tsp baking powder', '1 tbsp sugar', 'a pinch of salt', '1 egg', '300 ml milk', '1 tbsp melted butter, plus more for the pan'],
                     steps=['Whisk the flour, baking powder, sugar and salt.', 'Whisk in the egg, milk and melted butter until just smooth (a few lumps are fine).',
                            'Cook ladlefuls in a buttered pan over medium heat until bubbles appear, flip, and cook another minute.'],
                     vegan={'1 egg': '1 mashed ripe banana (or 1 tbsp ground flaxseed mixed with 3 tbsp water)', '300 ml milk': '300 ml oat or soy milk',
                            '1 tbsp melted butter, plus more for the pan': '1 tbsp vegetable oil, plus more for the pan'}),
}
SOUP_DEFAULT = 'vegetable soup'

COFFEE = {
    'french press': ('French press (cafetière)', ['Use coarsely ground coffee: about 1 tablespoon (7 g) per 120 ml of water; 30 g for a 500 ml press.',
                     'Heat water to just off the boil (about 93 to 96 °C; wait 30 seconds after boiling).', 'Pour a little water to wet the grounds, wait 30 seconds, then add the rest and stir.',
                     'Put the lid on and wait 4 minutes.', 'Press the plunger down slowly and steadily, then pour straight away so it does not keep brewing.']),
    'pour over': ('Pour-over (filter cone)', ['Use medium-fine ground coffee: about 15 g per 250 ml of water.', 'Rinse the paper filter with hot water and discard the water.',
                  'Add the coffee, pour just enough water to wet it, and wait 30 seconds.', 'Pour the rest slowly in circles, over 2 to 3 minutes in total.']),
    'moka pot': ('Moka pot (stovetop espresso)', ['Fill the bottom with hot water up to the valve.', 'Fill the basket with fine ground coffee, level it, but do not press it down.',
                 'Screw it together and put it on medium heat with the lid open.', 'When the coffee gurgles and turns pale, take it off the heat at once.']),
    'cold brew': ('Cold brew', ['Mix coarse ground coffee and cold water, about 1 to 8 by weight (100 g to 800 ml).', 'Stir, cover and leave in the fridge 12 to 18 hours.',
                  'Strain through a fine sieve and filter; dilute with water or milk to taste. Keeps about a week in the fridge.']),
    'espresso': ('Espresso machine', ['Use finely ground coffee, about 18 g for a double shot.', 'Level and tamp it firmly and evenly.',
                 'Brew for about 25 to 30 seconds to get about 36 g (a double) of espresso with a golden crema.', 'Too fast and sour: grind finer. Too slow and bitter: grind coarser.']),
}

SIMPLE_MORE = {
    'quantum computing': ('Quantum computing uses **qubits**, which can be in a mix of 0 and 1 at once and can be linked (entangled), so for some problems, such as '
                          'simulating molecules or breaking certain codes, a quantum computer can find answers far faster than any ordinary computer. Today\'s machines '
                          'are still small and error-prone.'),
    'inflation': ('Inflation is the general rise in prices over time, so the same amount of money buys a little less each year.'),
}

PROS_CONS_MORE = {
    'living alone': (['complete freedom over your space, schedule and habits', 'peace and quiet when you want it', 'no arguments about chores or bills',
                      'you learn to rely on yourself'],
                     ['it costs more: all the rent and bills are yours', 'it can feel lonely, especially in the evenings', 'no one to help when you are ill or busy',
                      'all the chores are yours too'],
                     'It suits people who value space and independence, as long as they make an effort to stay connected with friends.'),
    'freelancing': (['you choose your clients, hours and where you work', 'your earnings can grow with your skills and reputation', 'variety'],
                    ['income can be irregular', 'no paid holidays, sick pay or employer pension', 'you must find clients and handle tax yourself'],
                    'It works best with savings for quiet months and a few steady clients before you leave a job.'),
    'studying abroad': (['a new language and culture', 'independence and confidence', 'an international network and a standout CV'],
                        ['costs and visas', 'homesickness', 'distance from family and friends'],
                        'For most people the experience is worth it if the costs are manageable.'),
    'owning a car': (['freedom to go anywhere, any time', 'easy for shopping, children and luggage', 'essential where public transport is poor'],
                     ['expensive: purchase, insurance, fuel, repairs, parking', 'traffic and parking stress', 'emissions'],
                     'In a city with good transport many people do fine without one; elsewhere it is often needed.'),
}

COMPARE_MORE = [
    (('netflix', 'disney+'), ('Netflix', 'Disney+'),
     'the biggest and broadest library: original series, films and documentaries from many countries, new releases every week',
     'Disney, Pixar, Marvel, Star Wars and National Geographic in one place; strongest for families and franchise fans',
     'Pick Netflix for variety and adult drama; Disney+ if you have children or love Marvel and Star Wars. Many people rotate, subscribing to one at a time.'),
]
