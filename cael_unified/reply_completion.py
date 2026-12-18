"""Check proposed visible chat replies against the user's requested deliverable."""
from contextvars import ContextVar
import logging
import re

from . import cards, followups, goal_frame, reading_answer, request_reading as rr

proposals = ContextVar('reply_proposals', default=None)
choice_log = logging.getLogger('cael.choice')


def offer(answer):
    pool = proposals.get()
    if pool is not None and isinstance(answer, dict) and answer.get('response'):
        pool.append(answer)
    return answer


def describe(r):
    return dict(action=r.action, object=r.object, deliverable=r.deliverable, constraints=r.hard_constraints,
                options=r.options, facts=r.sourced_facts,
                choice_sources=r.choice_sources,
                tasks=[dict(action=t.action, object=t.object, outputs=t.outputs,
                            requires=t.requires, depends_on=t.depends_on, span=t.span) for t in r.tasks])


def terms(text):
    return {rr.stem(w) for w in rr.content(text) if w not in rr.META and len(w)>2}


def _priorities(r):
    return [f['text'] for f in r.sourced_facts if f['status']=='current' and
            re.search(r"\b(?:prefer|priority|care about|want to|need to|matters|important|can't afford)\b", f['text'], re.I)
            and not rr._options(f['text'])]


def supported_choice(r, ask=None):
    """Choose only when the documented benefit of one option matches each stated priority."""
    from .chat_social import _AFFORDANCES
    priorities = _priorities(r)
    if not priorities or len(r.options)<2:
        return None
    benefits = {}
    for option in r.options:
        benefits[option] = [benefit for pattern, benefit, _ in _AFFORDANCES if re.search(pattern,option,re.I)]
    matches = {option: benefit for option, available in benefits.items() for benefit in available
               if all(terms(fact) & terms(benefit) for fact in priorities)}
    if len(matches)!=1:
        return None
    chosen, benefit = next(iter(matches.items()))
    verb_phrase = re.match(r'^(?:take|drive|go|walk|read|keep|use|cook|try|listen|watch|stay)\b', chosen,re.I)
    lead = "I'd" if verb_phrase else "I'd go with"
    contrasts = [f"with the other option ({option}), {available[0]}"
                 for option, available in benefits.items() if option != chosen and available]
    from .message_tasks import choice_text
    response = choice_text(chosen, benefit, r.ask if ask is None else ask, lead)
    return dict(route='chat/priority-choice', response=response,
                choice=chosen, choice_comparison=dict(selected=chosen, rationale=benefit, alternatives=contrasts), sources=[])


def _reason(visible):
    parts = re.split(r"\b(?:because|since|so(?: that)?|as you|given|which means|that lets)\b|[.!?]\s+", visible, maxsplit=1, flags=re.I)
    return parts[-1] if len(parts)>1 else ''


def _draft(text):
    quoted = re.search(r'["“]([^"”\n]+)["”]', text)
    if quoted:
        return quoted[1]
    if re.match(r"(?i)^(?:hi|hey|dear|hello|thanks|thank you|sorry|i\b|we\b|could you|would you|please|just a)", text):
        return text
    return ''


def _subject_matches(r, answer, text):
    if not terms(r.object):
        return True
    emotional = answer.get('emotional_terms') or []
    if emotional and set().union(*(terms(word) for word in emotional)) & terms(r.object):
        return True
    ground = answer.get('conversation_grounding') or {}
    if ground.get('act') == 'followup' and ground.get('subject') and re.fullmatch(
            r'(?i)(?:what would that look like in practice|(?:any|what are the) drawbacks|(?:can you )?give me an example)[?!.]*',r.ask.strip()):
        # The grounding solver matches its prior public answer before supplying this example or limit.
        return True
    body = rr.unechoed(r,text)
    spoken = set(rr.WORD.findall(body.lower()))
    stems = {rr.stem(w) for w in spoken}
    if any(rr._near(w,spoken,stems) for w in rr.content(r.object) if w not in rr.META):
        return True
    # A solver may express its subject using a verified program or structured inputs.
    proof = answer.get('reasoning') or answer.get('helper_reasoning') or answer.get('verification')
    return bool(proof and terms(r.object) & terms(str(proof)))


