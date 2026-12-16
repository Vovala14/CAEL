"""Infer the relationship of already grounded prices independently of their values."""

from dataclasses import dataclass
import re

from . import comparison_patterns


@dataclass(frozen=True)
class Relation:
    operation: str
    evidence: tuple[str, ...]


# An amount labelled 'total' belongs to its owner. Only a request can aggregate.
_REQUEST = re.compile(
    r"\?|\b(?:how much|what|which|show|give|find|compare|compute|calculate|work out|add|sum|recommend|pick|choose|suggest|advise|list)\b",
    re.I,
)
_JOIN = re.compile(
    r"\b(?:combined|altogether|together|grand total|sum|add(?: up)?|in all|total of (?:both|all)|(?:buy|buying|order|ordering|get|getting|purchase|purchasing|need|take|taking) both)\b",
    re.I,
)
_DISTRIBUTE = re.compile(
    r"\b(?:separately|separate|individually|respectively|breakdown|break down|totals|(?:for|with|from|at|of) each|each (?:option|offer|one|cost|charge|total))\b",
    re.I,
)
_JUDGMENT = re.compile(
    r"\b(?:which|who|choose|pick|select|advise|recommend|suggest|go with|go for|opt for|would you|should (?:i|we)|recommendations?|votes?|picks?|suggestions?|advice|verdict|preference|thoughts?)\b",
    re.I,
)
_COST = re.compile(
    r"\b(?:price|costs?|expenses?|bill|money|spend|spending|budget|pay|outlay|cash)\b",
    re.I,
)
_MIN = re.compile(
    r"\b(?:save|saving|cut|reduce|little|low(?:er|est)?|minimum|minimi[sz]e|down|cheap(?:er|est)?|economi[sz]e|economical|affordable)\b",
    re.I,
)


def infer(text):
    """Require a scoped ask. Statements, embedded requests and other metrics stay outside."""
    if (
        len(text) > 3000
        or text.count("$") < 2
        or re.search(
            r'["“”%€£]|\b(?:if|might|maybe|suppose|said|says?|asked|heard|wrote|draft|email|text|compose|write|tell|'
            r"never|not|ignore|instead|why|explain|difference|summari[sz]e|subtract|convert|change|profit|remaining|"
            r"cheaper by|more expensive|refund|shipping|tax|discount|plus|split|twice|times)\b|n[’\x27]t\b",
            text,
            re.I,
        )
    ):
        return
    clauses = [
        s.strip()
        for s in re.split(r"(?<!\d)\.|\.(?!\d)|[;!\n]|(?<=\?)", text)
        if s.strip()
    ]
    asks = [s for s in clauses if _REQUEST.search(s)]
    if not asks:
        return
    join = [s for s in clauses if _JOIN.search(s)]
    separate = [s for s in asks if _DISTRIBUTE.search(s)]
    judgment = [s for s in asks if _JUDGMENT.search(s)]
    objective = []
    for s in clauses:
        # Outgoing cost and retained funds have opposite utility directions.
        minimize = _MIN.search(s) and (_COST.search(s) or _JUDGMENT.search(s))
        retain = (
            re.search(r"\b(?:keep|save|leave|left|retain|remain|savings)\w*\b", s, re.I)
            and re.search(r"\b(?:more|most|maximum|maximi[sz]e)\b", s, re.I)
            and re.search(
                r"\b(?:cash|money|funds|budget|balance|wallet|pocket|savings|dollars)\b",
                s,
                re.I,
            )
        )
        if minimize or retain:
            objective.append(s)
    alternative = bool(
        re.search(r"\b(?:either|versus|vs|alternatives?|or)\b", text, re.I)
    )
    if join:
        if separate or judgment or alternative:
            return Relation("uncertain", tuple(join))
        return Relation("bundle", tuple(join))
    if separate and not judgment:
        return Relation("itemize", tuple(separate))
    if (
        judgment
        and objective
        and not re.search(
            r"\b(?:fastest|quality|quicker|arrival|earlier|better|faster|lightest|highest|largest|value|capacity)\b",
            text,
            re.I,
        )
    ):
        return Relation("rank", tuple(objective + judgment))
    if judgment and not objective:
        return Relation("criterion", tuple(judgment))
    if (
        any(
            re.search(r"\b(?:how much|total|costs?|pay|price|bill|spend)\b", s, re.I)
            for s in asks
        )
        and not judgment
    ):
        return Relation("itemize" if alternative else "uncertain", tuple(asks))


def resolve(text):
    """Only resolve the operation slot on a short, unambiguous response."""
    if len(text) > 100 or re.search(
        r'[\d"$?]|\b(?:not|never|maybe|if|or|instead|draft|write|why)\b', text, re.I
    ):
        return
    modes = set()
    if _JOIN.search(text):
        modes.add("bundle")
    if _DISTRIBUTE.search(text) or re.search(
        r"\b(?:compare|comparison|comparing)\b", text, re.I
    ):
        modes.add("itemize")
    if _MIN.search(text) or re.search(r"\b(?:cheapest|less|least)\b", text, re.I):
        modes.discard("itemize")
        modes.add("rank")
    if len(modes) == 1:
        return Relation(modes.pop(), (text,))


def quantities(text, unit, plural):
    """Normalize cardinal expressions only beside the relevant billing unit.

    A rate article is not a demand of one. Keep source offsets and prices intact.
    """
    if not unit:
        return text
    normalized = comparison_patterns.numeric_surface(text, {unit, plural})
    chars = list(normalized)
    for m in re.finditer(r"\ban?\b", text, re.I):
        chars[m.start() : m.end()] = text[m.start() : m.end()]
    return "".join(chars)
