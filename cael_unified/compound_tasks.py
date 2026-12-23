"""Resolve independent deliverables and carry a blocked field within its transcript."""
from dataclasses import replace
import re

from .helper import calculate

ARITHMETIC_AND_DRAFT = re.compile(
    r"(?is)^\s*(?:please\s+)?(?:calculate|compute|work out)\s+(.+?)(?:\.\s+|;\s*|\s+and\s+)"
    r"(?=(?:please\s+)?(?:draft|write|compose)\b)")
RESULT = re.compile(r'\[(?:result|total)\]', re.I)
_ROOM_REQUEST = re.compile(r'(?i)\b(?:chosen|selected)\s+(?:venue|room|place|location)\b')
_TIME_REQUEST = re.compile(r'(?i)\b(?:include|including|with|specify)\b[^.!?]{0,55}\btime\b|\btime\s+(?:is\s+)?(?:tbd|unknown)\b')
_EVENT = re.compile(r"(?im)^\s*(?:the\s+)?([\w -]{2,60}?)\s+(?:is|will be|takes place)\s+((?:on|at|from)\s+[^.!?;\n]+)")
_PLAN_REVISION = re.compile(r'(?i)^(?:actually[,:]?\s+)?(?:make it|change it to|use)\s+(\d+)\s*(?:minutes?|mins?)[.!]?$')


_CALCULATION = re.compile(
    r"(?i)(?:(?:also|separately|then|please)[,:]?\s+)*"
    r"(?:calculate|compute|work out|what(?:'s| is))\s+(.+?)\s*[.!?]?$")


def calculation_expression(clause):
    match = _CALCULATION.fullmatch(clause)
    if not match:
        return None
    expression = match[1]
    if clause.casefold().startswith(("what's ", "what is ")) and arithmetic(expression)[0] is None:
        return None
    return expression


def arithmetic(expression):
    result = calculate(expression)
    if result and result['route'] == 'helper/arithmetic':
        return result['response'].split(' = ', 1)[-1], result['response'] + '.'
    if re.search(r'/\s*0(?:\.0+)?\s*$', expression):
        return None, 'That calculation is undefined because it divides by zero.'
    return None, "I couldn’t calculate that expression reliably."


def with_result(message, value):
    if not RESULT.search(message.body):
        return message
    if value is None:
        return message
    return replace(message, body=RESULT.sub(lambda _: value, message.body))


def invite_state(clauses, user_text, selected, choice_reply, turn, options=()):
    from .message_tasks import TIME
    event = _EVENT.search(clauses)
    if not event:
        return None
    when = event[2].strip()
    return dict(kind='invite', event=event[1].strip(), when=when, venue=selected,
                needs_time=bool(_TIME_REQUEST.search(user_text)), needs_venue=bool(_ROOM_REQUEST.search(user_text)),
                decision=choice_reply, original=user_text, turn=turn, options=list(options))


def invitation(state, ask=True):
    from .message_tasks import TIME
    place = state['venue'] or ('[venue]' if state['needs_venue'] else '')
    when = state['when']
    missing_time = state['needs_time'] and not re.search(TIME, when, re.I)
    body = f"Hi everyone, please join us for the {state['event']}"
    body += (f' at {place}' if place else '') + f' {when}'
    if missing_time:
        body += ' at [time]'
    body += '.'
    if '[' in body:
        body = 'Draft with placeholders\n' + body
    if ask and missing_time and (place != '[venue]' or state['decision'] == 'impossible'):
        body += '\n\nWhat time should I put in the invite?'
    return body


def choice_reply(picked, rationale, ask, venue_required, questions_allowed):
    from .message_tasks import choice_text
    if not picked and questions_allowed:
        pattern = r'I need these details to check the options: ([^:]+): ([^,.]+)'
        missing = re.match(pattern, rationale) if venue_required else re.fullmatch(pattern + r'\.', rationale)
        if missing and (venue_required or ' and ' not in missing[2]):
            return f'What is the {missing[2]} for {missing[1]}?'
    return choice_text(picked, rationale, ask, grounded=True)


