"""Fast evidence-only probe over the dev matrix (no Assistant). Dev cases only."""
import json, sys, os
sys.path.insert(0, os.getcwd())
from cael_unified.request_clauses import compile_evidence

cases = json.load(open(sys.argv[1], encoding='utf8'))
for case in cases:
    messages = []
    for turn in case['turns']:
        messages.append(dict(role='user', content=turn))
        messages.append(dict(role='assistant', content='ok'))
    ev = compile_evidence(messages[:-1])
    print(case['id'], '| act=', ev.speech_act or '-', '| rep=', ev.reported_choice,
          '| opts=', {k: {f: str(v) for f, v in vals.items()} for k, (_, vals) in ev.options.items()},
          '| lim=', {k: str(v) for k, v in ev.limits.items()}, '| blk=', ev.blocker)
