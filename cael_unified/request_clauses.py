"""Compile scoped user clauses into evidence shared by request discovery and dispatch."""
from dataclasses import dataclass, field
from decimal import Decimal
import re

from . import decision_facts as df
from .turn_clauses import clauses, mask_quotes

_TENTATIVE = re.compile(r"(?i)\b(?:if|maybe|might|perhaps|suppose|hypothetically|reportedly|would be|could be)\b")
_ENTITY = r'[A-Z][\w-]*(?: [A-Z][\w-]*)*(?: [a-z][\w-]*){0,2}'
_HEAD = re.compile(rf'^(?:(?i:the|option)\s+)?(?P<name>{_ENTITY})\s+(?P<body>(?i:will|is|becomes?|gets?|has|costs?|comes|offers?|arrives?|delivers?|needs?|lacks)\b.+)')
_PRICE_OWNER = re.compile(rf'^{df.AMOUNT}\s+(?i:for)\s+(?:(?i:the)\s+)?({_ENTITY})\s*$')
_ACCESS_OWNER = re.compile(rf'\b(?i:at|into|to)\s+(?:(?i:the)\s+)?({_ENTITY})(?=\s+(?i:is|are|has)\b|$)')
_READY = re.compile(rf'(?i)\b(?:finish(?:ed)?|complete(?:d)?|ready|available)\s+(?:by\s+|on\s+)?({df.DATE})\b')
_REQUIRED = {'must','need','needs','required','require','has','have'}
_SPEND = {'budget','cost','spend','pay','purchase','cap','afford','ceiling','limit'}
_CAP = {'under','below','within','up','maximum','max','budget','cap','ceiling','limit','less','spend'}
_DEADLINE = re.compile(rf'(?i)\b(by|before|no later than)\s+({df.DATE})\b')
_ACCESS = {'stairs','steps','wheelchair','step-free'}
_FIND = {'choose','choice','pick','recommend','recommendation','decide','fits','fit','works','work','sense','qualifies','eligible','use','suits'}
_NON_ENTITY = {'i','we','our','my','the','which','what','everyone','there','the only way','it','this','that','budget','price','cost','limit','deadline'}
_TOKEN = re.compile(r"[\w-]+")
_COMPARATIVE = {'which','what','either','both','better','recommend','recommendation','decide'}


@dataclass
class Evidence:
    limits: dict = field(default_factory=dict)
    options: dict = field(default_factory=dict)
    current: tuple = ()
    intent_span: tuple = ()
    clauses: list = field(default_factory=list)


def _terms(text):
    return set(_TOKEN.findall(text.casefold()))


def _record_option(options, name, values):
    if not values or name.casefold().split()[0] in _NON_ENTITY:
        return
    label, evidence = options.setdefault(name.casefold(), (name, {}))
    evidence.update(values)


def _relations(text):
    values = {}
    words = _terms(text)
    if money := re.search(df.AMOUNT, text):
        if words & _SPEND and words & _CAP:
            values['budget'] = str(Decimal(money[1].replace(',', '')))
            values['cost_exclusive'] = bool(words & {'under','below','less'})
    if words & _REQUIRED:
        deadline = _DEADLINE.search(text)
        if deadline and words & {'ready','finished','complete','completed','available','arrive','delivery','by','before'}:
            values.update(deadline=deadline[2].casefold(), deadline_exclusive=deadline[1].casefold() == 'before')
    if words & _REQUIRED and words & _ACCESS:
        if {'without','no','step-free'} & words:
            values['step_free'] = True
        if 'wheelchair' in words:
            values['wheelchair'] = True
    return values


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
    match = _HEAD.match(stripped)
    if not match:
        return '', {}
    name, body = match['name'], match['body']
    values = df._measure(body)
    if ready := _READY.search(body):
        values['arrival'] = ready[1].casefold()
    # First-person and imperative relations belong to the user's constraints.
    if _terms(body) & {'must','required','should'}:
        return '', {}
    return name, values


def compile_evidence(messages):
    """Collect option facts and user bounds from asserted clauses before reading the ask."""
    result = Evidence()
    users = [(index, msg['content']) for index,msg in enumerate(messages) if msg['role']=='user']
    for turn, text in users:
        segments = tuple(clauses(mask_quotes(text)))
        result.clauses.extend((turn, part.text) for part in clauses(text))
        if turn == users[-1][0]:
            result.current = tuple(clauses(text))
        rows = {}
        # The row reader retains support for existing lists and paired parentheticals.
        asserted = list(mask_quotes(text))
        for part in segments:
            if _TENTATIVE.search(part.text):
                asserted[part.start:part.end] = ' ' * (part.end - part.start)
        asserted_text = ''.join(asserted)
        for label, values in df.facts_from_turn(asserted_text).values():
            _record_option(rows, label, values)
        bounds = df.extra_limits(asserted_text)
        for part in segments:
            words = _terms(part.text)
            if turn == users[-1][0] and words & _FIND and words & _COMPARATIVE:
                result.intent_span = (turn, part.start, part.end)
            if _TENTATIVE.search(part.text):
                continue
            bounds.update(_relations(part.text))
            _record_option(rows, *_entity_relation(part.text))
        result.limits.update(bounds)
        for label, values in rows.values():
            _record_option(result.options, label, values)
    return result
