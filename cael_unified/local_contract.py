"""Ground local work in the supplied material before looking for topics.

A rate, the amount charged at checkout and the metric requested for ranking
are distinct. Keep the existing option solver's feasibility checks on totals.
"""

from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
import re

from . import chat_record, compose_text, message_tasks, measured_choice, price_relation, comparison_patterns
from .dictionary import IRREGULAR_PLURAL
from .quantity_graph import singular


@dataclass(frozen=True)
class Offer:
    name: str
    price: Decimal
    size: int = 1
    rate: str = ""


@dataclass(frozen=True)
class Contract:
    action: str
    deliverable: str
    source: tuple = ()
    count: int = 1
    unit: str = ""
    offers: tuple[Offer, ...] = ()
    decision: message_tasks.DecisionRequest | None = None
    missing: str = ""
    external: bool = False
    view: str = ""
    frame: measured_choice.Frame | None = None
    excluded: frozenset[str] = frozenset()
    recipient: str = ""
    relation: price_relation.Relation | None = None
    quantities: tuple[tuple[str, int], ...] = ()
    proof: dict | None = None
    expense_lines: tuple[price_relation.ExpenseLine, ...] = ()


_SUMMARY = re.compile(
    r"(?i)(?:(?:please|could you|can you)\s+)?"
    r"(?:(?:summari[sz]e|sum up|condense)(?:\s+(?:this|that|it|the following|these notes))?"
    r"(?:\s+(?:in|into|as)\s+)?|(?:give me |write )?(?:a )?)"
    r"(?P<count>one|a single|two|three|[123])[- ](?P<shape>bullets?|sentences?|lines?)"
    r"(?: points?)?(?: summary)?"
)
_NUMBER = {"one": 1, "a single": 1, "two": 2, "three": 3}
_MONEY = r"\$(\d{1,8}(?:\.\d{1,2})?)(?!\d|[.,]\d)"
_RATE = re.compile(_MONEY + r"\s*(?:each\b|(?:(?:per|an?)\s+|/\s*)([a-z]+)\b)", re.I)
_AMOUNT = re.compile(r"(?<![$.\d])\b([1-9]\d{0,5})\s+([a-z]+)\b", re.I)
_LABEL = re.compile(
    r"(?:^|[;:,?]\s*|\bor\s+)([a-z][\w-]*(?:\s+[a-z][\w-]*)?)"
    r"\s*(?:at|for|costs?|:|=)\s*" + _MONEY,
    re.I,
)
_BOUND = re.compile(r"\b(?:budget|limit|cap|under|maximum|spend|at most|up to)\b", re.I)
_ASK = re.compile(r"\b(?:which|choose|cheaper|cheapest|less expensive|costs? less|pick|recommend)\b", re.I)


def _summary(text):
    for shape in _SUMMARY.finditer(text):
        before = text[: shape.start()].strip()
        after = text[shape.end() :].strip(" \t")
        if not re.search(r"(?i)summari[sz]e|sum up|condense|summary", shape[0]):
            continue
        if not before and after.startswith((":", "-", "\n")):
            body = after[1:].strip()
        elif before.endswith((".", "!", "?", '"')) and not after.strip(".!?"):
            body = before
        else:
            continue
        count = _NUMBER.get(shape["count"].lower()) or int(shape["count"])
        form = shape["shape"].lower().rstrip("s")
        parts = tuple(compose_text.sentences(" ".join(body.split())))
        if parts and len(parts) <= 64:
            if count > len(parts):
                from .turn_clauses import coordinated_statements
                clauses = tuple(s for sentence in parts for explicit in re.split(r";\s+",sentence) if explicit
                                for s in coordinated_statements(explicit))
                if len(clauses) >= count and form != "sentence":
                    parts = clauses
                else:
                    return Contract(
                        "summarize",
                        form,
                        source=parts,
                        count=count,
                        missing=f"I can extract only {len(parts)} distinct source statements. "
                        + " ".join(parts),
                    )
            return Contract("summarize", form, source=parts, count=count)


_FORMS = {
    form: base
    for base, forms in IRREGULAR_PLURAL.items()
    if base == base.strip()
    for form in (base, *forms.split(" / "))
}


def _noun(word):
    word = word.casefold()
    return _FORMS.get(word, singular(word))


def _plural(unit):
    if unit in IRREGULAR_PLURAL:
        return IRREGULAR_PLURAL[unit].split(" / ")[0]
    if re.search(r"[^aeiou]y$", unit):
        return unit[:-1] + "ies"
    return unit + ("es" if unit.endswith(("s", "x", "z", "ch", "sh")) else "s")


def _matches_unit(noun, unit):
    """The stated billing unit disambiguates plurals with multiple possible stems."""
    return noun.casefold() in (unit, _plural(unit)) or _noun(noun) == unit


_VENDOR = r"(?P<name>[A-Z][\w'-]*(?:\s+[A-Z][\w'-]*)?)\b"
_PRICE_FIRST = re.compile(
    _MONEY + r"\s*(?:(?:per\s+(\w+)|each|flat|total)\s+)?(?:at|from|with|through)\s+" + _VENDOR
)
_FLAT_FIRST = re.compile(
    _VENDOR + r"\s+(?:charges|offers|costs|is)\s+(?:a\s+)?flat(?:\s+(?:fee|rate)(?:\s+of)?)?\s+" + _MONEY
)