def _steps(text):
    return [re.sub(r'^\s*(?:[-*•]|\d+[.)])\s*','',line).strip() for line in text.splitlines()
            if re.match(r'^\s*(?:[-*•]\s|\d+[.)]\s)',line)]


def _unsupported_question(text):
    return bool(re.search(r"(?i)(?:what exactly happens|what have you tried|what got you curious|which part|what is the situation|what.{0,15}context).{0,85}\?\s*$", text))


def assess(r, answer, card=None):
    """A list of unmet requirements. An empty list makes the reply eligible."""
    text = str(answer.get('response','')).strip()
    if not text:
        return ['empty reply']
    route = str(answer.get('route',''))
    if answer.get('hazards'):
        return []  # generated by the active-hazard route before any ordinary candidate
    if r.deliverable == 'chess result':
        return [] if route.startswith('chat/chess-') else ['missing chess engine result']
    if r.deliverable == 'orbit fit':
        return [] if route == 'chat/astro-orbit' else ['missing orbit fit']
    if r.deliverable == 'continued deliverables':
        parts = answer.get('completed_tasks') or {}
        state = answer.get('compound_state') or {}
        if state.get('kind') == 'plan':
            from .compound_tasks import timed_steps
            from .plan_tasks import validate
            if not (validate(text, state) if 'fixed_steps' in state else text == timed_steps(state['steps'], state['minutes'])):
                return ['updated plan does not match its time budget']
        if state.get('kind') == 'expense':
            from .compound_tasks import expense_contract
            from .local_contract import checked
            if text != checked(expense_contract(state))['response']:
                return ['updated expense does not match the current ledger']
        if route == 'chat/compound-continuation' and parts and text == '\n\n'.join(parts.values()):
            return []
        return ['missing checked continuation']
    if r.deliverable == 'answer evidence' and route in ('chat/evidence-missing', 'chat/followup-evidence'):
        return []
    if r.deliverable in ('image files','emoji files'):
        if route.endswith('/unsupported') and not answer.get('paths'):
            return []  # explicit unsupported response from the asset generator
        return [] if answer.get('paths') and route.startswith(r.deliverable.split()[0] + '/') else ['missing requested files']
    if r.deliverable == 'prompt text':
        return [] if answer.get('prompts') or route.endswith('prompt-clarify') else ['missing prompt text']
    if r.deliverable == 'story text':
        return [] if 'story' in route and text else ['missing story']
    fmt = r.hard_constraints.get('format')
    if fmt in ('number','letter'):
        if not re.fullmatch(r'[-+]?\d+(?:[./]\d+)?' if fmt=='number' else r'[A-Z]',text):
            return ['requested scalar format']
        return []
    if r.deliverable == 'sourced answer' and route.startswith('chat/web-evidence-'):
        # Missing or conflicting evidence is an eligible answer to an explicit check.
        state = answer.get('evidence', {}).get('state')
        if state in ('supported', 'single-source'):
            sources = answer.get('sources') or ()
            return [] if any(source.get('url') in text for source in sources if source.get('url')) else ['missing source link']
        if state in ('disabled', 'unavailable', 'no_results', 'insufficient', 'conflict'):
            return []
        return ['missing evidence state']
    if text.startswith('Please act on this straight away:') and not answer.get('hazards'):
        return ['hazard is not active']
    if r.deliverable=='sendable text' and re.search(r"\b(?:you asked|I can't do this|tell me more)\b",text,re.I):
        return ['commentary instead of sendable text']
    if r.deliverable == 'sendable text':
        draft = _draft(text)
        if not draft or re.search(r'(?i)^(?:you (?:could|should)|got it|i.ve updated|i.m following|i don.t know)',draft):
            return ['missing sendable text']
        addressed = answer.get('conversation_grounding') or {}
        if r.object and terms(r.object) and not (terms(draft) & terms(r.object)) and not (
                isinstance(addressed,dict) and addressed.get('act')=='social-words' and draft):
            return ['draft subject missing']
        for fact in r.sourced_facts:
            if fact['status']=='current' and fact['correction']:
                if any(d.lower() not in draft.lower() for d in rr.DAY.findall(fact['text'])):
                    return ['draft omits corrected day']
    limits = r.hard_constraints
    if limits.get('no_questions') and '?' in text:
        return ['asked a question despite explicit limit']
    if limits.get('sentences') and len(re.findall(r'[.!?]+(?:["”])?(?:\s+|$)', text))>limits['sentences']:
        return ['sentence limit exceeded']
    if limits.get('items') and not answer.get('record_checked') and len(_steps(text))!=limits['items']:
        return ['wrong number of items']
    if route in ('chat/context-memory', 'chat/personal-unknown') and r.action == 'recall':
        # These readers bind the attribute to its owner and to the supplied turns.
        return []
    if limits.get('excluded') and r.action in ('plan','troubleshoot','draft'):
        frame = goal_frame.Frame()
        frame.exclusions = limits['excluded']
        if any(goal_frame._violates(frame,line) for line in text.splitlines()):
            return ['uses an excluded item']
    if r.action=='decide' and r.options and not answer.get('record_checked'):
        if not rr.shape(r,text) or re.search(r'\bthe deciding thing is what you said\b',text,re.I):
            return ['no selected option']
        comparison = answer.get('choice_comparison')
        reason = comparison['rationale'] if route == 'chat/priority-choice' and comparison else _reason(text)
        if not reason.strip(' .!?\n'):
            return ['selection has no reason']
        supported = supported_choice(r)
        if supported and not (terms(supported['choice']) & terms(text.split(reason,1)[0])):
            return ['selection conflicts with the stated priority']
        for priority in _priorities(r):
            if not terms(priority) & terms(reason):
                return ['reason does not use the stated priority']
    elif r.action=='decide' and r.act=='decide' and not rr.shape(r,text):
        return ['missing recommendation']
    if 'minutes' in r.hard_constraints:
        items = _steps(text)
        times = [rr.DURATION.findall(line) for line in items]
        if len(items)<2 or any(len(t)!=1 for t in times):
            return ['missing timed steps']
        if sum(int(t[0]) for t in times)!=r.hard_constraints['minutes']:
            return ['step durations do not add up']
    if r.deliverable=='listening response':
        from .stated_limits import ADVICE
        if '?' in text or ADVICE.search(text):
            return ['unsolicited advice or question']
    if _unsupported_question(text) and (card or route.endswith('unsure') or 'fallback' in route):
        return ['generic question does not identify a missing fact']
    if card:
        if r.action in ('troubleshoot','explain') and not answer.get('solver_result'):
            evidence = _card_lines(r,card)
            if evidence:
                if r.deliverable == 'explanation' and not _causal.search(rr.unechoed(r,text)):
                    return ['procedure does not explain the cause']
                present = terms(rr.unechoed(r,text))
                if not any(len(present & terms(line)) >= min(3,len(terms(line))) for line in evidence):
                    return ['missing action or explanation for '+card.id]
    if r.action in ('explain','troubleshoot','plan','recall') and r.ask and not card:
        # Check the target on open prose. Short scalar facts and exact solver returns
        # often answer using a value alone; their own output contract supplies the shape.
        typed_value = bool(re.search(r'(?:\*\*[-+$£€\d][^*\n]{0,32}\*\*|\b\d{1,2}:\d{2}\b)',text))
        proved = answer.get('exact') or answer.get('solver_result') or answer.get('semantic_quantities')
        prose = len(text.split())>=12 and not proved and not typed_value and not followups.SURE_Q.fullmatch(r.ask)
        if prose and not _subject_matches(r,answer,text) and not rr._options(r.ask) and not followups.WORKING_Q.fullmatch(r.ask):
            return ['different subject']
        if r.action=='troubleshoot' and r.deliverable=='procedure' and len(text.split())<4 and not answer.get('exact'):
            return ['missing action to take']
        if r.deliverable=='ordered steps' and not _steps(text) and not re.search(r'\b(?:first|next|then)\b',text,re.I):
            return ['missing sequence']
    if route.endswith('-urgent') and not answer.get('hazards'):
        return ['no active hazard established']
    return []


