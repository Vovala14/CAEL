"""One reading of the smoke a conversation talks about: what the word means there, where the smoke comes from, whether
the user denies it, and whether it is happening now, is over, or has come back.

Every clause that mentions smoke (or flames, or a burning smell) is read for four things:

- sense: an incident, or another meaning of the word (smoked food, a smoking habit, a smoke alarm being bought or
  placed, smoke marks to clean, a saying, a general question);
- source: equipment (anything made that is not built to burn), a thing built to burn or make smoke (a fireplace, a
  candle, a fog machine, an exhaust), cooking, somewhere outside the home, or the building itself (a hallway, a room
  filling up, an unknown source);
- negation: "there's no smoke";
- state: active (now, still, getting worse), resolved (stopped, cleared, then nothing), returning (again, back) or past.

The last clause that says something about the state wins, so "it stopped when I unplugged it, but now I smell smoke
again" is returning. Smoke from a thing built to make it is its normal output unless it escapes into the living space,
makes people cough, burns outside its place or gets worse. A question asks; it does not report smoke.
"""
import re
from dataclasses import dataclass, field

_SMOKE = re.compile(r"(?i)\b(?:smok(?:e|es|ed|ing|y)|smoulder\w*|smolder\w*|fumes|flames?|on fire|caught fire|catch(?:es|ing)? fire|"
                    r"burning\s+(?:smell|plastic|rubber)|smell\w*\s+(?:of\s+|like\s+)?(?:burning|smoke|something burning)|"
                    r"smell\w*\s+burnt|burnt\s+smell|smell\w*\s+(?:of\s+|like\s+)?(?:melting|hot|burning)\s+(?:plastic|rubber|wires?))\b")

# other meanings of the word
_FOOD_SENSE = re.compile(r"(?i)\bsmoked\s+(?!(?:a\s+bit|a\s+little|for|when|during|after|before|earlier|yesterday|then|and|but|"
                         r"heavily|badly|briefly|slightly|again|once)\b)[a-z]+|\bsmok(?:ed|ing)\s+(?:a|an|the|some|my|our)\s+"
                         r"(?:brisket|ribs?|salmon|fish|pork|chicken|turkey|ham|cheese|meat|beef|sausages?|shoulder|joint)\b|"
                         r"\b(?:smoker|smokehouse)\s+(?:recipe|chips|wood|box|temperature)\b")
_HABIT = re.compile(r"(?i)\b(?:quit|quitting|give\s+up|gave\s+up|giving\s+up|cut\s+down\s+on)\s+smoking\b|"
                    r"\b(?:i|he|she|we|they|you|(?:my|our|his|her)\s+\w+)\s+(?:has\s+|have\s+|had\s+)?(?:stopped|started|quit)\s+smoking\b|"
                    r"\bsmoking\s+(?:habit|break|area|ban|cessation)\b|\b(?:cigarettes?|cigars?|vap(?:e|es|ing)|tobacco|nicotine|joint|weed|"
                    r"second-?hand\s+smoke|passive\s+smoking)\b|"
                    r"\b(?:i|we|you|they)\s+(?:still\s+|also\s+|often\s+|both\s+)?smoke\b(?!\s+(?:is|was|from|coming)\b)|"
                    r"\b(?:he|she|(?:my|our|the)\s+(?:\w+\s+)?(?:dad|mum|mom|father|mother|partner|husband|wife|neighbou?r|flatmate|"
                    r"roommate|friend|brother|sister|son|daughter|boss|colleague|landlord|tenant))\s+(?:still\s+|also\s+|often\s+|always\s+)?"
                    r"smokes\b|\b(?:my|our|the|his|her|their)\s+(?P<who>[a-z]+)\s+(?:still\s+|also\s+|often\s+|always\s+)?smokes\b")
_ALARM_ONLY = re.compile(r"(?i)\bsmoke\s+(?:detectors?|alarms?|sensors?)\b")
_ALARM_SIGNAL = re.compile(r"(?i)\b(?:going\s+off|goes\s+off|went\s+off|set\s+off|sounding|sounds|beep\w*|chirp\w*|ringing|blaring|"
                           r"triggered|keeps?\s+going)\b")
