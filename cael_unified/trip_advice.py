"""Advice for a trip: "Any tips for Japan in spring?", "How should I plan a road trip in Scotland?",
"What do I need to know before a safari in Kenya?".

The request is read into facets: the kind of trip (camping, skiing, a cruise, a road trip, a city break ...), the
season or weather it names, who is going (children, work) and how (a long flight, a bike). Each facet has a few
points written in our own words; the answer takes the points for every facet the request names, adds the planning
steps that hold for any trip, and names the place only to say what to check for it. No facts about a particular
country are asserted: where the place matters (entry rules, local customs, prices), the answer says to check it.
Authored rules; no model.
"""
import re

ASK = re.compile(
    r"(?i)^\s*(?:(?:ok|okay|so|and|hey|hi)[,!\s]+)*(?:"
    r"(?:any|some|got any|give me some|what are (?:some|your|the best)|do you have any)\s+(?:good\s+|top\s+|useful\s+|practical\s+)?(?:tips|advice|suggestions)\s+(?:for|on|about)\s+(?P<a>.+?)|"
    r"how (?:should|do|can|would) (?:i|we) (?:best\s+)?(?:plan|prepare for|organi[sz]e|get ready for)\s+(?P<b>.+?)|"
    r"what (?:do|should) (?:i|we) (?:need to )?know (?:before|about) (?:going (?:to|on)\s+|visiting\s+|a trip to\s+)?(?P<c>.+?)|"
    r"(?:help me )?plan(?:ning)?\s+(?P<d>(?:a|an|my|our)\s+.+?)|"
    r"(?:tips|advice) for\s+(?P<e>.+?)"
    r")\s*[?.!]*$")
TRIP = re.compile(r"(?i)\b(?:trip|holiday|vacation|break|getaway|weekend|tour|journey|flight|cruise|safari|camping|ski\w*|hik\w*|travel\w*|"
                  r"visit\w*|road ?trip|backpack\w*|honeymoon|festival|beach|city|abroad|interrail\w*|staycation)\b|"
                  r"\bin (?:the rainy season|the dry season|monsoon|[A-Z][a-z]+)\b|"   # a season alone is no trip ("a window that sticks in winter")
                  r"\b(?:to|in) [A-Z][a-z]+|^[A-Z][a-z]+(?: [A-Z][a-z]+)?\b")
NOT_TRIP = re.compile(r"(?i)\b(?:wedding speech|presentation|exam|interview|meeting|party|budget|diet|workout|garden|project|essay|"
                      r"business plan|retirement|pension|move house|moving house|renovation|baby shower|birthday party|"
                      r"sticks?|sticking|stuck|broken|leak\w*|fix\w*|repair\w*|clean\w*|mould\w*|damp)\b")

