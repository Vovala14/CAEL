# CAEL 0.4.6 combined candidate: checkpoints

The integration branch `integ/046-merge` starts from Sol `9dcc721`. Claude's Passes 27–29 were brought over commit by commit with three-way merges, and the overlapping behaviour was resolved by hand. Neither original was changed.

## How to run any build

The run is CPU only, non-neural and offline. Type turns on stdin; `quit` ends the session.

```powershell
cd <worktree>
$env:CAEL_WEB_SEARCH='0'; $env:CAEL_ONLINE='0'; $env:PYTHONUTF8='1'
python -X utf8 -m cael_unified
```

For a scripted multi-turn run, one process per chat: `python -X utf8 research\everyday_chat\run_cli.py CASES.json OUT.jsonl <worktree>`. CASES is a JSON list of `{"id", "turns": [...]}`.

## C1: first combined candidate

**Frozen worktree for Dot:** `C:\Users\vlavrik\PycharmProjects\CAEL_046_dot_c1`. It is the detached commit given in the commit message that adds this file, and it is not developed further.

**The two originals, kept for the three-way comparison:**

| build | worktree | commit |
|---|---|---|
| Sol | `C:\Users\vlavrik\.codex\worktrees\cael-astra-once-20261215\CAEL_046_claude` | `9dcc721` (untouched) |
| Claude | `C:\Users\vlavrik\PycharmProjects\CAEL_046_claude` | branch `claude/decision-handoff` at `b5c9eb4` (Pass 29; code `00dee37`) |

### What C1 combines

- **Kept from Sol:**
  - its tracking of corrections, drafts, schedules and constraints;
  - expense and quantity binding;
  - the local decision contract;
  - checked-answer receipts;
  - the more conservative electrical-hazard wording (leave the controls alone, keep a smoked device out of use).
- **Brought over from Claude:** reading unseen words and good news, place, time and count edits to drafts, re-choosing after a change, household problems, and misspelt person words.

### Overlaps resolved in the merge

- **Count edits:** a counted edit ("three lanes") is the draft reviser's job, not an event field. Sol's day-and-time edit is kept beside it.
- **"Counted" is not a feature:** a counted noun ("we need 9 children") and a price unit ("$5 per child") are not features an option must have.
- **Untitled drafts:** when a message or invite has no event title, a correction goes to the message reviser instead of the event template. The template had produced "a reminder that our meeting is …" and "invited to our meeting".
- **Non-schedule corrections:** "Make it 25 minutes" and "change that to 30" are left to the message reviser instead of getting "What detail should I change?".
- **Per-rate budgets:**
  - a per-month or per-night budget against per-month or per-night prices needs no "How many months should I use?" question;
  - a bare price beside one per period shares that period;
  - a bare price beside "$46 flat" stays flat;
  - "$55 per month" is shown without "÷ 1".
- **Per-session plans:** "30 minutes a session" over a 4-day week is a per-session length, not one time budget to split into steps.
- **Statements stay statements:** "that I'm running 15 minutes late" stays a statement; only a bare "booking a table…" phrase becomes "I'm writing to book…".

### Internal regressions (for debugging only, not proof of chat quality)

- **Suite:** 1037 passed. This is both lines' tests together.
- **Decision guards:** 373 of 382, against Claude Pass 28 at 382 and Sol at 351. Of the 9 misses:
  - 7 are Sol's deliberate safety wording;
  - 2 pick the cheaper of two fitting options where the guard wants "tied".
- **Everyday sets** (test27–29, dev19–29, smoke): the same replies as Claude Pass 29 except three, two of them better.

### Known weak spots (my own sets, not Dot's)

- Count changes with no edit verb ("numbers have gone up to 46").
- A place swap given as a bare imperative ("pick me up from …").
- Re-choosing when the new head count is a bare "so 7" or "just 6 now".
- A later need joined to a feature only through world knowledge (outdoor space → garden, video calls → broadband).
- Good news about others' births ("had twins") and "debt free after N years".
- Post for a previous occupant.
