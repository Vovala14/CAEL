"""What CAEL recorded for each finished conversation: rebuilt from the typed turns and the replies the CLI gave, with the
build's own readers (the task record for plans/drafts/explanations, the shared choice record for choices).
Run with the build under test as the working directory:  python -B -X utf8 record_dump.py RUN.jsonl OUT.jsonl"""
import json
import os
import sys

os.environ.update(CAEL_ONLINE='0', CAEL_WEB_SEARCH='0')
sys.path.insert(0, os.getcwd())
from cael_unified import deliverable as D  # noqa: E402

try:
    from cael_unified import chat_record as C  # noqa: E402
except Exception:                                  # an older build without the shared record
    C = None

with open(sys.argv[1], encoding='utf-8') as f, open(sys.argv[2], 'w', encoding='utf-8') as out:
    for line in f:
        run = json.loads(line)
        messages = []
        for turn, reply in zip(run['turns'], run['replies']):
            messages += [dict(role='user', content=turn), dict(role='assistant', content=reply)]
        messages = messages[:-1]
        row = dict(id=run['id'])
        try:
            frame = D.goal_and_edits(messages)
            if frame:
                row.update(kind=frame['kind'], goal=frame['text'], edits=frame['edits'])
                if hasattr(D, 'read_all') and frame['kind'] in ('plan', 'explain'):
                    text, rest, _ = D.read_all(frame['text'], frame['edits'])
                    row.update(goal_after=text, ops=[list(map(str, op)) for op in D.read_all.every])
                else:
                    row.update(ops=[list(map(str, op)) for e in frame['edits'] for op in D.read_edit(frame['text'], e)])
        except Exception as e:                     # noqa: BLE001
            row['task_error'] = repr(e)[:200]
        if C is not None:
            try:
                rec = C.build(messages)
                if rec.options:
                    row['options'] = {n: {k: str(v.value) for k, v in rec.option_facts(n).items()} for n in rec.options}
                    row['user'] = {k[1]: str(v.value) for k, v in rec.facts.items() if k[0] == 'user'}
                    row['preferences'] = [dict(p) for p in rec.preferences]
            except Exception as e:                 # noqa: BLE001
                row['record_error'] = repr(e)[:200]
        out.write(json.dumps(row, ensure_ascii=False, default=str) + '\n')
