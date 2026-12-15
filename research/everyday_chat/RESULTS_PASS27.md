# Pass 27: edits, venue swaps, re-choosing, good news, misspelt words

Measured code: `831141d` (local commit, not pushed), on top of Pass 26 `49b5741`.
The architecture is unchanged: non-neural, CPU only.

## Sealed set

`research/everyday_chat/test27_cases.json`, sha256 `333f1624…` (`test27.sha256`).
It has 32 new chats across the five failure kinds Pass 21 listed:

- a01–a08: edits;
- b01–b06: place swaps;
- c01–c06: re-choosing;
- d01–d06: good news;
- f01–f06: misspelt or unknown words.

The set was written before the code was frozen and was not used for tuning. Each version ran it once through the real CLI, offline (`CAEL_WEB_SEARCH=0`, `CAEL_ONLINE=0`). Grading was by hand against each row's `done` line.

| version | useful replies |
|---|---|
| 0.4.5 | 1 / 32 |
| Pass 26 (`49b5741`) | 14 / 32 |
| **Pass 27 (`831141d`)** | **19 / 32** |

Pass 27 gained five rows over Pass 26 and lost none:

| row | Pass 26 | Pass 27 |
|---|---|---|
| a03 "6 doesn't work, make it 7" | pasted the edit into the message | session moved to 7pm |
| a04 "can we go up to 55" | generic chat | order is now 55 sandwiches |
| a05 "drop that to 150" | "Tell me more about that." | 150 flyers |
| b01 "rehearsal's been moved to the school library" | kept the church hall and pasted the edit in | school library |
| f01 "the electrisian didnt show up" | asked how old "it" was | no-show tradesperson advice |

Replies: `results27/test27_{045,p26,p27}.jsonl`. Grades: `results27/grades27.json`.

## Still failing on the sealed set

- **Edits:**
  - a01: "change that to ten, my cousins are joining" is not read as a new count.
- **Places:**
  - b02: "the Rose and Crown is shut…, let's go to the Bell instead" names the Bell as the recipient and makes "Bell and Crown". This is wrong.
  - b04: "we're setting off from the bridge now" is not read.
  - b06: "we've had to switch to the town hall" is not read.
- **Re-choosing:**
  - c01, c02: a head count that changes without "Which?" in the first turn is not taken as a choice.
  - c02 asks again about the 90 guests although 75 is newer.
  - c04: a need added in a later turn ("we'll need parking") gets an off-topic reply.
- **Good news:**
  - d04: "had twins" is not read as good news.
  - d06: "cleared my student loan at last" gets the snapping card.
  - **d05: "one year smoke free today" gets the fire-emergency reply.** This was already wrong in Pass 26 and is a false alarm worth fixing first.
- **Misspelt or unknown words:**
  - f03: "my boyfreind forgot our anniversery" gets apology advice meant for the user.
  - f04: neighbour's cat yowling gives "couldn't produce a reliable sendable text".
  - f06: mould gets a one-line explanation and a question, not the steps.

## What changed (general rules, no phrases copied from sealed rows)

- **Edits** (`deliverable.py`):
  - number words up to ninety;
  - a "new number" frame ("make it / can we go up to / drop that to / let's say / , say …");
  - "X is out / no good / doesn't work" replaces the matching old value, clock times included;
  - parts of an edit that carried a swap no longer add stray facts.
- **Places:**
  - moved / changed / switched / relocated / going "to" a noun phrase;
  - possessive and capitalised place names;
  - prepositions stay out of the place.
- **Recipients:** the noun phrase stops at an -ing verb with an object ("the bakery ordering 20 cupcakes" → "I'm writing to order 20 cupcakes…").
- **Choices** (`chat_record.py`):
  - head counts ("only 55 can make it") update the seats;
  - a limit changed in a later turn makes the choice the task again;
  - quiet and lighter preferences;
  - features matched through dictionary compounds ("swimming pool");
  - access words ("step-free", "wheelchair access") stay whole.
- **Good news** (`unseen_compose.py`):
  - achievement read from dictionary verb glosses;
  - someone close's news ("my son…", "my daughter…") is congratulated as theirs.
- **Unknown and misspelt words:**
  - spelling prefers candidates with a dictionary meaning;
  - composed advice for post sent to the wrong person, no-show trades, barking, and someone letting the user down;
  - a composed reply wins when the card reply never names the thing asked about.

## Checks on the frozen code

- **Full suite:** 652 passed (`results27/suite_c.txt`).
- **Decision guards:** 382 → 382 over 23 sets, none lost.
- **Smoke:**
  - the eight cooking cases raise no alarm;
  - the seven real-danger cases all do.
- **Unseen sealed sets test26 and dev19:** no reply changed against Pass 26.
- **Earlier everyday sets test20 and test21:** the replies that changed are better. These are h01, h03, h04, h08, k03, k04, k05, u02, u04, u05 and u06.
