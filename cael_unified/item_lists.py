"""Items on request (authored, no model): "Suggest five snacks that keep in a desk drawer", "Recommend a few questions to
ask a landlord", "Give me three stretches for my wrists".

The request is read in three parts:
- the items asked for: the words after the request verb, up to "that/to/for/while/…" ("five quick, high-energy snacks");
- the kind of item, named only in that part, so "ways to warm cold feet" (a how-to) is not a list of anything;
- the limits, from the whole request ("without a cooler", "for a toddler", "no equipment", "that aren't candles").

Each item is tagged. Limits that must hold remove items without the tag, limits that only help rank items, and named
exclusions remove items that mention them. When too few items survive, there is no list: CAEL says less rather than
listing things that break the request.
"""
import re

# ------------------------------------------------------------------ limits read from the request
# (pattern, tag, mode): 'need' = the item must carry the tag; 'avoid' = it must not; 'prefer' = ranks it higher
LIMITS = [
    (r"\b(?:without (?:a |any )?(?:cooler|fridge|refrigerat\w*)|no (?:fridge|cooler)|desk drawers?|shelf|glovebox|"
     r"hik\w*|trail|road ?trip|car (?:ride|journey|trip)|long (?:drive|flight|journey)|portable|on the go|commute|"
     r"lunch ?box|backpack|travel\w*|flights?)\b", 'keeps', 'need'),
    (r"\b(?:toddlers?|babies|baby|under (?:three|four|five|[345])|[1-4][- ]years?[- ]olds?)\b", 'unsafe_small', 'avoid'),
    (r"\b(?:kids?|child|children|toddlers?|little ones|son|daughter)\b", 'kid', 'prefer'),
    (r"\b(?:high[- ]energy|energy|filling|hungry|full|sustain\w*|long day|full[- ]day)\b", 'filling', 'prefer'),
    (r"\bprotein\b", 'protein', 'prefer'),
    (r"\b(?:vegetarian|veggie|vegan|meat[- ]free|plant[- ]based|no meat|without meat)\b", 'meat', 'avoid'),
    (r"\b(?:no[- ]cook|without cooking|too hot to (?:cook|turn on)|without (?:turning on |using )?(?:the |an? )?"
     r"(?:stove|oven|hob))\b", 'nocook', 'need'),
    (r"\b(?:one[- ]pot|one[- ]pan|single pot|minimal (?:clean ?up|washing up|dishes))\b", 'onepot', 'need'),
    (r"\b(?:sheet[- ]pan|tray ?bake|traybake|baking tray|roasting tin)\b", 'traybake', 'need'),
    (r"\b(?:cheap|budget|affordable|inexpensive|under [$£€]?\d+|less than [$£€]?\d+|[$£€]\d+ or less|small budget|"
     r"low[- ]cost|frugal|free)\b", 'cheap', 'prefer'),
    (r"\b(?:quick|fast|minutes?|rush\w*|busy|in a hurry|no time)\b", 'quick', 'prefer'),
    (r"\b(?:relax\w*|calm\w*|wind(?:ing)? down|unwind\w*|sleep|bed ?time|stress\w*|chill\w*|soothing|peaceful|"
     r"ambient|mellow)\b", 'calm', 'need'),
    (r"\b(?:focus\w*|study\w*|concentrat\w*|deep work|working|coding|reading)\b", 'focus', 'prefer'),
    (r"\b(?:party|parties|upbeat|energi\w*|workout|running|gym|clean(?:ing)? the house|dancing|pump(?:ed)? up)\b",
     'upbeat', 'need'),
    (r"\b(?:screens?|phones?|devices?|digital detox|offline|unplug\w*)\b", 'offline', 'prefer'),
    (r"\b(?:no equipment|without equipment|no gear|bodyweight|hotel room|small (?:room|space|flat|apartment))\b",
     'noequip', 'need'),
    (r"\b(?:while (?:waiting|standing|the kettle|water)|standing|at (?:a|the|my) (?:desk|counter|stove)|in line|queue)\b",
     'standing', 'prefer'),
    (r"\b(?:creative|craft\w*|make something|art|artistic)\b", 'creative', 'prefer'),
    (r"\b(?:(?:in|during) (?:a |an |one )?(?:single )?(?:afternoon|evening|morning|day|weekend)|(?:single|one) "
     r"(?:afternoon|evening|day|weekend)|finish\w*)\b", 'project', 'need'),
    (r"\b(?:outdoors?|outside|fresh air|nature)\b", 'outdoor', 'prefer'),
    (r"\b(?:sweet|dessert)\b", 'sweet', 'prefer'),
    (r"\b(?:savou?ry|salty)\b", 'savoury', 'prefer'),
    (r"\b(?:online|video|zoom|teams|virtual|remote|call)\b", 'online', 'prefer'),
]
LIMITS = [(re.compile(p, re.I), tag, mode) for p, tag, mode in LIMITS]

