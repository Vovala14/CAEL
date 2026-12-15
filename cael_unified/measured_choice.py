"""Compare parallel observations. Unknown count nouns are local dimensions.

Only take ownership when every number is accounted for, the requested
operation is compatible, and the observations describe the same relation.
Replay confirmed exchanges rather than storing mutable global chat state.
"""

from dataclasses import dataclass, replace
from decimal import Decimal
import re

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


@dataclass(frozen=True)
class Frame:
    options: tuple[Fact, ...]
    limits: tuple[Fact, ...]
    direction: int
    view: str = ""


_BOUND = {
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


def _role(left, right):
    """Return entity, relation and operator. A quantity gets just one role."""
    intro = _INTRO.fullmatch(left)
    before = _LEFT_LIMIT.fullmatch(left)
    after = _RIGHT_LIMIT.fullmatch(right)
    target = _RIGHT_ENTITY.fullmatch(right)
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
        left = _BREAK.split(gap)[-1].strip(" :\t").rsplit(":", 1)[-1].strip()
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
                name, relation, dim, Decimal(m[1]) * factor, m[0], (turn, *m.span()), op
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


def _step(text, turn, old=None):
    if len(text) > 2000 or _SKIP.search(text):
        return
    if re.search(
        r"\b(?:heard|thinks?|thought|says?|wants|if\s+(?!I want)|and then|both of|how many|how much|sum|difference|ratio|average|accessible|wheelchair|must also|without|unless|probably|perhaps|might|tentative|proposed|rumored|should have)\b",
        text,
        re.I,
    ):
        return
    facts = _facts(text, turn)
    if not facts and re.search(r"\d", text):
        return
    options = tuple(f for f in facts if f.name)
    limits = tuple(f for f in facts if f.op)
    if not old:
        if (
            len(options) < 2
            or not _ASK.search(text)
            or re.search(
                r"\b(?:they|he|she|wondered|explains?|explain why)\b", text, re.I
            )
        ):
            return
        if (
            len({f.name.lower() for f in options}) != len(options)
            or len({f.relation for f in options}) != 1
        ):
            return
        if re.search(r"\bif\b", text[: _NUMBER.search(text).start()], re.I):
            return
    else:
        if len(facts) > 1 or any(
            f.dimension != old.options[0].dimension for f in facts
        ):
            return
        if options:
            new = options[0]
            if not any(
                f.name.lower() == new.name.lower()
                and (not new.relation or new.relation == f.relation)
                for f in old.options
            ):
                return
            options = tuple(
                replace(new, name=f.name, relation=f.relation)
                if new.name.lower() == f.name.lower()
                else f
                for f in old.options
            )
        else:
            options = old.options
        limits = (
            tuple(f for f in old.limits if not limits or f.op[0] != limits[0].op[0])
            + limits
        )
    dim = options[0].dimension
    if any(f.dimension != dim for f in options + limits):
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
    view = ""
    if old and not facts:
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
    if not direction and not limits:
        return
    return Frame(options, limits, direction, view)


def read(messages):
    text = messages[-1]["content"].strip()
    if not any(
        re.search(r"\d", m["content"]) for m in messages[-15:] if m["role"] == "user"
    ):
        return
    frame = _step(text, len(messages) - 1)
    if frame or len(messages) < 3:
        return frame
    state = None
    for i in range(max(0, len(messages) - 15), len(messages) - 1):
        if messages[i]["role"] != "user" or messages[i + 1]["role"] != "assistant":
            continue
        turn = messages[i]["content"].strip()
        frame = _step(turn, i) or (state and _step(turn, i, state))
        if not frame or render(frame) != messages[i + 1]["content"]:
            state = None
        elif not (state and re.match(r"what if\b", turn, re.I)):
            state = frame
    if state:
        return _step(text, len(messages) - 1, state)


def _common_scale(a, b):
    """Display comparable numbers in the finer of the two supplied units."""
    scales = []
    for f in (a, b):
        unit = _NUMBER.fullmatch(f.text)[2].lower()
        scale = _UNITS.get(unit) or _UNITS.get(unit.removesuffix("s"))
        if not scale or scale[0] != f.dimension:
            return ""
        scales.append((scale[1], unit))
    if scales[0][0] == scales[1][0]:
        return ""
    factor, unit = min(scales)
    return f" ({(a.value / factor).normalize():f} vs {(b.value / factor).normalize():f} {unit})"


def render(frame):
    def violation(f):
        for limit in frame.limits:
            a, b = f.value, limit.value
            if not {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[limit.op]:
                return limit

    feasible = [f for f in frame.options if not violation(f)]
    details = []
    for f in frame.options:
        limit = violation(f)
        details.append(
            f"{f.name} at {f.text}"
            + (f" (fails {limit.op} {limit.text})" if limit else "")
        )
    evidence = "You gave me " + ", ".join(details) + "."
    if not feasible:
        return (
            "Neither qualifies. " if len(details) == 2 else "None qualifies. "
        ) + evidence
    best = max(f.value * frame.direction for f in feasible)
    winners = [f for f in feasible if f.value * frame.direction == best]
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
    if len(frame.options) == 2:
        other = next(f for f in feasible if f != chosen)
        comparison = f"{chosen.text} versus {other.text} for {other.name}"
        comparison += _common_scale(chosen, other)
        return f"{lead}, {comparison}."
    return lead + " than the other qualifying options. " + evidence
