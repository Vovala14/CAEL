"""Everyday questions in a conversation (0.4.6 dev loop 5, 2026-12-01).

    ellipsis      "And pork?" / "What about soft boiled?" after a question: the earlier question is asked again with the
                  new thing put in place of (or in front of) one of its nouns, and the first rewrite the pipeline really
                  answers is kept (assistant.respond calls rewrites())
    gifts         gift ideas that follow the person's interests and a budget given in later turns
    cups          cups to grams for common baking ingredients
    cook          "What should I cook tonight?" + "I have chicken, rice and peppers." -> one dish built from what they have
    languages     "Spanish or French: which is easier?" for an English speaker, from the FSI difficulty categories
    why           "Why?" after one of CAEL's balanced opinions: the reasons, from that opinion's own pros and cons

Runs after the main pipeline like the other readers; replaces weak or loose replies only.
"""
import re

from .chat_dialogue import CRISIS, HEAVY, LIMITS, out

# Only a request not to be advised silences these modules ("just let me vent", "I don't want advice"), not any
# "don't want" ("I don't want to use harsh chemicals"); the shared LIMITS pattern is broader than that.
LIMITS = __import__('re').compile(r"(?i)\b(?:don'?t|do not|please don'?t|no need to)\s+(?:give|giving|offer|suggest|lecture|fix|try to fix)\b|\bno (?:advice|tips|suggestions|solutions)\b|"
                                  r"\bjust (?:listen|vent|need to vent|want to vent)\b|\b(?:don'?t|do not) (?:want|need) (?:any )?(?:advice|tips|solutions|suggestions|you to)\b")

ROUTE = 'chat/everyday'
LOOSE = re.compile(r'followup-noted|personal-noted|guard-unsure|talk-unsure|memory-talk-noted|detail-focus|task-gifts|followup-clarify|check-clarify|last-resort|core-|web-|'
                   r'evidence-missing|chat/advice|thinking|counsel|reflection|chat/ideas|context-|plus-|dialogue-slot|chat/reader|smalltalk')


def _users(messages):
    return [m.get('content', '') for m in messages if m.get('role') == 'user']


def _prev_assistant(messages):
    return next((m.get('content', '') for m in reversed(messages[:-1]) if m.get('role') == 'assistant'), '')


# ------------------------------------------------------------------------------------------------- ellipsis
ELLIPSIS = re.compile(r"(?i)^\s*(?:and|what about|how about|and what about|and for|what if it'?s|and if it'?s)\s+(?P<x>[a-z][a-z0-9' -]{1,30}?)\s*\?\s*$")
STOP = {'how', 'long', 'do', 'does', 'did', 'i', 'you', 'we', 'it', 'is', 'are', 'what', 'which', 'should', 'can', 'could', 'would', 'for', 'to', 'the', 'a',
        'an', 'of', 'in', 'on', 'at', 'be', 'my', 'your', 'much', 'many', 'many', 'there', 'that', 'this', 'with', 'out', 'get', 'make', 'cook', 'cooked',
        'boil', 'bake', 'take', 'temperature', 'time', 'best', 'good', 'way', 'from', 'into', 'by', 'and', 'or', 'me', 'need', 'use', 'have', 'has', 'go'}


def rewrites(messages):
    """Candidate full questions for an elliptical follow-up, most likely first; [] when it isn't one."""
    if not messages or messages[-1].get('role') != 'user':
        return []
    m = ELLIPSIS.match(messages[-1].get('content', ''))
    if not m:
        return []
    users = _users(messages)[:-1]
    prev = next((u for u in reversed(users[-2:]) if u.strip().endswith('?')), None)
    if not prev:
        return []
    x = m['x'].strip()
    words = re.findall(r"[A-Za-z']+|[^A-Za-z']+", prev)
    idx = [i for i, w in enumerate(words) if re.match(r"[A-Za-z']+$", w) and w.lower() not in STOP and len(w) > 2]
    out_ = []
    # replace the last content word first ("What temperature should chicken be cooked to?" -> pork), then the others
    for i in sorted(idx, key=lambda i: -i):
        out_.append(''.join(words[:i] + [x] + words[i + 1:]))
    # modifiers go in front of the noun ("boil an egg" + "soft boiled" -> "boil a soft boiled egg")
    if re.search(r"(?i)\b(?:boiled|fried|poached|scrambled|soft|hard|raw|frozen|fresh|dried|large|small|whole|brown|white|sweet|cold|hot|red|green)\b", x):
        for i in sorted(idx, key=lambda i: -i):
            pre = ''.join(words[:i])
            pre = re.sub(r"(?i)\ban\s*$", 'a ', pre)
            out_.append(pre + x + ' ' + ''.join(words[i:]))
    return out_[:6]


def rewrite_ok(answer, x, prev_answer):
    """A rewrite counts as answered when the reply is not weak, not the earlier reply again, and is about the new thing."""
    text = str(answer.get('response', ''))
    route = str(answer.get('route', ''))
    if not text or LOOSE.search(route) or re.search(r'web-single|web-closest|web-wikipedia|threads|corpus|open-retrieval', route):
        return False
    if prev_answer and text[:80] == prev_answer[:80]:
        return False
    head = re.findall(r"[a-z]+", x.lower())
    return any(h in text.lower() for h in head if len(h) > 2)


SYNONYM = {'soft': 'runny', 'runny': 'soft', 'medium': 'jammy', 'jammy': 'medium', 'hard': 'hard'}


def pointer(x, prev_answer):
    """The same answer came back for the rewrite: point to the sentence of the earlier answer that covers the new thing."""
    toks = [t for t in re.findall(r"[a-z]+", x.lower()) if len(t) > 2]
    toks += [SYNONYM[t] for t in toks if t in SYNONYM]
    parts = re.split(r"(?<=[.;:])\s+|,\s+(?=(?:\d|about|and)\b)", prev_answer)
    for part in parts:
        if any(re.search(rf"(?i)\b{re.escape(t)}", part) for t in toks if t not in ('boiled', 'cooked', 'baked')):
            return f"That's in my answer just above: {part.strip().rstrip('.')}."
    return None


