"""Compile scoped user clauses into evidence shared by request discovery and dispatch."""
from dataclasses import dataclass, field
from decimal import Decimal
import re

from . import decision_facts as df
from .turn_clauses import clauses, mask_quotes
from .word_math import ONES

_TENTATIVE = re.compile(r"(?i)\b(?:if|maybe|might|perhaps|suppose|hypothetically|reportedly|would be|could be)\b")
_ENTITY = r"[A-Z][\w-]*(?:['’]s)?(?: [A-Z][\w-]*(?:['’]s)?)*(?: [a-z][\w-]*){0,2}"
_RELATION_VERB = r'(?i:will|is|becomes?|gets?|has|seats?|holds|fits|costs?|comes|offers?|arrives?|delivers?|needs?|lacks|at)'
_HEAD = re.compile(rf'^(?:(?i:the|option)\s+)?(?P<name>{_ENTITY})\s+(?P<body>{_RELATION_VERB}\b.+)')
_PRICE_OWNER = re.compile(rf'^{df.AMOUNT}\s+(?i:for)\s+(?:(?i:the)\s+)?({_ENTITY})\s*$')
_ACCESS_OWNER = re.compile(rf'\b(?i:at|into|to)\s+(?:(?i:the)\s+)?({_ENTITY})(?=\s+(?i:is|are|has)\b|$)')
_READY = re.compile(rf'(?i)\b(?:finish(?:ed)?|complete(?:d)?|ready|available)\s+(?:by\s+|on\s+)?({df.DATE})\b')
_REQUIRED = {'must','need','needs','required','require','has','have'}
_SPEND = {'budget','cost','spend','pay','purchase','cap','afford','ceiling','limit'}
_CAP = {'under','below','within','up','maximum','max','budget','cap','ceiling','limit','less','spend','beyond','over'}
_DEADLINE = re.compile(rf'(?i)\b(by|before|no later than)\s+({df.DATE})\b')
_LATEST = re.compile(rf'(?i)\b(?:later than|after)\s+({df.DATE})\b[^.?!]*\b(?:too late|unacceptable|won.t work)\b')
_COUNT = r'(?:\d+|' + '|'.join(ONES) + r')'
_GROUP = re.compile(rf'(?i)^({_COUNT})\s+(?:people|guests|attendees|participants)\b')
_SEATING = re.compile(rf'(?i)\b(?:(?:at least|minimum of)\s+({_COUNT})\s+(?:seats|places)|seats?\s+(?:at least|a minimum of)\s+({_COUNT}))\b')
_OPTION_DECLARATION = re.compile(rf'^(?:(?i:the)\s+)?({_ENTITY})\s+(?i:is (?:also )?(?:an|another) (?:option|alternative))(?!\w)')
_ACCESS = {'stairs','steps','wheelchair','step-free'}
_FIND = {'choose','choice','pick','recommend','recommendation','decide','fits','fit','works','work','sense','qualifies','eligible','use','suits'}
_NON_ENTITY = {'i','we','our','my','the','which','what','everyone','there','the only way','it','this','that','her','his','their','your','its','should','would','could','can','do','does','is','are','will','shall','budget','price','cost','limit','deadline','correction','update','actually','never','scratch','make','oops','sorry','wait','no','not','just','also','change'}
_TOKEN = re.compile(r"[\w-]+")
_HEADERS = {
    'name': 'name', 'option': 'name', 'candidate': 'name', 'a': 'name', 'alternative': 'name',
    'price': 'cost', 'cost': 'cost', 'seats': 'seats', 'capacity': 'seats',
    'ready': 'arrival', 'available': 'arrival', 'arrival': 'arrival', 'delivery': 'arrival',
    'access': 'access', 'accessibility': 'access',
}
_MONEY = re.compile(r'(?i)(?:(USD|EUR|GBP|CAD|AUD|JPY|[$€£])\s*(\d+(?:,\d{3})*(?:\.\d+)?)|'
                    r'(\d+(?:,\d{3})*(?:\.\d+)?)\s*(USD|EUR|GBP|CAD|AUD|JPY))')
_LABELLED = re.compile(r'^([\w][\w -]{0,55}?)\s*[:—–]\s*(.+)$')
_BOUND_LEAD = {'budget','maximum','max','minimum','min','cap','limit','before','by','choices','options','alternatives','prices'}
_ASK_VERBS = {'go','lean','take','recommend','pick','choose','fits','qualifies','option','works','meet','meets'}
_COMPARATIVE = {'which','what','either','both','better','recommend','recommendation','decide'}
# A judgement question can request a choice without an explicit choosing verb.
_JUDGEMENT = re.compile(
    r'(?i)^(?:what|which)(?: one)?\s+(?:is|seems|looks|(?:would|might) be)\s+'
    r'(?:the|a|your|our)\s+(?:most\s+)?'
    r'(?:best|better|sensible|wise|wiser|wisest|prudent|safer|safest|sound|right|reasonable|'
    r'smart(?:er|est)?|logical|practical|strongest)\s+'
    r'(?:choice|option|move|call|decision|pick|bet)\b'
    r'(?:\s+(?:here|for (?:me|us)|under (?:these|those) (?:limits|constraints)))?'
    r'(?:\s*,?\s*and why)?\s*\?$')