def _bind_prices(record, text, turn):
    if len(record.options) >= 2 or not record.wants("decide"):
        return
    # A price attached to a vendor is option evidence even when the speaker
    # precedes the amount. Clear only a budget inferred from that very amount.
    for pattern in (_PRICE_FIRST, _FLAT_FIRST):
        for match in pattern.finditer(text):
            name = match["name"]
            amount = Decimal(match[1] if pattern is _PRICE_FIRST else match[2])
            if record.get(name, "price") is not None:
                continue
            record.add_option(name)
            record.put(name, "price", amount, turn, match[0])
            rate = _RATE.match(match[0])
            record.put(name, "billing", (rate[2] or "each") if rate else "flat", turn, match[0])
            cap = record.constraints().get("budget")
            if (
                cap
                and cap.turn == turn
                and cap.value == amount
                and match[0] in cap.text
                and not _BOUND.search(cap.text)
                and not re.search(r"\b(?:over|maximum|ceiling|only)\b", cap.text, re.I)
            ):
                record.facts.pop(("user", "budget"), None)
                record.facts.pop(("user", "budget_exclusive"), None)
    _labels(record, text, turn)


def _labels(record, text, turn):
    """Only supply unbound labels from a parallel, explicit list of prices."""
    if len(record.options) >= 2 or not record.wants("decide"):
        return
    matches = list(_LABEL.finditer(text))
    if len(matches) < 2 or not re.search(r"\bor\b|[;,]", text, re.I):
        return
    names = [match[1].strip() for match in matches]
    if len(set(map(str.lower, names))) != len(names) or any(
        _BOUND.search(n) or _ASK.search(n) for n in names
    ):
        return
    if not set(map(str.lower, record.options)) <= set(map(str.lower, names)):
        return
    for match, name in zip(matches, names):
        if name.lower() not in (n.lower() for n in record.options):
            record.add_option(name)
            record.put(name, "price", Decimal(match[2]), turn, match[0])
            rate = _RATE.match(text, match.start(2) - 1)
            if rate:
                record.put(name, "billing", rate[2] or "each", turn, rate[0])


def _total(text):
    rates = list(_RATE.finditer(text))
    if (
        len(rates) != 1
        or text.count("$") != 1
        or not re.search(
            r"\b(?:how much|what (?:is|will|would|does|do)|calculate|find the total)\b", text, re.I
        )
    ):
        return
    rate = rates[0]
    rest = text[: rate.start()] + " " + text[rate.end() :]
    quantities = _AMOUNT.findall(rest)
    if len(quantities) != 1 or len(re.findall(r"\d+", rest)) != 1 or re.search(r"[-−]\s*\d", rest):
        return
    count, unit = quantities[0]
    if rate[2] and not _matches_unit(unit, _noun(rate[2])):
        return
    return Contract(
        "calculate", "total", count=int(count), unit=unit, offers=(Offer("", Decimal(rate[1]), rate=unit),)
    )


def expense_contract(lines):
    missing = tuple(dict.fromkeys(line.rate for line in lines if line.quantity is None))
    units = [_plural(unit) if unit != "each" else "items" for unit in missing]
    blocker = "How many " + " and ".join(units) + " should I include in the total?" if missing else ""
    return Contract("calculate", "expense total", expense_lines=lines, missing=blocker)


def _demands(text, unit):
    normalized = price_relation.quantities(text, unit, _plural(unit))
    return {int(n) for n, noun in _AMOUNT.findall(normalized) if _matches_unit(noun, unit)}


def _comparison(messages, users, *, objective=False):
    if objective:
        slots = price_relation.operands(users[-1], _MONEY, _RATE)
        return _offers(messages, users, objective=True, slots=slots)
    relation = price_relation.infer(users[-1])
    # A recognized comparative calculation has a specific operation already.
    # Leave it to the existing arithmetic path instead of asking for a goal.
    if relation and relation.operation == "uncertain" and _DELTA.search(users[-1]):
        return
    if relation and relation.operation not in ("bundle","difference","other_priority") and chat_record.cost_comparison(users[-1]):
        explicit = _offers(messages, users)
        if explicit:
            return explicit
    if relation:
        # Only use current, fully accounted-for offers for an inferred relation.
        current = [dict(role="user", content=users[-1])]
        slots = price_relation.operands(users[-1], _MONEY, _RATE)
        amounts = tuple(s for s in slots if s.role=="amount")
        data = _offers(current, users[-1:], objective=True, slots=slots)
        if data and data.offers and len(data.offers) == (len(amounts) if slots else users[-1].count("$")):
            if relation.operation == "other_priority":
                metric = relation.evidence[0]
                if len(re.findall(r"\b"+re.escape(metric)+r"\b", users[-1], re.I)) == 1:
                    return Contract("decide", "total", missing=f"How do the options compare on {metric}?")
                return
            if relation.operation == "difference":
                if len(data.offers)==2 and not data.missing and not data.excluded:
                    return replace(data, action="explain", relation=relation, view="difference")
                return
            if relation.operation == "rank":
                if not data.excluded and not any(o.rate for o in data.offers):
                    if data.decision.limits:
                        if len(amounts)==len(slots) or not all(re.fullmatch(r"Option \d+",o.name) for o in data.offers):
                            return _offers(messages, users)
                        return replace(data, deliverable="eligible option", relation=relation)
                    standard = _offers(messages, users)
                    if standard:
                        return standard
                    # Already-bound decisions retain the regular choice policy,
                    # including whether to display the supporting comparison.
                    existing = chat_record.build(current)
                    if (existing.last_asks("decide") and len(existing.options) == len(data.offers)
                            and chat_record.to_request(existing).preference):
                        return
                    return replace(data, deliverable="eligible option", relation=relation)
                if any(o.rate for o in data.offers):
                    return replace(data, relation=relation)
            elif relation.operation == "criterion":
                if (any(o.rate for o in data.offers) and not data.decision.limits
                        and not data.decision.unmeasured and not data.excluded):
                    return replace(data, action="clarify", relation=relation)
            elif (not data.decision.limits or (relation.operation=="bundle" and len(amounts)<len(slots))) and not data.excluded and data.deliverable == "total":
                if relation.operation == "uncertain":
                    return replace(data, action="clarify", relation=relation)
                if relation.operation == "bundle":
                    return replace(data, action="calculate", relation=relation)
                return replace(data, action="explain", relation=relation)
    return _offers(messages, users)


