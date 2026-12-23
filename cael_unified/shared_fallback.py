"""Choose among supported fallback replies using the requested kind of answer."""
from dataclasses import dataclass
import os
import re

from . import causal_cards, confidence, topic_cards
from .discussion import _allowed
from .topic_pack_rules import evidence_allowed

_CAUSE = re.compile(r"^(?:why (?!should|must|not\b)|how (?:does|do|did) (?!i\b|we\b|you\b)|what makes )(.+)$", re.I)
_CONDITIONAL = re.compile(
    r"^(?:(?:if|suppose|imagine) (?P<premise>.+?)[,.;]\s+(?P<ask>(?:how|what|which|where|who|why)\b.+)|"
    r"(?P<first>(?:what|how) (?:would|might|could)\b.+) if (?P<after>.+))$", re.I)
_EXAMPLE = re.compile(
    r"^(?:give me|tell me|share|name|what(?: is|'s)) (?:one|an?) "
    r"(?:(?P<quality>surprising|interesting|counterintuitive|concrete|good|unusual) )?"
    r"(?P<kind>fact|example|observation|case|instance)\b(?: (?:about|of|from|in) (?P<topic>.+))?$", re.I)
_GOAL = re.compile(
    r"^(?:what (?:would|could) make|what(?: is|'s) (?:a|one) (?:good |practical |simple )?way to make|"
    r"how (?:can|could|would|should) (?:i|we|you|they) make) (?P<target>.+?) "
    r"(?P<effect>easier to .+|less (?:confusing|noisy|fragile).*|more (?:accessible|legible|reliable|"
    r"usable|inviting|welcoming|organized|organised|engaging).*)$", re.I)
_OPEN_DESIGN = re.compile(r"^(?:design|redesign) (?P<target>.+?) (?:that is|to be) (?P<effect>.+)$", re.I)
_CHOICE = re.compile(
    r"^(?:which (?:.{1,65})?(?:should|would|could) (?:i|we|you) (?:pick|choose|try|start with)\b|"
    r"which (?:is|would be) (?:a |the )?(?:better|best)\b|"
    r"what (?:kind of|would you (?:choose|pick)|is (?:the |your )?(?:best|most|least|favorite|favourite)))", re.I)
_ARTIFACT = re.compile(r"^what (?:one |single )?question would you ask (?P<recipient>.+)$|^what would you ask (?P<target>.+)$", re.I)
_EXACT = re.compile(
    r"^(?:why (?:should|must|can't|cannot|don't|wouldn't) (?:i|we)|what is my|who am i|"
    r"how (?:much|many|old|long)|what (?:day|date|time|number|score))\b|"
    r"\b(?:[A-Z]{2,}\s*=>|is this (?:statement|argument) valid)\b", re.I)
_COMPOUND = re.compile(r"\b(?:and|or) (?:what|why|how|which|when|where|who)\b", re.I)
_EXPLAIN_TAIL = re.compile(r"(?:,? and (?:explain|tell me) why|,? and why(?: (?:is|does) (?:it|that) (?:true|surprising|happen))?)$")
_HELPFUL_ARTIFACT = re.compile(r"^what (?:is|are) (?:one|an?) (?:short |specific |single )?question .+|^what should .+ ask\b", re.I)
_SUPER_EXAMPLE = re.compile(r"^what(?: is|'s) (?:a|an|one|the most) (?:\w+ ){0,3}(?:fact|detail|example|habit|rule|"
                           r"pattern|mistake|event|lesson|shortcut|practice|sign|reason|risk)\b", re.I)
_PROPOSAL = re.compile(r"^(?:what (?:is|are) (?:one|some|a|two|three|the) (?:\w+ ){0,3}(?:ways?|options?|ideas?)\b|"
                       r"what (?:might|could|would) (?:help|improve|make|you change)\b|"
                       r"how can (?:communities|cities|organizations|companies|workplaces|schools|families|"
                       r"libraries|museums|teams|groups|people) (?:make|help|ensure|encourage|reduce|improve|keep)\b|"
                       r"what makes .+? (?:easier|better|harder|useful|memorable|welcoming)\b)", re.I)
