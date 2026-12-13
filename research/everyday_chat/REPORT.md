# Pass 17: knowledge chosen by the task, every fact counted, follow-ups kept on their task

Starting point: Pass 16 packaged commit 708cc66 (newer than 9e06615; it is the build in the Pass 16 ZIP 1a11ca3e…).
Measured build: 0345eff. Same method as Pass 16: each sealed conversation went through `python -m cael_unified`, one
process per conversation, offline (`run_cli.py`), and `record_dump.py` rebuilt what each build recorded. Completion and
record accuracy are scored separately.

## Trace by stage (25 new dev conversations, `dev17_cases.json`: 12 plans, 5 explanations, 4 drafts, 4 choices)

Pass 16 completed 7 of 25. Where the other 18 failed:
- **Recognition:**
  - "map out a … plan", "what do we need to do and when", "I need to save $3,000 by October" and "plan it out"
    were not read as plans.
  - A one-line explanation edit ("make it shorter") was taken as a request to shorten a pasted message.
  - Choices worded "two gym memberships: …" or "the evening course for $300 or the online one for $120" were not
    followed up.
- **Fact updates:**
  - A value given in an earlier follow-up could not be changed later ("show me with $1,000 at 5%" … "now make it 4%").
  - "Actually make that Tuesdays and Fridays" did not replace the earlier list of days.
  - "Her name is Ms Shah, not Patel" lost the title.
  - "We've got 400 pounds to spend" was not a budget.
  - "Has a nut allergy" was not a diet.
- **Knowledge selection:**
  - Cards were picked by any shared word: clearing a garage got car repairs, training for a half marathon got rail
    travel, and a talk got shy-child advice.
  - Generic planning advice beat the topic's card when both existed.
- **Construction:**
  - Facts with no reader (a cat during a move, a shady balcony, a 5-minute speech) vanished silently.
  - A count goal ("read 18 novels by the end of the year") fell to small talk.
  - A one-activity plan (swimming) got a general walking/strength mix.

## What changed (general mechanisms, no case-specific text)

- **Card choice by the task's goal and steps (`planner.best_card`):**
  - A card is used only when its own topic signal (`needs[0]`) is in the task and its other needs are met, or the
    action is named by it.
  - Among cards that fit, one naming the thing worked on beats one naming only the action.
  - Phrasal verbs and "re-" verbs are read plainly ("sort out" → declutter, "repainting" → painting).
  - When the card was chosen for the object rather than the action, points about the card's other subjects are left
    out (decking or posts when painting a fence).
  - Planner phases and cards now come before a general answer.
- **Every fact counts (`plan_engine.situation_steps`):**
  - A fact no constraint reader used either brings its own card ("Since you have a cat: …") or is named as not built
    in, with what is missing.
  - A fact that was the reason for a change already made ("no pool access, drop swimming") is not repeated.
- **Count goals (`plan_engine.count_plan`):**
  - N things by a date gives the pace needed and check-points.
  - With the user's pace in other units ("25 pages a day"), the reply works out the most each item can be and asks the
    one missing fact (how long the items are).
  - Dates read: "end of the year", "by May", "by the end of June".
- **Event date:** the day the plan leads up to is written into the plan and kept current when changed.
- **Lengths:** "it should be about 5 minutes", "2,000 words", "a 10-minute talk".
- **Activity sessions:** a plan for one named activity varies that activity.
- **Follow-ups:**
  - Values given in an earlier follow-up are edited where they live.
  - A day list replaces a day list as one fact.
  - Name corrections keep the title.
  - "Make it shorter" stays with an explanation or plan in progress.
  - New plan recognition: map/lay/set out a plan, "what do we need to do and when", money goals, "N weeks to prepare
    …, plan it out".
- **Choices by what the user wants (`choice_features.py`):**
  - Options are read with their own descriptions, including options named only by description.
  - A wish ("I mostly want X", "I learn better with X") picks the option whose description has X and not "no X".
  - One general axis is known: in person against online.
  - A budget still rules options out first.

## Results

Dev set (`trace_plan.py`, automatic word checks): Pass 16 7/25 → Pass 17 23/25. The two misses are an expected word
("chord") absent from a usable guitar plan, and a shady balcony that is named as not built in rather than planned for.

