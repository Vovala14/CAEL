"""Dialogue layer (0.4.6 round 5, 2026-11-30): keeps track of what the conversation is about. Non-neural.

Probe 7 (general conversation, 61 turns) showed the weakest area left: personal statements got a flat "Got it: you
just started running.", the short replies that follow ("Mostly Italian food.", "Tokyo and Kyoto.", "For 8 people.")
got "Oh, tokyo and Kyoto? Tell me more about it!", and the vague follow-up questions ("What should I try next?",
"How do I get faster?", "What should I not miss?", "Any suggestions?", "What can I say to him?") were refused because
they mean nothing without the topic. Open questions ("Is money important for happiness?", "Why do people
procrastinate?") were refused or sent to the wrong advice template.

How it works:
- statement(): a personal statement is matched to a topic frame (chat_kb5.TOPICS: cooking, running, an instrument,
  a trip to a named place, a new pet, a wedding, an interview, ...). The reply acknowledges it with something specific
  and asks the one question that matters for that topic.
- thread(): the active topic is the newest topic statement in the last three user turns. A short reply to our question
  fills a slot ("Mostly Italian food." -> italian); a vague question is classified into an intent (next, improve,
  tips, miss, howlong, questions, say, help, safe, whatdo) and answered from the topic's advice for that intent and the
  slots filled so far ("What should I try next?" after Italian -> Italian dishes in order of difficulty).
- likes(): "I like cats." / "Do you?" / "Why?"; opinion(): balanced answers to common open questions and their
  "But I miss my colleagues." follow-ups; misc(): "Can we talk?", "Wow, tell me more." after a fun fact.
Each part stays silent unless the message clearly fits; crisis language is always left to the support routes.
"""
import re
import zlib

from . import chat_kb5 as K
from . import chat_kb3 as K3
from . import chat_kb4 as K4
from . import chat_kb6 as K6      # side effect: more topics in chat_kb5.TOPICS
from . import chat_tasks as T

out = T.out
if not getattr(K, '_kb6_merged', False):
    K.OPINIONS.extend(K6.OPINIONS)
    K._kb6_merged = True

CRISIS = re.compile(r"(?i)\b(?:suicid|kill (?:myself|me)|end (?:it all|my life)|self[- ]harm|hurt myself|want to die|don'?t want to (?:live|be here)|abus(?:e|ed|ive)|rape|assault)")
HEAVY = re.compile(r"(?i)\b(?:passed away|died|funeral|failed|divorc|cancer|miscarr|depress|panic attack|grief|grieving)\b")
# the user limits the reply ("don't give me advice", "just listen", "no questions"): other routes honour that
LIMITS = re.compile(r"(?i)\b(?:don'?t|do not|please don'?t|no need to|without)\s+(?:give|giving|ask|asking|offer|want|need|try|trying|suggest|tell|fix|lecture)\b|\bno (?:advice|questions|tips|suggestions)\b|\bjust (?:listen|vent|need to vent|want to vent)\b|\bonly (?:listen|reply|answer|say)\b")
GUEST = re.compile(r"(?i)\bwedding to (?:go to|attend)\b|\b(?:invited|going|go) to (?:a|my \w+'?s?|a friend'?s|the) wedding\b|\battend(?:ing)? (?:a|the) wedding\b|\bas a guest\b")
STATEMENT = re.compile(r"(?i)^\s*(?:(?:so|well|guess what|hey|hi|ok|okay|oh|yay|good news)[,!.]?\s+)*(?:i|i'm|im|i've|my|we|we're|we've|our|just)\b")
EXTRA = K6.EXTRA_INTENTS + [('miss', r"where should (?:we|i) (?:go|visit|stay|start)|which (?:cities|places|towns) should (?:we|i)|what should (?:we|i) see|any (?:must-sees|highlights)"),
                             ('whatdo', r"what else (?:can|could|should) (?:i|we) do"),('improve', r"how (?:do|can) i (?:get|become|feel) more \w+"),
                            ('why', r"\bwhy\?\s*$")]
INTENTS = [(name, re.compile(rf"(?i)(?:{pat})" if pat.startswith(('^', '\\b', '(?:^')) else rf"(?i)\b(?:{pat})")) for name, pat in EXTRA + K.INTENTS]
WEEKDAYS = r'monday|tuesday|wednesday|thursday|friday|saturday|sunday|january|february|march|april|may|june|july|august|september|october|november|december'
NUM_WORDS = {'two': '2', 'three': '3', 'four': '4', 'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9', 'ten': '10', 'twelve': '12'}

OFFERS = {
    'cooking': "Would you like some ideas for what to cook next?",
    'running': "Would you like a few tips for getting faster?",
    'instrument': "Would you like a few practice tips, or some pieces to aim for?",
    'language': "Would you like a few tips that work well?",
    'fitness': "Would you like a simple plan to start with?",
    'healthy_eating': "Would you like a few simple swaps to start with?",
    'reading_more': "Would you like a few titles?",
    'moved': "Would you like a few ideas for meeting people and settling in?",
    'new_job': "Would you like a few tips for the first weeks?",
    'quit_job': "Would it help to think it through step by step?",
    'interview': "Would you like to go through the questions they're likely to ask?",
    'exam': "Would you like a quick plan for the days you have left?",
    'wedding': "Would you like a few tips for the day?",
    'relative_wedding': "Would you like a few tips?",
    'engaged': "Would you like a few planning pointers for later?",
    'house': "Would you like a few first-home tips?",
    'school': "Would you like a few tips for the first day?",
    'new_pet': "Would you like a few tips for the first weeks?",
    'pet_sick': "Would you like to go through what to look out for?",
    'travel': "Would you like a list of things not to miss?",
    'concert': "Have a brilliant time!",
    'quit_smoking': "Would you like a few things that help with cravings?",
    'lost_item': "Would you like a quick checklist of what to do?",
    'car_broke': "Would you like a quick checklist of what to do?",
    'friend_moving': "Would you like some ideas for staying close at a distance?",
    'friend_hard_time': "Would you like some ideas for how to help?",
    'tattoo': "Would you like a few first-tattoo tips?",
    'stuck': "Would it help to try a couple of small exercises for working out what you want?",
    'work_stress': "Would it help to plan what you could say to him?",
    'dinner_party': "Any dietary needs I should plan around?",
    'plant': "How often do you water it?",
}
# a slot that should be answered with advice straight away (the reply would otherwise just be another question)
DIRECT = {('dinner_party', 'vegan'): 'tips:vegan', ('dinner_party', 'vegetarian'): 'tips:vegan', ('plant', 'overwater'): 'care'}

