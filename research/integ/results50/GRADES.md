# dev50 (author-written debug chats, 24 three-turn) — hand graded, real CLI, offline

Not a release score: Claude wrote these chats while fixing, so they are debugging evidence only. They were written
before any Pass 50 code change, with shapes dev49 did not have (pronoun removals, restore, day shifts, person swaps,
job hours, time windows, deadlines vs availability, packs, metered usage, discounts, head-count drops and splits,
meal/revision/trip plans with day edits, pay-back and break-even sums, acknowledgements that must not redo the task).

| build | fully right (every turn) |
|---|---|
| P49 463a749 | about 2-3 / 24 (dev50_p49.txt) |
| P50 (this commit) | 23 / 24 on the final run (dev50_p50.txt) |

Graded weak on the final run:
- e19 t2: after "I'll train at 8am" the reply says both gyms fit and leans to Flex on price (£8 less) — right
  conclusion, but it stays a "tie" reply rather than a pick (kept: the decision_handoff guards expect tie wording
  when no preference is stated).
- e04 t3 "why not Amy?": Amy is the pick (tied with Beth at £35); the reply says so with the working but doesn't
  mention the tie again.

P51 (C8): 23 / 24. Same replies as P50 except e19 t2, which no longer repeats the closing times and gives the same answer.