# ------------------------------------------------------------------------------------------------- safe cooking temperatures
TEMPS = [(r"chicken|turkey|duck|poultry|goose", "Poultry (chicken, turkey, duck)", "74 C (165 F)", "in the thickest part, with no pink and clear juices"),
         (r"mince|minced|ground (?:beef|pork|meat)|burgers?|sausages?|meatballs", "Mince, burgers and sausages", "71 C (160 F)", "all the way through"),
         (r"pork|ham|gammon", "Pork (chops, roasts, tenderloin)", "63 C (145 F)", "then rest for 3 minutes; it can be slightly pink in the middle"),
         (r"beef|steak|lamb|veal", "Whole cuts of beef, lamb or veal (steaks, roasts)", "63 C (145 F) for medium-rare, then rest 3 minutes",
          "rare steak is a matter of taste and generally safe for whole cuts, because bacteria are on the surface, which gets seared"),
         (r"fish|salmon|cod|tuna|seafood", "Fish", "63 C (145 F)", "or until it flakes easily and is opaque"),
         (r"leftovers?|reheat", "Reheated leftovers", "74 C (165 F)", "steaming hot all the way through, and only reheat once"),
         (r"egg dish|quiche|casserole", "Egg dishes and casseroles", "71 to 74 C (160 to 165 F)", "in the centre")]
TEMP_Q = re.compile(r"(?i)\bwhat (?:temperature|temp|internal temperature) (?:should|does|do|must|is)\b.{0,40}\b(?:cooked|done|safe|reach|be)\b|\b(?:safe|internal) (?:cooking )?temperature (?:for|of)\b|\bhow (?:hot|well) (?:should|does) .{0,30}(?:be cooked|cook)")


def cook_temp(text):
    if not TEMP_Q.search(text):
        return None
    for pat, name, temp, note in TEMPS:
        if re.search(rf"(?i)\b(?:{pat})\b", text):
            return out(f"**{name}: {temp}** internal temperature, {note}. A cheap probe thermometer in the thickest part is the most reliable check. "
                       "(These are the US food-safety guidelines; the UK advises cooking pork, poultry and mince until steaming hot with no pink.)", ROUTE, f'temp {name}')
    return None


# ------------------------------------------------------------------------------------------------- cooking times (6 December 2026)
# "How long do I boil broccoli?", "How do I cook quinoa properly?": the usual method, time and how to tell it is done.
# Oven temperatures are for a conventional oven; a fan oven runs about 20 °C lower.
TIMES = [
    (r"brown rice", 'Brown rice', 'rinse, then simmer covered in about 2 parts water for 25-30 minutes and rest 5 minutes off the heat'),
    (r"(?:white |basmati |jasmine |long[- ]grain )?rice", 'White rice',
     'rinse, then simmer covered in 1½ parts water for 10-12 minutes, and rest 5 minutes off the heat with the lid on; fluff with a fork'),
    (r"pasta|spaghetti|penne|fusilli|macaroni", 'Pasta',
     'in plenty of well-salted boiling water for the time on the packet, usually 8-12 minutes for dried and 2-4 for fresh; taste a minute early'),
    (r"poached eggs?", 'Poached egg', 'into barely simmering water for 3 minutes, then lift out with a slotted spoon'),
    (r"(?:boiled |hard[- ]boiled |soft[- ]boiled )?eggs?|an egg", 'Boiled egg',
     'lower into boiling water: 6 minutes for a runny yolk, 7-8 for jammy, 9-10 for hard; then cool in cold water to stop it cooking'),
    (r"jacket potato(?:es)?|baked potato(?:es)?", 'Jacket potato',
     'prick, rub with oil and salt, bake at 200 °C for 60-75 minutes until the skin is crisp and a knife slides in easily '
     '(or microwave 8-10 minutes, then 15 minutes in the oven)'),
    (r"sweet potato(?:es)?", 'Sweet potato', 'boil chunks for 10-15 minutes until soft, roast 2 cm cubes at 200 °C for 25-30 minutes, or bake whole for 45-60 minutes'),
    (r"new potato(?:es)?|potato(?:es)?", 'Potatoes',
     'start in cold salted water, bring to the boil and simmer 15-20 minutes (chunks) until a knife goes in easily; roast par-boiled chunks at 200 °C for 40-50 minutes'),
    (r"broccoli", 'Broccoli', 'steam florets for 4-5 minutes or boil for 3-4 until just tender and still bright green; roast at 200 °C for 15-20 minutes'),
    (r"cauliflower", 'Cauliflower', 'steam florets for 5-6 minutes, or roast at 200 °C for 25 minutes until browned at the edges'),
    (r"carrots?", 'Carrots', 'boil or steam slices for 6-8 minutes; roast batons at 200 °C for 25-35 minutes'),
    (r"green beans|runner beans", 'Green beans', 'boil or steam for 4-5 minutes until tender but still with a bite'),
    (r"(?:frozen )?peas", 'Peas', 'frozen peas need 2-3 minutes in boiling water'),
    (r"corn on the cob|sweetcorn cobs?|corn", 'Corn on the cob', 'boil for 5-7 minutes, or grill for 10-12 minutes, turning'),
    (r"asparagus", 'Asparagus', 'snap off the woody ends; steam or boil 3-4 minutes, or roast at 200 °C for 10-12 minutes'),
    (r"brussels sprouts?|sprouts", 'Brussels sprouts', 'boil or steam for 6-8 minutes, or halve and roast at 200 °C for 20-25 minutes'),
    (r"cabbage", 'Cabbage', 'shred and steam or boil for 5-7 minutes, or stir-fry for 3-4'),
    (r"spinach", 'Spinach', 'wilt in a pan with a splash of water for 1-2 minutes'),
    (r"mushrooms?", 'Mushrooms', 'fry in a hot pan for 5-7 minutes without crowding, until browned'),
    (r"courgettes?|zucchini", 'Courgette', 'fry slices for 4-5 minutes, or roast at 200 °C for 15-20 minutes'),
    (r"butternut squash|squash", 'Butternut squash', 'roast 3 cm cubes at 200 °C for 30-40 minutes'),
    (r"beetroot|beets", 'Beetroot', 'boil whole for 30-60 minutes depending on size, or wrap in foil and roast at 200 °C for 45-60 minutes'),
    (r"quinoa", 'Quinoa', 'rinse, then simmer in 2 parts water for about 15 minutes until the water is absorbed; rest 5 minutes covered'),
    (r"couscous", 'Couscous', 'pour over an equal volume of boiling stock or water, cover for 5 minutes, then fluff with a fork'),
    (r"bulgur|bulghur", 'Bulgur wheat', 'simmer in 2 parts water for 10-15 minutes, then rest covered'),
    (r"red lentils", 'Red lentils', 'simmer for 15-20 minutes until soft and breaking down'),
    (r"(?:green |brown |puy )?lentils", 'Green or brown lentils', 'rinse and simmer for 20-30 minutes until tender but holding their shape'),
    (r"oats|porridge|oatmeal", 'Porridge', '1 part oats to 2 parts milk or water, simmer 4-5 minutes, stirring'),
    (r"noodles", 'Noodles', 'egg noodles 3-5 minutes in boiling water; rice noodles soak in just-boiled water for 5-8 minutes'),
    (r"gnocchi", 'Gnocchi', 'boil until they float, about 2-3 minutes, or pan-fry for 6-8 minutes until golden'),
    (r"whole chicken|roast chicken", 'Whole chicken',
     'roast at 190 °C for 20 minutes per 500 g plus 20 minutes, until the juices run clear (74 °C in the thickest part); rest 15 minutes'),
    (r"chicken thighs?", 'Chicken thighs', 'roast at 200 °C for 30-40 minutes (bone in) until 74 °C inside'),
    (r"chicken breasts?|chicken", 'Chicken breast',
     'pan-fry over a medium heat for 6-8 minutes a side, or bake at 200 °C for 20-25 minutes, until no pink remains (74 °C inside); rest 5 minutes'),
    (r"salmon", 'Salmon', 'bake at 200 °C for 12-15 minutes, or pan-fry skin side down for 4 minutes then 2-3 on the other side, until it flakes'),
    (r"cod|haddock|white fish|fish fillets?", 'White fish', 'bake at 200 °C for 10-12 minutes, or pan-fry 3-4 minutes a side, until it flakes'),
    (r"prawns?|shrimp", 'Prawns', 'raw prawns need 2-3 minutes in a hot pan, just until pink all over'),
    (r"mussels", 'Mussels', 'steam with a splash of wine or water, lid on, for 4-5 minutes until open; throw away any that stay shut'),
    (r"steaks?", 'Steak (2-3 cm thick)', 'in a very hot pan: about 2 minutes a side for rare, 3-4 for medium, 5-6 for well done; rest for 5 minutes'),
    (r"pork chops?", 'Pork chops', 'pan-fry 4-5 minutes a side until 63 °C inside, then rest 3 minutes'),
    (r"lamb chops?", 'Lamb chops', 'pan-fry or grill 3-4 minutes a side for pink, then rest'),
    (r"sausages?", 'Sausages', 'pan-fry over a medium heat for 12-15 minutes, turning, or bake at 200 °C for 20-25 minutes, until no pink'),
    (r"bacon", 'Bacon', 'fry 3-4 minutes a side, or bake on a tray at 200 °C for 12-15 minutes'),
    (r"mince|minced beef|ground beef", 'Mince', 'brown in a hot pan for 8-10 minutes, breaking it up, until no pink remains'),
    (r"tofu", 'Tofu', 'press out the water, cut into cubes and fry for 8-10 minutes, or bake at 200 °C for 25 minutes, turning once'),
]
TIME_Q = re.compile(r"(?i)\bhow long (?:do|should|does|to|can) (?:i |you |it )?(?:cook|boil|bake|roast|steam|fry|grill|simmer|poach|take)|"
                    r"\bhow (?:do|should|can) (?:i|you) (?:cook|boil|bake|roast|steam|make)\b|\b(?:best|right) way to (?:cook|boil|roast|steam)\b|"
                    r"\bcooking time\b")


