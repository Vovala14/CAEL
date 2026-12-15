"""Track electrical smoke observations by source, with explicit temporal updates."""
import json
import re
from functools import lru_cache
from pathlib import Path

_SOURCE = r'(?P<kind>socket|outlet|receptacle|power\s+strip|extension\s+cord)'
_LOCATION = (r'(?:\s+(?:in|at|by|behind|under|near|beside|next to)\s+(?:the\s+)?'
             r'(?P<where>(?:(?!\b(?:is|are|was|were|has|had|started|stopped|still|again|smok\w*|emit\w*|'
             r'giv\w*|back|no|keeps?|and|the|all[- ]clear|safe|after|confirm\w*|clear\w*|inspect\w*)\b)[\w-]+(?:[ \t]+|(?=[.!?,;]|$))){1,7}))?')
_ROOM = r'(?:(?P<room>kitchen|garage|bedroom|bathroom|laundry room|basement|hallway|living room|upstairs|downstairs)\s+)?'
_DEVICE = re.compile(rf'\b{_ROOM}(?:(?:wall|power|electrical)\s+)?{_SOURCE}\b{_LOCATION}', re.I)
_SUBJECT_SMOKE = re.compile(
    r'\bsmoke\b(?!\s+(?:detector|alarm|sensor)\b).{0,65}?\b(?:from|out of|around)\b|\b(?:smoke (?:is|has come) back|smoke again|'
    r'smoke (?:is )?(?:coming|curling|seeping|drifting|billowing|escaping) again)\b', re.I)
_PREDICATE = re.compile(r'\b(?:smoking|smokes|(?:started|began) to smoke|(?:emit\w*|giv\w* off|gave off|put\w* out)\s+(?:[\w-]+\s+){0,6}?smoke)\b', re.I)
_HISTORICAL = re.compile(r'\b(?:yesterday|earlier|previously|last (?:night|week|month)|used to|had been|'
                         r'was smoking|was emitting|smoke was|there was smoke|this morning)\b', re.I)
_FRESH = re.compile(r'\b(?:now|again|still|back|right now|just started|continues)\b', re.I)
# Smoke said to be there right now, with no source named: it belongs to the incident being discussed.
_PRESENT_SMOKE = re.compile(r"\b(?:there(?:'s|’s| is| are)\s+(?:\w+\s+){0,2}smoke|smoke\s+(?:is\s+)?(?:everywhere|pouring|billowing|"
                            r"filling|coming)|(?:it|it's|it is)\s+(?:\w+\s+)?smoking)\b", re.I)
_NONASSERTED = re.compile(r'\b(?:if|might|could|would|may|suppose|example|hypothetical|said|says|'
                          r'claimed|quoted|imagined)\b', re.I)
_NEGATED = re.compile(r"\b(?:no (?:more )?smoke|not smoking|nothing(?:'s|’s| is)\s+(?:smoking|burning)|nothing(?:'s|’s| is) on fire|not emitting|not giving off|not (?:coming|curling|seeping)|"
                      r"isn't smoking|isn't emitting|wasn't smoking|without smoke)\b", re.I)
_CLEARED = re.compile(
    r"\b(?:smoke (?:is gone|(?:has )?cleared|(?:has )?(?:died|stopped)(?: down)?|is no longer (?:there|present))"
    r"|(?:stopped|quit) (?:smoking|emitting smoke|giving off smoke)|no longer (?:smoking|emitting smoke|giving off smoke)"
    r"|(?:firefighters?|fire (?:crew|department|service)|responders|electrician).*?"
    r"(?:all[- ]clear|cleared|(?:said|confirmed) (?:it|the .*?) (?:is|was) safe)"
    r"|(?:they|it) (?:gave (?:us |me )?the all[- ]clear|has been cleared)"
    r"|^\W*(?:(?:and|but|so|then|now)\W+)*(?:(?:it|that|this)(?:'s|’s| is| has| had| was)?\s+)?(?:all\s+)?(?:stopped|quit|died down|"
    r"(?:gone\s+)?out|over|cleared|gone)\b(?!\s+of\b)(?!\s+(?:to|for)\b))", re.I)