@dataclass
class Evidence:
    limits: dict = field(default_factory=dict)
    options: dict = field(default_factory=dict)
    current: tuple = ()
    intent_span: tuple = ()
    clauses: list = field(default_factory=list)
    sources: dict = field(default_factory=dict)
    currencies: dict = field(default_factory=dict)
    currency: str = ''
    blocker: str = ''
    conflicts: dict = field(default_factory=dict)
    preference: str | None = None
    option_conflicts: dict = field(default_factory=dict)
    reported_choice: bool = False
    reported_spans: tuple = ()
    speech_act: str = ""


def _terms(text):
    return set(_TOKEN.findall(text.casefold()))


# A constraint is something the choice must satisfy, never something chosen:
# a name whose head noun is a bound word (or that opens with a bound
# modifier) names a limit, not an option.
_CONSTRAINT_HEAD = {'budget','cap','ceiling','limit','maximum','max','minimum','min','deadline',
                    'cutoff','allowance','threshold','spend','spending','floor'}
_CONSTRAINT_MODIFIER = {'max','maximum','min','minimum','upper','lower','spending','total'}


def _names_constraint(name):
    words = name.casefold().split()
    return bool(words) and (words[-1] in _CONSTRAINT_HEAD or words[-1] in _COST_PART or
                            (words[0] in _CONSTRAINT_MODIFIER and len(words) > 1 and
                             words[-1] in _CONSTRAINT_HEAD | {'price','cost','amount'}))


# Which fact does a new amount change? Each amount belongs to one owner: an option's price, a cost
# part ("fuel fee", "deposit"), a cost shared by every option ("either way"), or the user's own
# spending capacity. Only the last one may replace the budget.
_COST_PART = {'fee','fees','deposit','deposits','permit','tax','taxes','tip','tips','charge','charges','surcharge',
              'toll','tolls','shipping','postage','fine','penalty','insurance','commission','markup'}
_SHARED = re.compile(r"(?i)\b(?:either\s+way|whichever|regardless|no\s+matter|both\s+of\s+them|for\s+both|"
                     r"same\s+(?:for\s+)?(?:both|either|all|any))\b")
_CAPACITY = re.compile(r"(?i)\b(?:spend|spending|money|afford|budget|cap|limit|max(?:imum)?|allowance|"
                       r"go\s+(?:up\s+)?to|can\s+do|(?:have|got|has)\s+(?:only\s+|just\s+)?\$|chipped\s+in|stretch)\b")
_ADD_ON = re.compile(r"(?i)\b(?:on\s+top|extra|additional|plus|added|surcharge|on\s+top\s+of)\b")


def _names_option(text, options):
    folded = text.casefold()
    return any(re.search(rf'\b{re.escape(key)}\b', folded) for key in options)


def _changes_budget(text, revised, options):
    """True when the clause's new amount is the user's spending capacity, not a price or a cost part."""
    words = _terms(text)
    if words & _COST_PART or _SHARED.search(text) or _names_option(text, options):
        return False
    if _CAPACITY.search(text) and (words & {'i','we','my','our','me','us','budget','money'} or revised):
        return True
    # A bare restatement ("make that $45", "no wait, $28") revises the last bound.
    return revised and not re.search(r'(?i)\b(?:the|a|an)\s+[a-z]+', re.sub(r'(?i)\b(?:make|scratch)\s+(?:that|it)\b', '', text))


_AUXILIARY = {'can','could','will','would','should','may','might','must','shall','does','did','do','has','have','had',
              'is','was','are','were','also','only','still','now','then'}


def _clean_name(name):
    """An option name never ends in an auxiliary: "Boltline can deliver" names Boltline."""
    words = (name or '').split()
    while len(words) > 1 and words[-1].casefold() in _AUXILIARY:
        words.pop()
    return ' '.join(words)


def _record_option(options, name, values, declared=False):
    name = _clean_name(name)
    if (not name or (not values and not declared) or name.casefold().split()[0] in _NON_ENTITY
            or _names_constraint(name)):
        return
    label, evidence = options.setdefault(name.casefold(), (name, {}))
    evidence.update(values)


def _money(text):
    match = _MONEY.search(text)
    if not match:
        return None
    before, first, second, after = match.groups()
    return Decimal((first or second).replace(',', '')), (before or after).upper()


def _attribute(key, value):
    if key == 'cost':
        money = _money(value)
        return {'cost': money[0], 'currency': money[1]} if money else {}
    if key == 'seats':
        count = re.search(r'\b\d+\b', value)
        return {'seats': int(count[0])} if count else {}
    if key == 'arrival':
        day = re.search(rf'(?i)\b({df.DATE})\b', value)
        return {'arrival': day[1].casefold()} if day else {}
    return df._measure(value)


def _table(parts):
    """Consume labelled columns by role, preserving identity when reordered."""
    header = ()
    for part in parts:
        if '|' not in part.text:
            header = ()
            continue
        cells = [item.strip(' .!?') for item in part.text.strip().strip('|').split('|')]
        fields = tuple(_HEADERS.get(item.casefold()) for item in cells)
        if 'name' in fields and any(field and field != 'name' for field in fields):
            header = fields
        elif header and len(cells) == len(header) and not re.fullmatch(r'[-: ]+', cells[header.index('name')]):
            name = cells[header.index('name')]
            values = {}
            for key, value in zip(header, cells):
                if key and key != 'name':
                    values.update(_attribute(key, value))
            if name:
                yield part, name, values


