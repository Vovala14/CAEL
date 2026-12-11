"""Stable source spans for bounded clause readers."""
from dataclasses import dataclass
import re

_BOUNDARY = re.compile(r';[ \t]*|\n+|(?<![aApP]\.[mM]\.)(?<=[.?!])[ \t]+|(?<=[aApP]\.[mM]\.)[ \t]+(?=[A-Z])')
_QUOTE = re.compile(r'"[^"\n]*"|“[^”\n]*”|‘[^’\n]*’|(?<!\w)\'[^\'\n]+\'(?!\w)')


@dataclass(frozen=True)
class Clause:
    text: str
    start: int
    end: int


def mask_quotes(text):
    return _QUOTE.sub(lambda match: ' ' * len(match[0]), text)


def clauses(text):
    start = 0
    for stop in [*(match.span() for match in _BOUNDARY.finditer(mask_quotes(text))), (len(text), len(text))]:
        raw = text[start:stop[0]]
        value = raw.strip()
        if value:
            begin = start + len(raw) - len(raw.lstrip())
            yield Clause(value, begin, begin + len(value))
        start = stop[1]