def _align_prices(record, text, turn, slots):
    """Reconcile a price-only record when every predicate has a unique subject."""
    if record.gone or record.proposals or not slots:
        return
    bindings = price_relation.parallel_owners(text, slots)
    if bindings and {n.casefold() for n in record.options} <= {n.casefold() for n,_ in bindings}:
        if any(f.turn != turn or field not in ("price", "billing")
               for name in record.options for field, f in record.option_facts(name).items()):
            return
        record.options[:] = [name for name,_ in bindings]
        for name,slot in bindings:
            snippet=text[slot.span[0]:slot.span[1]]
            record.put(name,"price",slot.value,turn,snippet)
            record.put(name,"billing",slot.rate,turn,snippet)
    # Pronouns heading a list are not vendor names. Leave mixed records alone.
    elif len(record.options)==1:
        name=record.options[0]
        facts=record.option_facts(name)
        if (re.fullmatch(r"(?:they|these|those|we|you|there|here)(?:['’](?:re|s|ve))?",name,re.I)
                and set(facts)<= {"price","billing"} and all(f.turn==turn for f in facts.values())):
            record.options.clear()
            for key in facts:
                record.facts.pop((name.casefold(),key),None)


def _attach_occurrences(record, text, turn, slots):
    """Consume each grounded amount once, preserving names where unambiguous."""
    bounds=[s for s in slots if s.role=="bound"]
    slots=tuple(s for s in slots if s.role=="amount")
    remaining = list(slots)
    if len(bounds)>1 or len(slots)<2:
        return
    if not remaining or record.gone or record.proposals:
        return
    if re.search(r"\b(?:deadline|accessible|wheelchair|without|excluded|excluding|cheaper by)\b", text,re.I):
        return
    for name in record.options:
        fact=record.option_facts(name).get("price")
        if not fact or fact.turn != turn:
            return
        match=next((s for s in remaining if s.value==fact.value and text[s.span[0]:s.span[1]] in fact.text),None)
        if not match:
            return
        remaining.remove(match)
    # Repeated unit prices with independent quantities require line-item
    # ownership. Do not apply a global count to them.
    if any(s.rate=="each" for s in remaining) and len(_AMOUNT.findall(text))>1:
        return
    for slot in remaining:
        label=comparison_patterns.position(slots.index(slot))
        if label in record.options:
            return
        snippet=text[slot.span[0]:slot.span[1]]
        record.add_option(label)
        record.put(label,"price",slot.value,turn,snippet)
        record.put(label,"billing",slot.rate,turn,snippet)
    # The generic reader can infer a cap just from first-person possession.
    # Discard that inference only when the whole price list is accounted for.
    bound = record.constraints().get("budget")
    if bounds:
        limit=bounds[0]
        snippet=text[limit.span[0]:limit.span[1]]
        record.put("user","budget",limit.value,turn,snippet)
        record.put("user","budget_exclusive",limit.exclusive,turn,snippet)
    elif (bound and bound.turn == turn and len(slots)==text.count("$") and
            any(s.value==bound.value for s in slots) and not re.search(
                r"\b(?:budget|cap|limit|maximum|ceiling|afford|at most|up to)\b\s*(?:is|of|:)?\s*\d",text,re.I)):
        record.facts.pop(("user","budget"),None)
        record.facts.pop(("user","budget_exclusive"),None)


# calendar periods a price can be quoted per; a bare price in the same list shares the one named
_PERIODS = frozenset(("hour", "day", "night", "week", "fortnight", "month", "year", "term", "semester", "season"))


