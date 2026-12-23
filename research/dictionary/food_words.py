"""Build cael_unified/food_words.json from Princeton WordNet 3.0 (CAEL's offline dictionary).

A word is food when its first noun meaning is in WordNet's food file (noun.food), or its first meaning is the
animal and a later one its meat (fish, chicken). Meals are left out. Used to tell cooking smoke (burnt toast, cheese on the oven floor) from an electrical
fault. Run:  python research/dictionary/food_words.py PATH/TO/dictionary.sqlite
"""
import json
import re
import sqlite3
import sys
from pathlib import Path

db = sqlite3.connect(f'file:{sys.argv[1]}?mode=ro', uri=True)
# WordNet writes noun synsets grouped by lexicographer file; noun.food is one block of ids, from "food, solid food"
# (07555863n, after the last noun.feeling synset) to "mold" (07938594n, a dish; noun.group starts after it). Checked by
# reading the glosses on both edges. Walking hypernyms instead leaks across senses (this table keeps parents by word).
FIRST, LAST = '07555863n', '07938594n'
food = {sid for (sid,) in db.execute("select id from synset where pos='noun' and id between ? and ?", (FIRST, LAST))}
# Meals are times of day in use ("it smoked during dinner"), not something burning: leave them out.
meals = {sid for sid, words, hypernyms in db.execute("select id, words, hypernyms from synset where pos='noun'")
         if sid in food and ({'meal', 'repast'} & set(json.loads(words)) or {'meal', 'repast'} & set(json.loads(hypernyms or '[]')))}
food -= meals
# A word is food only when food is its first meaning ("must", "pop", "puff", "treat" are something else first)...
# ...unless the first meaning is the living thing itself ("fish", "chicken", "lamb"): the food is that creature
living = set(json.loads((Path(__file__).resolve().parents[2] / 'cael_unified' / 'noun_kinds.json').read_text(encoding='utf-8'))['living'])
words = set()
for word, sid, rank in db.execute("select word, synset, rank from lemma where pos='noun' and rank < 3"):
    word = word.casefold()
    if sid in food and ' ' not in word and word.isalpha() and len(word) > 2 and (rank == 0 or word in living):
        words.add(word)
out = Path(__file__).resolve().parents[2] / 'cael_unified' / 'food_words.json'
out.write_text(json.dumps(sorted(words), separators=(',', ':')), encoding='utf-8')
print(len(food), 'food synsets,', len(words), 'words ->', out)

# Meat and fish (for "I'm vegetarian"): the food-file synsets under meat, poultry, fish, seafood and shellfish. Inside
# the food file, parents are unambiguous by first word, so the subtree walk does not leak to other senses.
rows = db.execute("select id, words, hypernyms from synset where pos='noun' and id between ? and ?", (FIRST, LAST)).fetchall()
by_first, children = {}, {}
for sid, words_json, _ in rows:
    by_first.setdefault(json.loads(words_json)[0], []).append(sid)
for sid, _, hypernyms in rows:
    for parent in json.loads(hypernyms or '[]'):
        for pid in by_first.get(parent, []):
            children.setdefault(pid, []).append(sid)
meat, stack = set(), [sid for root in ('meat', 'poultry', 'fish', 'seafood', 'shellfish') for sid in by_first.get(root, [])]
while stack:
    sid = stack.pop()
    if sid not in meat:
        meat.add(sid)
        stack.extend(children.get(sid, []))
meat_words = sorted({w.casefold() for w, sid in db.execute("select word, synset from lemma where pos='noun'")
                     if sid in meat and ' ' not in w and w.isalpha()} | {'meat', 'poultry', 'seafood', 'shellfish'})
(out.parent / 'meat_words.json').write_text(json.dumps(meat_words, separators=(',', ':')), encoding='utf-8')
print(len(meat_words), 'meat and fish words')

# Kinds of each meat ("pork" -> bacon, ham, ...): so "we don't eat pork" also rules out the cuts and products made of it.
# A meat word belongs to a kind when its own gloss names that kind or its animal (ham: "meat cut from the thigh of a hog").
ANIMAL = {'pork': ('pork', 'pig', 'hog', 'swine'), 'beef': ('beef', 'cow', 'cattle', 'steer', 'bullock', 'ox'),
          'lamb': ('lamb', 'sheep', 'mutton'), 'chicken': ('chicken', 'hen', 'fowl'), 'fish': ('fish',),
          'shellfish': ('shellfish', 'crustacean', 'mollusk', 'mollusc')}
glosses = {sid: g.casefold() for sid, g in db.execute("select id, gloss from synset where pos='noun'") if sid in meat}
kinds = {}
for w, sid in db.execute("select word, synset from lemma where pos='noun'"):
    if sid not in meat or ' ' in w or not w.isalpha():
        continue
    for kind, names in ANIMAL.items():
        if any(re.search(rf"\b{n}s?\b", glosses[sid]) for n in names):
            kinds.setdefault(kind, set()).add(w.casefold())
(out.parent / 'meat_kinds.json').write_text(json.dumps({k: sorted(v) for k, v in sorted(kinds.items())}, separators=(',', ':')), encoding='utf-8')
print({k: len(v) for k, v in kinds.items()})
