"""Separate an observed behavior from a claim about someone else's intent."""
import re

from .discussion import _allowed

_QUESTION = re.compile(
    r"(?:does? (?:this|that|it|that observation)(?: (?:alone|on its own|by itself|really))? "
    r"(?:mean|prove|show|tell (?:me|us))(?: that)?|"
    r"is (?:this|that|it)(?: (?:alone|on its own|by itself))? (?:proof|enough to (?:say|think|show|conclude))(?: that| of)?|"
    r"can (?:i|we) (?:assume|conclude|tell|be sure)(?: from (?:just )?(?:this|that|it))? that) (?P<claim>[^?]+)",
    re.I)
_ATTITUDE = re.compile(r"\b(?:want(?:s|ed)?|care(?:s|d)?|means? to|intend(?:s|ed)?|deliberately|on purpose|"
                       r"upset|angry|annoyed|offended|bored|indifferent|uninterested|embarrassed|worried|"
                       r"avoids?|avoiding|lost interest|ignoring|ignores?|trust(?:s|ed)?|"
                       r"dislike(?:s|d)?|hate(?:s|d)?|like(?:s|d)?|approve(?:s|d)?|support(?:s|ed)?)\b", re.I)
_DIRECT_REPORT = re.compile(r"\b(?:said|told|wrote|texted|wrote back|explained|admitted|stated|confirmed|"
                            r"answered that|showed me why|asked whether)\b|[“”\"]", re.I)
_COMPLEX = re.compile(r"\b(?:because|unless|although|except|before|or else|at least|too many|"
                      r"and then|which means|always|never|diagnos\w*|lawsuit|cheat\w*|threat\w*)\b", re.I)
_PATTERNS = tuple((label, re.compile(pattern, re.I), possibility, clue) for label, pattern, possibility, clue in (
    ('missing response', r"\b(?:hasn['’]t|haven['’]t|hadn['’]t|didn['’]t|did not|has not|have not|had not|never) "
                        r"(?:yet )?(?:answer|repl(?:y|ied)|respond(?:ed)?|write back|call back)\b|"
                        r"\b(?:still )?(?:no reply|no response|haven['’]t heard back|didn['’]t hear back)\b",
     'They might have missed the message or needed more time to answer.',
     'A clear reply about what they want, or a consistent pattern across different situations, would tell you more.'),
    ('short response', r"\b(?:(?:one|single)[- ]word|very short|brief|short|abrupt|curt) (?:reply|answer|message|response)\b",
     'They might have been in a hurry, or that might be their usual way of writing.',
     'Compare it with how they normally respond, or check the part that sounded different to you.'),
    ('delay or cancellation', r"\b(?:cancel(?:led|ed)|postponed|rescheduled|moved|put off|delayed|called off)\b",
     'Their availability or priorities might have changed.',
     'Whether they suggest another time, and what they say about the change, would give you more to go on.'),
    ('little participation', r"\b(?:stayed|went|was|were|seemed|got) (?:very |pretty |completely )?(?:quiet|silent)\b|"
                             r"\b(?:barely|hardly) (?:spoke|talked|said anything)|"
                             r"\b(?:didn['’]t|did not) (?:speak|talk|join in|take part)\b",
     'They might have been listening, waiting for a turn, or unsure what to add.',
     'What they say when they have an easy chance to respond would be more informative.'),
    ('missing invitation', r"\b(?:wasn['’]t|weren['’]t|was not|were not|didn['’]t get) (?:been )?(?:invited|an invitation|included)\b|"
                           r"\b(?:left (?:me|us) out|no invitation)\b",
     'There might have been a smaller guest list, a practical limit, or a missed invitation.',
     'A direct explanation or a repeated pattern would give you better evidence about whether it was deliberate.'),
))
_DESCRIBED_LENGTH = re.compile(r'\b(?:a )?(?:one|single)[- ]word (?=(?:reply|answer|message|response)\b)', re.I)
_REPORTED_NEGATION = re.compile(r"^((?:they|he|she)\s+)(?:don['’]t|doesn['’]t|do not|does not) (?=want|need)", re.I)


def _allowed_event(event):
    # A description of the other person's reply length is not an output format.
    return _allowed(_DESCRIBED_LENGTH.sub('a brief ', event))


def _observation(messages):
    text = messages[-1]['content'].strip()
    if len(text) > 420 or text.count('?') > 1:
        return None
    parts = re.split(r'(?<=[.!])\s+', text)
    question = parts.pop().rstrip('? ')
    match = _QUESTION.fullmatch(question)
    if not match or not _ATTITUDE.search(match['claim']) or _COMPLEX.search(match['claim']):
        return None
    # Negation inside the actor's reported attitude is not a request directed at CAEL.
    claim = _REPORTED_NEGATION.sub(r'\1reported that they ', match['claim'])
    if not _allowed(question[:match.start('claim')] + claim):
        return None
    if not parts:
        prior = messages[-3:-1]
        if not prior or prior[0].get('role') != 'user':
            return None
        parts = [prior[0]['content'].strip()]
    if len(parts) != 1:
        return None
    event = parts[0].strip()
    if (not _allowed_event(event) or '?' in event or _DIRECT_REPORT.search(event) or _COMPLEX.search(event)
            or not 4 <= len(event.split()) <= 36):
        return None
    available = [(label, possibility, clue) for label, pattern, possibility, clue in _PATTERNS if pattern.search(event)]
    if len(available) != 1:
        return None
    if re.match(r"^(?:I|we)\s+(?:didn't|did not|haven't|have not|cancelled|postponed|rescheduled|"
                r"stayed|went|got|was|were)\b", event, re.I):
        # An observation about the speaker's own action is insufficient for
        # these rules about interpreting another person's behavior.
        if not re.search(r"\b(?:heard back|a (?:short|brief|one[- ]word) reply|invited|included)\b", event, re.I):
            return None
    return event, match['claim'], available[0]


def reply(messages):
    if not (result := _observation(messages)):
        return None
    event, claim, (label, possibility, clue) = result
    leads = {
        'missing response': 'A missing reply on its own leaves their intentions unclear.',
        'short response': 'A short reply leaves room for several readings.',
        'delay or cancellation': 'A change of plans on its own gives you little information about their motive.',
        'little participation': 'Being quiet leaves room for several interpretations.',
        'missing invitation': 'An invitation you didn’t get leaves the reason open.',
    }
    return dict(route='chat/observation-intent', response=f'{leads[label]} {possibility} {clue}',
                observation=dict(event=event, interpretation=claim, signal=label),
                details='Distinguished the observed behavior, alternative explanations and evidence that would clarify it.')
