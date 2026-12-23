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


def coordinated_statements(text):
    """Split a coordinated list of complete assertions, preserving noun lists.

    Commas outside quotations are candidates only when each resulting
    proposition has its own grammatical subject and verb.
    """
    from .grammar import subject_and_verbs
    separators=list(re.finditer(r';\s*|,\s*(?:and\s+)?',mask_quotes(text),re.I))
    if not separators:
        return (text,)
    pieces=[]
    start=0
    for sep in separators:
        pieces.append(text[start:sep.start()].strip())
        start=sep.end()
    pieces.append(text[start:].strip())
    if any(not piece or re.match(r'(?i)^(?:or|but|if|unless|since|because|although|while|when)\b',piece)
           or not subject_and_verbs(piece)[0] for piece in pieces):
        return (text,)
    return tuple(piece[:1].upper()+piece[1:].rstrip(' .')+'.' for piece in pieces)

