"""Compare parallel observations. Unknown count nouns are local dimensions.

Only take ownership when every number is accounted for, the requested
operation is compatible, and the observations describe the same relation.
Replay confirmed exchanges rather than storing mutable global chat state.
"""

from dataclasses import dataclass, replace
from decimal import Decimal
import re

from . import comparison_patterns as patterns

_UNITS = {"ms": ("time", Decimal("0.001")), "millisecond": ("time", Decimal("0.001"))}
for dimension, scales in {
    "time": {1: "s sec second", 60: "min minute", 3600: "h hr hour", 86400: "day"},
    "mass": {1: "mg milligram", 1000: "g gram", 1000000: "kg kilogram kilo"},
    "volume": {1: "ml milliliter millilitre", 1000: "l liter litre"},
    "length": {
        1: "mm millimeter millimetre",
        10: "cm centimeter centimetre",
        1000: "m meter metre",
        1000000: "km kilometer kilometre",
    },
}.items():
    for scale, names in scales.items():
        for token in names.split():
            _UNITS[token] = (dimension, scale)


@dataclass(frozen=True)
class Fact:
    name: str
    relation: str
    dimension: str
    value: Decimal
    text: str
    source: tuple
    op: str = ""
    soft: bool = False


@dataclass(frozen=True)
class Frame:
    options: tuple[Fact, ...]
    limits: tuple[Fact, ...]
    direction: int
    view: str = ""
    excluded: frozenset[str] = frozenset()
    unknown: frozenset[str] = frozenset()
    blocker: str = ""
    pending: str = ""
    scale: patterns.Scale | None = None
    missing: tuple[str, ...] = ()
    notice: str = ""


_BOUND = {
    "not over": "<=",
    "not above": "<=",
    "not below": ">=",
    "not under": ">=",
    "not more than": "<=",
    "not less than": ">=",
    "at least": ">=",
    "minimum": ">=",
    "min": ">=",
    "no less than": ">=",
    "up to": "<=",
    "at most": "<=",
    "maximum": "<=",
    "max": "<=",
    "no more than": "<=",
    "under": "<",
    "below": "<",
    "less than": "<",
    "above": ">",
    "over": ">",
    "more than": ">",
}
_NUMBER = re.compile(r"(?<![\w.+$-])(\d{1,10}(?:\.\d{1,6})?)\s*([a-zA-Z]{1,30})\b")
_DIRECTION = {
    "mass": ("lighter lightest", "heavier heaviest"),
    "time": ("faster fastest quicker quickest sooner soonest", "slower slowest"),
    "length": ("nearer nearest closer closest", "farther farthest"),
    "volume": ("", ""),
}
_SKIP = re.compile(
    r"""["“”$%/€£]|\b(?:maybe|might|suppose|hypothetically|would have|could have|not|never|no longer|was|were|said|asked|reported|draft|write|summarize|send|plan|each|per|plus|minus|combined|total|altogether|add|multiply|double|except|avoid|ignore|yesterday|previously|instead of)\b|n['’]t\b""",
    re.I,
)
_ASK = re.compile(
    r"\b(?:which|who|what|choose|pick|compare|recommend|select|decide)\b", re.I
)


_BREAK = re.compile(r"[,;.!?\n]|\b(?:and|but|whereas|while|versus|vs|or)\b", re.I)
_LIMIT_ROLE = {
    "limit": "<=",
    "cap": "<=",
    "ceiling": "<=",
    "maximum": "<=",
    "max": "<=",
    "floor": ">=",
    "minimum": ">=",
    "min": ">=",
}
_LIMIT_NOUN = (
    r"(?:(?:my|the|our|a|new|hard|strict|time|weight|size|volume|length|capacity)\s+)*("
    + "|".join(_LIMIT_ROLE)
    + r")"
)
_LEFT_LIMIT = re.compile(
    _LIMIT_NOUN + r"(?:\s+(?:is|of|now|at|stands|set|must|be|to))*", re.I
)
_RIGHT_LIMIT = re.compile(r"(?:(?:is|as|at|now|remains)\s+)*" + _LIMIT_NOUN, re.I)
_RIGHT_ENTITY = re.compile(
    r"(in|for|on|from|at|by|with|inside|to)\s+(?:the\s+)?([a-z][\w-]*)", re.I
)
_INTRO = re.compile(
    r"(?:(?:with|given|actually|now|correction|compare|choose|between|pick|there are|there is)\b\s*)*",
    re.I,
)


_NEG_LIMIT = re.compile(
    r"(?:(?:I|we|it|this|that|they|you)\s+)?(?:can(?:not|['’]t)|must(?: not|n['’]t)|may not|do not|don['’]t)\s+"
    r"(?:(?:be|go|fall|come in|weigh|take)\s+)?(over|above|beyond|exceed|more than|longer than|below|under|less than)",
    re.I,
)
_SOFT = re.compile(
    r"\b(?:prefer(?:ably|red)?|ideally|ideally want|would like|rather)\b", re.I
)


