"""Compose bounded causal explanations, projections and choices from explicit premises."""
from collections import deque
from dataclasses import dataclass, replace
from functools import lru_cache
import os
import re

from . import topic_cards, topic_pack
from .quantity_graph import segments
from .topic_pack_rules import evidence_allowed, restricted
from .conversation_cards import CRISIS, EXACT_FORMAT, LIMITED
from .topic_pack import HIGH_STAKES

_VERBS = {
    'increases': 1, 'increase': 1, 'raises': 1, 'raise': 1, 'boosts': 1, 'boost': 1,
    'improves': 1, 'improve': 1, 'reduces': -1, 'reduce': -1, 'decreases': -1,
    'decrease': -1, 'lowers': -1, 'lower': -1, 'cuts': -1, 'cut': -1,
    'shortens': -1, 'shorten': -1, 'lengthens': 1, 'lengthen': 1,
}
_UP = r"more|higher|greater|increased|extra|additional|longer"
_DOWN = r"less|lower|fewer|decreased|shorter|reduced"
_VAR = re.compile(r"[\w'’ -]{2,105}")
_QUALIFIERS = re.compile(
    r"\b(?:and|or|although|even|except|unless|if|when|while|whereas|whilst|because|only|"
    r"without|for some|for a few|never|not|hardly|rarely|sometimes|might|could|probably|"
    r"does|did|do|will|would|can|may|at least|at most|before|after|per|what|which|who|"
    r"how|whether|versus|stays|remains|equals|held)\b", re.I)
_EVIDENCE = re.compile(r"^(?:facts|premises|given facts|given|assumptions)\s*:\s*", re.I)
_SIGNED_EDGE = re.compile(r"(.+?) (" + '|'.join(_VERBS) + r") (.+)", re.I)
_SITUATION = re.compile(r"\b(?:i|you|he|she|they|it|we|them|this|that|these|those)\b", re.I)
_CHANGE = r"increas(?:e|es|ed)|decreas(?:e|es|ed)|ris(?:e|es|en)|rose|fall(?:s|en)?|fell|drops?|dropped|go(?:es)? (?:up|down)"
_CHANGE_UP = re.compile(r"increas|ris|rose|go(?:es)? up", re.I)
_IF_FIRST = re.compile(
    r"^if (?P<start>.+?) (?P<change>" + _CHANGE + r"), "
    r"(?:(?:how (?:would|could|does|will)) (?P<targets>.+?) (?:change|respond)|"
    r"what (?:happens|would happen|will happen) to (?P<effects>.+))$", re.I)
_IF_LAST = re.compile(
    r"^what (?:happens|would happen|will happen|changes) to (?P<targets>.+?) if "
    r"(?P<start>.+?) (?P<change>" + _CHANGE + r")$", re.I)
_ACTION_QUERY = re.compile(
    r"^what (?:effect|impact) (?:would|could) (?P<change>increasing|raising|reducing|lowering|decreasing|adding|using|introducing) "
    r"(?P<start>.+?) have on (?P<target>.+)$", re.I)
_EXPLAIN = re.compile(
    r"^why (?:would|does|could) (?P<start>(?:" + _UP + "|" + _DOWN + r") .+?) "
    r"(?:(?:make|makes) (?P<desc>.+?) (?P<suffix>higher|lower|longer|shorter)|"
    r"(?P<verb>" + '|'.join(_VERBS) + r") (?P<target>.+))$", re.I)
_CHOICE = re.compile(
    r"^which (?:is|would be) better for (?P<goal>raising|increasing|improving|reducing|lowering|decreasing) "
    r"(?P<target>.+?)(?: without (?P<avoid>increasing|raising|decreasing|reducing|lowering) (?P<limit>.+?))?"
    r"\s*:\s*(?P<options>.+)$", re.I)
