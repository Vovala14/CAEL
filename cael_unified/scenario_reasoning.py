"""Interpret changes in a hypothetical premise and project their consequences."""
from dataclasses import dataclass
import re

from . import confidence
from .discussion import _allowed
from .understand import content, stem

_SCENARIO = re.compile(
    r"(?:(?:if|suppose|imagine) (?P<premise>.+?)[,.;]\s+(?P<ask>.+)|"
    r"(?P<first>.+?) if (?P<after>.+))\?", re.I)
_EFFECT = re.compile(
    r"^(?:how (?:would|might|could) .+?\b(?:chang\w*|adapt\w*|adjust\w*|respond\w*|"
    r"react\w*|be affect\w*|be different|deal with|cope|be reshaped)|"
    r"(?:what|which) (?:else )?(?:might|would|could) (?:happen|change|be different)|"
    r"what (?:effect|impact|difference)s? (?:might|would|could) .+|"
    r"what (?:would|might|could) .+?\b(?:do differently|do next|do instead|notice))\b", re.I)
# The spans are deliberately limited to one change and one requested consequence.
_COMPOUND = re.compile(r"\b(?:but|unless|except|or if|and if|even though|and then|because)\b", re.I)
_OBLIGATION = re.compile(r"^(?:i|my|you|your|he|she|they|someone|it)\s", re.I)
_MULTI = re.compile(r"\b(?:and|or)\b", re.I)
_QUESTION_WORD = re.compile(r"\b(?:how|what|why|which|who|when|where)\b", re.I)
_LOW_SUPPORT = re.compile(
    r"^chat/(?:guard-unsure|team-last-resort|(?:talk|core-talk)-unsure|"
    r"general-answer-(?:understood|honest)|conversation-card-clarify|cause-uncertain)$")
_TOPIC_ONLY = re.compile(
    r"^chat/(?:advice(?:-schema|-pattern)?|general-answer-[\w-]+|topic-card|about-how|local-ident|"
    r"core-knowledge|plus-hypothetical|explain|local-knowledge|core-open)$")
_CHANGE_CUE = re.compile(
    r"\b(?:would|could|might|depends|likely|less|more|instead|in that case|under that|"
    r"without|move to|adapt|shift|change|switch|rely on)\b", re.I)


@dataclass(frozen=True)
class Scenario:
    premise: str
    question: str


@dataclass(frozen=True)
class Change:
    subject: str
    operation: str
    level: str


@dataclass(frozen=True)
class Rule:
    mechanism: str
    response: str
    limiting_factor: str


_CHANGES = (
    ('loss', r"stopped (?:running|working|operating|opening)|closed(?: down)?|shut down|disappeared|"
             r"went offline|(?:were|was|became) (?:unavailable|inaccessible)|"
             r"no longer (?:ran|worked|operated|opened|existed)"),
    ('hours', r"(?:opened|stayed open|ran|operated) (?:\w+ )?(?:(?:\d+(?:\.\d+)?|an?|one|two|three|four|five|six) "
              r"(?:hours?|days?|minutes?) )?(?:longer|later|earlier)|"
              r"(?:had|got|added) (?:longer|extended|extra) (?:opening )?hours"),
    ('free', r"(?:became|were|was|went) (?:completely )?free(?: to use)?|stopped charging(?: for entry)?|"
             r"(?:lost|abolished|removed) (?:its|their|the) (?:fee|fees|entry charge)"),
    ('cost', r"(?:doubled|tripled|rose|increased|went up) in (?:price|cost)|"
             r"(?:doubled|tripled|raised|increased) (?:its|their|the) (?:prices?|fees?|charges?)"),
    ('visible', r"(?:became|were|was) (?:visible|public|accessible) to (?:everyone|the public|all members)|"
                r"(?:were|was) (?:made public|published for everyone to see)|went public"),
    ('anonymous', r"(?:became|were|was|went) (?:fully )?anonymous|"
                  r"(?:stopped|quit) (?:showing|displaying|listing) (?:users?'?|people[’']s) names"),
    ('capacity', r"(?:lost|cut|halved|reduced) (?:half of )?(?:its|their|the) (?:capacity|available places|seats)|"
                 r"(?:could|would) (?:serve|seat|carry|admit) only half as many people"),
    ('required_channel', r"could only be (?:made|submitted|booked|collected|requested|bought) in person|"
                         r"were (?:in-person only|available only in person)"),
    ('limit', r"(?:were|was) limited to (?:one|two|three|\d{1,2}) [\w -]+? "
              r"(?:per|at a time for each) (?:person|visitor|household|family|member|visit|day|week)"),
    ('indicator', r"(?:showed|displayed|had|got|could see) (?:a |an )?(?:public |live |shared |floating )?"
                  r"(?:counter|timer|display) (?:showing|displaying|indicating) how long .+ (?:spoke|talked|had spoken|had been talking)"),
    ('access', r"(?:became|were|was) (?:available|accessible|open) to (?:everyone|all residents|all members|the public)|"
               r"(?:opened|were opened|was opened) to (?:everyone|the public|all residents)"),
)
_OPERATIONS = tuple((name, re.compile(
    rf"(?P<subject>.+?) (?P<level>{pattern})(?:\s+(?:for|during|on|every|from|until)\b(?P<period>.*))?", re.I))
    for name, pattern in _CHANGES)
