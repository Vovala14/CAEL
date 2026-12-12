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

CHOOSE = r"(?:i'd|i would|i recommend|recommend|go with|choose|pick|book|take|get|buy|hire|order from)\b[^.?!\n]{0,25}?\b"


def picked(text, name):
    n = re.escape(name.casefold())
    return bool(re.search(CHOOSE + n, text) or re.search(n + r"[^.?!\n]{0,20}\b(?:is the (?:better|best)|fits|works|makes sense|meets)\b", text))


def score(case, reply, calls):
    text = reply.casefold()
    terms = all(t.casefold() in text for t in case.get('terms', ()))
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
        return terms
    if kind == 'cleared':
        return any(t in text for t in case['any'])
    return terms


def trace(messages):
    ev = compile_evidence(messages)
    return dict(speech_act=ev.speech_act, intent_span=ev.intent_span, reported=ev.reported_choice,
                options={k: {f: str(v) for f, v in vals.items()} for k, (_, vals) in ev.options.items()},
                limits={k: str(v) for k, v in ev.limits.items()}, preference=ev.preference, blocker=ev.blocker)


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
        return dict(id=case['id'], group=case['group'], kind=case['kind'], reply=answer['response'],
                    route=answer.get('route'), solver_calls=len(inputs), solver_inputs=inputs[-1:] if inputs else [],
                    tasks=[t.get('action') if isinstance(t, dict) else str(t) for t in req.get('tasks', [])],
                    evidence=stage, hazards=answer.get('hazards'),
                    passed=score(case, answer['response'], len(inputs)),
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
            print(('PASS ' if row['passed'] else 'FAIL ') + row['id'], row['solver_calls'], row['route'], '|', row['reply'][:160].replace('\n', ' '), flush=True)
