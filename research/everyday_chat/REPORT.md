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