def _offers(messages, users, *, objective=False, slots=()):
    record = chat_record.build(messages)
    # A comparative objective is sufficient to request a ranking even when
    # the general speech-act reader produced an explanation. Bind it only
    # to a multi-offer record and keep its turn for later edits.
    intent = len(users)-1 if objective else next((i for i in reversed(range(len(users))) if chat_record.cost_comparison(users[i])), None)
    inferred = intent is not None and not record.wants("decide")
    if inferred:
        record.deliverables.append(("decide", intent))
    if not record.wants("decide") or record.last_asks("draft") or record.proposals:
        return
    supplied_count = re.fullmatch(r"(?:actually[,\s]+)?\d+\s+[a-z]+[.!]?", users[-1], re.I)
    ask_turn = max(t for action, t in record.deliverables if action == "decide")
    initial = len(record.options)
    _bind_prices(record, users[ask_turn], ask_turn)
    if not slots and len(users)==1:
        direct = price_relation.operands(users[ask_turn], _MONEY, _RATE)
        if price_relation.parallel_owners(users[ask_turn], direct):
            _align_prices(record, users[ask_turn], ask_turn, direct)
    if slots and len(slots)>=len(record.options):
        _align_prices(record, users[ask_turn], ask_turn, slots)
        _attach_occurrences(record,users[ask_turn],ask_turn,slots)
    recovered = len(record.options) > initial
    if len(record.options) < 2:
        return
    request = chat_record.to_request(record)
    if any(o.cost is None for o in request.options):
        return
    prices = [record.option_facts(o.name)["price"] for o in request.options]
    start = min(ask_turn, *(p.turn for p in prices))
    context = " ".join(users[start:])
    # Only a flat fee belonging to a priced offer is a base price.
    extras = _FLAT_FIRST.sub(" ", context)
    if any("$" not in p.text for p in prices) or re.search(
        r"[£€%]|\b(?:discount|fees?|tax|shipping|plus)\b", extras, re.I
    ):
        return
    # A per-unit ask describes the desired metric. A rate adjacent to
    # an option's own price describes how that option bills the buyer.
    rates = [record.get(o.name, "billing", None) for o in request.options]
    # a "flat" read only because no basis was said ("Pulse is $38") is unknown, unlike "$43 total" or "a one-off $40"
    _FLAT_WORDS = r"(?:total|flat|in\s+all|altogether|one[-\s]off|overall|for\s+the\s+(?:lot|whole))\b"
    def said_flat(option):
        fact = record.option_facts(option.name)["price"]
        amount = re.escape(format(option.cost, 'f').rstrip('0').rstrip('.') if '.' in format(option.cost, 'f') else format(option.cost, 'f'))
        return bool(re.search(rf"(?i)\b{_FLAT_WORDS}", fact.text) or
                    re.search(rf"(?i)[$£€]\s?{amount}(?:\.00)?\s*(?:in\s+|as\s+a\s+|,\s*)?{_FLAT_WORDS}", context))
    rates = [None if r == "flat" and not said_flat(o) else r for o, r in zip(request.options, rates)]
    periods = {_noun(r) for r in rates if r and _noun(r) in _PERIODS}
    if len(periods) == 1 and all(r is None or _noun(r) in periods for r in rates):
        # "Ironhouse is $55 a month and Pulse is $38": a bare price beside a price per period is per the same period
        rates = [r or next(iter(periods)) for r in rates]
    rates = [r or "flat" for r in rates]
    if not record.last_asks("decide") and not record.changed and not supplied_count:
        # A quantity revision can leave every option attribute untouched.
        units = {_noun(rate) for rate in rates if rate not in ("each", "flat")}
        if not (
            re.search(r"\b(?:actually|instead|change|make|correction|now|only)\b", users[-1], re.I)
            and any(_matches_unit(noun, u) for _, noun in _AMOUNT.findall(users[-1]) for u in units)
        ):
            return
    sizes = []
    for option in request.options:
        sizes.append(
            [
                (int(f.value[0]), _noun(f.value[1]))
                for key, f in record.option_facts(option.name).items()
                if key.startswith("qty:") and f.value[0] > 0 and f.value[0] == int(f.value[0])
            ]
        )
    limits = dict(request.limits)
    excluded = set()
    if intent is not None or request.preference == "cost":
        for verb, key in measured_choice._scope(users[ask_turn])[2]:
            if verb == "exclude_set":
                excluded.update(key)
            elif verb in {"exclude", "bar", "omit", "skip", "leave out", "rule out"}:
                excluded.add(key)
            elif verb in {"allow", "restore", "include"}:
                excluded.discard(key)
    excluded = frozenset(excluded)
    if excluded.difference(o.name.lower() for o in request.options):
        return Contract("decide", "total", missing="Which of the listed offers should I exclude?")
    if any(rate != "flat" for rate in rates):
        units = {_noun(rate) for rate in rates if rate not in ("each", "flat")}
        if len(units) > 1:
            # Bind independently by dimension. Never carry a shared scalar across
            # unlike units, or assume an unlabelled "each" means one of them.
            if "each" in rates:
                return Contract("decide", "total", missing="What unit does the price marked ‘each’ cover?")
            bindings = {}
            for unit in sorted(units):
                values = set()
                for source in users[start:]:
                    values = _demands(source, unit) or values
                if len(values) != 1:
                    return Contract("decide", "total", missing=f"How many {_plural(unit)} should I use?")
                bindings[unit] = next(iter(values))
            offers = tuple(Offer(o.name, o.cost, rate=_noun(r) if r != "flat" else "")
                           for o,r in zip(request.options, rates))
            return Contract("decide", "total", offers=offers, quantities=tuple(bindings.items()),
                            decision=replace(request, preference="cost"), excluded=excluded)
        unit = next(iter(units), "")
        count = None
        for text in users[start:]:
            text = price_relation.quantities(text, unit, _plural(unit))
            counts = {
                (int(number), unit or _noun(noun))
                for number, noun in _AMOUNT.findall(text)
                if (
                    _matches_unit(noun, unit)
                    if unit
                    else _noun(noun) != noun.lower() or noun.lower() in _FORMS
                )
            }
            if len(counts) > 1:
                return Contract(
                    "decide", "total", missing="Which quantity should I use to calculate the total?"
                )
            if counts:
                count, unit = counts.pop()
        # "I don't want to pay more than $35 a month" against "$45 a month": a limit not said to be a total is a limit on
        # the same rate the prices are quoted in, so no purchase quantity is needed to compare them
        total_limit = "cost" in limits and any(
            re.search(r"(?i)\b(?:in\s+total|total|altogether|overall|all\s+in|for\s+the\s+(?:whole|entire|lot))\b", text)
            for text in users[start:])
        # one shared rate unit ranks the same way for any quantity, a cheapest-wins goal included
        if not count and all(rate != "flat" for rate in rates) and not total_limit:
            # Identical billing bases allow a comparison without a purchase quantity.
            return Contract(
                "decide",
                "unit price",
                offers=tuple(Offer(o.name, o.cost) for o in request.options),
                unit=unit or "unit",
                decision=request,
                excluded=excluded,
            )
        if unit in ("person", "guest", "attendee", "adult", "passenger", "child", "visitor") and not any(
            o.seats is not None for o in request.options
        ):
            limits.pop("seats", None)
        offers = tuple(
            Offer(o.name, o.cost, rate=(unit or "each") if rate != "flat" else "")
            for o, rate in zip(request.options, rates)
        )
        return Contract(
            "decide",
            "total",
            count=count or 0,
            missing="" if count else f"How many {_plural(unit or 'unit')} should I use for the comparison?",
            unit=unit,
            offers=offers,
            decision=replace(request, limits=limits, preference="cost"),
            excluded=excluded,
        )
    per = re.search(r"\bper\s+([a-z]+)\b|\bunit price\b", context, re.I)
    if per and any(sizes):
        if any(len(values) != 1 for values in sizes) or len({v[0][1] for v in sizes}) != 1:
            return Contract(
                "decide", "unit price", missing="What quantity does each offer include in the same unit?"
            )
        unit = sizes[0][0][1]
        if per[1] and _noun(per[1]) not in ("unit", unit):
            return
        offers = tuple(Offer(o.name, o.cost, size=v[0][0]) for o, v in zip(request.options, sizes))
        return Contract("decide", "unit price", offers=offers, unit=unit, decision=request, excluded=excluded)
    if excluded and not request.unmeasured:
        return Contract("decide", "total", decision=request, excluded=excluded,
                        offers=tuple(Offer(o.name, o.cost) for o in request.options))
    # A draft needs amounts to project into the message. Ordinary flat-price
    # requests retain the shared solver, including its handling of missing facts.
    if objective and not request.unmeasured and not record.gone:
        return Contract("decide", "total", decision=replace(request,preference="cost"),
                        offers=tuple(Offer(o.name,o.cost) for o in request.options))
    if (inferred or chat_record.cost_objective(users[-1])) and not request.unmeasured and not record.gone:
        return Contract(
            "decide",
            "eligible option",
            decision=replace(request, preference="cost"),
            offers=tuple(Offer(o.name, o.cost) for o in request.options),
        )
    if (
        limits.get("seats")
        and any(o.seats is not None for o in request.options)
        and re.search(r"\b\d+ seats?\b", context, re.I)
    ) or recovered:
        if not limits and not request.preference:
            return
        return Contract(
            "decide",
            "eligible option",
            decision=request,
            offers=tuple(Offer(o.name, o.cost) for o in request.options),
        )


