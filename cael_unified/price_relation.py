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


@dataclass(frozen=True)
class ExpenseLine:
    price: Decimal
    quantity: int | None
    rate: str
    price_span: tuple[int, int]
    quantity_span: tuple[int, int] | None = None
    price_turn: int = -1
    quantity_turn: int = -1


def expense_reference(text):
    """An explicit reference to an earlier billing deliverable."""
    return re.search(r'(?i)\s+for\s+(?:the|that|our|my)\s+(?:[a-z-]+\s+){0,3}'
                     r'(?:bill|total|booking|cost|estimate|invoice)[.!]?\s*$',text)


def _same_billed_unit(unit, expected, predicate=()):
    from . import dictionary
    from .quantity_graph import singular
    if unit==singular(expected):
        return True
    actual= dictionary.senses(unit,'noun')[0][:1]
    target= dictionary.senses(expected,'noun')[0][:1]
    if not actual or not target:
        return False
    if actual[0][7]==target[0][7]:
        return True
    # A generic human count alone cannot replace a specific role (teachers,
    # students, drivers). An explicit participation event can identify the
    # billed role where that role's meaning is participation itself.
    if unit in ('person','people') and set(predicate)&{'come','attend','join','participate'}:
        return bool(re.search(r'(?i)\b(?:participat\w*|attend\w*|takes? part|present)\b',target[0][1]))
    return False


def expense_revision(lines, text, turn, *, adjacent):
    """Bind one asserted quantity to one compatible line in an active ledger.

    A bare answer is only eligible immediately after a missing-count
    question. A deferred edit must explicitly identify a billing task.
    """
    from dataclasses import replace
    from .task_reply import count_fact

    text = text.strip()
    reference=expense_reference(text)
    if not adjacent and not reference:
        return None
    asserted=count_fact(text[:reference.start()] if reference else text)
    if not asserted:
        return None
    unit = asserted.unit
    pending = [i for i,line in enumerate(lines) if line.rate and line.quantity is None]
    if not unit:
        if not adjacent or len(pending) != 1:
            return None
        candidates = pending
    else:
        candidates = [i for i,line in enumerate(lines) if line.rate and _same_billed_unit(unit,line.rate,asserted.predicate)
                      and (line.quantity is None or asserted.revision or reference)]
    if len(candidates) != 1:
        return None
    index = candidates[0]
    return tuple(replace(line, quantity=asserted.quantity, quantity_span=asserted.span, quantity_turn=turn)
                 if i==index else line for i,line in enumerate(lines))


def expense_ledger(text, money, rate):
    """Compile additive expenses with unambiguous, individually bound rates.

    The question must request one aggregate. A ceiling is evidence about
    affordability, never an expense. Every rate must have its own quantity.
    """
    from .quantity_graph import singular
    from .turn_clauses import clauses
    from .word_math import STRICT, value

    asks=[clause for clause in clauses(text) if _REQUEST.search(clause.text) and
          (_COST.search(clause.text) or _JOIN.search(clause.text) or
           re.search(r'(?i)\b(?:total|owes?|owed|billed|amount due)\b',clause.text))]
    if not asks:
        return ()
    if _MIN.search(text) or _DISTRIBUTE.search(text):
        return ()
    if re.search(r'(?i)["“”£€¥%]|\b(?:or|versus|vs|which|compare|cheaper|pick|choose|separately|respectively|'
                 r'if|unless|maybe|might|instead|not|no|without|less|difference|more than|refund|discount|tax|change|remaining|left|'
                 r'write|draft|list|explain|said|says|split|deposit|tip|credit|each total)\b|n[’\x27]t\b|[-−]\s*\$', text):
        return ()
    # "Owe" is a different financial relationship in a fact, but is an
    # ordinary request for the total payable when inside the final ask.
    priced_text=list(text)
    for clause in asks:
        for word in re.finditer(r'(?i)\b(?:owes?|owed)\b',clause.text):
            begin,end=clause.start+word.start(),clause.start+word.end()
            priced_text[begin:end]=" "*(end-begin)
    slots = operands("".join(priced_text), money, rate)
    if len(slots) < 2 or not any(s.rate != "flat" for s in slots):
        return ()
    # Remove price spans while searching for quantities; keep character offsets.
    masked = list(text)
    for slot in slots:
        masked[slot.span[0]:slot.span[1]] = " " * (slot.span[1] - slot.span[0])
    quantity_pattern = re.compile(rf'(?i)(?<![\w.])({STRICT})\s+([a-z]+)\b')
    quantities = []
    for m in quantity_pattern.finditer("".join(masked)):
        number = value(m[1])
        if number is None or number != int(number) or not 0 < number <= 1000000:
            return ()
        quantities.append((int(number), singular(m[2].lower()), m.span()))
    used, lines = set(), []
    for slot in slots:
        if slot.role == "bound":
            continue
        if slot.rate == "flat":
            if not re.search(r'(?i)\b(?:and|plus|also|fee|charge|cost|for|setup|delivery|shipping)\b',
                             text[max(0,slot.span[0]-45):slot.span[1]+25]):
                return ()
            lines.append(ExpenseLine(slot.value, 1, "", slot.span))
            continue
        if slot.rate == "each":
            # Local grammatical adjacency establishes what is being priced.
            candidates = [q for q in quantities if q[2][1] <= slot.span[0] and
                          re.fullmatch(r'(?i)\s*(?:at|for|costs?|are|were|priced at|@\s*)?\s*',
                                       text[q[2][1]:slot.span[0]])]
        else:
            candidates = [q for q in quantities if q[1] == singular(slot.rate)]
        if not candidates and not quantities:
            # A rate is not a charge until the billed count is known.
            lines.append(ExpenseLine(slot.value, None, slot.rate, slot.span))
            continue
        if len(candidates) != 1:
            return ()
        quantity, unit, span = candidates[0]
        if span in used:
            return ()
        used.add(span)
        lines.append(ExpenseLine(slot.value, quantity, unit, slot.span, span))
    if set(q[2] for q in quantities) != used or not lines:
        return ()
    for start, end in used:
        masked[start:end] = " " * (end-start)
    if re.search(r'\d', "".join(masked)):
        return ()
    return tuple(lines)


