# Pass 28: false alarm, milestones, counts, places, re-choosing

Measured code: `b7b440f` (local commit, not pushed), on top of Pass 27 `831141d`.
The architecture is unchanged: non-neural, CPU only.

## Sealed set

`research/everyday_chat/test28_cases.json`, sha256 `5d1ddec8…` (`test28.sha256`).
It has 32 new chats across the same five failure kinds as Pass 27:

- a01–a08: edits;
- b01–b06: place swaps;
- c01–c06: re-choosing;
- d01–d06: good news;
- f01–f06: misspelt or unknown words.

The set was written and hashed before the code was frozen, and its outputs were not looked at before the measured run. Each version ran it once through the real CLI, offline. Grading was by hand against each row's `done` line.

| version | useful replies |
|---|---|
| 0.4.5 | 1 / 32 |
| Pass 27 (`831141d`) | 14 / 32 |
| **Pass 28 (`b7b440f`)** | **22 / 32** |

Pass 28 gained eight rows over Pass 27 and lost none:

| row | Pass 27 | Pass 28 |
|---|---|---|
| a03 "can we bump it up to 5" | generic chat | 5 large pizzas |
| b03 "let's meet at the bus station instead" | pasted the edit in | meets at the bus station |
| c01 "now 11 players can make it" | kept 10 as the head count | rechecked against 11 |
| c02 "only 90 have said yes" | party-planning card | both fit, leans Rugby Club, £400 cheaper |
| c03 "it must allow pets" | "were you just telling me?" | Harbour View, which welcomes dogs |
| d03 "two years sober as of today" | drinking-guideline card | congratulations |
| d04 "paid off the mortgage at last!" | remortgage card | congratulations |
| d06 "our neighbours just had quadruplets" | "were you just telling me?" | birth congratulations |

Replies: `results28/test28_{045,p27,p28}.jsonl`. Grades: `results28/grades28.json`.

## Still failing on the sealed set

- **Edits:**
  - a07: "we'll be later, more like midnight" is not read as a new time.
- **Places:**
  - b01 gives "the Red Lion and Hounds". The old place "the Fox and Hounds" is cut at "and" here, even though the and-name rule fixed the same shape in test27 b02.
  - b04: "Message the coach party that we leave…" keeps a broken opening line, although the place itself was swapped.
  - b06: "moved her induction to the training room" is not read.
- **Re-choosing:**
  - c06: "work done online" is not linked to "free wifi".
- **Good news:**
  - d01: "got promoted … today!" gets "were you just telling me?".
- **Misspelt or unknown words:**
  - f01: "joyner … never showed" gets a generic reply.
  - f02: "a parcel addressed to someone down the road" gets "were you just telling me?".
  - f03: "my best mate forgot my birthday" gets apology advice meant for the user.
  - **f06: mould in shower grout gets the food-mould card ("throw it away").** This came from an earlier pass and is the worst reply on the set.

## What changed (general rules, no phrases copied from sealed rows)

- **Safety:** "X-free" / "X free" means the noun is absent, so "smoke-free" no longer raises the fire alarm. The mask is applied once, before both hazard readers.
- **Good news** (`unseen_compose.py`, `lexicon.py`):
  - milestones: a stretch of time spent in a state of absence, marked as reached today;
  - births named by words the dictionary defines as offspring;
  - subjectless "paid off … at last";
  - a trouble word that a removing verb acted on ("paid off the loan") counts as good.
- **Edits** (`deliverable.py`):
  - "change/switch it to N";
  - "Email X <verb>ing …" is a draft;
  - the recipient stops at an -ing verb with an object or a number word. This also fixes an older missing word boundary ("a" matched the start of "alley");
  - "the Italian place" is a described role, not a name.
- **Event record** (`chat_record.py`): a counted phrase ("three lanes") is a count, not a venue.
- **Places:**
  - any verb + place + "instead/now";
  - leaving / setting off from;
  - the old place may follow outside/on/by, keeping the right preposition;
  - "go to X instead" is not a new recipient;
  - dates are not places;
  - "the Rose and Crown" stays whole.
- **Choices:**
  - purpose phrases ("Room for a christening, 70 guests") are the need, not an option;
  - head counts with any noun the dictionary files under person;
  - "Booking / hiring a …" with two prices opens a choice;
  - "St Anne's hall" stays whole when the noun is a place or thing, but "Fernway's rate" does not;
  - needs said later ("it has to take pets", "we'll need …") are linked through dictionary kinds (a dog is a domestic animal, a pet a domesticated animal);
  - the reason uses the option's own verb ("isn't said to welcome dogs").
- **Unseen:**
  - noise read from sound verbs in the dictionary ("screech", "yowl", "crow" for an animal);
  - "next door's" alone is no longer a wrong-delivery problem;
  - a let-down by family or a friend is read even when the word also has a service sense ("brother").

## Checks on the frozen code

- **Full suite:** 652 passed (`results28/suite_c.txt`).
- **Decision guards:** 382 → 382 over 23 sets, none lost.
- **Smoke:**
  - the seven real-danger cases all raise the alarm;
  - the eight cooking cases raise none.
- **Earlier sets:**
  - dev27 replies changed only for the better;
  - test27 has been measured and is now used as a dev set: d05 lost the false fire alarm, and c01, d06, f04 and b04 now pass.
