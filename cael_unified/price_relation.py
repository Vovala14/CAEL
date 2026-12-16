"""Infer the relationship of already grounded prices independently of their values."""

from dataclasses import dataclass
from decimal import Decimal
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
    r"\b(?:which|who|choose|pick|select|advise|recommend|suggest|go with|go for|opt for|would you|should (?:i|we)|recommendations?|votes?|picks?|suggestions?|advice|verdict|preference|thoughts?|your (?:choice|call|take|decision))\b",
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


@dataclass(frozen=True)
class Operand:
    value: Decimal
    rate: str
    role: str
    span: tuple[int, int]
    exclusive: bool = False


def bound_role(left, right):
    """Only a modifier governing this amount can turn it into a ceiling."""
    lead = re.search(
        r"\b(?P<cue>budget|cap|limit|ceiling|maximum|up to|at most|under|below|less than|"
        r"no more than|cannot exceed|can spend|available|i have|we have)"
        r"\s*(?:(?:of|is|:|=)\s*)?$",
        left,
        re.I,
    )
    if lead:
        return "bound", lead["cue"].lower() in {"under", "below", "less than"}
    if re.match(r"\s+(?:budget|cap|limit|ceiling|maximum)\b", right, re.I):
        return "bound", False
    if re.search(r"\b(?:above|over|at least|more than|minimum|floor)\s*$", left, re.I):
        return "unsupported", False
    return "amount", False


def operands(text, money, rate):
    """Identify occurrences, including repeated prices, before assigning names.

    Only recover simple price sets. Keep bounds separate, decline arithmetic
    when a change of sign, currency, time or multiplier is unaccounted for.
    """
    if re.search(
        r"[-−]\s*\$|[£€¥%+]|[$]\d+,\d|\b(?:owe|owed|debt|income|received|earned|balance|"
        r"credit|rebate|coupon|discount|refund|returned|except|exclude|without|previous|now|was|"
        r"previously|tip|deposit|cashback|replaced|correction|originally|instead|remaining)\b",
        text,
        re.I,
    ):
        return ()
    matches = list(re.finditer(money, text))
    if not 2 <= len(matches) <= 16 or len(matches) != text.count("$"):
        return ()
    result = []
    end = 0
    for match in matches:
        before = text[end : match.start()]
        after = text[match.end() :]
        basis = rate.match(text, match.start())
        role, exclusive = bound_role(before, after)
        if role == "unsupported" or (basis and role == "bound"):
            return ()
        end = basis.end() if basis else match.end()
        result.append(
            Operand(
                Decimal(match[1]),
                (basis[2] or "each").lower() if basis else "flat",
                role,
                (match.start(), end),
                exclusive,
            )
        )
    return tuple(result)


def infer(text):
    """Require a scoped ask. Statements, embedded requests and other metrics stay outside."""
    if (
        len(text) > 3000
        or text.count("$") < 2
        or re.search(
            r'["“”%€£]|\b(?:if|might|maybe|suppose|said|says?|asked|heard|wrote|draft|email|text|compose|write|'
            r"never|not|ignore|instead|why|explain|summari[sz]e|subtract|convert|change|profit|remaining|"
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
    desired = [
        s
        for s in clauses
        if (target := comparison_patterns.desired_output(s))
        and (
            _DISTRIBUTE.search(target)
            or _JOIN.search(target)
            or re.search(
                r"\b(?:total|tally|difference|gap|one|choice|option|alternative|side by side)\b",
                target,
                re.I,
            )
        )
    ]
    asks = [
        s
        for s in clauses
        if _REQUEST.search(s)
        or s in desired
        or re.match(
            r"(?i)^(?:please\s+)?(?:total|tally|rank|tell me|price out|break down)\b", s
        )
    ]
    if not asks:
        return
    join = [s for s in clauses if _JOIN.search(s)]
    separate = [
        s
        for s in asks
        if _DISTRIBUTE.search(s)
        or re.search(
            r"\b(?:break|lay|set|write)\s+(?:it|that|these|those|them)\s+(?:down|out)\b|\bside by side\b",
            s,
            re.I,
        )
        or re.search(
            r"\beach\b(?!\s*[\d$])",
            re.sub(r"\$[\d.]+\s*each\b", "", s, flags=re.I),
            re.I,
        )
    ]
    judgment = [
        s
        for s in asks
        if _JUDGMENT.search(s)
        or (
            s in desired
            and re.search(r"\b(?:one|choice|option|alternative)\b", s, re.I)
        )
    ]
    objective = []
    for s in clauses:
        # Outgoing cost and retained funds have opposite utility directions.
        minimize = (_MIN.search(s) or re.search(r"\b(?:less|least)\b", s, re.I)) and (
            _COST.search(s) or _JUDGMENT.search(s)
        )
        retain = (
            re.search(r"\b(?:keep|save|leave|left|retain|remain|savings)\w*\b", s, re.I)
            and re.search(r"\b(?:more|most|maximum|maximi[sz]e)\b", s, re.I)
            and re.search(
                r"\b(?:cash|money|funds|budget|balance|wallet|pocket|savings|dollars)\b",
                s,
                re.I,
            )
        )
        priority = _COST.search(s) and re.search(
            r"\b(?:matters?|priority|prioriti[sz]e|concern|criterion|deciding|counts?|important|only)\b",
            s,
            re.I,
        )
        if (
            minimize
            or retain
            or priority
            or (
                _COST.search(s)
                and re.search(
                    r"\b(?:care|focus|prioriti[sz]e|key|main|decides?|first|tight|matters?)\b",
                    s,
                    re.I,
                )
            )
            or re.search(
                r"\b(?:frugal|economical|cheaper|cheapest|least expensive)\b", s, re.I
            )
        ):
            objective.append(s)
    alternative = bool(
        re.search(r"\b(?:either|versus|vs|alternatives?|or)\b", text, re.I)
    )
    if any(re.search(r"\b(?:difference|gap)\b", s, re.I) for s in asks):
        return Relation("difference", tuple(asks))
    if not join and not alternative and not judgment and not separate:
        # A requested aggregate is distinct from a flat-price annotation.
        join = [
            s
            for s in asks
            if re.search(
                r"\b(?:tally|total|spent|spend)\b",
                re.sub(r"\$[\d.]+\s+(?:in\s+)?total\b", "", s, flags=re.I),
                re.I,
            )
        ]
    if join:
        # A bare total cannot license pooling alternatives with distinct rates.
        if not any(_JOIN.search(s) for s in join) and re.search(
            r"\$\d+(?:\.\d+)?\s*(?:per\b|each\b|/|an?\s)", text, re.I
        ):
            return Relation("uncertain", tuple(join))
        if separate or judgment or alternative:
            return Relation("uncertain", tuple(join))
        return Relation("bundle", tuple(join))
    if separate and not judgment:
        return Relation("itemize", tuple(separate))
    if (
        (judgment or any(s in objective for s in asks if s not in desired))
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
