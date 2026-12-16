"""Bounded, transcript-local induction for measured comparisons.

Only a user clarification or confirmed contrast licenses a scale.  The rule
generalizes across names, amounts and request forms but not across measures.
"""

from dataclasses import dataclass, replace
import re
from .everyday_reasoning import NUMBER_WORDS


def position(index):
    """Stable identity by occurrence, including equal values."""
    return f"Option {index + 1}"


@dataclass(frozen=True)
class Scale:
    term: str
    dimension: str
    relation: str
    direction: int = 0
    source_turn: int = -1
    proposed: int = 0

    def matches(self, dimension, relation, term):
        return (dimension, relation, term) == (self.dimension, self.relation, self.term)


@dataclass(frozen=True)
class RankingEdit:
    """Separate a replacement value from the old or rejected side of a contrast."""

    current: str
    previous: str = ""
    asserted: bool = False

    @classmethod
    def read(cls, text):
        text = text.casefold().strip(" .!")
        # Direction belongs to the destination, regardless of lexical polarity.
        if re.search(
            r"\b(?:do not|don't|don’t|never)\s+(?:change|switch|replace|move|revise|update)\b",
            text,
        ):
            return cls("")
        transition = re.search(r"\bfrom\s+(.+?)\s+(?:to|into)\s+(.+)$", text)
        if transition:
            return cls(transition[2], transition[1], True)
        replacement = re.search(r"\breplace\s+(.+?)\s+with\s+(.+)$", text)
        if replacement:
            return cls(replacement[2], replacement[1], True)
        sides = re.split(r"\s*(?:\brather than\b|\binstead of\b|,\s*not\b)\s*", text)
        if len(sides) == 2:
            return cls(*sides, asserted=True)
        if re.search(r"\b(?:used to|previously|formerly|was|were)\b", text):
            parts = re.split(r"\b(?:now|but)\b", text, maxsplit=1)
            return cls(parts[1], parts[0], True) if len(parts) == 2 else cls("")
        # Attribute assertions need both an ordering and an evaluation.
        return cls(
            text,
            asserted=bool(
                re.search(
                    r"\b(?:better|best|preferred|preferable|wins?|priority|ideal|optimal|prefer)\b",
                    text,
                )
            ),
        )

    def direction(self, goal, dimension):
        if re.search(
            r"\b(?:not|never|or|no|don|doesn|neither|worse|loses?)\b", self.current
        ):
            return None
        return goal(self.current, dimension)


