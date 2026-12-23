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

## Runnable copy of the Sol original

Sol's own checkout stops with "Model bundle missing", so it is left untouched. The same commit, `9dcc721`, is frozen at `C:\Users\vlavrik\PycharmProjects\CAEL_046_dot_sol` with the shared models; use that copy for comparisons.

## C2: second combined candidate

**Frozen worktree for Dot:** `C:\Users\vlavrik\PycharmProjects\CAEL_046_dot_c2` at `b36882d`. It holds Pass 30 and Pass 31 on top of C1. The run command is the same as above.

**New in C2:**
- **Calculations read by units** (`rate_chain.py`): rates chained across quantities, bill splits with a tip and a prepayment, recipe scaling and the most a short ingredient allows, and totals over contract terms. Each answer is exact or not given.
- **Draft edits:**
  - a restated count ("4 nights"), a bare new number ("gone up to 46") and an echoed place ("pick me up from …") each replace the old value;
  - "actually at the Crown" swaps the venue;
  - "go back to the note …" and "so it says half 11" edit the earlier draft after a side question, and the side question itself is answered, not applied to the draft.
- **Choices:**
  - "…, so 7" and "just 6 now" are new head counts;
  - a need said later ("we need outdoor space") picks the one option said to have a matching feature, conditionally.
- **Unseen words and news:** misspelt trades in the doer's place, no-shows, post for others or former occupants, mould on hard cheese, twins, "debt free after 6 years", and milestone birthdays.

**Checks:**
- **Suite:** 1037 passed.
- **Guards:** 374 of 382.
- **Sealed fresh sets** (first runs, my grading):

| set | Sol | Claude P29 | C1 | latest pass |
|---|---|---|---|---|
| test30 | 11/24 | 10/24 | 11/24 | P30: 11/24 |
| test31 | 3/24 | 6/24 | 6/24 | P31: 11/24 |

**Not ready for a blind test:** C2 is still below the 12-of-18 screen on my own fresh sets.

## C3: third combined candidate

**Frozen worktree for Dot:** `C:\Users\vlavrik\PycharmProjects\CAEL_046_dot_c3` at `2a0a26d` (detached, models junction to `CAEL_046_claude\models`). It holds Passes 32 to 36 on top of C2. The run command is the same as above:

```powershell
cd C:\Users\vlavrik\PycharmProjects\CAEL_046_dot_c3; $env:CAEL_WEB_SEARCH='0'; $env:CAEL_ONLINE='0'; $env:PYTHONUTF8='1'; python -X utf8 -m cael_unified
```

The previous independently testable builds stay in place for comparison:
- C2 at `CAEL_046_dot_c2` (`b36882d`);
- Sol original at `CAEL_046_dot_sol` (`9dcc721`);
- Claude original at `CAEL_046_claude` (`b5c9eb4`).

**New in C3:**
- **Sums:**
  - per-item against flat prices ("£12 a walk, 5 walks a week" vs "£55 a week flat");
  - hourly × hours against a flat job price;
  - totals over a contract term with upfront, joining and exit fees, over the user's own horizon ("we might move in 6 months");
  - monthly against yearly savings;
  - "each way" return trips;
  - unit steps the user didn't say (ml/litres, g/kg, days a week), said as assumptions;
  - count and cost asked together;
  - re-splits ("just 3 now", "2 more joining").
- **Choices with a deadline:** "the 8:05 gets in at 10:40 … I need to be there by 11", "my shift starts at 9:30", "a meeting at 11".
- **Rotas:** a rota for N people and tasks; "X is away the first week" shares that week; people added.
- **Drafts:**
  - reminders, notices and flyers are written forms;
  - "asking him to fix …" stays a request;
  - "say that too" points back;
  - "go back to the message …" after a side question edits the last draft;
  - day lists replace day lists;
  - a turned-down value ("Monday's no good") is the old one;
  - "Monday morning" → "Wednesday afternoon" replaces the whole value;
  - welcome messages say welcome;
  - a safety card no longer replaces a message the user is writing.
- **News and feelings:**
  - job loss is never congratulated ("made X" is a step up only for a role noun);
  - pet deaths include "had to have our dog put down";
  - loneliness gets support, not a quip;
  - milestones still to come;
  - serious diagnoses for self or someone close;
  - burnout;
  - paid work not done, and deposits taken then silence.