def cook_time(text):
    if not TIME_Q.search(text):
        return None
    m = re.search(r"(?i)\b(?:cook|boil|bake|roast|steam|fry|grill|simmer|poach|make|for)\s+(?:a |an |the |some |my )?(.{2,40}?)"
                  r"(?:\s+(?:properly|for|in|on|until|at)\b|[?.!]|$)", text)
    thing = m.group(1) if m else text
    for pat, name, how in TIMES:
        if re.fullmatch(rf"(?i)(?:{pat})", thing.strip()) or re.search(rf"(?i)\b(?:{pat})\b", thing):
            return out(f"**{name}**: {how}.", ROUTE, f'cook time {name}')
    return None


# ------------------------------------------------------------------------------------------------- screenshots and other device how-tos
SHOTS = [(r"windows|pc|laptop|surface", "On **Windows**: press **Windows + Shift + S** to choose an area (it goes to the clipboard, and a notification lets you save it), "
          "or **PrtScn** for the whole screen. **Windows + PrtScn** saves the whole screen straight to Pictures > Screenshots."),
         (r"mac|macbook|imac|macos", "On a **Mac**: **Command + Shift + 3** for the whole screen, **Command + Shift + 4** to drag an area, "
          "or **Command + Shift + 5** for all the options (including recording). Screenshots save to the desktop by default."),
         (r"iphone|ipad", "On an **iPhone** with Face ID: press the **side button and volume up** together. With a Home button: **side (or top) button and Home**. It appears in Photos."),
         (r"android|samsung|pixel|galaxy", "On most **Android** phones: press **power and volume down** together for a second. Many also let you swipe down with three fingers, or use the screenshot button in quick settings."),
         (r"chromebook", "On a **Chromebook**: **Ctrl + Show windows** (the key with rectangles) for the whole screen, or **Ctrl + Shift + Show windows** for part of it.")]
SHOT_Q = re.compile(r"(?i)\b(?:how (?:do|can|to) (?:i |you )?)?(?:take|make|do|grab|capture) (?:a )?(?:screenshot|screen ?shot|screen grab|print ?screen)\b|\bscreenshot (?:on|in|with)\b")


def screenshot(text):
    if not SHOT_Q.search(text):
        return None
    for pat, ans in SHOTS:
        if re.search(rf"(?i)\b(?:{pat})\b", text):
            return out(ans, ROUTE, 'screenshot')
    return None


def direct(text):
    """Questions answered from this module's own tables, also used for elliptical rewrites."""
    return cups(text) or cook_temp(text) or cook_time(text) or screenshot(text)


