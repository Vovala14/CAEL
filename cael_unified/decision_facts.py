"""Scope explicit prices, delivery dates and access to the alternative that owns them."""
from datetime import date
from decimal import Decimal
import re

DAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
ALIASES = {day[:3]: day for day in DAYS}
DATE = r'(?:\d{4}-\d\d-\d\d|today|tomorrow|' + '|'.join(DAYS + tuple(ALIASES)) + r')'
AMOUNT = r'\$\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)'
CHOICE_CUE = re.compile(
    r'\b(?:which\b[^.!?\n]{0,65}\b(?:choose|pick|buy|get|book|works?|fits?|meets?|qualifies|suits?|go with|recommend|makes? sense)'
    r'|which\s+(?:one|option)\s*(?:[?,.!]|$)|what (?:would|should) (?:you|i|we) (?:pick|choose|buy)'
    r'|which\b[^.!?\n]{0,45}\bgo with\b|what (?:would|should) (?:you|i|we) go with\b'
    r'|(?:would|should) (?:you|i|we) go with\b[^.!?]{1,65}\bor\b|decide between\b'
    r'|(?:appreciate|welcome|need|want|would like)\s+(?:your|a|the)\s+recommendation\b'
    r'|(?:pick|choose|recommend) (?:one|a|an|the best)\b|help (?:me|us) decide|make (?:a|the) recommendation)\b', re.I)
_ROW = re.compile(
    r'(?P<name>[A-Z][\w-]*(?:[ \t]+[A-Z][\w-]*){0,4})'
    r'(?P<join>[ \t]*(?:[:—–]\s*|\(\s*|(?=\$))|[ \t]+(?=(?i:costs?|runs?|comes to|is|has|lacks|arrives?|delivers?|ships?|available|can|will|with|offers?)\b))')
_SEPARATORS = re.compile(r'(?m)(?:^|\n|;\s*|(?<=[.!?])\s+|,\s+(?:(?:and|or)\s+)?|\s+(?:and|or|while|whereas|but)\s+)'
                         r'(?:[-*•]\s+|\d+[.)]\s+)?(?:(?i:options?|choices|prices|alternatives)\s*:\s*)?'
                         r'(?:(?i:option)\s+)?')
_SUBJECT_STOP = {'i','we','my','our','the','budget','deadline','maximum','max','which','it','this','delivery','nothing','need','must','can'}
_SUGGESTED = re.compile(r'(?i)\b(?:if|maybe|might|perhaps|suppose|reportedly|somebody said|could be)\b')
_PARTS = re.compile(r'\n+|(?<=[.!?])\s+')
_OPTION_REFERENCE = re.compile(r'(?i)^(?:it|its)\b')


def date_key(value):
    if not value:
        return None
    value = value.casefold()
    value = ALIASES.get(value, value)
    if value in DAYS:
        return 'weekday', DAYS.index(value), value.title()
    if value in ('today', 'tomorrow'):
        return 'relative', int(value == 'tomorrow'), value
    clock = re.fullmatch(r'(\d{1,2})(?::(\d\d))?\s*(am|pm|a\.m\.|p\.m\.)', value.strip())
    if clock:                                     # "7:30 pm": a time of day, compared with other times only
        hour = int(clock[1]) % 12 + (12 if clock[3].startswith('p') else 0)
        return 'clock', hour * 60 + int(clock[2] or 0), value.strip()
    rolled = re.fullmatch(r'(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)\s+of\s+next\s+month', value.strip())
    if rolled:                                    # "the 2nd of next month": after every day of this month
        return 'monthday', 31 + int(rolled[1]), value.strip()
    ordinal = re.fullmatch(r'(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)', value.strip())
    if ordinal:                                   # "the 12th": a day of the month everyone is talking about
        return 'monthday', int(ordinal[1]), f"the {value.strip().split()[-1]}"
    named = re.fullmatch(r'(january|february|march|april|may|june|july|august|september|october|november|december)'
                         r'\s+(\d{1,2})(?:st|nd|rd|th)?', value.strip())
    if named:
        months = 'january february march april may june july august september october november december'.split()
        return 'monthname', months.index(named[1]) * 40 + int(named[2]), f"{named[1].title()} {named[2]}"
    try:
        actual = date.fromisoformat(value)
    except ValueError:
        return None
    return 'calendar', actual.toordinal(), actual.isoformat()


def _measure(body):
    if _SUGGESTED.search(body):
        return {}
    values = {}
    price = re.search(AMOUNT, body)
    if price:
        prefix = body[max(0,price.start()-10):price.start()]
        if not re.search(r'\b(?:not|over|under|about)\b', prefix, re.I):
            values['cost'] = Decimal(price[1].replace(',', ''))
    deadline = re.search(rf'\b(?:arriv(?:es|al|e)|deliver(?:s|ed|y)?|ready|available|gets? here|ETA)'
                         rf'\s*(?:is\s+|on\s+|by\s+|:\s*)?\s*({DATE})\b', body, re.I)
    if not deadline:
        deadline = re.search(rf'\b({DATE})\s+(?:arrival|delivery|pickup)\b', body, re.I)
    if deadline:
        values['arrival'] = deadline[1].casefold()
    seats = re.search(r'\b(?:seats?|holds|fits|(?:space|room|capacity)\s+for)\s+(\d+)\b|\b(\d+)\s+seats\b', body, re.I)
    if seats:
        values['seats'] = int(seats[1] or seats[2])
    access = (
        ('wheelchair', r'wheelchair[- ](?:accessible|access|friendly)|accessible\s+by\s+wheelchair'),
        ('step_free', r'step[- ]free(?:\s+(?:access|entrance))?|no\s+steps|ramp\s+(?:at|to)\s+(?:the\s+)?entrance'),
    )
    for field, pattern in access:
        match = re.search(rf'(?i)(?:(?P<neg>\b(?:not|no|without|lacks?)\s+)(?:an?\s+)?)?(?P<fact>{pattern})\b', body)
        if match:
            values[field] = not bool(match['neg'])
    if re.search(r'(?i)\b(?:stairs only|steps only|only stairs|only steps|stairs required|stairs at the only entrance)\b', body):
        values['step_free'] = False
    return values