def _role(left, right):
    """Return entity, relation and operator. A quantity gets just one role."""
    intro = _INTRO.fullmatch(left)
    before = _LEFT_LIMIT.fullmatch(left)
    after = _RIGHT_LIMIT.fullmatch(right)
    target = _RIGHT_ENTITY.fullmatch(right)
    negative = _NEG_LIMIT.fullmatch(left)
    if negative and not target:
        return (
            "",
            "",
            ">=" if negative[1].lower() in {"below", "under", "less than"} else "<=",
        )
    if before or after:
        if (before and (after or target)) or (after and not intro):
            return
        return "", "", _LIMIT_ROLE[(before or after)[1].lower()]
    op = next(
        (v for k, v in _BOUND.items() if re.search(r"\b" + k + r"$", left, re.I)), ""
    )
    if op:
        if target or re.search(
            r"\b(?:is|takes|weighs|holds)\s+(?:under|over|below|above)$", left, re.I
        ):
            return
        return "", "", op
    if target:
        if not intro or target[2].lower() in {
            "me",
            "you",
            "it",
            "us",
            "them",
            "each",
            "all",
            "both",
        }:
            return
        return target[2], "@" + target[1].lower(), ""
    if intro:
        return
    stem = re.sub(
        r"^(?:(?:the|actually|correction|now|choose|compare|pick|between)\s+)+",
        "",
        left,
        flags=re.I,
    )
    match = re.fullmatch(r"([A-Za-z][\w-]*)(?:\s+([A-Za-z ]{1,40}))?", stem)
    if not match or match[1].lower() in {
        "i",
        "we",
        "you",
        "it",
        "if",
        "my",
        "there",
        "which",
        "what",
        "who",
        "a",
        "an",
        "in",
        "on",
        "for",
        "from",
        "to",
        "with",
        "at",
        "by",
        "our",
    }:
        return
    relation = " ".join(
        w
        for w in (match[2] or "").lower().split()
        if w not in {"now", "actually", "is", "at", "in", "can"}
    )
    return match[1], relation, ""


def _positional(text, turn):
    """Accept a bare list only if all measurements are peers on a single axis."""
    matches = list(_NUMBER.finditer(text))
    if not 2 <= len(matches) <= 8 or len(matches) != len(
        re.findall(r"\d+(?:\.\d+)?", text)
    ):
        return ()
    outside = text[: matches[0].start()] + " " + text[matches[-1].end() :]
    if not (
        _ASK.search(outside)
        or "?" in outside
        or patterns.comparative_goal(outside, lambda s: True)
    ):
        return ()
    if re.search(
        r"(?i)\b(?:limit|maximum|minimum|cap|under|over|above|below|within|than|between|difference|sum|"
        r"left|each|combined|together|total|per|after|before|first|last|except|exclude|avoid|next|not|if|"
        r"requires?|at least|at most|up to|twice|ratio|plus|minus|much|many)\b|[-+*/=]",
        outside,
    ):
        return ()
    result = []
    for i, m in enumerate(matches):
        if i and not re.fullmatch(
            r"\s*(?:[,;]\s*(?:and|or)?|and|or|versus|vs\.?)\s*",
            text[matches[i - 1].end() : m.start()],
            re.I,
        ):
            return ()
        unit = m[2].lower()
        axis = _UNITS.get(unit) or _UNITS.get(unit.removesuffix("s"))
        if not axis or (result and result[0].dimension != axis[0]):
            return ()
        result.append(
            Fact(
                patterns.position(i),
                "",
                axis[0],
                Decimal(m[1]) * axis[1],
                m[0],
                (turn, *m.span()),
            )
        )
    if not _goal(outside, result[0].dimension):
        return ()
    return tuple(result)


def _facts(text, turn):
    matches = list(_NUMBER.finditer(text))
    if (
        not matches
        or len(matches) > 8
        or len(matches) != len(re.findall(r"\d+(?:\.\d+)?", text))
    ):
        return ()
    out = []
    end = 0
    for index, m in enumerate(matches):
        gap = text[end : m.start()]
        stop = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        left = _BREAK.split(gap)[-1].strip()
        if ":" in left:
            prefix, _, tail = left.rpartition(":")
            left = (
                tail.strip() if tail.strip() or _ASK.search(prefix) else prefix.strip()
            )
        right = _BREAK.split(text[m.end() : stop], maxsplit=1)[0].strip(" :\t")
        role = _role(left, right)
        if not role:
            return ()
        name, relation, op = role
        unit = m[2].lower()
        if unit not in _UNITS and len(unit) > 2 and not unit.endswith("ss"):
            unit = unit.removesuffix("s")
        if unit in (
            "and",
            "or",
            "of",
            "to",
            "for",
            "out",
            "more",
            "less",
            "than",
            "x",
            "at",
            "on",
            "by",
        ):
            return ()
        dim, factor = _UNITS.get(unit, ("count:" + unit, 1))
        out.append(
            Fact(
                name,
                relation,
                dim,
                Decimal(m[1]) * factor,
                m[0],
                (turn, *m.span()),
                op,
                bool(op and _SOFT.search(left)),
            )
        )
        end = m.end()
    return tuple(out)


def _goal(text, dimension):
    short, long = _DIRECTION.get(dimension, ("", ""))
    if dimension in ("time", "length"):
        short += " shorter shortest"
        long += " longer longest"
    tokens = set(re.findall("[a-z]+", text.lower()))
    low = bool(
        tokens.intersection(
            (
                "less least fewer fewest lower lowest smaller smallest minimize "
                + short
            ).split()
        )
    )
    high = bool(
        tokens.intersection(
            ("more most higher highest larger largest maximize " + long).split()
        )
    )
    if low and high:
        return None
    return int(high) - int(low)


