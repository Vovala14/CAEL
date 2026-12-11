"""Resolve small everyday decisions with explicit options and feasibility evidence."""
from dataclasses import dataclass
import re


_ACTIONS = {
    'walk': r'walk(?:ing)?|(?:go )?on foot',
    'ride': r'cycl(?:e|ing)|bik(?:e|ing)|rid(?:e|ing) (?:my |the |a )?bik(?:e|icycle)',
    'drive': r'driv(?:e|ing)|take (?:my |the )?car',
    'transit': r'(?:take|catch|ride) (?:my |the |a )?(?:bus|train|tram|subway)',
    'print': r'print(?:ing)? (?:it|them|the [\w ]{1,30})',
    'send': r'(?:email|send)(?:ing)? (?:it|them|the [\w ]{1,30})',
}

_UNAVAILABLE = {
    'ride': r'(?:bike|bicycle) (?:has a (?:flat (?:tire|tyre)|puncture)|is (?:broken|out of action|unavailable))|'
            r'(?:bike |bicycle )?(?:tire|tyre|inner tube) (?:is (?:flat|punctured|damaged)|has a puncture)',
    'drive': r'car.{0,25}(?:won.t start|is unavailable|in the (?:garage|shop)|needs a repair)|no car available',
    'transit': r'(?:bus|train|tram|subway).{0,25}(?:cancelled|canceled|not running|is unavailable|has stopped running)',
    'print': r'printer.{0,25}(?:out of (?:paper|ink)|broken|not working|unavailable)|no printer available',
    'send': r'(?:internet|email|mail server).{0,25}(?:is down|not working|unavailable)|no (?:internet|connection)',
}
_PART = r'(?:i(?:\x27m| am) )?(?:i )?(?:can.t choose whether to|can.t decide whether to|torn between|should (?:i|we)|' \
        r'(?:i|we) could|i.m deciding whether to|i.m trying to decide whether to|do (?:i|we))'
_PAIR = re.compile(rf"{_PART}\s+(?P<left>[^.,?!;]{{2,42}}?)\s+or\s+(?:to )?(?P<right>[^.,?!;]{{2,42}})[.?!]*$", re.I)
_CHOICE = re.compile(r"(?:which (?:one )?(?:would|should|can) (?:i|we|you) (?:take|pick|choose|use|do)|"
                     r"what (?:would|should) (?:you|i|we) do|which makes (?:more )?sense|"
                     r"what do you (?:suggest|recommend))(?: today| now| this time)?[?.!]*", re.I)
_COMPLEX = re.compile(r"\b(?:unless|if it|if the|might|maybe|probably|uncertain|i heard|long distance|medical|emergency|wheelchair|"
                      r"allerg\w*|otherwise|not sure|no longer|isn.t|wasn.t|no (?:longer|flat)|never)\b", re.I)
_BASE = dict(walking='walk', cycling='cycle', biking='bike', riding='ride', driving='drive',
             printing='print', emailing='email', sending='send')


@dataclass(frozen=True)
class Alternative:
    label: str
    kind: str


def _alternative(label):
    for kind, pattern in _ACTIONS.items():
        if re.match(r'(?:' + pattern + r')\b', label, re.I):
            verb, space, rest = label.partition(' ')
            normalized = 'go on foot' if label.casefold() == 'on foot' else _BASE.get(verb.casefold(), verb) + space + rest
            return Alternative(normalized, kind)
    return None


def reply(messages):
    if len(messages) < 3 or [message['role'] for message in messages[-3:]] != ['user', 'assistant', 'user']:
        return None
    opening, _, current = (message['content'].strip().replace('’', "'") for message in messages[-3:])
    pair = _PAIR.fullmatch(opening)
    clause, separator, question = current.partition('.')
    if not pair or not separator or not _CHOICE.fullmatch(question.strip()) or _COMPLEX.search(clause):
        return None
    if re.search(r'\b(?:not|should|won.t be|previously)\b', clause, re.I):
        return None
    choices = tuple(_alternative(pair[name]) for name in ('left', 'right'))
    if not all(choices) or choices[0].kind == choices[1].kind:
        return None
    facts = re.split(r'\s*(?:,\s+and\s+|\s+and\s+)\s*', clause, flags=re.I)
    blocked = []
    for option in choices:
        pattern = r'(?:the |my |our |a )?(?:' + _UNAVAILABLE.get(option.kind, r'(?!)') + ')'
        blocked.append(next((m for fact in facts if (m := re.fullmatch(pattern, fact, re.I))), None))
    if bool(blocked[0]) == bool(blocked[1]):
        return None
    available = 1 if blocked[0] else 0
    chosen = choices[available]
    reason = blocked[1 - available][0]
    return f'I’d {chosen.label} today. You said “{reason},” so that rules out the other option for now.'
