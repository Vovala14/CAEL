# CAEL 0.4.6 preview

> **This is a preview, and it has not had a blind test yet.** All scores below come from tests written and graded by CAEL's developers. For a stable version, use [0.4.5](https://github.com/Vovala14/CAEL/releases/tag/v0.4.5).

CAEL is a chat and reasoning system whose replies use **no neural network**. It runs on a CPU.

## What's new since 0.4.5

- **Choices that use every fact you gave.** CAEL compares options on total cost over the time you need them. It counts fees, discounts, packs, head counts, deadlines and capacity, and says why an option is ruled out.
- **Opening hours count.** "Open 6am to 10pm" is checked against "I train at 11pm", and a later "it's open until midnight now" updates the answer.
- **Follow-ups change the task in hand.** New facts are recalculated. Drafts accept edits such as "take that out", "put it back" or "make it a day later".
- **Plans that respect limits:** fewer hours on one day, a day left free, a diet, or little walking.
- **Pay-back sums**, such as when a hybrid car or a water meter becomes cheaper.
- **Astra:** the asteroid search and orbit-fitting pipeline, included for the first time. Paste observations from several nights to fit an orbit. Survey data is not included; see `ASTRA_DATA.md`.
- **Chess:** the non-neural engine and its opening book are included.

## Install

You need Python 3.12 and about 2 GB of free disk space. Download the source code below, open its folder and run (Windows):

```
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-unified.txt -r requirements-astro.txt
.\.venv\Scripts\python.exe -m cael_unified --download
.\.venv\Scripts\python.exe -m cael_unified --mode chat
```

`--download` fetches and checks `cael-0.4.6.cael` (582 MB) from this release. The program shows its internal version, `0.4.6rc7`.

## Results

CAEL has no neural training run to report. "Training" here means the **development chats** used while fixing it, so those scores say little about new conversations.

| Development (training) set | Result |
|---|---|
| dev49, 24 chats of 2 turns | 24/24 |
| dev50, 24 chats of 3 turns | 23/24 |

| Regular (non-blind) tests | Result |
|---|---|
| Automated test suite | 1,096 passed |
| Regression chats (development and held-out cases) | 375 of 421, none lost against the previous build |
| Sealed everyday chats, first run, tests 41 to 48 | 121 of 192 chats fully solved, each set run on the build current at the time |

A sealed set was written before its run and scored only on the first run, but by the same developers who fix CAEL. This exact build has not been scored on a new sealed set.

**An earlier 0.4.6 build (Pass 48) fully solved 0 of 18 chats in a separate independent test.** The work since then targets those problems, but no independent test has yet shown that they are solved.

## Known limits

- When two options both fit, CAEL may call it a tie and lean to the cheaper one instead of choosing.
- Choices between places with no prices are often not worked out.
- Side questions outside the built-in topics need web access.
- Astra's checks here use a synthetic example. They do not establish how well it works on real survey data, or an official discovery.

## Files

- `cael-0.4.6.cael`: the model bundle
- `CAEL-0.4.6-preview-training-results.zip`: development chats with every reply
- `CAEL-0.4.6-preview-test-results.zip`: test logs, regression results, sealed sets and their grades
- `SHA256SUMS.txt`: checksums

CAEL is source-available for personal and research use under the CAEL Non-Commercial License (`LICENSE`).