_EDIT = re.compile(
    r"(?:(?:please|actually|now)\s+)*(?P<verb>exclude|skip|omit|rule out|leave out|except|"
    r"(?:don't|don’t|do not)\s+(?:choose|pick|use|consider|include)|include|restore|"
    r"remove|drop|forget|ignore|lift|cancel|revoke)\s+(?:the |my |our )?(?P<key>[\w-]+)",
    re.I,
)
_REVOKED = re.compile(
    _LIMIT_NOUN
    + r"\s+(?:no longer (?:applies|matters|holds)|(?:is|has been) (?:gone|removed|lifted|withdrawn)|does(?:n't| not) apply(?: anymore)?)",
    re.I,
)
_DENY = re.compile(
    r"([a-z][\w-]*)\s+(?:does not|doesn['’]t|is not|isn['’]t)\s*(weigh|take|hold|have|last)?\s*",
    re.I,
)
_MEASURES = {"mass": "weighs", "time": "takes", "volume": "holds", "length": "measures"}


def _relation(f):
    # Parallel prepositional and bare labels can fill an implicit measurement
    # role. Two different explicit predicates are never interchangeable.
    if f.relation in {"", "@for", "@in", "@on", "@at", "@with"}:
        return _MEASURES.get(f.dimension, "")
    return f.relation


_EXCEPTION = re.compile(
    r"\b(?:excluding(?: from consideration)?|except(?: for)?|apart from|other than|leaving out)\s+(?P<targets>.+)$",
    re.I,
)
# A universal negative complements the predicate, including its boundary.
# "No ... over" allows equality, while "no ... at least" disallows it.
_ORDER = {
    "above": ">",
    "over": ">",
    "beyond": ">",
    "exceed": ">",
    "below": "<",
    "under": "<",
    "at least": ">=",
    "at most": "<=",
    **{
        word + " than": ">"
        for word in ("more", "longer", "heavier", "higher", "greater", "larger")
    },
    **{
        word + " than": "<"
        for word in ("less", "shorter", "lighter", "lower", "smaller", "fewer")
    },
}
_INVERSE = {">": "<=", "<": ">=", ">=": "<", "<=": ">"}
_CANONICAL = {">": "over", "<": "under", ">=": "min", "<=": "max"}
_SET_RULE = re.compile(
    r"(?P<quantifier>none of|neither of|none|neither|no|each of|every one of|all of|all|every|each)"
    r"(?:\s+(?:the|these|those|our|my|your))?(?:\s+[a-z-]+)?\s+(?P<modal>may|can|must|should|shall|needs? to|have to|has to)"
    r"(?:\s+(?P<negative>not))?(?:\s+(?:be|take|weigh|hold|last|go|fall|measure))?\s+"
    r"(?P<order>" + "|".join(_ORDER) + ")",
    re.I,
)


def _set_operator(prefix):
    rule = _SET_RULE.fullmatch(prefix)
    if not rule:
        return
    op = _ORDER[rule["order"].lower()]
    negative = rule["quantifier"].lower().startswith(("no", "neither"))
    if negative and rule["negative"]:
        return
    if (
        not negative
        and not rule["negative"]
        and rule["modal"].lower() in {"may", "can"}
    ):
        return
    return _INVERSE[op] if negative or rule["negative"] else op


_SET_SUBJECT = re.compile(
    r"(?P<scope>nothing|no|anything|any|only|everything|all|items|those|options)"
    r"(?:\s+[\w-]+){0,2}?\s+(?P<order>" + "|".join(_ORDER) + r")",
    re.I,
)
_STATUS = re.compile(
    r"(?:(?:is|are|will be|would be|becomes?|remains?)\s+)?"
    r"(?P<neg>(?:not|no longer)\s+)?(?P<state>eligible|available|allowed|acceptable|permitted|valid|in|"
    r"unavailable|ineligible|forbidden|disallowed|excluded|unacceptable|out|off limits|ruled out|too much|too long|too heavy)"
    r"(?:\s+(?:now|again))?",
    re.I,
)
_POSITIVE = {
    "eligible",
    "available",
    "allowed",
    "acceptable",
    "permitted",
    "valid",
    "in",
}


def _allowed(status):
    return (status["state"].lower() in _POSITIVE) != bool(status["neg"])


def _predicate_limit(prefix, suffix):
    """Determine which side of a threshold survives, or flag unknown scope.

    Rejection of a predicate complements its boundary, so e.g. disallowing
    x < n is equivalent to keeping x >= n. Never read a bare comparative
    from an unconsumed quantified predicate as the requested bound.
    """
    rule = _SET_SUBJECT.fullmatch(prefix)
    if not rule:
        return None
    scope = rule["scope"].lower()
    status = _STATUS.fullmatch(suffix)
    if suffix and not status:
        return "?"
    if not status and scope not in {"no", "nothing", "only"}:
        return "?"
    op = _ORDER[rule["order"].lower()]
    denied = scope in {"no", "nothing"}
    if status and _allowed(status) and not denied and scope != "only":
        # Permission on one side doesn't prohibit the other side.
        return "?"
    if status and not _allowed(status):
        if denied or scope == "only":
            return "?"
        denied = True
    return _INVERSE[op] if denied else op