_MECHANISM = re.compile(
    r"\b(?:because|since|causes?|leads? to|results? in|drives?|prevents?|helps?|lets?|allows?|enables?|"
    r"makes?|means?|creates?|raises?|lowers?|reduces?|increases?|reflects?|blocks?|slows?|traps?|"
    r"holds?|limits?|keeps?|conserves?|reduces?|by (?:\w+ing)|depends on)\b|[,;]\s+so\b", re.I)
_HYPOTHETICAL = re.compile(r"\b(?:might|would|could|likely|if|in that case)\b", re.I)
_PROPOSAL_BODY = re.compile(r"(?:^|\n|[.!]\s+)\s*(?:[-*]\s+|\d+[.)]\s+)?(?:you could |i would |i'd |"
                            r"consider |try |start |put |use |add |make |place |keep |move |group |build |"
                            r"give |offer |replace |write |label |set |choose |check )", re.I)
_PICK_BODY = re.compile(r"\b(?:i(?:'d| would) (?:choose|pick|take|start with|go with|use)|"
                        r"my (?:choice|pick)|(?:choose|pick|try|start with))\b", re.I)
_PERSONAL_EVIDENCE = re.compile(r"\b(?:when i was|as a child|my childhood|i once|i remember|i visited|i grew up|"
                                r"i learned this (?:when|after)|my hometown)\b", re.I)
_EXTRA = frozenset("occur occurrence experience actual could should would start begin kind case fact example option "
                   "part suggest practical plausible imagine suppose effect contribute theoretical project answer "
                   "assume assuming supposed supporting example thing change first something anything".split())
_MISROUTES = re.compile(
    r'^chat/(?:advice[\w-]*|about-how|beginner|card-[\w-]+|concept|conversation-card[\w-]*|'
    r'core-[\w-]+|dialogue-(?:advice|topic|slot)|discussion-[\w-]+|everyday[\w-]*|explain[\w-]*|'
    r'fun-fact|general[\w-]*|guard-unsure|local-[\w-]+|observation-method|open-retrieval|'
    r'picture-in-chat|plus-[\w-]+|problem[\w-]*|reader|scenario-[\w-]+|solve-(?:logic|math)|'
    r'talk-[\w-]+|team-last-resort|thinking[\w-]*|topic-card|vynly-faq|web-[\w-]+)$')
_BUILT_FOR = {
    'chat/card-cause': 'explanation',
    'chat/card-example': 'example',
    'chat/card-comparison': 'choice',
    'chat/discussion-tradeoff': 'choice',
    'chat/discussion-evidence': 'explanation',
    'chat/scenario-effects': 'consequence',
    'chat/scenario-question': 'artifact',
    'chat/decision-method': 'proposal',
    'chat/observation-method': 'proposal',
}


@dataclass(frozen=True)
class Request:
    kind: str
    focus: str
    prompt: str
    premise: str = ''
    target: str = ''


def _terms(text):
    return topic_cards.stems(text) - topic_cards.GENERIC - _EXTRA