Sealed set `test17_cases.json` (24 conversations, SHA-256 `000c143f…`, written and hashed before either build ran it;
run once per build; graded by hand against each case's "done" line, grades in `test17_grades.json`):

| | Pass 16 | Pass 17 |
|---|---|---|
| Completed end to end | 3/24 | 8/24 |
| Partly completed | 2 | 6 |
| Record held every key fact and change | 11/24 | 19/24 |

- **Completed by Pass 17 only:**
  - an 8-week piano plan after a change of days;
  - a laptop saving plan after a changed monthly amount, with the May shortfall and a question;
  - a discount example recomputed at 40% ($48);
  - two choices settled by what the user wants (unlimited data; an in-person class to meet people).
- **Partly completed:**
  - a loft clear-out (right steps, decorations kept, but weekday-only not applied);
  - decking (the brush need named but not planned around);
  - Lisbon (budget kept, trams only named);
  - the loan example recomputed at 6% without the surrounding explanation;
  - two drafts with grammar slips.

Guard sets (23): 378 → 379/421, none lost (won B22-simple-interest-revised). Smoke sets fix12s 11/11, fix13s 24/24,
fix13t 14/14. Tests: 620 passed (13 new in `tests/test_everyday_pass17.py`).

## Still wrong

- **Record right, answer not (11 sealed cases):**
  - A picnic got decluttering steps: the timed-day builder still borrows any card's points when the event has none.
  - A retirement toast got retirement-life advice: a card about the occasion, not the task.
  - Unread facts were only named (gluten-free nephew, stiff brush, rushing when nervous, trams).
- **Recognition:**
  - "lay out a cycling plan" with "only ride at weekends" was answered as small talk.
  - "Our office is relocating … what has to happen and when?" and "what to plant in a window box" were not read as
    plans.
  - A podcast count goal changed by "make it 40 episodes" got only an acknowledgement.
- **Explanations:**
  - "why we have tides" and "what is a savings account" have no offline knowledge.
  - The worked example comes back without the explanation around it.
- **Drafts:** "lead saying I'll be…" (a recipient split wrongly), "that cancelling my membership", "did really is well".
- **Choices:**
  - "unlimited data" was read as an option named "GB".
  - The job choice ("fully remote" vs "in the office 5 days") had its remote facts unread.


# Pass 16: everyday plans built from the recorded constraints

Starting point: Pass 15 final commit 8059650 (ZIP 482bbe85…, verified from a clean extraction before this pass began).
Measured build: 76653a6. Same method: every sealed conversation went through `python -m cael_unified`, one process per
conversation, offline (`run_cli.py`), and `record_dump.py` rebuilt what each build recorded. Completion and what the
record captured are scored separately.

## Trace by stage (18 new dev conversations, `dev16_cases.json`, `trace_plan.py`)

On Pass 15 all 18 failed:
- **Recognition:** 7 were never read as plans (goal statements plus "help me get organised", "what should I do and
  when", "plan it out for me", "get that down to $60").
- **Active facts:** busy days were read as new dates ("we're out on Wednesday" replaced "next week"), count changes of
  any noun but a few units were lost ("make it 10 people" for "8 friends", "15 books"), and "closer to $220" replaced
  the $60 target instead of the guessed $180.
- **Construction:**
  - A fact mentioning lunch turned a babysitting day into a weekly lunch menu.
  - "a dinner for 8 friends" became seven dinners.
  - Saving for a holiday became an itinerary.
  - A cat got a dog's routine.
  - A time window with no known shape fell back to a meeting agenda.
  - Generic planning advice beat the topic's card.
- **Final answer:** the text-level check appended a "Checked against" line even when the plan still broke the fact.

## What changed

- **One constraint record, `plan_engine.py`.** The task record (goal as edited plus every fact) is read into roles:
  - days allowed and days taken, the day's time window and finish time, working hours;
  - exclusions and things to keep, people and diets;
  - milestones ("slides by day 7"), the event's own length, helpers and a health limit;
  - travel mode, budget, a money target with its monthly amount and month, and totals against per-day limits.
- **Built from it.**
  - Phase plans are laid onto the allowed sessions: repeated over weeks for regular practice, each step once for a
    countdown, with milestones on their day.
  - Hosted events get a "before the day" list and a timed day inside the window.
  - Other days are spread around fixed points: meals the window spans, "a nap after lunch", stated times.
- **Checked on the structure, not the wording.**
  - An excluded item leaves its list or its line (and is not named again).
  - A taken day is left free; sessions sit only on allowed days.
  - Times move inside the window, and nothing is timed during working hours.
  - A missing tool is got first; a milestone is on or before its day.
  - The budget is split per person and per day.
- **Conflicts and missing facts.**
  - 3 days × 10 km against 50 km, a £5 budget for 12, or a milestone after the deadline: the reply says why and asks
    one question; no plan that breaks a limit.
  - $250 a month cannot reach $2,400 by August: the plan comes with the shortfall and one question.
  - A party with no date or numbers asks for them.
- **One-fact changes.** A busy day is a fact, not a new date. A count change of any noun replaces only that count. A
  correction with "closer to / more like" replaces the amount that was a guess.
- **Recognition and construction, general rules only** (no topic templates):
  - A request for help anchored in time is a plan; a list of priced options is not.
  - Layouts are chosen by the request sentence, not by later facts.
  - A meal for N guests is an occasion.
  - Hosting verbs mark an event; "get ready for" has a general preparation shape.
  - Card lookup uses base verbs, a small phrasal-verb dictionary and "a child" for young relatives.
  - The animal routine comes from a table of needs, with care for young and old animals.
  - Generic planning advice that names nothing of the goal is dropped for the topic's card.

## Results

- Dev set: 0/18 → 15/18 by its automatic check. The other three give the right answer but trip an exact-word check:
  "no beef", "no herbs", and "$300 a month" as the amount needed.
- Tests: 590 → 606 passed (16 new in `tests/test_everyday_pass16.py`).
- Guard sets (23): 377 → 378 of 421, none lost (won B18-surprise-missing). Smoke sets unchanged: fix12s 11/11,
  fix13s 24/24, fix13t 14/14.
  - The first Pass 16 run lost three; all were fixed in general before the commit:
    - E08/G08: week labels were lost, and "driving theory test" was read as travel time;
    - F13: the check line named the excluded foods.
- **Sealed test16** (24 unseen conversations with paraphrases and one-fact changes, written and hashed `13aaebcf…`
  before either run; each build run once via the CLI; graded by hand against each case's "done" line;
  `test16_grades.json`):

| | Pass 15 (8059650) | Pass 16 (76653a6) |
|---|---|---|
| Completed | 1/24 | 6/24 |
| Planning cases completed (22) | 0 | 5 |
| Record captured every key fact and change | 10/24 | 16/24 |

Pass 16 completed p03 (lunch for 9, vegan option), p07 (older dog around 8–5), p10 (takeaways $300→$100), p13 (the
cycling conflict, asked), p20 (the £5 budget, asked) and p22 (the draft, also done by Pass 15).

Six more were partial:
- p06: fish-free with Friday free, but only Monday–Thursday dinners.
- p09: the Roman Baths appear only in the check line, and the £300 was not read.
- p12: weekday evenings were not laid out.
- p16: the timed day uses a meal card's steps.
- p23: Monday–Sunday instead of the working week.
- p24: generic prep steps.

## One fix after the sealed run (not rescored)

The clean-extraction CLI check showed a week-by-week 5k plan ending "Kept to: only Tuesday, Thursday, Saturday" without
naming any day in the plan. Now, when a plan names no day, the allowed days are written into the plan itself; the check
line no longer claims what the structure does not show. Tests 607 passed, guard sets still 378/421 with none lost.
The sealed scores above are for 76653a6 and were not rerun.

## What is still wrong (seen in the sealed run, not patched)

- **The record is now ahead of construction.** 16 conversations were recorded correctly but only 6 were finished.
  Most of the gap is knowledge:
  - card lookup hit an electric-car card for a garage sort-out and a meal-budget card for a child's day;
  - a talk for a conference matched the party schema before the preparation shape;
  - regrouting and window boxes got the generic checklist.
- **Recognition misses:**
  - "map out a beginner running plan", "what do I need to do and when" for a move, and "I need to save $1,800 … by
    June" were not read as plans;
  - "two gym memberships:" was not read as a choice.
- **Fact misses:**
  - "make that Wednesdays and Saturdays" was not a change;
  - "make it 25 episodes" was missed when the goal said "podcast episodes";
  - "we've got 300 pounds to spend" was not a budget;
  - "grout float" was read as lacking grout;
  - a later "we need to be packed away by 1pm" became the goal of p01.
- A party with no details asked nothing on the route p14 took.