FACETS = [
    ('camp', r"\bcamp\w*|\btent\b", [
        "Practise pitching the tent at home once, and arrive with a couple of hours of daylight to spare.",
        "Warmth comes from below: take a sleeping mat as well as a bag rated for the night temperatures.",
        "Check the forecast the day before and pick a pitch on slightly raised ground, away from where water collects."]),
    ('ski', r"\bski\w*|snowboard\w*", [
        "Book lessons for the first mornings if you're new or rusty; group lessons fill up in school holidays.",
        "Hire boots and skis in the resort so you can swap them if the boots hurt; take a helmet.",
        "Check that your travel insurance covers winter sports, including mountain rescue."]),
    ('road', r"\broad ?trip|\bdriv\w*|\bby car\b|\bcamper ?van|\bmotorhome", [
        "Plan a loop with a base every two or three nights and keep driving to three or four hours a day.",
        "Check the driving rules there (licence, side of the road, tolls, low-emission zones) and that your insurance covers the hire car.",
        "Download offline maps, and fill up before long empty stretches."]),
    ('cruise', r"\bcruise", [
        "Pick the cabin position with care if you get seasick: low and in the middle of the ship moves least.",
        "Arrive in the departure port the day before, so a delayed flight can't make you miss the ship.",
        "Check what's included (drinks, tips, excursions); booking shore trips yourself is often cheaper."]),
    ('safari', r"\bsafari", [
        "Ask your doctor or a travel clinic about vaccines and malaria tablets at least six weeks before you go.",
        "Pack neutral colours, layers for cold early mornings, binoculars and a soft bag that fits small planes.",
        "Use a licensed operator and follow the guide's rules about leaving the vehicle."]),
    ('hike', r"\bhik\w*|\btrek\w*|\bwalking (?:trip|holiday)", [
        "Plan stages within your fitness, and start early so you finish well before dark.",
        "Wear in your boots before the trip and carry layers, waterproofs, water and a map that works offline.",
        "Tell someone your route, and turn back if the weather turns."]),
    ('beach', r"\bbeach|seaside|island|\bresort\b", [
        "Use high-factor sun cream and reapply after swimming; stay in the shade around midday.",
        "Swim where there are lifeguards, and check the flag colours before going in.",
        "Keep valuables in a dry bag or in the hotel safe rather than on the sand."]),
    ('city', r"\bcity break|\bweekend in\b|\bsightseeing|\bmuseum", [
        "Pick two or three things you most want to see and book timed tickets for them; leave the rest loose.",
        "Stay somewhere central or near good public transport, and walk between nearby sights.",
        "Look up a travel card or city pass, and check which museums close on Mondays or Tuesdays."]),
    ('kids', r"\bwith (?:the |my |our )?(?:kids|children|a toddler|a baby|the family)|\bfamily (?:trip|holiday)", [
        "Plan one main thing per day with breaks, playgrounds and snacks between; children tire long before the plan does.",
        "Book family rooms or an apartment with a kitchen, and check lifts and step-free access if you'll have a buggy.",
        "Carry a small bag of snacks, wipes, plasters and something to do in queues, and agree a meeting point in busy places."]),
    ('business', r"\bbusiness trip|\bwork trip|\bconference|\bfor work\b", [
        "Stay near where your meetings are, and keep a copy of the agenda, addresses and contacts offline.",
        "Pack a crease-free outfit, chargers and a plug adapter in hand luggage.",
        "Keep receipts as you go (a photo of each is enough) so the expense claim is easy."]),
    ('bike', r"\bby bike|\bcycl\w*|\bbike (?:trip|tour)", [
        "Learn the local cycling rules and hand signals, and use the bike lanes.",
        "Lock the frame and front wheel to something fixed every time, even for a few minutes.",
        "Hire a bike with gears and lights if there are hills or you'll ride after dark."]),
    ('festival', r"\bfestival", [
        "Arrive early to get a good spot for your tent, and mark it with something easy to spot.",
        "Take earplugs, wellies, a poncho and a power bank; keep cash and phone in a zipped pocket.",
        "Drink water between drinks and agree a meeting point in case phones die."]),
    ('flight', r"\blong[- ]haul|\blong flight|\bflight to\b", [
        "Drink water, move around the cabin every hour or two, and do ankle circles in your seat.",
        "On arrival, get outside in daylight and go to bed at local time to beat jet lag faster.",
        "Keep medicines, a change of clothes and chargers in hand luggage."]),
    ('winter', r"\bin winter|\bwinter (?:trip|holiday|break)|\bat christmas|\bsnow\b|\biceland in winter", [
        "Daylight can be short: plan outdoor sights for the middle of the day.",
        "Pack warm layers, a hat, gloves and shoes with grip for ice.",
        "Allow for delays from snow or ice, and book popular festive events early."]),
    ('summer', r"\bin summer|\bsummer (?:trip|holiday)|\bheat\b", [
        "Plan outdoor sightseeing for the morning and evening and rest in the hottest hours.",
        "Carry water, a hat and sun cream; light, loose clothes help in the heat.",
        "Book ahead: summer is high season in many places, so prices and crowds peak."]),
    ('spring', r"\bin spring|\bspring (?:trip|holiday)|\bblossom", [
        "Weather can change quickly: pack layers and a light waterproof.",
        "If you're going for blossom or flowers, check the forecast for the bloom week and book early; it's a popular time."]),
    ('autumn', r"\bin (?:the )?(?:autumn|fall)\b|\bautumn (?:trip|holiday)", [
        "Days get shorter and cooler: pack layers and plan outdoor time in daylight.",
        "Autumn colours peak for a short window; check local reports before fixing dates."]),
    ('rain', r"\brainy season|\bmonsoon|\bwet season", [
        "Expect heavy showers rather than all-day rain in many places: plan indoor options for the afternoons.",
        "Pack a light waterproof, quick-dry clothes and insect repellent.",
        "Check whether islands, boats or roads you need close or run less often in this season."]),
]
GENERAL = [
    "Check your passport's expiry date and the entry or visa rules for {place} well before you book.",
    "Get travel insurance as soon as you book, so cancellations are covered too.",
    "Book the things that sell out (flights, places to stay, popular tickets) first, and keep a free day or two in the plan.",
    "Let your bank know you're travelling, and carry one backup card and a little local cash.",
]


