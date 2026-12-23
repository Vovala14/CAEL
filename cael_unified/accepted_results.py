"""Evidence records for accepted replies, scoped to the caller's visible conversation."""
import hashlib
import json
import re

from . import followups, show_work

NUMBER = re.compile(r'[-+]?\d+(?:[.,]\d+)*(?:/\d+)?')
STEP = re.compile(r'(?:\d\s*[×÷+*/−-]\s*\d|\d\s*=\s*[-+]?\d)')
PROVENANCE = re.compile(r"(?i)^\s*(?:how do you know(?: (?:that|this))?|what(?:'s| is) your source|what (?:is|are) (?:the|your) sources?)[?.!]*\s*$")


_EXPLAIN_ACTIVE = re.compile(
    r"(?i)^\s*(?:explain|show me|walk me through)\s+(?:the|your|that|this)\s+"
    r"(?P<subject>calculation|result|math|choice|decision|recommendation|plan|schedule|answer|reasoning)[?.!]*\s*$")


def requests_record(text):
    return bool(PROVENANCE.fullmatch(text) or _EXPLAIN_ACTIVE.fullmatch(text))


def matches_record(text, active):
    match = _EXPLAIN_ACTIVE.fullmatch(text)
    if not active or not match:
        return False
    subject = match['subject'].casefold()
    if subject in ('answer', 'reasoning', 'result'):
        return True
    if subject in ('plan', 'schedule'):
        return active.get('compound_state', {}).get('kind') == 'plan'
    if subject in ('choice', 'decision', 'recommendation'):
        return active['kind'] == 'choice'
    return active['kind'] == 'calculation' or active.get('compound_state',{}).get('kind') == 'expense'


def _seal(data):
    data['id'] = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]
    return data


def record(messages, answer, previous=None):
    text = answer.get('response', '').split('\n\nHow I got this:', 1)[0]
    result = followups.bold(text)
    if not result:
        first = text.splitlines()[0] if text else ''
        match = re.match(r'^\s*(?:With that correction:\s*)?([-+]?\d+(?:[./]\d+)?(?: [\w-]+){0,3})[.!]?(?:\s*$|\s*\()', first)
        result = match[1] if match else None
    if not result or not NUMBER.search(result):
        return None
    work = followups.working(text)
    steps = show_work.steps(answer)
    if work and STEP.search(work[2]):
        steps = [work[2]]
    if not steps:
        # Several arithmetic specialists print the expression beside the result.
        expr = re.search(r'\(([^()\n]*\d\s*[-+×÷*/][^()\n]+)\)', text)
        if expr:
            steps = [expr[1]]
    if not steps:
        return None
    last = messages[-1]['content']
    task = last
    supersedes = None
    if previous and followups.CORR.match(last):
        view, change, changed = followups.corrected_view(messages)
        if not changed or not change:
            return None
        task = change[2]
        supersedes = previous['id']
    elif len(messages) > 1 and not NUMBER.search(last) and re.search(r'\bhow (?:many|much)\b', last, re.I):
        earlier = [m['content'] for m in messages[:-1] if m['role']=='user']
        task = ' '.join(earlier[-2:]+[last])
    inputs = [value[3] for value in followups.values(task)]
    current = {value[3] for value in followups.values(last)}
    prior_turns = {fact['value']: fact['turn'] for fact in (previous or {}).get('evidence', {}).get('inputs', [])}
    evidence = [dict(value=value, turn=len(messages)-1 if value in current else prior_turns[value])
                for value in inputs if value in current or value in prior_turns]
    return _seal(dict(kind='calculation', task=task, inputs=inputs, evidence={'inputs': evidence},
                      result=result, derivation=steps, turn=len(messages)-1, supersedes=supersedes,
                      sources=answer.get('sources') or [], confidence_label=answer.get('confidence_label')))