BOOK_NOTES = {
    'dune': "Dune is a great one to start. The first 100 pages throw a lot of names and terms at you (there's a glossary at the back), but once Paul and his mother reach Arrakis it really takes off.",
    '1984': "1984 is a powerful read: unsettling, and it feels more relevant every decade.",
    'the hobbit': "The Hobbit is a lovely read: lighter and funnier than The Lord of the Rings.",
    'the lord of the rings': "The Lord of the Rings is a real journey. If the early chapters feel slow, it picks up once the Fellowship forms.",
    'harry potter': "Harry Potter is such a fun read, and the books get darker and richer as they go.",
    'pride and prejudice': "Pride and Prejudice is sharper and funnier than people expect.",
    'the great gatsby': "The Great Gatsby is short but beautifully written; a lot of it is in the sentences.",
    'sapiens': "Sapiens is full of big ideas that change how you see history. It's best read with a bit of healthy scepticism.",
    'project hail mary': "Project Hail Mary is so much fun: a science puzzle and a friendship story at once.",
    'the martian': "The Martian is great: funny, nerdy and tense.",
    'to kill a mockingbird': "To Kill a Mockingbird is a classic for good reason: warm, funny and morally serious.",
    'the alchemist': "The Alchemist is short and simple, and people either find it profound or too neat.",
}
FILM_NOTES = {
    'interstellar': "Interstellar is a big one: the docking scene, the music and the time-dilation planet stay with you. The science was advised by physicist Kip Thorne, who later won a Nobel Prize, and the black hole images were based on real equations.",
    'inception': "Inception is so clever: a heist film inside a dream inside a dream.",
    'the matrix': "The Matrix still holds up: it changed action films for a decade.",
    'the godfather': "The Godfather is a masterpiece: every scene is doing three things at once.",
    'titanic': "Titanic is a huge film: the romance and the disaster both still work.",
    'parasite': "Parasite is brilliant: funny, then tense, then devastating.",
    'oppenheimer': "Oppenheimer is intense: three hours that feel like a thriller.",
    'spirited away': "Spirited Away is one of my favourites: it feels like a dream that makes complete sense.",
    'the shawshank redemption': "The Shawshank Redemption is a classic: patience and hope as a story.",
    'dune': "Dune is spectacular on a big screen, and part two is even better.",
    'avatar': "Avatar is a visual spectacle: it was made for the biggest screen you can find.",
    'barbie': "Barbie is funnier and smarter than people expected.",
}


# ============================================================================================= helpers

class _Vars(dict):
    def __missing__(self, key):
        return ''


def _fmt(s, v):
    return s.format_map(_Vars(v)) if s else s


def _users(messages):
    return [m.get('content', '') for m in messages if m.get('role') == 'user']


def _prev_assistant(messages):
    for m in reversed(messages[:-1]):
        if m.get('role') == 'assistant':
            return m.get('content', '')
    return ''


def _place(raw, text):
    """A travel destination from the statement: a known place, or a capitalised name."""
    if not raw:
        return None
    words = raw.split()
    known = lambda s: s.lower() in K.DESTINATIONS or s.lower() in K.COUNTRIES or any(re.fullmatch(p[0], s.lower()) for p in list(K.DESTINATIONS.values()) + list(K.COUNTRIES.values()))
    for n in (len(words), 1):
        cand = ' '.join(words[:n])
        if known(cand):
            return cand
    kept = []
    for w in words:
        if not w[:1].isupper() or re.fullmatch(WEEKDAYS, w.lower()) or w in ('I', 'The', 'A', 'An'):
            break
        kept.append(w)
    return ' '.join(kept) or None


def _topic_of(text):
    """(topic name, vars) when the message is a personal statement about a known topic."""
    if len(text) > 200 or not STATEMENT.match(text) or text.rstrip().endswith('?') or CRISIS.search(text) or HEAVY.search(text):
        return None
    names = [n for n in K.TOPICS if n != 'travel'] + ['travel']
    for name in names:
        m = re.search(K.TOPICS[name]['match'], text, re.I)
        if not m:
            continue
        v = {k: x for k, x in m.groupdict().items() if x}
        if name == 'travel':
            place = _place(v.get('x') or v.get('x2') or v.get('x3'), text)
            if not place:
                continue
            v = {'x': place}
        if 'x' in v:
            v['x'] = v['x'].strip()
            v['X'] = v['x'][:1].upper() + v['x'][1:]
        return name, v
    return None


def _active(messages):
    """The newest topic statement in the last three earlier user turns: (name, vars, later user turns)."""
    users = _users(messages)[:-1]
    for back in range(1, min(3, len(users)) + 1):
        tp = _topic_of(users[-back])
        if tp:
            return tp[0], tp[1], users[len(users) - back:]      # the statement itself can fill a slot too
    return None