# ------------------------------------------------------------------------------------------------- "I don't have any milk." after a recipe
SUBS = {
    'milk': "No problem: use the same amount of **water** with a tablespoon of melted butter or oil added, or any **plant milk** (oat, soy, almond). Thinned **yoghurt** (half yoghurt, half water) also works well and makes them fluffier.",
    'eggs': "Swap each egg for **half a mashed ripe banana**, **3 tablespoons of apple sauce**, or a **flax egg** (1 tablespoon ground flaxseed plus 3 tablespoons water, left 5 minutes). In pancakes, an extra pinch of baking powder helps them rise.",
    'egg': "Swap the egg for **half a mashed ripe banana**, **3 tablespoons of apple sauce**, or a **flax egg** (1 tablespoon ground flaxseed plus 3 tablespoons water, left 5 minutes).",
    'butter': "Use the same amount of **vegetable or sunflower oil** (or slightly less, about three-quarters), or melted coconut oil. For greasing the pan, any oil is fine.",
    'buttermilk': "Make your own: **1 tablespoon of lemon juice or vinegar in a cup of milk**, left 5 to 10 minutes until it thickens slightly.",
    'baking powder': "For each teaspoon of baking powder, use **a quarter teaspoon of bicarbonate of soda plus half a teaspoon of lemon juice or vinegar** (or swap plain flour for self-raising and skip it).",
    'sugar': "Use **honey or maple syrup** (about three-quarters of the amount, and a little less liquid), or leave it out of pancakes entirely and add sweetness on top.",
    'self-raising flour': "Use **plain flour plus 2 teaspoons of baking powder per 150 g** of flour.",
    'cream': "Use **milk with a little melted butter** (about 3 parts milk to 1 part butter) for cooking, or Greek yoghurt or creme fraiche in sauces (add off the heat so it doesn't split).",
    'flour': "For pancakes or thickening, you can use **oats blended into a fine flour**, or **cornflour** for sauces (about half the amount).",
}
NO_HAVE = re.compile(r"(?i)\b(?:i )?(?:don'?t|do not) have (?:any |no |)(?P<x>[a-z -]{3,20}?)\s*[.!]*\s*$|\b(?:i'?m|we'?re) (?:out of|all out of) (?P<x2>[a-z -]{3,20}?)\s*[.!]*\s*$|\bno (?P<x3>[a-z -]{3,20}?) (?:in the house|left|at home)\b|\b(?:what can i use )?instead of (?P<x4>[a-z -]{3,20}?)\s*\??\s*$")


def substitute(messages):
    users = _users(messages)
    if not users:
        return None
    m = NO_HAVE.search(users[-1])
    if not m:
        return None
    x = (m['x'] or m['x2'] or m['x3'] or m['x4']).strip().lower()
    x = re.sub(r"^(?:any|some)\s+", '', x)
    ans = SUBS.get(x) or SUBS.get(x.rstrip('s'))
    if not ans:
        return None
    prev = _prev_assistant(messages)
    if not re.search(rf"(?i)\b{re.escape(x.rstrip('s'))}", prev) and not re.search(r"(?i)ingredients|recipe|bake|cook|pancake|cake|batter|dough", prev + ' '.join(users[-3:])):
        return None
    return out(ans, ROUTE, f'substitute {x}')


# ------------------------------------------------------------------------------------------------- gifts
GIFT_ASK = re.compile(r"(?i)\b(?:gift|present|birthday present|christmas present)s?\b.{0,40}\b(?:for|ideas)\b|\bwhat (?:should|can|could) i (?:get|buy|give)\b|\bgift ideas?\b")
INTERESTS = {
    'gardening': (r"garden|plants|flowers|growing", [("a good pair of gardening gloves and a kneeling pad", 25), ("a seed collection or herb-growing kit", 20),
                                                     ("a quality pair of secateurs (pruners)", 35), ("a personalised plant marker set or engraved trowel", 30),
                                                     ("a beautiful houseplant or rose bush named for the occasion", 30), ("a garden centre gift card", 50),
                                                     ("a ticket to a famous garden or flower show, with a day out together", 60)]),
    'cooking': (r"cook|cooking|baking|kitchen|chef", [("a cookbook by a chef she loves", 25), ("a cooking class for the two of you", 70), ("good-quality olive oils or spices", 30),
                                                      ("a cast-iron pan", 45), ("a personalised wooden chopping board", 35)]),
    'reading': (r"read|reading|books|novels", [("a book by a favourite author plus a nice bookmark", 20), ("a cosy reading blanket and a candle", 40),
                                              ("a bookshop gift card", 30), ("an e-reader", 100), ("a book subscription box", 40)]),
    'music': (r"music|singing|concerts?|piano|guitar", [("concert or show tickets", 80), ("a vinyl record or a record of a favourite album", 25),
                                                        ("good headphones", 60), ("a framed print of a favourite song lyric or gig poster", 30)]),
    'walking': (r"walking|hiking|outdoors|nature", [("a good water bottle and a walking guide for her area", 30), ("comfortable walking socks and a small backpack", 40),
                                                    ("a National Trust or national park membership", 60), ("a guided walk or day trip together", 50)]),
    'tea_coffee': (r"tea|coffee", [("a selection of speciality teas or coffees", 25), ("a lovely mug and a tin of good tea or coffee", 20),
                                   ("an afternoon tea out together", 60), ("a cafetiere or teapot set", 35)]),
    'crafts': (r"knit|knitting|sewing|crafts?|painting|drawing|art", [("quality yarn or art supplies", 30), ("a workshop or class", 60), ("a beautiful sketchbook and pens", 25)]),
}
BUDGET = re.compile(r"(?i)\b(?:under|below|less than|up to|max(?:imum)?|around|about|no more than|budget (?:of|is)?)\s*[£$€]?\s?(?P<n>\d{1,4})\b|[£$€]\s?(?P<n2>\d{1,4})\b")


FAVOUR = re.compile(r"(?i)\b(?:who|that)\s+(?:kindly\s+|has\s+|have\s+|had\s+|always\s+)?\w+(?:ed|ht|ok|ve|nt|d)\b"
                    r"[^.?!]*?\b(?:my|me|us|our)\b[^.?!,]*")