def capture(messages, answer, previous=None):
    from . import message_tasks
    if answer.get('hypothetical'):
        return None
    base = dict(turn=len(messages)-1, sources=answer.get('sources') or [], confidence_label=answer['confidence_label'])
    if answer.get('compound_state'):
        state = dict(answer['compound_state'])
        state.setdefault('turn', len(messages)-1)
        return _seal(dict(base, kind='compound', result=answer['response'],
                          compound_state=state, supersedes=answer.get('supersedes_result')))
    if answer.get('compound_calculation'):
        part = answer['compound_calculation']
        return _seal(dict(base, kind='calculation', task=part['expression'], result=part['value'],
                          derivation=[part['working']], supersedes=None))
    draft = (answer.get('completed_tasks') or {}).get('draft')
    if draft:
        message = message_tasks.read_message(messages)
        if message.recipient and not message.blocker and message_tasks.schedule_matches(message, draft):
            facts = dict(recipient=dict(value=message.recipient, turn=message.turn),
                         message=dict(value=message.source_body, turn=message.turn))
            for field in message_tasks.SCHEDULE_PATTERNS:
                values = [dict(value=fact.value, turn=fact.turn) for fact in message.schedule if fact.field == field]
                if values:
                    facts[field] = values[0] if len(values) == 1 else values
            if message.updated_turn>=0:
                facts['revision']=dict(value=messages[message.updated_turn]['content'],turn=message.updated_turn)
            supersedes = None
            if previous and previous['kind'] == 'draft' and previous['evidence']['recipient'] == facts['recipient']:
                supersedes = previous['id']
            return _seal(dict(base, kind='draft', result=draft, evidence=facts, supersedes=supersedes))
    # Keep the accepted selection and its stated grounds together, without the private ranking log.
    route = answer.get('route', '')
    choice = (answer.get('completed_tasks') or {}).get('decide')
    if route == 'chat/record-decision' and answer.get('record_checked'):
        choice = answer['response']
    if choice and re.search(r"(?i)\bbecause\b|\b(?:neither|no option)\b", choice) and '?' not in choice:
        return _seal(dict(base, kind='choice', result=choice, supersedes=None))
    if route == 'chat/record-draft' and answer.get('event_evidence'):
        return _seal(dict(base, kind='event', result=answer['response'],
                          evidence=answer['event_evidence'], supersedes=None))
    arithmetic = record(messages, answer, previous if previous and previous['kind'] == 'calculation' else None)
    if arithmetic:
        return arithmetic
    if base['sources']:
        return _seal(dict(base, kind='sourced', result=answer['response'], supersedes=None))
    return None


def transcript_keys(messages):
    """Digest ordered role/content pairs; length prefixes keep boundaries unambiguous."""
    digest = hashlib.sha256()
    for message in messages:
        for field in ('role', 'content'):
            data = message[field].encode('utf-8')
            digest.update(len(data).to_bytes(8, 'big'))
            digest.update(data)
        yield digest.digest()


def history(messages, saved=None):
    """Use only the actual accepted messages, never a corrected view that removed its own answer."""
    records = []
    active = None
    for i, key in enumerate(transcript_keys(messages)):
        if not i or messages[i]['role'] != 'assistant' or messages[i-1]['role'] != 'user':
            continue
        request = messages[i-1]['content']
        if (followups.WORKING_Q.fullmatch(request.strip()) or PROVENANCE.fullmatch(request)) and key not in (saved or {}):
            continue
        prior = active
        calculation = prior if prior and prior['kind'] == 'calculation' else None
        active = (saved or {}).get(key) or record(messages[:i], dict(response=messages[i]['content']), previous=calculation)
        if active:
            records.append(active)
        elif followups.THANKS.match(request):
            active = prior
    return records, active


def _evidence_reply(active, response, route='chat/followup-evidence'):
    reply = dict(route=route, response=response, answer_record=active, sources=active['sources'])
    if active['confidence_label']:
        reply['confidence_label'] = active['confidence_label']
    if active['kind'] == 'calculation':
        reply['solver_result'] = active
    return reply