**Checks:**
- **Suite:** 1037 passed.
- **Guards:** 374 of 382 (the 8 misses are Sol's deliberate electrical-safety wording and 2 tie picks).
- **Sealed fresh sets** (first runs, graded by hand, whole task completed):

| set | Sol | Claude P29 | C2 | latest pass |
|---|---|---|---|---|
| test33 | 10/24 | 10/24 | 12/24 | P33: 12/24 |
| test34 | 6/24 | 6/24 | 7/24 | P34: 9/24 |
| test35 | 3/24 | 4/24 | 6/24 | P35: 11/24 |
| test36 | 4/24 | 4/24 | 5/24 | P36 = C3: 9/24 |

**Still failing (recurring kinds):**
- side questions that need facts CAEL doesn't hold offline;
- condolence and sympathy cards;
- news about other people's pregnancies and hospital stays;
- reasons given with a correction ("he has football") copied into drafts;
- tone of bad-news posts;
- plans that ignore the user's own constraints (subjects, evenings only, a vegan guest);
- feature choices that need a link the words don't share ("friends staying over" → pull-out bed);
- returns when the wrong item was sent.

**Not ready for a blind test:** C3 is still well below the 12-of-18 screen on my own fresh sets.


## C4: fourth combined candidate (ready for Dot)

**Frozen worktree for Dot:** `C:\Users\vlavrik\PycharmProjects\CAEL_046_dot_c4` at `b917f7f` (detached, models junction to `CAEL_046_claude\models`). It holds Passes 37 to 40 on top of C3. Run it with the usual command:

```powershell
cd C:\Users\vlavrik\PycharmProjects\CAEL_046_dot_c4; $env:CAEL_WEB_SEARCH='0'; $env:CAEL_ONLINE='0'; $env:PYTHONUTF8='1'; python -X utf8 -m cael_unified
```

The CLI takes a prompt as an argument or reads turns interactively; `--json` prints the route of each reply.
Comparison builds stay runnable: C3 `CAEL_046_dot_c3` (`2a0a26d`), C2 `CAEL_046_dot_c2` (`b36882d`),
Sol original `CAEL_046_dot_sol` (`9dcc721`), Claude original `CAEL_046_claude` (`b5c9eb4`).

**New in C4:**
- **Cards:** sympathy and condolence (says sorry for the loss, never reports it back), get-well, thank-you for a
  year's care, leaving and retirement, wedding, engagement, new baby, and achievements (graduating, passing a
  test, a promotion, a move); congratulations on a life event never say "you've worked hard for this".
- **Drafts:**
  - a bad-news post opens "Just a heads-up:", not "I'm happy to share";
  - the writer's reason becomes its own sentence ("I moved out 6 weeks ago. Could I ask for my deposit back?");
  - a reason given with a correction ("Thursday's out, he has football") isn't put in the message;
  - a letter "about" a problem to a landlord, agent or council asks for it to be fixed;
  - "more formal" spells out contractions;
  - "my daughter" stays the third party in a note to the school;
  - "for Jo and Sam" greets both;
  - a reply with no greeting or sign-off no longer counts as the draft.
- **Sums:**
  - prices with how often ("every weekday / workday / school day");
  - amounts per thing ("each panel needs 0.5 litres", "each cup is 120g") and container sizes ("a 2.5 litre tin is £19");
  - lump sums "in one go / outright";
  - yearly cost of options priced per visit ("£8 a visit every 4 weeks") against monthly or yearly prices;
  - the user's horizon however it is said ("we're moving in 4 months", "leaving the area in 5 months"), applied to every option, with exit fees.
- **Choices:**
  - deadlines from "the wedding starts at 1" and "we have to check in by 1pm";
  - times given with am/pm;
  - "I need X and only Pulse is" picks Pulse and says what the cheaper one costs.
- **News:**
  - other people's pregnancies (including "my best mate's wife");
  - someone taken into hospital (a stroke line when it is a stroke);
  - broken nights with a baby.
- **Consumer problems:**
  - faulty within 30 days or 6 months: the contract is with the shop, not the manufacturer;
  - a wrong item sent;
  - a refund still missing;
  - a deposit taken while the start keeps being put off;
  - misspelt trades ("gardner", "rofer", "bilder", "decorater").

**Checks:**
- **Suite:** 1037 passed.
- **Guards:** 374 of 382.
- **C4 copy:** gives the same replies as P40 on all 24 test40 rows.
- **Sealed fresh sets** (each written and sha256-sealed before any build ran on it, run once, graded by hand, whole task completed):

