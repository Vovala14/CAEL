# dev49 (author-written debug chats, 24 two-turn) — hand graded, real CLI, offline

Not a release score: Claude wrote these chats while fixing, so they are debugging evidence only.

| build | fully right (both turns) |
|---|---|
| P48 f13b2d5 | about 0 / 24 |
| P49 (this commit) | 24 / 24 on the final run (earlier P49 run: 19 / 24, the 5 misses fixed in general code, then rerun) |

Guards (decision_handoff sets): P48 375, P49 375, none lost.
Everyday sets vs P48: only formatting, date-drift plan lengths, random quiz names, and fixes (test27 a03, test33 a04 keeps an untouched sentence, dev42 w05, dev43 x06).
Suite: 1062 passed.
