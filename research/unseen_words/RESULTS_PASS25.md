# Pass 25 (measured): feelings said of oneself; fittings, items left behind, pets

## What changed
- A feeling counts only when it is said of oneself:
  - not of a thing ("the fridge smells awful", "the day was miserable");
  - not as a verb in -ing ("it keeps bleeding").
- A feeling noun must be a state or emotion in the dictionary ("thumb" is not anger).
- Phrasal feelings are read: "fed up", "worn out", "pissed off".
- The anger-about-a-pattern answer needs a recurring shape and a person or a self-said feeling. This fixes the pass-24 regression (the cut thumb).
- New fittings class (door, gate, hinge, window, drawer), with noise and sticking answers.
- Items left on a bus, train or taxi.
- Device smells.
- Any worry about a pet goes to a vet.
- A pet's death answered three ways: with children, for one's own pet, or for someone else's.
- Meals built from what the leftover food is: cheese is grated through, not simmered; beans go on toast.
- Toppling over and breeze count as wind.

## Sealed test25 (32 cases, sha256 884a0ded…, written before freezing, first run, graded by hand)

| build | good | partial |
|---|---|---|
| 0.4.5 | 0 | 3 |
| Pass 24 | 10 | 5 |
| Pass 25 | 12 | 5 |

- Won: w16 (budgie fluffed up, now sent to a vet) and w32 (black grout).
- Pass 24's wrong anger answers on w03 (bunting) and w32 (grout) are gone. w03 is still a fail.

Still failing:
- "Zapflow keeps taking money" and "Callum keeps borrowing money": the money-short answer fires on someone else's taking. Next fix: money-short only when the speaker is short.
- vandalism (keyed car), speech nerves, a slip with a name, rice reheated (partly right);
- narrowboat packing (taken as a trip plan);
- a neighbour's cat in the house; loft hatch; rusty furniture;
- a neighbour's cat run over (got dispute advice);
- a colleague retiring (congratulations);
- eggs and spinach; blackfly; guacamole.

## Other checks
- Guards: 382 → 382.
- Smoke: 15/15.
- Suite: 651 passed.
- test21 u01 (cut thumb) is back to first-aid advice.
- No other regression diffs, apart from one smalltalk wording.