def _remember_option(frame, facts, name, fields, span, correction=False):
    name = _clean_name(name)
    if _names_constraint(name):
        return
    for field, value in fields.items():
        key = (name.casefold(), field)
        previous = facts.get(key)
        if previous is None or correction:
            frame.option_conflicts.pop(key, None)
        elif previous != value:
            frame.option_conflicts[key] = (previous, value)
        facts[key] = value
        frame.sources.setdefault(f'option.{key[0]}.{field}.claims', []).append(span)


def _compact_bounds(text):
    """Compact requirements express an operator and its typed operand."""
    words = _terms(text)
    first = next(iter(_TOKEN.findall(text.casefold())), '')
    money = _money(text)
    owned_cap = bool(words & {'budget','ceiling','cap','maximum','max','limit'})
    spending_bound = bool(words & _SPEND and words & {'under','below','within','less','over','beyond'})
    limits = {}
    if money and (owned_cap or spending_bound):
        limits.update(budget=str(money[0]), cost_exclusive=bool(words & {'under','below','less'}))
    count = re.search(r'(?i)\b(?:(?:minimum(?: of)?|at least)\s+(\d+)\s+seats?|(\d+)\s+seats?\s+minimum)\b',text)
    if count:
        limits['seats'] = int(count[1] or count[2])
    # "We're a group of 12", "there are 12 of us", "a party of 12": everyone needs a place
    group = re.search(r"(?i)\b(?:(?:a\s+)?(?:group|party|team|family)\s+of\s+(\d+)|(?:there\s+(?:are|will\s+be)|we\s+are|we['’]re)\s+(\d+)"
                      r"(?:\s+of\s+us|\s+people|\s+guests)?\b|(\d+)\s+of\s+us)\b", text)
    if group and 'seats' not in limits:
        limits['seats'] = int(group[1] or group[2] or group[3])
    cutoff = _DEADLINE.search(text)
    dated_bound = re.search(rf'(?i)\b(?:deadline|cutoff)\s*(?:is|to|:|=)?\s*({df.DATE})\b', text)
    if cutoff and (first in _BOUND_LEAD or words & _REQUIRED):
        limits.update(deadline=cutoff[2].casefold(), deadline_exclusive=cutoff[1].casefold() == 'before')
    elif dated_bound:
        limits.update(deadline=dated_bound[1].casefold(), deadline_exclusive=False)
    return limits, money[1] if money and 'budget' in limits else ''


def _labels(part):
    found = _LABELLED.fullmatch(re.sub(r'^(?:[-*•]|\d+[.)])\s+', '', part.text).strip(' .!?'))
    if not found or found[1].casefold() in _BOUND_LEAD | _NON_ENTITY:
        return '', {}
    if found[1].split()[0].casefold() in ONES or found[1].split()[0].isdigit():
        return '', {}                     # "Two quotes for painting: ..." is a heading over the list, not an option
    label, body = found.groups()
    if len(_MONEY.findall(body)) > 1 and re.match(r"\s*(?:the\s+)?[A-Z][\w-]*\s+(?:is|was|costs?|at|for|charges)\b", body):
        return '', {}                     # "Flights: SkyHop is $380, AirLark is $410" heads a list of options
    label = re.sub(r'(?i)^option\s+', '', label, count=1)
    fields = df._measure(body)
    if money := _money(body):
        fields.update(cost=money[0], currency=money[1])
    if capacity := re.search(r'(?i)\b(?:capacity\s*[:=]?\s*(\d+)|(\d+)\s+seats?)\b', body):
        fields['seats'] = int(capacity[1] or capacity[2])
    return label, fields


def _relations(text):
    values = {}
    words = _terms(text)
    if money := re.search(df.AMOUNT, text):
        # "don't want to pay more than $35": a negated "more than" on spending is the same ceiling as "at most"
        capped = words & _CAP or ('more' in words and _NEGATED.search(text))
        if words & _SPEND and capped:
            values['budget'] = str(Decimal(money[1].replace(',', '')))
            values['cost_exclusive'] = bool(words & {'under','below','less'})
    cutoff = _LATEST.search(text)
    if cutoff:
        values.update(deadline=cutoff[1].casefold(), deadline_exclusive=False)
    if words & _REQUIRED:
        count = _SEATING.search(text)
        if not count and words & {'seats','seating','sit','capacity'}:
            count = _GROUP.match(text)
        if count:
            token = next(group for group in count.groups() if group).casefold()
            values['seats'] = int(token) if token.isdecimal() else ONES[token]
        deadline = _DEADLINE.search(text)
        if deadline and words & {'ready','finished','complete','completed','available','arrive','delivery','by','before'}:
            values.update(deadline=deadline[2].casefold(), deadline_exclusive=deadline[1].casefold() == 'before')
    if words & _REQUIRED and words & _ACCESS:
        if ({'stairs','steps'} & words and {'without','no'} & words) or 'step-free' in words:
            values['step_free'] = True
        if 'wheelchair' in words:
            values['wheelchair'] = True
    return values



# Keep entity, relation and value separate when facts are fronted or inverted.
_PROPERTY = r'(?:(?:quoted|asking)\s+)?(?:price|cost)|(?:handover|delivery|arrival|pickup|collection|ready)(?:\s+(?:date|day))?'
_PROPERTY_OWNER = re.compile(rf'^(?i:the\s+)?(?P<property>{_PROPERTY})\s+(?i:for|of)\s+(?P<owner>{_ENTITY})'
                             r'\s+(?i:is|will be|comes to|runs to|has changed to)\s+(?P<value>.+)$')