_causal = re.compile(r'\b(?:because|comes? from|are from|are \w+ from|caused by|usually means|is due to|causes?|means that|forms? when)\b',re.I)


def _card_lines(r,card):
    if r.deliverable=='explanation':
        return [p for p in card.points if _causal.search(p)]
    return card.points[:3]


def target_card(r, messages):
    if r.deliverable not in ('explanation','procedure') or r.options or followups.WORKING_Q.fullmatch(messages[-1]['content']):
        return None
    last = messages[-1]['content']
    # Use explicit agreeing signals from the current turn. Remote conversational
    # history or a weak area match cannot set requirements on a new request.
    turns = [last]
    def eligible(c):
        return c and not (c.generic or c.broad or c.fallback or c.urgent) and sum(rx is not None for rx in c.needs)>=2 and all(
            rx is None or rx.search(last) for rx in c.needs) and not any(rx.search(last) for rx in c.avoid)
    direct = [c for c in cards.deck() if eligible(c)]
    if not direct:
        return None
    c = cards.find(turns)
    if not eligible(c) and r.deliverable=='explanation':
        # Some procedure cards also contain an explanatory fact.
        matches = [x for x in direct if _card_lines(r,x) and cards.scope.live(last)==last
                   and not any(f['status'] in ('negated','attributed','hypothetical') for f in r.sourced_facts if f['turn']==len(messages)-1)]
        c = matches[0] if len(matches)==1 else None
    return c if eligible(c) else None