def _request(text):
    prompt = text.strip()
    if not _allowed(prompt) or '\n' in prompt or _EXACT.search(prompt):
        return None
    question = prompt.rstrip(' ?.!')
    question = re.sub(r'^(?:(?:please|can you|could you|would you)\s+)', '', question, flags=re.I)
    without_reason = _EXPLAIN_TAIL.sub('', question.casefold())
    if _COMPOUND.search(without_reason):
        return None
    scenario = _CONDITIONAL.fullmatch(question)
    if scenario:
        ask = scenario['ask'] or scenario['first']
        premise = scenario['premise'] or scenario['after']
        if re.match(r'^(?:how (?:many|much)|what (?:time|date|number|is the total))\b', ask, re.I):
            return None
        if _ARTIFACT.match(ask) or _HELPFUL_ARTIFACT.match(ask):
            return Request('artifact', ask, prompt, premise)
        if re.match(r'^(?:how (?:would|could|might)|what (?:would|might|could) (?:happen|change)|why)\b', ask, re.I):
            return Request('consequence', ask, prompt, premise)
        return Request('choice' if re.match(r'^(?:which|what|where|who)\b', ask, re.I) else 'proposal',
                       ask, prompt, premise)
    if goal := (_GOAL.fullmatch(question) or _OPEN_DESIGN.fullmatch(question)):
        return Request('proposal', goal['effect'], prompt, target=goal['target'])
    if _PROPOSAL.match(question):
        return Request('proposal', question, prompt)
    if cause := _CAUSE.match(question):
        return Request('explanation', cause[1], prompt)
    if example := _EXAMPLE.fullmatch(without_reason):
        return Request('example', example['topic'] or question, prompt)
    if _SUPER_EXAMPLE.match(question):
        return Request('example', question, prompt)
    if _CHOICE.match(question):
        return Request('choice', question, prompt)
    if artifact := _ARTIFACT.fullmatch(question):
        return Request('artifact', artifact['recipient'] or artifact['target'], prompt)
    return None


# These rules implement different ways to change a design, keyed by the requested outcome.
# They can be applied to any stated object or setting, with all work scoped to that setting.
_DESIGN_METHODS = (
    (r"\b(?:distinguish|tell apart|recognize|recognise|identify)\b",
     "Assign each type a distinct mark and position. Keep existing labels if they help, and give each type a second cue someone can use independently.",
     "Try identifying an item without the first cue. A second cue can prevent mix-ups when the first one is hard to see."),
    (r"\b(?:follow|find|navigate|locate)\b",
     "Put a short cue where each decision happens. Use the same words there as at the start, and distinguish the important choices before adding detail.",
     "Ask someone unfamiliar with it to find a destination without coaching. Where they pause tells you where a cue is missing."),
    (r"\b(?:repair|replace|fix|maintain)\b",
     "Make the pieces that wear out removable on their own. Give them the same visible attachment where practical and leave room to reach it.",
     "Try replacing the part that sees the most wear. A single broken piece should come out without dismantling the rest."),
    (r"\b(?:include|accessible|participate|take part|reach)\b",
     "Offer a second way to take part that removes one barrier in the usual route. Give both routes the same information and chance to contribute.",
     "Try the alternative with someone who cannot use the usual route, then check what they still miss."),
    (r"\b(?:organized|organised|organize|organise|keep tidy|sort|put away)\b",
     "Give the common items fixed places at the point of use. Group them by what people do with them and make the empty return spots easy to recognize.",
     "Have someone put things away without being told where they go. Places they have to guess are the ones to rearrange."),
    (r"\b(?:legible|read|clearer|less confusing)\b",
     "Put the information people use first at the top or front. Use contrast, short labels and the same order each time.",
     "Ask someone to find one detail from the distance where it will be used. What they can find at a glance matters more than how it looks up close."),
)
_LIMIT = re.compile(r"\b(?:without|unless|except|only|under|at most|exactly|while|before|after|but)\b", re.I)
_NO_NEW_ITEMS = re.compile(r"\bwithout (?:buying|adding|purchasing) (?:any |more |new )?[\w -]+$", re.I)
_FOCUS_CONTEXT = re.compile(r"\s+(?:in|under) (?:a |the )?(?:dim|dark|low[ -]light)\b[^?]*$", re.I)
_UNHANDLED_DESIGN = re.compile(
    r"\b(?:buildings? to code|weight-bearing|fire exits?|electrical wiring|brakes?|load-bearing|"
    r"medical (?:equipment|devices?)|emergency equipment|child car seats?)\b", re.I)


