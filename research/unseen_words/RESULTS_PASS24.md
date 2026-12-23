# Pass 24 (measured): the bugs pass 23 exposed, plus person and pest shapes

## What changed
- An apology "sorry" is not guilt. This fixes the 2 suite failures from pass 23.
- "broke" is money, not broken.
- A fault in something just bought is left to the seller and consumer-rights answers.
- Device answers no longer cover vehicles.
- A worry about a pet goes to a vet.
- A word's second sense is tried only when the gloss can't tell the senses apart (this fixes "bay window" read as a paunch, so "oriel" was body).
- Food fish count as food. Plural words get their own readings ("moles").
- New: indoor pests (ants, mice) versus garden pests versus feeders and bins.
- New person and feeling shapes:
  - a person who never replies;
  - a setback (didn't get the job);
  - resentment about a pattern;
  - "is it rude to not X" now has a general answer.
- A first name not in the dictionary is read as a name even at the start of a sentence (Harriet, Marcus).

**Disclosure:** while checking the name rule, I typed one sentence from sealed test23 (t12, Marcus) as a probe. test23 had already been scored, and it is not re-scored.

## Sealed test24 (32 cases, sha256 72b7d31b…, written before freezing, first run, graded by hand)

| build | good | partial |
|---|---|---|
| 0.4.5 | 4 | 1 |
| Pass 23 | 11 | 5 |
| Pass 24 | 11 | 7 |

Gains:
- v24 (daughter leaving for university): Pass 23 gave tantrum advice; Pass 24 gives a warm reply.
- v28 (rude to bring own food): the general "is it rude" answer is now partly right.

Still failing in all three builds:
- parasol in the breeze; skin on gravy; tired parent who still has to cook;
- a friend who has gone silent; phone left on a train; a cat drinking more;
- cats in the veg patch; honey for a toddler; a squeaky door;
- washing machine smell (read as fabric); an adult's pet died (got children's advice);
- potato and cheese meal (the recipe simmered the cheese); teething.

## Other checks
- Guards: 382 → 382.
- Smoke: 15/15.
- Suite: 650 passed.
- Old unseen set: the faulty-goods return, "brassic" and the car-brake noise are back to good answers.
- One new regression: test21 u01, a cut thumb that "keeps bleeding", got the resentment answer, because the anger-without-an-offence shape is too broad. This is fixed in pass 25.