# context tags: which variety of a kind is meant (questions to ask a landlord, a kit for the car, stretches for wrists).
# A kind with contexts needs one of them named, or there is no list.
CONTEXTS = {
    'rent': r"\b(?:landlord|letting agent|real estate agent|estate agent|agent|apartment|flat|rental|rent\w*|lease|"
            r"tenancy|viewing|tour|deposit|property manager)\b",
    'pet': r"\b(?:vet|groomer|rescue|shelter|adopt\w*|breeder|puppy|kitten|dog|cat|pet)\b",
    'family': r"\b(?:grandparents?|grandma|grandpa|granny|nan|older relatives?|relatives?|elders?|family (?:stories|"
              r"history|dinner|meal|gatherings?|table)|parents? about their)\b",
    'doctor': r"\b(?:doctor|gp|physician|specialist|consultant|surgeon|nurse|appointment)\b",
    'interview': r"\b(?:interview\w*|hiring manager|recruiter|employer|new job|job offer)\b",
    'trade': r"\b(?:builder|plumber|electrician|contractor|tradesperson|tradesman|roofer|decorator|quote)\b",
    'used': r"\b(?:used|second[- ]?hand|pre-?owned|refurbished|seller|marketplace|ebay|craigslist)\b",
    'work': r"\b(?:team|colleagues?|co-?workers?|work(?:place)?|office|meeting|stand-?up|staff|employees?)\b",
    'date': r"\b(?:first date|date|partner|girlfriend|boyfriend|husband|wife)\b",
    'kids_talk': r"\b(?:kids?|children|teens?|teenagers?)\b",
    'car': r"\b(?:car|glove ?box|boot|trunk|road ?side|breakdown|drive|driving)\b",
    'firstaid': r"\b(?:first[- ]aid|medicine cabinet|injur\w*|cuts?)\b",
    'travel': r"\b(?:travel\w*|trip|flight|carry[- ]on|hand luggage|holiday|vacation|suitcase)\b",
    'powercut': r"\b(?:power ?cut|power outage|blackout|emergenc\w*|storm|outage)\b",
    'hike': r"\b(?:hik\w*|day ?pack|trail|walk\w*)\b",
    'camp': r"\b(?:camp\w*|tent|campsite|wild camping)\b",
    'snow': r"\b(?:ski\w*|snowboard\w*|snow|winter (?:trip|holiday|break)|cold (?:trip|weather)|lapland|alps)\b",
    'business': r"\b(?:business trip|work trip|conference|trade show|client visit)\b",
    'city': r"\b(?:city break|sightseeing|weekend in [A-Z]\w+|museum)\b",
    'baby': r"\b(?:baby|changing bag|nappy bag|diaper bag|toddler)\b",
    'beach': r"\b(?:beach|seaside|pool|sunny holiday|summer holiday|resort)\b",
    'festival': r"\b(?:festival|gig|concert|camping weekend)\b",
    'bed': r"\b(?:before bed|bed ?time|at night|before sleep|to sleep|wind(?:ing)? down|evening)\b",
    'childcare': r"\b(?:babysitter|nanny|childminder|nursery|daycare|day care|au pair)\b",
    'venue': r"\b(?:venue|caterer|wedding planner|photographer|florist|dj)\b",
    'trainer': r"\b(?:personal trainer|coach|gym|instructor|physio)\b",
    'money': r"\b(?:financial (?:advis[eo]r|planner)|advis[eo]r|accountant|tax (?:preparer|advis[eo]r|return)|"
             r"bookkeeper|mortgage broker|broker|wealth manager|pension)\b",
    'school': r"\b(?:school|open day|college|university|teacher|headteacher)\b",
    'desk': r"\b(?:office|desk|computer|laptop|sitting all day|sit all day|work(?:ing)? from home|wfh|typing)\b",
    'boss': r"\b(?:new boss|manager|first week|new job|team lead)\b",
    'care': r"\b(?:care home|carer|home care|nursing home|assisted living)\b",
    'neck': r"\b(?:neck|shoulders?|upper back|traps)\b",
    'wrist': r"\b(?:wrists?|hands?|forearms?|fingers?|typing|gaming|mouse)\b",
    'back': r"\b(?:back|spine|lower back|posture)\b",
    'hips': r"\b(?:hips?|legs?|hamstrings?|glutes|knees?|calves|sitting all day)\b",
    'noequip': r"\b(?:no equipment|without equipment|bodyweight|hotel room|workout|at home)\b",
    'whole': r"\b(?:morning|wake up|mobility|whole body|full[- ]body|stiff joints?|routine)\b",
}
CONTEXTS = {k: re.compile(v, re.I) for k, v in CONTEXTS.items()}

