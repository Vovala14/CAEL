"""Stage-by-stage trace of planning conversations through Assistant.respond (the function the CLI calls):
1 recognised as a plan task, 2 facts the record holds, 3 which route built the reply, 4 whether the final answer uses them.
Run from the build under test:  python -B -X utf8 trace_plan.py CASES.json OUT.jsonl [ids...]"""
import json
import os
import re
import sys

os.environ.update(CAEL_ONLINE='0', CAEL_WEB_SEARCH='0')
sys.path.insert(0, os.getcwd())
from cael_unified import deliverable as D  # noqa: E402
from cael_unified.assistant import Assistant  # noqa: E402

try:
    from cael_unified import plan_frame as F  # noqa: E402
except Exception:
    F = None

cases = json.load(open(sys.argv[1], encoding='utf-8'))
only = set(sys.argv[3:])
a = Assistant()
with open(sys.argv[2], 'w', encoding='utf-8') as out:
    for case in cases:
        if only and case['id'] not in only:
            continue
        messages, routes, replies = [], [], []
        for turn in case['turns']:
            messages.append(dict(role='user', content=turn))
            r = a.respond(messages[-40:], n=2, mode='auto')
            routes.append(r.get('route'))
            replies.append(r['response'])
            messages.append(dict(role='assistant', content=r['response']))
        frame = D.goal_and_edits(messages[:-1])
        row = dict(id=case['id'], routes=routes, kind=frame and frame['kind'])
        if frame and frame['kind'] == 'plan':
            text, rest, _ = D.read_all(frame['text'], frame['edits'])
            row['goal_after'] = text
            row['ops'] = [list(map(str, op)) for op in getattr(D.read_all, 'every', [])]
            if F:
                row['frame'] = {k: v for k, v in F.read(text).items() if v}
        final = replies[-1]
        exp = case.get('expect', {})
        row['has'] = {w: bool(re.search(re.escape(w), final, re.I)) for w in exp.get('answer', [])}
        row['bad'] = [w for w in exp.get('not', []) if re.search(re.escape(w), final, re.I)]
        row['answer_ok'] = all(row['has'].values()) and not row['bad']
        row['final'] = final
        out.write(json.dumps(row, ensure_ascii=False, default=str) + '\n')
        out.flush()
        print(case['id'], row['kind'], routes[-1], 'OK' if row['answer_ok'] else 'FAIL', row['has'], row['bad'], flush=True)