def _slots(name, texts, v):
    """Slots filled by the user's turns since the statement, oldest first; named groups go into v."""
    found = []
    for t in texts:
        for slot, pat, _ in K.TOPICS[name].get('slots', []):
            m = re.search(rf"(?i)\b(?:{pat})", t)
            if m and slot not in found:
                found.append(slot)
                for k, x in m.groupdict().items():
                    if x:
                        v[k] = NUM_WORDS.get(x.lower(), x)
    if name == 'travel':
        for t in texts:
            for city, (pat, _, _) in K.DESTINATIONS.items():
                if re.search(rf'(?i)\b(?:{pat})\b', t) and 'city:' + city not in found:
                    found.append('city:' + city)
    return found


def _offer(name):
    t = K.TOPICS[name]
    return t['offer'] if 'offer' in t else OFFERS.get(name, '')


def _intent(text, name=None):
    if len(text.split()) > 14:
        return None
    for iname, pat in (K.TOPICS[name].get('intents', []) if name else []):
        if re.search(pat, text, re.I):
            return iname
    for name, rx in INTENTS:
        if rx.search(text):
            return name
    return None


def _we_asked(name, v, prev):
    t = K.TOPICS[name]
    asks = [_fmt(t['ask'], v), _fmt(_offer(name), v), "How long are you going for"]
    return any(a and a[:40] in prev for a in asks)


# ============================================================================================= topic advice

def _travel_cities(v, slots):
    cities = [s.split(':', 1)[1] for s in slots if s.startswith('city:')]
    place = v.get('x', '').lower()
    if place in K.DESTINATIONS and place not in cities:
        cities.insert(0, place)
    country = next((c for c, (p, _, _, _) in K.COUNTRIES.items() if re.fullmatch(p, place)), None)
    if not cities and country:
        cities = list(K.COUNTRIES[country][2])
    return cities, country


def _advice(name, intent, v, slots):
    t = K.TOPICS[name]
    if name == 'travel':
        if intent not in ('miss', 'tips', 'next', 'whatdo', 'start'):
            return None
        cities, country = _travel_cities(v, slots)
        if not cities and not country:
            return None
        parts = []
        for c in cities[:3]:
            parts.append(f"**{c.title()}**\n" + '\n'.join('- ' + x for x in K.DESTINATIONS[c][2]))
        if country:
            parts.append('**Practical tips**\n' + '\n'.join('- ' + x for x in K.COUNTRIES[country][3]))
        head = "Here's what I wouldn't miss:" if intent == 'miss' else "A few suggestions:"
        return head + '\n\n' + '\n\n'.join(parts)
    if name == 'plant' and intent in ('whatdo', 'tips', 'help', 'improve'):
        kind = next((s for s in slots if s in K.PLANT_CARE), None)
        return K.PLANT_CARE[kind] + "\n\nIf the roots are brown and mushy when you slide it out of the pot, trim them and repot into fresh, dry-ish soil."
    if name == 'language' and intent == 'phrases':
        lang = v.get('x', '').lower()
        rows = [(en, d[lang]) for en, d in K3.PHRASES.items() if lang in d]
        if not rows:
            return None
        return (f"The {v['X']} phrases worth learning first:\n\n" + '\n'.join(f'- **{en.capitalize()}**: {x}' for en, x in rows) +
                "\n\nAdd a few survival questions too: where is ...?, how much is it?, I would like ..., do you speak English?, "
                "and the numbers 1 to 10. Learning them as whole phrases, out loud, works better than single words.")
    adv = t.get('advice', {})
    keys = [f'{intent}:{s}' for s in reversed(slots)] + [intent]
    if intent in K.TIPS_FALLBACK:
        keys += [f'tips:{s}' for s in reversed(slots)] + ['tips']
    if intent == 'help':
        keys += ['tips']
    # "Any suggestions?" to a topic that has one advice list (retiring: 'time') means that list
    bases = [k for k in adv if ':' not in k]
    if intent in ('tips', 'whatdo', 'help', 'ideas', 'start', 'improve') and len(bases) == 1:
        keys += [f'{bases[0]}:{s}' for s in reversed(slots)] + bases
    for k in keys:
        if k in adv:
            text = adv[k]
            if name == 'interview' and '{specific}' in text:
                role = K.ROLE_ALIAS.get(v.get('v', '').lower(), v.get('v', '').lower())
                qs = K.ROLE_QUESTIONS.get(role)
                if not qs:
                    continue
                v = dict(v, specific='\n'.join('- ' + q for q in qs))
            if name == 'new_pet':
                v = dict(v, litter=', and a litter tray' if v.get('x', '') in ('kitten', 'cat') else '')
            return _fmt(text, v)
    return None


# ============================================================================================= readers

def statement(text, messages):
    tp = _topic_of(text)
    if not tp:
        return None
    name, v = tp
    act = _active(messages)
    if act and act[0] == name:
        return None          # the same topic again: thread() treats it as a reply, not a new statement
    t = K.TOPICS[name]
    if name == 'travel':
        place = v['x'].lower()
        line = next((d[1] for c, d in K.DESTINATIONS.items() if re.fullmatch(d[0], place)), None)
        country = next((c for c, d in K.COUNTRIES.items() if re.fullmatch(d[0], place)), None)
        if country:
            body = f"{v['X']}! How exciting. {K.COUNTRIES[country][1]} {t['ask']}"
        elif line:
            body = f"{v['X']}! How exciting. {line} How long are you going for, and what do you enjoy most when you travel: food, history, nature or city life?"
        else:
            body = f"{v['X']}! How exciting. {t['ask']}"
        return out(body, 'chat/dialogue-topic', f'topic=travel place={v["x"]}')
    if name == 'wedding' and GUEST.search(text):
        return out("Lovely, weddings are some of the best parties there are. Whose wedding is it? " + OFFERS['wedding'], 'chat/dialogue-topic', 'topic=wedding guest')
    return out(f"{_fmt(t['ack'], v)} {_fmt(t['ask'], v)}", 'chat/dialogue-topic', f'topic={name}')