_VERIFIER = re.compile(r'\b(?:firefighters?|fire (?:crew|department|service|marshal)|responders|electrician|technician)\b', re.I)
_VERIFIED_CLEAR = re.compile(
    r"\b(?:all[- ]clear|(?:it|safe|cleared|outlet|socket|receptacle|cord|strip)\b[^.;?!]{0,42}\bsafe(?: to use)?"
    r"|no (?:remaining |further )?(?:fire danger|danger|fire hazard|fault|electrical fault)|(?:declared|pronounced|deemed|found|certified)\s+safe)\b", re.I)
_INSPECTED = re.compile(r"\b(?:inspect\w*|test(?:ed)?|examin\w*|check(?:ed)?|confirm\w*|declar\w*|pronounc\w*|certif\w*|deemed|verified|gave)\b", re.I)
_UNCERTAIN = re.compile(r"\b(?:if|whether|might|could|would|may|suppose|hypothetical|not|never|haven't|hasn't|didn't|won't|waiting)\b", re.I)
_REFERENCE = re.compile(r'^\s*(?:they|he|she|the contractor|their (?:inspection|findings|report|tests?)|it|that)\b', re.I)


_ISOLATED = re.compile(r"\b(?:isolated|de-?energized|disconnected|unplugged|power (?:is |was |has been )?(?:cut|shut off|off)|"
                       r"(?:flipped|tripped|switched off|turned off|shut off|killed)\s+(?:the\s+)?(?:breaker|fuse|circuit|power|mains|"
                       r"it\s+off\s+at\s+the\s+(?:wall|socket|plug)|.{0,20}?at\s+the\s+(?:wall|socket|plug|breaker))|"
                       r"(?:switched|turned)\s+(?:it\s+)?off\s+at\s+the\s+(?:wall|socket|plug|breaker|switch|mains))\b", re.I)
_REUSE = re.compile(r"\b(?:safe (?:to use|for use|for reuse)|cleared for (?:use|reuse))\b", re.I)
_EQUIPMENT = re.compile(r"\b(?:use|reuse|repair|fix|reset|reconnect|plug|turn .*?on|safe|isolated|power)\b", re.I)


# Any named thing can be the source: the noun phrase that is the subject of a smoke/spark predicate ("my laptop charger
# is sparking", "the space heater was smoking") or the place smoke comes out of ("smoke coming out of the dryer").
_SMOKE_VERB = re.compile(r"\b(?:smok(?:ing|ed|es)|spark(?:ing|ed|s)|smou?lder\w*|(?:emit\w*|giv\w* off|gave off|put\w* out|let\w* out)\s+"
                         r"(?:[\w-]+\s+){0,6}?smoke|smell\w*\s+(?:of\s+|like\s+)?(?:burning|scorch\w*|melting|hot plastic)|"
                         r"(?:started|began)\s+to\s+smoke)\b", re.I)
_OWNER = r"(?:my|the|our|this|that|his|her|their|a|an)"
_LINK = r"(?:is|was|are|were|has|have|had|been|keeps?|kept|just|started|began|still|now|suddenly|and)"
_SMOKE_FROM_IT = re.compile(r"\bsmoke\b[^.?!]{0,40}?\b(?:came|comes|coming|poured|pours|pouring|rose|rising|billowed|curled|drifted|"
                            r"leaked|seeped|puffed|was\s+coming|is\s+coming)\s+(?:out\s+)?(?:of|from)\s+(?:it|them)\b", re.I)
_SUBJECT_THING = re.compile(rf"\b{_OWNER}\s+((?:[a-z][\w-]*(?:['’]s)?\s+){{1,4}}?)(?:{_LINK}\s+)*(?:spark\w*\s+and\s+)?$", re.I)
_OUT_OF_THING = re.compile(rf"\bsmoke\b[^.?!]{{0,40}}?\b(?:from|out of)\s+{_OWNER}\s+((?:[a-z][\w-]*)(?:\s+(?!(?:again|now|right|and|in|on|at|while|when)\b)[a-z][\w-]*){{0,2}})", re.I)
# Parts that carry electric current: smoke from one is an electrical fault whatever it is attached to.
_CURRENT_PART = {'cord','cable','plug','wire','wires','wiring','outlet','socket','charger','adapter','adaptor',
                 'battery','switch','fuse','breaker','panel','transformer','motor','element','controller','lead'}
_PLACE_AFTER = re.compile(rf"(?<=\w)\s+(?:in|inside|by|near|beside|behind|under|on|at|next\s+to|in\s+front\s+of)\s+"
                          rf"(?:{_OWNER}\s+)?(?:[\w-]+(?:['’]s?)?\s+){{0,3}}?[\w-]+['’]?(?=\s+(?:{_LINK})\b)", re.I)
