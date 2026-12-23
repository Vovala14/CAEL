"""Category answer patterns for practical how-to questions (non-neural).

Many everyday questions are one instance of a common problem category: a stain on a fabric, insects in the kitchen, a
squeak, a clog, food going stale, a difficult coworker, fogging glass. For each category CAEL holds a general, safe
procedure and fills it with the user's specifics (which stain, which surface, which trip). The pattern is used only when
CAEL's usual pipeline refused, pasted a forum story, or gave a template that misses the question's point; good existing
answers are kept.
"""
import re

ADVICE = re.compile(r"(?i)\b(?:how (?:do|can|should|would) (?:i|we|you)|how to|what (?:should|can|could) (?:i|we) do|"
                    r"(?:best|easiest|good) way|any (?:tips|advice|ideas)|tips (?:for|on)|what can i do|what should i (?:do|bring|pack)|"
                    r"how (?:do|can) i (?:get|stop|keep|make|fix|clean|remove|handle|deal))")


def _stain(q):
    m = re.search(r'(?i)\b(red wine|white wine|wine|coffee|tea|grease|oil|ink|blood|grass|sweat|chocolate|makeup|lipstick|'
                  r'ketchup|tomato|mud|rust|paint|gum|wax|juice|berry|curry|mustard)\b', q)
    kind = (m.group(1).lower() if m else 'the stain')
    surf = re.search(r'(?i)\b(carpet|rug|couch|sofa|upholstery|mattress|shirt|jeans|blouse|dress|pants|trousers|t-shirt|tablecloth|'
                     r'jacket|clothes|fabric|towel|sheets?)\b', q)
    surface = surf.group(1).lower() if surf else 'fabric'
    carpet = surface in ('carpet', 'rug', 'couch', 'sofa', 'upholstery', 'mattress')
    specific = {
        'red wine': 'Sprinkle salt or baking soda on the wet wine to pull it up, then dab with a mix of dish soap and cold water (or a little white vinegar).',
        'wine': 'Dab with a mix of dish soap and cold water, or a little white vinegar.',
        'coffee': 'Dab with a mix of a teaspoon of dish soap, a tablespoon of white vinegar and two cups of cool water.',
        'tea': 'Dab with a mix of dish soap, white vinegar and cool water.',
        'grease': 'Work in a drop of dish soap (it cuts grease), or cover with baking soda or cornstarch for 15 minutes to absorb the oil first.',
        'oil': 'Cover with baking soda or cornstarch for 15 minutes to absorb the oil, brush it off, then work in dish soap.',
        'ink': 'Dab with rubbing alcohol (or hand sanitiser) on a cloth, moving to a clean part of the cloth as the ink lifts.',
        'blood': 'Use cold water only (hot water sets blood), then a little hydrogen peroxide on white fabric, or dish soap on colours.',
        'grass': 'Rub in liquid laundry detergent or an enzyme stain remover; rubbing alcohol or white vinegar also works on grass stains.',
        'sweat': 'Soak in a paste of baking soda and water, or in diluted white vinegar, before washing.',
        'chocolate': 'Scrape off what you can, rinse from the back with cold water, then work in liquid detergent.',
        'makeup': 'Work in dish soap or micellar water; for oily foundation use a little shaving cream or dish soap.',
        'lipstick': 'Dab with rubbing alcohol or a dish soap mix.',
        'gum': 'Harden it with an ice cube and scrape it off, then treat any mark with dish soap.',
        'wax': 'Let it harden, scrape it off, then put a paper towel over it and press with a warm iron to lift the rest.',
        'rust': 'Use lemon juice and salt, or white vinegar, then rinse (test colours first).',
        'mud': 'Let it dry completely, brush off the dirt, then wash with liquid detergent.',
    }.get(kind, 'Work in a little dish soap or liquid laundry detergent mixed with cool water.')
    steps = ['**Act fast and blot, don\'t rub**: press with a clean white cloth or paper towel to lift as much as possible.',
             specific]
    if carpet:
        steps += ['Blot again with a cloth dampened with plain cold water to rinse out the soap, then press dry with towels.',
                  'Repeat if a mark is left, and test any cleaner on a hidden spot first.']
    else:
        steps += [f'Rinse the {surface} from the back with cold water, then wash it as the care label allows.',
                  "**Check before drying**: heat from a dryer or iron sets stains, so repeat the treatment until it's gone."]
    return f'To get {kind} out of {"a " + surface if carpet or surface not in ("jeans", "pants", "trousers", "clothes", "sheets") else surface}:', steps