_FREEZE_SIZE = 22
_DIRECTION = {-1: 'decrease', 0: 'stay unchanged', 1: 'increase'}
_NEGATIVE_VERB = {'reducing', 'lowering', 'decreasing'}
_SCOPED = re.compile(
    r"(?P<body>.+?)(?:,? with (?P<with>.+?) held constant|"
    r",? (?:when|if) (?P<when>.+?) (?:stays?|remains?) (?:the same|constant))", re.I)
_AFFECT = re.compile(r"how (?:would|does|do|could|will|might) (.+?) (?:affect|influence|change) (.+)", re.I)
_MODAL = re.compile(
    r"(?:(?P<why>why) )?(?:would|could|will|does|do|can) (?P<start>.+?) "
    r"(?P<verb>" + '|'.join(_VERBS) + r") (?P<target>.+)", re.I)
_IF_CHECK = re.compile(rf"if (.+?) ({_CHANGE}), (?:would|will|does|do) (.+?) ({_CHANGE})", re.I)
_MAKES_CHANGE = re.compile(rf"(.+?) makes? (.+?) ({_CHANGE})", re.I)
_RELATION_DEFINITION = re.compile(
    r"(?:In [\w -]+, )?(.+?) (?:is|are) (?:a|an|any) (?:effect|process|method|technique) that "
    r"(?:(tends? to) )?(" + '|'.join(_VERBS) + r") (.+)", re.I)
_CHANGE_NOUN = re.compile(r"(increasing|raising|boosting|reducing|lowering|decreasing|cutting) (.+)", re.I)
_ACTION = re.compile(r"(adding|removing|introducing|replacing|installing|using|applying|watering|switching to) (.+)", re.I)
_NEGATED = re.compile(r"\b(?:no|neither|never|cannot|instead|despite|however|but|during)\b|n['’]t\b", re.I)


@dataclass(frozen=True)
class Edge:
    cause: str
    effect: str
    polarity: int
    text: str
    source: str
    fixed: str = ''
    tendency: bool = False


@dataclass(frozen=True)
class Query:
    kind: str
    starts: tuple[str, ...]
    targets: tuple[str, ...]
    direction: int = 1
    expected: int | None = None
    forbidden: int | None = None
    fixed: str = ''


def _variable(raw):
    text = re.sub(r'^(?:an?|the) ', '', ' '.join(raw.casefold().replace('’', "'").split()))
    if (not _VAR.fullmatch(text) or len(text.split()) > 11 or not any(ch.isalpha() for ch in text)
            or _QUALIFIERS.search(text) or _SITUATION.search(text)):
        return None
    return text


def _level(raw):
    parts = re.match(rf"^(?P<sign>{_UP}|{_DOWN}) (?P<name>.+)$", raw, re.I)
    if not parts:
        return _variable(raw), 1
    return _variable(parts['name']), -1 if re.fullmatch(_DOWN, parts['sign'], re.I) else 1


def _scoped(text):
    match = _SCOPED.fullmatch(text)
    if not match:
        return text, ''
    return match['body'], _variable(match['with'] or match['when'])


def _effect_targets(raw):
    targets = tuple(_variable(part) for part in re.split(r' +and +', raw, flags=re.I))
    if 1 <= len(targets) <= 2 and all(targets) and len(set(targets)) == len(targets):
        return targets
    return ()


def _factor(raw):
    if change := _CHANGE_NOUN.fullmatch(raw):
        sign = -1 if change[1].casefold() in (_NEGATIVE_VERB | {'cutting'}) else 1
        return _variable(change[2]), sign, 'effect'
    if action := _ACTION.fullmatch(raw):
        verb, name = action[1].casefold(), action[2]
        term, sign = _level(name)
        if verb in ('adding', 'using') and term != _variable(name):
            # Explicitly quantifying an existing factor does not create a new node.
            if verb == 'adding' and sign < 0:
                return None, 0, 'effect'
            return term, sign, 'effect'
        return (_variable(name) if verb == 'using' else _variable(raw)), 1, 'intervention'
    term, sign = _level(raw)
    return term, sign, 'effect'