def thread(text, messages):
    if len(text) > 160 or CRISIS.search(text):
        return None
    act = _active(messages)
    if not act:
        return None
    name, v, later = act
    v = dict(v)
    same = _topic_of(text)
    if same and same[0] != name:
        return None
    intent = _intent(text, name)
    slots = _slots(name, later + [text], v)
    t = K.TOPICS[name]
    own = intent in {i for i, _ in t.get('intents', [])}
    if intent and (own or text.rstrip().endswith('?') or re.match(r'(?i)^\s*(?:any|tips|ideas|suggestions|advice)', text)):
        ans = _advice(name, intent, v, slots)
        if ans:
            return out(ans, 'chat/dialogue-advice', f'topic={name} intent={intent} slots={",".join(slots)}')
        return None
    if text.rstrip().endswith('?') or len(text.split()) > 16:
        return None
    prev = _prev_assistant(messages)
    now = _slots(name, [text], dict(v))
    # the reply right after the topic statement fills a slot even when another reader answered the statement
    # ("I want to wake up earlier." -> tips; "I usually go to bed at 1am." is still about waking up earlier)
    right_after = len(later) == 1 and bool(now) and not STATEMENT_NEWS.search(text)
    if not (same or _we_asked(name, v, prev) or right_after):
        return None
    # a short reply to our question: which slot does it fill?
    if name == 'travel':
        cities = [s.split(':', 1)[1] for s in now if s.startswith('city:')]
        if not cities:
            # "We have ten days." / "Just a long weekend." answers how long the trip is
            d = re.search(r"(?i)\b(?P<n>\d{1,2}|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fourteen|a|one) (?P<u>days?|nights?|weeks?)\b|\blong weekend\b|\bweekend\b", text)
            if not d:
                if re.search(r"(?i)\b(?:first time|first trip|never been|first visit)\b", text):
                    place = v.get('x', 'there')
                    return out(f"A first trip to {place} is special! For a first visit, the classic highlights are worth it: they're famous for a reason. "
                               f"How many days do you have? Then I can suggest how to split your time, and what I wouldn't miss.", 'chat/dialogue-slot', 'topic=travel first-time')
                return None
            words = {'a': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10, 'eleven': 11, 'twelve': 12, 'fourteen': 14}
            days = 3 if not d.group('n') else (int(d['n']) if d['n'].isdigit() else words[d['n'].lower()]) * (7 if d['u'].lower().startswith('week') else 1)
            bases = 1 if days <= 4 else 2 if days <= 7 else 3 if days <= 12 else 4
            place = v.get('x', 'there')
            if bases == 1:
                return out(f"{days} days is enough for a good taste: stay in one central base and explore one area a day, so you're not spending your time on transport. "
                           f"Would you like a plan for {place}?", 'chat/dialogue-slot', f'topic=travel days={days}')
            return out(f"{days} days is {'a nice amount of time' if days >= 7 else 'enough for a good taste'}: about {bases} bases without rushing, "
                       f"so you can stay two or three nights in each rather than packing every day. Would you like a suggested route for {place}?",
                       'chat/dialogue-slot', f'topic=travel days={days}')
        lines = ' '.join(K.DESTINATIONS[c][1] for c in cities[:3])
        combo = 'Great combination. ' if len(cities) > 1 else 'Great choice. '
        return out(f"{combo}{lines} How many days do you have? {OFFERS['travel']}", 'chat/dialogue-slot', f'topic=travel slots={",".join(now)}')
    if name == 'stuck' and same and not now:
        ans = _advice(name, 'whatdo', v, slots)
        return out(ans, 'chat/dialogue-advice', 'topic=stuck intent=whatdo') if ans else None
    if not now:
        if same:
            ans = _advice(name, 'whatdo', v, slots) or _advice(name, 'tips', v, slots)
            return out(ans, 'chat/dialogue-advice', f'topic={name} intent=restated') if ans else None
        if len(text.split()) > 8:
            return None
        say = _fmt(t.get('slot_default', ''), v)
        # a cheerful default ("That's great.") never answers a worried or negative reply
        if SLOT_NEG.search(text) and re.match(r"(?i)^(?:that's great|that's a good|great|nice|sounds lovely|lovely|fun|exciting)", say or ''):
            say = ("That's understandable, and more common than you might think." if SLOT_FEEL.search(text)
                   else "Fair enough, that's good to know.")
        return out(f"{say} {_fmt(_offer(name), v)}".strip(), 'chat/dialogue-slot', f'topic={name} slots=')
    slot = now[-1]
    say = next(_fmt(s[2], v) for s in t['slots'] if s[0] == slot)
    say = say[:1].upper() + say[1:]
    direct = DIRECT.get((name, slot)) or t.get('direct', {}).get(slot)
    if direct == 'care':
        kind = next((s for s in slots if s in K.PLANT_CARE), None)
        return out(f"{say} Watering every day keeps the soil soggy, the roots can't breathe and start to rot, and the plant droops and yellows as if it were thirsty.\n\n{K.PLANT_CARE[kind]}\n\nIf the roots are brown and mushy when you slide it out of the pot, trim them and repot into fresh soil.",
                   'chat/dialogue-advice', f'topic=plant slots={",".join(slots)}')
    if direct:
        ans = _advice(name, direct.split(':')[0], v, [direct.split(':')[1]])
        if ans:
            return out(f"{say}\n\n{ans}", 'chat/dialogue-advice', f'topic={name} slots={",".join(slots)}')
    offer = _offer(name)
    if name == 'plant' and any(s == 'overwater' for s in slots):
        offer = ''
    return out(f"{say} {_fmt(offer, v)}".strip(), 'chat/dialogue-slot', f'topic={name} slots={",".join(slots)}')


