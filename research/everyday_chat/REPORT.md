# Pass 15: plans, follow-up corrections and explanations

Same method as Pass 14: every conversation went through `python -m cael_unified`, one process per conversation,
offline (`run_cli.py`). New in this pass, `record_dump.py` rebuilds what each build recorded for a finished
conversation (task kind, goal, the edits it read, and for choices the options, user facts and preferences). That lets a
result be judged on what CAEL understood as well as on the final reply.

## Where meaning was lost (Pass 14, 24 new dev conversations, `dev15_cases.json`)

- **Plans.**
  - Moving, guitar and garden got the generic "Define done / Break it up" skeleton.
  - Guitar got a fitness layout.
  - Facts were ignored: vegan guests, evenings only, a balcony, a 4-hour driving limit, a dentist appointment, a weak
    topic.
  - Corrections were lost: "the move is on the 30th" kept the 28th, and "$700 now" replaced the $450 target instead of
    the $600 spend.
  - Four requests were not read as plans at all ("over the next 2 weeks", "make me a to-do list").
- **Drafts.**
  - "more polite", "less formal" and "friendlier" changed nothing.
  - An apology for a missed birthday dinner became "Happy birthday, Sam!".
- **Choices.**
  - "runs until 5pm" was not read as a closing time.
  - "I make smoothies every day" did not reach the choice.
- **Explanations.**
  - "shorter" cut a worked example to one middle line.
  - "simpler" only added "Put simply:".
  - "an example with numbers" after a good answer said there was no explanation.
  - A loan example assumed a 25-year mortgage for a $1,000 loan.
  - "how does a heat pump work?" got a garbled recommendation message offline.

## What changed

- **Task record** (`deliverable.read_all`):
  - Follow-ups are read in order against the goal as already edited, so a correction can reach a fact from an
    earlier turn.
  - Money values take their role from the nearest verb (spend / target / save / owe / budget, or "… now" for the
    current amount), and a rate ("a month") stays a rate.
  - "we have no car" is a missing resource, not a food exclusion.
  - A new fact always rebuilds a plan.
  - A style request changes only the register.
- **Plan check** (`plan_frame.py`, new):
  - Reads the plan's roles: people and diets, dislikes, session length and time slots, focus, needs and missing
    resources, limits, appointments, space, age, date.
  - Fits the finished plan to them: removes excluded items from lists, adds a diet option, puts an appointment on its
    day, enforces a driving limit.
  - Ends with "Checked against what you told me: …".
- **Plan building:**
  - `planner.card_phases` builds phases from the offline card on the topic instead of the generic skeleton.
  - Date windows come from "on the 28th", "end of the month", "first week" and "a 3-week plan"; a span the user
    gives in weeks is labelled by week.
  - New shapes in `plan_layout`: a spending cut (current to target, the gap, a weekly budget, per person), a road trip
    from home as a loop within the driving limit, and a care routine around working hours and lunch.
- **Drafts** (`deliverable._register`):
  - polite / formal: "Dear", an opening line, thanks, and an apology when something is late or cancelled.
  - casual: "Hey", contractions, "Cheers".
  - friendly: "Hi …!", a greeting line, "See you there!".
  - A reason given with a style request ("he's a friend") is not added as content.
  - The birthday greeting applies only when the message is about the birthday, not an apology for missing it.
- **Choices** (`chat_record`):
  - "runs / goes / ends until" is a closing time.
  - The time the user arrives is the time that counts.
  - Daily or heavy use prefers more of the one capacity the options differ on (power, data, volume).
  - A preference like that now decides the choice; before, the solver needed a limit.
- **Explanations:**
  - An example asked for without numbers works the explanation's own rate and amount forward a few steps.
  - "shorter" keeps the example's own numbers and its result.
  - "simpler" splits long sentences and swaps hard words for plain ones (each word once, never a gloss of a gloss).
  - A loan without a term shows one year and asks for the term.
  - Missing knowledge gets an honest message saying what is missing; failure messages from older routes count as
    failures.
- **Answer cards:** a card made of several "If X: …" cases answers only the case the question names. A burnt-toast
  smoke alarm no longer lists the gas-leak and carbon-monoxide emergency steps.

## Guard checks

- Full offline test suite: 590 passed (Pass 14: 573).
- All 23 earlier sets after the fixes: 372 -> 377 of 421 passed, none lost
  (won H14, I04, I18, B14, B16).
- New tests: `tests/test_everyday_pass15.py` (17 tests, fresh wording).
- All 23 earlier decision/hand-off sets were rerun through `Assistant.respond` (`results/*_pass15.jsonl`).
  - The first run lost E07, E08, G08, H12 and S02. The causes were general:
    - a removed "day trip" wiped every "Day" line;
    - study plans lost their week labels;
    - the check line repeated a dropped activity;
    - a multi-case safety card listed every emergency.
  - All five were fixed.
