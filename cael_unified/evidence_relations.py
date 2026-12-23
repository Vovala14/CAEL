"""Compile explicit relations from locally installed, attributable reference sentences."""
from dataclasses import dataclass
import re

from .topic_pack_rules import evidence_allowed

# Every rule preserves the original sentence. Roles are used only for retrieval
# and checking, and do not license a stronger restatement of the source.
_REVERSE = re.compile(r'\s+(?:because(?: of)?|due to|(?:is|are|was|were) caused by|'
                      r'results? from|arises? from|is a result of)\s+', re.I)
_FORWARD = re.compile(r'(?:,\s*so\s+|\s+(?:causes?|leads? to|results? in|'
                      r'produces?|gives? rise to|creates?|triggers?)\s+)', re.I)
_OCCURS = re.compile(r'\b(?:forms?|occurs?|takes? place|builds?(?: up)?|appears?|develops?|happens?) when\b', re.I)
_METHOD = re.compile(r'\s+(?:by\s+(?=[a-z]+ing\b)|through\s+(?=[a-z]+ing\b))', re.I)
_USE = re.compile(r'\s+(?:(?:is|are|can be|may be|traditionally|commonly) )?used (?:to|for|in)\s+', re.I)
_CONTRAST = re.compile(r'[,;]\s*(?:whereas|while|but)\s+', re.I)
_UNLIKE = re.compile(r'^unlike ([^,]+),\s*(.+)', re.I)
_EXAMPLE = re.compile(r'\s*(?:,\s*)?(?:such as|for example|examples? (?:of .+? )?include[s]?)\s+', re.I)
_QUESTION_OR_DEICTIC = re.compile(r"^\s*(?:what|why|when|where|how|who|should|would|does|do|did|"
                                  r"this|that|these|those|it|they|he|she|we|i|you|our|your|its|their|"
                                  r"however|therefore|and|but|also|then|as mentioned)\b", re.I)
_REFERENCE_INSIDE = re.compile(r'\b(?:see also|citation needed|described above|mentioned above|click here)\b', re.I)
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


@dataclass(frozen=True)
class Relation:
    kind: str
    target: str
    support: str
    sentence: str


def _clean(clause):
    return clause.strip(' \n.,;:')


def _usable(clause):
    return 2 <= len(_WORD.findall(clause)) <= 44 and not _QUESTION_OR_DEICTIC.search(clause)


def relations(sentence):
    """Return directed roles supported by the sentence's own connective."""
    sentence = sentence.strip()
    if ('?' in sentence or not evidence_allowed(sentence) or _REFERENCE_INSIDE.search(sentence)
            or _QUESTION_OR_DEICTIC.search(sentence)):
        return ()
    matches = []
    for marker, kind, flip in ((_REVERSE, 'reason', False), (_FORWARD, 'reason', True),
                               (_METHOD, 'method', False), (_USE, 'use', False),
                               (_CONTRAST, 'contrast', False), (_EXAMPLE, 'example', False)):
        link = marker.search(sentence)
        if not link:
            continue
        left, right = _clean(sentence[:link.start()]), _clean(sentence[link.end():])
        target, support = (right, left) if flip else (left, right)
        if _usable(target) and _usable(support):
            matches.append(Relation(kind, target, support, sentence))
    if link := _OCCURS.search(sentence):
        clause = sentence[:link.end() - len(' when')]
        conditioning = _clean(sentence[link.end():])
        if _usable(clause) and _usable(conditioning):
            matches.append(Relation('condition', clause, conditioning, sentence))
    if link := _UNLIKE.fullmatch(sentence.rstrip('.')):
        left, right = map(_clean, link.groups())
        if _usable(left) and _usable(right):
            matches.append(Relation('contrast', left, right, sentence))
    return tuple(matches)


def entries(evidence):
    for line in evidence.splitlines():
        yield from relations(line)