LIKE_Q = re.compile(r"(?i)^\s*(?:i|we)\s+(?:really\s+|just\s+|absolutely\s+|totally\s+)?(?:like|love|adore|enjoy)\s+(?P<x>[a-z ]{2,30}?)\s*(?:so much|a lot|very much)?\s*[.!]*\s*$")
YOU_Q = re.compile(r"(?i)^\s*(?:do you|and you|what about you|how about you|you\?|you too|do you like (?:it|them|that|those)|same\??|do you as well)\s*[?!.]*\s*$")
WHY_Q = re.compile(r"(?i)^\s*(?:why|why's that|why is that|how come|why do you like (?:it|them|that))\s*[?!.]*\s*$")


def _like_key(x):
    x = x.lower().strip()
    return next((k for k, d in K.LIKES.items() if re.fullmatch(rf'(?:{d[0]})', x)), None)


def likes(text, messages):
    m = LIKE_Q.match(text)
    if m:
        key = _like_key(m['x'])
        if key and not (_active(messages) and _we_asked(_active(messages)[0], _active(messages)[1], _prev_assistant(messages))):
            return out(K.LIKES[key][1], 'chat/dialogue-like', f'like={key}')
        return None
    users = _users(messages)
    if YOU_Q.match(text) and len(users) >= 2:
        pm = LIKE_Q.match(users[-2])
        key = pm and _like_key(pm['x'])
        if key:
            return out(K.LIKES[key][2], 'chat/dialogue-like', f'like={key} persona')
    if WHY_Q.match(text):
        prev = _prev_assistant(messages)
        key = next((k for k, d in K.LIKES.items() if d[2] == prev.strip()), None)
        if key:
            return out(K.LIKES[key][3], 'chat/dialogue-like', f'like={key} why')
    return None


OPINION_FORM = re.compile(r"(?i)^\s*(?:what do you think|what(?:'s| is) your (?:opinion|take|view)|your (?:opinion|thoughts|take)|how do you feel|do you think|are|is|what about)\b")
QUESTION = re.compile(r"(?i)^\s*(?:what|why|how|is|are|should|do|does|can|will|would|am)\b")
NOUN_TOPICS = ('\\b(?:social', '\\bremote', '\\bvideo', '\\b(?:smartphones', '\\bonline', '\\belectric')


def opinion(text, messages):
    low = text.lower().strip()
    if len(low) > 160:
        return None
    if QUESTION.match(low) and (low.endswith('?') or len(low.split()) <= 12):
        for pat, ans, *but in K.OPINIONS:
            if re.search(pat, low) and (not pat.startswith(NOUN_TOPICS) or OPINION_FORM.match(low)):
                return out(ans, 'chat/dialogue-opinion', 'opinion')
        return None
    users = _users(messages)
    if len(users) >= 2 and len(low.split()) <= 20 and not low.endswith('?'):
        plow = users[-2].lower()
        for pat, ans, *but in K.OPINIONS:
            if but and re.search(pat, plow) and QUESTION.match(plow) and re.search(but[0][0], low):
                return out(but[0][1], 'chat/dialogue-opinion', 'opinion followup')
    return None


TALK_Q = re.compile(r"(?i)^\s*(?:can|could|may) (?:we|i) (?:talk|chat)(?: (?:for a (?:bit|minute|second|moment)|to you|with you))?\s*[?.!]*\s*$|^\s*i (?:need|want) (?:to talk|someone to talk to)\s*[.!]*\s*$")
MORE_Q = re.compile(r"(?i)^\s*(?:(?:wow|cool|nice|interesting|amazing|really|whoa|oh|haha|ha)[,!. ]+)?(?:tell me more|more|another(?: one)?|one more|go on|what else|more please)\s*[.!?]*\s*$")
MEDIA_Q = re.compile(r"(?i)^\s*i(?:'m| am| have| just| recently)?\s*(?:just\s+)?(?P<v>started reading|(?:am |'m )?reading|finished(?: reading)?|read|watched|saw|seen)\s+(?P<t>[a-z0-9' :]{2,40}?)\s*(?:last night|yesterday|today|this week|again)?\s*[.!]*\s*$")


def misc(text, messages):
    if TALK_Q.match(text):
        return out("Of course. I'm here and I'm listening. What's on your mind?", 'chat/dialogue-talk')
    if MORE_Q.match(text):
        prev = _prev_assistant(messages)
        if re.match(r"(?i)here(?:'s| is) (?:one|another)", prev):
            facts = [f for _, (_, fs) in K4.FUN_FACTS.items() for f in fs]
            fresh = [f for f in facts if not any(f in m.get('content', '') for m in messages)]
            if fresh:
                return out(f"Here's another one: {fresh[zlib.crc32(text.encode() + str(len(messages)).encode()) % len(fresh)]}", 'chat/dialogue-more')
    m = MEDIA_Q.match(text)
    if m:
        title = re.sub(r"^(?:the book|the film|the movie)\s+", '', m['t'].lower()).strip()
        film = m['v'].lower() in ('watched', 'saw', 'seen')
        notes = FILM_NOTES if film else BOOK_NOTES
        if title in notes:
            ask = "What did you think of it?" if film or 'finished' in m['v'].lower() or m['v'].lower() == 'read' else "How are you finding it so far?"
            return out(f"{notes[title]} {ask}", 'chat/dialogue-media', f'media={title}')
    return None