_OWNER_PROPERTY = re.compile(rf'^(?i:for)\s+(?P<owner>{_ENTITY})\s*,\s*(?i:the\s+)?(?P<property>{_PROPERTY})'
                             r'\s+(?i:is|will be|comes to|runs to)\s+(?P<value>.+)$')
_VALUE_OWNER = re.compile(rf'^(?P<value>(?i:{df.DATE}))\s+(?i:is|will be)\s+(?i:the\s+)?'
                          rf'(?P<property>{_PROPERTY})\s+(?i:for|of)\s+(?P<owner>{_ENTITY})$')
_LAST_ACCEPTED = re.compile(rf'(?i)\b({df.DATE})\s+is\s+the\s+(?:last|latest)\s+(?:day|date)\s+'
                            r'(?:we|i)\s+can\s+(?:take|accept|receive|collect|pick up)\b')
_UPDATE = re.compile(r'(?i)^(?:actually|correction|update)\s*[:,]\s*')


def _property_claim(text):
    clause = _UPDATE.sub('', text.strip(' .!?'))
    for shape in (_PROPERTY_OWNER, _OWNER_PROPERTY, _VALUE_OWNER):
        match = shape.fullmatch(clause)
        if match:
            kind = _terms(match['property'])
            field = 'cost' if kind & {'price', 'cost'} else 'arrival'
            return match['owner'], _attribute(field, match['value'])
    return '', {}


_REPORT = re.compile(
    r"(?i)^(?:they|he|she|(?:the\s+)?[\w-]+(?:\s+[\w-]+){0,3})\s+"
    # A third-person subject may carry an auxiliary or aspect verb before the reporting verb.
    r"(?:(?:keeps?|kept|is|was|are|were|has been|have been|will|would)\s+)?"
    r"(?:tell(?:s|ing)?|told|ask(?:s|ed|ing)?|say(?:s|ing)?|said|reports?|reads?|describes?|explains?|"
    r"wonder(?:s|ed|ing)?|debat(?:es|ed|ing)|decid(?:es|ed|ing)|choos(?:es|ing)|chose|pick(?:s|ed|ing)|"
    r"weigh(?:s|ed|ing)|torn)\b")
_REQUEST_SUBJECT = re.compile(
    r'(?i)^(?:(?:please\s+)|(?:can|could|will|would)\s+you\s+|'
    r'(?:i|we)\s+(?:need|want|would like)\s+you\s+to\s+)?')


def _reduce_to_one(text):
    """Recognize a direct request by its verb, object and endpoint."""
    body = _REQUEST_SUBJECT.sub('', text, count=1)
    words = _terms(body)
    return (re.match(r'(?i)^(?:narrow|reduce|shortlist|filter)\b', body)
            and words & {'these','those','this','list','options','alternatives','choices','candidates'}
            and words & {'one','single'})


_PRICED_NAME = re.compile(rf"\b([A-Z][\w-]*(?:\s+[A-Z][\w-]*)*)\s+(?:at|for|costing|priced\s+at)\s+{df.AMOUNT}")


def _priced_names(text):
    """"Talkmore at $35 and Linkup at $25": a capitalised name right before its price."""
    return [(found[1], {'cost': Decimal(found[2].replace(',', ''))}) for found in _PRICED_NAME.finditer(text)
            if found[1].casefold().split()[0] not in _NON_ENTITY]


def _reported_comparison(original, masked):
    words = _terms(original)
    if not words & {'which','whether','choose','pick','option','recommend','take','fits',
                    'choosing','chooses','picking','deciding','decides','between','torn'}:
        return False
    if not masked.strip(' .!?'):
        return True
    # An interrogative pronoun can itself be the subject of a measurement.
    # Keep reports with an explicit speaker on the ordinary attribution path.
    if re.match(r'(?i)^\s*(?:who|which|what)(?:\s+one)?\s+weighs?\s+(?:the\s+)?(?:least|most|less|more|fewest)\b', masked):
        return False
    if re.match(r'(?i)^(?:i|we|please|can|could|would|will|choose|pick|select|recommend|'
                r'tell|show|identify|rank|narrow|reduce|shortlist|filter|explain)\b', masked):
        return False
    found = _REPORT.match(masked)
    if found and re.search(r"(?i)\b(?:i|we)\s+(?:(?:should|shall|can|could|do|would|will|must)\s+)?(?:ask|tell|say|request)\w*\b",
                           found[0]):
        return False                    # "Which table should we ask for?": the speaker's own question, not a report
    return bool(found)


def _alternative_cap(text):
    words = _terms(text)
    if not words & {'budget','cap','ceiling','limit','maximum'}:
        return None
    amounts = list(_MONEY.finditer(text))
    if len(amounts) != 2 or not re.fullmatch(r'(?i)\s+or\s+', text[amounts[0].end():amounts[1].start()]):
        return None
    return tuple((str(value), unit) for value, unit in (_money(match[0]) for match in amounts))