def _design(request):
    target = request.target
    if not target or len(_terms(target)) < 1 or len(target.split()) > 12 or _UNHANDLED_DESIGN.search(request.prompt):
        return None
    outcome = request.focus
    no_purchase = _NO_NEW_ITEMS.search(outcome)
    if no_purchase:
        outcome = outcome[:no_purchase.start()].strip()
    if _LIMIT.search(outcome) or _LIMIT.search(target) or re.search(r"\b(?:and|or)\b", outcome, re.I):
        return None
    for pattern, action, test in _DESIGN_METHODS:
        if not re.search(pattern, outcome, re.I):
            continue
        if no_purchase and 'empty return spots' not in action:
            return None
        if _FOCUS_CONTEXT.search(outcome) and 'distinct mark' in action:
            action = ("Give each type a fixed position and a mark that is readable by touch. "
                      "Someone can find the right type in low light without relying on its color.")
        if no_purchase:
            action = "Use the space and containers already there. " + action
        return dict(route='chat/fallback-proposal', response=f"For {target}, here's one change. {action} {test}",
                    details='Applied a design change that tests the requested outcome against the stated limits.')
    return None


_OPPOSED_FEATURES = (
    (r"\b(?:short|brief|compact)\b", r"\b(?:long|extended|lengthy)\b",
     "I would value keeping the commitment manageable. It is easier to try that option and adjust after learning how it goes. "
     "Choose the longer option if having more time for depth matters more."),
    (r"\b(?:simple|basic|small)\b", r"\b(?:complex|elaborate|large)\b",
     "I would start with the easier option to set up and change. Add complexity after you know what the simple version cannot deliver."),
    (r"\breusab\w*\b", r"\b(?:disposable|single-use)\b",
     "I would value repeated use. This choice avoids replacing the item each time, as long as it can be cleaned and maintained."),
)
_ALTERNATIVE_ASK = re.compile(r"^(?:which (?:would|should|could) (?:you|i|we) (?:choose|pick)|would you rather "
                             r"|what would you (?:pick|choose))\b[^:]*: (?P<choices>.+)$", re.I)
_ARTIFACT_ACTION = re.compile(
    r"^(?:a|an|the|someone|anyone) (?:[\w'-]+ ){0,4}(?:who|that) "
    r"(?P<action>learns?|tries|attempts?|starts?|returns?|keeps?|works?|visits?|builds?|collects?|"
    r"writes?|makes?|plays?|paints?|designs?|repairs?|organizes?|organises?|shares?|takes?) "
    r"(?P<setting>[\w'’ -]{3,115})$", re.I)


def _compose_choice(request):
    if request.premise or not (match := _ALTERNATIVE_ASK.fullmatch(_EXPLAIN_TAIL.sub('', request.prompt.rstrip('?.').casefold()))):
        return None
    options = re.split(r",?\s+or\s+", match['choices'])
    if len(options) != 2 or any(len(option.split()) > 12 or _LIMIT.search(option) for option in options):
        return None
    for positive, opposite, rationale in _OPPOSED_FEATURES:
        preferred = [option for option in options if re.search(positive, option) and not re.search(opposite, option)]
        other = [option for option in options if re.search(opposite, option) and not re.search(positive, option)]
        if len(preferred) == len(other) == 1:
            return dict(route='chat/fallback-choice', response=f"I'd choose {preferred[0]}. {rationale}",
                        details="Compared explicit options and stated the criterion used to choose.")
    return None


def _compose_question(request):
    if request.premise or not (action := _ARTIFACT_ACTION.fullmatch(request.focus)):
        return None
    base = action['action'].lower()
    base = {'tries': 'try', 'makes': 'make', 'takes': 'take', 'writes': 'write',
            'organises': 'organise', 'organizes': 'organize', 'shares': 'share'}.get(base, base.removesuffix('s'))
    setting = action['setting']
    if _LIMIT.search(setting) or _COMPOUND.search(setting):
        return None
    return dict(route='chat/fallback-question', response=f"What first led you to {base} {setting}?",
                details="Wrote one question about the behavior stated in the request.")