def dated_draft(r):
    if r.deliverable!='sendable text':
        return None
    update = next((f for f in reversed(r.sourced_facts) if f['correction'] and f['status']=='current' and rr.DAY.search(f['text'])),None)
    if not update:
        return None
    for fact in reversed(r.sourced_facts):
        if fact['status']!='corrected':
            continue
        m = re.search(r"(?:text|tell|email|message|notify)\s+([\w'-]+)\s+(?:that\s+)?(.+)", fact['text'], re.I)
        if m and rr.DAY.search(m[2]):
            revised = rr.DAY.sub(rr.DAY.search(update['text'])[0],m[2]).rstrip(' .!?')
            return dict(route='chat/revised-draft', response=f"Hi {m[1]}, {revised[0].lower()+revised[1:]}.", sources=[])
    return None


def timed_plan(r, candidates):
    """Budget flexible steps taken from a relevant proposal. Keep fixed-duration instructions intact."""
    total = r.hard_constraints.get('minutes')
    if not total or total < 2:
        return None
    if re.search(r"(?i)\b(?:minutes?|mins?|hours?|hrs?)\s+(?:a|an|per|each|every)\s+(?:session|day|night|week|workout|lesson|class|evening|morning)\b|"
                 r"\b(?:\d+|one|two|three|four|five|six|seven)[-\s](?:day|week|session)\b", r.ask):
        return None                                   # "30 minutes a session" over a 4-day week: the length of each, not one budget
    card = cards.find([r.ask])
    if card and 'plan' in card.goal and not (card.generic or card.broad or card.urgent):
        points = [p for p in card.points if re.match(r'^[A-Z][a-z]+ (?:yourself|the|a|an|your|topics|out|up|down|by|to|on|with)\b',p)]
        candidates = [dict(route='chat/plan-card', response='\n'.join('- '+p for p in points),
                           card=card.id), *candidates]
    for candidate in candidates:
        text = candidate.get('response','')
        if not candidate.get('card') and not _subject_matches(r,candidate,text) and candidate.get('route','').split('+')[0] not in ('chat/general-answer-statement','chat/goal-general'):
            continue
        if text.startswith(('Write what finished looks like','A sensible way to')) and 'measure progress' in text:
            continue
        flexible = [line for line in _steps(text) if len(line.split()) >= 3 and
                    not re.search(r'\b(?:seconds?|minutes?|mins?|hours?|days?|weeks?|overnight|until|at least)\b|\?',line,re.I)]
        if len(flexible)<2:
            continue
        flexible = flexible[:min(5,total)]
        from .compound_tasks import timed_steps
        return dict(route='chat/time-budgeted-plan', response=timed_steps(flexible,total),sources=candidate.get('sources',[]),
                    compound_state=dict(kind='plan', steps=flexible, minutes=total))
    return None