| set | Sol | C2 | C3 | latest pass |
|---|---|---|---|---|
| test37 | 3/24 | 4/24 | 10/24 | P37: 13/24 |
| test38 | 4/24 | 5/24 | 10/24 | P38: 15/24 |
| test39 | 6/24 | – | 12/24 | P39: 19/24 |
| test40 | 3/24 | – | 8/24 | **P40 = C4: 18/24, no major failures** |

- **Major failures in the older builds:**
  - Sol and C3 report a death back ("Your mum passed away. Thanks");
  - C3 costs a contract over its full term when the user is leaving sooner.
- Grades are in `research/integ/results37..40/GRADES.md`.

**Still failing in C4 (recurring kinds):**
- side questions that need facts CAEL doesn't hold offline (marinating times, dentist visits, tyre claims) — the draft resumes correctly after them;
- a flyer asked for alongside a side question;
- per-visit prices with a count per week ("£15 a basket, 2 baskets a week");
- the sole-option choice when the need isn't said with "need" ("we're bringing the dog and Ivy is the only one that allows dogs");
- re-splits worded "one person paid separately";
- some appliance complaints get small talk ("the shower keeps going cold").

**Status:** C4 clears my own release screen on its sealed first run (18/24 = 75%, at least 12/18), with green suite and guards and no major correctness or safety failures. It's ready for Dot's independent test; only Dot's result counts.

## C5 — 67f0b09 (Pass 43), frozen 2026-12-19

Worktree: `C:\Users\vlavrik\PycharmProjects\CAEL_046_dot_c5` (detached at `67f0b09`, `models` is a junction to
`CAEL_046_claude\models`; remove it with `rmdir`, never `git worktree remove`).

```powershell
cd C:\Users\vlavrik\PycharmProjects\CAEL_046_dot_c5; $env:CAEL_WEB_SEARCH='0'; $env:CAEL_ONLINE='0'; $env:PYTHONUTF8='1'; python -X utf8 -m cael_unified
```

Comparison builds: C4 `CAEL_046_dot_c4` (`b917f7f`), C3, C2, Sol and Claude originals as listed above.

**New since C4 (passes 41-43):** one shared record of the current request (`cael_unified/request_state.py`)
used by drafts, plans, comparisons and explanations: the deliverable, facts, hard limits, preferences and which
thread a follow-up belongs to. Before a reply goes out it is checked: does it deliver the thing asked for, repeat
a replaced detail, break a hard limit, compare unlike units, or carry instructions meant for CAEL into the text?
If it fails, a reply built from the record replaces it.
- **Corrections:** "Friday, not Thursday", "£6 not £5", "6 weeks not a month", "Mr, not Mrs", "two more
  are coming", "one person dropped out"; only the fact being replaced changes.
- **Choices:**
  - options are put on the same footing first (per hour × hours, per child × children, per visit × visits a
    year, monthly + delivery, admin/booking fees, day hire × days);
  - an option that lacks something the user needs or brings ("no pets", "only weekends", "fully booked") is
    ruled out;
  - a preference between options that both fit decides it, and the reply says what it costs extra.
- **Sums across turns:** "plus £6 delivery", "plus 10% service", "X pays £9, split the rest between the other 4".
- **Plans:** meals respect the diet and the kitchen ("vegan, only a microwave"); a wheelchair user gets a
  low-walking, step-free day.
- **Drafts:** "suggesting we…" becomes a suggestion; "and asking…" becomes a question; profiles read like bios.
- **Side questions** in the middle of a task are answered on their own, without reworking the task.

Author-run sealed sets, first run only (debugging evidence, not a release decision):
test41 C4 4 / P41 12 of 24; test42 C4 4 / P42 14 of 24; test43 C4 4 / P43 13 of 24.
Known weak spots: costs named in unusual ways (a "permit fee"), per-use prices × frequency against a monthly
card, "much prefer X's style", side questions offline (no web), multi-day plans for topics without a template,
"can't do stairs".

## C6 — 044de37 (Pass 46), frozen 2026-12-20

Worktree: `C:\Users\vlavrik\PycharmProjects\CAEL_046_dot_c6` (detached at `044de37`, `models` is a junction to
`CAEL_046_claude\models`; remove it with `rmdir`, never `git worktree remove`).

```powershell
cd C:\Users\vlavrik\PycharmProjects\CAEL_046_dot_c6; $env:CAEL_WEB_SEARCH='0'; $env:CAEL_ONLINE='0'; $env:PYTHONUTF8='1'; python -X utf8 -m cael_unified
```

Comparison builds: C5 `CAEL_046_dot_c5` (`67f0b09`), C4 `CAEL_046_dot_c4` (`b917f7f`), and the earlier ones above.

