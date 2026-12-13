"""Build cael_unified/word_kinds.json: for common English words, whether the dictionary says they name something that
is going wrong for someone ("trouble": pain, illness, fear, anger, tiredness, loss, debt, damage...) or something
good happening to them ("good": joy, pride, success, relief...). Derived from WordNet 3.0 only (glosses, broader terms
and "similar" links reaching a small set of general concept words); no model and no example sentences.

python research/unseen_words/build_kinds.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from cael_unified import dictionary  # noqa: E402

TROUBLE = set('''pain ache hurt injury wound illness disease sickness ailment disorder infection symptom fever problem difficulty
trouble failure fault damage malfunction breakdown defect fear anxiety worry distress dread panic anger rage annoyance
irritation frustration sadness sorrow grief misery unhappiness depression loneliness disappointment regret shame
embarrassment guilt discomfort tiredness fatigue exhaustion weariness hunger thirst loss debt poverty danger harm
conflict quarrel argument dispute stress tension nuisance noise mess dirt mould leak
painful sore sick ill tired weary exhausted hungry afraid scared frightened worried anxious angry annoyed furious sad
unhappy upset miserable lonely disappointed ashamed embarrassed broken damaged poor broke stressed nervous
swollen bleeding aching injured hurtful'''.split())
GOOD = set('''joy happiness pleasure delight pride satisfaction success achievement triumph victory relief gratitude
celebration luck fortune love excitement enthusiasm contentment
happy glad pleased delighted proud joyful thrilled excited grateful thankful lucky successful relieved content
cheerful elated overjoyed'''.split())
WORDS = re.compile(r"[a-z]+")


def kind_of(word):
    found, _ = dictionary.senses(word)
    found = [s for s in found if any(x == x.lower() for x in s[3])][:3]
    if not found:
        return None
    votes = {'trouble': 0.0, 'good': 0.0}
    for k, s in enumerate(found):
        weight = 1.0 / (1 + k)
        bag = set(WORDS.findall(s[1].lower().split(';')[0]))
        bag |= {w.lower() for w in s[6]}
        hyps = list(s[5])
        for _ in range(2):
            nxt = []
            for h in hyps:
                bag |= set(h.lower().split())
                more = dictionary.senses(h.lower(), 'noun')[0]
                if more:
                    nxt.extend(more[0][5][:1])
            hyps = nxt
        if bag & TROUBLE:
            votes['trouble'] += weight
        if bag & GOOD:
            votes['good'] += weight
    best = max(votes, key=votes.get)
    if votes[best] >= 0.9 and votes[best] > 1.5 * min(votes.values()):
        return best
    return None


def main():
    out = {}
    for i, word in enumerate(dictionary.frequent()[:50000]):
        if len(word) < 3 or not word.isalpha():
            continue
        if word in TROUBLE:
            out[word] = 'trouble'
            continue
        if word in GOOD:
            out[word] = 'good'
            continue
        k = kind_of(word)
        if k:
            out[word] = k
    path = ROOT / 'cael_unified' / 'word_kinds.json'
    path.write_text(json.dumps(dict(source='Princeton WordNet 3.0 glosses, broader terms and similar links (build_kinds.py)',
                                    words=out), ensure_ascii=False, sort_keys=True), encoding='utf-8')
    counts = {k: sum(1 for v in out.values() if v == k) for k in ('trouble', 'good')}
    print(len(out), counts, path.stat().st_size, 'bytes')


if __name__ == '__main__':
    main()
