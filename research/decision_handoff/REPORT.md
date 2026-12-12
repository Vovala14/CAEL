# Decision handoff pass (Claude, 12 Dec 2026)

Baseline 72eecb3680a6e5733b6c1454d39d4e8d9aa91e3d. Candidate = the commit that adds this file on claude/decision-handoff.
Model asset: models/cael-0.4.6.cael from dist/CAEL-0.4.6-rc7.zip, SHA-256 b211f30b...bdd19, the same file on both sides.
Harness: run_matrix.py, Assistant.respond(messages, mode='chat', n=1, seed=137), fresh Assistant and state files per case,
CAEL_ONLINE=0, CAEL_WEB_SEARCH=0, CUDA_VISIBLE_DEVICES=-1, PYTHONHASHSEED=0, real assistant replies appended between turns.
Nothing is injected. solve_decision is only wrapped to count calls.

Matrices were written and hashed before any runtime edit:
- dev_cases.json      AF9DE1814B13355E39E9F75FCB66FD2AE48E758AC3791929F5EA79A1E11BAA4D (used for diagnosis and fixing)
- heldout_cases.json  F0722334BFC870A17B9D7B66A17A62BD088AA3E417594AE59C02EFB216AA468B (run once, after the fix was final)

## Results

| Set | Baseline 72eecb3 | Candidate |
|---|---:|---:|
| Dev, all (23) | 10 | 23 |
| Dev, decision cases (17) | 3 | 17 |
| Held-out, all (18) | 8 | 9 |
| Held-out, decision cases (13) | 6 reach solver 7, grounded 6 | reach solver 7, grounded 7 |
| Held-out regressions | - | 0 (all 18 visible replies otherwise identical) |
| Held-out hazard controls (3) | 0 | 0 |
| Local choice/comparison tests | - | 56/56 |
| Inherited checks (Codex's 4 groups) | 301 | 301/301 |

Unseen wording improved by one case (H11). Per the handoff, fixing stopped here.

## Change (request_clauses.py, decision_facts.py)

One structural change at the evidence boundary: a clause is split into option-relation units where a conjunct opens with
its own subject (option head, priced owner, first person, bound noun). Each unit is read separately, so a fact stays with
the option that owns it. Before the split, "The Flexi costs $380 and the Uplift costs $520" bound Flexi only, which left
the decide task with fewer than two options ("What options should I choose between?"). A user's own deontic question
("which/where/what ... should/would you ...?", "should I X or Y?") is a selection act once two options are bound.
Typed readers widened where the trace named them: possessive names, "X at $N", "the NP for $N or the NP for $N",
"the X is (also) another option", "seats at least N", "can only spend", third-person "keeps asking/debating" as reported speech,
and pronoun determiners or modals are no longer option names. The solver is untouched.

## First wrong stage, held-out misses (candidate)

- H01 "Coreflex charges $45 a month ...": evidence. The relation verb "charges" is not in the reader lexicon, so no options and no limit.
- H04/H15 "choose between Coreflex ($45) and Pulse ($29)": handoff. Evidence binds Pulse=29, but the task labels come from the
  pick phrase ("Pulse ($29)"), so decision_request finds no price under that name. A valid fact is discarded at dispatch.
- H07 "Brightwall quoted $900 and Coatco quoted $1,200": evidence ("quoted" verb, and the "Two quotes for painting:" label is taken as an option).
  The correction turn then routes to listen.
- H08 "Camp Lake is also an option but they haven't sent their price": evidence. The declaration is not split from "but they ...", so only one option.
- H16/H17/H18 smoke controls (laptop charger, space heater): hazard detection, before any decision stage. Identical on the baseline.
  "It just started smoking again" got a congratulations reply. Treat this as a release gate separate from this patch.

Common cause: units now follow sentence structure, but readers still bind price and option through verb and phrase lists.
The next structural step would be one entity-to-value association per unit (a named entity plus a money/date/count in the
same unit), plus task labels resolved to evidence keys instead of raw pick text. That has not been built or verified.