def _resume_quantity(messages, users):
    """Bind an answer to the pending quantity slot without rediscovering option names."""
    if len(messages) < 3 or messages[-2]["role"] != "assistant" or len(users) < 2:
        return
    last = users[-1]
    if (
        len(last) > 120
        or not re.search(r"\d", last)
        or re.search(
            r"[?$%=+*/]|\b(?:not|if|maybe|might|instead of|more|less|than|times|add|subtract|budget|limit|calculate|convert|explain|plan)\b",
            last,
            re.I,
        )
    ):
        return
    amounts = _AMOUNT.findall(last)
    bare = re.fullmatch(r"([1-9]\d{0,5})[.!]?", last)
    if not (bare or len(amounts) == 1 and len(re.findall(r"\d+", last)) == 1):
        return
    previous = _comparison(messages[:-2], users[:-1])
    if not (
        previous
        and previous.decision
        and previous.missing
        and previous.offers
        and messages[-2]["content"] == previous.missing
    ):
        return
    if bare:
        count, unit = int(bare[1]), previous.unit
    else:
        number, noun = amounts[0]
        count, unit = int(number), previous.unit or _noun(noun)
        if previous.unit and not _matches_unit(noun, previous.unit):
            return previous
    return replace(previous, count=count, unit=unit, missing="")


_DELTA = re.compile(
    r"(?i)\b(?:how much (?:cheaper|less|more)|how much .*sav(?:e|ing)|(?:price|cost) difference|what.*difference in (?:price|cost))\b"
)
_EDIT = re.compile(r"(?i)\b(?:actually|correction|make (?:that|it)|change|instead|now|update|revised|only)\b")