def choose(r, messages, candidates):
    from . import message_tasks
    from dataclasses import replace

    if r.tasks and r.tasks[0].outputs == ('listening response',):
        r = replace(r, action='listen', deliverable='listening response')
    if candidates and candidates[0].get('contract_checked') and r.local_contract:
        from . import local_contract
        answer = local_contract.checked(r.local_contract, candidates[0])
        if answer:
            return answer, [dict(route=answer['route'], response=answer['response'], eligible=True,
                                 selected=True, reasons=['grounded local contract'])]
    if candidates and candidates[0].get('electrical_status'):
        answer = candidates[0]
        return answer, [dict(route=answer['route'], response=answer['response'], eligible=True,
                             selected=True, reasons=['electrical incident status checked'])]
    card = target_card(r,messages)
    draft_state = r.draft_record if any(task.action == 'draft' for task in r.tasks) else None
    seen, log = set(), []
    def check(candidate):
        if not candidate:
            return None
        key = candidate.get('route'),candidate.get('response')
        if key in seen:
            return None
        seen.add(key)
        if candidate.get('route') == 'chat/structured-message-tasks':
            misses = message_tasks.verify(r, messages, candidate, draft_state)
            if not misses and draft_state and draft_state.recipient and draft_state.body:
                candidate['draft_checked'] = True
        else:
            misses = assess(r,candidate,card)
            # An explanation must preserve the accepted result. It is not a new bid for the choice.
            if (not misses and r.deliverable == 'answer evidence' and key[0] == 'chat/followup-evidence'
                    and (candidate.get('answer_record') or {}).get('kind') == 'choice'):
                if candidate['answer_record']['result'] not in key[1]:
                    misses = ['explanation dropped the accepted choice']
            elif not misses and not candidate.get('hazards') and r.hard_constraints.get('choice') and not candidate.get('record_checked'):
                misses = ['choice has not been checked against the stated hard limits']
            if not misses and not candidate.get('hazards') and draft_state and r.deliverable != 'continued deliverables':
                if draft_state.blocker or (draft_state.recipient and not message_tasks.schedule_matches(draft_state, key[1])):
                    misses = ['draft does not match the confirmed schedule']
        log.append(dict(route=key[0], response=key[1], eligible=not misses, reasons=misses))
        return None if misses else candidate
    selected = None
    if not candidates or not (candidates[0].get('hazards') or
                              candidates[0].get('route') == 'chat/compound-continuation' or
                              candidates[0].get('route', '').startswith(('chat/record-', 'chat/web-evidence-'))):
        selected = check(message_tasks.build(r, messages, draft_state))
        if not selected and r.action == 'decide':
            selected = check(supported_choice(r, messages[-1]['content']))
    for candidate in candidates:
        eligible = check(candidate)
        if not selected and eligible:
            selected = eligible
    if not selected and 'minutes' in r.hard_constraints:
        selected = check(timed_plan(r,[c for c in candidates if c]))
    if not selected and card:
        points = _card_lines(r,card)
        if points:
            selected = check(dict(route='chat/checked-card',response=' '.join(points),card=card.id,sources=[]))
    if not selected:
        selected = check(dated_draft(r)) or check(reading_answer.compose(messages))
    if not selected:
        question = None
        if r.deliverable=='sendable text' and not any(f['status']=='corrected' for f in r.sourced_facts) and not terms(r.object)-{'text','messag','draft','write'}:
            question = 'What would you like the message to say?'
        selected = dict(route='chat/completion-missing' if question else 'chat/completion-unavailable',
                        response=question or ("I couldn't produce reliable " if r.deliverable.endswith('s') else "I couldn't produce a reliable ")
                        + r.deliverable + " for this request.", sources=[])
        log.append(dict(route=selected['route'], response=selected['response'], eligible=False, reasons=['missing information' if question else 'no candidate met the request']))
    for entry in log:
        entry['selected'] = entry['route']==selected['route'] and entry['response']==selected['response']
        if entry['eligible'] and not entry['reasons']:
            entry['reasons'] = ['meets request' if entry['selected'] else 'another eligible answer ranked first']
    if 'choice_comparison' in selected:
        selected = dict(selected)
        comparison = selected.pop('choice_comparison')
        choice_log.info('Choice recheck: %r', comparison)
    return selected,log