def facts_from_turn(text, names=(), spans=None):
    """Discover named rows and collect field/value pairs without borrowing an adjacent row."""
    from .turn_clauses import mask_quotes
    text = mask_quotes(text)
    anchors = {}
    for separator in _SEPARATORS.finditer(text):
        match = _ROW.match(text, separator.end())
        if match and match['name'].split()[0].casefold() not in _SUBJECT_STOP:
            anchors[match.start()] = (match['name'], match.end('name'))
    for name in sorted(names, key=len, reverse=True):
        for match in re.finditer(rf'(?<![\w-]){re.escape(name)}(?![\w-])', text, re.I):
            anchors.setdefault(match.start(), (name, match.end()))
    result = {}
    ordered = sorted(anchors)
    for index, start in enumerate(ordered):
        name, end = anchors[start]
        stop = ordered[index+1] if index+1 < len(ordered) else len(text)
        tail = text[end:stop]
        if re.match(r"\s*:\s*(?:the\s+)?[A-Z][\w-]*(?:\s+[A-Z][\w-]*)*\s+(?:is|was|costs?|comes|runs|at|for|charges)\b", tail):
            continue                      # "Flights: SkyHop is $380, ..." heads a list; the named rows own the values
        row, *following = _PARTS.split(tail.strip())
        first_end = end + len(tail) - len(tail.lstrip()) + len(row)
        evidence_end = first_end
        row = re.split(r'(?i)\b(?:my budget|our budget|budget cap|the deadline|which |i need|we need)\b', row, maxsplit=1)[0]
        values = _measure(row)
        for clause in following:
            if not _OPTION_REFERENCE.match(clause):
                break
            if re.search(r'(?i)\b(?:must|requires?|should|has to|needs to)\b', clause):
                break
            additions = _measure(clause)
            if additions:
                start_of_clause = text.find(clause, evidence_end, stop)
                if start_of_clause >= 0:
                    evidence_end = start_of_clause + len(clause)
                values.update(additions)
        if values:
            record = result.setdefault(name.casefold(), (name, {}))
            record[1].update(values)
            if spans is not None:
                for key in values:
                    spans[(name.casefold(), key)] = (start, evidence_end)
    return result


def extra_limits(text):
    """Read explicit hard bounds independently of the order of option descriptions."""
    out = {}
    for clause in re.split(r'[;\n]|(?<=[.!?])\s+|,\s+|\s+(?:and|but)\s+(?=(?:I|we|it|the)\b)', text):
        if _SUGGESTED.search(clause):
            continue
        budget = re.search(rf'(?i)(?:\b(?:budget|cap|ceiling|limit|max(?:imum)?)\s*(?:is|of|:|=)?\s*{AMOUNT}'
                           rf'|{AMOUNT}\s+(?:is\s+(?:(?:my|our|the)\s+)?)?(?:budget|cap|ceiling|maximum|limit)\b'
                           rf'|\b(?:the\s+)?(?:most|max(?:imum)?)\s+(?:I|we)\s+can\s+(?:spend|pay)(?:\s+is)?\s+{AMOUNT}'
                           rf"|\b(?:I|we)\s+have\s+{AMOUNT}\s+to\s+(?:spend|pay)\b"
                           rf"|\b(?:can (?:only |just )?(?:spend|pay)(?: up to)?|can (?:only |just )?afford|ca(?:nnot|n't) (?:go|spend|pay) (?:above|over)|"
                           rf"at most|no more than|nothing over|up to|under|below)\s+{AMOUNT})", clause)
        if budget:
            strict = bool(re.search(r'(?i)\b(?:under|below)\s*\$', budget[0]))
            if not strict or not budget.start() or re.search(r'(?i)\b(?:keep|stay|need|want|must|spend|budget|pay)\b', clause[:budget.start()]):
                value = next(group for group in budget.groups() if group is not None).replace(',', '')
                out['budget'] = value
                out['cost_exclusive'] = strict
        deadline = re.search(
            rf'(?i)\b(?:deadline\s*(?:is|:)?\s*|(?:need|required?|must|has to|have to)\b[^.?!]{{0,45}}?'
            rf'\b(?P<edge>by|before|no later than)\s+|no later than\s+)({DATE})\b', clause)
        cutoff = re.search(rf'(?i)\b({DATE})\s+(?:is|would be)\s+too late\b', clause)
        latest = re.search(rf'(?i)\b({DATE})\s+is\s+the latest\b[^.?!]*\b(?:delivery|arrival|pickup)\b', clause)
        if latest:
            out.update(deadline=latest[1].casefold(), deadline_exclusive=False)
        if deadline or cutoff:
            out['deadline'] = (cutoff[1] if cutoff else deadline[2]).casefold()
            out['deadline_exclusive'] = bool(cutoff or deadline['edge'] == 'before')
        if re.search(r'(?i)\b(?:need|requires?|requirement|must|non[- ]negotiable|required|only)\b', clause):
            if re.search(r'(?i)\bwheelchair\b', clause):
                out['wheelchair'] = True
            if re.search(r'(?i)\b(?:step[- ]free|no steps|without (?:stairs|steps))\b', clause):
                out['step_free'] = True
    return out