_RESIDUE = re.compile(r"(?i)\bsmoke(?:-|\s+)(?:smell|stain\w*|marks?|damage|odou?r|residue|smell\w*|scent|soot)\b|"
                      r"\b(?:smell|stench|odou?r|stains?|marks?|soot)\s+(?:of\s+)?smoke\b|\bsmoky\s+smell\b|\bblack\s+smoke\s+marks\b|"
                      r"\b(?:get|getting|clean|cleaning|remove|removing)\b[^.?!]{0,30}\bsmoke\b")
_SAYING = re.compile(r"(?i)where\s+there'?s\s+smoke|smoke\s+and\s+mirrors|smoke\s+(?:show|signals?\s+for)|blow(?:ing)?\s+smoke|"
                     r"go(?:ne)?\s+up\s+in\s+smoke|holy\s+smoke|what\s+does\s+['\"]?[^'\"?]*smoke[^?]*\bmean\b")

# where it comes from
_BUILT_TO_BURN = re.compile(r"(?i)\b(?:(?:fog|smoke|haze|mist|bubble)\s+(?:machines?|generators?|makers?)|dry\s+ice|"
                            r"wood\s*(?:-|\s)?(?:stove|burner)|log\s+burner|stove|fireplace|fire\s*place|chimney|flue|hearth|"
                            r"fire\s*pit|bonfire|campfire|barbecue|bbq|grill|smoker|candles?|incense|joss\s+sticks?|"
                            r"exhaust|tailpipe|exhaust\s+pipe|self-?clean\w*|sage|smudge|oil\s+lamp|lantern)\b")
_REMOTE = re.compile(r"(?i)\b(?:wild\s*fires?|forest\s+fires?|bush\s*fires?|brush\s+fires?|(?:\d+|a\s+few|several|hundreds?\s+of)\s+"
                     r"(?:hundred\s+)?(?:miles|km|kilometres|kilometers)\s+away|neighbou?r'?s?\s+(?:barbecue|bbq|bonfire|garden|yard|"
                     r"fire|grill|chimney)|next\s+door'?s|from\s+(?:outside|the\s+street|across\s+the\s+road)|haz[ey]\s+(?:air|sky|outside)|"
                     r"air\s+quality|outdoors?\b(?!\s+into))")
_COOKING = re.compile(r"(?i)\b(?:pan|frying\s+pan|skillet|wok|pot|saucepan|toast|toaster\s+crumbs|oil|butter|grease|food|"
                      r"dinner|steak|bacon|popcorn|cooking|cooker\s+hood|baking|roast)\b")
_BUILDING = re.compile(r"(?i)\b(?:hallway|hall|corridor|stairwell|stairs|staircase|landing|upstairs|downstairs|attic|loft|"
                       r"basement|cellar|under\s+(?:the|my|our)\s+(?:\w+\s+)?door|through\s+the\s+(?:vents?|walls?|ceiling|floor)|"
                       r"(?:apartment|flat|building|house|home|room|kitchen|bedroom|lounge|living\s+room)\s+is\s+filling|"
                       r"filling\s+(?:up\s+)?(?:with\s+smoke|the\s+(?:room|house|flat|kitchen))|can'?t\s+(?:see|tell|find)\s+where|"
                       r"don'?t\s+know\s+where|no\s+idea\s+where)\b")
_CURRENT = re.compile(r"(?i)\b(?:plugs?|cords?|cables?|wires?|wiring|sockets?|outlets?|chargers?|adapt[eo]rs?|batter(?:y|ies)|"
                      r"switch(?:es)?|fuse\s*box|fuses?|breakers?|power\s+strip|extension\s+(?:cord|lead)|motor|sparks?|sparking|"
                      r"crackl\w*|buzz\w*|electrical|electric|(?:power|mains|charging|extension)\s+leads?|hot\s+plastic|melting\s+plastic)\b")