_PARTICLE = re.compile(
    r"\b(?P<verb>leave|take|put|count|rule|bring|keep|set)\s+"
    r"(?P<target>[\w-]+(?:\s+[\w-]+){0,4}?)\s+(?:back\s+)?(?P<side>in|out|back|aside)"
    r"(?:\s+(?:now|for now|again|please))?$",
    re.I,
)
_STATUS_SUBJECT = re.compile(
    r"(?P<name>[a-z][\w-]*)\s+(?:is|will be|remains)\s+(?P<status>.+)", re.I
)
_MEMBER_ACTION = re.compile(
    r"\b(?P<action>include|restore|exclude|omit|skip|reinstate|remove|rule out|leave out)\s+"
    r"(?P<name>[a-z][\w-]*)(?:\s+(?:now|again|please))?$",
    re.I,
)


def _membership(part):
    """Read an asserted change to an option, retaining a preceding ask."""
    if _NUMBER.search(part) or re.search(
        r"\b(?:maybe|if|might|perhaps|said|asked|never|was|were|could|would|unless)\b|n['’]t\b",
        part,
        re.I,
    ):
        return
    if re.search(r"\bshould\b", part, re.I) and not _ASK.search(part):
        return
    subject = _STATUS_SUBJECT.fullmatch(part)
    if subject:
        status = _STATUS.fullmatch(subject["status"])
        if status:
            return 0, _allowed(status), subject["name"].lower()
    if re.search(r"\bnot\b", part, re.I):
        return
    match = _PARTICLE.search(part) or _MEMBER_ACTION.search(part)
    if not match:
        return
    lead = part[: match.start()].strip()
    if lead and not (
        _ASK.search(lead)
        or re.fullmatch(r"(?:and|but|please|now|actually|also)(?: please)?", lead, re.I)
    ):
        return
    if match.re is _PARTICLE:
        if match["verb"].lower() == "rule" and match["side"].lower() == "back":
            return
        return (
            match.start(),
            match["side"].lower() in {"in", "back"},
            match["target"].lower(),
        )
    return (
        match.start(),
        match["action"].lower() in {"include", "restore", "reinstate"},
        match["name"].lower(),
    )


def _scope(text):
    """Separate changes to the candidate set, limits and disputed measurements.
    Blank consumed spans rather than rebuilding the source or moving offsets.
    """
    edits = []
    masked = list(text)
    check = list(text)

    def clear(buf, start, end):
        buf[start:end] = " " * (end - start)

    for clause in re.finditer(r"(?:[^,;.!?\n]|(?<=\d)\.(?=\d))+", text):
        part = clause[0].strip()
        start = clause.start() + len(clause[0]) - len(clause[0].lstrip())
        change = _membership(part)
        if change and not _EDIT.fullmatch(part):
            begin, include, key = change
            edits.append(("allow" if include else "bar", key))
            clear(masked, start + begin, clause.end())
            clear(check, start + begin, clause.end())
            part = part[:begin].strip()
            if not part:
                continue
        exception = _EXCEPTION.search(part)
        if exception and not re.search(
            r"\b(?:not|never|without|maybe|might|if|perhaps|said|asked)\b|n['’]t\b",
            part,
            re.I,
        ):
            # Resolve names only after the whole candidate set has been read.
            # Preserve the instruction and any earlier measurement in this clause.
            targets = re.split(r"\s+and\s+", exception["targets"], flags=re.I)
            edits.append(("exclude_set", tuple(t.lower().strip() for t in targets)))
            offset = start + exception.start()
            clear(masked, offset, clause.end())
            clear(check, offset, clause.end())
            part = part[: exception.start()].strip()
        edit = _EDIT.fullmatch(part)
        revoked = _REVOKED.fullmatch(part)
        if edit or revoked:
            edits.append(
                ("remove", revoked[1].lower())
                if revoked
                else (edit["verb"].lower(), edit["key"].lower())
            )
            clear(masked, clause.start(), clause.end())
            clear(check, clause.start(), clause.end())
            continue
        number = _NUMBER.search(part)
        if not number:
            continue
        prefix = part[: number.start()].strip()
        suffix = part[number.end() :].strip()
        op = _set_operator(prefix) or _predicate_limit(prefix, suffix)
        if op == "?":
            edits.append(("boundary", number[0]))
            clear(masked, clause.start(), clause.end())
            clear(check, clause.start(), clause.end())
            continue
        if op:
            # Width-preserving normalization keeps the original evidence offsets.
            masked[start : start + number.start()] = _CANONICAL[op].ljust(
                number.start()
            )
            clear(check, start, start + number.start())
            if suffix and _STATUS.fullmatch(suffix):
                clear(check, start + number.end(), clause.end())
                clear(masked, start + number.end(), clause.end())
            continue
        if _NEG_LIMIT.fullmatch(prefix) or prefix.lower() in _BOUND:
            clear(check, start, start + number.start())
        denial = _DENY.fullmatch(prefix)
        if denial and number.end() == len(part):
            edits.append(("deny", (denial[1].lower(), denial[2], number[0])))
            clear(masked, clause.start(), clause.end())
            clear(check, clause.start(), clause.end())
        elif prefix.lower() == "not" and number.end() == len(part):
            # Only a trailing contrast to an asserted measurement is removable.
            prev = list(_NUMBER.finditer(text[:start]))
            if (
                prev
                and re.fullmatch(r"\s*,\s*", text[prev[-1].end() : start])
                and prev[-1][2].lower() == number[2].lower()
                and Decimal(prev[-1][1]) != Decimal(number[1])
            ):
                clear(masked, clause.start(), clause.end())
                clear(check, clause.start(), clause.end())
    return "".join(masked), "".join(check), edits