# ------------------------------------------------------------------ the kinds of item
# name: (nouns that name the kind in the items part, contexts it needs (None = any), [(item, note, {tags})])
KINDS = {
    'snacks': (r"snacks?|nibbles|munchies|treats", None, [
        ('Trail mix', 'nuts, seeds and a little dried fruit; a small handful goes a long way',
         {'keeps', 'filling', 'protein', 'unsafe_small', 'cheap'}),
        ('Oatcakes or crackers with nut butter', 'pack the nut butter in a small pot or buy single sachets',
         {'keeps', 'filling', 'protein'}),
        ('Bananas, apples or satsumas', 'fruit with its own wrapper travels well and needs no fridge for a day',
         {'keeps', 'kid', 'cheap', 'quick', 'sweet'}),
        ('Roasted chickpeas or edamame', 'crunchy, salty and higher in protein than crisps',
         {'keeps', 'protein', 'savoury', 'filling', 'unsafe_small'}),
        ('Flapjacks or oat bars', 'home-made or shop-bought; slow energy for a long afternoon',
         {'keeps', 'filling', 'kid', 'sweet'}),
        ('Rice cakes', 'light and easy to hold; good plain for small children',
         {'keeps', 'kid', 'quick', 'cheap', 'savoury'}),
        ('Cheese cubes or a mini cheese', 'fine for a few hours in a lunch bag; keep them out of hot cars',
         {'protein', 'kid', 'savoury', 'filling'}),
        ('Jerky or a protein bar', 'compact and high in protein; check the salt and sugar on the label',
         {'keeps', 'protein', 'filling', 'unsafe_small', 'meat'}),
        ('Dried fruit (apricots, raisins, mango)', 'sweet and dense; a small box is plenty',
         {'keeps', 'sweet', 'kid', 'quick'}),
        ('Breadsticks', 'cheap, crunchy and easy for small hands', {'keeps', 'cheap', 'savoury', 'kid'}),
        ('Plain popcorn', 'light and cheap; not for under-fives', {'keeps', 'cheap', 'savoury', 'unsafe_small'}),
        ('Peanut butter sandwich squares', 'cut small; the classic for a long day out',
         {'keeps', 'filling', 'protein', 'kid', 'cheap'}),
        ('Pouches of fruit purée or yoghurt melts', 'mess-free for toddlers in the car', {'keeps', 'kid'}),
        ('Halved grapes or blueberries in a pot', 'cut grapes lengthways for little ones', {'kid', 'sweet'}),
        ('Hard-boiled eggs', 'peel at home and keep cool; very filling', {'protein', 'filling', 'savoury'}),
    ]),
    'breakfasts': (r"breakfasts?|brunch(?:es)?", None, [
        ('Overnight oats', 'oats soaked in milk or yoghurt in a jar the night before; add fruit and grab it',
         {'nocook', 'quick', 'keeps', 'filling', 'cheap', 'sweet'}),
        ('Greek yoghurt with granola and berries', 'layer it in a jar or tub to take with you',
         {'nocook', 'quick', 'protein', 'sweet'}),
        ('A banana and a handful of nuts', 'zero preparation and fine in a bag all morning',
         {'nocook', 'quick', 'keeps', 'cheap', 'filling', 'unsafe_small'}),
        ('Wholegrain toast with peanut butter and banana', 'two minutes, and it keeps you full till lunch',
         {'quick', 'filling', 'protein', 'cheap', 'sweet'}),
        ('A wrap with hummus, cheese or ham and a few leaves', 'roll it up and eat on the way',
         {'nocook', 'quick', 'savoury', 'protein', 'meat'}),
        ('Cottage cheese or cream cheese on crackers or rice cakes', 'with sliced tomato or cucumber',
         {'nocook', 'quick', 'savoury', 'protein'}),
        ('A smoothie', 'banana, frozen berries, oats and milk or yoghurt blended for a minute',
         {'nocook', 'quick', 'sweet', 'filling'}),
        ('Hard-boiled eggs made ahead', 'boil a batch on Sunday; they keep in the fridge for the week',
         {'quick', 'protein', 'savoury', 'keeps'}),
        ('Bircher muesli or a breakfast bar', 'shop-bought or made ahead; check the sugar on the label',
         {'nocook', 'quick', 'keeps', 'sweet'}),
        ('Scrambled eggs on toast', 'five minutes in a pan; add spinach or cheese',
         {'protein', 'savoury', 'filling'}),
    ]),
    'meals': (r"meals?|dinners?|lunch(?:es)?|suppers?|dishes|recipes|bowls|traybakes?", None, [
        ('Pasta with garlic, olive oil, greens and lemon', 'cook the greens in the pasta water for the last two minutes',
         {'onepot', 'quick', 'cheap'}),
        ('One-pot tomato pasta', 'pasta, a tin of tomatoes, stock and garlic simmered together until the pasta is done',
         {'onepot', 'cheap', 'kid'}),
        ('Pasta bake', 'pasta, tomato sauce and any vegetables with cheese on top, 20 minutes in the oven',
         {'cheap', 'kid', 'filling'}),
        ('Rice bowl with a fried egg, greens and soy', 'use leftover rice; done in ten minutes', {'onepot', 'quick', 'cheap', 'grain'}),
        ('Chickpea and spinach curry', 'onion, curry paste, a tin of chickpeas and tomatoes, spinach stirred in',
         {'onepot', 'cheap', 'protein'}),
        ('Grain bowl', 'cooked quinoa, couscous or bulgur with beans, raw vegetables and a dressing', {'onepot', 'protein'}),
        ('Sausage and vegetable traybake', 'sausages, peppers, onions and potatoes on one tray at 200°C for 35-40 minutes',
         {'traybake', 'kid', 'filling', 'meat'}),
        ('Salmon with broccoli and new potatoes', 'parboil the potatoes, then all on one tray for 15-18 minutes',
         {'traybake', 'protein', 'meat'}),
        ('Chicken thighs with chickpeas and peppers', 'everything tossed in oil and paprika, one tray, about 35 minutes',
         {'traybake', 'protein', 'filling', 'meat'}),
        ('Halloumi and roasted vegetable traybake', 'courgette, red onion, tomatoes; halloumi for the last 10 minutes',
         {'traybake', 'protein'}),
        ('Sweet potato, chickpea and feta traybake', 'cubed sweet potato and chickpeas with cumin, feta crumbled on for the last 10 minutes', {'traybake', 'protein', 'filling'}),
        ('Gnocchi and cherry tomato traybake', 'shop gnocchi, tomatoes, peppers and olive oil, 25 minutes; add mozzarella at the end', {'traybake', 'kid', 'quick'}),
        ('Fajitas', 'peppers, onions and chicken or beans with spices, on one tray or in one pan', {'traybake', 'onepot', 'kid'}),
        ('Wraps with hummus, salad and falafel', 'shop-bought falafel are fine cold', {'nocook', 'quick', 'protein'}),
        ('Bean and sweetcorn salad', 'tinned beans and sweetcorn, tomatoes, red onion, lime and olive oil',
         {'nocook', 'cheap', 'protein'}),
        ('Smoked salmon or tuna with bread and salad', 'a plate to assemble, nothing to cook', {'nocook', 'quick', 'protein', 'meat'}),
        ('Cold noodle salad', 'rice noodles only need soaking in hot water from the kettle; add veg and a peanut dressing',
         {'nocook', 'quick'}),
        ('Gazpacho', 'blend tomatoes, cucumber, pepper, garlic, olive oil and a splash of vinegar; serve cold',
         {'nocook', 'cheap'}),
        ('Mezze plate', 'hummus, olives, cheese, flatbread, cucumber and tomatoes', {'nocook', 'quick', 'kid'}),
    ]),
    'flavour': (r"marinades?|rubs?|sauces?|dressings?|toppings?|seasonings?|spice mix(?:es)?|condiments|dips?|glazes?",
                None, [
        ('Lemon, garlic and herb', 'lemon juice and zest, crushed garlic, olive oil and any herbs; good on chicken, fish, '
         'vegetables', {'marinade', 'dressing', 'veg', 'savoury'}),
        ('Soy, honey and ginger', 'equal soy and honey, grated ginger and garlic; brushes on as a glaze too',
         {'marinade', 'sauce', 'veg', 'savoury', 'sweet'}),
        ('Yoghurt and spice', 'plain yoghurt with garam masala or cumin, garlic and lemon; it tenderises meat',
         {'marinade', 'sauce', 'savoury'}),
        ('Smoky paprika rub', 'smoked paprika, garlic powder, brown sugar, salt and pepper; rub on and roast',
         {'rub', 'veg', 'savoury'}),
        ('Cumin and coriander rub', 'ground cumin, coriander, chilli flakes and salt; great on roast carrots and lamb',
         {'rub', 'veg', 'savoury'}),
        ('Italian herb rub', 'dried oregano, thyme, garlic and lemon zest with olive oil', {'rub', 'veg', 'savoury'}),
        ('Chimichurri', 'parsley, garlic, oregano, red wine vinegar, chilli and olive oil, chopped fine',
         {'sauce', 'marinade', 'veg', 'savoury'}),
        ('Tahini lemon sauce', 'tahini, lemon, garlic and water whisked smooth; lifts plain vegetables',
         {'sauce', 'dressing', 'veg', 'savoury'}),
        ('Garlic butter or brown butter', 'melted with garlic or cooked until nutty; a spoonful on hot vegetables',
         {'sauce', 'veg', 'savoury'}),
        ('Toasted seeds and chilli crisp', 'a crunchy spoonful over vegetables, rice or soup',
         {'topping', 'veg', 'soup', 'savoury'}),
        ('Parmesan and black pepper', 'grated over vegetables, soup or eggs', {'topping', 'veg', 'soup', 'savoury'}),
        ('Pesto swirl', 'a spoonful stirred into soup or tossed with steamed vegetables', {'topping', 'soup', 'veg', 'sauce'}),
        ('Fresh herbs and a squeeze of lemon', 'the quickest way to make tinned soup or plain veg taste fresh',
         {'topping', 'soup', 'veg'}),
        ('Crispy onions or croutons', 'texture makes soup feel home-made', {'topping', 'soup', 'savoury'}),
        ('Nut butter and banana', 'on porridge or yoghurt; adds protein and staying power',
         {'topping', 'breakfast', 'protein', 'sweet'}),
        ('Berries and a drizzle of honey', 'frozen berries thaw into a quick sauce', {'topping', 'breakfast', 'sweet'}),
        ('Toasted oats, seeds or granola', 'crunch on soft yoghurt or porridge', {'topping', 'breakfast'}),
        ('Grated apple with cinnamon', 'stir into porridge as it cooks', {'topping', 'breakfast', 'sweet', 'cheap'}),
        ('Stewed fruit', 'apples, pears or plums simmered with a little water; keeps for days', {'topping', 'breakfast', 'sweet'}),
        ('Cocoa and a spoon of peanut butter', 'chocolatey porridge without much sugar', {'topping', 'breakfast', 'protein'}),
    ]),
    'gifts': (r"gifts?|presents?|thank[- ]you(?:s| gifts?)?|housewarming(?: gifts?)?|stocking fillers", None, [
        ('A good olive oil or a jar of local honey', 'useful and a little special', {'cheap', 'host', 'thanks'}),
        ('A potted herb or easy houseplant', 'a pothos or a basil plant lasts longer than flowers', {'cheap', 'host', 'thanks'}),
        ('Home-baked biscuits or a cake', 'with a short note; the effort is the gift', {'cheap', 'thanks', 'host'}),
        ('A nice tea towel or set of kitchen cloths', 'everyone uses them; pick a cheerful print', {'cheap', 'host'}),
        ('A coffee or a meal voucher for a local place', 'a treat they can choose when to use', {'cheap', 'thanks'}),
        ('A doormat or a key bowl', 'for a new home: small and practical', {'host'}),
        ('A good chopping board or a pepper mill', 'a kitchen upgrade they would not buy themselves', {'host'}),
        ('A local guide or a map print of their new area', 'helps them settle in', {'host', 'cheap'}),
        ('A hand-written card with a small treat', 'chocolates or their favourite snack; say what you are thanking them for',
         {'cheap', 'thanks'}),
        ('An offer of help in return', 'water their plants or feed their pet next time they are away', {'cheap', 'thanks'}),
        ('Nice candles or a bottle of wine', 'the classic host gift', {'host', 'thanks'}),
        ('An experience', 'tickets for a show, a class or a day out', set()),
    ]),
    'music': (r"songs?|music|genres?|albums?|(?:album |music )?styles?|playlists?|artists?|soundtracks?|soundscapes?",
              None, [
        ('Ambient', 'slow, wordless washes of sound; made for drifting off', {'calm', 'focus', 'instrumental'}),
        ('Lo-fi hip hop', 'soft beats with no lyrics; good for cooking or working', {'calm', 'focus', 'instrumental'}),
        ('Classical piano', 'solo piano pieces, especially slow movements', {'calm', 'focus', 'instrumental'}),
        ('Acoustic folk', 'gentle guitar and voice', {'calm'}),
        ('Jazz ballads or bossa nova', 'warm, unhurried and easy to talk over', {'calm', 'instrumental'}),
        ('Nature sounds or rain recordings', 'steady background with no melody to follow', {'calm', 'focus', 'instrumental'}),
        ('Film and game soundtracks', 'instrumental and designed not to distract', {'focus', 'calm', 'instrumental'}),
        ('Post-rock', 'long instrumental build-ups; good for steady work', {'focus', 'instrumental'}),
        ('Soul and Motown', 'warm and feel-good, for cooking or a dinner party', {'upbeat'}),
        ('Disco and funk', 'for a party or cleaning the house', {'upbeat'}),
        ('Pop anthems', 'songs everyone knows for a party or a workout', {'upbeat'}),
        ('Drum and bass or house', 'fast and steady for running or the gym', {'upbeat'}),
    ]),
    'questions': (r"questions?|things to ask", 'any', [
        ('How much is the deposit, and where is it protected?', 'and what deductions are normal when you leave', {'rent'}),
        ('What is included in the rent?', 'bills, internet, parking, furniture; and how often it has gone up', {'rent'}),
        ('How long is the lease, and what is the notice to leave early?', '', {'rent'}),
        ('Who handles repairs, and how fast?', 'ask for an example of the last repair and how long it took', {'rent'}),
        ('Are there any problems with damp, pests or noise?', 'check under sinks and window frames yourself too', {'rent'}),
        ('Can I see the inventory or move-in condition report?', 'take dated photos of every room on day one', {'rent'}),
        ('Why are the current tenants leaving?', '', {'rent'}),
        ('How are you paid: a flat fee, by the hour, or commission on what you sell me?',
         'commission can pull advice towards certain products', {'money'}),
        ('What qualifications do you hold, and are you registered with the regulator?',
         'check the register yourself before you sign anything', {'money'}),
        ('Who are your typical clients, and have you handled a situation like mine?', '', {'money'}),
        ('What exactly will you do for me, and what will it cost in total?', 'ask for it in writing', {'money'}),
        ('How and how often will we be in touch, and who do I deal with day to day?', '', {'money'}),
        ('What do you need from me, and by when?', 'records, statements, last year’s return', {'money'}),
        ('What happens if you make a mistake?', 'professional insurance, and how complaints are handled', {'money'}),
        ('What is the pet’s history and temperament?', 'with children, other animals, being left alone', {'pet'}),
        ('Has the pet any health problems, and what treatment has it had?', 'vaccinations, neutering, microchip', {'pet'}),
        ('What does it eat, and how much exercise or grooming does it need?', '', {'pet'}),
        ('What will the first-year costs be?', 'food, insurance, check-ups, grooming', {'pet'}),
        ('What happens if it does not work out?', 'good rescues take animals back', {'pet'}),
        ('What was your home like when you were a child?', '', {'family'}),
        ('How did you meet your partner?', '', {'family'}),
        ('What was your first job, and what did it pay?', '', {'family'}),
        ('What is a family story you want us to remember?', '', {'family'}),
        ('What were your grandparents like?', 'it reaches back a generation further', {'family'}),
        ('What made you laugh most when you were young?', '', {'family'}),
        ('What are the options, and what happens if I wait?', '', {'doctor'}),
        ('What are the side effects, and what should make me call back?', '', {'doctor'}),
        ('What do you think is causing this, and what else could it be?', '', {'doctor'}),
        ('Is there anything I can do myself to help it get better?', '', {'doctor'}),
        ('Do I need a test or a follow-up appointment, and how will I get the results?', '', {'doctor'}),
        ('How do I book appointments, get repeat prescriptions and reach you out of hours?', 'useful with a new GP', {'doctor'}),
        ('Can you check my records came across from my old practice?', 'when changing GP', {'doctor'}),
        ('What does a normal day look like in this role?', '', {'interview'}),
        ('How will success be measured in the first six months?', '', {'interview'}),
        ('What do people who do well here have in common?', '', {'interview'}),
        ('Can you give a written, itemised quote?', 'and how long it is valid for', {'trade'}),
        ('What experience do you have with children this age, and can I contact a family you have worked for?', '', {'childcare'}),
        ('Do you have first-aid training, and what would you do in an emergency?', '', {'childcare'}),
        ('How do you handle bedtime, screens and tantrums?', 'check it matches how you do things', {'childcare'}),
        ('What do you charge, and what happens if you are ill or I am late back?', '', {'childcare'}),
        ('What exactly is included in the price, and what costs extra?', 'staff, cleaning, corkage, overtime', {'venue'}),
        ('What is the plan if it rains or something goes wrong on the day?', '', {'venue'}),
        ('Can I see a full event you have done, start to finish?', 'and speak to a past client', {'venue'}),
        ('What are the payment dates and the cancellation terms?', '', {'venue'}),
        ('What qualifications and insurance do you have?', '', {'trainer'}),
        ('How will you adapt the plan to my injuries, level and goals?', '', {'trainer'}),
        ('How will we measure progress, and how often will we review it?', '', {'trainer'}),
        ('What are class sizes, and how do you support children who struggle or are ahead?', '', {'school'}),
        ('How do you handle bullying, and how do you keep parents informed?', '', {'school'}),
        ('What do pupils do after they leave, and what clubs are there?', '', {'school'}),
        ('What does success look like in my first three months?', '', {'boss'}),
        ('How do you like to get updates, and how often should we meet?', '', {'boss'}),
        ('What are the team’s biggest priorities and problems right now?', '', {'boss'}),
        ('Who else should I get to know early on?', '', {'boss'}),
        ('How many staff are on at night, and how often do staff change?', '', {'care'}),
        ('How do you handle medication, falls and visits from the GP?', '', {'care'}),
        ('What does a normal day look like, and can residents keep their routines?', '', {'care'}),
        ('What are the fees, what do they include, and how often do they go up?', '', {'care'}),
        ('Are you insured, and is the work guaranteed?', '', {'trade'}),
        ('When can you start, and how long will it take?', '', {'trade'}),
        ('Why are you selling it, and how old is it?', '', {'used'}),
        ('Can I see it working, and do you have the receipt or box?', '', {'used'}),
        ('Has it been repaired or dropped?', 'check for scratches, dents and swollen batteries', {'used'}),
    ]),
    'topics': (r"topics?|icebreakers?|conversation (?:starters?|topics?)|trivia(?: themes?| topics?)?|themes?|"
               r"talking points|games?(?= for (?:a|an|the|our) (?:team|meeting|call))", None, [
        ('Holidays and trips', 'best or funniest trip, and where next', {'family', 'date'}),
        ('Childhood memories', 'favourite toys, school dinners, first pets', {'family', 'date'}),
        ('Plans and wishes', 'one thing each person wants to try this year', {'family', 'date', 'kids_talk'}),
        ('Would you rather', 'light, silly choices that start conversations', {'family', 'kids_talk', 'work', 'date'}),
        ('Favourite films, books or shows lately', '', {'family', 'date', 'work'}),
        ('Two truths and a lie', 'each person shares three facts; the others guess the lie', {'work', 'online', 'family'}),
        ('Best thing you ate this week', 'quick, low-stakes and everyone has an answer', {'work', 'online', 'family'}),
        ('Desert-island picks', 'one book, one album, one food', {'work', 'online', 'family', 'date'}),
        ('Show and tell', 'everyone shows one object within reach on camera', {'work', 'online'}),
        ('Guess the baby photo', 'collect photos beforehand', {'work', 'online'}),
        ('Movie or TV trivia', 'a round on films everyone has seen', {'work', 'online', 'family'}),
        ('Food and cooking trivia', 'cuisines, ingredients, country of origin', {'work', 'online', 'family'}),
        ('Geography and flags', 'guess the country from its outline or flag', {'work', 'online', 'kids_talk'}),
        ('Music intros', 'name the song from the first few seconds', {'work', 'online', 'family'}),
    ]),
    'stretches': (r"stretch(?:es)?|releases?|exercises?|moves|mobility(?: routine| drills?)?|routine|workout|yoga poses?",
                  'any', [
        ('Chin tucks', 'draw your chin straight back to make a double chin, hold 5 seconds, repeat 10 times', {'neck', 'standing'}),
        ('Neck side stretch', 'tilt your ear towards your shoulder and hold 20-30 seconds each side', {'neck', 'standing', 'bed'}),
        ('Shoulder rolls', 'ten slow rolls backwards, then ten forwards', {'neck', 'standing', 'whole'}),
        ('Shoulder blade squeeze', 'squeeze your shoulder blades together for 5 seconds, 10 times', {'neck', 'back', 'standing'}),
        ('Doorway chest stretch', 'forearms on a door frame, step through gently, hold 30 seconds', {'neck', 'back', 'standing'}),
        ('Wrist flexor stretch', 'arm out, palm up, gently pull the fingers back with the other hand, 20-30 seconds',
         {'wrist', 'standing'}),
        ('Wrist extensor stretch', 'arm out, palm down, gently bend the hand down, 20-30 seconds', {'wrist', 'standing'}),
        ('Prayer stretch', 'palms together in front of the chest, lower the hands until you feel the stretch', {'wrist', 'standing'}),
        ('Finger spreads and fists', 'open the fingers wide, then make a soft fist, 10 times', {'wrist', 'standing'}),
        ('Seated twist', 'sit tall, turn your chest towards the chair back and hold 20 seconds each side',
         {'back', 'standing'}),
        ('Seated forward fold', 'feet flat, let your chest fold over your thighs and breathe for 30 seconds',
         {'back', 'hips', 'standing'}),
        ('Cat-cow', 'on hands and knees, round then arch the back slowly, 10 times', {'back', 'whole', 'noequip'}),
        ('Child’s pose', 'kneel, sit back on your heels and reach forward, 30 seconds', {'back', 'hips', 'whole', 'noequip', 'bed'}),
        ('Hip flexor lunge stretch', 'half-kneel and shift your hips forward, 30 seconds each side', {'hips', 'whole', 'noequip'}),
        ('Standing hamstring stretch', 'heel on a low step, lean forward with a straight back', {'hips', 'standing'}),
        ('Legs up the wall', 'lie on your back with your legs resting up a wall for 2-5 minutes; calming before sleep',
         {'bed', 'hips', 'back'}),
        ('Knee hugs', 'on your back, hug both knees to your chest and rock gently for a minute', {'bed', 'back', 'hips'}),
        ('Supine twist', 'on your back, drop both knees to one side, arms out, 30 seconds each side', {'bed', 'back', 'hips'}),
        ('Leg swings and ankle circles', 'ten each way per side to wake the joints', {'hips', 'whole', 'standing', 'noequip'}),
        ('Thoracic rotations', 'on your side, knees bent, open the top arm across to the floor behind, 8 per side',
         {'back', 'whole', 'noequip'}),
        ('Squats', '3 sets of 12-15; sit back as if into a chair', {'noequip', 'whole'}),
        ('Push-ups (or on the knees)', '3 sets of 8-12', {'noequip'}),
        ('Reverse lunges', '3 sets of 10 per leg', {'noequip'}),
        ('Plank', '3 holds of 30-45 seconds', {'noequip'}),
        ('Glute bridges', '3 sets of 15, squeeze at the top', {'noequip', 'hips'}),
        ('Jumping jacks or marching on the spot', '1 minute between rounds to keep the heart rate up', {'noequip'}),
    ]),
    'hobbies': (r"hobbies|hobby|pastimes?|projects?|activities|things to do", None, [
        ('Sketching or watercolour', 'a pad and a cheap paint set; follow a beginner video', {'cheap', 'calm', 'offline', 'creative'}),
        ('Walking with a purpose', 'a photo walk, birdwatching or a new route each week', {'cheap', 'calm', 'offline', 'outdoor'}),
        ('Baking bread', 'flour, yeast, salt and water; kneading is calming', {'cheap', 'calm', 'offline', 'creative'}),
        ('Gardening or houseplants', 'even a windowsill of herbs', {'cheap', 'calm', 'offline', 'outdoor'}),
        ('Knitting or crochet', 'one ball of yarn and a hook or needles; repetitive and soothing', {'cheap', 'calm', 'offline', 'creative'}),
        ('Jigsaws', 'a 500-piece puzzle on a spare table', {'cheap', 'calm', 'offline'}),
        ('Journalling', 'ten minutes with a notebook at the end of the day', {'cheap', 'calm', 'offline'}),
        ('Running or cycling', 'free once you have shoes or a bike; a beginner plan helps', {'cheap', 'outdoor', 'offline'}),
        ('Yoga or stretching', 'a mat and a free beginner class', {'cheap', 'calm', 'offline'}),
        ('Paint a piece of furniture', 'sand, prime and paint a chair or small shelf in an afternoon', {'creative', 'project'}),
        ('Make a photo collage or zine', 'print a few photos, cut, glue and add words', {'creative', 'project', 'cheap'}),
        ('Pot up cuttings', 'take cuttings from a houseplant and pot them for friends', {'creative', 'project', 'cheap', 'calm'}),
        ('Build a bird feeder', 'from an old bottle or a simple wooden kit', {'creative', 'project', 'cheap', 'outdoor'}),
        ('Frame and hang a gallery wall', 'lay the frames on the floor first, then hang', {'creative', 'project'}),
        ('Make candles or soap', 'a beginner kit is enough for an afternoon', {'creative', 'project'}),
    ]),
    'kit': (r"items?|things to (?:keep|pack|carry|bring)|essentials|kit|supplies|must-haves", 'any', [
        ('Phone charger cable and a power bank', '', {'car', 'travel', 'powercut', 'hike'}),
        ('Water and a couple of cereal bars', '', {'car', 'travel', 'hike', 'powercut'}),
        ('Torch with spare batteries', 'or a head torch', {'car', 'powercut', 'hike'}),
        ('Small first-aid kit', 'plasters, antiseptic wipes, painkillers, any personal medicines', {'car', 'travel', 'hike', 'firstaid'}),
        ('Warm layer, blanket or foil blanket', '', {'car', 'hike', 'powercut'}),
        ('High-visibility vest and warning triangle', 'where the law asks for them', {'car'}),
        ('Pen, paper and copies of insurance and breakdown numbers', '', {'car'}),
        ('Tissues, wet wipes and a small bin bag', '', {'car', 'travel', 'baby'}),
        ('Ice scraper and de-icer (in winter)', '', {'car'}),
        ('Plasters in several sizes', '', {'firstaid'}),
        ('Sterile dressings, gauze and tape', '', {'firstaid'}),
        ('Antiseptic wipes and tweezers', '', {'firstaid'}),
        ('Painkillers and antihistamines', 'check the dates every year', {'firstaid'}),
        ('Thermometer and an instant ice pack', '', {'firstaid'}),
        ('Passport, tickets and a copy of each on your phone', '', {'travel'}),
        ('Earplugs, eye mask and a refillable bottle', '', {'travel'}),
        ('Candles, matches and a battery radio', '', {'powercut'}),
        ('Bottled water and food that needs no cooking', '', {'powercut'}),
        ('Map, waterproof and sun cream', '', {'hike'}),
        ('Nappies, wipes and a change of clothes', '', {'baby'}),
        ('Sun cream, sunglasses and a hat', '', {'beach', 'festival', 'travel'}),
        ('Swimwear and a quick-dry towel', '', {'beach'}),
        ('After-sun and a refillable water bottle', '', {'beach', 'festival'}),
        ('Flip-flops and a beach bag or dry bag for valuables', '', {'beach'}),
        ('Wellies or waterproof boots and a rain poncho', '', {'festival'}),
        ('Earplugs, an eye mask and a head torch', '', {'festival'}),
        ('Toilet roll, hand sanitiser and wet wipes', '', {'festival', 'hike'}),
        ('Portable charger and some cash', '', {'festival'}),
        ('Snacks and a favourite small toy', '', {'baby'}),
        ('Tent you have pitched once at home, with pegs and a mallet', '', {'camp'}),
        ('Sleeping bag rated for night temperatures and a sleeping mat', 'the mat matters as much as the bag', {'camp'}),
        ('Head torch with spare batteries', '', {'camp', 'festival'}),
        ('Stove, gas, lighter, a pan and a mug', 'plus food that cooks in one pot', {'camp'}),
        ('Warm layers, a hat and waterproofs', 'nights are colder than you expect', {'camp', 'hike'}),
        ('Bin bags and a small washing-up kit', 'leave the pitch as you found it', {'camp'}),
        ('Thermal base layers and warm socks', 'wool or synthetic, not cotton', {'snow'}),
        ('Waterproof jacket, salopettes and gloves', 'plus a thin pair of liner gloves', {'snow'}),
        ('Goggles, high-factor sun cream and lip balm', 'snow reflects a lot of sun', {'snow'}),
        ('Helmet', "hire one if you don't own one", {'snow'}),
        ('Warm hat, neck warmer and hand warmers', '', {'snow'}),
        ('Laptop, chargers and a plug adapter', '', {'business'}),
        ("Smart outfit that doesn't crease, plus one spare shirt or top", '', {'business'}),
        ('Printed or offline copies of the agenda, address and booking references', '', {'business', 'city'}),
        ('Business cards or a contact QR code, and a notebook', '', {'business'}),
        ('Comfortable shoes you can walk in all day', '', {'city', 'business', 'travel'}),
        ('Small day bag that closes, and a card plus a little cash', '', {'city'}),
        ('Offline map and any museum or transport tickets saved on your phone', '', {'city'}),
    ]),
    'games': (r"games?", None, [
        ('I spy', 'no props; colours for small children', {'kid', 'car', 'offline'}),
        ('Twenty questions', 'think of something, the others ask yes/no questions', {'kid', 'car', 'offline', 'online'}),
        ('Number plate game', 'make a sentence or spot every letter of the alphabet', {'car', 'offline'}),
        ('Noughts and crosses or dots and boxes', 'just paper and a pen', {'kid', 'paper', 'offline'}),
        ('Hangman', 'paper and a pen', {'kid', 'paper', 'offline'}),
        ('Consequences', 'fold paper and take turns drawing head, body and legs', {'kid', 'paper', 'offline', 'creative'}),
        ('Charades', 'act out films, books or animals', {'kid', 'offline', 'party'}),
        ('Pictionary', 'paper, pens and a list of words', {'kid', 'paper', 'offline', 'party'}),
        ('Card games: snap, rummy, crazy eights', 'one deck covers all ages', {'kid', 'offline', 'cheap'}),
        ('Online quiz with a shared screen', 'one host, rounds of five questions', {'online', 'work'}),
    ]),
    'plants': (r"plants?|houseplants?|herbs?|flowers?", None, [
        ('Pothos', 'trailing and hard to kill; copes with low light', {'lowlight', 'easy'}),
        ('Snake plant', 'upright leaves; water once a month', {'lowlight', 'easy'}),
        ('ZZ plant', 'glossy leaves; happy to be forgotten', {'lowlight', 'easy'}),
        ('Peace lily', 'droops when thirsty, so it tells you when to water', {'lowlight', 'easy'}),
        ('Parlour palm', 'slow-growing, fine in shade and safe for pets', {'lowlight', 'petsafe', 'easy'}),
        ('Boston fern', 'likes a humid bathroom and is safe for pets; keep the soil moist', {'lowlight', 'petsafe'}),
        ('Spider plant', 'easy, fast and safe around cats and dogs', {'easy', 'petsafe', 'lowlight'}),
        ('Calathea or prayer plant', 'patterned leaves; safe for pets, likes humidity', {'petsafe', 'lowlight'}),
        ('Basil, parsley and chives', 'a sunny windowsill and regular picking', {'herb', 'easy'}),
        ('Mint', 'grow it in its own pot; it spreads', {'herb', 'easy'}),
        ('Rosemary and thyme', 'sun and little water', {'herb', 'outdoor'}),
    ]),
}