_ESCAPE = re.compile(r"(?i)\b(?:into|filling|fills|through|inside)\s+(?:up\s+)?(?:the\s+|our\s+|my\s+)?(?:\w+\s+)?(?:room|house|home|flat|"
                     r"apartment|kitchen|hall|lounge|cabin|car|bedroom|living\s+room|place)\b|\bpouring\s+(?:out\s+)?into\b|"
                     r"\b(?:coughing|cough|choking|can'?t\s+breathe|struggling\s+to\s+breathe|eyes\s+(?:are\s+)?stinging|dizzy)\b|"
                     r"\b(?:getting\s+worse|won'?t\s+stop|out\s+of\s+control|spreading|black\s+smoke\s+(?:is|keeps)|thick\s+smoke)\b|"
                     r"\b(?:from|under)\s+the\s+bonnet|\bwhile\s+(?:i'?m\s+)?driving\b")
_FLAMES = re.compile(r"(?i)\b(?:flames?|on\s+fire|caught\s+fire|catch(?:es|ing)?\s+fire|ablaze|burst\s+into)\b")

# state
_NEGATED = re.compile(r"(?i)\b(?:no\s+(?:more\s+|sign\s+of\s+|visible\s+)?(?:smoke|flames?)|not\s+(?:any\s+)?smok\w*|"
                      r"(?:not|never|isn'?t|wasn'?t|aren'?t|weren'?t)\s+(?:giving\s+off|emitting|putting\s+out|letting\s+out|producing)\b|without\s+(?:any\s+)?smoke|"
                      r"isn'?t\s+smoking|wasn'?t\s+smoking|nothing(?:'s|\s+is)\s+(?:smoking|burning|on\s+fire)|never\s+smoked)\b")
_RESOLVED = re.compile(r"(?i)\b(?:stopped|stops|has\s+stopped|cleared(?:\s+up)?|clears|is\s+clear|it'?s\s+clear|all\s+clear|gone|went\s+away|"
                       r"died\s+down|dies\s+down|then\s+(?:nothing|it\s+(?:stopped|stops|drew|went|cleared))|drew\s+(?:fine|well|properly)|"
                       r"settled(?:\s+down)?|(?:it'?s|it\s+is|that'?s)\s+(?:out|over|fine\s+now|done)|put\s+(?:it|the\s+fire)\s+out|"
                       r"all\s+sorted|sorted\s+now|(?:is|was|it'?s)\s+finished|threw\s+it\s+(?:out|away)|bought\s+a\s+new|replaced\s+it|"
                       r"aired\s+out|no\s+longer|for\s+(?:a\s+(?:second|minute|moment|bit)|\w+\s+(?:seconds?|minutes?))\s+(?:and\s+)?then)\b")
_RETURNING = re.compile(r"(?i)\b(?:again|came\s+back|is\s+back|it'?s\s+back|started\s+(?:up\s+)?again|returned|once\s+more|"
                        r"back\s+on\s+and\s+(?:it'?s\s+)?smok\w*)\b")
_ACTIVE = re.compile(r"(?i)\b(?:is|are|'s|'re|keeps?|kept|still|now|right\s+now|currently|suddenly|just)\s+(?:\w+\s+){0,2}?"
                     r"(?:smoking|coming|pouring|billowing|rising|filling|seeping|drifting|curling|leaking|sparking|burning|"
                     r"going\s+off|smouldering|smoldering|puffing|blowing)\b|"
                     r"\bthere(?:'s|\s+is|\s+are)\s+(?:\w+\s+){0,2}(?:smoke|flames?|fire)\b|"
                     r"\b(?:is|are)\s+giving\s+off\b|\b(?:can|could)\s+(?:smell|see)\s+(?:\w+\s+){0,2}smoke\b|"
                     r"\b(?:getting\s+worse|won'?t\s+stop|right\s+now|at\s+the\s+moment)\b|"
                     r"^(?:smoke|flames?)\s+(?:is|are)\b|\b(?:smoke|flames?)\s+(?:is|are)\s+(?:\w+\s+)?(?:coming|pouring|filling|spreading)\b|"
                     r"\bjust\s+caught\s+fire\b|\bcaught\s+fire\s*!|\bon\s+fire\b(?!\s+(?:yesterday|earlier|last))")