def _pests(q):
    m = re.search(r'(?i)\b(fruit flies|ants|mice|mouse|cockroaches|roaches|moths|gnats|silverfish|spiders|flies|wasps)\b', q)
    pest = m.group(1).lower() if m else 'pests'
    specific = {
        'fruit flies': 'Trap them: a glass of cider vinegar with a drop of dish soap, covered with plastic wrap with a few small holes.',
        'gnats': 'Let houseplant soil dry out between waterings, and use sticky traps or a cider vinegar trap.',
        'ants': 'Find where they come in, wipe the trail with soapy water or vinegar (it removes their scent trail), and use ant bait stations along the trail rather than spray, so the colony takes it back.',
        'mice': 'Use snap traps baited with peanut butter along walls, and seal gaps larger than a pencil with steel wool and caulk.',
        'mouse': 'Use snap traps baited with peanut butter along walls, and seal gaps larger than a pencil with steel wool and caulk.',
        'cockroaches': 'Use gel bait and bait stations in dark corners, under the sink and behind appliances.',
        'roaches': 'Use gel bait and bait stations in dark corners, under the sink and behind appliances.',
        'moths': 'Wash or freeze affected clothes, vacuum closets, and use pheromone traps; cedar helps keep them away.',
    }.get(pest, 'Use traps or baits made for them, placed where you see them most.')
    return f'To get rid of {pest}:', [
        '**Remove what attracts them**: food crumbs, open containers, ripe fruit, rubbish and standing water.',
        specific,
        'Keep it up for a week or two: clean surfaces daily and empty the bin often, since new ones keep hatching or arriving.',
        'If they keep coming back after a few weeks, call a pest-control service.']


def _squeak(q):
    if re.search(r'(?i)floor', q):
        return 'To fix a creaky floor:', [
            'Find the exact spot: have someone walk on it while you listen (and look from below, if there is a basement).',
            'Sprinkle talcum powder or powdered graphite into the gaps between the boards and work it in; this stops boards rubbing.',
            'If it still creaks, the board is loose: drive a trim screw or a special squeak-repair screw through it into the joist below.',
            'Under a carpet, squeak-repair kits let you screw through the carpet without damaging it.']
    thing = (re.search(r'(?i)\b(door|hinge|chair|bed|cabinet|gate|window)\b', q) or [None, 'hinge'])[1] if re.search(r'(?i)\b(door|hinge|chair|bed|cabinet|gate|window)\b', q) else 'hinge'
    return f'To stop a squeaky {thing}:', [
        'Find where it squeaks; on a door it is almost always the hinges.',
        'Lubricate the hinge: lift out the hinge pin (tap it up with a screwdriver and hammer), coat it with petroleum jelly, silicone spray or WD-40, and put it back.',
        'Open and close it a few times to spread the lubricant, and wipe off any excess.',
        'If it still squeaks, tighten loose screws in the hinge or frame.']


def _clog(q):
    where = (re.search(r'(?i)\b(shower|bathtub|tub|kitchen sink|bathroom sink|sink|drain|toilet)\b', q).group(1).lower()
             if re.search(r'(?i)\b(shower|bathtub|tub|kitchen sink|bathroom sink|sink|drain|toilet)\b', q) else 'drain')
    if where == 'toilet':
        return 'To unclog a toilet:', [
            'Use a flange plunger (the one with an extra rubber sleeve) and make sure it covers the hole completely.',
            'Push down gently first, then plunge firmly 10 to 15 times, keeping the seal.',
            'If that fails, pour in a squirt of dish soap and a bucket of hot (not boiling) water from waist height, wait 10 minutes, and plunge again.',
            'A toilet auger (closet snake) clears what a plunger can\'t; call a plumber if water keeps rising.']
    steps = []
    if re.search(r'(?i)hair|shower|bath|tub|bathroom', q):
        steps.append('Pull the hair out first: unscrew or lift the drain cover and use your fingers, tweezers or a plastic drain-cleaning strip (a bent wire hanger works too).')
    steps += ['Pour a kettle of hot water down the drain (not boiling if you have plastic pipes).',
              'Then pour in half a cup of baking soda and a cup of white vinegar, cover the drain for 15 minutes, and flush with hot water.',
              'Use a plunger (block the overflow hole with a wet cloth first).',
              'For a sink, clean the U-shaped trap underneath: put a bucket under it, unscrew it, and clear it out.']
    return f'To clear a clogged {where} without chemicals:', steps


