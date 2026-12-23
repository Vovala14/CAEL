"""Plan low-stakes choices by the kind of decision and the user's stated purpose."""
from dataclasses import dataclass
import re

from .discussion import _allowed

_METHOD = (r"(?:how (?:do|can|should|would) (?:i|we|you)|how to|"
           r"what(?: is|'s) (?:a good|the best|a practical) way to) (?:pick|choose|select|decide on)|"
           r"(?:any (?:tips|advice) (?:for|on)|how (?:do|should) (?:i|we) go about) (?:picking|choosing|selecting)")
_STATED = re.compile(r"(?:(?:i|we) (?:need|want) to (?:pick|choose|select)|"
                     r"(?P<owner>(?:my|our) [\w -]+?) needs to (?:pick|choose|select|find)) (?P<object>.+?)[.!] "
                     r"(?:how (?:should|would|do) (?:i|we|you) decide|where (?:do|should) (?:we|i) start)\??", re.I)
_REQUIREMENT = re.compile(r"(?:it|the choice) (?:must|has to|needs to) ([\w 'РІР‚в„ў-]+)[.!]?", re.I)

# Each method defines a trial that produces observable evidence about a choice.
_METHODS = (
    ('name|title|label|heading', 'Try each candidate on someone who has no background. Ask what they expect it to mean, then see which they can recall later.'),
    ('date|time|slot|schedule', 'Offer two or three real time slots. Ask who can attend each one and whether anyone essential would be left out. Choose among the feasible slots first.'),
    ('venue|site|location|route', 'Walk through each option as a participant would. Check how people arrive, where they might get stuck, and what happens if someone needs to leave early.'),
    ('layout|format|arrangement|design', 'Make two rough versions using the same content. Give someone one typical task with each version and watch where they hesitate or miss a step.'),
    ('theme|concept|idea', 'Sketch two different versions. For each, try planning one concrete activity that fits it and check what people would actually need to take part.'),
)
_PREPARATION = re.compile(r"(?:(?:a|an|the|our|my) )?([\w -]+?) (?:for|of) ([\w 'РІР‚в„ў-]+)", re.I)
_UNHANDLED = re.compile(r"\b(?:or|but|except|unless|instead|versus|without|avoid|not|before|after|if|under|within|only)\b", re.I)


# These requests explicitly ask for a different operation from troubleshooting.
# Only inspect the governing verb, so "remove the stain before choosing a frame"
# remains a removal request.
_NON_REMEDY = re.compile(
    r"^(?:(?:how (?:do|can|should|would) (?:i|we|you)|how to|"
    r"what(?: is|'s) (?:a good|the best|a practical) way to|(?:i|we) (?:need|want) to) "
    r"(?:choose|pick|select|design|draw|photograph|observe|illustrate|name|document|classify|decide on)\b|"
    r"(?:any (?:tips|advice) (?:for|on)|how (?:do|should) (?:we|i) go about) "
    r"(?:choosing|picking|selecting|designing|drawing|photographing|observing|documenting)\b|"
    r"why (?:do|does|might|would) [\w' -]+? (?:seem|feel|look)s?\b)", re.I)


def requests_other_operation(text):
    return bool(_NON_REMEDY.match(text.strip()) or _STATED.fullmatch(text.strip()))


@dataclass(frozen=True)
class Decision:
    target: str
    purpose: str
    trial: str


def parse(text):
    if not _allowed(text) or _UNHANDLED.search(text):
        return None
    question = text.strip().rstrip('?')
    request = re.fullmatch(r'(?i)(?:' + _METHOD + r') (?P<object>.+)', question) or _STATED.fullmatch(question)
    if not request:
        return None
    subject = request['object'].strip()
    fields = _PREPARATION.fullmatch(subject)
    owner = request.groupdict().get('owner')
    if owner:
        owner = re.sub(r'^(?:my|our) ', 'your ', owner, flags=re.I)
    if fields:
        target, purpose = fields.groups()
        if owner:
            purpose = f"{purpose} ({owner})"
    else:
        target = re.sub(r'^(?:a|an|the|my|our) ', '', subject, flags=re.I)
        purpose = owner or ''
    words = target.split()
    if not 1 <= len(words) <= 4 or not re.fullmatch(r"[a-zA-Z -]+", target):
        return None
    if re.search(r'\b(?:and|instead|versus|to|by|from|with)\b', target, re.I):
        return None
    # Coordinated subjects and trailing instructions have more than one requirement.
    if len(purpose.split()) > 9 or re.search(r'\b(?:and|then|please|with|that|which|while)\b', purpose, re.I):
        return None
    for kinds, trial in _METHODS:
        if re.fullmatch(kinds, words[-1], re.I):
            return Decision(target, purpose, trial)
    return None