def _selection_reference(text):
    """A directive can ask for selection without an interrogative sentence."""
    words = _terms(text)
    return (not _TENTATIVE.search(text)
            and re.match(r'(?i)^(?:please\s+)?(?:tell|show|say|identify|select)\b', text)
            and 'which' in words
            and bool(words & {'take','choose','recommend','pick','works','fits','qualifies','meets'}))


def _entity_relation(text):
    stripped = text.strip(' .!?')
    if price := _PRICE_OWNER.fullmatch(stripped):
        return price[2], {'cost': Decimal(price[1].replace(',', ''))}
    if owner := _ACCESS_OWNER.search(stripped):
        terms = _terms(stripped)
        if 'ramp' in terms:
            return owner[1], {'step_free': True}
        if 'only' in terms and {'stairs','steps'} & terms:
            return owner[1], {'step_free': False}
    if _GROUP.match(stripped):
        return '', {}
    match = _HEAD.match(stripped)
    if not match:
        return '', {}
    name, body = match['name'], match['body']
    if name.casefold().split()[0] in _NON_ENTITY:
        return '', {}
    values = df._measure(body)
    if ready := _READY.search(body):
        values['arrival'] = ready[1].casefold()
    # First-person and imperative relations belong to the user's constraints.
    if _terms(body) & {'must','required','should'}:
        return '', {}
    return name, values


# One entity-to-value association per unit. The subject is a name (or a definite noun phrase before a copula or price verb);
# the predicate's single amount is its price and its single day is its ready/arrival day, whatever verb joins them.
_NAMED_SUBJECT = re.compile(
    r"^(?:(?i:the|option)\s+)?(?P<name>[A-Z][\w-]*(?:\s+(?:[A-Z][\w-]*|[A-Z0-9]))*)(?:['’]s)?\s+(?P<body>[a-z][\w'’-]*\b.*)$")
_PHRASE_SUBJECT = re.compile(r"^(?i:the)\s+(?P<name>[a-z][\w-]*(?:\s+[a-z][\w-]*){0,2}?)\s+(?P<body>(?:is|was|costs?|comes)\b.*)$")
# A word right after the subject that cannot open a predicate: the capitalised word was an imperative or a preposition's object.
_NOT_PREDICATE = {'me', 'us', 'you', 'him', 'her', 'them', 'it', 'the', 'a', 'an', 'between', 'with', 'for', 'of', 'to',
                  'or', 'and', 'if', 'whether', 'which', 'at', 'in', 'on', 'from', 'about', 'into', 'by', 'up', 'out'}
# Attribute nouns name a property of an option ("the quoted price is $42"), never the option itself.
_ATTRIBUTE = r'(?:price|prices|cost|costs|quote|quotes|rate|rates|fee|fees|total|budget|date|day|deadline|delivery|handover|arrival|pickup)'
_ATTRIBUTE_NP = re.compile(rf'(?i)(?:^|\s){_ATTRIBUTE}$')
_UNSTATED = re.compile(r"(?i)\b(?:price|prices|rate|rates|quote|quotes|cost|costs|fee|fees)\b")
_NEGATED = re.compile(r"(?i)\b(?:not|no|never|yet)\b|n['’]t\b")
_CORRECTED = re.compile(r"(?i)^(?:(?:no\s+)?wait|sorry|oops|oh|scratch\s+that|never\s*mind|change\s+of\s+plans?|update)\b"
                        r"|\bactually\b|\bmake\s+(?:that|it)\b|\bI\s+meant\b")


def _subject_values(text):
    """Return (name, values, declared) for a unit whose subject is an option and whose predicate carries its values."""
    clause = _UPDATE.sub('', text.strip(' .!?'))
    match = _NAMED_SUBJECT.match(clause)
    phrase = False
    if not match or match['name'].casefold() == 'the':
        match = _PHRASE_SUBJECT.match(clause)       # "The blue tent is $140": "The" opens a noun phrase, not a name
        phrase = True
    if not match:
        return '', {}, False
    name, body = match['name'], match['body']
    if _ATTRIBUTE_NP.search(name):
        return '', {}, False
    head = name.casefold().split()[0]
    if body.split()[0].casefold() in _NOT_PREDICATE or head in _NOT_PREDICATE or head in _NON_ENTITY or head in ONES or head.isdigit() \
            or re.fullmatch(r'(?:any|no|every|some)(?:thing|one|body|where)|none|all|each|either|neither|both|another|other', head):
        return '', {}, False
    words = _terms(body)
    if words & {'i', 'we', 'my', 'our'} or (words & _SPEND and words & _CAP):
        return '', {}, False          # the speaker's own bound, not a fact about the option
    values = df._measure(body)
    amounts = [found for found in _MONEY.finditer(body)
               if not re.search(r'(?i)\bnot\s*$', body[max(0, found.start() - 5):found.start()])]
    if 'cost' not in values and len(amounts) == 1:
        values['cost'] = _money(amounts[0][0])[0]
    if values.get('cost') is not None and len(amounts) >= 1:
        values['currency'] = _money(amounts[0][0])[1]
    days = {day.casefold() for day in re.findall(rf'(?i)\b({df.DATE})\b', body)}
    # A bare day after a common noun dates an event ("the seminar is on Tuesday"); only a named option's
    # lone day is when it can happen ("Maple Dental can see me Thursday").
    if 'arrival' not in values and len(days) == 1 and not _NEGATED.search(body) and not phrase:
        values['arrival'] = days.pop()
    declared = not values and bool(_UNSTATED.search(body)) and bool(_NEGATED.search(body))
    return name, values, declared