def _drip(q):
    return 'To fix a dripping faucet:', [
        'Turn off the water supply under the sink, and put a plug in the drain so small parts can\'t fall in.',
        'Note the type: most modern single-handle taps have a cartridge; older two-handle taps have a rubber washer.',
        'Take off the handle (there is usually a screw under a cap), remove the cartridge or the washer, and take it to a hardware store to buy the same part.',
        'Fit the new part, reassemble, and turn the water back on slowly. If it still drips, the valve seat may be worn: a plumber can replace it.']


def _food(q):
    if re.search(r'(?i)\b(?:plant|plants|alive|grow|growing|indoors|pot|soil|watering|garden)\b', q):
        return None   # keeping a living plant alive is plant care, not food storage
    m = re.search(r'(?i)\b(fresh herbs|herbs|basil|cilantro|coriander|parsley|bread|avocados?|berries|strawberries|bananas?|lettuce|'
                  r'cheese|cut apples?|apples?|onions?|potatoes|tomatoes|cookies)\b', q)
    food = m.group(1).lower() if m else None
    tips = {
        'herbs': ['**Soft herbs** (basil, parsley, cilantro, mint): trim the stems and keep them in a glass of water like flowers; basil stays on the counter, the others in the fridge with a loose bag over them.',
                  '**Hardy herbs** (rosemary, thyme, sage): wrap loosely in a slightly damp paper towel, put in a bag or box, and keep in the fridge.',
                  'Wash them only just before use, and remove wilted leaves as you go.',
                  'To keep them for months, chop and freeze them in an ice-cube tray covered with olive oil.'],
        'bread': ['Keep it in a bread box or a paper bag (or wrapped in a clean cloth), not the fridge: the fridge makes bread go stale faster.',
                  'Store it cut side down on the board, or keep the cut end covered.',
                  "Freeze what you won't eat in two or three days: slice it first, then toast slices straight from frozen.",
                  'Revive stale bread by running it briefly under the tap and warming it in the oven for 5 to 10 minutes.'],
        'avocado': ['Leave the stone in the half you keep, and press plastic wrap directly against the cut surface so no air touches it.',
                    'Brush the cut surface with lemon or lime juice, or a little oil.',
                    'For guacamole, smooth the top and press plastic wrap onto it, or cover it with a thin layer of water and pour it off before serving.',
                    'Store cut avocado in the fridge and eat it within a day or two; whole ripe ones last a few more days in the fridge.'],
        'berries': ['Don\'t wash berries until you eat them; moisture makes them mould.',
                    'Remove any mouldy ones straight away, and store the rest in a container lined with paper towel in the fridge.',
                    'A quick rinse in 1 part vinegar to 3 parts water, then drying thoroughly, helps them last longer.'],
    }
    key = 'herbs' if food and re.match(r'(?:fresh )?herbs|basil|cilantro|coriander|parsley', food) else \
          ('avocado' if food and food.startswith('avocado') else ('berries' if food and food in ('berries', 'strawberries') else food))
    if key not in tips:
        return None
    return f'To keep {food} fresh longer:', tips[key]


def _flowers(q):
    return 'To keep cut flowers fresh longer:', [
        'Start with a clean vase, and fill it with cool water and the flower food that came with them (or a teaspoon of sugar and a few drops of bleach).',
        'Cut 2 to 3 cm off each stem at an angle with a sharp knife or scissors, ideally under water.',
        'Remove every leaf that would sit below the water line.',
        'Change the water and re-trim the stems every two days.',
        'Keep them out of direct sun, away from heaters, and away from fruit (ripening fruit makes flowers wilt faster).']