**New since C5 (passes 44-46)**, all through the shared request record:
- **Costs on one footing:**
  - fees by any name ("permit fee", "security fee", "booking fee");
  - per-use prices × how often ("every 2 weeks", "twice a week") against monthly or yearly passes;
  - "£150 a term of 12 weeks";
  - "both are 24 months";
  - exit fees: left out when you stay the whole term, applied over the months you keep it when you're moving.
- **Choices:**
  - limit changes ("limit is now £450", "budget's been raised to");
  - preferences that decide between options that both fit ("we really prefer Ann's menu", "X is our favourite");
  - needs implied by your plans (driving → parking; wheelchair or no stairs → step-free).
- **Running sums:**
  - a total told for a group is acknowledged with the share ("£90 for 5 of us");
  - "one more friend is coming";
  - "our team of 5";
  - payer turns ("Kim's only coming one way so she's paying £10, split the rest…").
- **Drafts:**
  - "postponed to Thursday" replaces "cancelled tonight" without leaving "tonight";
  - role recipients aren't greeted as names ("the piano teacher", "WhatsApp group");
  - "pick him up" isn't a choice;
  - "and say X" is never pasted into the text;
  - bios ("Sam, nurse", "moved here in 2015").
- **Plans:**
  - several subjects with the weakest one first;
  - "can't do stairs/hills", walking sticks and crutches;
  - packed lunches with no cooking and, with no fridge, nothing perishable;
  - "work week" = Monday to Friday;
  - a plan over days always lays the days out.
- **Side questions:** answered on their own when the in-chat reply gives nothing; "what can I cook with X?".

Author-run sealed sets, first run only (debugging evidence, not a release decision):
test44 C5 9 / P44 13; test45 C5 8 / P45 16; test46 C5 12 / P46 19 of 24.
Known weak spots (majors in test46):
- "we can go to £200" read as a price;
- "the kids loved X" as a preference;
- animal breeds ("spaniel");
- options named "lessons with Riff";
- side questions offline outside the built-in topics.

## Pass 49 (task record for multi-turn completion)
Fresh independent P48 result: 36 turns, no runtime errors, 0/18 chats fully solved.
Root causes traced (state / solver / reply):
- state: fees, horizon, frequency, needs, capacity, days and opening times were not kept per option across turns; budget phrases ("I can go to $650", "the money, it's $650") were read as options or missed; "both charge £100 to leave early" became an option;
- solver: follow-ups ("make that 5 days", "Riverbend raised its price to $70", "why not Hall A?") reached chat paths that re-answered from the first turn or asked for facts already given; units (gallon/litre, week/month/year) mixed;
- reply: a correct internal pick was hidden behind a reply that skipped the working, the excluded option's reason, or kept a superseded value; draft edits changed the wrong slot or appended removals; plans ignored day ranges and "not Friday";
- a crash inside request_state.select was swallowed (raw answer returned).
Changes: offer_solver.py (one record per chat: options with price/per/fees/extras/capacity/access/days/hours, user cap/needs/heads/horizon/frequency, removals, gone options; recompute on every turn; deferral when a needed fact is missing and changes the result); request_state._offer_choice / _draft_edit_choice / _plan_choice completion checks; draft_ops.py edit ops; day_plan.py; rate_chain unit conversions.
Checks: suite 1062; guards 375 = P48, none lost; dev49 P48 ~0 → P49 24/24 (author-written, debug only).

