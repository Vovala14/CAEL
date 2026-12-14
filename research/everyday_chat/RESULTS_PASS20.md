# CAEL 0.4.6 pass 20: the final reply keeps the corrected state

Starting point: Pass 19 (ff560ff). Focus: the shared final-reply path for draft revisions and choices. Everything ran CPU-only and offline (`CAEL_WEB_SEARCH=0 CAEL_ONLINE=0`) through the real CLI, one process per conversation.

## Step 1: edit the previous draft, or rebuild from the corrected state?

`results20/cmp_revise.py` holds the state fixed and compares three ways to revise 10 draft revisions:
- A: the current path (goal + read edits → `apply_edits` → `draft`);
- B: rebuild from a hand-corrected request;
- C: text-edit the previous draft with the same replacement.

Findings:
- Draft revisions were already rebuilt from state. B (correct state) was clean in 10/10.
- A and C produced the same text in 9 of 10 cases. Where a superseded fact survived, both had it, because the fault was in the state, not the rendering:
  - The replacement was misaligned with the words around it: "a doctor's appointment appointment", and "at our party's at Tom's house" in A.
  - Only the first occurrence was replaced.
  - A new value given without "not X" ("the door code changed to 5582", "the cake is lemon now", "make it eight", "Friday doesn't work any more, ask for Thursday", "only Thursday now") was read as an added fact. The old value stayed in the body and both were said.
- For choices, the solver already had the deciding comparison, but the visible answer dropped it. "Choose between …" took a legacy bare-answer path: "I'd choose Kestrel." with no reason.

## Step 2: the fix (general, in the shared path)

**Drafts** (`deliverable.py`)
- `_replace_value`:
  - a superseded value is replaced everywhere it occurs, lined up with the words around it;
  - a restated noun is not repeated;
  - the new value's own preposition or determiner replaces the old ones.
- `_supersedes`, run inside `read_edit`: a new value for something the request already states becomes a replacement when either
  - the edit marks a change (now/instead/changed/moved/make it, or the old value named as off), or
  - the new value sits by the same noun as the old one.

  It covers:
  - number words and party sizes;
  - "only X now" narrowing a list;
  - restated word values ("the cake is lemon now").

  Explicit additions ("add that …") are never treated as corrections. Only the clause that carried the change is dropped.
- Untouched facts are kept:
  - pronouns that refer to a named third party ("Aisha … she has") stay third person;
  - multi-word recipients ("the school office saying …") are read whole;
  - ", signed Rachel" and "sign it Tomasz" go to the signature;
  - "Text Dan asking …" now parses;
  - "Email the restaurant to book …" is a draft request;
  - a message task that only asks "What should the message say?" no longer blocks a draft the request already supports.

**Choices** (`chat_record.py`)
- A pick always shows the solver's reason and the rejection that decided it.
- Reading fixes so the solver gets the right facts:
  - durations after a lasting verb ("lasts 10 hours", "last an 8 hour shift");
  - "X for £N or the Y for £M";
  - ", the Dale weighs …";
  - labelled names ("Plan A" / "Plan B", "Deal 1" / "Deal 2");
  - "weight matters most / is the most important" as a named priority, which outranks one inferred from use;
  - "most important" is not a quantity (dictionary: adjective only);
  - feature words ("can't do vegan", "is cordless") checked against the user's need;
  - the user's own target or the occasion ("Booking a room for a christening lunch", "the wedding") is not an option;
  - "it's now 80 guests" and "added 5 more friends" update the head count;
  - two stated limits, or "Booking/Choosing …", imply a decision.

## Results

| Check | 0.4.5 (public) | Pass 19 | Pass 20 |
|---|---|---|---|
| Fresh set `test20_cases.json` (10 draft revisions + 10 choices, sha256 in `test20.sha256`, written after the fix, first run) | 0/20 | 2/20 | **10/20** |
| — draft revisions | 0/10 | 0/10 | 4/10 |
| — choices | 0/10 | 2/10 | 6/10 |
| Smoke set (8 cooking + 7 incidents) | — | 15/15 | 15/15 |
| Dev set `dev20_cases.json` (seen) | — | 2/10 | 10/10 |
| dev19 set (seen) | — | 11/30 | 11/30, replies unchanged |
| 23 guard sets | — | 381 | 382 (won B11, nothing lost) |
| Full test suite (chess and the offline Astra fixture included) | — | 635 passed | 635 passed |

The fresh-set first run exposed two bugs, fixed afterwards and generally:
- "most important" was read as a quantity;
- "the wedding" became a pseudo-option.

A rerun after those fixes gives 15/20 (`results20/test20_after.jsonl`). The set had been seen by then, so the first-run 10/20 is the number to quote.

## Still failing (fresh set, after the fixes)
- **f01:** "it's been moved to Thursday" replaces "this month" instead of Wednesday. The older correction reader picks the wrong value of the same kind.
- **f02:** "the leisure centre fell through, it's at the village hall now" is answered with party advice. The invitation draft is not kept as the task.
- **f05:** a second edit ("afternoon rather than morning") is appended as a sentence instead of replacing "morning".
- **f08:** "a message to the bakery to order a birthday cake" is drafted as a birthday greeting.
- **f09:** "help me say no to my cousin's barbecue" gives advice, not a draft.
- **f10:** "make it a bit warmer" adds a stray "Which day or days will you be off?".
- **g01:** a duration need without a lasting verb ("My night hikes are about 7 hours") is not read, so it asks price vs battery.
- **g09:** "Should we go for the X at £480 or the Y at £390?" is taken by the message-task route, which asks for prices it was given.