class Lessons:
    """Index confirmed meanings for this replay only, separately from options."""

    def __init__(self):
        self._confirmed = {}
        self._disputed = {}
        self._pending = {}

    def end_followup(self):
        self._pending = {}

    def mentions(self, text):
        words = set(re.findall("[a-z-]+", text.lower()))
        return any(
            k[2] in words for k in self._confirmed.keys() | self._disputed.keys()
        )

    def revise(self, text, turn, goal, units):
        """Resolve a definition edit against lesson identities, not live offers."""
        if len(text) > 300 or re.search(
            r'[\d?"“”]|\b(?:maybe|might|could|if|would|suggest|said|says|heard|asked|'
            r"write|draft|send|explain|translate|suppose|what|why|pick|choose|"
            r"thinks?|believes?|wants|prefers|apparently|perhaps|wonder|according|claims?|told|suggests?|"
            r"reports?|wrote|mentions?|seems?|opinions?|wish|imagine|pretend)\b",
            text,
            re.I,
        ):
            return
        words = set(re.findall("[a-z-]+", text.lower()))
        known = {**self._confirmed, **self._disputed}
        if not known:
            return
        order = RankingEdit.read(text)
        named = {k: s for k, s in known.items() if s.term in words}
        edit = words.intersection(
            {
                "actually",
                "correction",
                "correct",
                "change",
                "revise",
                "update",
                "redefine",
                "instead",
                "wrong",
            }
        )
        if not named and edit and words.intersection({"rule", "definition", "meaning"}):
            named = known
        resolving = bool(
            self._pending and (not named or named.keys() <= self._pending.keys())
        )
        if resolving and not named and len(words) <= 6:
            named = self._pending
        if not named or not (
            edit
            or (
                order.asserted
                and any(goal(order.current, s.dimension) for s in named.values())
            )
            or words.intersection({"mean", "means", "favor", "favors", "denotes"})
            or resolving
        ):
            return
        roots = {w.removesuffix("s") for w in words}
        dimensions = {units[w][0] for w in roots if w in units and len(w) > 1}
        dimensions.update(
            s.dimension
            for s in known.values()
            if s.dimension.removeprefix("count:") in roots
        )
        relations = {
            s.relation for s in named.values() if s.relation.removesuffix("s") in roots
        }
        targets = {
            k: s
            for k, s in named.items()
            if (not dimensions or s.dimension in dimensions)
            and (not relations or s.relation in relations)
        }
        if not targets or (
            resolving
            and not edit
            and not any(goal(text, s.dimension) for s in targets.values())
        ):
            return
        if len(targets) == 1:
            key, scale = next(iter(targets.items()))
            direction = order.direction(goal, scale.dimension)
            if direction:
                updated = replace(
                    scale, direction=direction, source_turn=turn, proposed=0
                )
                if resolving:
                    for other in self._pending:
                        if other != key and other in self._disputed:
                            self._confirmed[other] = self._disputed.pop(other)
                self._pending = {}
                self.remember(updated, turn)
                side = "lower" if direction < 0 else "higher"
                return (
                    targets,
                    updated,
                    f"I’ll use the {side} {scale.dimension.removeprefix('count:')} value for “{scale.term}”.",
                )
        # Unresolved edits invalidate only plausible referents during replay.
        self._pending = {k: s for k, s in targets.items() if k in self._confirmed}
        for key, scale in targets.items():
            self._confirmed.pop(key, None)
            self._disputed[key] = scale
        labels = [
            f"{s.term} ({s.relation} {s.dimension.removeprefix('count:')})"
            for s in targets.values()
        ]
        question = (
            ("Which rule should change, " + " or ".join(labels) + "?")
            if len(labels) > 1
            else f"For {labels[0]}, should I use the lower or higher value?"
        )
        return targets, None, question

    def remember(self, scale, turn):
        if (
            scale
            and scale.direction
            and scale.source_turn == turn
            and not scale.proposed
        ):
            self._confirmed[scale.dimension, scale.relation, scale.term] = scale
            self._disputed.pop((scale.dimension, scale.relation, scale.term), None)

    def requested(self, text, dimension, relation, *, followup=False):
        explicit = set(ask_terms(text))
        if followup:
            # Only treat a lone label as a request when there are live options.
            fragment = re.fullmatch(
                r"(?:the\s+)?([a-z-]+)(?:\s+(?:one|option|choice))?\?", text, re.I
            )
            if fragment:
                explicit.add(fragment[1].lower())
        matches = [
            s
            for (dim, rel, _), s in self._confirmed.items()
            if dim == dimension
            and rel == relation
            and (
                (
                    s.term in explicit
                    and (not followup or selection_fragment(text, s.term))
                )
                or requests_scale(text, s)
            )
        ]
        return matches[0] if len(matches) == 1 else None


_DESIRE = re.compile(
    r"^\s*(?:i|we)(?:(?:['’]d| would)\s+(?:like|prefer|want|rather(?: have)?)|"
    r"\s+(?:want|prefer|need|hope for|am looking for|are looking for))\s+(?:to\s+)?(.+)$",
    re.I,
)


def desired_output(clause):
    """Return the complement of an unquoted first-person request."""
    match = _DESIRE.fullmatch(clause.strip())
    if match and not re.search(
        r'\b(?:not|never|maybe|unless|if|used to)\b|["“”]', clause, re.I
    ):
        return match[1]


def comparative_goal(text, metric):
    """An expressed preference for an alternative, with its own metric."""
    for clause in re.split(r"[;.!?,:\n]", text):
        target = desired_output(clause)
        if (
            target
            and re.search(
                r"\b(?:one|option|choice|alternative|of the|of these|of those)\b",
                target,
                re.I,
            )
            and not re.search(
                r"\b(?:write|compose|draft|send|explain|why|sum|add)\b", target, re.I
            )
            and metric(target)
        ):
            return True
    return False


def selection_fragment(text, term):
    """Restrict goal-only turns to a selection or a short elliptical question."""
    if re.search(
        r"\b(?:said|called|heard|wondered|asked|thought|why|meaning|translate|define|explain|spell)\b",
        text,
        re.I,
    ):
        return False
    return bool(
        re.fullmatch(
            r"(?:the\s+)?" + re.escape(term) + r"(?:\s+(?:one|option|choice))?\?",
            text,
            re.I,
        )
        or re.match(
            r"(?:please\s+)?(?:choose|select|pick|recommend|find|show me|give me|which|who)\b",
            text,
            re.I,
        )
    )


