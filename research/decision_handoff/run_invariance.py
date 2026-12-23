"""Run invariance groups: record facts (reader stage), record decision, and the real chat reply."""
import os, re, sys, tempfile
sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(__file__))
os.environ.update(CAEL_ONLINE='0', CAEL_WEB_SEARCH='0')
import importlib.util
_src = next((a for a in sys.argv[1:] if a.endswith('.py')), os.path.join(os.path.dirname(__file__), "invariance1_cases.py"))
_spec = importlib.util.spec_from_file_location('cases', _src); _mod = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_mod)
GROUPS = _mod.GROUPS
from cael_unified import chat_record as cr
from cael_unified.assistant import Assistant

CHAT = '--chat' in sys.argv


def verdict(text, answer):
    low = text.casefold()
    if answer == 'ask':
        return '?' in text and "i'd choose" not in low
    if answer == 'neither':
        return bool(re.search(r"\bneither\b|\bno option\b|none of", low)) and "i'd choose" not in low
    if answer.startswith('tie-or-'):
        name = answer[7:].casefold()
        return 'tied' in low or f"i'd choose {name}" in low or f"i'd choose the {name}" in low
    name = answer.casefold()
    return f"i'd choose {name}" in low or f"i'd choose the {name}" in low


def run_chat(turns):
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['CAEL_LTM'] = os.path.join(tmp, 'l.json'); os.environ['CAEL_MEMORY_FILE'] = os.path.join(tmp, 'm.json')
        a = Assistant(); msgs = []
        for t in turns:
            msgs.append(dict(role='user', content=t))
            r = a.respond(msgs, mode='chat', n=1, seed=137)
            msgs.append(dict(role='assistant', content=r['response']))
        return r['route'], r['response']


total = ok = 0
for g in GROUPS:
    rows = [(v, g['answer'], 'same') for v in g['same']] + [(v, a, 'flip') for v, a in g['flip']]
    for variant, answer, kind in rows:
        turns = list(variant) if isinstance(variant, tuple) else [variant]
        msgs = []
        for t in turns:
            msgs += [dict(role='user', content=t), dict(role='assistant', content='Noted.')]
        msgs = msgs[:-1]
        rec = cr.build(msgs)
        facts = {f"{f.owner}.{f.field}": f.value for f in rec.facts.values() if f.status != 'proposed'}
        out = cr.reply(msgs)
        rtext = out['response'] if out else ''
        if CHAT:
            route, text = run_chat(turns)
        else:
            route, text = (out or {}).get('route', '-'), rtext
        good = verdict(text, answer)
        total += 1; ok += good
        print(('PASS' if good else 'FAIL'), g['id'], kind, '| want', answer, '|', route, '|', text[:150].replace('\n', ' '))
        if not good:
            print('     opts', rec.options, '| facts', {k: str(v) for k, v in facts.items()})
print(f'{ok}/{total}')