def _place(topic):
    m = re.search(r"\b(?:to|in|around|across|through|visiting) ((?:the )?[A-Z][a-zA-Z]+(?: [A-Z][a-zA-Z]+)?)", topic)
    if m and m[1].lower() not in ('spring', 'summer', 'autumn', 'winter', 'christmas', 'the'):
        return m[1]
    m = re.match(r"((?:the )?[A-Z][a-zA-Z]+(?: [A-Z][a-zA-Z]+)?)\b", topic)
    return m[1] if m and m[1] not in ('I', 'My', 'Our', 'A', 'An', 'The') else None


REGIONS = {'europe', 'asia', 'africa', 'south america', 'north america', 'scandinavia', 'the balkans', 'the caribbean', 'new york',
           'california', 'florida', 'scotland', 'wales', 'england', 'ireland', 'bali', 'tuscany', 'provence', 'the alps', 'barcelona',
           'venice', 'florence', 'milan', 'munich', 'kyoto', 'osaka', 'sydney', 'melbourne', 'los angeles', 'san francisco',
           'chicago', 'las vegas', 'hawaii', 'dubai', 'istanbul', 'marrakech', 'cape town', 'rio', 'toronto', 'vancouver',
           'edinburgh', 'cornwall', 'the lake district', 'crete', 'sicily', 'sardinia', 'mallorca', 'majorca', 'ibiza', 'tenerife',
           'the canaries', 'porto', 'seville', 'krakow', 'prague', 'budapest', 'vienna', 'berlin', 'copenhagen', 'stockholm'}


def _known_place(place):
    from .world_facts_more import CAPITALS
    p = place.lower()
    return p in REGIONS or p in CAPITALS or p in {c.lower() for c in CAPITALS.values()}


def answer(text):
    """A list of tips for the trip asked about, or None when the request isn't about a trip."""
    q = ' '.join((text or '').split())
    m = ASK.match(q)
    if not m:
        return None
    topic = next(g for g in m.groups() if g)
    if len(topic.split()) > 12 or NOT_TRIP.search(topic) or not TRIP.search(topic):
        return None
    facets = [(name, points) for name, rx, points in FACETS if re.search(rx, topic, re.I)]
    place = _place(topic)
    if not facets and not (place and (_known_place(place) or re.search(r"(?i)\b(?:trip|holiday|vacation|visit\w*|travel\w*)\b", topic))):
        return None                                   # "tips for the weekend", "tips for Python": not clearly a trip
    lines = []
    for _, points in facets[:3]:
        lines.extend(points[:3] if len(facets) == 1 else points[:2])
    general = [g.format(place=place or 'where you are going') for g in GENERAL]
    if any(n in ('camp', 'hike', 'festival') for n, _ in facets) and not re.search(r"\babroad\b", topic) and \
            (not place or re.match(r"(?i)(?:wales|scotland|england|ireland|cornwall|the lake district|the peak district|devon|yorkshire)$", place)):
        general = general[1:2] + ["Book the site or permits early in school holidays, and check the cancellation terms."]
    lines.extend(general[:4 if len(lines) < 4 else 2])
    title = topic.rstrip(' ?.!')
    head = f"Here's what helps with {title}:" if not re.match(r"(?i)how", q) else f"Here's how to plan {title}:"
    body = '\n'.join(f'- {s}' for s in lines)
    tail = f"\n\nFor {place}, also check local customs, opening times and any travel advice from your government before you go." if place else ''
    return f"{head}\n\n{body}{tail}"


def reply(text):
    got = answer(text)
    if not got:
        return None
    return dict(route='chat/trip-advice', response=got, sources=[],
                details='Trip advice: points for each kind of trip, season and company the request names, plus planning steps '
                        'that hold for any trip (trip_advice.py, authored rules; nothing asserted about the place itself).')