# A comparison adjective is an open slot, never a table of preassigned winners.
_CUE = re.compile(r"\b([a-z][a-z-]{2,}est)\b", re.I)
_SLOT = re.compile(
    r"\b(?:(?:who|what|which(?: one)?)\s+(?:is|would be|counts as)|"
    r"pick|choose|select|recommend|find|show me|give me)\s+"
    r"(?:the\s+)?([a-z][a-z-]{2,})\s*(?:one|option|choice|please)?\s*$",
    re.I,
)


def ask_terms(text):
    for clause in re.split(r"[;.!?,:\n]", text):
        if re.search(
            r"\b(?:which|who|what|pick|select|choose|recommend|rank|find|give me|show me)\b",
            clause,
            re.I,
        ):
            cue = _SLOT.search(clause)
            if cue and cue[1].lower() not in {
                "it",
                "this",
                "that",
                "one",
                "eligible",
                "valid",
                "available",
                "allowed",
                "left",
                "possible",
                "best",
                "better",
            }:
                yield cue[1].lower()
            else:
                yield from (m[1].lower() for m in _CUE.finditer(clause))


def requests_scale(text, scale):
    """Use the shared speech-act reader only for a confirmed concept.

    The term needs to be in the request, not just in an observation or
    an attributed statement. Do not turn other deliverables into choices.
    """
    if not scale or not scale.direction or scale.term not in text.lower():
        return False
    from . import request_reading

    for part in re.split(r"[;.!?,:\n]", text):
        part = part.strip()
        if not re.search(r"\b" + re.escape(scale.term) + r"\b", part, re.I):
            continue
        if re.search(
            r"\d|\b(?:why|define|describe|explain|translate|spell|mean|meaning|call|called|named|instead|opposite|avoid|except|heard|asked|says|thought|might)\b",
            part,
            re.I,
        ):
            continue
        if request_reading._is_ask(part):
            return True
    return False


def explanation(scale):
    side = "lower" if scale.direction < 0 else "higher"
    return f"Using your meaning of “{scale.term}”, I favored the {side} value. "


_UNDER_20 = dict(
    NUMBER_WORDS,
    **{
        k: v
        for v, k in enumerate(
            "thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), 13
        )
    },
)
_TENS = {
    name: i * 10
    for i, name in enumerate(
        "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2
    )
}
_SMALL = "|".join(k for k, v in _UNDER_20.items() if 0 < v < 10)
_WORDS = re.compile(
    r"\b(?:("
    + "|".join(_TENS)
    + r")(?:[- ]("
    + _SMALL
    + r"))?|("
    + "|".join(sorted(_UNDER_20, key=len, reverse=True))
    + r"|an?))(?=\s+([a-z]+)\b)",
    re.I,
)
_FRACTION = re.compile(
    r"\b(half|(?:a |one )?quarter)(?: of)?(?: an?)?(?=\s+([a-z]+)\b)", re.I
)


def numeric_surface(text, units):
    """Substitute digits with padding so source offsets survive normalization."""

    def convert(m):
        unit = m[4].lower()
        if unit not in units and unit.removesuffix("s") not in units:
            return m[0]
        if m[1]:
            n = _TENS[m[1].lower()] + _UNDER_20.get((m[2] or "").lower(), 0)
        else:
            n = _UNDER_20.get(m[3].lower(), 1)
        return str(n).ljust(len(m[0]))

    def fraction(m):
        if m[2].lower() not in units:
            return m[0]
        return ("0.5" if m[1].lower() == "half" else "0.25").ljust(len(m[0]))

    normalized = _WORDS.sub(convert, _FRACTION.sub(fraction, text))

    def combine(m):
        if m[2].lower().removesuffix("s") not in units:
            return m[0]
        frac = ".5" if m[3].lower() == "half" else ".25"
        return (m[1] + frac).ljust(len(m[0]) - len(m[2])) + m[2]

    return re.sub(
        r"(?<![\w.])(\d{1,8})\s+([a-z]+)\s+and\s+(?:a |one )?(half|quarter)\b",
        combine,
        normalized,
        flags=re.I,
    )


def missing_subjects(text, relation, names):
    """Look for additional parallel clauses with no recognized measurement."""
    if not relation or not re.fullmatch(r"[a-z]+", relation):
        return ()
    starts = r"(?:^|[;,.!?\n]|\b(?:and|but|while|whereas)\b)\s*"
    subjects = re.finditer(
        starts + r"([a-z][\w-]*)\s+" + re.escape(relation) + r"\b", text, re.I
    )
    return tuple(
        dict.fromkeys(
            m[1]
            for m in subjects
            if m[1].lower() not in names
            and m[1].lower()
            not in {"which", "what", "who", "it", "that", "this", "one", "he", "she"}
        )
    )