def _teach(frame, text, turn):
    """A labelled example proposes a direction. Confirm it before reuse."""
    scale = frame.scale
    answer = text.lower().strip(" !?.")
    if scale.proposed and answer in {
        "yes",
        "right",
        "correct",
        "yes please",
        "exactly",
    }:
        return replace(
            frame,
            scale=replace(
                scale, direction=scale.proposed, source_turn=turn, proposed=0
            ),
            direction=scale.proposed,
            view="",
        )
    if scale.proposed and answer in {"no", "nope", "incorrect"}:
        return replace(frame, scale=replace(scale, proposed=0))
    if not scale.direction:
        _, pool, _, _ = _rank(frame)
        labels = [f for f in pool if f.name.lower() == answer]
        if labels and len({f.value for f in pool}) > 1:
            value = labels[0].value
            direction = int(value == max(f.value for f in pool)) - int(
                value == min(f.value for f in pool)
            )
            return replace(frame, scale=replace(scale, proposed=direction))
    if re.search(
        r"\d|[;!?]|\b(?:not|maybe|might|instead of|if|and|or|don't|never|why|would|could|should)\b",
        text,
        re.I,
    ):
        return
    direction = _goal(text, scale.dimension)
    units = {re.search(r"[a-z]+$", f.text, re.I)[0].lower() for f in frame.options}
    allowed = set(
        "i mean by here the one value a is means for this in case favor prefer go with actually please".split()
    )
    allowed.update({scale.term, scale.dimension.removeprefix("count:"), *units})
    if direction and all(
        w in allowed or _goal(w, scale.dimension) for w in re.findall("[a-z]+", answer)
    ):
        return replace(
            frame,
            direction=direction,
            scale=replace(scale, direction=direction, source_turn=turn, proposed=0),
            view="",
        )