def persona(text, messages):
    low = text.lower()
    if len(low) > 80:
        return None
    for pat, ans in K6.PERSONA:
        if re.search(pat, low):
            return out(ans, 'chat/dialogue-persona')
    # "What do you like about it?" after CAEL named something it enjoys
    if re.match(r"(?i)^\s*(?:what do you (?:like|love|enjoy) about (?:it|that|them)|why do you (?:like|enjoy) (?:it|that|them))\s*\??\s*$", low):
        prev = _prev_assistant(messages)
        for pat, ans in PERSONA_FOLLOW:
            if re.search(pat, prev, re.I):
                return out(ans, 'chat/dialogue-persona', 'persona follow')
    return None


PERSONA_FOLLOW = [
    (r"enjoy conversations like this", "Every conversation is different: one minute it's someone's bread that won't rise, the next it's a trip to Kyoto or a tricky decision at work. I like the moment a problem gets untangled, and I learn a lot about how people actually live. What about you: what do you do for fun?"),
    (r"chess", "Chess never runs out: every game is a new puzzle, and even simple positions hide surprising ideas."),
    (r"jazz", "Jazz is half composed and half invented on the spot, so every performance is a conversation between the players."),
    (r"spirited away", "It feels like a dream that makes complete sense while you're in it, and it's full of small kind moments."),
]


# ------------------------------------------------------------------------------------------------- generic frames
# Personal news no topic covers still gets a reply that shows it was understood, instead of "Got it: ...".
PROBLEMS = [
    (r"\bmissed (?:my|the) (?:bus|train|flight|tram|ferry|connection)\b", "Oh no, that's such a frustrating start to the day. Did you make it in the end, or are you running late now?"),
    (r"\bburn(?:ed|t) (?:the |my |our )?(?:dinner|food|lunch|toast|rice|pasta|cake|pizza)\b", "Oh no! It happens to everyone. Was it salvageable, or is it a takeaway night? If it's only scorched at the bottom, don't scrape the pan: lift the good part out and the burnt taste usually stays behind."),
    (r"\bspill(?:ed|t) (?:\w+ )?(?:coffee|tea|water|wine|juice|a drink|beer|soda|milk) (?:on|over|into) (?:my |the )?(?:laptop|keyboard|computer|macbook)\b",
     "Act fast:\n\n1. **Switch it off now** (hold the power button) and unplug it. Don't try to save work.\n2. **Turn it upside down** in a tent shape so liquid drains out of the keyboard.\n3. **Blot**, don't wipe, with a lint-free cloth. Remove the battery and anything plugged in if you can.\n4. **Leave it to dry for at least 48 hours** somewhere warm and airy. Rice doesn't help and leaves dust.\n5. **Don't turn it on to test it** before then.\n\nSugary drinks like coffee with sugar or juice leave sticky residue that can corrode the board, so a repair shop cleaning is worth it even if it seems to work. Check if your insurance or warranty covers accidental damage."),
    (r"\b(?:my )?(?:phone|screen|phone screen) (?:is |got )?(?:cracked|smashed|shattered|broke)\b|\bcracked (?:my )?(?:phone|screen)\b",
     "Ugh, that's annoying. A few things to do: put a screen protector or clear tape over the crack so it doesn't spread or cut your fingers, back up your phone today in case it gets worse, and check whether your insurance, phone contract or AppleCare/Samsung Care covers it. An official screen replacement usually costs more than a local repair shop but keeps features like water resistance. Is it still working okay?"),
    (r"\bi (?:have|'ve got|got) (?:a |such a |a bad |a terrible |a splitting )?headache\b|\bmy head (?:hurts|is killing me)\b",
     "Sorry, that's horrible. Things that often help: drink a big glass of water, have something to eat if you've skipped a meal, step away from screens, rest in a dark quiet room, and a cold pack on your forehead or a warm one on your neck. A standard dose of paracetamol or ibuprofen can help if they're safe for you.\n\nGet urgent help if it's sudden and severe ('the worst ever'), or comes with a stiff neck, fever, confusion, weakness, trouble speaking or vision changes, or after a head injury. How long have you had it?"),
    (r"\b(?:i think )?i(?:'m| am) (?:getting|coming down with|feeling) (?:sick|ill|a cold|the flu|unwell)\b|\bi feel (?:sick|ill|unwell|like i'm getting sick)\b",
     "Oh no, sorry you're feeling rough. Rest is the best thing you can do: drink plenty of fluids, sleep as much as you can, eat something simple, and take paracetamol or ibuprofen for aches or fever if they're safe for you. Honey and lemon in warm water helps a sore throat. If you can, stay home so you don't pass it on.\n\nSee a doctor if you have trouble breathing, a high fever that won't come down, or you're not improving after about a week. What symptoms do you have?"),
    (r"\b(?:it(?:'s| is) )?raining (?:again|all day|non-?stop|so much)\b|\bthis weather is (?:awful|terrible|horrible|so bad)\b",
     "Ugh, rain again! Is it spoiling any plans, or is it a good excuse for a cosy day in with a book and something warm to drink?"),
]
GENERIC_PATTERNS = [
    ('start', r"^\s*(?:i|we) (?:just |recently |finally )?(?:started|began|took up|have taken up|joined|signed up for|am learning|'m learning|am getting into|'m getting into)(?: learning)?(?: to)? (?P<o>[a-z][a-z' -]{1,30}?)\s*[.!]*\s*$"),
    ('good', r"\b(?:had|having|have had) (?:a |such a )?(?:really |very |so )?(?:great|good|lovely|amazing|wonderful|fantastic|brilliant|nice) (?:day|week|weekend|time)\b"),
    ('proud', r"\bi(?:'m| am) (?:so |really |very )?proud of myself\b"),
    ('happy', r"^\s*i(?:'m| am) (?:so |really |very |just )?(?:happy|excited|thrilled|over the moon)(?: right now| today| at the moment)?\s*[.!]*\s*$"),
    ('visit', r"^\s*my (?:\w+ )?(?:parents|mom|mum|dad|brother|sister|family|friends?|cousins?|grandparents|in-laws) (?:is|are) (?:visiting|coming (?:over|to visit|to stay|for (?:dinner|lunch|the weekend|christmas)|round))\b"),
    ('plan', r"^\s*(?:i|we)(?:'m| am| are|'re) (?:going|heading|off) (?:to (?:the |a )?)?(?P<o>beach|park|cinema|movies|zoo|museum|pub|gym|festival|party|seaside|countryside|lake|theatre|theater|spa)\b"),
    ('appointment', r"\b(?:i have|i've got|got) (?:a |an |my )?(?:doctor'?s?|dentist'?s?|hospital|medical|gp|vet|eye) (?:appointment|check-?up|visit)\b"),
    ('unheard', r"\b(?:nobody|no one|no-one) (?:listens|cares|understands|notices) (?:to )?(?:me|what i say)\b|\bi feel (?:invisible|ignored|unheard)\b"),
    ('news', r"^\s*(?:guess what|i have (?:some )?(?:news|big news)|i have something to tell you)\s*[?!.]*\s*$"),
    ('advice', r"^\s*(?:i need|can i (?:get|ask for)|could i (?:get|ask for)) (?:some |your )?advice\s*[?!.]*\s*$|^\s*can i ask you something\s*[?!.]*\s*$"),
]
GENERIC_REPLY = {
    'visit': "That's lovely! Do you have anything planned while they're here?",
    'appointment': "I hope it goes smoothly. Is it a routine check-up, or something that's been bothering you?",
}
PLAN_REPLY = {'beach': "Lovely! Fingers crossed for sunshine. Don't forget sun cream, plenty of water and something to read. Who are you going with?"}
DOC_Q = re.compile(r"(?i)^\s*i (?:just |recently )?(?:watched|saw|read|listened to) (?:a |an |this |the )?(?:documentary|article|book|podcast|video|programme|program|show) (?:about|on) (?P<x>[a-z ]{3,30}?)\s*[.!]*\s*$")