def _revision(state, text):
    """Return a new contract, leaving the last confirmed inputs intact for previews."""
    if state.quantities:
        for unit, _ in state.quantities:
            text = price_relation.quantities(text, unit, _plural(unit))
    elif state.unit:
        text = price_relation.quantities(text, state.unit, _plural(state.unit))
    text = text.strip()
    if state.action == "clarify":
        relation = price_relation.resolve(text)
        if relation:
            return replace(state, action={"rank":"decide","bundle":"calculate","itemize":"explain"}[relation.operation],
                           relation=relation)
        return
    if len(text) > 160 or re.search(
        r'["“”%]|https?://|\b(?:maybe|might|not|plus|tax|fee|discount|add|times|convert|draft|write|plan|online|search|explain why)\b',
        text,
        re.I,
    ):
        return
    if _DELTA.search(text) and not re.search(r"\d", text) and not state.missing and len(state.offers) == 2:
        return replace(state, view="difference")
    if (
        re.fullmatch(
            r"(?i)(?:why|why that one|explain (?:your|the) (?:recommendation|decision|choice)|how did you get that|how do you know(?: that)?)[.!?]*",
            text,
        )
        and not state.missing
    ):
        return replace(state, view="reason")
    preview = re.match(r"(?i)^(?:what if|suppose|assuming)\b", text)
    view = "preview" if preview else ""
    if not preview and re.search(r"(?i)\bif\b|\?", text):
        return
    if len(re.findall(r"\d+(?:\.\d+)?", text)) != 1:
        return
    if "$" in text:
        money = re.search(_MONEY, text)
        if not money:
            return
        value = Decimal(money[1])
        owners = [o for o in state.offers if re.search(r"\b" + re.escape(o.name) + r"\b", text, re.I)]
        if not owners:
            edits = chat_record.build([dict(role="user", content=text)])
            if edits.get("user", "budget") == value:
                bounds = dict(
                    state.decision.limits,
                    cost=value,
                    cost_exclusive=bool(edits.get("user", "budget_exclusive")),
                )
                return replace(state, decision=replace(state.decision, limits=bounds), view=view)
        elif len(owners) == 1 and re.search(
            r"\b(?:costs?|charges?|price|now|instead|correction)\b", text, re.I
        ):
            owner = owners[0]
            rate = _RATE.search(text)
            if rate and (not owner.rate or rate[2] and not _matches_unit(rate[2], owner.rate)):
                return
            if owner.rate and re.search(r"(?i)\b(?:flat|total)\b", text):
                return
            return replace(
                state,
                offers=tuple(replace(o, price=value) if o is owner else o for o in state.offers),
                view=view,
            )
        return
    if not (preview or _EDIT.search(text) or state.missing):
        return
    if state.quantities:
        edits = [(u,n) for u,_ in state.quantities for n in _demands(text,u)]
        if len(edits) != 1:
            return
        return replace(state, quantities=tuple((dict(state.quantities) | dict(edits)).items()), view=view)
    amount = _AMOUNT.search(text)
    if amount:
        if state.unit and not _matches_unit(amount[2], state.unit):
            return
        count = int(amount[1])
    else:
        bare = re.fullmatch(
            r"(?i)(?:(?:actually|correction|make (?:that|it)|change (?:it|that) to|what if|suppose)[,:]?\s+)*([1-9]\d{0,5})[.!?]?",
            text,
        )
        if not bare:
            return
        count = int(bare[1])
    return replace(
        state, count=count, unit=state.unit or (_noun(amount[2]) if amount else ""), missing="", view=view
    )


def _continuation(messages, users):
    # Replay only a short contiguous chain of checked replies. This also works
    # after an Assistant restart and keeps independent conversations isolated.
    if len(users) < 2 or len(messages) < 3 or messages[-2]["role"] != "assistant":
        return
    recent = users[-8:]
    if sum(t.count("$") for t in recent) < 2 or any(len(t) > 6000 for t in recent):
        return
    for offset in range(1, len(recent)):
        index = len(messages) - 1 - 2 * offset
        if index < 0 or messages[index]["role"] != "user" or messages[index + 1]["role"] != "assistant":
            break
        if "$" not in messages[index]["content"]:
            continue
        state = _comparison(messages[: index + 1], users[:-offset])
        if not state or state.deliverable != "total" or not state.decision or not state.offers:
            continue
        if _answer(state) != messages[index + 1]["content"]:
            continue
        for i in range(index + 2, len(messages) - 1, 2):
            update = _revision(state, messages[i]["content"])
            if not update or _answer(update) != messages[i + 1]["content"]:
                break
            if not update.view:
                state = update
        else:
            return _revision(state, users[-1])


