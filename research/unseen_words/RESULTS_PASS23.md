# Pass 23 (measured): context picks the word's reading; more statement shapes

## What changed
- `readings(word)`: every class any sense can have. The message's problem or question picks one:
  - pest → animal ("slugs");
  - worry → body ("mole").
- Garden-pest answers versus feeder and bin answers. Edible plants count as food.
- New question shapes: is it rude, where do I start, how long does it keep.
- New problems: noise and leak for devices.
- Children's behaviour by age.
- Feelings: guilt, envy, loneliness.
- Tiredness without anyone to care for. Money short without a bill.
- A first person's name read from the dictionary, so "Dominic" counts as a name.
- "Self-conscious" is no longer read as good news.

## Sealed test23 (32 cases, sha256 3cae2751…, written before freezing, first run, graded by hand)

| build | good | partial |
|---|---|---|
| 0.4.5 | 3 | 1 |
| Pass 22 | 18 | 3 |
| Pass 23 | 18 | 3 |

- **Pass 23 made no net gain on the sealed set.**
  - Won: t25, rice and chickpeas. Food words now skip feeling words.
  - Lost: t26, "broke until Friday". "broke" was read as "broken", which gave device-repair advice.
  - t16 (lump on a dog's leg) changed from a fallback to the wrong answer ("see a GP"). t28 (rude to ask guests) changed from a fallback to an answer about asking for something back. Both are still graded fail.

## Other checks
- Guards: 382 → 382.
- Smoke: 15/15.
- Suite: **2 failed**, 647 passed. "Sorry, it was 6 mugs, not 4" was read as guilt, so the composed reply replaced the reworked sum.
- The old unseen set got worse in places:
  - "brassic" (broke) and a faulty-goods return both got device-repair advice;
  - the device noise answer replaced a better car-brake answer;
  - "oriel" was read as body.

## Bugs carried into pass 24
These are mechanisms, not phrases:
- "broke" is money, not broken;
- a purchase problem goes to consumer rights, not repair;
- device answers never cover vehicles;
- worry about an animal points to a vet, not a GP;
- an apology "sorry" is not guilt;
- the "is it rude" answer must fit any request, not only lending.

Pass 23 is not a release candidate. No ZIP was built.