KIND_RX = {k: re.compile(rf"\b(?:{v[0]})\b", re.I) for k, v in KINDS.items()}
PLANT_LIMITS = [(re.compile(r"\b(?:low[- ]light|dark|shad\w*|north[- ]facing|no (?:sun|window))\b", re.I), 'lowlight', 'need'),
                (re.compile(r"\b(?:cats?|dogs?|pets?)\b", re.I), 'petsafe', 'need'),
                (re.compile(r"\b(?:herbs?|cook\w*|kitchen)\b", re.I), 'herb', 'need'),
                (re.compile(r"\b(?:beginners?|easy|hard to kill|low[- ]maintenance|forget\w*)\b", re.I), 'easy', 'prefer')]
FLAVOUR_LIMITS = [(re.compile(r"\bmarinades?\b", re.I), 'marinade', 'any'), (re.compile(r"\brubs?\b", re.I), 'rub', 'any'),
                  (re.compile(r"\b(?:sauces?|dips?|glazes?)\b", re.I), 'sauce', 'any'),
                  (re.compile(r"\bdressings?\b", re.I), 'dressing', 'any'),
                  (re.compile(r"\b(?:toppings?|condiments)\b", re.I), 'topping', 'any'),
                  (re.compile(r"\b(?:yogh?urt|oat\w*|porridge|cereal|breakfast|granola|pancakes?)\b", re.I), 'breakfast', 'need'),
                  (re.compile(r"\bsoups?\b", re.I), 'soup', 'need'),
                  (re.compile(r"\b(?:vegetables?|veg|veggies|greens)\b", re.I), 'veg', 'prefer')]