def read(messages, reading):
    users = [m["content"].strip() for m in messages if m["role"] == "user"]
    if not users or len(users[-1]) > 6000:
        return
    last = users[-1]
    if re.search(r"\b(?:just listen|no advice)\b", last, re.I):
        return
    summary = _summary(last)
    if summary:
        return summary
    if re.search(r"https?://|\b(?:online|according to|look up|search|browse|verify online)\b", last, re.I):
        return Contract("explain", "external evidence", external=True)
    if not reading.hard_constraints.get("format") and not any(t.action in ("draft","decide","calculate","listen") or t.plan for t in reading.tasks):
        from .plan_layout import meal_shopping
        meal=meal_shopping(last)
        if meal:
            return Contract("plan","meal and shopping list",source=meal)
        from . import goal_frame
        if dict(goal_frame.COMPILED)["order"].search(last) and not re.search(
            r'(?i)\b(?:disassembl\w*|reassembl\w*|dismantl\w*|rebuild\w*|tak(?:e|ing) .{0,40} apart|removing .{0,40} parts)\b',last):
            order=goal_frame.read([messages[-1]])
            if order.action=="order" and len(order.objects)>=2:
                procedure=goal_frame._arrange(last,order)
                if not goal_frame.problem(order,procedure):
                    return Contract("plan","organization procedure",source=(procedure,))
    if not reading.hard_constraints.get("format") and not any(
            t.action in ("decide", "draft") or t.plan for t in reading.tasks
    ):
        expenses = price_relation.expense_ledger(last, _MONEY, _RATE)
        if expenses:
            turn = len(messages)-1
            return expense_contract(tuple(replace(line,price_turn=turn,
                quantity_turn=turn if line.quantity_span is not None else -1) for line in expenses))
    if not reading.hard_constraints.get("format") and not any(
            t.action in ("decide", "draft", "plan", "listen") for t in reading.tasks
    ):
        from . import quantity_graph
        if quantity_graph.interested(last):
            answer = quantity_graph.reply(last)
            if answer and answer.get("quantity_graph"):
                return Contract("calculate", "quantity result", proof=answer["quantity_graph"])
            if answer and answer.get("quantity_ambiguity"):
                return Contract("clarify","quantity clarification",missing=answer["response"])
    if not reading.hard_constraints.get("format"):
        from . import supplied_speech
        recalled = supplied_speech.recall(users)
        if recalled:
            return Contract("recall", "quotation", source=recalled)
        draft = supplied_speech.offer_message(users)
        if draft:
            facts, recipient, purpose = draft
            comparison = _comparison([dict(role="user", content=facts)], [facts], objective=True)
            if (comparison and comparison.offers and comparison.deliverable == "total"
                    and not comparison.missing and len(comparison.offers) == facts.count("$")):
                return replace(comparison, action="draft", recipient=recipient, view=purpose)
        if not (reading.choice_frame and reading.choice_frame.reported_choice):
            frame = measured_choice.read(messages)
            if frame:
                return Contract("decide", "measured comparison", frame=frame, view=frame.view)
        update = _continuation(messages, users)
        if update:
            return update
    if (
        reading.choice_frame
        and reading.choice_frame.reported_choice
        or re.search(
            r'["“”%]|\b(?:maybe|if|suppose|hypothetically|draft|write|summari[sz]e|'
            r"tax|discount|plus|shipping|refund|split|change back|left over)\b",
            last,
            re.I,
        )
    ):
        return
    if re.search(r"\bfees?\b", _FLAT_FIRST.sub(" ", last), re.I):
        return
    if reading.hard_constraints.get("format") or re.search(
        r"\b(?:and|then|also)\s+(?:send|tell|list|plan|make|give|calculate)\b", last, re.I
    ):
        return
    if not reading.hard_constraints.get("format") and re.fullmatch(
        r"(?:please\s+)?(?:add(?: up)?|sum)\s+" + _MONEY + r"(?:\s*(?:,|and|\+)\s*" + _MONEY + r")+[.!?]?",
        last,
        re.I,
    ):
        return Contract(
            "calculate", "sum", offers=tuple(Offer("", Decimal(v)) for v in re.findall(_MONEY, last))
        )
    # A short reference can supply the operation after a list of facts.
    if (len(users)>1 and "$" not in last and len(last)<=120 and
            (re.search(r"\b(?:these|those|them|both|the amounts|the prices)\b", last,re.I)
             or re.fullmatch(r"(?:an? |the |their )?(?:total|sum|tally|breakdown|difference|grand total)[.!?]*",
                             comparison_patterns.desired_output(last) or "",re.I))
            and not re.search(r"\d|\b(?:forget|ignore|instead|change|other|except)\b",last,re.I)):
        previous=users[-2]
        if (previous.count("$")>=2 and len(previous)<=1000 and "?" not in previous
                and not re.search(r'["“”]|\b(?:if|said|says|asked|maybe|draft|write|hypothetical)\b',previous,re.I)):
            linked=previous.rstrip(". ")+". "+last
            if price_relation.infer(linked):
                return _comparison([dict(role="user",content=linked)],[linked])
    if (
        "$" in last
        and not _ASK.search(last)
        and not re.search(r"\b(?:budget|limit|enough|remaining|can I afford)\b", last, re.I)
    ):
        total = _total(last)
        if total:
            return total
    if sum(t.count("$") for t in users[-4:]) >= 2 and (
        _ASK.search(last) or chat_record.cost_comparison(last) or price_relation.infer(last)
        or len(users) > 1 and re.search(r"\d", last)
    ):
        return _resume_quantity(messages, users) or _comparison(messages, users)


def _money(number):
    return f"${number:.2f}" if number != int(number) else f"${int(number)}"


def _extract(c):
    # Select verbatim source sentences. Never fill an output slot with a topic card.
    # For a short collection of independent facts, grouping contiguous
    # statements preserves their meaning and avoids losing an entire fact.
    if len(c.source) <= 6 and len(" ".join(c.source).split()) <= 65:
        size, extra = divmod(len(c.source), c.count)
        groups, start = [], 0
        for index in range(c.count):
            end = start + size + (index < extra)
            sentences = c.source[start:end]
            if c.deliverable == "sentence":
                merged = "; ".join(s.rstrip(".") for s in sentences) + "."
            else:
                merged = " ".join(sentences)
            groups.append(merged)
            start = end
        return tuple(groups)
    def score(i):
        sentence = c.source[i]
        concrete = bool(re.search(r"\d|\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b", sentence, re.I))
        action = compose_text.content(sentence)
        return (concrete, i in (0, len(c.source) - 1), len(set(action)), -i)

    indices = sorted(sorted(range(len(c.source)), key=score, reverse=True)[: c.count])
    return tuple(c.source[i] for i in indices)


def _calculation(c):
    if c.expense_lines:
        expression = " + ".join(
            f"({line.quantity} × {_money(line.price)})" if line.rate else _money(line.price)
            for line in c.expense_lines
        )
        return expression, sum(line.quantity * line.price for line in c.expense_lines)
    if c.relation and c.relation.operation == "bundle":
        terms = [f"({_quantity(c,o)} × {_money(o.price)})" if o.rate else _money(o.price) for o in c.offers]
        return " + ".join(terms), sum(_extended(c,o) for o in c.offers)
    if c.deliverable == "sum":
        return " + ".join(_money(o.price) for o in c.offers), sum(o.price for o in c.offers)
    price = c.offers[0].price
    return f"{c.count} × {_money(price)}", c.count * price


def _quantity(c, offer):
    return dict(c.quantities)[offer.rate] if c.quantities else c.count


def _extended(c, offer):
    return offer.price * _quantity(c, offer) if offer.rate else offer.price