def _edge(statement, source, *, reference=False):
    statement = re.sub(r"^(?:[-*]\s+)", '', statement).strip()
    body, fixed = _scoped(statement)
    if fixed is None or _NEGATED.search(body):
        return None
    if reference and (definition := _RELATION_DEFINITION.fullmatch(body)):
        left, tendency, verb, right = definition.groups()
        cause, effect = _variable(left), _variable(right)
        if cause and effect and fixed not in (cause, effect):
            return Edge(cause, effect, _VERBS[verb.casefold()], statement, source, fixed, bool(tendency))
        return None
    if linked := _MAKES_CHANGE.fullmatch(body):
        cause, direction, _ = _factor(linked[1])
        effect = _variable(linked[2])
        if cause and effect and fixed not in (cause, effect):
            polarity = 1 if _CHANGE_UP.match(linked[3]) else -1
            return Edge(cause, effect, direction * polarity, statement, source, fixed)
        return None
    match = _SIGNED_EDGE.fullmatch(body)
    if not match:
        return None
    left, verb, right = match.groups()
    cause, direction, _ = _factor(left)
    effect = _variable(right)
    # A comparison embedded in the effect would create a different proposition.
    if not cause or not effect or re.match(rf'^(?:{_UP}|{_DOWN})\b', effect):
        return None
    if fixed and fixed in (cause, effect):
        return None
    return Edge(cause, effect, direction * _VERBS[verb.lower()], statement, source, fixed)


def _query(text):
    core, fixed = _scoped(text.strip().rstrip(' ?'))
    if fixed is None or _NEGATED.search(core):
        return None
    request = _read_core(core)
    return replace(request, fixed=fixed) if request else None


def _read_core(text):
    choice = _CHOICE.fullmatch(text)
    if choice:
        options = tuple(_variable(x) for x in re.split(r",? +or +", choice['options'], flags=re.I))
        target = _variable(choice['target'])
        limit = _variable(choice['limit']) if choice['limit'] else None
        if (len(options) != 2 or not all(options) or len(set(options)) != 2 or not target
                or (choice['limit'] and not limit)):
            return None
        sense = -1 if choice['goal'].lower() in _NEGATIVE_VERB else 1
        avoid = (-1 if choice['avoid'].lower() in _NEGATIVE_VERB else 1) if limit else None
        return Query('choice', options, (target, limit) if limit else (target,), expected=sense, forbidden=avoid)
    if action := _ACTION_QUERY.fullmatch(text):
        start, target = _variable(action['start']), _variable(action['target'])
        if start and target:
            change = action['change'].lower()
            sign = -1 if change in _NEGATIVE_VERB else 1
            kind = 'intervention' if change in ('adding', 'using', 'introducing') else 'effect'
            return Query(kind, (start,), (target,), sign)
    explains = _EXPLAIN.fullmatch(text)
    if explains:
        what, direction = _level(explains['start'])
        effect = _variable(explains['target'] or explains['desc'])
        if not what or not effect:
            return None
        expected = (_VERBS[explains['verb'].lower()] if explains['verb']
                    else (-1 if explains['suffix'].lower() in ('lower', 'shorter') else 1))
        return Query('explain', (what,), (effect,), direction, expected)
    changes = _IF_FIRST.fullmatch(text) or _IF_LAST.fullmatch(text)
    if changes:
        origin = _variable(changes['start'])
        group = changes['targets'] or changes.groupdict().get('effects')
        targets = _effect_targets(group)
        if origin and targets:
            return Query('effect', (origin,), targets, 1 if _CHANGE_UP.match(changes['change']) else -1)
    if checked := _IF_CHECK.fullmatch(text):
        origin, target = _variable(checked[1]), _variable(checked[3])
        if origin and target:
            return Query('effect', (origin,), (target,), 1 if _CHANGE_UP.match(checked[2]) else -1,
                         1 if _CHANGE_UP.match(checked[4]) else -1)
    if impact := _AFFECT.fullmatch(text):
        origin, sign, kind = _factor(impact[1])
        targets = _effect_targets(impact[2])
        if origin and targets:
            return Query(kind, (origin,), targets, sign)
    if checked := _MODAL.fullmatch(text):
        origin, sign, kind = _factor(checked['start'])
        target = _variable(checked['target'])
        if origin and target:
            return Query('explain' if checked['why'] else kind, (origin,), (target,), sign,
                         _VERBS[checked['verb'].casefold()])
    return None