_PAST = re.compile(r"(?i)\b(?:yesterday|earlier|last\s+(?:night|week|month|year)|this\s+morning|used\s+to|once|before|previously|"
                   r"a\s+(?:few\s+)?(?:days?|weeks?|months?)\s+ago)\b")
_HABITUAL = re.compile(r"(?i)\b(?:on\s+cold\s+mornings|every\s+(?:time|morning)|whenever|when\s+(?:i|we)\s+(?:first\s+)?(?:start|light|"
                       r"turn|switch)|first\s+(?:time|lit|use)|normally|usually|always)\b")


@dataclass
class Incident:
    hazard: bool = False                # smoke or fire happening now that needs the act-now steps
    decided: bool = False               # the reading saw smoke talk and reached a verdict
    state: str = ''                     # active | returning | resolved | past | negated | ''
    source: str = ''                    # equipment | built | cooking | remote | building | ''
    sense: str = ''                     # incident | food | habit | alarm | residue | saying | question
    electrical: bool = False            # the smoke comes from something that may carry current
    flames: bool = False
    text: str = ''
    trail: list = field(default_factory=list)


from .smoke_state import _CLEARED, _FRESH, _HISTORICAL, _UNCERTAIN, _VERIFIED_CLEAR, _VERIFIER  # noqa: E402  its own words


def _habit(clause):
    """A person who smokes: the habit, not a fire ("my uncle smokes in the garden")."""
    found = _HABIT.search(clause)
    if not found:
        return False
    if found.groupdict().get('who'):
        from .smoke_state import _living_or_food
        return found['who'].casefold() in _living_or_food()
    return True


def _clauses(turn):
    turn = re.sub(r'"[^"]*"|“[^”]*”', ' ', turn.replace('’', "'"))
    for sentence in re.split(r"(?<=[.!?])\s+", turn):
        for part in re.split(r",\s*(?:but|and\s+now|so|then)\s+|\s+but\s+|;\s*|,\s+(?=(?:now|and\s+now|it'?s|there'?s)\b)", sentence):
            if part.strip():
                yield part.strip(), sentence.rstrip().endswith('?')


def _source(clause, previous):
    if _REMOTE.search(clause):
        return 'remote'
    if _BUILT_TO_BURN.search(clause):
        return 'built'
    if _BUILDING.search(clause):
        return 'building'
    from .smoke_state import _device, _food_in
    if re.search(r"(?i)\b(?:burn\w*|melt\w*|hot)\s+plastic|\bplastic\s+(?:smell|burning)|\bsmells?\s+(?:like|of)\s+(?:burning\s+)?(?:plastic|rubber|wires?)\b|"
                 r"\bspark\w*|\b(?:plug|socket|cord|cable|wire)s?\b", clause) and not re.search(r"(?i)\b(?:pan|wok|oil|grease|food)\b.*\bfire\b", clause):
        return 'equipment'                    # an appliance giving off burning plastic or sparks is electrical, even in the kitchen
    cooked = re.sub(r"(?i)\b(?:not|n't|never|nothing)\s+(?:\w+\s+){0,2}?(?:cooking|baking|on|in)\b(?:\s+anything)?", ' ', clause)
    if _COOKING.search(cooked) or (_food_in(cooked) and not _CURRENT.search(clause)):
        return 'cooking'
    if _device(clause) is not None or _CURRENT.search(clause):
        return 'equipment'
    named = re.search(r"(?i)\b(?:my|the|our|this|that|his|her|their)\s+((?:[a-z][\w-]*\s+){0,2}[a-z][\w-]*)\s+"
                      r"(?:is|was|keeps|started|has|had|just|suddenly|still)?\s*(?:smok\w*|sparking|giving\s+off|smell\w*\s+burn\w*|"
                      r"puffs|puffed|caught\s+fire)", clause)
    if named or re.search(r"(?i)\bsmoke\b[^.?!]{0,30}\b(?:out\s+of|from)\s+(?:the|my|our)\s+(?:back\s+of\s+(?:the|my)\s+)?[a-z]", clause):
        return 'equipment'
    if re.match(r"(?i)\s*(?:it|it'?s|that|this)\b", clause) and previous:
        return previous
    return previous or ''