def bound_role(left, right):
    """Only a modifier governing this amount can turn it into a ceiling."""
    # Possession governs an inventory when the complement is a coordinated
    # list. A separate clause or an explicit limit still denotes a bound.
    possession = re.search(
        r"\b(?:i|we)\s+(?:(?:only|currently|still|just|already|also)\s+)*have\s*$",
        left,
        re.I,
    )
    if possession:
        if re.match(r"\s*(?:,|(?:and|or|versus|vs)\b)\s*\$", right, re.I):
            scope = re.split(r"[;!?]|\.(?!\d)", right, 1)[0]
            if re.search(
                r"\b(?:to spend|available|left|budget|limit|ceiling|cap)\b", scope, re.I
            ):
                return "unsupported", False
            return "amount", False
        return "bound", False
    lead = re.search(
        r"\b(?P<cue>budget|cap|limit|ceiling|maximum|up to|at most|under|below|less than|"
        r"no more than|cannot exceed|can spend|available)"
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
        r"credit|rebate|coupon|discount|refund|returned|except|exclude|without|previous|now|"
        r"was(?!\s+(?:quoted|offered|given|shown|charged|billed)\b)|"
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


def parallel_owners(text, slots):
    """Bind parallel subjects to their own predicates, never across a price."""
    owners = []
    end = 0
    for slot in slots:
        prefix = text[end : slot.span[0]]
        end = slot.span[1]
        if slot.role != "amount":
            continue
        clause = re.split(
            r"[;.!?,:\n]|\b(?:and|or|versus|vs|while|whereas|but)\b", prefix, flags=re.I
        )[-1].strip()
        match = re.fullmatch(
            r"(?:(?:the|an?)\s+)?([a-z][\w'-]*(?:\s+[a-z][\w'-]*){0,2})"
            r"\s+(?:is|costs?|charges?|runs?|asks?|quotes?|offers?)\s*(?:a flat(?: rate of)?)?",
            clause,
            re.I,
        )
        if not match or re.search(
            r"\b(?:i|we|you|he|she|it|they|my|our|each|both|that|there|this|price|budget|limit|total)\b",
            match[1],
            re.I,
        ):
            return ()
        owners.append((match[1], slot))
    if len(owners) >= 2 and len({name.casefold() for name, _ in owners}) == len(owners):
        return tuple(owners)
    return ()


def priority_order(text):
    """Directional priority is between two attributes, not two dollar values."""
    for clause in re.split(r"[.;!?\n]", text):
        m = re.search(
            r"\b(?:care about|value|prefer|prioriti[sz]e)\s+([a-z]+(?:\s+[a-z]+)?)\s+"
            r"(more than|less than|over|above)\s+([a-z]+(?:\s+[a-z]+)?)\s*$",
            clause,
            re.I,
        )
        if m and not re.search(r"\b(?:not|never|if|unless)\b|n['’]t\b", clause, re.I):
            first, second = (
                (m[3], m[1]) if m[2].lower() == "less than" else (m[1], m[3])
            )
            if bool(_COST.search(first)) != bool(_COST.search(second)):
                return first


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
    priority = priority_order(text)
    if priority and judgment:
        return Relation(
            "rank" if _COST.search(priority) else "other_priority", (priority,)
        )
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
    if unit == "person":
        # A partitive headcount can supply a person rate, never a rate per
        # room, seat or day. Keep this normalization local to demand reading.
        partitive = comparison_patterns.numeric_surface(text, {"of"})
        count = re.fullmatch(
            r"(?:actually[,\s]+)?(?:there (?:are|will be) |for )?([1-9]\d{0,5})\s+of\s+(?:us|them|you)[.!]?",
            partitive,
            re.I,
        )
        if count and not re.search(r"\b(?:half|quarter|a|an)\b", text, re.I):
            return f"{count[1]} {plural}"
    chars = list(normalized)
    for m in re.finditer(r"\ban?\b", text, re.I):
        chars[m.start() : m.end()] = text[m.start() : m.end()]
    return "".join(chars)