GIFT_LIMITS = [(re.compile(r"\b(?:housewarming|new home|host(?:ess)?|dinner party)\b", re.I), 'host', 'need'),
               (re.compile(r"\b(?:thank(?:s|[- ]you)|neighbou?r|watered|watched|favou?r|helped)\b", re.I), 'thanks', 'need')]
GAME_LIMITS = [(re.compile(r"\b(?:car|road ?trip|drive|journey)\b", re.I), 'car', 'need'),
               (re.compile(r"\b(?:paper|pen|pencil)\b", re.I), 'paper', 'need'),
               (re.compile(r"\bparty\b", re.I), 'party', 'prefer')]
EXTRA = dict(plants=PLANT_LIMITS, flavour=FLAVOUR_LIMITS, gifts=GIFT_LIMITS, games=GAME_LIMITS)
# limits that make sense only for some kinds ("calm" music, not "calm" snacks; "quick" meals, not "quick" stretches)
ONLY = {'calm': ('music', 'hobbies'), 'upbeat': ('music',), 'focus': ('music',), 'noequip': ('stretches',),
        'nocook': ('meals', 'breakfasts'), 'onepot': ('meals',), 'traybake': ('meals',), 'keeps': ('snacks',),
        'standing': ('stretches',), 'online': ('topics', 'games'), 'creative': ('hobbies', 'games'),
        'outdoor': ('hobbies',), 'project': ('hobbies',), 'offline': ('hobbies', 'games')}