def _step(text, turn, old=None, lessons=None):
    if len(text) > 2000:
        return
    if (
        old
        and old.scale
        and (not old.scale.direction or old.scale.term in text.lower())
    ):
        taught = _teach(old, text, turn)
        if taught:
            return taught
    original = text
    text = patterns.numeric_surface(text, _UNITS)
    if old and old.missing and _NUMBER.fullmatch(text.strip(" !.")):
        # A bare amount answers exactly the subject asked about in the last turn.
        name = old.missing[0]
        fact = _facts(name + " " + text.strip(" !."), turn)
        if fact and fact[0].dimension == old.options[0].dimension:
            raw = original.strip(" !.")
            begin = original.index(raw)
            supplied = replace(
                fact[0],
                relation=old.options[0].relation,
                text=raw,
                source=(turn, begin, begin + len(raw)),
            )
            return replace(
                old, options=old.options + (supplied,), missing=old.missing[1:]
            )
    if old and old.blocker and old.pending in {"allow", "bar"}:
        label = text.strip(" .!?").lower()
        if label in {f.name.lower() for f in old.options}:
            excluded = (
                old.excluded - {label}
                if old.pending == "allow"
                else old.excluded | {label}
            )
            return replace(old, excluded=excluded, blocker="", pending="")
    text, guard, edits = _scope(text)
    if _SKIP.search(guard):
        return
    if re.search(
        r"\b(?:heard|thinks?|thought|says?|wants|if\s+(?!I want)|and then|both of|how many|how much|sum|difference|ratio|average|accessible|wheelchair|must also|without|unless|probably|perhaps|might|tentative|proposed|rumored|should have)\b",
        text,
        re.I,
    ):
        return
    facts = _facts(text, turn)
    if not facts and not old and not edits:
        facts = _positional(text, turn)
    if original != text:
        facts = tuple(
            replace(f, text=original[f.source[1] : f.source[2]]) for f in facts
        )
    if not facts and re.search(r"\d", text):
        return
    options = tuple(f for f in facts if f.name)
    limits = tuple(f for f in facts if f.op)
    missing = old.missing if old else ()
    anchors = options or (old.options if old else ())
    learned = None
    if lessons and len(anchors) >= 2:
        learned = lessons.requested(
            text,
            anchors[0].dimension,
            _relation(anchors[0]),
            followup=bool(old and not facts),
        )
    learned_ask = not old and learned is not None
    if not old:
        if (
            not options
            or not (
                _ASK.search(text)
                or ("?" in text and options[0].name == patterns.position(0))
                or learned_ask
                or patterns.comparative_goal(
                    text, lambda p: _goal(p, options[0].dimension)
                )
            )
            or re.search(
                r"\b(?:they|he|she|wondered|explains?|explain why)\b", text, re.I
            )
        ):
            return
        if (
            len({f.name.lower() for f in options}) != len(options)
            or len({_relation(f) for f in options}) != 1
        ):
            return
        if re.search(r"\bif\b", text[: _NUMBER.search(text).start()], re.I):
            return
        missing = patterns.missing_subjects(
            text, options[0].relation, {f.name.lower() for f in options}
        )
        if len(options) + len(missing) < 2:
            return
    else:
        if len(facts) > 1 or any(
            f.dimension != old.options[0].dimension for f in facts
        ):
            return
        if options:
            new = options[0]
            if new.name.lower() in {n.lower() for n in missing} and (
                not new.relation or _relation(new) == _relation(old.options[0])
            ):
                missing = tuple(n for n in missing if n.lower() != new.name.lower())
                options = old.options + (
                    replace(new, relation=old.options[0].relation),
                )
            elif not any(
                f.name.lower() == new.name.lower()
                and (not new.relation or _relation(new) == _relation(f))
                for f in old.options
            ):
                return
            else:
                options = tuple(
                    replace(new, name=f.name, relation=f.relation)
                    if new.name.lower() == f.name.lower()
                    else f
                    for f in old.options
                )
        else:
            options = old.options
        limits = (
            tuple(
                f
                for f in old.limits
                if not limits or f.op[0] != limits[0].op[0] or f.soft != limits[0].soft
            )
            + limits
        )
    dim = options[0].dimension
    if any(f.dimension != dim for f in options + limits):
        return
    named = {f.name.lower(): f for f in options}
    excluded = set(old.excluded if old else ())
    unknown = set(old.unknown if old else ())
    unknown.difference_update(f.name.lower() for f in facts if f.name)
    pending = old.pending if old else ""
    blocker = old.blocker if old else ""
    if pending == "boundary" and any(f.op for f in facts):
        pending = blocker = ""
    for verb, key in edits:
        if (
            verb
            in {
                "exclude",
                "omit",
                "skip",
                "leave out",
                "rule out",
                "restore",
                "include",
            }
            and key not in named
        ):
            verb = "allow" if verb in {"restore", "include"} else "bar"
        if verb == "boundary":
            pending = "boundary"
            blocker = f"What limit should I apply at {key}? Please specify the minimum or maximum."
        elif verb in {"exclude_set", "allow", "bar"}:
            labels = key if verb == "exclude_set" else (key,)
            if (
                old
                and len(labels) == 1
                and labels[0] not in named
                and labels[0]
                in {"it", "that", "that one", "this one", "your pick", "the winner"}
            ):
                if verb == "allow" and len(old.excluded) == 1:
                    labels = tuple(old.excluded)
                elif verb != "allow" and not old.blocker and old.view != "other":
                    unresolved, _, _, winners = _rank(old)
                    if not unresolved and len(winners) == 1:
                        labels = (winners[0].name.lower(),)
            if not all(label in named for label in labels):
                pending = "allow" if verb == "allow" else "bar"
                blocker = (
                    "Which of "
                    + ", ".join(f.name for f in options)
                    + (
                        " should I include?"
                        if pending == "allow"
                        else " should I exclude?"
                    )
                )
            else:
                if verb == "allow":
                    excluded.difference_update(labels)
                else:
                    excluded.update(labels)
                if pending != "boundary":
                    blocker = pending = ""
        elif verb == "deny":
            name, verb_form, raw = key
            if name not in named:
                return
            prior = named[name]
            denied = _facts(name + " " + raw, turn)
            if not denied or denied[0].dimension != dim:
                return
            if verb_form and _relation(prior) != (
                {"have": "has"}.get(verb_form.lower(), verb_form.lower() + "s")
            ):
                return
            if denied[0].value == prior.value:
                unknown.add(name)
        elif (
            key in _LIMIT_ROLE
            and key not in named
            and verb
            in {"remove", "drop", "forget", "ignore", "lift", "cancel", "revoke"}
        ):
            limits = tuple(
                f for f in limits if f.soft or f.op[0] != _LIMIT_ROLE[key][0]
            )
        elif key in named:
            if pending != "boundary":
                blocker = pending = ""
            if verb in {"include", "restore"}:
                excluded.discard(key)
            else:
                excluded.add(key)
        else:
            return
    if any(
        f.relation.split()
        and set(f.relation.split()).intersection(
            {
                "lost",
                "gained",
                "another",
                "extra",
                "additional",
                "added",
                "increased",
                "decreased",
                "more",
                "less",
                "by",
                "needs",
                "requires",
                "used",
                "had",
                "gets",
            }
        )
        for f in options
    ):
        return
    # A bound's "more" or "least" must not become a ranking preference.
    intent = text
    for f in reversed(facts):
        if f.op:
            start = f.source[1]
            intent = (
                re.sub(
                    r"\b(?:" + "|".join(_BOUND) + r")\s*:?\s*$",
                    "",
                    intent[:start],
                    flags=re.I,
                )
                + intent[f.source[2] :]
            )
    direction = _goal(intent, dim)
    if direction is None:
        return
    scale = old.scale if old and not direction else None
    # A new goal over the same options changes only the ranking criterion.
    # Do not revive an earlier option set or discard active exclusions.
    switch = (
        old
        and not facts
        and not direction
        and learned
        and not old.blocker
        and not old.missing
    )
    if switch:
        scale = learned
        direction = learned.direction
    elif (
        old
        and not facts
        and not direction
        and not edits
        and not (old.blocker or old.missing or old.unknown)
    ):
        # A fresh goal can be taught without repeating the working set.
        cues = set(patterns.ask_terms(intent))
        if len(cues) == 1:
            cue = cues.pop()
            if (
                cue not in named
                and patterns.selection_fragment(intent, cue)
                and not re.match(r"(?i)^(?:who|which)\s+is\s+(?!the\b)", intent)
            ):
                return replace(
                    old,
                    scale=patterns.Scale(cue, dim, _relation(options[0])),
                    direction=0,
                    view="",
                )
    if not old and not direction and (not limits or learned_ask):
        terms = set(patterns.ask_terms(intent))
        if learned_ask:
            terms.add(learned.term)
        if len(terms) == 1:
            term = terms.pop()
            relation = _relation(options[0])
            scale = patterns.Scale(term, dim, relation)
            if learned and learned.direction and learned.matches(dim, relation, term):
                scale = learned
                direction = scale.direction
    view = ""
    if old and not facts and not edits and not switch:
        if re.fullmatch(
            r"(?:why(?: that one)?|how do you know|explain(?: that| your (?:choice|recommendation))?)[?.! ]*",
            text,
            re.I,
        ):
            view = "reason"
        elif (
            re.fullmatch(
                r"(?:(?:and|what about|how about) )?the other(?: one)?[?.! ]*",
                text,
                re.I,
            )
            and len(options) == 2
        ):
            view = "other"
        else:
            # Do not attach an unrelated new subject to the previous axis.
            words = set(re.findall("[a-z]+", text.lower()))
            allowed = set(
                "what if i we want prefer choose pick which who is has the one option now instead would be than other of these please go for i'd rather with and how about this time".split()
            )
            if not direction or any(not _goal(w, dim) for w in words - allowed):
                return
    direction = direction or (old.direction if old else 0)
    if not direction and not limits and not edits and not unknown and not scale:
        return
    return Frame(
        options,
        limits,
        direction,
        view,
        frozenset(excluded),
        frozenset(unknown),
        blocker,
        pending,
        scale,
        missing,
    )


