# Unseen words in general chat: results

Built on 9aaca60. Non-neural, CPU only. Everything comes from the WordNet 3.0 dictionary already in the bundle.

## What was built
- `cael_unified/lexicon.py` (about 23 KB) reads unknown words in four ways:
  - WordNet senses, with the sense chosen by the word's place in the sentence and by gloss overlap; synonyms, similar words and broader terms up to 3 levels.
  - Prefixes (re-/over-/under-/pre-/out-).
  - Compounds ("dogsitter" → "dog sitter").
  - Spelling, using Damerau distance plus word frequency.
- Names get a role from the sentence shape (app, company, place, person, or the head noun of a multiword name). The reply says what the name was taken to be and asks the one question that matters for that kind of thing.
- `cael_unified/word_kinds.json` (52 KB) is built by `research/unseen_words/build_kinds.py`. It holds 2,376 common words marked "trouble" or "good", taken from WordNet glosses, broader terms and similar links. `lexicon.kind()` uses it, with negation flipping the kind.
- The shared card matcher now reads word forms (aching → ache). The card's first-level phrase alternatives are kept whole.
- `everyday_similarity` uses the readings of words the dictionary lacks.
- In `Assistant._read_unseen`:
  - It runs only when the first reply is general chat. Tasks, decisions (two or more options on record), hazards, safety, chess and astro are left alone.
  - The message is read again with the readings. The reply that takes up more of the message is kept, and the reply names the assumption.
  - A reply that takes up nothing of the message falls back to a matching card or to a plain congratulation.
- Known verbs, inflected verbs and capitalised names are never rewritten.

## Checks
- Dev set (32 cases, `dev_cases.json`): 6/32 → 20/32.
- 23 guard sets: 379 → 379. None lost, none won.
- Full suite: 635 passed.
- Lexicon cost: about 3.7 ms per message, about 0.2 s on the first call. A second reply pass runs only when a reading or a weak reply calls for it.

## Sealed set (`test_cases.json`, sha256 8c91c6ac…, 30 cases, first and only run, real CLI, graded by hand)

| | baseline 9aaca60 | this build |
|---|---|---|
| usable answer | 9/30 | 14/30 |

- Won: t02 futon, t07 kombucha, t19 slowcooker, t20 definately, t29 gum, t30 Cardew Court.
- Lost: t24 unfollowed. The CLI process hit a MemoryError while loading arrays, with RAM taken by another job. It counts as a fail.
- New wrong answers from the card fallback:
  - t03: a bleeding knuckle got the gums card.
  - t21: "mum" got the grief card.
  - t12: someone who just got a pay rise got pay-negotiation steps.

  Each time the fallback took a card that only one word agreed with. That breaks step 5's rule that an independent second word must agree. This is the next fix, as a general rule, not per case.

Word read correctly (this build):
- 16 of the 24 words that needed reading were read correctly: canoe, futon, gazebo, Vextra, Oriel, Flintway, catsitter, housesitting, slowcooker, definately, reciept, wierd, rewatching, plus the kinds of broke, starving and fuming. The other 6 words were already known.
- Missed or wrong: grater ("sharp"), kombucha, shattered, gobsmacked, bingewatching, embarassed (not corrected), unfollowed, and Cardew Court (taken as "a court").
- A right reading is not enough on its own. canoe, gazebo, catsitter and housesitting were read right, but no offline card covers them, so the reply stayed generic.