def _first(plan):
    purpose = f" for {plan.purpose}" if plan.purpose else ""
    return f"When choosing {plan.target} options{purpose}, start with a small trial. {plan.trial}"


def _apply(plan, rules):
    rule = rules[-1]
    if re.search(r'\b(?:read|say|spell|pronounce|recognize|remember|understand|find|navigate)\b', rule, re.I):
        trial = "Give someone who hasn't seen the options a first try, with no hints. Record where they hesitate or need help."
    elif re.search(r'\b(?:fit|under|within|cost|last|minutes?|hours?|metres?|meters?)\b', rule, re.I):
        trial = "Test each candidate at the size, cost or duration you would actually use. Discard any that fail the stated limit."
    else:
        trial = "Try each option once under that condition. Keep only the ones that meet it."
    extra = ''
    if len(rules) > 1:
        extra = ' Each option must also ' + ' and '.join(rules[:-1]) + '.'
    purpose = f" for {plan.purpose}" if plan.purpose else ""
    return f"The {plan.target}{purpose} must {rule}. {trial}{extra}"


def reply(messages):
    index = len(messages) - 1
    requirements = []
    while index >= 0:
        text = messages[index]['content'].strip()
        constraint = _REQUIREMENT.fullmatch(text)
        if not constraint:
            break
        if (not _allowed(text) or index < 2 or messages[index-1]['role'] != 'assistant'
                or messages[index-2]['role'] != 'user'):
            return None
        requirements.append((constraint[1].strip(), messages[index-1]['content']))
        index -= 2
    plan = parse(messages[index]['content'].strip())
    if not plan:
        return None
    answer = _first(plan)
    rules = []
    for rule, prior_answer in reversed(requirements):
        if answer != prior_answer:
            return None
        rules.append(rule)
        answer = _apply(plan, rules)
    return dict(response=answer, route='chat/decision-method',
                details='Matched the choice, purpose and stated requirements to a practical trial.')


_OBSERVE = re.compile(
    r"(?:how (?:do|can|should|would) (?:i|we|you)|how to) "
    r"(?:observe|document|record|monitor|track) (?:the )?(?P<subject>[\w 'РІР‚в„ў-]+)", re.I)
_EVENTS = re.compile(r"\b(?:arrival|visits?|frequency|timing|duration|changes?|growth|movement|activity|pattern)\b", re.I)
_MEASUREMENT = re.compile(
    r"(?m)^\s*(?:[-*] |\d+\. )?(?:measure|sample|weigh|timestamp)\b|"
    r"\b(?:measure|count|sample|weigh|photograph|log|record|note|mark|timestamp|time) "
    r"(?:it|them|each|every|the|how|when|whether|both|its|your|any)\b|"
    r"\b(?:readings?|baseline|time series|data logger|sensor|hygrometer|moisture meter|sampling interval)\b", re.I)


def observation_repair(text, draft):
    """Validate the evidence-gathering operation in the body, excluding an echoed question."""
    observed = _OBSERVE.fullmatch(text.strip(' .!?'))
    if not observed or not _allowed(text) or _UNHANDLED.search(text):
        return None
    subject = observed['subject']
    if (not _EVENTS.search(subject) or len(subject.split()) > 14
            or re.search(r'\b(?:and|to(?! (?:a|an|the|my|our)\b)|how|remove|removal|cleaning|repair|replacement|treatment)\b', subject, re.I)):
        return None
    body = re.sub(re.escape(subject), '', draft.get('response', ''), flags=re.I)
    if _MEASUREMENT.search(body):
        return None
    if re.search(r'\b(?:arrival|visits?|frequency|activity)\b', subject, re.I):
        method = "Decide what counts as one event. Watch from the same spot for equal intervals and tally each event. Include intervals with a count of zero."
    elif re.search(r'\b(?:timing|duration)\b', subject, re.I):
        method = "Define a visible start and end. Record both times for each occurrence and compare the elapsed times across observations."
    else:
        method = "Choose one observable indicator and take an initial reading. Repeat at the same spot with the same method and units. Log each reading with the time and any change in conditions."
    return dict(route='chat/observation-method', response=f"To document {subject}, here's a repeatable method. {method}",
                details='Applied a sampling method to the requested observation.')