# ------------------------------------------------------------------ reading the request
ASK = re.compile(r"(?is)^\s*(?:please\s+|can you\s+|could you\s+)?(?:suggest|recommend|give me|list|name|"
                 r"what are (?:some|a few|good|the best)|any (?:good )?(?:ideas for|suggestions for))\s+"
                 r"(.{3,90}?)(?=\s+(?:that|which|to|for|while|when|without|i|we|you|in|on|at|from|after|before|during|"
                 r"besides|other than|apart from|instead of|under|so)\b|[.?!;:]|$)")
EXCLUDE = re.compile(r"(?i)\b(?:that (?:aren't|are not|isn't|is not)|other than|besides|apart from|not|except|"
                     r"no|without)\s+([a-z][a-z' ]{2,40}?)(?=[,.?!]|$|\s+(?:that|which|for|to|when|while)\b)")
COUNT = re.compile(r"(?i)\b(two|three|four|five|six|seven|eight|[2-8])\b")
NUMBER = dict(two=2, three=3, four=4, five=5, six=6, seven=7, eight=8)
WORD_NUMBER = {v: k for k, v in NUMBER.items()}
HOW_TO = re.compile(r"(?i)\b(?:ways?|tips?|tricks?|methods?|steps?|habits?|hacks?|strateg\w*|approach\w*|system)\b")