@dataclass(frozen=True)
class Path:
    polarity: int
    edges: tuple[Edge, ...]

    @property
    def tendency(self):
        return any(edge.tendency for edge in self.edges)


def _paths(edges, start, target, direction):
    """Keep one shortest chain per sign. Mark incomplete search instead of assuming certainty."""
    if start == target:
        return {}, False
    outbound, inbound = {}, {}
    for edge in edges:
        outbound.setdefault(edge.cause, []).append(edge)
        inbound.setdefault(edge.effect, set()).add(edge.cause)
    relevant = {target}
    frontier = [target]
    while frontier:
        previous = inbound.get(frontier.pop(), set()) - relevant
        relevant.update(previous)
        frontier.extend(previous)
    if start not in relevant:
        return {}, False
    found = {}
    queue = deque([(start, direction, (), frozenset((start,)))])
    steps = 0
    feedback = False
    while queue:
        point, sign, path, visited = queue.popleft()
        for edge in outbound.get(point, ()):
            if edge.effect not in relevant:
                continue
            steps += 1
            if steps > 450:
                return found, True
            if edge.effect in visited:
                feedback = True
                continue
            chain = path + (edge,)
            signed = sign * edge.polarity
            if edge.effect == target:
                candidate = Path(signed, chain)
                previous = found.get(signed)
                if previous is None or (previous.tendency and not candidate.tendency):
                    found[signed] = candidate
            else:
                queue.append((edge.effect, signed, chain, visited | {edge.effect}))
    return found, bool(feedback and found)


def _capitalize(text):
    return text[:1].upper() + text[1:]


def _describe(start, start_sign, path, action=False):
    sign = start_sign
    action_lead = f'If you chose {start},' if _ACTION.fullmatch(start) else f'With {start},'
    steps = [action_lead if action else f'If {start} were to {_DIRECTION[sign]},']
    tendency = False
    for edge in path.edges:
        sign *= edge.polarity
        tendency |= edge.tendency
        marker = 'would tend to' if tendency else 'would'
        steps.append(f'{edge.effect} {marker} {_DIRECTION[sign]}')
    lead = ' '.join(steps[:2]) + '.'
    if len(steps) > 2:
        lead += ' As a result, ' + ', and then '.join(steps[2:]) + '.'
    return lead


def _explain_change(start, target, sign, outcome, action=False, supplied=True):
    paths, incomplete, missing_scope = outcome
    if missing_scope:
        conditions = ', '.join(missing_scope)
        return f'The links to {target} depend on what stays constant. Can you clarify {conditions}?'
    if incomplete:
        return f'The links for {target} include feedback or require more search. I can’t establish a single net effect.'
    if not paths:
        if supplied:
            return f'The stated links don’t connect {start} to {target}.'
        return f'I couldn’t find a supported link from {start} to {target}.'
    if len(paths) == 1:
        return _describe(start, sign, next(iter(paths.values())), action)
    return ('The two paths point in opposite directions. ' +
            ' '.join(_describe(start, sign, path, action) for path in paths.values()) +
            f' Which effect on {target} wins depends on their relative strength.')