def _causal_candidates(request):
    if evidence := causal_cards._evidence(request.focus.rstrip(' ?.')):
        return [evidence]
    wanted = causal_cards._terms(request.focus)
    candidates = []
    for card, fact, effect, seen in causal_cards.relations():
        topic = topic_cards.by_id(card)
        named = topic.rx.search(request.focus) if topic else None
        if not named:
            continue
        alias = causal_cards._terms(named[0])
        shared = wanted & seen
        # The local card supplies an elided part of the subject name. It does not supply
        # an omitted condition or replace whatever outcome the user asked about.
        if (len(shared - alias) < 2 or not alias & seen or wanted - seen - alias or
                causal_cards._order(request.focus, shared) != causal_cards._order(effect, shared) or
                causal_cards._NEG.search(request.focus) or causal_cards._NEG.search(effect) or
                causal_cards._QUALIFIER.search(request.focus) or
                set(topic_cards.NUMBER.findall(request.focus)) - set(topic_cards.NUMBER.findall(effect))):
            continue
        candidates.append((fact, card))
    return list(dict.fromkeys(candidates))[:4]


def _named_examples(request):
    if request.kind != 'example' or os.environ.get('CAEL_TOPIC_CARDS', '1') == '0':
        return []
    # An alias describes the subject. A loose match elsewhere in a fact cannot nominate a card.
    wanted = _terms(request.focus)
    claims = []
    for topic in topic_cards.topics():
        named = topic.rx.search(request.focus)
        if not named:
            continue
        named_terms = _terms(named[0])
        if not named_terms:
            continue
        qualifiers = wanted - named_terms - _terms('matter work functions class teach tell person share science scientific')
        if qualifiers and not qualifiers <= (topic.name_stems | topic.vocab):
            continue
        for index, fact in enumerate(topic.facts):
            if (not _MECHANISM.search(fact) or not evidence_allowed(fact)
                    or re.match(r"^(?:it|they|this|these|that|those)\b", fact, re.I)):
                continue
            grounded = topic.fact_stems[index]
            if qualifiers and not qualifiers <= grounded:
                continue
            concrete = len(grounded - named_terms)
            claims.append((len(named_terms), len(qualifiers & grounded), concrete, topic.id, fact))
    return [dict(route='chat/fallback-example', response=fact,
                 details=f'An explicit example and mechanism from local card {card}.')
            for _, _, _, card, fact in sorted(set(claims), reverse=True)[:4]]


def _evidence_body(response, request):
    body = re.split(r"\n\s*Sources?:", response, maxsplit=1, flags=re.I)[0]
    # Remove a restated question and a heading when the candidate has a separate answer body.
    blocks = body.split('\n\n', 1)
    if len(blocks) == 2 and (blocks[0].rstrip().endswith(':') or request.prompt.rstrip('?') in blocks[0]):
        body = blocks[1]
    return re.sub(re.escape(request.prompt.rstrip('?!')), '', body, flags=re.I).strip()


