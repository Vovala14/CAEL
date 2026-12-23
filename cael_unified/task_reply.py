"""Bounded role reader for responses to an already known task field.

Resolve a single asserted count, its unit and its source span. Verb roles
distinguish a count assertion from an unrelated event involving that count.
"""
from dataclasses import dataclass
import re

from . import grammar, followups
from .turn_clauses import mask_quotes
from .word_math import STRICT, value
from .quantity_graph import singular


@dataclass(frozen=True)
class CountFact:
    quantity: int
    unit: str
    span: tuple[int, int]
    revision: bool
    predicate: tuple[str, ...]


# These are quantity/participation relations, not domains. A departure,
# cancellation, receipt, loss, or other event is deliberately not a count.
_QUANTITY_VERBS = frozenset("be have need require expect take last use buy order get plan come attend join stay participate".split())
_AUXILIARIES = frozenset("will shall do".split())
_ADVERBS = frozenset("only just exactly".split())
_NONASSERTED = re.compile(r"(?i)\b(?:maybe|might|could|would|if|unless|perhaps|approximately|about|roughly|not|never|or|either)\b|n[’\x27]t\b")
_COURTESY = re.compile(r"(?i)[,\s]+(?:please|thanks|thank you)[.!]*$")
_COUNT = re.compile(rf"(?i)(?<![\w.])(?P<count>{STRICT})(?:\s+(?P<unit>[a-z]+))?\b")


def _predicate(text):
    words=re.findall(r"[a-z]+",text.casefold())
    verbs=tuple(grammar.base_verb(word) for word in words if word not in _ADVERBS)
    if not verbs or not set(verbs)<=_QUANTITY_VERBS|_AUXILIARIES or not set(verbs)&_QUANTITY_VERBS:
        return None
    return verbs


def count_fact(text):
    """Read one confirmed count in a fragment or a simple declarative clause."""
    if "?" in text or mask_quotes(text)!=text or _NONASSERTED.search(text):
        return None
    correction=followups.CORR.match(text)
    start=correction.end() if correction else 0
    # Leading and trailing punctuation/courtesy do not change a source fact.
    start+=len(text[start:])-len(text[start:].lstrip(" ,:\t"))
    body=text[start:].strip(" .!")
    courtesy=_COURTESY.search(body)
    if courtesy:
        body=body[:courtesy.start()]
    matches=list(_COUNT.finditer(body))
    if len(matches)!=1:
        return None
    match=matches[0]
    quantity=value(match["count"])
    if quantity!=int(quantity) or not 0<quantity<=1000000:
        return None
    before=body[:match.start()].strip()
    after=body[match.end():].strip()
    unit=singular(match["unit"].casefold()) if match["unit"] else ""
    verbs=()
    if before:
        subject, _, words=grammar.subject_and_verbs(before)
        if not subject:
            return None
        verbs=_predicate(" ".join(words[len(subject.split()):]))
        if verbs is None:
            return None
    if after:
        trailing=_predicate(after)
        if trailing is None or before or not unit:
            return None
        verbs=trailing
    return CountFact(int(quantity),unit,(start+match.start(),start+match.end()),bool(correction),verbs)


def affirmation(text):
    """Whether the user confirms or rejects a specific already-asked question."""
    from .chat_extra import YES
    text=text.strip(" ,.!?").casefold()
    if YES.fullmatch(text) or re.fullmatch(r"correct|that[’\x27]s right",text):
        return True
    if re.fullmatch(r"no|not that|never mind",text):
        return False
    return None