def _mold_smell(q):
    if re.search(r'(?i)mou?ld|mildew', q):
        return 'To get rid of mould in the shower:', [
            'Ventilate: open a window or run the extractor fan.',
            'Spray the mould with undiluted white vinegar, leave it an hour, then scrub and rinse; for grout, use a paste of baking soda and water with an old toothbrush.',
            'For stubborn black mould on grout or silicone, a diluted bleach spray works (never mix bleach with vinegar or ammonia).',
            'Prevent it coming back: run the fan for 20 minutes after showers, squeegee the walls, and leave the curtain or door open to dry.',
            'If silicone sealant stays black, the mould is inside it: cut it out and reseal.']
    return 'To get rid of a musty smell:', [
        'Find and fix the damp: musty smells come from moisture and mildew.',
        'Empty the space and air it out; wash or air any musty clothes or fabrics.',
        'Wipe surfaces with white vinegar, and leave open boxes of baking soda or bags of activated charcoal to absorb odours.',
        'Keep it dry: leave the door ajar, use moisture absorbers (silica gel or calcium chloride), or run a dehumidifier.']


def _skin(q):
    if re.search(r'(?i)lips?', q):
        return 'For chapped lips:', [
            'Use a plain balm with petroleum jelly, beeswax or shea butter several times a day, and a thick layer at night.',
            "Stop licking or picking them; saliva dries them out further.",
            'Use a lip balm with SPF outdoors, and drink enough water.',
            'Avoid balms with menthol, camphor or strong flavours if they sting. See a doctor if they crack and bleed for weeks.']
    return 'For dry skin, especially in winter:', [
        'Take shorter, lukewarm (not hot) showers, and use a gentle, fragrance-free cleanser.',
        'Moisturise within a few minutes of drying off, while the skin is still slightly damp; creams and ointments work better than lotions.',
        'Run a humidifier, especially in the bedroom.',
        'Wear gloves outside and cover up in wind and cold.',
        'See a doctor if it cracks, bleeds, itches badly or does not improve.']


def _routine(q):
    if re.search(r'(?i)stretch|back pain|posture|sitting', q):
        return 'A short stretching routine for back stiffness from sitting (hold each 20 to 30 seconds, no bouncing):', [
            '**Cat-cow**: on hands and knees, slowly round then arch your back, 8 to 10 times.',
            "**Child's pose**: kneel, sit back on your heels and reach your arms forward on the floor.",
            '**Knee to chest**: lying on your back, pull one knee to your chest, then the other.',
            '**Hip flexor stretch**: in a half-kneeling lunge, push your hips gently forward.',
            '**Seated twist**: sit tall and turn your upper body to each side. Get up and move every 30 to 45 minutes, and see a doctor if pain spreads down a leg or does not ease.']
    return 'A simple beginner routine at home, three days a week (for example Monday, Wednesday, Friday):', [
        'Warm up for 5 minutes: march on the spot, arm circles, gentle squats.',
        '**Squats** 10 to 12, **push-ups** 6 to 10 (on your knees or against a wall if needed), **lunges** 8 per leg, **glute bridges** 12.',
        '**Plank** 20 to 30 seconds, and **bird-dog** 8 per side for your core.',
        'Do the circuit 2 to 3 times with a minute of rest between rounds.',
        'Add a few reps or a round each week as it gets easier, and stretch for 5 minutes at the end.']


