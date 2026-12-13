"""Dev runner for unseen words in general chat: each case through Assistant.respond (the code under `python -m
cael_unified`), logging per turn the words the shared matchers have no entry for, the route that answered, and an
automatic check (the reply names at least two of the case's expected ideas and is not a generic fallback).

python research/unseen_words/run_dev.py CASES OUT [ids...]
"""
import json
import os
import re
import sys
from pathlib import Path

os.environ.setdefault('CAEL_WEB_SEARCH', '0')
os.environ.setdefault('CAEL_ONLINE', '0')
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from cael_unified.assistant import Assistant  # noqa: E402
from cael_unified import cards, understand  # noqa: E402
from cael_unified.everyday_methods import METHODS  # noqa: E402
from cael_unified.everyday_mechanisms import MECHANISMS  # noqa: E402

GENERIC = re.compile(r"(?i)tell me a bit more|what would help most right now|is there something about it you'd like|"
                     r"were you just telling me|i don't have (?:reliable|enough)|i'd rather not guess|thanks, that helps|"
                     r"how are you feeling about it|could you tell me more")


def literal_words(pattern):
    return re.findall(r"[a-z]{3,}", re.sub(r"\\[wbsdWBSD]", ' ', pattern.lower()))


def matcher_vocab():
    words = set()
    for c in cards.deck():
        for p in list(c.raw_needs) + list(getattr(c, 'avoid_raw', []) or []):
            words.update(literal_words(p))
    for r in METHODS:
        for p in r.cues:
            words.update(literal_words(p))
    for a, b, _, _ in MECHANISMS:
        words.update(literal_words(a) + literal_words(b))
    return {understand.stem(w) for w in words} | words


def unknown(text, vocab):
    out = []
    for w in re.findall(r"[A-Za-z][a-z']{3,}", text):
        low = w.lower().strip("'")
        if low in understand.STOP or low in vocab or understand.stem(low) in vocab:
            continue
        out.append(w)
    return out


def main():
    cases = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    only = set(sys.argv[3:])
    vocab = matcher_vocab()
    bot = Assistant()
    ok = 0
    n = 0
    with open(sys.argv[2], 'w', encoding='utf-8') as out:
        for case in cases:
            if only and case['id'] not in only:
                continue
            msgs, routes, unk = [], [], []
            for turn in case['turns']:
                msgs.append({'role': 'user', 'content': turn})
                r = bot.respond(list(msgs))
                msgs.append({'role': 'assistant', 'content': r.get('response', '')})
                routes.append(r.get('route'))
                unk.append(unknown(turn, vocab))
            final = msgs[-1]['content']
            hits = [e for e in case.get('expect', []) if e.casefold() in final.casefold()]
            passed = len(hits) >= 2 and not GENERIC.search(final)
            n += 1
            ok += passed
            out.write(json.dumps(dict(id=case['id'], cls=case.get('cls'), word=case.get('word'), routes=routes, unknown=unk,
                                      hits=hits, passed=passed, final=final), ensure_ascii=False) + '\n')
            print(f"{case['id']:24s} {'OK  ' if passed else 'FAIL'} {routes[-1]:34s} unk={unk[-1]} hits={hits}", flush=True)
    print(f'passed {ok}/{n}')


if __name__ == '__main__':
    main()
