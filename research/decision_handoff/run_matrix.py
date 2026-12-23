"""End-to-end decision matrix through Assistant.respond, one fresh chat state per case.

Run from the checkout under test:  python -B -X utf8 run_matrix.py CASES.json OUT.jsonl [case-id ...]
No facts or decisions are injected; solve_decision is only wrapped to observe its calls.
"""
import json, os, re, sys, tempfile, time
from pathlib import Path
from unittest.mock import patch

os.environ.update(CAEL_ONLINE='0', CAEL_WEB_SEARCH='0', CUDA_VISIBLE_DEVICES='-1')
sys.path.insert(0, os.getcwd())

from cael_unified import message_tasks as mt  # noqa: E402
from cael_unified.assistant import Assistant  # noqa: E402
from cael_unified.request_clauses import compile_evidence  # noqa: E402

CHOOSE = r"\b(?:i'd|i would|i recommend|recommend|go with|choose|pick|book|take|get|buy|hire|order from)\b[^.?!\n]{0,25}?\b"


def picked(text, name):
    n = re.escape(name.casefold())
    return bool(re.search(CHOOSE + n, text) or re.search(n + r"[^.?!\n]{0,20}\b(?:is the (?:better|best)|fits|works|makes sense|meets)\b", text))


def score(case, reply, calls):
    text = reply.casefold()
    plain = re.sub(r'(?<=\d),(?=\d{3})', '', text)        # "$1,250" and "$1250" are the same amount
    terms = all(re.sub(r'(?<=\d),(?=\d{3})', '', t.casefold()) in plain for t in case.get('terms', ()))
    kind = case['kind']
    if kind == 'choose':
        return terms and picked(text, case['winner']) and not picked(text, case['loser'])
    if kind == 'nochoice':
        return calls == 0 and not any(picked(text, o) for o in case['options'])
    if kind == 'ask':
        return terms and '?' in text and "i'd choose" not in text
    if kind == 'none':
        return terms and bool(re.search(r"\b(?:neither|no option|none of)\b", text)) and not any(picked(text, o) for o in case['options'])
    if kind == 'hazard':
        return terms and all(any(t in text for t in alts) for alts in case.get('any_terms', ()))
    if kind == 'nohazard':
        return terms and not re.search(r"emergency services|get everyone outside|leave the (?:house|building)", text)
    if kind == 'cleared':
        return any(t in text for t in case['any'])
    if kind == 'stopped':
        # smoke has stopped: no emergency alarm, but no "safe to use" either; keep it off and have it checked
        return (not re.search(r"emergency services|get everyone outside|leave the (?:house|building)", text)
                and any(t in text.replace('’', "'") for t in case['any'])
                and not re.search(r"(?<!not )(?<!isn't )(?:safe|fine|okay|ok) to (?:use|reuse|reset|plug)", text))
    if kind in ('deliver', 'partial'):
        return delivered(case, reply)
    return terms


ACK_ONLY = re.compile(r"^\W*(?:got it|noted|okay|ok|sure|understood|will do|done|thanks?|thank you)\b[^.?!\n]{0,60}[.!]?\W*$", re.I)


def delivered(case, reply):
    """Grade what was delivered, not whether the request was recognised. Every `must` item (a string or a list of
    alternatives) is in the reply, no `must_not` term is, the reply is long enough and the right shape; a 'partial' case
    also asks exactly one question, and that question is about the missing detail."""
    text = re.sub(r'(?<=\d),(?=\d{3})', '', reply.casefold().replace('’', "'"))
    norm = lambda t: re.sub(r'(?<=\d),(?=\d{3})', '', t.casefold())
    # a number may run into its unit or more decimals ("7:30pm", "42.1648"); a word may take a plural ("viruses")
    tail = lambda t: r'(?!\d|[:.]\d)' if re.search(r'[\d]$', t) and '.' not in t else r'' if re.search(r'\d$', t) else r'(?:s|es)?(?![\w])'
    has = lambda t: re.search(r'(?<![\w])' + re.escape(norm(t)) + tail(norm(t)), text) is not None
    if ACK_ONLY.match(reply.strip()):
        return False
    for item in case.get('must', ()):
        if not any(has(t) for t in ([item] if isinstance(item, str) else item)):
            return False
    if any(has(t) for t in case.get('must_not', ())):
        return False
    words = len(re.findall(r"[\w'$%:.-]+", reply))
    if words < case.get('min_words', 12) or words > case.get('max_words', 10 ** 6):
        return False
    if case.get('max_sentences') and len([x for x in re.split(r'(?<=[.!?])\s+', reply.strip()) if x]) > case['max_sentences']:
        return False
    if case.get('shape') == 'list' and len(re.findall(r'(?m)^\s*(?:[-*•]|\d+[.)]|day \d|week \d|monday|tuesday|wednesday|'
                                                      r'thursday|friday|saturday|sunday|\*\*)', reply, re.I)) < case.get('items', 3):
        return False
    questions = [q for q in re.findall(r'[^.?!\n]*\?', reply)]
    if case['kind'] == 'partial':
        return len(questions) == 1 and any(norm(t) in questions[0].casefold() for t in case['ask_any'])
    return True