def _exclusions(text):
    out = set()
    for m in EXCLUDE.finditer(text):
        part = m.group(1).lower()
        if re.search(r"\b(?:equipment|cooler|fridge|cooking|stove|oven|screens?|time|effort|money|gear|alarms?|"
                     r"pressure|mess)\b", part):
            continue                                   # a limit ("without a fridge"), not things to leave out
        out |= {w.rstrip('s') for w in re.findall(r"[a-z]{3,}", part) if w not in ('and', 'the', 'any', 'or', 'too')}
    return out


# words in the items part that describe any list, not a variety of item
GENERIC = set('''a an the some few couple of or and more most best good great nice easy simple quick fast fun thoughtful
practical useful handy small little big healthy tasty lovely cool creative new different interesting low effort pressure
minute minutes hour hours really very super top favourite favorite smart clever reliable realistic cute meaningful
essential basic classic proper decent solid gentle light extra other several various one two three four five six seven
eight ten twenty thirty casual friday monday saturday sunday weekend everyday daily dry plain sure categories category
ideas idea options option kinds kind types type choices picks suggestions non'''.split())


def _specific(part, kind):
    """Words of the items part that name a variety ("jerky", "grain") rather than describe the list."""
    text = re.sub(r"\b(?:things|items|stuff|essentials) to (?:pack|bring|take|carry|keep|have)\b", ' ', part.lower())
    rxs = [KIND_RX[kind]] + [rx for rx, _, _ in LIMITS + EXTRA.get(kind, [])] + list(CONTEXTS.values())
    for rx in rxs:
        text = rx.sub(' ', text)
    words = {w for w in re.findall(r"[a-z]{3,}", text) if w not in GENERIC}
    try:
        from . import dictionary
    except Exception:
        return words
    # a variety is a thing ("jerky", "grain"); a description ("non-distracting", "upbeat") does not narrow the items
    def variety(w):
        s = dictionary.senses(w)[0]
        if not s:
            return True                                # an unknown word may well be a variety: keep the filter
        return s[0][0] != 'verb' and any(x[0] == 'noun' for x in s)
    return {w for w in words if variety(w)}


MEAT_FISH = {'sausage', 'chicken', 'salmon', 'tuna', 'jerky', 'ham', 'bacon', 'beef', 'lamb', 'prawn', 'fish', 'meat'}
ANIMAL = MEAT_FISH | {'cheese', 'egg', 'yoghurt', 'yogurt', 'feta', 'halloumi', 'mozzarella', 'parmesan', 'honey',
                      'milk', 'cream'}   # not 'butter': nut butters are vegan