# Entities followed by a bracketed amount: "between Coreflex ($45) and Pulse ($29)".
_BRACKETED = re.compile(rf"(?:(?i:the)\s+)?([A-Z][\w-]*(?:\s+[A-Z][\w-]*)*)\s*\(\s*{df.AMOUNT}\s*\)")


def _judgement_span(frame, turn, parts):
    if len(frame.options) < 2:
        return ()
    relevant = {'cost' if field == 'budget' else 'arrival' if field == 'deadline' else field
                for field in frame.limits if not field.endswith('_exclusive')}
    if frame.preference:
        relevant.add(frame.preference)
    if not any(relevant.intersection(fields) for _, fields in frame.options.values()):
        return ()
    if 'deadline' in frame.limits:
        date_evidence = [span for key, spans in frame.sources.items()
                         if key == 'limit.deadline' or key.endswith('.arrival') for span in spans if span[0] == turn]
        # An unbound date can supersede the stored deadline. Leave it for the existing fallback.
        for part in parts:
            for date in re.finditer(rf'(?i)\b{df.DATE}\b', part.text):
                if not any(start <= part.start + date.start() and part.start + date.end() <= end
                           for _, start, end in date_evidence):
                    return ()
    return next(((turn, part.start, part.end) for part in parts if _JUDGEMENT.fullmatch(part.text)), ())


# A clause may coordinate several relations ("A costs $5 and the B costs $8, and I can spend $6").
# A new unit starts where the next conjunct opens with its own subject: an option head, a priced
# owner, a first-person speaker, or a bound noun. Everything else stays with the unit before it.
_JOIN = re.compile(r'\s*[,:;]\s*(?:(?:and|but|while|whereas)\s+)?|\s+(?:and|but|while|whereas)\s+', re.I)
_UNIT_START = re.compile(
    rf'(?:(?:(?i:the|option)\s+)?(?P<name>{_ENTITY})\s+{_RELATION_VERB}\b'
    rf'|{df.AMOUNT}\s+(?i:for)\b'
    r'|(?i:i|we|my|our)\b'
    r'|(?i:the\s+)?(?i:budget|cap|ceiling|limit|deadline|maximum)\b'
    # any named subject followed by its predicate ("Coatco quoted", "Steer Right asks"), or "the green tent is"
    rf"|(?:(?i:the)\s+)?[A-Z][\w-]*(?:\s+(?:[A-Z][\w-]*|[A-Z0-9]))*(?:['’]s)?\s+(?!(?:{'|'.join(sorted(_NOT_PREDICATE))})\b)[a-z]"
    rf'|(?i:the)\s+(?!(?:[a-z][\w-]*\s+){{0,2}}{_ATTRIBUTE}\s)[a-z][\w-]*(?:\s+[a-z][\w-]*){{0,2}}?\s+(?:is|was|costs?|comes)\b)')


def _units(part):
    from .turn_clauses import Clause
    cuts = []
    for join in _JOIN.finditer(part.text):
        if not join.start() or join.end() >= len(part.text):
            continue
        marker = _UPDATE.match(part.text)
        if marker and marker.end() >= join.end():
            continue  # "Correction: the X is $5" keeps its update marker
        head = _UNIT_START.match(part.text, join.end())
        if head and not (head['name'] and head['name'].casefold().split()[0] in _NON_ENTITY):
            cuts.append((join.start(), join.end()))
    if not cuts:
        yield part
        return
    begin = 0
    for stop, resume in cuts + [(len(part.text), None)]:
        piece = part.text[begin:stop]
        lead = len(piece) - len(piece.lstrip())
        piece = piece.strip()
        if piece:
            yield Clause(piece, part.start + begin + lead, part.start + begin + lead + len(piece))
        begin = resume


# Alternatives named by a determiner phrase carry their price inline: "the blue bag for $60 or the grey one at $85".
_INLINE_OPTION = re.compile(
    rf"(?i)(?:^|\b(?:get|buy|choose|pick|take|book|order|between|with|or)\s+)(?:the|a|an)\s+"
    rf"(?P<name>[\w-]+(?:\s+[\w-]+){{0,3}}?)\s*(?:,\s*)?(?:for|at|costing)\s+{df.AMOUNT}")


def _inline_options(text):
    found = []
    for piece in re.split(r'(?i)\s*,\s*(?=(?:or\s+)?(?:the|a|an)\b)|\s+(?=or\s+(?:the|a|an)\b)', text):
        match = _INLINE_OPTION.search(piece)
        if match:
            found.append((match['name'], {'cost': Decimal(match[2].replace(',', ''))}))
    return found if len(found) >= 2 else []


# A user's own interrogative with a deontic modal asks what to do; with two bound options it asks for a selection.
_ADVICE_QUESTION = re.compile(
    r"(?i)^(?:(?:so|and|but|then|ok|okay)\s*,?\s+)?"
    r"(?:(?:which|what|where|who)\b(?:\s+[\w'’-]+){0,4}?\s+(?:should|shall|ought|would you|do you|could you)\b"
    r"|(?:should|shall)\s+(?:i|we)\b[^?]*\bor\b)[^.!]*\?\s*$")