def gifts(messages):
    users = _users(messages)[-4:]
    if not any(GIFT_ASK.search(u) for u in users):
        return None
    # what the person did for me ("a neighbour who watered my plants", "who helped us move") is a favour to thank,
    # not something they love: leave those clauses out when reading their interests
    users = [FAVOUR.sub(' ', u) for u in users]
    last = users[-1]
    interest = next((k for k, (p, _) in INTERESTS.items() if any(re.search(rf"(?i)\b(?:{p})", u) for u in users)), None)
    b = None
    for u in users:
        m = BUDGET.search(u)
        if m:
            b = int(m['n'] or m['n2'])
    new_info = (interest and re.search(rf"(?i)\b(?:{INTERESTS[interest][0]})", last)) or BUDGET.search(last)
    if not interest or not new_info:
        return None
    items = [(t, p) for t, p in INTERESTS[interest][1] if b is None or p <= b]
    if not items:
        return None
    told = ' '.join(users)
    occ = re.search(r"(?i)\b(\d{2})(?:th|st|nd|rd)\b", told)
    # the person the gift is for, so the list says "a chef he loves" for a dad, not "she"
    if re.search(r"(?i)\b(?:dad|father|brother|son|husband|boyfriend|grand(?:dad|pa|father)|uncle|nephew|he|him|his)\b", told):
        sub, pos = 'he', 'his'
    elif re.search(r"(?i)\b(?:mum|mom|mother|sister|daughter|wife|girlfriend|grand(?:ma|mother|mum)|nan|aunt|niece|she|her)\b", told):
        sub, pos = 'she', 'her'
    else:
        sub, pos = 'they', 'their'
    fit = lambda t: re.sub(r"\bshe loves\b", f"{sub} {'love' if sub == 'they' else 'loves'}", re.sub(r"\bher\b", pos, t))
    want = next((m for u in reversed(users) for m in [re.search(r"(?i)\b(two|three|four|five|[2-5])\b(?=\s+(?:\w+\s+){0,2}"
                                                                   r"(?:ideas?|gifts?|presents?|things|options|suggestions))", u)] if m), None)
    count = {'two': 2, 'three': 3, 'four': 4, 'five': 5}.get(want[1].lower(), None) if want else None
    count = count or (int(want[1]) if want and want[1].isdigit() else 6)
    head = f"For someone who loves {interest.replace('_', ' and ')}" + (f", under {b}" if b else '') + ":\n\n"
    body = '\n'.join(f"- {fit(t[0].upper() + t[1:])} (about {p})" for t, p in items[:count])
    extra = ""
    if occ and int(occ.group(1)) % 10 == 0:
        extra = (f"\n\nFor a {occ.group(1)}th, adding something personal makes any of these special: a card with {occ.group(1)} reasons you love "
                 f"{'him' if sub == 'he' else 'her' if sub == 'she' else 'them'}, or a photo of the two of you together.")
    return out(head + body + extra + "\n\nPrices are rough and vary by shop and country.", ROUTE, f'gifts interest={interest} budget={b}')


# ------------------------------------------------------------------------------------------------- cups to grams
CUP_G = {'flour': 125, 'plain flour': 125, 'all-purpose flour': 125, 'self-raising flour': 125, 'bread flour': 130, 'sugar': 200, 'caster sugar': 200,
         'granulated sugar': 200, 'brown sugar': 220, 'icing sugar': 120, 'powdered sugar': 120, 'butter': 225, 'rice': 185, 'oats': 90, 'rolled oats': 90,
         'cocoa': 85, 'cocoa powder': 85, 'honey': 340, 'milk': 245, 'water': 240, 'chocolate chips': 170, 'ground almonds': 100, 'almond flour': 100}
CUP_Q = re.compile(r"(?i)\bhow (?:many|much) (?:grams?|g)\b(?: of (?P<a>[a-z -]{3,25}?))? (?:is|are|in|make|makes|equals?) (?:a|one|1) cup(?: of (?P<b>[a-z -]{3,25}?))?\s*\??\s*$|"
                   r"\b(?:a|one|1) cup of (?P<c>[a-z -]{3,25}?) (?:is|in|to) (?:how many )?grams?\b")


def cups(text):
    m = CUP_Q.search(text)
    if not m:
        return None
    item = (m['a'] or m['b'] or m['c'] or '').strip().lower()
    g = CUP_G.get(item)
    if not g:
        return None
    return out(f"One US cup of {item} is about **{g} g**, if you spoon it in and level it off (scooping straight from the bag packs it, and can add 20 percent or more). "
               "Cup measures vary a little by country (a US cup is 240 ml, an Australian or UK metric cup 250 ml), so for baking, weighing is the most reliable.",
               ROUTE, f'cups {item}')


# ------------------------------------------------------------------------------------------------- what to cook from what you have
COOK_ASK = re.compile(r"(?i)\bwhat (?:should|can|could|shall) (?:i|we) (?:cook|make|have) (?:for |tonight|for dinner|for lunch|today)|\bdinner ideas?\b|\bwhat to cook\b")
PROTEINS = ['chicken', 'beef', 'mince', 'pork', 'sausages', 'salmon', 'fish', 'prawns', 'shrimp', 'tofu', 'eggs', 'chickpeas', 'lentils', 'beans', 'halloumi', 'cheese']
CARBS = ['rice', 'pasta', 'noodles', 'potatoes', 'tortillas', 'wraps', 'bread', 'couscous', 'quinoa']
VEG = ['peppers', 'pepper', 'onion', 'onions', 'tomatoes', 'spinach', 'broccoli', 'mushrooms', 'courgette', 'zucchini', 'carrots', 'peas', 'sweetcorn', 'corn',
       'garlic', 'cabbage', 'kale', 'aubergine', 'eggplant', 'green beans', 'cauliflower', 'leeks', 'avocado']