def _answer(c):
    if c.deliverable=="quantity clarification":
        return c.missing
    if c.action=="plan" and c.deliverable in ("meal and shopping list","organization procedure"):
        return "\n".join(c.source)
    if c.action == "clarify":
        if c.relation.operation == "criterion":
            return "Should I choose by lowest total cost or is another requirement more important?"
        return "Are you comparing the offers or paying for them together?"
    if c.missing and c.relation and c.unit and c.count == 0:
        return f"How many {_plural(c.unit)} should I use?"
    if c.deliverable == "quotation":
        who, words = c.source
        return f'{who} said, “{words}”'
    if c.frame:
        return measured_choice.render(c.frame)
    if c.missing:
        return c.missing
    if c.action == "summarize":
        parts = _extract(c)
        if c.deliverable == "bullet":
            return "\n".join("- " + s for s in parts)
        return ("\n" if c.deliverable == "line" else " ").join(parts)
    if c.action == "calculate":
        if c.proof:
            value, unit, expression = (c.proof[k] for k in ("value", "unit", "expression"))
            return f"{value} {unit}.\n\nWorking: {expression} = {value}."
        expression, value = _calculation(c)
        return f"{expression} = {_money(value)} total."
    totals = tuple(
        replace(o, cost=_extended(c, f))
        for o, f in zip(c.decision.options, c.offers)
    )
    task = replace(c.decision, options=totals)
    if c.relation and c.relation.operation == "itemize":
        return "\n".join(f"{o.name}: " + (f"{_quantity(c,f)} × {_money(f.price)} = " if f.rate else "")
                         + f"{_money(o.cost)} total." for o,f in zip(totals,c.offers))
    if c.action == "draft" and c.view == "list":
        amounts = [f"{o.name}: {_money(o.cost)}" + (f" for {_quantity(c,f)} {_plural(f.rate)}" if f.rate else " total")
                   for o,f in zip(totals,c.offers)]
        return f"Hi {c.recipient}, here are the prices:\n" + "\n".join(amounts)
    if c.deliverable == "eligible option":
        solved = message_tasks.solve_decision(task)
        if not solved:
            return
        picked, reason, other = solved
        lead = f"I'd choose {picked} because " if picked else ""
        return lead + ". ".join([reason.rstrip("."), *other]) + "."
    lines, feasible = [], {}
    for o, offer in zip(totals, c.offers):
        if o.name.lower() in c.excluded:
            lines.append(f"{o.name} (excluded).")
            continue
        reasons, missing, violations, _ = message_tasks._compare_option(o, task.limits, "cost")
        if missing and not violations:
            return f"What is the {missing[0]} for {o.name}?"
        if not violations:
            feasible[o.name] = Fraction(o.cost) / offer.size
        if c.deliverable == "unit price":
            value = o.cost / offer.size
            op = "=" if Fraction(o.cost) / offer.size == Fraction(round(value, 2)) else "≈"
            calc = (f"{_money(o.cost)} ÷ {offer.size} {op} {_money(value)} per {c.unit}" if offer.size != 1
                    else f"{_money(value)} per {c.unit}")     # a price already per unit needs no division shown
        elif offer.rate:
            calc = f"{_quantity(c,offer)} × {_money(offer.price)} = {_money(o.cost)} total"
        else:
            calc = f"{_money(o.cost)} total"
        grounds = " and ".join(violations or reasons)
        lines.append(f"{o.name}: {calc}" + (f" ({grounds})" if grounds else "") + ".")
    if not feasible:
        lead = "Neither option qualifies." if len(totals) == 2 else "No option qualifies."
    else:
        best = min(feasible.values())
        winners = [n for n, v in feasible.items() if v == best]
        if c.action == "draft":
            if len(winners) != 1:
                return "The lowest prices tie. Which option should I name in the message?"
            winner = next(o for o in totals if o.name == winners[0])
            value = _money(winner.cost)
            return f"Hi {c.recipient}, could we go with {winner.name} at {value} total? Thanks!"
        if len(winners) == 1:
            lead = f"I'd choose {winners[0]} because " + (
                "only it qualifies." if len(feasible) == 1 else f"it has the lowest {c.deliverable}."
            )
        else:
            lead = " and ".join(winners) + f" tie on {c.deliverable}."
    if c.view == "difference":
        low, high = sorted(totals, key=lambda o: o.cost)
        lead = (
            f"{low.name} costs {_money(high.cost - low.cost)} less than {high.name}."
            if low.cost != high.cost
            else "The totals are equal."
        )
    elif c.view == "preview":
        lead = "In that scenario, " + lead
    return " ".join([lead, *lines])


def checked(c, draft=None):
    """Use an exact, bounded reconstruction to exclude stale text and extra claims."""
    if not c or c.external:
        return
    expected = _answer(c)
    if not expected:
        return
    if draft and draft.get("response") == expected:
        return draft
    answer = dict(route="chat/local-" + c.action, response=expected, sources=[], contract_checked=True)
    if c.expense_lines:
        from dataclasses import asdict
        lines = [dict(asdict(line), price=str(line.price)) for line in c.expense_lines]
        answer["compound_state"] = dict(kind="expense", lines=lines,
                                       status={"calculate":"blocked" if c.missing else "complete"})
        answer["completed_tasks"] = {"calculate":expected}
    if c.action == "decide":
        answer.update(record_checked=True, completed_tasks={"decide": expected})
        if c.view == "preview":
            answer["hypothetical"] = True
    elif c.action == "calculate" and not c.missing:
        if c.proof:
            answer["quantity_graph"] = c.proof
            answer["exact"] = True
            answer["compound_calculation"] = dict(expression=c.proof["expression"], value=c.proof["value"] + " " + c.proof["unit"],
                                                  working=f'{c.proof["expression"]} = {c.proof["value"]}.')
        else:
            expression, value = _calculation(c)
            answer["compound_calculation"] = dict(expression=expression, value=_money(value), working=expected)
    return answer