def _diet(text):
    """Foods to leave out for a stated diet: vegans eat no animal foods, vegetarians no meat or fish."""
    if re.search(r"(?i)\b(?:vegan|plant[- ]based|dairy[- ]free)\b", text):
        return set(ANIMAL)
    if re.search(r"(?i)\b(?:vegetarian|veggie|meat[- ]free|no meat|without meat)\b", text):
        return set(MEAT_FISH)
    return set()


def _swap_person(text):
    swaps = {"i'm": "you're", "i've": "you've", "i'd": "you'd", "i": "you", "my": "your", "me": "you", "myself": "yourself",
             "we're": "you're", "we": "you", "our": "your", "us": "you"}
    return re.sub(r"(?i)\b(?:i'm|i've|i'd|i|my|me|myself|we're|we|our|us)\b", lambda m: swaps[m.group(0).lower()], text)


PACK_Q = re.compile(r"(?i)^\s*(?:(?:ok|okay|so|and|but)[,\s]+)*(?:what|which (?:things|items))\s+(?:should|do|shall|must|would|could)\s+(?:i|we)\s+"
                    r"(?:need to\s+|remember to\s+)?(pack|bring|take|carry)\b(?:\s+(?:with (?:me|us|them)|along))?\s+(?:for|on|to|when)\b")


def read(text):
    """(kind, number wanted, items part) for a request for items, or None."""
    m = ASK.match(text or '')
    if not m:
        # "What should I pack for a camping trip?" asks for the same list as "things to pack for a camping trip"
        q = PACK_Q.match(text or '')
        return ('kit', 6, 'things to ' + q.group(1).lower()) if q else None
    part = m.group(1)
    tail = re.match(r"(?i)\s+(to (?:pack|bring|take|carry|keep|have)\b)", text[m.end(1):])
    if re.search(r"(?i)\b(?:things|items|stuff|essentials)$", part) and tail:
        part = part + ' ' + tail.group(1)              # "things to pack": the kind is in the verb that follows
    if HOW_TO.search(part):
        return None                                    # "three ways to ..." asks how, not for a list of things
    kind = next((k for k, rx in KIND_RX.items() if rx.search(part)), None)
    if kind is None:
        return None
    n = COUNT.search(part)
    want = NUMBER.get(n.group(1).lower()) or int(n.group(1)) if n else (3 if re.search(r"\ba few\b", part, re.I) else 5)
    return kind, want, part


def limited(text):
    """True when the request sets limits a plain list of ideas can't keep to: a variety that must hold, a diet, or
    things to leave out ("housewarming gifts that aren't candles or wine")."""
    got = read(text)
    if got is None:
        return False
    kind = got[0]
    need = any(mode in ('need', 'avoid') and rx.search(text) and not (tag in ONLY and kind not in ONLY[tag])
               for rx, tag, mode in LIMITS + EXTRA.get(kind, []))
    return bool(need or _exclusions(text) or _diet(text))


def answer(text):
    """A list of the items asked for that keep to the request's limits, or None."""
    got = read(text)
    if got is None:
        return None
    kind, want, part = got
    _, contexts, items = KINDS[kind]
    named = {c for c, rx in CONTEXTS.items() if rx.search(text)}
    if 'travel' in named and named & {'camp', 'snow', 'business', 'beach', 'festival', 'hike', 'city'}:
        named.discard('travel')                        # "a camping trip": the camping, not trips in general, says what to take
    if 'desk' in named and kind == 'stretches' and not named & {'neck', 'wrist', 'back', 'hips'}:
        named |= {'neck', 'wrist', 'back'}            # desk work strains the neck, wrists and back, unless they said which
    if kind == 'kit' and PACK_Q.match(text or '') and not re.search(r"(?i)\b(?:take|bring|need)\s+to\s+\w+", text) and not named & {t for _, _, tags in items for t in tags}:
        named = {'travel'}                             # "pack for a safari in Kenya": a trip, though not one of the kinds listed
    if contexts == 'any':
        used = {t for _, _, tags in items for t in tags} & set(CONTEXTS)
        named &= used
        if not named:
            return None                                # "questions to ask" whom? "a kit" for what? no list to guess
        items = [it for it in items if it[2] & named]
    need, avoid, prefer = set(), set(), set()
    for rx, tag, mode in LIMITS + EXTRA.get(kind, []):
        if tag in ONLY and kind not in ONLY[tag]:
            continue
        if rx.search(text):
            {'need': need, 'avoid': avoid, 'prefer': prefer, 'any': prefer}[mode].add(tag)
    anyof = {tag for rx, tag, mode in EXTRA.get(kind, []) if mode == 'any' and rx.search(text)}
    out = [it for it in items if need <= it[2] and not (avoid & it[2]) and (not anyof or anyof & it[2])]
    specific = _specific(part, kind)
    if specific:
        # "vegan jerky snacks", "grain bowls": a variety the list must contain, not just the kind
        out = [it for it in out if any(w[:5] in ' '.join((it[0], it[1], *it[2])).lower() for w in specific)]
    gone = _exclusions(text) | _diet(text)
    if gone:
        out = [it for it in out if not any(re.search(rf"\b{re.escape(g)}", (it[0] + ' ' + it[1]).lower()) for g in gone)]
    if len(out) < min(want, 3):
        return None                                    # too few that keep to the request: say less, not wrong things
    # rank: what the request asks for counts; tags of other situations ("work" for a family dinner) count a little
    # against; authored order breaks ties
    others = set(CONTEXTS) - named
    out.sort(key=lambda it: -(len(it[2] & (prefer | named | anyof)) - 0.1 * len(it[2] & others)))
    if contexts == 'any' and len(named) > 1:
        # "wrists and shoulders": take from each named part in turn, not five for the first one
        groups = [[it for it in out if c in it[2]] for c in CONTEXTS if c in named]
        mixed = []
        for row in zip(*[g + [None] * len(out) for g in groups]):
            for it in row:
                if it is not None and it not in mixed:
                    mixed.append(it)
        out = mixed
    out = out[:want]
    if m := ASK.match(text):
        rest = text[m.end(1):]
        if part != m.group(1):
            rest = rest[len(part) - len(m.group(1)):]  # the words already in the items part ("to pack")
    else:
        q = PACK_Q.match(text)                         # "what should I pack for a camping trip" -> "for a camping trip"
        rest = text[q.end() - len(q.group(0).split()[-1]):] if q else ''
    rest = _swap_person(rest.strip().rstrip('?.!'))
    head = _swap_person(part.strip())
    if n := COUNT.search(head):
        head = head[:n.start()] + WORD_NUMBER.get(len(out), str(len(out))) + head[n.end():]
    lines = [f'{i}. **{name}**' + (f': {note}' if note else '') for i, (name, note, _) in enumerate(out, 1)]
    if kind == 'stretches':
        lines.append('\nMove slowly and stop any stretch that causes sharp pain, tingling or numbness.')
    # "a simple routine", "some music" take "is"; "a few dinners", "five snacks" take "are"
    verb = 'is' if (re.match(r"(?i)an?\s+(?!few\b|couple\b)", head)
                    or re.search(r"(?i)\b(?:music|advice|equipment|kit)$", head)) else 'are'
    return f"Here {verb} {head} {rest}:".replace('  ', ' ').replace(' :', ':') + '\n\n' + '\n'.join(lines)
