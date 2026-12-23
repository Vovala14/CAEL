# CAEL 0.4.6 pass 19: keeping the whole request

Starting point: 156638a (unseen words). The QA report showed that chat recognised pieces of a request without finishing it.
This pass traced each conversation through the shared path and fixed the places where the goal, the hard limits, the options
or the requested output were lost. The path runs from reading (`chat_record.build`, `deliverable.goal_and_edits`/`read_edit`)
through routing (`_respond_outer`, `deliverable.finish`, `_read_unseen`/`_card_fallback`) to the reply.

Everything was run CPU-only and offline (`CAEL_WEB_SEARCH=0 CAEL_ONLINE=0`), through the real CLI (`research/everyday_chat/run_cli.py`,
one process per conversation). The baseline is a clean `git archive 156638a` with the same models.

## Results

| Check | 156638a | pass 19 | Notes |
|---|---|---|---|
| Fresh set `test19_cases.json` (20 conversations, written after the fixes, run once) | 4/20 | 7/20 | sha256 in `test19.sha256`; graded on the final reply against each "done" line |
| Smoke set `smoke19_cases.json` (8 normal cooking + 7 real incidents) | 13/15 | 15/15 | seen during development; base alarmed on seasoning cast iron and missed a hot extension lead |
| Dev set `dev19_cases.json` (30 conversations) | 2/30 | 11/30 | seen and traced during development, so not blind |
| 23 guard sets (`research/decision_handoff`) | 379 | 381 | won B01/B02 (RAM need); nothing lost |
| Full test suite | 635 passed | 635 passed | chess tests included |

Fresh-set wins:
- turning down Lena's dinner party: a draft instead of advice;
- names given later ("their names are Ravi and Jo") become the greeting instead of a body line;
- "I'm out on Sunday from 2 to 5" keeps that window free in the declutter plan instead of replacing the plan;
- the landlord-style message ("need to message my building manager - ...") is drafted instead of "great news, congratulations".

Same on both builds: t08, t17, t18, t19.

## What changed (general, not per case)

**Request reading** (`deliverable._request_core`, `kind_of`, `_shape_kind`)
- Replies to an invitation are read through dictionary antonyms of the verb, which tell accept from decline.
- "recipient - content" messages are read as a message to the recipient. A name in apposition, or a gerund, is not taken as the content.
- The task kind comes from sentence shape (lead + verb + plan or form noun) when no fixed pattern matches.

**Revisions** (`read_edit`, `_limits_in`, `finish`)
- Busy days become free days.
- A busy window on one day is kept free and noted.
- "X is the weaker subject" gives X more sessions.
- "don't want to use X" excludes X.
- "I got that wrong" is not written into the deliverable.

**Choice record** (`chat_record`)
- Plain amounts ("1150 dollars") and "Option one:" labels are read.
- "per charge" is no longer read as a fee.
- An option's own features are no longer read as user preferences.
- A distance with "each way" / "and back" becomes a round-trip need, unless charging at the other end is stated later.
- "N more people" raises the head count.
- Replies use the user's currency.

**Card fallback** (`assistant._card_fallback`)
- No card is used when a task is being asked for.
- Good news is judged only on statements, not requests.
- A card needs two agreeing words.
- A reread reply needs two content words in common with the message.

**Plans** (`planner.best_card`, `plan_layout`)
- One shared word no longer picks a plan card.
- A month ("by the end of March") is not a place to visit.

**Smoke** (`smoke_incident`)
- A pronoun clause takes its source from the same sentence: "seasoning a skillet, it's smoking in the oven at 250C" is cooking.
- "not cooking anything" no longer counts as cooking.
- "smells like melting plastic" is a smoke sign.

## What still fails (fresh set)
- **Choices whose need is a duration or a reason, not a stated number:** 7 h on trains vs 5 h battery; carrying a cot through airports; an 18 km commute with no charging on campus, read as a university question.
- **Venue choice:** when the first message has a head count and a budget but no "which", it gets "couldn't produce".
- **"sign it Tomasz"** goes into the body; "sign it from X" works.
- **Plan content:** the card or template is often wrong or generic.
  - The revision plan switches to a swimming plan after "he has swimming on Thursdays".
  - The patio-moss and leaving-do plans give the generic checklist with broken "List the parts of How do I plan a the".
  - The 1 km swim gets a question instead of a build-up plan.
- **Explanations without offline facts:** compound interest without numbers, why bread goes stale.
- **Kept facts lost on revision:** the trip shortened to two days drops the walking stick or mobility limit.
- **Dev set:** p01/p02/p03/u03/u04 plan content; u01/u02/r03 "A or B for X" choices; e01/e02/r05/u06 knowledge gaps; r01 budget change.

Raw outputs are in `results19/`.