- Smoke sets fix12s / fix13s / fix13t: 11/11, 24/24, 14/14.

## Sealed comparison (`test15_cases.json`, sha256 in `test15.sha256`)

24 new conversations were written and sealed before either build ran:
- 10 plans, 7 explanations, 4 drafts and 3 choices;
- new domains, natural follow-ups, one-fact edits, style and reading-level requests.

Each build ran once (`test15_pass14.jsonl`, `test15_pass15.jsonl`), with records in `test15_record14/15.jsonl`. I graded
by hand against the "done" line written with each case (`test15_grades.json`).

| Group | Pass 14 | Pass 15 |
|---|---|---|
| Plans (10) | 0 | 0 (4 partial) |
| Explanations (7) | 1 | 0 |
| Drafts (4) | 1 | 2 |
| Choices (3) | 1 | 2 |
| **Total (24)** | **3** | **4** |

**What people can now finish that they could not before:**
- Ask for a casual version of a text and get one, with the dates kept.
- Say how they will use a product ("I carry it up three flights of stairs") and get the lighter one chosen.

**Partly better but still not finished:**
- A baby shower plan with the guest-count correction applied, but no gluten-free option.
- A painting plan moved to the bedroom, but without the ladder.
- A senior dog's day around 8-to-4 work, but without senior-dog care.
- An Edinburgh weekend with the castle, but without the budget or train.

**Still failing on fresh wording (both builds):**
- **Requests not read as tasks.** "help me get that down to $100" went to small talk, and "organise a garage sale"
  matched a car-garage card.
- **Recorded facts not used.** The record held exclude gluten, "we don't own a ladder" and "we eat out on Friday",
  but the plan did not apply them.
- **Corrections without "actually" or a matching value.** "sorry, it's at Tom's house" was recorded as a new fact
  next to Lena's; "what if it was 4%?" was not read as an edit to the worked example.
- **Choices read as plans.** "two phone plans" was read as a plan task.
- **Reading level and length.** "explain it like I'm 12", "shorter" and "make it shorter" after an example barely
  changed the text, or asked for a message to paste.
- **Weak running plan.** A running plan came out as walking, cycling and swimming, with knees ignored.

**Regressions found in the sealed run:**
- the simpler-text splitter left a sentence fragment;
- one plain-word gloss fed into another ("tiny tiny bits");
- "budget" was read as a loan term, so a missing-knowledge reply pointed to a lender and ran to three sentences.

These were fixed after the sealed run (commit after `8f7a17f`), as general fixes to that code. The sealed numbers
above are from the measured build `8f7a17f` and were not rerun.

## Honest summary

Pass 15 makes the task record hold roles apart, and it makes corrections, style requests and usage preferences behave
correctly on the shapes it was built and tested on: the dev set, the guard sets and the new tests. On fresh wording the
end-to-end gain is small, 3 to 4 of 24. Most remaining failures happen before the plan builder: the request is not
read as a task, or a recorded fact never reaches the layout. Those are the next things to fix.


# Pass 14: everyday chat through the real entry point

Every conversation was driven through `python -m cael_unified`: one process per conversation, turns piped in, offline
(`CAEL_WEB_SEARCH=0`, `CAEL_ONLINE=0`). That path goes through `Assistant.respond`, the same function the web UI uses.
The driver is `run_cli.py`.

## Where meaning was lost (Pass 13)

I traced 24 new dev conversations (`dev_cases.json`). Pass 13 completed about 3 of them end to end. The losses fell into
these groups:

1. **Routing.** Ordinary wrappers were not read as tasks: "can you help me write to my landlord? …", "complain to an
   airline, …", "ask a shop for a refund, …", "text my boss I can't come in", "I want to save for a $2,400 trip",
   "I owe $1,800 … and want to clear it". They went to general advice or "were you just telling me?".