def _decide(query, outcomes, supplied):
    findings = []
    winners = []
    pending = []
    target = query.targets[0]
    for option, results in zip(query.starts, outcomes, strict=True):
        details = ' '.join(_explain_change(option, goal, 1, result, action=True, supplied=supplied) for goal, result in zip(
            query.targets, results, strict=True))
        paths, incomplete, missing_goal_scope = results[0]
        incomplete |= bool(missing_goal_scope)
        goal_met = not incomplete and set(paths) == {query.expected} and not paths[query.expected].tendency
        goal_missed = not incomplete and set(paths) == {-query.expected} and not paths[-query.expected].tendency
        if len(results) == 2:
            side, incomplete_side, missing_side_scope = results[1]
            incomplete_side |= bool(missing_side_scope)
            safe = not incomplete_side and set(side) == {-query.forbidden} and not side[-query.forbidden].tendency
            disqualified = not incomplete_side and set(side) == {query.forbidden} and not side[query.forbidden].tendency
        else:
            safe, disqualified = True, False
        if goal_met and safe:
            winners.append(option)
        elif not goal_missed and not disqualified:
            pending.append(option)
        findings.append(details)
    if len(winners) > 1:
        lead = f'Both options move {target} in the requested direction. The facts give no magnitudes to rank them.'
    elif winners and not pending:
        lead = f'I’d go with {winners[0]}. It meets the stated requirements.'
    elif winners:
        lead = f'{_capitalize(winners[0])} is supported. The remaining option has an unresolved effect.'
    elif pending:
        lead = 'The stated links are insufficient to choose an option.'
    else:
        lead = 'Neither option meets the stated requirements.'
    return lead + ' ' + ' '.join(findings)


@lru_cache(maxsize=1)
def _card_edges():
    groups = {}
    for topic in topic_cards.topics():
        edges = _sentence_edges(topic.facts, topic.id)
        for label in {item.cause for item in edges}:
            groups.setdefault(label, []).append(edges)
    return groups


def _sentence_edges(sentences, source, *, reference=False):
    return tuple(edge for fact in sentences if evidence_allowed(fact)
                 if (edge := _edge(fact.rstrip('.'), source, reference=reference)))


def _proof_matches(path, start, target, direction, fixed):
    for edge in path.edges:
        if (edge.cause != start or (edge.fixed and edge.fixed != fixed)
                or (fixed and fixed in (edge.cause, edge.effect))):
            return False
        start = edge.effect
        direction *= edge.polarity
    return bool(path.edges) and start == target and direction == path.polarity


def _group_paths(groups, start, target, query):
    paths = {}
    missing_scope = set()
    limited = False
    for group in groups:
        if len(group) > _FREEZE_SIZE:
            limited = True
            continue
        possible = [edge for edge in group if not query.fixed or query.fixed not in (edge.cause, edge.effect)]
        eligible = [edge for edge in possible if not edge.fixed or edge.fixed == query.fixed]
        found, partial = _paths(eligible, start, target, query.direction)
        limited |= partial
        for direction, path in found.items():
            if direction != path.polarity or not _proof_matches(path, start, target, query.direction, query.fixed):
                limited = True
            elif direction not in paths or (path.tendency, len(path.edges)) < (
                    paths[direction].tendency, len(paths[direction].edges)):
                paths[direction] = path
        other_conditions = {edge.fixed for edge in possible if edge.fixed and edge.fixed != query.fixed}
        for condition in other_conditions:
            # Check relevance of each missing condition without assuming multiple unknowns simultaneously.
            scoped = [edge for edge in possible if not edge.fixed or edge.fixed in (query.fixed, condition)]
            alternate, partial = _paths(scoped, start, target, query.direction)
            if partial or any(sign not in found for sign in alternate):
                missing_scope.add(condition)
    return paths, limited, sorted(missing_scope)


def _answers(groups, query):
    return [[_group_paths(groups, start, target, query) for target in query.targets] for start in query.starts]


def _local_groups(query):
    authored = _card_edges()
    groups = list(dict.fromkeys(group for start in query.starts for group in authored.get(start, ())))
    outcomes = _answers(groups, query)
    sources = {}
    if any(not paths and not limited and not needed for row in outcomes for paths, limited, needed in row):
        # Consider only exact/alias topics and require a whole path within one source.
        labels = dict.fromkeys(re.sub(r'^(?:adding|removing|installing|introducing|applying) ', '', label)
                               for label in (*query.starts, *query.targets))
        for label in labels:
            for passage, source in topic_pack.causal_passages(label):
                key = source['url']
                edges = _sentence_edges(_split(passage), key, reference=True)
                if not any(edge.cause in query.starts for edge in edges):
                    continue
                groups.append(edges)
                sources[key] = source
        outcomes = _answers(groups, query)
    return outcomes, sources