_RULES = {
    'loss': Rule("The people who rely on {subject} would lose their usual way to get the same service.",
                 "Some would switch to an alternative or combine trips or tasks. Others would postpone what they had planned.",
                 "If the alternatives are already busy or hard to reach, the extra demand could create queues or leave some people without access."),
    'hours': Rule("The changed hours for {subject} would let some people use it at times that were previously unavailable.",
                  "Some existing visits would shift into the new hours. People whose work or schedules ruled out the old hours could start using it.",
                  "The gain would depend on whether the extra time overlaps with people's free time and whether staff and transport are available then."),
    'free': Rule("Taking away the fee for {subject} removes one reason people put off using it.",
                 "Some people would try it for the first time, and existing users might use it more often.",
                 "With the same capacity, demand at busy times could rise faster than supply. Queues or booking rules would then matter more."),
    'cost': Rule("A higher price for {subject} makes the same amount of use harder to afford.",
                 "People with substitutes could switch or cut back. Those who depend on it would have less room to adapt.",
                 "The shift would be smaller if there is no workable alternative, even though users would bear more of the cost."),
    'visible': Rule("Making {subject} visible gives different people access to the same information.",
                    "People could spot conflicts and coordinate earlier. They might also change what they share because more people can see it.",
                    "The benefit depends on whether what becomes visible is actionable. Revealing unnecessary personal details could discourage participation."),
    'anonymous': Rule("Removing names from {subject} makes it harder to attach a response to an individual.",
                      "Some people would be more willing to speak freely, especially about concerns they might otherwise keep to themselves.",
                      "Following up or giving an individual credit could become harder. People may still be identifiable from the details they share."),
    'capacity': Rule("With fewer places available through {subject}, the same demand would compete for less space.",
                     "People might book earlier, move to quieter times, share a slot or find another provider.",
                     "Without spare capacity elsewhere, whoever can plan ahead has an advantage and people with rigid schedules are more likely to miss out."),
    'required_channel': Rule("An in-person requirement for {subject} adds a trip and a time commitment.",
                             "People nearby with flexible schedules could keep using it. People who live farther away or cannot attend during open hours might delay or drop out.",
                             "The size of the change depends on where the service is offered and whether there are accessible hours or locations."),
    'limit': Rule("A cap on {subject} changes how much any one user can take at a time.",
                  "Users taking several at once would have to prioritize or come back. If supply was scarce, leaving more for the next person could widen access.",
                  "The benefits depend on whether stock is scarce and whether additional visits are practical for people who need several items."),
    'indicator': Rule("A visible speaking-time indicator would make unequal participation easier to notice.",
                      "A person who has spoken for a long time might pause and invite someone else in. The group could spot when a few people dominate.",
                      "If people treat the timer as a score, it could add pressure or cut short useful contributions. Duration alone cannot show whose input mattered."),
    'access': Rule("Opening {subject} to more people changes who is allowed to use it.",
                   "Some of the newly eligible people could start taking part, especially if eligibility was their main barrier.",
                   "A rule change by itself does not add space or staff. If demand grows, queues or scheduling can still limit who actually benefits."),
}
_NAVIGATION = re.compile(r"\b(?:signs?|noticeboards?|timetables?|departure boards?|labels?|maps?)\b", re.I)
_TIMEKEEPING = re.compile(r"\b(?:clocks?|watches?|timers?|timepieces?)\b", re.I)
_QUESTION_ARTIFACT = re.compile(
    r"if you could ask (?P<recipient>[\w'’ -]+?) (?:just |only )?one "
    r"(?P<binary>yes[- ]or[- ]no )?question about (?P<topic>[\w'’ -]+?), "
    r"what would (?:it be|you ask)\?", re.I)


