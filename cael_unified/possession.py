"""Who has what now: things moving between people across a conversation ("My sister borrowed my blue scarf." ... "She
gave me back a green one instead." ... "Which scarf do I have now?").

Each user turn is read in order. A thing is a noun phrase with its colour or other describing words ("my blue scarf",
"a green one": "one" stands for the last thing named). Verbs move it:

    to someone else    she borrowed / took / kept / stole X;  I lent / gave / sold / lost X
    to me              she gave (me) back / returned / handed me / lent me X;  I bought / got / found / borrowed X
    back to the owner  she returned it, gave it back (it = the last thing named)

The answer lists what is with me now and where my other things are. Only what was said: no guessing about things
that never moved. No learning: fixed verb lists and the turn order (VM test, 8 December 2026: the story reader
answered "Gave.").
"""
import re

PEOPLE = r"(?:my |our |his |her |the )?(?:sister|brother|mum|mom|dad|mother|father|friend|flatmate|roommate|neighbour|neighbor|" \
         r"partner|wife|husband|boyfriend|girlfriend|son|daughter|cousin|aunt|uncle|colleague|boss|kid|she|he|they|[A-Z][a-z]+)"
DET = r"(?:my|our|your|his|her|their|a|an|the|this|that|some)"
END = r"(?=\s+(?:last|yesterday|today|tonight|this|to|from|back|instead|and|but|for|on|at|in|with|now|again|because|so|ago)\b|\s*[.,!?;]|\s*$)"
NP = rf"(?P<det>{DET}) (?P<words>(?:[a-z-]+ ){{0,3}}?)(?P<head>[a-z]+){END}"
TO_OTHER = re.compile(rf"(?P<who>{PEOPLE}) (?:has |had )?(?:borrowed|took|taken|kept|stole|stolen|has|grabbed) {NP}")
I_GIVE = re.compile(rf"\bI (?:have |had |'ve )?(?:lent|loaned|gave|given|sold|lost|donated) (?:(?P<who>{PEOPLE}) )?{NP}")
TO_ME = re.compile(rf"(?P<who>{PEOPLE}) (?:has |had )?(?:gave|given|handed|returned|brought|sent|lent|bought|got) (?:me )?(?:back )?{NP}")
I_GET = re.compile(rf"\bI (?:have |had |'ve )?(?:bought|got|found|received|borrowed|picked up) {NP}")
IT_BACK = re.compile(rf"(?P<who>{PEOPLE}) (?:gave|has given|handed|brought) (?:it|them) back|(?P<who2>{PEOPLE}) returned (?:it|them)\b")
ASK = re.compile(r"(?i)\b(?:which|what) (?P<head>[a-z]+) (?:do|have) (?:I|we) (?:got|have|own|still have)(?: now| left| at the moment)?\b|"
                 r"\bdo (?:I|we) still have (?:my|our|the) (?P<head2>(?:[a-z]+ ){0,2}[a-z]+)\b")
SKIP = set('one some lot bit few week day time thing way back'.split())


def _key(words, head, last):
    head = last if head in ('one', 'ones') and last else head
    return (tuple(w for w in words.split() if w not in ('own', 'other')), head)


def _name(key):
    words, head = key
    return ' '.join(words + (head,))


def _who(text):
    w = re.sub(r"^(?:my|our) ", 'your ', text.strip(), flags=re.I)
    if w[:1].islower() and not re.match(r"(?:your|his|her|the|someone)\b", w):
        w = 'your ' + w                                # "sister" was said as "My sister"
    return w


def track(turns):
    """{thing key: (holder, mine)} after all the turns; holder 'me' or a person."""
    held, last, last_key, person = {}, None, None, None
    for turn in turns:
        for sentence in re.split(r'(?<=[.!?])\s+', turn):
            s = sentence.strip()
            events = []
            for rx, to_me in ((TO_OTHER, False), (I_GIVE, False), (TO_ME, True), (I_GET, True)):
                for m in rx.finditer(s):
                    if m.group('head') in SKIP and m.group('head') not in ('one',):
                        continue
                    events.append((m.start(), m, to_me))
            for _, m, to_me in sorted(events, key=lambda e: e[0]):
                who = (m.group('who') or '').strip() if 'who' in m.re.groupindex else ''
                if who.lower() in ('she', 'he', 'they') and person:
                    who = person
                elif who:
                    person = who
                key = _key(m.group('words'), m.group('head'), last)
                mine = m.group('det').lower() in ('my', 'our') or held.get(key, (None, False))[1]
                held[key] = ('me' if to_me else (who or 'someone else'), mine)
                last, last_key = key[1], key
            back = IT_BACK.search(s)
            if back and last_key:
                held[last_key] = ('me', held[last_key][1])
    return held


def reply(messages):
    """The answer to "Which X do I have now?" from the things that moved in the conversation, or None."""
    users = [m.get('content', '') for m in messages if isinstance(m, dict) and m.get('role') == 'user']
    if not users:
        return None
    ask = ASK.search(users[-1])
    if not ask:
        return None
    asked = (ask.group('head') or ask.group('head2') or '').split()[-1].lower()
    held = track(users[:-1] + [users[-1][:ask.start()]])
    things = {k: v for k, v in held.items() if k[1] == asked or k[1].rstrip('s') == asked.rstrip('s')}
    if not things:
        return None
    with_me = [_name(k) for k, (h, _) in things.items() if h == 'me']
    away = [(_name(k), h) for k, (h, mine) in things.items() if h != 'me' and mine]
    if not with_me and not away:
        return None
    parts = []
    if with_me:
        parts.append(f"You have the {' and the '.join(with_me)}.")
    else:
        parts.append(f"From what you said, you don't have a {asked} with you now.")
    for name, holder in away:
        parts.append(f"Your {name} is still with {_who(holder)}.")
    return dict(response=' '.join(parts), route='chat/possession', sources=[],
                details='things tracked across turns by who borrowed, gave and returned them')