def _judge(candidate, request, approved):
    route = candidate.get('route', '')
    if confidence.label(candidate) == 'not answered' or not candidate.get('response'):
        return 0, 'contains no substantive answer'
    if approved:
        return 100, 'composed from an explicit task and supporting rule or card'
    if (_BUILT_FOR.get(route) == request.kind or
            (route == 'chat/scenario-question' and request.kind in ('artifact', 'choice'))):
        return 105, 'specialist returned the requested type of answer'
    if (request.kind == 'example' and route in ('chat/core-explain', 'chat/card-cause', 'chat/explain')
            and any(topic.rx.search(request.focus) and topic.rx.search(candidate['response'])
                    for topic in topic_cards.topics()) and _MECHANISM.search(candidate['response'])):
        return 105, 'existing explanation supplies an example and an explicit mechanism on the named topic'
    if route in ('chat/picture-in-chat', 'chat/vynly-faq', 'chat/about-how', 'chat/local-realtime',
                 'chat/solve-logic', 'chat/solve-math'):
        return 0, 'route answers a different task'
    body = _evidence_body(candidate['response'], request)
    if _PERSONAL_EVIDENCE.search(body):
        return 0, 'asserts an ungrounded personal experience'
    words = _terms(body)
    subject = _terms(request.target or request.premise or request.focus)
    overlap = words & subject
    if len(overlap) < min(2, len(subject)) or not subject:
        return 0, 'answer body does not establish the requested subject'
    if len(subject) >= 5 and len(overlap) * 2 < len(subject):
        return 0, 'answer body does not cover enough of the subject or premise'
    action = {
        'explanation': _MECHANISM, 'proposal': _PROPOSAL_BODY, 'example': _MECHANISM,
        'choice': _PICK_BODY, 'consequence': _HYPOTHETICAL,
    }.get(request.kind)
    if request.kind == 'artifact':
        mark = body.endswith('?') and body.count('?') == 1 and '\n' not in body
    else:
        mark = bool(action and action.search(body))
    if not mark or (request.kind in ('consequence', 'choice') and not _MECHANISM.search(body)):
        return 0, 'does not perform the requested kind of answer'
    if request.kind in ('proposal', 'choice', 'example') and _LIMIT.search(request.prompt):
        return 0, 'no checked support for the stated constraint'
    score = 50 + min(len(overlap), 15) + (5 if candidate.get('sources') else 0)
    return score, 'answer body includes the subject and the requested operation'


def select(messages, drafts):
    """Return the best supported answer, or defer to legacy routing outside the shared fallback."""
    if not drafts or os.environ.get('CAEL_SHARED_FALLBACK', '0') == '0':
        return None
    final = drafts[-1]
    if not _MISROUTES.fullmatch(final.get('route', '')):
        return None
    request = _request(messages[-1]['content'])
    if not request:
        return None
    if len([m for m in messages if m['role'] == 'user']) > 1 and not _terms(request.focus):
        return None
    proposals = _named_examples(request)
    builders = {'proposal': _design, 'choice': _compose_choice, 'artifact': _compose_question}
    if (builder := builders.get(request.kind)) and (composed := builder(request)):
        proposals.insert(0, composed)
    if request.kind == 'explanation' and os.environ.get('CAEL_TOPIC_CARDS', '1') != '0':
        proposals[:0] = [dict(route='chat/fallback-explanation', response=fact,
                             details=f'The effect and its cause match local card {card}.')
                         for fact, card in _causal_candidates(request)]
    ranked = []
    diagnostics = []
    seen = set()
    for candidate, approved in [(p, True) for p in proposals] + [(p, False) for p in reversed(drafts)]:
        signature = (candidate.get('route'), candidate.get('response'))
        if signature in seen:
            continue
        seen.add(signature)
        score, reason = _judge(candidate, request, approved)
        diagnostics.append(dict(route=signature[0], accepted=bool(score), reason=reason))
        if score:
            ranked.append((score, candidate))
    trace = dict(intent=request.kind, candidates=diagnostics)
    if ranked:
        score, best = max(ranked, key=lambda item: item[0])
        return dict(best, fallback_trace=dict(trace, selected=best['route']))
    if confidence.label(final) == 'not answered':
        return dict(final, fallback_trace=dict(trace, selected=final['route']))
    response = {
        'explanation': "I don't have a reliable explanation for that.",
        'consequence': "I haven't worked out how that change would play out.",
        'example': "I don't have a relevant example I can support for that question.",
        'choice': "I don't have enough relevant information to make that choice.",
        'proposal': "I don't have a concrete suggestion that fits what you asked.",
        'artifact': "I haven't found a question that fits what you're asking for.",
    }[request.kind]
    return dict(route='chat/fallback-unsure', response=response,
                details='No fallback candidate supported both the subject and the requested task.',
                fallback_trace=dict(trace, selected=None))
