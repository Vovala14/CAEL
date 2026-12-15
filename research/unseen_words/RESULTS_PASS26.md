# Pass 26 (measured): whose money, whose loss, whose doing

## What changed
- "Money short" now needs the speaker to be short. Someone else's taking or borrowing has its own answers:
  - a company still taking payments → company charged;
  - a person who borrows and doesn't pay back → owes.
- Damage or theft by "someone" gets crime steps (photos, police reference, CCTV, insurer) instead of "talk to them".
- Retiring, leaving work and going travelling count as someone leaving.
- "Was run over / hit by a car" counts as a death.
- Nerves ahead allow a longer event phrase ("my speech at my brother's wedding on Saturday").
- Eggs as the base of a meal give an omelette or scramble.

## Sealed test26 (32 cases, sha256 d7733014…, written before freezing, first run, graded by hand)

| build | good | partial |
|---|---|---|
| 0.4.5 | 1 | 5 |
| Pass 25 | 12 | 7 |
| Pass 26 | 13 | 7 |

- Won: x07 (wing mirror smashed overnight), now crime steps.
- Pass 26's other changes had no case on this set to show them. Two still failed:
  - x12 "Josh always forgets to pay me back" did not match the "borrows ... never pays" shape;
  - x28 "is it rude to leave a wedding before the speeches" got "not rude". The rude frame answers only one way.

Still failing:
- topics with no knowledge behind them: coracle, tzatziki, chickenpox itch, powdery mildew, screen headache, jacket potato and beans, rusty barbecue;
- social nerves with strangers; a holiday that wasn't as advertised;
- embarrassment said through a misspelling ("embarresed").

## Other checks
- Guards: 382 → 382.
- Smoke: 15/15.
- Suite: 652 passed.
- Regressions: none, apart from one smalltalk wording.