def compile_evidence(messages):
    """Collect option facts and user bounds from asserted clauses before reading the ask."""
    result = Evidence()
    users = [(index, msg['content']) for index,msg in enumerate(messages) if msg['role']=='user']
    active_choice = False
    for turn, text in users:
        act = ()
        correction_span = ()
        reported = False
        segments = tuple(clauses(mask_quotes(text)))
        result.clauses.extend((turn, part.text) for part in clauses(text))
        if turn == users[-1][0]:
            result.current = tuple(clauses(text))
        rows = {}
        same_turn = {}
        option_values = {}
        turn_conflicts = {}
        for part, name, values in _table(segments):
            if _TENTATIVE.search(part.text):
                continue
            _record_option(rows, name, values, declared=True)
            span = (turn, part.start, part.end)
            _remember_option(result, option_values, name, values, span)
            result.sources[f'option.{name.casefold()}.declared'] = [span]
            for field in values:
                result.sources[f'option.{name.casefold()}.{field}'] = [(turn, part.start, part.end)]
        # The row reader retains support for existing lists and paired parentheticals.
        asserted = list(mask_quotes(text))
        for part in segments:
            if _TENTATIVE.search(part.text):
                asserted[part.start:part.end] = ' ' * (part.end - part.start)
        asserted_text = ''.join(asserted)
        row_spans = {}
        for label, values in df.facts_from_turn(asserted_text, spans=row_spans).values():
            _record_option(rows, label, values)
        bounds = df.extra_limits(asserted_text)
        for (label, key), (start, end) in row_spans.items():
            if label in rows:
                result.sources[f'option.{label}.{key}'] = [(turn, start, end)]
        for part in segments:
            words = _terms(part.text)
            original = text[part.start:part.end]
            if _reported_comparison(original, part.text):
                # The choice is someone else's, but the prices given with it are still facts.
                reported = True
                for found in _BRACKETED.finditer(part.text):
                    if found[1].casefold().split()[0] not in _NON_ENTITY:
                        _record_option(rows, found[1], {'cost': Decimal(found[2].replace(',', '')), 'currency': '$'},
                                       declared=True)
                for name, values in _inline_options(part.text) or _priced_names(part.text):
                    _record_option(rows, name, dict(values, currency='$'), declared=True)
                continue
            comparison = words & {'which','either'} and words & _ASK_VERBS
            direct = words & {'recommend','recommendation'} and (words & {'please','your','option','one'} or '?' in part.text)
            # "Help me choose between X and Y", "Pick the X or the Y for me": a selection verb over named alternatives
            imperative = re.match(r"(?i)^(?:please\s+)?(?:(?:help|let)\s+(?:me|us)\s+|(?:can|could|would)\s+you\s+)?"
                                  r"(?:pick|choose|select|decide)\b[^.?!]*\b(?:between|or)\b", part.text)
            # "Which bike?", "Which plan gives me more data?": an interrogative "which"
            # over the open alternatives asks for one of them.
            which = re.match(r"(?i)^(?:(?:so|ok|okay|and|then|now|well)\b[,\s]*)?which\b[^.!?]*\?", part.text)
            # "She'll decide tonight": a statement about someone else's choice asks nothing of us.
            third_party = (not part.text.rstrip().endswith('?') and
                           re.match(r"(?i)^(?:he|she|they|it)(?:['’]ll|['’]s|['’]re|\b)|^(?:my|his|her|their|our)\s+"
                                    r"(?!budget|limit|cap|deadline)[a-z]+\s+(?:is|was|will|has|keeps|wants|needs)\b", part.text))
            if third_party:
                pass
            elif comparison or direct or imperative or which or _selection_reference(part.text) or _reduce_to_one(part.text) or (
                    words & _FIND and words & _COMPARATIVE) or (
                    _ADVICE_QUESTION.match(part.text) and not _TENTATIVE.search(part.text)):
                act = (turn, part.start, part.end)
            if _TENTATIVE.search(part.text):
                continue
            for name, values in _inline_options(part.text):
                _record_option(rows, name, dict(values, currency='$'), declared=True)
                _remember_option(result, option_values, name, values, (turn, part.start, part.end))
                result.sources[f'option.{name.casefold()}.cost'] = [(turn, part.start, part.end)]
            for found in _BRACKETED.finditer(part.text):
                name = found[1]
                if name.casefold().split()[0] in _NON_ENTITY:
                    continue
                values = {'cost': Decimal(found[2].replace(',', ''))}
                _record_option(rows, name, dict(values, currency='$'), declared=True)
                _remember_option(result, option_values, name, values, (turn, part.start, part.end))
                result.sources[f'option.{name.casefold()}.cost'] = [(turn, part.start + found.start(), part.start + found.end())]
            # Each option relation is read in its own unit, so a fact stays with the option that owns it.
            # A revision cue governs its whole clause: "Never mind the $35, I can do $45".
            clause_revised = bool(_CORRECTED.search(part.text))
            for part in _units(part):
                if _TENTATIVE.search(part.text):
                    continue
                span = (turn, part.start, part.end)
                corrected = _UPDATE.match(part.text)
                content = part.text[corrected.end():] if corrected else part.text
                label, values = _property_claim(content)
                if not values:
                    label, values = _labels(part)
                if not values:
                    label, values = _entity_relation(content)
                declared = False
                if not values:
                    label, values, declared = _subject_values(content) if not label else (label, values, False)
                    if declared:
                        _record_option(rows, label, {}, declared=True)
                        result.sources[f'option.{label.casefold()}.declared'] = [span]
                revised = corrected or _CORRECTED.search(part.text) or clause_revised
                if label and 'cost' in values and _ADD_ON.search(part.text) and _terms(part.text) & _COST_PART:
                    # "Boxline charges a $40 fuel fee on top": a cost part adds to the option's price.
                    prior = option_values.get((label.casefold(), 'cost'),
                                              result.options.get(label.casefold(), ('', {}))[1].get('cost'))
                    if prior is not None:
                        values = dict(values, cost=prior + values['cost'])
                        revised = True
                if revised and label.casefold() in result.options and values:
                    correction_span = span
                if alternative := _alternative_cap(content):
                    turn_conflicts['budget'] = alternative
                if label and 'cost' in values and 'currency' not in values:
                    money = _money(part.text)
                    if money:
                        values['currency'] = money[1]
                assertion = _OPTION_DECLARATION.match(part.text.rstrip('.!?'))
                if assertion:
                    _record_option(rows, assertion[1], {}, declared=True)
                    result.sources[f'option.{assertion[1].casefold()}.declared'] = [span]
                extracts = df.extra_limits(part.text)
                accepted = _LAST_ACCEPTED.search(part.text)
                if not label or accepted:
                    confirmed = _relations(part.text)
                    if accepted:
                        confirmed.update(deadline=accepted[1].casefold(), deadline_exclusive=False)
                    fragments = re.split(r'(?i)(?:,\s*|\s+and\s+)(?=(?:the\s+)?(?:budget|cap|ceiling|deadline|cutoff|minimum|at least)\b)', part.text)
                    for fragment in fragments:
                        facts, unit = _compact_bounds(fragment)
                        confirmed.update(facts)
                        if unit:
                            result.currency = unit
                        for field in ('budget','deadline','seats'):
                            if field not in facts:
                                continue
                            value = (facts[field], unit if field == 'budget' else '')
                            prior = same_turn.setdefault(field, value)
                            if prior != value:
                                turn_conflicts[field] = (prior, value)
                    extracts.update(confirmed)
                    bounds.update(extracts)
                    current = bounds.get('budget', result.limits.get('budget'))
                    if 'budget' not in extracts and current is not None and _changes_budget(
                            part.text, bool(revised or clause_revised), result.options):
                        fresh = {str(Decimal(a.replace(',', ''))) for a in re.findall(df.AMOUNT, part.text)} - {str(current)}
                        if len(fresh) == 1:
                            extracts['budget'] = bounds['budget'] = fresh.pop()
                            extracts['cost_exclusive'] = bounds['cost_exclusive'] = bool(
                                _terms(part.text) & {'under','below','less'})
                    if revised and set(extracts) & {'budget','deadline','seats','wheelchair','step_free'}:
                        correction_span = span
                for key in extracts:
                    field = 'cost' if key == 'budget' else key
                    result.sources[f'limit.{field}'] = [span]
                _record_option(rows, label, values)
                if label.casefold() in rows:
                    _remember_option(result, option_values, label, values, span,
                                     correction=bool(revised))
                for key in values:
                    if label.casefold() in rows:
                        result.sources[f'option.{label.casefold()}.{key}'] = [span]
        result.limits.update(bounds)
        for field in same_turn:
            result.conflicts.pop(field, None)
        result.conflicts.update(turn_conflicts)
        for label, values in rows.values():
            currency = values.pop('currency', '')
            if currency:
                result.currencies[label.casefold()] = currency
            _record_option(result.options, label, values, declared=True)
        if turn == users[-1][0]:
            masked = mask_quotes(text)
            result.reported_spans = tuple(
                (part.start, part.end) for part in result.current
                if _reported_comparison(part.text, masked[part.start:part.end]))
            result.reported_choice = (reported or bool(result.reported_spans)) and not act
            if act and len(result.options) >= 2:
                result.speech_act = 'selection request'
            elif active_choice and correction_span and len(segments) == 1:
                act = correction_span
                result.speech_act = 'active choice correction'
            elif result.reported_choice:
                result.speech_act = 'reported choice'
            result.intent_span = act
        elif act and len(result.options) >= 2:
            active_choice = True
    if result.conflicts:
        field, (first, second) = next(iter(result.conflicts.items()))
        noun = {'budget':'budget','deadline':'deadline','seats':'minimum seating'}[field]
        a, b = (' '.join(str(item) for item in value if item) for value in (first, second))
        result.blocker = f'Which {noun} should I use, {a} or {b}?'
    from .message_tasks import _comparison_priority
    result.preference = _comparison_priority('\n'.join(part for _, part in result.clauses
                                                    if not _TENTATIVE.search(part) and mask_quotes(part) == part))
    if not result.preference:
        for _, clause in result.clauses:
            if _TENTATIVE.search(clause) or mask_quotes(clause) != clause:
                continue
            words = _terms(clause)
            if words & {'prefer','prioritize','preferably','take','favor'} and words & {'lower','lowest','cheaper','cheapest'} and words & {'price','cost'}:
                result.preference = 'cost'
    if users and not result.intent_span and not result.reported_choice:
        last_turn, last_text = users[-1]
        result.intent_span = _judgement_span(result, last_turn, tuple(clauses(mask_quotes(last_text))))
    return result
