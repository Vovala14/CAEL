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
