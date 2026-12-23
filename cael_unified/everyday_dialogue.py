"""Conversation operations grounded in the speaker's stated events and trade-offs."""
import re


def _clean(phrase):
    return phrase.strip(" .!?,'\"")


def _perspective(phrase):
    changes = {"i": "you", "i'm": "you're", "i’ve": "you’ve", "i've": "you've",
               "i'll": "you'll", "i’d": "you’d", "my": "your", "me": "you", "myself": "yourself",
               "we": "you", "our": "your"}
    return re.sub(r"\b(?:i'm|i've|i’ve|i'll|i’d|myself|our|my|me|we|i)\b",
                  lambda m: changes[m[0].lower()], _clean(phrase), flags=re.I)


_MIXED = re.compile(r"^(?:i(?:'m| am| feel) )(?P<first>excited|proud|happy|relieved|glad|pleased) "
                    r"(?:about |that |to )?(?P<event>[^?!;]{4,125}?),? (?:but|and yet|and also|and at the same time) "
                    r"(?:(?:i(?:'m| am| feel)|also|still) )*(?P<second>nervous|sad|scared|worried|uneasy|disappointed|guilty|anxious|overwhelmed)"
                    r"(?: (?:about |that |because |over )?(?P<detail>[^?!;]{2,120}?))?[.!]?$", re.I)
_CONTRAST = re.compile(r'(?P<a>[^.;?!]{2,65}?) (?:is|would be|seems|feels) (?P<x>[^.;?!]{2,80}?)'
                       r'\s*[,;.]?\s+(?:whereas|while|but) (?P<b>[^.;?!]{2,65}?) (?:is|would be|seems|feels) '
                       r'(?P<y>[^.;?!]{2,80})[.;!?]', re.I)
_AXIS = (
    ('cost', r'cheap\w*|inexpensive|affordable|lower cost|less expensive|saves? money', r'expensive|costly|pric\w*|costs? more', r'cost|money|budget|price|affordability|save money'),
    ('time', r'fast\w*|quick\w*|short\w*|saves? time', r'slow\w*|long\w*|takes? more time', r'time|speed|duration|fast|quick'),
    ('noise', r'quiet\w*|calm\w*|peaceful', r'nois\w*|loud\w*', r'noise|quiet|peace'),
    ('flexibility', r'flexib\w*|adjustable|cancel\w*', r'rigid|fixed|nonrefundable|inflexible', r'flexib\w*|chang\w*|cancel\w*'),
    ('space', r'roomy|spacious|bigger|larger', r'cramped|smaller|tiny', r'space|room|siz\w*'),
)
_PRIORITY = re.compile(r'(?:i (?:care|worry) most about|my (?:main|top|first|biggest) (?:priority|concern) is|'
                       r'what matters most (?:to me )?is|i prioritize|i prioritise) ([^?.!]{1,50})|'
                       r'([a-z -]{1,24}) matters most', re.I)


def _word(pattern, s):
    return re.search(r'\b(?:' + pattern + r')\b', s, re.I)


def reply(text):
    plain = text.replace('’', "'")
    if re.search(r'\b(?:first|prioriti[sz]e|start with|goes before|which order)\b', plain, re.I):
        # Capture a stated dependency, retaining both the action and the work it unlocks.
        dependency = re.search(r"(?:^|[.!?] |, )(?:i|we) (?:have to|need to|must|should) "
                               r"(?P<step>[\w' -]{3,85}?) (?:before|so that) (?P<next>(?:i|we|they|he|she|"
                               r"(?:my |our |the |a )[\w -]{2,32}?) can [\w' -]{2,65})(?=[,.;!?]|$)", plain, re.I)
        if dependency and not re.search(r"\b(?:not|unless|can't|cannot|instead|except)\b", dependency[0], re.I):
            step, effect = dependency['step'].strip(), _perspective(dependency['next'])
            if not re.search(r'\b(?:and|or|then)\b',step+' '+effect,re.I):
                return f'{step[:1].upper()+step[1:]} first. That is the prerequisite you named: once it is done, {effect}.'
    if m := _MIXED.fullmatch(plain):
        event = _perspective(m['event'])
        detail = _perspective(m['detail']) if m['detail'] else None
        if detail:
            return f'Both feelings can fit together. There’s something to feel {m["first"].lower()} about in “{event}”, and “{detail}” is weighing on you. Which part would you like to talk through first?'
        return f'It makes sense to feel both {m["first"].lower()} and {m["second"].lower()} about {event}. What part has you feeling {m["second"].lower()}?'
    pair = _CONTRAST.search(plain)
    priority = _PRIORITY.search(plain)
    if not pair or not priority or not re.search(r'\b(?:which|choose|pick|recommend|better|decide)\b', plain, re.I):
        return None
    labels = [_clean(pair[k]) for k in ('a', 'b')]
    if any(len(label.split()) > 6 for label in labels) or re.search(r"\b(?:not|no|hardly|never|unless)\b", plain, re.I):
        return None
    preferred = priority[1] or priority[2]
    applicable = [row for row in _AXIS if _word(row[3], preferred)]
    if len(applicable) != 1:
        return None
    axis, plus, minus, _ = applicable[0]
    descriptions = [pair['x'], pair['y']]
    signs = [int(bool(_word(plus, x))) - int(bool(_word(minus, x))) for x in descriptions]
    if signs[0] == signs[1] or max(signs) <= 0:
        return None
    i = signs.index(max(signs))
    return (f'I’d pick {labels[i]} given your priority of {axis}. You described it as {descriptions[i]}, '
            f'while {labels[1-i]} is {descriptions[1-i]}. If that priority changes, it is worth weighing them again.')