def _interpret(text, turn, state, lessons):
    # Separate definition and request clauses while preserving source offsets.
    # Commit the edit only if the remaining request uses that very rule.
    if (
        len(text) <= 2000
        and lessons.mentions(text)
        and _ASK.search(text)
        and not re.search(
            r'["“”]|\b(?:draft|write|send|said|asked|if|suppose)\b', text, re.I
        )
    ):
        from copy import deepcopy

        for clause in re.finditer(r"[^.!?;\n]+(?=[.;!\n]|$)", text):
            if not lessons.mentions(clause[0]):
                continue
            trial = deepcopy(lessons)
            change = trial.revise(clause[0], turn, _goal, _UNITS)
            if not change:
                continue
            rest = text[: clause.start()] + " " * len(clause[0]) + text[clause.end() :]
            result = _step(rest, turn, lessons=trial)
            if (
                result
                and result.scale
                and any(result.scale.matches(*k) for k in change[0])
            ):
                lessons.revise(clause[0], turn, _goal, _UNITS)
                return result
    revision = lessons.revise(text, turn, _goal, _UNITS)
    if revision:
        targets, updated, notice = revision
        if state and state.scale and any(state.scale.matches(*key) for key in targets):
            scale = updated or replace(state.scale, direction=0, proposed=0)
            return replace(
                state,
                scale=scale,
                direction=scale.direction,
                view="",
                notice="" if updated else notice,
            )
        return replace(state or Frame((), (), 0), notice=notice)
    fresh = _step(text, turn, lessons=lessons)
    if fresh or not state:
        return fresh
    return _step(text, turn, state, lessons)


def read(messages):
    text = messages[-1]["content"].strip()
    frame = _step(text, len(messages) - 1)
    if len(messages) < 3 or (
        frame
        and not frame.scale
        and not frame.limits
        and not any(patterns.ask_terms(text))
    ):
        return frame
    if not any(
        _NUMBER.search(patterns.numeric_surface(m["content"], _UNITS))
        for m in messages[-15:]
        if m["role"] == "user" and len(m["content"]) <= 2000
    ):
        return
    state = None
    lessons = patterns.Lessons()
    for i in range(max(0, len(messages) - 15), len(messages) - 1):
        if messages[i]["role"] != "user" or messages[i + 1]["role"] != "assistant":
            if messages[i]["role"] != "assistant":
                state = None
                lessons = patterns.Lessons()
            continue
        turn = messages[i]["content"].strip()
        removal = _EDIT.fullmatch(turn.strip(".!? "))
        if not (removal and removal["key"].lower() in _LIMIT_ROLE) and re.match(
            r"(?:please )?(?:forget|reset|start over|clear (?:the |our )?(?:chat|rules|history))\b",
            turn,
            re.I,
        ):
            state = None
            lessons = patterns.Lessons()
            continue
        previous = _interpret(turn, i, state, lessons)
        if previous and render(previous) != messages[i + 1]["content"]:
            # A changed or truncated confirmation cannot license an older rule.
            lessons = patterns.Lessons()
            state = None
        elif not previous:
            state = None
            lessons.end_followup()
        elif not (state and re.match(r"what if\b", turn, re.I)):
            state = replace(previous, notice="") if previous.options else None
            if state and not (state.blocker or state.missing or state.unknown):
                lessons.remember(state.scale, i)
    return _interpret(text, len(messages) - 1, state, lessons)