2. **Follow-up statements.** A turn that only stated a fact ("we were gone 10 days", "it cost $45 and I have the
   receipt", "she doesn't eat meat") produced no edit, so the task was dropped.
3. **Revision.** A typed value in a non-correction replaced a value of the same type. For example, "Thursday afternoon
   works for a plumber" rewrote "since Sunday".
4. **Final answer.**
   - "Nothing else separates them" was said while RAM and weight differed.
   - A single option left was not chosen.
   - Over-budget results gave no way forward.

## What changed (shared behaviour, not phrases)

- **Request reading** (`deliverable._request_core`, `kind_of`). Polite and indirect wrappers are reduced to the task they
  carry. Message, complaint and request shapes become a draft. A money target with "want/need/owe" becomes a plan. "Should I
  get X or Y?" becomes a choice. Organisations and groups count as recipients.
- **Follow-ups** (`read_edit`):
  - A plain statement becomes a `fact` of a draft or plan.
  - Typed values replace only when the turn is shaped like a correction ("actually", "instead", "not", "make it", a short
    reply, or the same anchor word).
  - Instructions are never stored as facts.
  - "mention that" and "put that in" add the content.
  - "swap DAY for …" and "skip the weekends" are edits of the plan.
- **Drafts.**
  - A name given later fills the greeting.
  - The missing-detail check also reads stated facts, so CAEL stops asking once the day and place are given.
  - Complaint and formal registers.
  - "tell people to …" becomes "Please …".
  - Tone lines for warm, funny and firm.
  - Verb agreement after a person switch.
- **Choices** (`chat_record`):
  - Measured differences (RAM, weight, battery, opening times) are reported as a trade-off with one question. They are no
    longer called a tie.
  - Use-time and portability preferences decide.
  - A tie leans to the cheaper option and says why.
  - Over budget, the reply names the closest option and the three ways forward.
  - One option left is chosen.
- **Plans** (`plan_layout`):
  - Trip days laid out between the arrival and departure times, without the things the user dislikes.
  - Single workout or stretch sessions sized to the minutes given, sparing a sore knee, back, shoulder or wrist.
  - "Meat" as a food category.
  - Swapping one day for a quick meal.
  - Day-count plans laid on weekdays.
  - A money target asks for the monthly amount, with a table of options.
- **Explanations.** "Simpler" also swaps long words for plain ones and keeps three sentences.
- **Smoke guard.** An appliance with a burning-plastic smell or sparks is treated as electrical even in the kitchen; ordinary
  cooking smoke stays non-urgent.

Why it carries over: each rule reads the **shape** of a turn (wrapper, correction, plain statement, measured unit, time
window, day name). It does not read a topic word, so the same code serves landlords, vets, airlines, gyms, nurseries,
laptops and phone plans.

## Comparison on a sealed set (run once per build)

I wrote `test_cases.json` before running either build. It holds 24 multi-turn conversations in domains that are not in the
dev set: vet, nursery, bikes, hotels, cloud storage, coach, refund, BBQ, debt, driving test, stretching and lasagne. It has
paraphrase pairs and flip pairs. Its SHA-256 is `fa25fa7f…7e47d9` (`test.sha256`). It ran once on the Pass 13 ZIP build and
once on Pass 14, and nothing was changed after seeing it. The hand grades are in `test_grades.json`. "Complete" means every
turn was right and the final deliverable was correct.

| | Pass 13 | Pass 14 |
|---|---|---|
| Complete end to end | **4 / 24** | **9 / 24** |
| Drafts (8) | 1 | 4 (+1 right except a doubled word) |
| Choices (8) | 2 | 4 |
| Plans (5) | 1 | 1 |
| Explanations / knowledge (3) | 0 | 0 |

**Newly complete:**
- the vet paraphrase;
- the nursery pick by pickup time;
- the BBQ invite with day, time and address;
- the shop refund with price and receipt;
- the flat choice with no facts (general guidance plus one question).

**Still failing, and why:**
- **Facts the readers don't see.**
  - "photos take about 400GB" is not read as a storage need, so CAEL picks the plan that is too small.
  - "a steep hill" is not read as a weight preference.
  - "The Lark … they're full" with an article is not read as the option being gone.
  - "pick up by 4:30" does not reach the closing-time comparison.
- **Draft wording.**
  - "Hi the vet".
  - Person switches ("trim your nails", "You have a school concert", "You're a friend").
  - "less formal" is read as content.
  - A teacher or coach title in the request is not used as the greeting.
- **Plans with no layout.** Packed lunches; a driving-test plan does not take evenings per week; a day trip ignores slow
  walking and the 6pm end.
- **Debt plan.** "Make that $250" replaced the total instead of the monthly amount.
- **No offline knowledge.** Insurance deductibles, how solar panels work, lasagne quantities.

## Guardrails

- **Full suite:** 573 passed, including 15 new tests in `tests/test_everyday_pass14.py`.
- **All 23 older sets:** none down. fix12i went 10→11 and fix13b 8→9.
- **Smoke:** fix12s 11/11, fix13s 24/24, fix13t 14/14.
- **Ordinary cooking smoke:** these phrasings raised no alert: steak in a pan, oven preheat, seared tuna setting off the
  alarm, burnt toast, oil smoking, wok, BBQ.
- **Real hazards still caught:** a pan with flames, a sparking plug, and a toaster or microwave smelling of burning plastic.
- **During the work:** five rows went down at one point (birthday-party invite, listed trip items, two explain follow-ups,
  "Dr." split). Each was fixed in shared code before the final run.