DISH = {
    'rice': ("**One-pan {p} and {v} rice** (about 30 minutes)",
             "1. Slice the {p} and {v}; season the {p} with paprika, cumin, salt and pepper.\n2. Brown the {p} in a little oil in a deep pan, then take it out.\n"
             "3. Soften the {v} (and an onion, if you have one) for 5 minutes, add garlic if you have it.\n4. Stir in the rice (about 75 g per person) for a minute, add stock or water "
             "(twice the volume of rice) and a spoon of tomato paste or a chopped tomato.\n5. Put the {p} back on top, cover, and simmer on low for 15 to 18 minutes until the rice is tender.\n"
             "6. Rest 5 minutes with the lid on; finish with lemon, herbs or a spoon of yoghurt."),
    'pasta': ("**{P} and {v} pasta** (about 25 minutes)",
              "1. Boil the pasta in salted water.\n2. Meanwhile, cook the {p} in a pan with oil until done, add the {v} and garlic, and soften for 5 minutes.\n"
              "3. Add a tin of tomatoes or a splash of cream and simmer briefly.\n4. Toss with the drained pasta and a little pasta water; finish with cheese and black pepper."),
    'noodles': ("**{P} and {v} stir-fry with noodles** (about 20 minutes)",
                "1. Cook the noodles and drain.\n2. Stir-fry the {p} on high heat until cooked, then the {v} for 2 to 3 minutes.\n"
                "3. Add soy sauce, a little honey or sugar, garlic and ginger if you have them.\n4. Toss in the noodles and serve straight away."),
    'potatoes': ("**{P} and {v} tray bake** (about 45 minutes)",
                 "1. Heat the oven to 200 C (180 C fan).\n2. Cut the potatoes into chunks and roast with oil and salt for 15 minutes.\n"
                 "3. Add the {p} and {v}, season, and roast another 25 to 30 minutes until everything is cooked and golden."),
    'tortillas': ("**{P} fajitas** (about 20 minutes)",
                  "1. Slice the {p} and {v} into strips.\n2. Toss with paprika, cumin, garlic, salt and a squeeze of lime.\n3. Fry on high heat until the {p} is cooked and the {v} is charred.\n"
                  "4. Pile into warm tortillas with whatever you have: cheese, yoghurt, salsa, avocado."),
}
DISH['wraps'] = DISH['tortillas']


def cook(messages):
    users = _users(messages)[-3:]
    if not any(COOK_ASK.search(u) for u in users):
        return None
    last = users[-1].lower()
    have = lambda lst: [w for w in lst if re.search(rf"\b{w}\b", last)]
    p, c, v = have(PROTEINS), have(CARBS), have(VEG)
    if not (p or c) or not re.search(r"(?i)\b(?:i have|i've got|we have|there'?s|got|left|in the fridge|only)\b|,", last):
        return None
    carb = c[0] if c and c[0] in DISH else 'rice' if not c else None
    if not carb:
        return None
    prot = p[0] if p else 'chickpeas'
    veg = v[0] if v else 'vegetables'
    veg = 'peppers' if veg == 'pepper' else veg
    title, steps = DISH[carb]
    fill = dict(p=prot, P=prot.capitalize(), v=veg)
    return out(f"With {', '.join(p + c + v)}, I'd make {title.format(**fill)}:\n\n{steps.format(**fill)}\n\nWant something quicker, or a different style (spicy, creamy, Asian)?",
               ROUTE, f'cook {prot}/{carb}/{veg}')


# ------------------------------------------------------------------------------------------------- which language is easier
FSI = {'spanish': (1, 'phonetic spelling, simple pronunciation and lots of shared vocabulary'), 'italian': (1, 'phonetic spelling and shared vocabulary'),
       'portuguese': (1, 'shared vocabulary, though the nasal sounds take practice'), 'french': (1, 'lots of shared vocabulary, but tricky spelling and pronunciation'),
       'dutch': (1, 'very close to English'), 'swedish': (1, 'close to English grammar'), 'norwegian': (1, 'close to English'), 'danish': (1, 'close to English, hard pronunciation'),
       'german': (2, 'related to English, but with cases and three genders'), 'indonesian': (2, 'simple grammar'), 'swahili': (2, 'regular grammar'),
       'russian': (3, 'a new alphabet and six cases'), 'hebrew': (3, 'a new alphabet written without most vowels'), 'greek': (3, 'a new alphabet'),
       'polish': (3, 'seven cases'), 'turkish': (3, 'very different grammar, but regular'), 'hindi': (3, 'a new script'),
       'arabic': (4, 'a new script and many dialects'), 'mandarin': (4, 'tones and thousands of characters'), 'chinese': (4, 'tones and thousands of characters'),
       'japanese': (4, 'three writing systems'), 'korean': (4, 'very different grammar, though the alphabet is easy')}
WEEKS = {1: '24 to 30 weeks', 2: 'about 36 weeks', 3: 'about 44 weeks', 4: 'about 88 weeks'}
EASIER_Q = re.compile(r"(?i)\b(?:which|what)(?: one|(?: language)?)? (?:is|would be|'s) (?:easier|harder|quicker|faster|more useful|better)\b|\b(?:easier|harder) to learn\b")


def languages(messages):
    users = _users(messages)[-3:]
    if not EASIER_Q.search(users[-1]):
        return None
    found = []
    for u in users:
        for lang in FSI:
            if re.search(rf"(?i)\b{lang}\b", u) and lang not in found:
                found.append(lang)
    if len(found) < 2:
        return None
    a, b = found[:2]
    ca, cb = FSI[a][0], FSI[b][0]
    A, B = a.capitalize(), b.capitalize()
    if 'useful' in users[-1].lower():
        return None
    if ca == cb:
        lead = (f"For an English speaker they're in the same difficulty group: the US Foreign Service Institute estimates {WEEKS[ca]} of full-time study for either. "
                f"{A}: {FSI[a][1]}. {B}: {FSI[b][1]}.")
        if {a, b} == {'spanish', 'french'}:
            lead += (" Most learners find **Spanish a bit easier to start**, because it's spelled the way it sounds and the pronunciation is simpler; "
                     "French takes longer to understand when spoken.")
    else:
        easy, hard = (a, b) if ca < cb else (b, a)
        lead = (f"For an English speaker, **{easy.capitalize()} is easier**: the US Foreign Service Institute puts it at {WEEKS[FSI[easy][0]]} of full-time study, "
                f"against {WEEKS[FSI[hard][0]]} for {hard.capitalize()}. {easy.capitalize()}: {FSI[easy][1]}. {hard.capitalize()}: {FSI[hard][1]}.")
    return out(lead + "\n\nThe bigger factor is motivation: pick the one you'll use or enjoy more (travel, family, films, work), and you'll stick with it.", ROUTE, f'languages {a}/{b}')