def _common_scale(a, b):
    """Display comparable numbers in the finer of the two supplied units."""
    scales = []
    for f in (a, b):
        unit = re.search(r"[a-z]+$", patterns.numeric_surface(f.text, _UNITS), re.I)[
            0
        ].lower()
        scale = _UNITS.get(unit) or _UNITS.get(unit.removesuffix("s"))
        if not scale or scale[0] != f.dimension:
            return ""
        scales.append((scale[1], unit))
    if scales[0][0] == scales[1][0]:
        return ""
    factor, unit = min(scales)
    return f" ({(a.value / factor).normalize():f} vs {(b.value / factor).normalize():f} {unit})"


def _violation(frame, f, soft=False):
    for limit in frame.limits:
        if limit.soft != soft:
            continue
        a, b = f.value, limit.value
        if not {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[limit.op]:
            return limit


def _rank(frame):
    """Replay the same selection for rendering and grounded follow-up references."""
    eligible = [f for f in frame.options if f.name.lower() not in frame.excluded]
    unresolved = next((f for f in eligible if f.name.lower() in frame.unknown), None)
    feasible = [f for f in eligible if not _violation(frame, f)]
    preferred = [f for f in feasible if not _violation(frame, f, True)]
    pool = preferred or feasible
    best = max((f.value * frame.direction for f in pool), default=None)
    winners = [f for f in pool if f.value * frame.direction == best]
    return unresolved, pool, bool(preferred), winners


def render(frame):
    if frame.notice:
        return frame.notice
    if frame.blocker:
        return frame.blocker
    if frame.missing:
        return f"What is the {frame.options[0].dimension.removeprefix('count:')} for {frame.missing[0]}?"
    if frame.scale and not frame.scale.direction:
        term = frame.scale.term
        if frame.scale.proposed:
            labels = {"time": ("shorter", "longer"), "mass": ("lighter", "heavier")}
            word = labels.get(frame.scale.dimension, ("lower", "higher"))[
                int(frame.scale.proposed > 0)
            ]
            return f"Does “{term}” mean the {word} one in this comparison?"
        return f"For “{term}”, should I favor the lower or higher {frame.scale.dimension.removeprefix('count:')} value?"
    if frame.scale:
        return patterns.explanation(frame.scale) + render(replace(frame, scale=None))
    unresolved, feasible, preferred, winners = _rank(frame)
    if unresolved:
        return f"What is the correct {unresolved.dimension.removeprefix('count:')} for {unresolved.name}?"
    details = []
    for f in frame.options:
        if f.name.lower() in frame.excluded:
            details.append(f"{f.name} (excluded)")
            continue
        limit = _violation(frame, f)
        details.append(
            f"{f.name} at {f.text}"
            + (f" (fails {limit.op} {limit.text})" if limit else "")
        )
    evidence = "You gave me " + ", ".join(details) + "."
    if any(f.soft for f in frame.limits) and feasible:
        if preferred:
            evidence += " I prioritized options meeting your preference."
        else:
            evidence += " None meets your preference, so I treated it as optional."
    if not feasible:
        return (
            "Neither qualifies. " if len(details) == 2 else "None qualifies. "
        ) + evidence
    if len(winners) > 1:
        if len({f.value for f in winners}) == 1:
            return (
                "The best values are equal for "
                + " and ".join(f.name for f in winners)
                + ". "
                + evidence
            )
        return (
            "Several qualify. "
            + evidence
            + " Should I favor the higher or lower value?"
        )
    chosen = winners[0]
    if frame.view == "other":
        other = next(f for f in frame.options if f != chosen)
        return f"The other option is {other.name} at {other.text}, compared with {chosen.text} for {chosen.name}."
    if len(feasible) == 1:
        if frame.excluded or any(f.soft for f in frame.limits):
            return f"I'd choose {chosen.name} as the remaining match. " + evidence
        return (
            f"I'd choose {chosen.name} because it's the only one within your limits. "
            + evidence
        )
    low = frame.direction < 0
    reason = {
        "mass": ("is lighter", "is heavier"),
        "time": ("is shorter", "is longer"),
        "length": ("is shorter", "is longer"),
        "volume": ("has less volume", "has more volume"),
    }.get(chosen.dimension, ("has less", "has more"))[int(not low)]
    lead = f"I'd choose {chosen.name} because it {reason}"
    if frame.view == "reason":
        lead = f"Using your figures, {chosen.name} {reason}"
    if len(frame.options) == 2 and not any(f.soft for f in frame.limits):
        other = next(f for f in feasible if f != chosen)
        comparison = f"{chosen.text} versus {other.text} for {other.name}"
        comparison += _common_scale(chosen, other)
        return f"{lead}, {comparison}."
    return lead + " than the other qualifying options. " + evidence