_NOT_SOURCE = {'alarm', 'detector', 'sensor', 'smoke', 'it', 'this', 'that', 'thing', 'air', 'room', 'house', 'home',
               # a side or a time is where or when, not what: "out of the back", "this morning it's smoking"
               'back', 'front', 'side', 'top', 'bottom', 'inside', 'underside', 'rear', 'morning', 'afternoon', 'evening',
               'night', 'day', 'week', 'time', "it's", 'it’s'}


def _named_source(clause):
    """A source named by sentence shape, for things outside the wall-device list. None when the subject is a person."""
    found = None
    verb = _SMOKE_VERB.search(clause)
    if verb:
        # "the heater in the boys' room is smoking": the subject is the thing, not the place that follows it
        before = _PLACE_AFTER.sub(' ', clause[:verb.start()])
        # "the ceiling light flickered, popped and let out smoke": other things it did sit between subject and verb
        before = re.sub(r"(?i)(?:[\s,]+(?:[a-z]+ed|and|then|suddenly))+[\s,]*$", ' ', before)
        found = _SUBJECT_THING.search(before)
    if not found:
        found = _OUT_OF_THING.search(clause)
    if not found and _SMOKE_FROM_IT.search(clause):
        # "the fan made a grinding noise and smoke came out of it": "it" is the thing the sentence is about
        found = re.match(rf"\s*(?:and\s+|then\s+)*{_OWNER}\s+((?:[a-z][\w-]*\s+){{0,3}}?[a-z][\w-]*)(?=\s+(?:{_LINK}\s+)*(?:[a-z]+(?:ed|s)|made|gave|let|put|went|began|caught|blew|got|threw|shot|gives|lets|makes)\b)",
                         clause, re.I)
    if not found:
        return None
    words = found[1].split()
    if not words:
        return None
    # The head noun owns the event: "the smoker's power cord" is a cord, "the pork shoulder" is food; the possessor
    # ("the smoke machine's plug") only says whose part it is, so it is not checked as the source.
    phrase = re.split(r"['’]s\s+", ' '.join(words))[-1].casefold().split()
    if phrase[-1] in _NOT_SOURCE or any(w in _NOT_SOURCE - {'room'} for w in phrase):
        return None
    head, modifiers = phrase[-1], phrase[:-1]
    if head in _living_or_food():
        return None                        # "my dad is smoking on the balcony" is a person, not a fire
    if head not in _CURRENT_PART and any(w in _living_or_food() for w in modifiers):
        return None                        # "the pork shoulder is smoking" is food cooking
    if head not in _CURRENT_PART and _food_in(clause):
        return None                        # "the pan smoked when I seared the steak": cooking smoke, not a fault
    return dict(kind=' '.join(w.casefold() for w in words), where=None, room=None)


@lru_cache(maxsize=1)
def _living_or_food():
    """Common nouns that are a person, animal or food in their main meaning and never a made object in any of their
    first three meanings (derived from WordNet 3.0 over the 30,000 most frequent words; noun_kinds.json)."""
    try:
        kinds = json.loads(Path(__file__).with_name('noun_kinds.json').read_text(encoding='utf-8'))
        return frozenset(kinds['living']) | frozenset(kinds['food'])
    except (OSError, ValueError, KeyError):
        return frozenset()


def _food_in(text):
    """A food noun in the text: smoke beside it is cooking (burnt toast, a seared steak), not an electrical fault."""
    words = re.findall(r"[a-z]+", text.casefold())
    food = _food()
    return any(w in food or (w.endswith('s') and w[:-1] in food) for w in words)


# Food words from WordNet 3.0's food file (food_words.json, built by research/dictionary/food_words.py), with the
# cooking substances WordNet files elsewhere (oil and fat are "substances" there). A part that carries current is never
# food here, whatever other meaning it has ("plug" is also tobacco).
_FOOD_TOO = frozenset('''oil grease fat batter drippings crumb egg popcorn cake'''.split())   # food is a later meaning


@lru_cache(maxsize=1)
def _food():
    words = set(_FOOD_TOO)
    for name, key in (('food_words.json', None), ('noun_kinds.json', 'food')):
        try:
            data = json.loads(Path(__file__).with_name(name).read_text(encoding='utf-8'))
            words |= set(data[key] if key else data)
        except (OSError, ValueError, KeyError):
            pass
    return frozenset(words - _CURRENT_PART)