# ------------------------------------------------------------------------------------------------- films that follow taste and age
FILMS = {
    'funny': [("Paddington 2", 2017, "warm, clever and properly funny for any age"), ("The Grand Budapest Hotel", 2014, "a stylish, quick-witted caper"),
              ("Knives Out", 2019, "a twisty whodunnit with lots of laughs"), ("Game Night", 2018, "a games night that turns into a real crime"),
              ("Bridesmaids", 2011, "a messy, very funny wedding comedy"), ("The Nice Guys", 2016, "two mismatched detectives in 1970s LA"),
              ("Hunt for the Wilderpeople", 2016, "a boy and his foster uncle on the run in the New Zealand bush"), ("Groundhog Day", 1993, "the classic time-loop comedy")],
    'feelgood': [("Paddington 2", 2017, "pure comfort"), ("The Secret Life of Walter Mitty", 2013, "a daydreamer's real adventure"), ("Chef", 2014, "food truck, father and son, good music"),
                 ("Little Miss Sunshine", 2006, "a chaotic family road trip"), ("About Time", 2013, "a gentle time-travel love story")],
    'thriller': [("Knives Out", 2019, "a twisty whodunnit"), ("Gone Girl", 2014, "a marriage under the microscope"), ("Prisoners", 2013, "a tense search for two missing girls"),
                 ("Parasite", 2019, "clever, tense and darkly funny"), ("Searching", 2018, "a missing-daughter mystery told on screens")],
    'scifi': [("Arrival", 2016, "a thoughtful first-contact story"), ("The Martian", 2015, "stranded on Mars, solving problems with humour"), ("Interstellar", 2014, "a big, emotional space epic"),
              ("Everything Everywhere All at Once", 2022, "wildly inventive and surprisingly moving")],
    'romance': [("About Time", 2013, "time travel and family"), ("Crazy Rich Asians", 2018, "glossy and fun"), ("La La Land", 2016, "a musical about dreams and love"), ("Before Sunrise", 1995, "two strangers, one night in Vienna")],
    'family': [("Paddington 2", 2017, "for everyone"), ("Coco", 2017, "music and family, a real tearjerker"), ("Inside Out", 2015, "emotions as characters"), ("Spider-Man: Into the Spider-Verse", 2018, "brilliant animation")],
}
FILM_ASK = re.compile(r"(?i)\b(?:good |a |any )?(?:film|movie)s?\b.{0,30}\b(?:recommend|suggest|watch|for)\b|\b(?:recommend|suggest) (?:a |some |me a )?(?:good )?(?:film|movie)s?\b|\bwhat (?:film|movie) should (?:i|we) watch\b|\bgood (?:film|movie)\b")
FILM_GENRE = [('funny', r"funny|comedy|comedies|laugh|light|silly"), ('feelgood', r"feel.?good|uplifting|cosy|cozy|comfort"), ('thriller', r"thriller|tense|suspense|mystery|crime"),
              ('scifi', r"sci.?fi|science fiction|space"), ('romance', r"romance|romantic|love story|romcom"), ('family', r"family|kids|children|animated|animation")]
RECENT = re.compile(r"(?i)\bnot (?:too |very |that )?old\b|\brecent\b|\bnew(?:er)?\b|\bmodern\b|\blast (?:few|ten|10) years\b")


def films(messages):
    users = _users(messages)[-4:]
    if not any(FILM_ASK.search(u) for u in users):
        return None
    last = users[-1]
    genres = [g for g, p in FILM_GENRE if any(re.search(rf"(?i)\b(?:{p})", u) for u in users)]
    recent = any(RECENT.search(u) for u in users)
    if not (any(re.search(rf"(?i)\b(?:{p})", last) for _, p in FILM_GENRE) or RECENT.search(last)):
        return None
    picks = []
    for g in genres or ['feelgood', 'funny']:
        for f in FILMS[g]:
            if (not recent or f[1] >= 2010) and f not in picks:
                picks.append(f)
    if not picks:
        return None
    head = "Some " + ("recent " if recent else "") + (f"{' and '.join(genres[:2])} " if genres else "") + "films for a cosy evening:\n\n"
    head = head.replace('funny ', 'funny ').replace('feelgood', 'feel-good').replace('scifi', 'sci-fi')
    body = '\n'.join(f"- **{t}** ({y}): {line}." for t, y, line in picks[:5])
    return out(head + body + "\n\nWant something more like a film you already love?", ROUTE, f"films {','.join(genres)} recent={recent}")


# ------------------------------------------------------------------------------------------------- city breaks that follow taste and budget
CITIES = [  # (city, interests, cost 1 cheap .. 3 pricey, one line)
    ("Lisbon", {'food', 'history', 'views', 'nightlife'}, 2, "pastel de nata, seafood, old trams and hilltop viewpoints"),
    ("Porto", {'food', 'wine', 'history', 'views'}, 1, "port cellars, tiled churches and great-value food by the river"),
    ("Krakow", {'history', 'food', 'nightlife'}, 1, "a beautiful old town, Wawel Castle, pierogi, and very good value"),
    ("Budapest", {'history', 'food', 'spas', 'nightlife'}, 1, "thermal baths, grand architecture, goulash and ruin bars"),
    ("Prague", {'history', 'beer', 'architecture'}, 1, "a fairy-tale old town, castle and cheap, excellent beer"),
    ("Seville", {'history', 'food', 'culture'}, 2, "the Alcazar, tapas bars and flamenco"),
    ("Bologna", {'food', 'history'}, 2, "Italy's food capital: fresh pasta, mortadella and medieval towers"),
    ("Valencia", {'food', 'beach', 'architecture'}, 2, "the home of paella, a beach and the futuristic City of Arts and Sciences"),
    ("Rome", {'history', 'food', 'art'}, 3, "unbeatable ancient history and food, but pricier and busier"),
    ("Vienna", {'history', 'music', 'cafes', 'art'}, 3, "palaces, coffee houses and concerts"),
    ("Athens", {'history', 'food'}, 2, "the Acropolis, ancient sites and excellent, affordable Greek food"),
    ("Edinburgh", {'history', 'whisky', 'views'}, 3, "a castle, the Royal Mile and great walks, but hotels are pricey"),
]
CITY_ASK = re.compile(r"(?i)\b(?:city break|weekend (?:away|break|trip|getaway)|short break|long weekend)\b.{0,40}\b(?:europe|suggest|recommend|where|ideas?)\b|\b(?:suggest|recommend) (?:a |some )?(?:weekend |)(?:city break|city|cities|weekend away)\b")