def _packing(q):
    trip = (re.search(r'(?i)\b(hiking|hike|camping|beach|ski|skiing|business|weekend|road trip|festival)\b', q).group(1).lower()
            if re.search(r'(?i)\b(hiking|hike|camping|beach|ski|skiing|business|weekend|road trip|festival)\b', q) else None)
    lists = {
        'hiking': ['**Clothing in layers**: a base layer, a warm fleece, and a waterproof jacket, plus hiking socks and broken-in boots.',
                   '**Water** (at least 2 litres a day) and food or snacks.',
                   '**Navigation**: a map or offline map on your phone, plus a charged power bank.',
                   '**Safety**: a small first-aid kit, a headlamp, sun cream, sunglasses and a hat.',
                   'Tell someone your route and when you expect to be back.'],
        'camping': ['Tent, sleeping bag rated for the night temperature, and a sleeping mat.',
                    'Stove, fuel, lighter, a pot, and simple food; plenty of water or a filter.',
                    'Warm layers, a rain jacket, and a headlamp with spare batteries.',
                    'First-aid kit, sun cream, insect repellent, and rubbish bags to take everything back.'],
        'beach': ['Swimwear, a cover-up, and a light change of clothes.',
                  '**Sun protection**: high-SPF sun cream, a hat, sunglasses, and after-sun.',
                  'A beach towel, flip-flops, and a bag for wet things.',
                  'A refillable water bottle, snacks, and a waterproof phone pouch.',
                  'A book or earphones, and any medication you need.'],
        'ski': ['Waterproof ski jacket and trousers, thermal base layers, a fleece, ski socks.',
                'Gloves, a hat or helmet, goggles, a neck warmer.',
                'Sun cream and lip balm with SPF (the sun is strong on snow).',
                'Lift pass, insurance details, and après-ski clothes and warm boots.'],
        'business': ['Two outfits that mix and match, plus one spare shirt.',
                     'Laptop, chargers, an adapter if abroad, and printed or offline copies of the agenda.',
                     'Toiletries in a travel-size bag, and any medication.',
                     'Business cards or contact details, and comfortable shoes for walking between meetings.'],
    }
    key = {'hike': 'hiking', 'skiing': 'ski'}.get(trip, trip)
    if key not in lists:
        return None
    return f'What to pack for a {trip} trip:', lists[key]


def _work(q):
    if re.search(r'(?i)micromanag', q):
        return 'To handle a boss who micromanages:', [
            'Get ahead of them: send short, regular updates (for example a daily or weekly summary) before they ask.',
            'Agree at the start of each task what "done" looks like, the deadline, and when they want to check in.',
            'Deliver reliably on small things to build trust, then ask for more independence on one specific task.',
            'Talk to them calmly in private: "I work best when I can own X; can we agree on a check-in every Friday instead?"']
    return 'To deal with a coworker who takes credit for your work:', [
        'Keep a record: dated notes, emails and files that show what you did.',
        'Make your work visible as you go: share progress in team channels or meetings, and copy your manager on key emails.',
        'Talk to the coworker privately and calmly first; it may be careless rather than deliberate.',
        'If it continues, raise it with your manager with facts, not accusations: "I wanted to make sure you know I led X; here is the work."']


def _neighbor(q):
    if not re.search(r'(?i)nois|loud|music|bark|dog|party|parties|shout|stomp|bang|thud|hear|sleep|tv\b', q):
        # not a noise problem (parking, bins, hedges, a fence): the same steps without the noise-only ones
        return "To sort it out with a neighbour:", [
            'Talk to them calmly first, at a good moment: say what happens, how it affects you and what you\'d like '
            'instead ("Could you leave the driveway clear? I need to get the car out early").',
            'If you would rather not knock, a short friendly note works too.',
            'Keep a record with dates and photos if it carries on.',
            'If talking does not help, a community mediation service, the landlord, or the council (for blocked access, '
            'bins or boundaries) can step in.']
    if re.search(r'(?i)dog|bark', q):
        noise = 'barking'
    else:
        noise = 'noise'
    return f"To deal with a neighbour's {noise}:", [
        'Talk to them calmly first, at a good moment; they may not know how much you hear.',
        'Keep a log of dates, times and how long it lasts.',
        'If talking does not help, write a polite note, or ask the landlord, building manager or a community mediation service to step in.',
        'As a last step, contact your local council or authority about the noise (for barking, animal control) and share your log.',
        'Meanwhile, earplugs or a white-noise machine can help you sleep.']


