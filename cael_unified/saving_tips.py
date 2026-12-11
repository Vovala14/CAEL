"""Ways to spend less on something: "How can I save money on groceries?", "Any tips to spend less on Christmas
presents?", "How do I cut the cost of a wedding?".

The request is read into the thing the money goes on. Common spending areas have their own points, written in our
own words; anything else gets the steps that cut almost any cost (see what you spend, drop what you don't use, compare
and switch, buy used, time the purchase). The answer always names the thing asked about. Authored rules; no model.
"""
import re

ASK = re.compile(
    r"(?i)^\s*(?:(?:ok|okay|so|hey|hi|please help)[,!:\s]+)*(?:"
    r"(?:how (?:can|do|could|should) (?:i|we)|ways? to|any (?:good )?(?:tips|ideas|advice) (?:to|for|on)(?: how to)?|tips (?:to|for)|best way to|help me)\s+"
    r"(?:save (?:some )?(?:money|cash)? ?on|spend less on|cut (?:the )?costs? of|cut (?:down )?(?:on|my)|reduce (?:the cost of|my|our)?|"
    r"lower (?:the cost of|my|our)?|bring down (?:the cost of|my|our)?|make (?:my |our )?\w+ cheaper|be cheaper with|budget for|"
    r"save (?:money|cash) (?:when|while) (?:buying|paying for|planning|booking)?|pay less for)"
    r")\s+(?P<x>[^?.!]{2,60}?)\s*[?.!]*$")