def _fact_topic(x):
    x = x.lower().strip()
    for key, (pat, facts) in K4.FUN_FACTS.items():
        if re.fullmatch(rf'(?:{pat})', x):
            return key, facts
    return None


HARD_NEWS = [
    (r"^\s*(?:i(?:'m| am)|we(?:'re| are)) (?:getting (?:a )?divorced?|separating|splitting up)\b|^\s*(?:my (?:wife|husband|partner) and i|we) (?:are|have) (?:getting divorced|separated|split up)\b",
     "I'm really sorry. A divorce is one of the hardest life changes there is, even when it's the right decision: it touches your home, money, routines, and often friendships and family too. It's normal to feel a mix of grief, relief, anger and worry, sometimes all in one day.\n\nHow are you holding up?"),
    (r"^\s*(?:i|we) (?:just )?(?:broke up|split up)\b|^\s*my (?:boyfriend|girlfriend|partner) (?:broke up with me|left me|dumped me)\b|^\s*i got dumped\b",
     "I'm so sorry. Breakups hurt, whoever ended it: you lose a person, a routine and the future you'd pictured. Be gentle with yourself for a while.\n\nDo you want to talk about what happened?"),
]
CHILD_MILESTONE = re.compile(r"(?i)^\s*my (?:little )?(?P<x>son|daughter|kid|child|baby|boy|girl|little one|toddler) (?:just |finally |has )?(?:learned|learnt|learned how|took (?:his|her|their) first|said (?:his|her|their) first|started (?:walking|talking|crawling|reading)|can now|lost (?:his|her|their) first tooth|passed|won|got into|graduated|rode)(?![\w'])")


SLOT_NEG = re.compile(r"(?i)\b(?:don'?t|doesn'?t|didn'?t|can'?t|cannot|won'?t|isn'?t|aren'?t|wasn'?t|never|no one|nobody|not|nothing|though|"
                      r"worried|worry|nervous|scared|hard|tough|difficult|struggl\w*|lost|bored|lonely|sad|stressed|anxious|unsure)\b")
SLOT_FEEL = re.compile(r"(?i)\b(?:worried|worry|nervous|scared|struggl\w*|lost|bored|lonely|sad|stressed|anxious|unsure|doesn'?t know|don'?t know|can'?t)\b")