def _fog(q):
    if re.search(r'(?i)mirror', q):
        return 'To stop a bathroom mirror fogging up:', [
            'Run the extractor fan or open a window during and after the shower.',
            'Rub a little shaving cream or dish soap over the dry mirror and buff it off with a clean cloth; the thin film stops fog for a week or two.',
            'A commercial anti-fog spray, or a heated mirror pad, are longer-term options.']
    return 'To stop glasses fogging up with a mask:', [
        'Pinch the mask\'s nose wire firmly to the shape of your nose so breath can\'t escape upwards (add a strip of medical tape along the top edge if needed).',
        'Pull the mask up high and rest your glasses on top of it.',
        'Wash the lenses with a drop of dish soap, let it air-dry or dab gently, so a thin film is left; or use an anti-fog spray or wipes.']


def _room(q):
    if re.search(r'(?i)coz[yi]|cos[yi]|warm', q):
        return 'To make a room feel cozier:', [
            'Use warm, soft lighting: lamps at different heights and warm-white bulbs instead of a single ceiling light.',
            'Add textiles: a rug, throws and cushions in soft materials.',
            'Bring in plants, a few personal things (photos, books), and warm colours or wood.',
            'Cut the clutter, and add a scent you like (a candle or diffuser).']
    return 'To make a small space feel bigger:', [
        'Use light colours on walls and large surfaces, and keep the floor as clear as possible.',
        'Add mirrors opposite or next to windows to reflect light.',
        'Choose furniture on legs, multi-use pieces (storage beds, folding tables) and fewer, larger items rather than many small ones.',
        'Store things vertically (shelves high on walls) and declutter regularly.',
        'Let in as much daylight as you can with light, sheer curtains.']


def _cookware(q):
    if re.search(r'(?i)cast iron', q):
        return 'To clean a cast iron pan:', [
            'Clean it while still warm: rinse with hot water and scrub with a brush or a chain-mail scrubber (a little soap is fine).',
            'For stuck-on food, scrub with coarse salt and a splash of oil, or simmer a little water in it for a few minutes.',
            'Dry it completely straight away, on the hob over low heat, so it does not rust.',
            'Rub in a very thin layer of oil while it is warm, then wipe off the excess.',
            "Don't soak it or put it in the dishwasher."]
    return 'To clean a burnt pot:', [
        'Cover the burnt area with water, add a few tablespoons of baking soda (or a cup of white vinegar), and bring it to a simmer for 10 to 15 minutes.',
        'Let it cool, then scrub with a non-scratch scrubber; use a wooden spatula to lift stubborn bits.',
        'For what remains, make a paste of baking soda and a little water, leave it for an hour, and scrub again.',
        "On stainless steel, a stainless-steel cleaner or Bar Keepers Friend removes the brown marks; avoid steel wool on non-stick pans."]


def _residue(q):
    return 'To remove sticker residue:', [
        'Soften it: rub on cooking oil, peanut butter or a little warm soapy water and leave it for 10 minutes.',
        'Scrape it off with a plastic card or, on glass, a razor blade held flat.',
        'Wipe off what remains with rubbing alcohol, white vinegar or nail-polish remover (test plastics first).',
        'Wash with soapy water to remove the oil.']


def _lockout(q):
    return 'If you are locked out of your house:', [
        'Check every door and window that might be unlocked (safely, without climbing anything risky).',
        'Call anyone who has a spare key: a family member, housemate, neighbour or your landlord.',
        "Call a licensed locksmith; ask for a quote first and have ID showing the address ready.",
        'Afterwards, leave a spare key with someone you trust, or use a key safe or a smart lock.']


def _cable(q):
    return 'To stop cables tangling:', [
        "Wrap them loosely using the over-under method, or around your fingers, and secure with a velcro tie or a bread-bag clip.",
        'Store earphones in a small case or wrap them around a folded card.',
        'Avoid stuffing them loose into a pocket or bag, which is what tangles them.']