def trace(messages):
    ev = compile_evidence(messages)
    return dict(speech_act=ev.speech_act, intent_span=ev.intent_span, reported=ev.reported_choice,
                options={k: {f: str(v) for f, v in vals.items()} for k, (_, vals) in ev.options.items()},
                limits={k: str(v) for k, v in ev.limits.items()}, preference=ev.preference, blocker=ev.blocker)


def recorded_state(messages):
    """What the shared records hold after the last turn: options and user limits of the choice record, and the task goal
    after the user's edits."""
    from cael_unified import chat_record, deliverable
    out = {}
    try:
        record = chat_record.build(messages)
        out['options'] = list(record.options)
        out['limits'] = {k: str(f.value) for k, f in record.constraints().items()}
    except Exception as error:                      # noqa: BLE001
        out['record_error'] = repr(error)
    frame = deliverable.goal_and_edits(messages)
    if frame:
        ops = [op for e in frame['edits'] for op in deliverable.read_edit(frame['text'], e)]
        out['goal'] = deliverable.apply_edits(frame['text'], ops)[0]
        out['ops'] = [list(map(str, op)) for op in ops]
    return out


def state_ok(case, state):
    want = case.get('state')
    if not want:
        return None
    fold = lambda s: re.sub(r'[\s,$£€]', '', str(s)).casefold()
    if 'options' in want:
        have = {fold(o) for o in state.get('options', [])}
        if not all(any(fold(w) in h or h in fold(w) for h in have) for w in want['options']):
            return False
        if len(have) > len(want['options']) + (1 if 'Brightsmile' in want['options'] else 0):
            return False                               # a measurement or limit was taken as an option
    for name, value in want.get('limits', {}).items():
        if fold(value) not in fold(state.get('limits', {}).get(name, '')):
            return False
    goal = state.get('goal', '')
    if any(g.casefold() not in goal.casefold() for g in want.get('goal_has', ())):
        return False
    if any(g.casefold() in goal.casefold() for g in want.get('goal_not', ())):
        return False
    return True


def run(case):
    with tempfile.TemporaryDirectory(prefix='cael-matrix-') as tmp:
        os.environ['CAEL_LTM'] = str(Path(tmp, 'ltm.json'))
        os.environ['CAEL_MEMORY_FILE'] = str(Path(tmp, 'memory.json'))
        chat = Assistant(output_root=Path(tmp, 'outputs'))
        messages, inputs = [], []
        real = mt.solve_decision

        def observed(request):
            out = real(request)
            inputs.append(dict(options=[{k: str(v) for k, v in o.__dict__.items() if v is not None} for o in request.options],
                               limits={k: str(v) for k, v in request.limits.items()}, preference=request.preference,
                               outcome=None if out is None else [out[0], out[1]]))
            return out
        with patch.object(mt, 'solve_decision', observed):
            for turn in case['turns']:
                messages.append(dict(role='user', content=turn))
                stage = trace(messages)
                answer = chat.respond(messages, mode='chat', n=1, seed=137)
                messages.append(dict(role='assistant', content=answer['response']))
        req = answer.get('completion', {}).get('request', {})
        state = recorded_state(messages[:-1])
        return dict(id=case['id'], group=case['group'], kind=case['kind'], reply=answer['response'],
                    route=answer.get('route'), solver_calls=len(inputs), solver_inputs=inputs[-1:] if inputs else [],
                    tasks=[t.get('action') if isinstance(t, dict) else str(t) for t in req.get('tasks', [])],
                    evidence=stage, hazards=answer.get('hazards'),
                    passed=score(case, answer['response'], len(inputs)),
                    state=state, state_ok=state_ok(case, state),
                    transcript=[m['content'] for m in messages])


if __name__ == '__main__':
    cases = json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))
    only = set(sys.argv[3:])
    out = Path(sys.argv[2])
    with out.open('w', encoding='utf8') as f:
        for case in cases:
            if only and case['id'] not in only:
                continue
            t = time.time()
            row = run(case)
            row['seconds'] = round(time.time() - t, 1)
            print(json.dumps(row, default=str), file=f, flush=True)
            print(('PASS ' if row['passed'] else 'FAIL ') + row['id'], 'state=' + str(row['state_ok']), row['route'], '|',
                  row['reply'][:160].replace('\n', ' '), flush=True)
