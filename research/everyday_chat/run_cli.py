"""Drive whole conversations through the real chat entry point: `python -m cael_unified` (default mode, n and seed),
one process per conversation, turns typed on stdin exactly as a user would. Writes one JSON line per conversation."""
import json
import os
import subprocess
import sys
from pathlib import Path

cases_path, out_path = Path(sys.argv[1]), Path(sys.argv[2])
root = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(__file__).resolve().parents[2]
only = set(sys.argv[4:])
env = dict(os.environ, CAEL_WEB_SEARCH='0', CAEL_ONLINE='0', PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
cases = json.loads(cases_path.read_text(encoding='utf-8'))
with open(out_path, 'w', encoding='utf-8') as out:
    for case in cases:
        if only and case['id'] not in only:
            continue
        stdin = '\n'.join(t.replace('\n', ' ') for t in case['turns']) + '\nquit\n'
        run = subprocess.run([sys.executable, '-X', 'utf8', '-m', 'cael_unified'], input=stdin, capture_output=True,
                             text=True, encoding='utf-8', cwd=root, env=env, timeout=900)
        parts = run.stdout.split('You: ')[1:len(case['turns']) + 1]
        replies = [p.strip() for p in parts]
        out.write(json.dumps(dict(id=case['id'], turns=case['turns'], replies=replies, err=run.stderr[-400:] if run.returncode else ''),
                             ensure_ascii=False) + '\n')
        out.flush()
        print(case['id'], '|', (replies[-1] if replies else run.stderr[-200:])[:200].replace('\n', ' '), flush=True)