CATEGORIES = [
    (r'(?i)\bstains?\b|\b(?:get|getting|remove|removing)\b.*\bout of\b|\bspill(?:ed)?\b', _stain),
    (r'(?i)\b(fruit flies|ants|mice|mouse|cockroaches|roaches|moths|gnats|silverfish)\b', _pests),
    (r'(?i)\b(squeak|squeaky|squeaking|creak|creaky|creaking)\b', _squeak),
    (r'(?i)\b(clog|clogged|blocked|unclog)\b', _clog),
    (r'(?i)\b(?:drip|dripping|leaky|leaking)\b.*\b(?:faucet|tap)\b|\b(?:faucet|tap)\b.*\b(?:drip|dripping|leak)', _drip),
    (r'(?i)\b(?:keep|store|stay|last|stale|going bad|brown)\b', _food),
    (r'(?i)\bcut flowers?\b|\bflowers?\b.*\b(?:fresh|last)\b', _flowers),
    (r'(?i)\bmou?ld\b|\bmildew\b|\bmusty\b', _mold_smell),
    (r'(?i)\bdry skin\b|\bchapped\b|\bcracked lips\b', _skin),
    (r'(?i)\b(?:workout|exercise|stretching|stretch) routine\b|\broutine\b.*\b(?:back pain|sitting)\b', _routine),
    (r'(?i)\b(?:pack|bring)\b.*\b(?:trip|vacation|holiday)\b', _packing),
    (r'(?i)\b(?:coworker|co-worker|colleague)\b.*\bcredit\b|\bmicromanag', _work),
    (r'(?i)\bneighbou?r', _neighbor),
    (r'(?i)\bfog(?:s|ging)?\b', _fog),
    (r'(?i)\b(?:feel|look)\b.*\b(?:bigger|larger|cozier|cosier|more spacious)\b', _room),
    (r'(?i)\bcast iron\b|\bburnt\b.*\b(?:pot|pan)\b', _cookware),
    (r'(?i)\b(?:sticker|label|adhesive) residue\b|\bsticky residue\b', _residue),
    (r'(?i)\block(?:ed)? (?:myself )?out\b', _lockout),
    (r'(?i)\b(?:cable|cord|headphones?|earphones?)\b.*\btangl', _cable),
]


def match(q):
    from .decision_method import requests_other_operation
    if requests_other_operation(q):
        return None
    if not ADVICE.search(q) and not re.search(r'(?i)\?$', q.strip()):
        return None
    for rx, build in CATEGORIES:
        if re.search(rx, q):
            try:
                made = build(q)
            except Exception:
                made = None
            if made:
                return made
    return None


def render(made):
    head, steps = made
    return head + '\n\n' + '\n'.join(f'{i}. {s}' for i, s in enumerate(steps, 1))


REFUSED = re.compile(r'^chat/(?:guard-unsure|team-last-resort|talk-unsure|web-none|evidence-missing|core-talk-unsure)')
QUOTED = re.compile(r'^chat/(?:web-single|web-closest|core-open|threads|open-retrieval|web-checked)')
TEMPLATE = re.compile(r'^chat/(?:advice|advice-schema|core-knowledge|beginner|situation|support)$')
COMMON = set('''how do i can you what is are the a an to of in on for my your some good best way get make should would with
out it does did and or from at be this that there any when where why which who tips tip advice ideas need want keep stop
really very much more most also just only still even so'''.split())


def _stem(w):
    for suf in ('ing', 'es', 's', 'ed', 'ly'):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[:-len(suf)]
    return w


def misses_the_point(q, reply):
    want = {_stem(w) for w in re.findall(r'[a-z]+', q.lower()) if w not in COMMON and len(w) > 2}
    have = {_stem(w) for w in re.findall(r'[a-z]+', reply.lower())}
    return len(want) >= 2 and len(want & have) < max(1, len(want) // 2)


def improve(messages, answer):
    """Use a category pattern when the usual reply refused, pasted a forum story, or missed the point."""
    try:
        if not isinstance(answer, dict):
            return answer
        q = messages[-1]['content']
        made = match(q)
        if not made:
            return answer
        route, reply = str(answer.get('route', '')), str(answer.get('response', ''))
        # authored, practical replies on the question's own subject are kept; a pattern is better than forum text, a
        # generic schema, an explanation of why something happens, or a refusal
        kept = re.match(r'^chat/(?:advice|tips|situation|beginner|support|writing|counsel)$', route) and not misses_the_point(q, reply)
        if not kept or not reply.strip():
            return dict(answer, response=render(made), route='chat/advice-pattern',
                        details='A general procedure for this kind of problem, filled with your specifics (non-neural).')
        return answer
    except Exception:
        return answer