def generic(text, messages):
    low = text.strip()
    if len(low) <= 140 and not low.endswith('?'):
        for pat, ans in HARD_NEWS:
            if re.search(pat, low, re.I):
                return out(ans, 'chat/dialogue-generic', 'frame=hard-news')
        m = CHILD_MILESTONE.search(low)
        if m and not HEAVY.search(low):
            return out(f"That's a lovely milestone! Those moments are so special. How did your {m['x']} feel about it?", 'chat/dialogue-generic', 'frame=child-milestone')
    if len(low) > 140 or low.endswith('?') and not re.match(r'(?i)^\s*guess what', low) or HEAVY.search(low):
        return None
    for pat, ans in PROBLEMS:
        if re.search(pat, low, re.I) and (STATEMENT.match(low) or re.match(r'(?i)^\s*(?:it|this|ugh)', low)):
            return out(ans, 'chat/dialogue-generic', 'frame=problem')
    m = DOC_Q.match(low)
    if m:
        ft = _fact_topic(m['x'])
        if ft:
            return out(f"Ooh, what a great subject! One of my favourite facts: {ft[1][0][0].lower() + ft[1][0][1:]} What surprised you most?",
                       'chat/dialogue-generic', f'frame=watched topic={ft[0]}')
        return out(f"Ooh, nice. What did you think of it, and what was the most surprising thing you learned about {m['x']}?", 'chat/dialogue-generic', 'frame=watched')
    # a follow-up about the same documentary topic: share another fact
    users = _users(messages)
    if len(users) >= 2:
        pm = DOC_Q.match(users[-2])
        ft = pm and _fact_topic(pm['x'])
        if ft and not low.endswith('?') and len(low.split()) <= 12:
            fresh = [f for f in ft[1] if not any(f[1:30].lower() in x.get('content', '').lower() for x in messages)]
            if fresh:
                return out(f"They really are. Here's another: {fresh[0]}", 'chat/dialogue-generic', f'frame=watched-more topic={ft[0]}')
    for frame, pat in GENERIC_PATTERNS:
        m = re.search(pat, low, re.I)
        if not m:
            continue
        if frame in ('start', 'plan') and not m.groupdict().get('o'):
            continue
        if frame == 'start':
            obj = m['o'].strip()
            if re.match(r"(?:it|this|that|them|him|her|work|today|now|again|crying|to cry|feeling|smoking|drinking|a fight|an argument|over|thinking|to think|to feel|wondering)\b", obj):
                return None
            obj = re.sub(r'^my ', 'your ', obj)
            ack, ask = K6.GENERIC['start']
            return out(f"{ack.format(Obj=obj[:1].upper() + obj[1:])} {ask}", 'chat/dialogue-generic', f'frame=start obj={obj}')
        if frame == 'plan':
            o = m['o'].lower()
            return out(PLAN_REPLY.get(o, f"That sounds fun! Who are you going with?"), 'chat/dialogue-generic', f'frame=plan obj={o}')
        if frame in GENERIC_REPLY:
            return out(GENERIC_REPLY[frame], 'chat/dialogue-generic', f'frame={frame}')
        ack, ask = K6.GENERIC[frame]
        return out(f"{ack} {ask}".strip(), 'chat/dialogue-generic', f'frame={frame}')
    return None


# ------------------------------------------------------------------------------------------------- context join
VAGUE = re.compile(r"(?i)^\s*(?:what|how|is|are|should|can|could|why|where|which|do|does|any)\b.{0,70}\?\s*$")
STANDALONE = re.compile(r"(?i)\b(?:capital|population|president|meaning of|define|definition|translate|weather|what time|how many (?:days|hours|minutes|calories)|who (?:is|was|wrote|invented))\b")


def joined(messages):
    """A vague follow-up rewritten with the statements before it ("I am going camping this weekend. In the mountains.
    What should I bring?"), for the rest of the pipeline to try; None when the question stands on its own."""
    text = messages[-1].get('content', '').strip()
    if not VAGUE.match(text) or len(text.split()) > 12 or STANDALONE.search(text) or CRISIS.search(text):
        return None
    if not (re.search(r"(?i)\b(?:it|that|this|her|him|them|they|she|he|one|there|enough|too late|wrong|next|first)\b", text) or _intent(text)):
        return None
    users = _users(messages)[:-1][-3:]
    ctx = [u.strip() for u in users if u.strip() and not u.strip().endswith('?') and len(u) < 200 and not LIMITS.search(u)]
    if not ctx or not any(STATEMENT.match(u) for u in ctx):
        return None
    ctx = [u if u[-1] in '.!' else u + '.' for u in ctx]
    return ' '.join(ctx + [text])


class early:
    """Runs before the other exact skills: a follow-up inside an active topic thread belongs to this layer, not to a
    general reader ("How do I get more confident?" after joining a choir means singing, not confidence in general)."""
    @staticmethod
    def reply(text, messages):
        if not text or len(text) > 160 or CRISIS.search(text) or LIMITS.search(text):
            return None
        if re.search(r'(?i)\b(?:versus|vs\.?)\b', text):
            ans = opinion(text, messages)      # "cats versus dogs" deserves both sides, not the cats-only small-talk line
            if ans:
                return ans
        if len(messages) < 3:
            return None
        follow = persona(text, messages)
        if follow and 'follow' in follow['details']:
            return follow
        act = _active(messages)
        if act and act[0] in EARLY_SKIP:
            return None
        return thread(text, messages)


EARLY_SKIP = {'pet_sick'}
# a new piece of news is not a reply to the old topic
STATEMENT_NEWS = re.compile(r"(?i)\b(?:guess what|by the way|anyway|also|another thing|on another note)\b")      # chat_tasks3 reads these follow-ups with more detail (a dog not eating vs vomiting)


def reply(text, messages):
    if not text or text.lstrip().startswith('```') or len(text) > 400 or CRISIS.search(text) or LIMITS.search(text):
        return None
    for fn in (opinion, persona, likes, thread, statement, misc, generic):
        ans = fn(text, messages)
        if ans is not None:
            return ans
    return None