## Pass 50 (fresh shapes: edits, job facts, plans, pay-back)
dev50 (24 fresh three-turn author chats, written before any change) showed P49 at about 2-3/24: dev49's 24/24 was fitted to its own shapes.
Root causes traced:
- state: job facts were not kept (hours a job takes, "can only stay till 10", "can't come until next Monday" vs "done by Friday", N-wash packs, metered kWh/m³ usage, % discount codes, "every 6 weeks", "we're usually 8", "seven dropped out", split per head); a budget sentence became an option ("my budget for a sofa"); "£5 each and we're…" read "and" as the billing unit; "staying here a year" not read as how long;
- solver: an explanation follow-up called `_agrees_with_record`, which did not exist, so the whole check crashed silently on every "why/explain" turn (latent since P49); a reply naming the right pick was still overruled; options when nothing fits were never offered;
- reply/draft: pronoun removals ("take that out"), restore ("put it back"), day shifts, person swaps ("Priya until the 26th, then Tom"), restatements, reported clauses ("mum says…") taken as edits, acknowledgements ("that's fine thanks", "we good?") redoing the task; meal plans broke the diet and days; study plans ignored per-day hours and added subjects; trips ignored a car and a bad ankle; no pay-back/break-even sums.
Changes: offer_solver.py (job facts, windows, deadlines, packs, metered usage, discounts, frequencies, head changes, split, free options, fee questions, options when nothing fits, twin options merged); request_state (`_agrees_with_record` defined, agreeing reply stands, payback route, questions-to-ask, meal-plan check on named days); draft_ops.py (ack, report, pronoun remove, restore, shift, swap, person, restate); deliverable (ack, kin greetings, recipient pronoun, booked option greeted without the trade word); day_plan/plan_layout (diet words, time cap, free day, negated dish, per-day hours, fixed subject, low walking, car); payback.py (new: fuel pay-back, fixed vs metered, break-even usage); chat_record opening hours not called arrival.
Checks: suite 1086 (1062 + 24 new in tests/test_task_state_p50.py); guards 375 = P49, none lost; everyday sets vs P49 only benign (random quiz names, trip tail wording, "Hi the dentist" → "Hi"); dev50 P49 ~2-3 → P50 23/24 (author-written, debug only).

## C7 — 779a8a5 (Pass 50), frozen 2026-12-21

Worktree: `C:\Users\vlavrik\PycharmProjects\CAEL_046_dot_c7` (detached at `779a8a5`; `models` is a junction to
`CAEL_046_claude\models`; remove it with `rmdir`, never `git worktree remove`). Code is identical to `90731be`
(that commit only adds dev49 results).

```powershell
cd C:\Users\vlavrik\PycharmProjects\CAEL_046_dot_c7; $env:CAEL_WEB_SEARCH='0'; $env:CAEL_ONLINE='0'; $env:PYTHONUTF8='1'; python -X utf8 -m cael_unified
```

Comparison builds: C6 `CAEL_046_dot_c6` (`044de37`), C5 `CAEL_046_dot_c5` (`67f0b09`) and the earlier ones above.

**New since C6 (passes 47-50):** the shared task record (Pass 49), facts checked before asking, recomputing after
changes, and a completion check tied to the record; Pass 50 fresh-shape fixes (job hours and "can only stay
until", deadlines vs availability, packs and metered prices, people counts, free options with conditions,
"what are our options", draft edits remove/restore/shift/swap/relay, named-day meal plans, per-day study hours,
pay-back sums in `payback.py`).

Checks at freeze: suite 1086 passed; guards 375 (none lost vs P49); everyday diff vs P49 benign; dev49 24/24 and
dev50 23/24 (author-written, debugging only). Gate unchanged: Dot's fresh independent 18-chat test, 12/18 fully
completed, before Vova's blind test.

Known weak spots: e19 tie reply after "I'll train at 8"; e12 options listed by cost, not by smallest change;
smoke at freeze: opening hours given as "open 6am to 10pm" against "I train at 11pm" are not read (picks the
cheaper gym), and "Why?" repeats the choice instead of explaining it.

## Pass 51 (opening hours)
Root cause of the C7 smoke miss: the choice solver read when a place opens but never when it closes. It now reads
opening hours in any common form, checks them against when the user goes, and updates them from later turns.
chat_record reads a bare "8am-6pm" as opening hours, not as an arrival time. "Neither option meets the :" now names the limit.
Options priced per any shared unit (a swim, a game) compare by rate.

Checks: suite 1096 (1086 + 10 in tests/test_task_state_p51.py); guards 375 of 421 = P50, none lost (a first run lost G19,
"now open until midnight"; fixed, then everything was rerun); dev49 24/24, dev50 23/24; everyday sets vs P50: only
date-dependent plan lengths and random quiz names. No blind or fresh sealed test of this build.

## C8 - Pass 51, frozen 2026-12-23, published as "CAEL 0.4.6 preview"

Worktree: `C:\Users\vlavrik\PycharmProjects\CAEL_046_dot_c8`, detached at the commit tagged `v0.4.6-preview`; `models` is a
junction to `CAEL_046_claude\models` (remove it with `rmdir`, never `git worktree remove`).

```powershell
cd C:\Users\vlavrik\PycharmProjects\CAEL_046_dot_c8; $env:CAEL_WEB_SEARCH='0'; $env:CAEL_ONLINE='0'; $env:PYTHONUTF8='1'; python -X utf8 -m cael_unified
```

Gate for the normal release is unchanged: Dot's fresh independent 18-chat test, 12/18 fully completed, then Vova's blind test.