AREAS = [
    ('groceries', r"grocer\w*|food shop\w*|supermarket|food bills?|weekly shop|food\b", [
        "Plan the week's meals, check what you already have, and shop with a list.",
        "Try the supermarket's own brand for staples, and compare the price per kilo rather than the pack price.",
        "Cook bigger batches and freeze portions; use leftovers for lunches.",
        "Shop the reduced section late in the day, and buy loose fruit and veg rather than packs."]),
    ('energy', r"energy|electricity|gas bills?|heating|power bills?", [
        "Compare tariffs once a year and check whether a fixed deal beats your current one.",
        "Turn the thermostat down one degree and heat only the rooms you use; bleed radiators and close curtains at dusk.",
        "Wash clothes at 30 degrees, run full loads, and air-dry instead of tumble-drying.",
        "Draught-proof doors and windows, and switch devices off at the wall rather than on standby."]),
    ('phone', r"phone bill|mobile bill|phone contract|broadband|internet bill|tv package", [
        "Check how much data and how many minutes you really use, then move to a SIM-only or smaller plan.",
        "When the contract ends, ask for a better deal; retention offers are often cheaper than staying put.",
        "Compare the providers' own prices with comparison sites, and look at smaller networks on the same signal."]),
    ('fuel', r"petrol|diesel|fuel|driving costs?", [
        "Drive smoothly and a little slower; harsh acceleration and high speed burn much more fuel.",
        "Keep tyres at the right pressure and take heavy things and roof racks off when you don't need them.",
        "Compare fuel prices with an app, combine short trips, and share lifts where you can."]),
    ('childcare', r"childcare|nursery|daycare|day care|babysit\w*|childminder", [
        "Check what free hours, tax-free childcare or vouchers you're entitled to; many families miss them.",
        "Compare childminders with nurseries; they're often cheaper and more flexible.",
        "Share care with another family or use a holiday club for some days rather than full-time cover."]),
    ('eatingout', r"eating out|restaurants?|takeaways?|dining out|lunch(?:es)? at work", [
        "Set a monthly amount for eating out and keep track of it.",
        "Go at lunchtime or use set menus and early-evening deals, and drink tap water.",
        "Make a 'fakeaway' at home on the night you'd usually order in."]),
    ('subscriptions', r"subscriptions?|streaming|memberships? (?:i don'?t use)?", [
        "List every regular payment from your bank statement; most people find at least one they'd forgotten.",
        "Cancel what you haven't used in the last month, and rotate streaming services instead of paying for all at once.",
        "Switch to annual plans only for the ones you use all year, and set a reminder before free trials end."]),
    ('presents', r"(?:christmas|birthday|holiday)? ?(?:presents?|gifts?)", [
        "Set a budget per person before you shop, and agree a spending limit or a Secret Santa with family.",
        "Make a list early and buy through the year when things are on sale, not in the last week.",
        "Give homemade food, a photo gift or your time (a meal, a day out) instead of things."]),
    ('wedding', r"weddings?", [
        "Cut the guest list first: the number of guests drives most other costs.",
        "Pick an off-peak day or season, and a venue that lets you bring your own food or drink.",
        "Borrow, buy second-hand or rent the outfit and decorations, and ask a talented friend for flowers or photos."]),
    ('holidays', r"holidays?|vacations?|travel|trips?|flights?|hotels?", [
        "Be flexible with dates: travelling outside school holidays and mid-week is often much cheaper.",
        "Set price alerts for flights, and compare a package with booking separately.",
        "Self-cater for some meals, and look at apartments or smaller guesthouses as well as hotels."]),
    ('insurance', r"insurance", [
        "Don't just renew: compare quotes a few weeks before the renewal date, when prices are often lower.",
        "Raise the voluntary excess a little if you can afford it, and pay yearly rather than monthly if possible.",
        "Check you're not paying for cover twice (breakdown or phone cover through your bank account, for example)."]),
    ('water', r"water bills?|water", [
        "Ask your supplier whether a meter would be cheaper; for small households it often is.",
        "Take shorter showers, fix dripping taps, and run the dishwasher and washing machine only when full.",
        "Ask for free water-saving gadgets; many suppliers give shower heads and tap aerators away."]),
    ('clothes', r"clothes|clothing|shoes|fashion", [
        "Wait a day or two before buying, and check what you already own first.",
        "Buy second-hand, use swap events, and shop the end-of-season sales for basics.",
        "Look after what you have: wash at lower temperatures and mend small holes early."]),
    ('gym', r"gym|fitness|exercise classes", [
        "Ask about off-peak memberships, and check whether your employer or health insurer offers a discount.",
        "Use free options: running, outdoor gyms, home workouts and online classes.",
        "Pay as you go for a while to see whether you'd really use a full membership."]),
    ('coffee', r"coffee|cafes?|lattes?", [
        "Make coffee at home and take it in a reusable cup; many cafes give a discount for your own cup.",
        "Keep the cafe trip as a treat once or twice a week, and use loyalty cards when you do go.",
        "A cafetière or stovetop pot makes good coffee cheaply."]),
    ('commuting', r"commut\w*|train fares?|bus fares?|travel to work|season tickets?", [
        "Compare season tickets, carnets and railcards with paying daily; work out what you actually travel.",
        "Cycle or walk part of the way, or share lifts with a colleague.",
        "Ask about working from home some days, and whether your employer has a travel-loan or cycle scheme."]),
    ('books', r"books|reading|e-?books", [
        "Use the library, including its free e-book and audiobook apps.",
        "Buy second-hand, swap with friends, or join a book swap.",
        "Read samples before buying, and wait for e-book price drops on titles you want."]),
    ('baby', r"baby (?:things|stuff|gear|items|clothes)|nappies|diapers|prams?", [
        "Buy big items second-hand or borrow them: babies grow out of most things in weeks.",
        "Try own-brand nappies and wipes, and buy in bulk once you know the size that fits.",
        "Make a short list of real essentials; many baby products are nice-to-haves."]),
    ('pets', r"pet food|pets?|dog food|cat food|vet bills?", [
        "Buy food in bulk or on subscription discounts, and measure portions; overfeeding wastes money.",
        "Compare pet insurance and vet health plans for routine care like jabs and flea treatment.",
        "Keep up with teeth and weight; preventing problems is cheaper than treating them."]),
    ('moving', r"(?:a |the |my )?(?:house )?mov(?:e|ing)(?: house)?|removals?", [
        "Get at least three removal quotes, and move mid-week or mid-month when prices are lower.",
        "Declutter and sell what you won't take before you pack, so there's less to move.",
        "Collect free boxes from shops or friends, and pack yourself rather than paying for packing."]),
    ('rent', r"rent|housing costs?", [
        "Compare what similar homes nearby cost, and negotiate at renewal, especially if you've been a good tenant.",
        "Consider a room in a shared house or a slightly longer commute if the saving is large.",
        "Check whether you can get help with housing costs from your council or government."]),
]
GENERAL = [
    "Look at the last three months of spending on {x}, so you know what you really spend.",
    "Drop or downgrade the parts you rarely use, and set a monthly limit for the rest.",
    "Compare prices and switch providers or shops when a better deal is there; ask your current one to match it.",
    "Buy second-hand, borrow or rent for things you need only now and then.",
    "Time the bigger buys for sales, and wait a day before anything that isn't essential.",
]


def answer(text):
    q = ' '.join((text or '').split())
    m = ASK.match(q)
    if not m:
        return None
    x = re.sub(r"(?i)\s+(?:this year|each month|every month|please|at the moment)$", '', m['x']).strip()
    if len(x.split()) > 8:
        return None
    said = q[:m.start('x')].lower()
    if not re.search(r"save|spend less|costs? of|pay less|cheaper|budget", said) and \
            not re.search(r"(?i)\b(?:bills?|costs?|spending|payments?|fees?|rent|prices?|outgoings|expenses|debt)\b", x):
        return None                                    # "cut my hair", "reduce my screen time": not about money
    area = next(((name, points) for name, rx, points in AREAS if re.search(r"(?i)\b(?:" + rx + r")\b", x)), None)
    thing = re.sub(r"(?i)^(?:my|our)\s+", 'your ', x)
    if area:
        points = area[1][:4]
        extra = GENERAL[0].format(x=thing)
        lines = points + ([extra] if len(points) < 4 else [])
    else:
        lines = [g.format(x=thing) for g in GENERAL]
    return f"Ways to spend less on {thing}:\n\n" + '\n'.join(f'- {p}' for p in lines)


def reply(text):
    got = answer(text)
    if not got:
        return None
    return dict(route='chat/saving-tips', response=got, sources=[],
                details='Saving tips: points for the spending area named, or general cost-cutting steps '
                        '(saving_tips.py, authored rules; no model).')