def _one_question(text):
    match = _QUESTION_ARTIFACT.fullmatch(text)
    if not match or not _allowed(text):
        return None
    topic = match['topic'].strip()
    if len(topic.split()) > 12 or _COMPOUND.search(topic) or _MULTI.search(topic):
        return None
    if match['binary']:
        question = f"Has anything about {topic} surprised you enough to change what you do?"
    else:
        question = f"When you think about {topic}, what is one trade-off people outside your work rarely see?"
    return dict(route='chat/scenario-question', response=question,
                details='Composed one question around the stated topic and format.')


def _homogeneous(subject):
    if not _MULTI.search(subject):
        return True
    items = re.split(r"\band\b", subject, flags=re.I)
    return (len(items) >= 2 and not re.search(r"\bor\b", subject, re.I)
            and any(all(pattern.search(item) for item in items)
                    for pattern in (_NAVIGATION, _TIMEKEEPING, _TRANSPORT)))


_TRANSPORT = re.compile(r"\b(?:ferr(?:y|ies)|buses?|rail(?:way)?|trains?|shuttles?|transit|tram|bridge)\b", re.I)


def parse(text):
    text = text.strip()
    match = _SCENARIO.fullmatch(text)
    if not match or not _allowed(text):
        return None
    premise, question = ((match['premise'], match['ask']) if match['premise']
                         else (match['after'], match['first']))
    if (not _EFFECT.match(question) or _COMPOUND.search(premise) or
            _QUESTION_WORD.match(premise) or len(premise.split()) > 32
            or re.search(r'\b(?:and|or) (?:how|what|when|where|why|who|which)\b', question, re.I)):
        return None
    return Scenario(premise, question)


def _change(premise):
    for operation, grammar in _OPERATIONS:
        match = grammar.fullmatch(premise)
        if not match:
            continue
        subject = match['subject']
        if not re.fullmatch(r"[\w'’ -]{3,90}", subject) or _OBLIGATION.match(subject) or not _homogeneous(subject):
            return None
        period = match['period'] or ''
        if re.search(r"\b(?:and|or|unless|with|because)\b", period, re.I):
            return None
        rendered = subject[0].lower() + subject[1:] if subject.split()[0] in ('A', 'An', 'The', 'All', 'Every') else subject
        return Change(rendered, operation, match['level'])
    return None


def reply(text):
    composed = _one_question(text.strip())
    if composed:
        return composed
    scenario = parse(text)
    if not scenario or not (change := _change(scenario.premise)):
        return None
    rule = _RULES[change.operation]
    action = rule.response
    if change.operation == 'loss':
        if _TIMEKEEPING.search(change.subject):
            action = ("People could coordinate around daylight, recurring events or a working shared time source. "
                      "Plans that need precise timing would be harder until people agree on a common reference.")
        elif _NAVIGATION.search(change.subject):
            action = ("People who already know their way could rely on memory. Newcomers might ask someone, use a posted substitute or leave extra time to find where to go.")
        elif _TRANSPORT.search(change.subject):
            action = ("Passengers with another route could switch to it or share rides. "
                      "People without a practical route might combine errands, change when they travel or postpone trips.")
    return dict(route='chat/scenario-effects',
                response=f"If {scenario.premise[0].lower() + scenario.premise[1:]}, "
                         f"here's what I would expect. {rule.mechanism.format(subject=change.subject)} "
                         f"{action} {rule.limiting_factor}",
                details=f"Projected conditional effects from the stated change: {change.operation}.")


def keep_on_task(text, draft):
    """Catch noun-only fallbacks for a clearly identified consequence question."""
    if draft.get('sources') or draft.get('verification') or confidence.label(draft) in ('verified', 'sourced'):
        return None
    route = draft.get('route', '')
    if not (_LOW_SUPPORT.fullmatch(route) or _TOPIC_ONLY.fullmatch(route)):
        return None
    scenario = parse(text)
    if not scenario or _LOW_SUPPORT.fullmatch(route):
        return None
    body = draft.get('response', '')
    premise_terms = {stem(word) for word in content(scenario.premise)}
    reply_terms = {stem(word) for word in content(body)}
    if _CHANGE_CUE.search(body) and len(premise_terms & reply_terms) >= 2:
        return None
    return dict(route='chat/scenario-clarify',
                response="I can't predict the effects of that change from the information here. "
                         "Whose behavior or experience would you most like to explore?",
                details='The draft did not address the hypothetical consequence.')