def _split(text):
    text = _EVIDENCE.sub('', text.strip())
    return [clause for line in text.splitlines() for clause, _ in segments(line)]


def reply(messages):
    text = messages[-1]['content'].strip()
    if (len(text) > 1700 or any(rule.search(text) for rule in (CRISIS, HIGH_STAKES, LIMITED, EXACT_FORMAT))
            or restricted(text) or text.count('?') > 1):
        return None
    parts = _split(text)
    if not parts or not (query := _query(parts[-1])):
        return None
    statements = parts[:-1]
    if not statements:
        prior = next((message['content'] for message in reversed(messages[:-1]) if message['role'] == 'user'), '')
        if _EVIDENCE.match(prior) and not restricted(prior) and not HIGH_STAKES.search(prior):
            statements = _split(prior)
    if len(statements) > _FREEZE_SIZE:
        return None
    sources = {}
    if statements:
        edges = [_edge(statement, 'supplied by user') for statement in statements]
        if not all(edges):
            return dict(route='chat/fact-composer-clarify',
                        response="I can follow increases and decreases, but at least one premise or exception is unclear. "
                                 "Can you state the relevant effects and the conditions they depend on?")
        outcomes = _answers([tuple(edges)], query)
    elif os.environ.get('CAEL_TOPIC_CARDS', '1') != '0':
        outcomes, sources = _local_groups(query)
    else:
        outcomes = _answers([], query)
    if query.kind == 'choice':
        response = _decide(query, outcomes, supplied=bool(statements))
    else:
        start = query.starts[0]
        findings = []
        for target, outcome in zip(query.targets, outcomes[0], strict=True):
            if query.fixed and target == query.fixed:
                findings.append(f'{_capitalize(target)} is held constant in this scenario.')
            else:
                findings.append(_explain_change(start, target, query.direction, outcome,
                                                action=query.kind == 'intervention', supplied=bool(statements)))
        response = ' '.join(findings)
        signs, incomplete, missing_scope = outcomes[0][0]
        if query.expected and len(query.targets) == 1 and len(signs) == 1 and not (incomplete or missing_scope):
            tendency = next(iter(signs.values())).tendency
            if query.kind == 'explain':
                if query.expected not in signs:
                    response = 'The available links point in the opposite direction. ' + response
            elif tendency:
                lead = 'The source points that way. ' if query.expected in signs else 'The source points the other way. '
                response = lead + response
            else:
                response = ('Yes. ' if query.expected in signs else 'No. ') + response
    if query.fixed:
        response += f' This assumes {query.fixed} stays constant.'
    trace = [
        dict(start=start, target=target, direction=query.direction, limited=limited, held_constant=query.fixed,
             missing_conditions=missing_scope,
             paths=[dict(sign=sign, tendency=path.tendency, facts=[dict(text=e.text, source=e.source,
                                               **({'held_constant': e.fixed} if e.fixed else {})) for e in path.edges])
                    for sign, path in paths.items()])
        for start, results in zip(query.starts, outcomes, strict=True)
        for target, (paths, limited, missing_scope) in zip(query.targets, results, strict=True)
    ]
    used = {fact['source'] for node in trace for path in node['paths'] for fact in path['facts']}
    cited = [source for key, source in sources.items() if key in used]
    if cited:
        response += '\n\nSources: ' + ', '.join(f"[{item['title']}]({item['url']})" for item in cited)
    route = 'chat/fact-composer' if used else 'chat/fact-composer-clarify'
    return dict(route=route, response=response, reasoning_trace=trace, sources=cited,
                details='Matched intervention, outcome, and conditions against signed evidence paths.')