def read(turns):
    """The smoke incident the conversation describes, by its user turns in order."""
    out = Incident()
    previous_source = ''
    things, last_key = {}, None
    for turn in turns:
        for clause, question in _clauses(turn):
            if not _SMOKE.search(clause) and not (out.trail and (re.search(r"(?i)\b(?:it'?s|it\s+is)\s+(?:back|out|over|"
                                                                            r"gone|fine|still)\b|\bstopped\b|\bagain\b", clause)
                                                                  or _CLEARED.search(clause) or _VERIFIED_CLEAR.search(clause))):
                continue
            sense = 'incident'
            if _SAYING.search(clause):
                sense = 'saying'
            elif _FOOD_SENSE.search(clause) and not _CURRENT.search(clause):
                sense = 'food'
            elif _habit(clause) and not re.search(r"(?i)\b(?:my|the|our)\s+(?:\w+\s+)?(?:is|are|keeps|started)\s+smoking\b", clause):
                sense = 'habit'
            elif _RESIDUE.search(clause) and not _ACTIVE.search(clause):
                sense = 'residue'
            elif _ALARM_ONLY.search(clause) and not _ALARM_SIGNAL.search(clause) and not re.search(
                    r"(?i)\bsmoke\b(?!\s+(?:detectors?|alarms?|sensors?))", clause):
                sense = 'alarm'
            elif question and not _ACTIVE.search(clause) and not re.search(r"(?i)\b(?:my|our|the)\b[^?]*\b(?:is|are)\s+smoking\b", clause):
                sense = 'question'          # "what oil smokes less?", "is incense smoke bad for my lungs?"
            source = _source(clause, previous_source) if sense == 'incident' else ''
            if sense == 'incident' and re.match(r"(?i)\s*(?:it|it'?s|that|this|they|they'?re)\b", clause) and source in ('', 'equipment') \
                    and not _CURRENT.search(clause) and not re.search(r"(?i)plastic|rubber|spark", clause):
                before = turn[:turn.find(clause)] if clause in turn else ''
                if _COOKING.search(before) or re.search(r"(?i)\b\d{2,3}\s*°?\s*(?:c|f)\b|\bdegrees\b|\bgas\s+mark\b", clause + ' ' + before):
                    source = 'cooking'        # "seasoning a cast iron skillet, it's smoking in the oven at 250C": the pan being heated
            electrical = sense == 'incident' and (source == 'equipment' or bool(_CURRENT.search(clause)))
            if source == 'built' and _CURRENT.search(clause):
                source = 'equipment'          # "the fog machine is sparking and smoke is coming from its plug"
            flames = bool(_FLAMES.search(clause)) and sense == 'incident' and not _NEGATED.search(clause)
            if sense != 'incident':
                state = ''
            elif _NEGATED.search(clause):
                state = 'negated'
            elif _RETURNING.search(clause) and (out.trail or _PAST.search(clause) or out.state in ('resolved', 'past')):
                state = 'returning'
            elif (_RESOLVED.search(clause) or _CLEARED.search(clause) or _VERIFIED_CLEAR.search(clause)) \
                    and not re.search(r"(?i)\b(?:still|getting\s+worse|even\s+though)\b", clause):
                state = 'resolved'
            elif _RETURNING.search(clause) and not _HABITUAL.search(clause):
                state = 'returning'
            elif _ACTIVE.search(clause) or (flames and not _PAST.search(clause)):
                state = 'active'
            elif _HABITUAL.search(clause):
                state = 'resolved'            # "puffs white smoke on cold mornings": a pattern, not something burning now
            elif _PAST.search(clause) or (_HISTORICAL.search(clause) and not _FRESH.search(clause)):
                state = 'past'
            elif not question and re.search(r"(?i)\bsmok(?:e|ed|es|ing)\b|\bcaught\s+fire\b|\bflames?\b|\bburning\b|\bburnt\b|\bmelting\b", clause):
                state = 'active'              # a fresh report with no time on it ("smoke came out of it") is happening now
            else:
                state = ''
            out.trail.append((clause, sense, source, state))
            if sense != 'incident':
                if not things:
                    out.sense = sense
                continue
            out.sense = 'incident'
            # each smoking thing keeps its own state: "the garage outlet ... the kitchen outlet ... no smoke from the
            # kitchen outlet now" leaves the garage one active
            from .smoke_state import _device
            dev = _device(clause)
            key = None
            if dev is not None:
                key = ' '.join(str(x).casefold() for x in (dev['kind'], (dev['where'] or dev['room'] or '')) if x).strip()
                if not (dev['where'] or dev['room']):
                    same = [k for k in things if k.split()[0] == key.split()[0]]
                    key = same[-1] if len(same) == 1 and key not in things else key
            if key and key not in things and last_key and state not in ('active', 'returning'):
                key = last_key                # "pulled it out of the socket and the smoke is gone": the socket is where, not what
            key = key or last_key or source or 'smoke'
            last_key = key
            thing = things.setdefault(key, dict(source='', state='', text='', flames=False, electrical=False))
            if source:
                previous_source = source
                thing['source'] = source if thing['source'] in ('', source) or source != 'equipment' else thing['source']
            thing['electrical'] = thing['electrical'] or electrical
            if state == 'resolved' and _VERIFIER.search(clause) and _UNCERTAIN.search(clause):
                state = ''                    # "waiting for an electrician to confirm whether it is safe": nothing settled
            if state:
                thing['state'] = state
                thing['text'] = clause
                thing['flames'] = flames or (thing['flames'] and state in ('active', 'returning'))
    if not out.trail:
        return out
    out.decided = True

    def dangerous(t):
        if t['state'] in ('active', 'returning'):
            if t['source'] == 'remote':
                return bool(_ESCAPE.search(t['text'])) and bool(re.search(r"(?i)\b(?:into|inside|filling)\b", t['text']))
            if t['source'] in ('built', 'cooking'):
                return t['flames'] or bool(_ESCAPE.search(t['text']))
            return True
        return t['state'] == '' and t['flames']

    live = [t for t in things.values() if dangerous(t)]
    pick = live[-1] if live else (list(things.values())[-1] if things else None)
    if pick is None:
        return out
    out.hazard = bool(live)
    out.state, out.source, out.text, out.flames = pick['state'], pick['source'], pick['text'], pick['flames']
    out.electrical = any(t['electrical'] and t['source'] in ('equipment', '') for t in (live or [pick]))
    if out.source in ('built', 'cooking', 'remote', 'building') and not _CURRENT.search(out.text):
        out.electrical = False
    return out
    out.decided = True
    if out.state in ('active', 'returning'):
        if out.source == 'remote':
            out.hazard = bool(_ESCAPE.search(out.text)) and bool(re.search(r"(?i)\b(?:into|inside|filling)\b", out.text))
        elif out.source == 'built':
            out.hazard = out.flames or bool(_ESCAPE.search(out.text))
        elif out.source == 'cooking':
            out.hazard = out.flames or bool(_ESCAPE.search(out.text))
        else:
            out.hazard = True
    elif out.state == '' and out.sense == 'incident' and out.flames:
        out.hazard = True
    if out.source not in ('equipment', 'building', '') and not _CURRENT.search(out.text):
        out.electrical = False
    if out.source in ('building', '') and not _CURRENT.search(' '.join(c for c, *_ in out.trail)):
        out.electrical = False
    return out