def provenance(messages, active):
    if not active or not active.get('confidence_label'):
        return dict(route='chat/evidence-missing', response="I have no evidence for that answer in this chat.", sources=[])
    if active['kind'] == 'calculation':
        return _evidence_reply(active, f"I used the stated values to calculate **{active['result']}**.\n\nWorking: " +
                               '\n'.join(active['derivation']))
    if active['kind'] == 'choice':
        return _evidence_reply(active, 'I used your stated requirements and option details. ' + active['result'])
    if active['kind'] == 'event':
        facts = active['evidence']
        grouped = {}
        for name, fact in facts.items():
            grouped.setdefault(fact['turn'] + 1, []).append(f"{name} ({fact['value']})")
        return _evidence_reply(active, ' '.join(
            f"You supplied the {', '.join(values)} in message {turn}." for turn, values in sorted(grouped.items())))
    if active['kind'] == 'draft':
        facts = active['evidence']
        turn = facts['message']['turn']
        corrections = {}
        for field in ('day', 'time'):
            values = facts.get(field, [])
            for item in values if isinstance(values, list) else [values]:
                if item['turn'] != turn:
                    corrections.setdefault(item['turn'], []).append(f"{field} to {item['value']}")
        user_turns = {index: number for number, index in enumerate(
            (index for index, msg in enumerate(messages) if msg['role'] == 'user'), 1)}
        parts = [f"You supplied the draft details in message {user_turns[turn]}."]
        for index, changes in sorted(corrections.items()):
            parts.append(f"In message {user_turns[index]}, you changed the " + ' and '.join(changes) + '.')
        if facts.get('revision'):
            parts.append(f"You supplied the content revision in message {user_turns[facts['revision']['turn']]}.")
        parts.append(f'The draft uses these confirmed details: “{active["result"]}”')
        return _evidence_reply(active, ' '.join(parts))
    if active['kind'] == 'compound':
        state = active['compound_state']
        if state['kind'] == 'expense':
            from .compound_tasks import expense_contract
            from .local_contract import checked
            contract = expense_contract(state)
            turns = {index:number for number,index in enumerate(
                (i for i,msg in enumerate(messages) if msg['role']=='user'),1)}
            price_turns = sorted({turns[line.price_turn] for line in contract.expense_lines if line.price_turn in turns})
            quantity_turns = sorted({turns[line.quantity_turn] for line in contract.expense_lines if line.quantity_turn in turns})
            facts = f"I used the rates and fixed charges you supplied in message(s) {', '.join(map(str,price_turns))}."
            if quantity_turns:
                facts += f" The quantities came from message(s) {', '.join(map(str,quantity_turns))}."
            return _evidence_reply(active, facts + '\n\n' + checked(contract)['response'])
        if state['kind'] == 'plan':
            budget_turn = state.get('budget_turn', state['turn'])
            count = sum(msg['role'] == 'user' for msg in messages[:budget_turn+1])
            total = state['minutes']
            basis = f'You set a {total}-minute budget in message {count}. '
            if state.get('status', {}).get('plan') == 'blocked':
                return _evidence_reply(active, basis + active['result'])
            amounts = re.findall(r'(?m)^\d+\. (\d+) minutes:', active['result'])
            if amounts and sum(map(int, amounts)) == total:
                return _evidence_reply(active, basis + ' + '.join(amounts) + f' = {total} minutes.')
            return _evidence_reply(active, basis + active['result'])
        if state['kind'] == 'invite':
            return _evidence_reply(active, f"The invite uses the current details in this chat for the {state['event']} {state['when']}.")
        return dict(route='chat/evidence-missing',
                    response='I don’t have a separate evidence record for those parts in this chat.', sources=[])
    titles = [item.get('title') or item.get('url') for item in active['sources'] if isinstance(item, dict)]
    names = [title for title in titles if title]
    text = 'I used these sources: ' + '; '.join(names) + '.' if names else 'I used the sources attached to that answer.'
    return _evidence_reply(active, text)


def explain(messages, records, active):
    text = messages[-1]['content'].strip()
    if not followups.WORKING_Q.fullmatch(text):
        named = re.fullmatch(r'(?:explain|show (?:me )?(?:the|your) working for) (?:the )?(.+?) (?:result|calculation|total)[?.!]*', text, re.I)
        if not named:
            return None
        terms = set(re.findall(r'\w+', named[1].lower()))
        superseded = {r['supersedes'] for r in records}
        active = next((r for r in reversed(records) if r['kind'] == 'calculation' and r['id'] not in superseded and
                       terms <= set(re.findall(r'\w+',r['task'].lower()))), None)
    if active and active['kind'] == 'compound' and active['compound_state']['kind'] in ('plan','expense'):
        return provenance(messages, active)
    if not active or active['kind'] != 'calculation':
        return None
    return _evidence_reply(active, f"**{active['result']}**\n\nWorking: " + '\n'.join(active['derivation']), 'chat/followup-working')

