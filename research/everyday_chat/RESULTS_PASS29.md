# Pass 29: household mould, news of a step up, person-word slips, parts of a place

Measured code: `00dee37` (local commit, not pushed), on top of Pass 28 `b7b440f`.

## Sealed set

`test29_cases.json` holds 31 new chats; its sha256 `c434a4d2…` is stored in `test29.sha256`. The set was written and hashed before the code was frozen. Each build ran it once through the real CLI, offline. Grading was by hand against `done`: a chat counts only if the whole task was finished.

| build | done |
|---|---|
| 0.4.5 | 1 / 31 |
| Sol `9dcc721` | 7 / 31 |
| Pass 28 `b7b440f` | 15 / 31 |
| **Pass 29 `00dee37`** | **18 / 31** |

Pass 29 won a04 ("make it midday instead"), b02 ("the Plough and Harrow" swapped whole) and d05 ("picked to play for the county") over Pass 28. It lost none.

Grades: `results29/grades29.json`. Replies: `results29/test29_{045,sol,p28,p29}.jsonl`.

## Still failing (patterns, not phrases)

- **A count changed with no edit verb:** "numbers have gone up to 46" and "we're staying longer, 4 nights" get appended to the draft instead of replacing the old count.
- **A move where the old place follows "bring X to …":** "we've moved the rehearsal to the music room" is not applied.
- **A pick-up place said as a bare imperative:** "actually pick me up from the cinema car park" is not swapped.
- **Re-choosing after a head count or need given without a choice word:**
  - "so 7" is not read as a head count;
  - "just 6 now" gets the generic chat reply;
  - "we've got a dog so we really need outdoor space" gets the new-dog small talk;
  - "on video calls all day" is not linked to broadband.
- **Good news with no verb of success:**
  - "my best mate just had twins";
  - "finally debt free after 6 years".
- **Misspelt trade two letters away:** "plasturer".
- **Post for a previous occupant:** "letters for the bloke who lived here before" gets "couldn't produce a reliable procedure".
- **A food safety question read as etiquette:** "is it ok to cut it off" about mould on parmesan gets the "is it rude" answer.

## Checks on the frozen code

- **Full suite:** 652 passed.
- **Decision guards:** 382 → 382.
- **Smoke:** unchanged.
- **Changed replies on dev19, dev27, dev28, test27 and test28:** all better except one. dev19 p06's day count moved because the calendar date moved.