def timed_steps(steps, minutes):
    if not steps or minutes < len(steps):
        return None
    each, extra = divmod(minutes, len(steps))
    return '\n'.join(f'{index+1}. {each + int(index < extra)} minutes: {step}'
                     for index, step in enumerate(steps))


def expense_contract(state):
    from decimal import Decimal
    from . import local_contract, price_relation
    return local_contract.expense_contract(tuple(
        price_relation.ExpenseLine(**dict(line, price=Decimal(line["price"]))) for line in state["lines"]))


def resume(messages, record, allow_questions=True, *, adjacent=True):
    """Continue a recognized field answer, leaving a settled choice intact."""
    from . import message_tasks, plan_tasks, request_reading
    if not record or record.get('kind') != 'compound':
        return None
    state = record['compound_state'].copy()
    last = messages[-1]['content'].strip()
    if state['kind'] == 'expense':
        from . import local_contract, price_relation
        contract = expense_contract(state)
        lines = price_relation.expense_revision(contract.expense_lines,last,len(messages)-1,adjacent=adjacent)
        if lines is None:
            return None
        answer = local_contract.checked(local_contract.expense_contract(lines))
        if answer:
            answer["route"] = "chat/compound-continuation"
            answer["compound_state"]["turn"] = state["turn"]
            return answer
        return None
    if state['kind'] == 'plan':
        if 'fixed_steps' in state:
            response = plan_tasks.update(state, last, len(messages)-1)
            if response is None:
                return None
            return dict(route='chat/compound-continuation', response=response, completed_tasks={'plan': response},
                        sources=[], compound_state=state)
        revision = _PLAN_REVISION.fullmatch(last)
        if not revision:
            return None
        minutes = int(revision[1])
        response = timed_steps(state['steps'], minutes)
        if not response:
            return dict(route='chat/compound-continuation', response='That duration is too short for those steps.',
                        completed_tasks={'plan': 'That duration is too short for those steps.'}, sources=[])
        state.update(minutes=minutes, turn=len(messages)-1)
        return dict(route='chat/compound-continuation', response=response, completed_tasks={'plan': response},
                    sources=[], compound_state=state)
    if state['kind'] != 'invite':
        return None
    correction = message_tasks.REVISION.match(last)
    value = (last[correction.end():] if correction else last).strip(' .!?')
    fields = message_tasks._schedule_fields(value)
    if fields and 'time' in fields and (state['needs_time'] or correction):
        when = state['when']
        existing = list(re.finditer(message_tasks.TIME, when, re.I))
        if len(existing) > 1:
            return None
        if 'day' in fields:
            if not re.search(message_tasks.DAY, when, re.I):
                return None
            when = re.sub(message_tasks.DAY, lambda _: fields['day'], when, count=1, flags=re.I)
        if existing:
            when = re.sub(message_tasks.TIME, lambda _: fields['time'], when, count=1, flags=re.I)
        else:
            when += ' at ' + fields['time']
        state['when'] = when
        draft = invitation(state, ask=allow_questions)
        state['status'] = {**state.get('status', {}), 'draft': 'blocked' if '[' in draft else 'complete'}
        return dict(route='chat/compound-continuation', response=draft, completed_tasks={'draft': draft},
                    sources=[], compound_state=state)
    quote = message_tasks.PRICED_OPTION.fullmatch(value)
    if state['decision'] != 'missing' or not quote or quote['name'].casefold() not in {
            option.casefold() for option in state['options']}:
        return None
    earlier = messages[:state['turn']]
    supplemented = [*earlier, dict(role='user', content=state['original']+'\n'+last)]
    reading = request_reading.read(supplemented)
    answer = message_tasks.build(reading, supplemented)
    if not answer or message_tasks.verify(reading, supplemented, answer):
        return None
    answer['route'] = 'chat/compound-continuation'
    return answer