def city_break(messages):
    users = _users(messages)[-4:]
    if not any(CITY_ASK.search(u) for u in users):
        return None
    joined = ' '.join(users).lower()
    likes = {w for w in ('food', 'history', 'art', 'nightlife', 'beach', 'architecture', 'music', 'wine', 'beer', 'views', 'spas') if re.search(rf"\b{w}\b", joined)}
    cheap = bool(re.search(r"not (?:too |very |that )?(?:expensive|pricey|dear)|cheap|budget|affordable|inexpensive|good value|low cost", joined))
    last = users[-1].lower()
    if len(users) < 2 and not likes:
        return None
    if not (likes & set(re.findall(r"[a-z]+", last)) or re.search(r"expensive|pricey|cheap|budget|affordable|value", last)):
        return None
    scored = sorted(CITIES, key=lambda c: (-(len(c[1] & likes)), c[2] if cheap else 0))
    picks = [c for c in scored if (not cheap or c[2] <= 2) and (not likes or c[1] & likes)][:4]
    if not picks:
        return None
    head = "For a weekend " + (f"with {' and '.join(sorted(likes))}" if likes else "city break") + (" that won't break the bank" if cheap else "") + ":\n\n"
    body = '\n'.join(f"- **{c}**: {line}." for c, _, _, line in picks)
    tail = ("\n\nFor the best value: fly midweek or book early, stay in the old town or a well-connected neighbourhood, and eat where locals eat, away from the main squares."
            if cheap else "\n\nWant me to suggest a two-day plan for one of them?")
    return out(head + body + tail, ROUTE, f"city-break likes={','.join(sorted(likes))} cheap={cheap}")


# ------------------------------------------------------------------------------------------------- CAEL's own music taste, asked about
MUSIC = {'jazz': ("Mostly classic jazz from the 1950s and 60s: relaxed, melodic, a bit of improvisation. Some favourites:\n\n- **Kind of Blue**, Miles Davis (1959): the most-loved jazz album, calm and beautiful.\n"
                  "- **Time Out**, Dave Brubeck Quartet (1959): playful rhythms, including 'Take Five'.\n- **Ella and Louis**, Ella Fitzgerald and Louis Armstrong (1956): warm, joyful duets.\n"
                  "- **Moanin'**, Art Blakey and the Jazz Messengers (1958): energetic and bluesy.\n- **A Love Supreme**, John Coltrane (1965): deeper and spiritual, for when you're ready.\n\n"
                  "Kind of Blue is the perfect place to start. What do you usually listen to?")}
KIND_Q = re.compile(r"(?i)^\s*(?:what kind|which kind|what sort|what type|which type|what genre|like what|such as)\b.{0,20}\??\s*$|^\s*any (?:recommendations|suggestions|favourites|favorites)\s*\??\s*$")


def music(messages):
    users = _users(messages)
    if not users or not KIND_Q.match(users[-1]):
        return None
    said = ' '.join(m.get('content', '') for m in messages[:-1] if m.get('role') == 'assistant')
    for genre, ans in MUSIC.items():
        if re.search(rf"(?i)\bespecially {genre}\b|\bi (?:love|like|enjoy) {genre}\b", said):
            if ans[:60] in said:
                return out("Start with **Kind of Blue** by Miles Davis: if you like it, try Bill Evans' 'Waltz for Debby' and Chet Baker's 'Chet Baker Sings' next.", ROUTE, f'music {genre} more')
            return out(ans, ROUTE, f'music {genre}')
    return None


# ------------------------------------------------------------------------------------------------- "Why?" after a balanced opinion
WHY = re.compile(r"(?i)^\s*(?:why|why\?|why's that|why is that|how come|what makes you say that|why do you think (?:so|that))\s*\??\s*$")


def why(messages):
    if not WHY.match(_users(messages)[-1] if _users(messages) else ''):
        return None
    prev = _prev_assistant(messages)
    pro = re.search(r"(?i)(?:benefits|pros|upsides?|at its best|the good side)[^:]*:\s*(?P<x>[^.]+)\.", prev)
    con = re.search(r"(?i)(?:costs|cons|downsides?|at its worst|the catch|risks)[^:]*:\s*(?P<x>[^.]+)\.", prev)
    take = re.search(r"(?i)(?:my take|on balance|overall|i think|i'd say)[:,]?\s*(?P<x>[^.]+)\.", prev)
    fav = re.match(r"(?P<x>[A-Z][^.:]{1,40}),? I think: (?P<r>[^.]+)\.", prev.strip())
    if fav and not (pro and con):
        # "Autumn, I think: the colours, the crisp air, and ..." -> the reasons, said as reasons
        r = fav['r'].strip()
        return out(f"Mostly because of {r[0].lower() + r[1:]}. {fav['x'].strip().rstrip(',')} just feels like a fresh start to me, with cosy evenings and good walks. "
                   "What about you: which season do you like best, and why?" if re.search(r"(?i)autumn|spring|summer|winter", fav['x'])
                   else f"Mostly because of {r[0].lower() + r[1:]}. What about you?", ROUTE, 'why-favourite')
    if not (pro and con and take):
        return None
    return out(f"Because both sides are real, and they pull in different directions. On one side: {pro['x'].strip()}. On the other: {con['x'].strip()}. "
               f"A mix keeps most of the first and avoids the worst of the second, which is why I'd say {take['x'].strip()[0].lower() + take['x'].strip()[1:]}. "
               "If you tell me about your own situation, I can weigh it for you.", ROUTE, 'why-opinion')


def reply(messages, route=''):
    if not messages or messages[-1].get('role') != 'user':
        return None
    text = messages[-1].get('content', '').strip()
    if not text or len(text) > 200 or CRISIS.search(text) or LIMITS.search(text):
        return None
    if HEAVY.search(' '.join(_users(messages)[-3:])):
        return None
    # exact table lookups (screenshots, cooking temperatures, cups to grams) are precise enough to win over any reply
    # that did not come from a strong exact skill
    exact = direct(text)
    if exact and not re.search(r'chess|astro|math|arith|python|code|calc|helper/', route or ''):
        return exact
    if not LOOSE.search(route or '') and not re.search(r'dialogue-opinion|persona', route or ''):
        return None
    for f in (lambda: direct(text), lambda: substitute(messages), lambda: films(messages), lambda: city_break(messages), lambda: music(messages), lambda: gifts(messages), lambda: cook(messages), lambda: languages(messages), lambda: why(messages)):
        r = f()
        if r:
            return r
    return None