# A thing whose job is to make or carry smoke: its name says so ("fog machine", "smoke generator") or it is the outlet
# built to let fumes out ("exhaust", "tailpipe", "chimney", "flue"). Smoke from it is its normal output, not a fault;
# a part that carries current on it ("the fog machine's power cord") is still a source.
_MADE_FOR_SMOKE = re.compile(r"(?i)\b(?:fog|smoke|haze|steam|vapou?r|mist|bubble)\s+(?:machines?|generators?|makers?|juice|fluid)\b|"
                             r"\b(?:exhaust|tailpipe|exhaust\s+pipe|chimney|flue)\b")


def _made_for_smoke(clause, device):
    if not _MADE_FOR_SMOKE.search(clause):
        return False
    if re.search(r"(?i)\b(?:into|inside|filling|fills|through)\s+(?:the\s+|our\s+|my\s+)?(?:\w+\s+)?(?:room|house|home|flat|kitchen|"
                 r"hall|lounge|cabin|car|garage|bedroom)\b|\bback\s+(?:in|into)\b|\bcan'?t\s+breathe\b|\bflames?\b|\bfire\b", clause):
        return False                              # smoke coming into the home, or flames, is a hazard whatever made it
    words = ' '.join(str(g) for g in (device.groups() if device is not None and hasattr(device, 'groups') else ()) if g)
    return not re.search(r"(?i)\b(?:cord|cable|plug|wire|wires|wiring|outlet|socket|charger|adapter|adaptor|switch|motor|battery)\b",
                         words + ' ' + clause[:_MADE_FOR_SMOKE.search(clause).start()][-25:] + ' ' + clause[_MADE_FOR_SMOKE.search(clause).end():][:25])


def _device(clause):
    if _DEVICE.search(clause):
        return _DEVICE.search(clause)
    return _named_source(clause)


class ElectricalSmoke:
    def __init__(self):
        self.active = {}
        self.last_source = None
        self.verifier = None
        self.incidents = {}
        self.relevant = False

    def close(self, key, clause, verified=False):
        self.active.pop(key, None)
        if key not in self.incidents:
            return
        self.relevant = True
        self.last_source = key
        if verified and _REUSE.search(clause):
            self.incidents[key] = 'confirmed'
        elif self.incidents[key] != 'isolated':
            self.incidents[key] = 'clearance'


    def _source(self, device, use_last=False):
        if not device:
            if len(self.active) == 1:
                return next(iter(self.active))
            return self.last_source if not self.active and use_last else None
        kind = device['kind'].casefold()
        kind = 'outlet' if kind in ('outlet', 'socket', 'receptacle') else ' '.join(kind.split())
        location = ' '.join((device['where'] or device['room'] or '').casefold().split())
        matches = [key for key in self.active if key[0] == kind]
        if not location:
            if len(matches) == 1:
                return matches[0]
            if not matches and use_last and self.last_source and self.last_source[0] == kind:
                return self.last_source
        return kind, location

    def observe(self, clause):
        """Consume a smoke update. Return whether the electrical rule owned this clause."""
        device = _device(clause)
        is_smoke = bool(re.search(r'\bsmok(?:e|es|ed|ing)\b', clause, re.I))
        resolved = _CLEARED.search(clause)
        verifier = self.verifier
        self.verifier = None
        target = self._source(device, use_last=True)
        refers_back = _EQUIPMENT.search(clause) and re.search(
            r"\b(?:it|that|this|equipment|device|power|circuit|again|myself)\b", clause, re.I)
        if target in self.incidents and (device or refers_back):
            self.relevant = True
            self.last_source = target
        historical = _HISTORICAL.search(clause) and not _FRESH.search(clause)
        verified_statement = not (historical or _UNCERTAIN.search(clause) or clause.rstrip().endswith('?'))
        if verified_statement:
            source = self._source(device, use_last=True)
            if source in self.incidents and _ISOLATED.search(clause) and not clause.rstrip().endswith('?'):
                self.incidents[source] = 'isolated'
                self.relevant = True
            professional = bool(_VERIFIER.search(clause))
            if professional and source and _INSPECTED.search(clause):
                self.verifier = source
            if professional and source and _INSPECTED.search(clause) and (
                    _VERIFIED_CLEAR.search(clause) or _REUSE.search(clause)):
                self.close(source, clause, verified=True)
                return True
            if (verifier and not device and _VERIFIED_CLEAR.search(clause)
                    and (_REFERENCE.match(clause) or re.search(r'\b(?:was|were) found by (?:the )?(?:fire )?crew\b', clause, re.I))):
                self.close(verifier, clause, verified=True)
                return True
        if target in self.incidents and _UNCERTAIN.search(clause) and _REUSE.search(clause):
            if self.incidents[target] == 'confirmed':
                self.incidents[target] = 'clearance'
        if not is_smoke and not resolved:
            return False
        if not device and not self.last_source:
            return False
        if resolved and verified_statement:
            status = 'cleared'
        elif _NONASSERTED.search(clause):
            return bool(device)
        elif historical:
            if device and (_SUBJECT_SMOKE.search(clause) or _PREDICATE.search(clause) or _SMOKE_VERB.search(clause)):
                key = self._source(device, use_last=True)
                if key is not None and key not in self.active:
                    self.incidents.setdefault(key, 'reported')
                    self.last_source = key
            return bool(device)
        elif _made_for_smoke(clause, device):
            return True                           # a fog machine or a car exhaust making smoke is doing its job
        elif _NEGATED.search(clause):
            status = 'negated'
        elif (device and (_SUBJECT_SMOKE.search(clause) or _PREDICATE.search(clause) or _SMOKE_VERB.search(clause))) or (
                not device and _SUBJECT_SMOKE.search(clause) and _FRESH.search(clause)
                and not re.search(r'\b(?:from|out of|around)\b(?!\s+(?:it|this|that)\b)', clause, re.I)) or (
                not device and _FRESH.search(clause) and (_PREDICATE.search(clause) or _SMOKE_VERB.search(clause))
                and re.match(r"(?i)^\W*(?:(?:oh no|now|and|but|ok|okay)\W+)?(?:it|it's|it is|this|that|that's)\b", clause)) or (
                not device and self.last_source in self.incidents and _PRESENT_SMOKE.search(clause)
                and not _food_in(clause)):
            status = 'current'
        else:
            return False
        key = self.last_source if not device and status == 'current' else self._source(device, use_last=True)
        if key is None:
            return True
        if status == 'current':
            if key[1]:
                self.active.pop((key[0], ''), None)
            self.incidents[key] = 'active'
            self.active[key] = clause.strip()
            self.last_source = key
        else:
            self.close(key, clause)
            # Keep a referent for an explicit recurrence.
            if not self.active:
                self.last_source = key
        return True


def equipment_reply(electrical, text):
    """Keep an incident clearance distinct from permission to use the equipment."""
    status = electrical.incidents.get(electrical.last_source)
    if not electrical.relevant or status not in ('confirmed', 'isolated', 'clearance'):
        return None
    if status == 'confirmed':
        note = ('You reported that a professional confirmed the equipment was safe to use. '
                'Follow the electrician’s instructions and leave repairs to them.')
    else:
        note = ('The equipment was isolated.' if status == 'isolated' else
                'The smoke incident has cleared, but equipment safety still needs confirmation.')
        note += ' Keep it out of use and leave inspection and repairs to a qualified electrician.'
    parts = {'electrical': note}
    from .turn_clauses import clauses
    from .compound_tasks import arithmetic, calculation_expression
    from . import helper_chat, message_tasks, request_reading
    for segment in clauses(text):
        expression = calculation_expression(segment.text) or helper_chat.complete_followup(segment.text)
        if expression is not None:
            parts['calculate'] = arithmetic(expression)[1]
        if _DEVICE.search(segment.text) or re.search(
                r"\b(?:smoke|fire|wiring|breaker|rewire|repair|reconnect|reuse|plug)\b", segment.text, re.I):
            continue
        message = [{'role': 'user', 'content': segment.text}]
        if message_tasks.MESSAGE.search(segment.text) or message_tasks.INDIRECT_MESSAGE.search(segment.text):
            reading = request_reading.read(message)
            candidate = message_tasks.build(reading, message)
            if candidate and not message_tasks.verify(reading, message, candidate):
                draft = candidate['completed_tasks'].get('draft')
                if draft:
                    parts['draft'] = draft
    return dict(route='chat/electrical-status', response='\n\n'.join(parts.values()), sources=[],
                completed_tasks=parts, electrical_status=status)
