# Pass 21: unseen chat, drafts, choices and the second-word card rule

All runs use the real CLI (`python -m cael_unified`), offline, CPU only, non-neural.
The architecture is unchanged.

## Fresh set test21: first and only counted run

`test21_cases.json` (sha256 0328b4af…a3dc0) has 24 cases. They were written after the code was frozen and run once on three builds. Grading was strict and done by hand.

| build | passed |
|---|---|
| 0.4.5 (stable) | 2 / 24 |
| Pass 20 (e43480d) | 8 / 24 |
| Pass 21 | **12 / 24** |

Per case (P = pass):

| case | 0.4.5 | P20 | P21 | note on the Pass 21 reply |
|---|---|---|---|---|
| h01 pickup change | | | | Tuesday kept and "afternoon" lost: "Tuesday's out" is not read as an "off" |
| h02 room number | | P | P | |
| h03 guests word | | | | "make it nine" is read as a feeling, not an edit |
| h04 place change | | | | "we're starting at the park gates now" does not swap the place |
| h05 keep pronoun | | P | P | |
| h06 sign-off | | | | sign-off right, body ungrammatical ("and asking for…") |
| h07 say no | | | | "the colleague's" and the reason glued into the thank-you line |
| h08 order | | | | "you'd like pink roses": the wish head is not stripped in this path |
| h09 rather than | | | P | new: "evening rather than morning" |
| h10 venue | | | P | new: venue swap on "cancelled, it's at our house now" |
| k01 over limit | | | P | new: budget phrased "don't want to spend more than" |
| k02 duration | | | P | new: "my shifts are about 10 hours" is read as a need |
| k03 priority | | | | picks the heavier case; "weight matters most" is not read as lower-is-better |
| k04 feature | | | | asks instead of seeing "Swift … is cordless" |
| k05 headcount | | | | updates to 48 but does not re-choose |
| k06 budget change | | P | P | |
| k07 cannot | | P | P | |
| k08 plan labels | | P | P | |
| u01 cut finger | | P | P | |
| u02 good news | P | | | no congratulations |
| u03 embarrassed | | P | P | right card, two lines fit poorly |
| u04 musty wardrobe | | | | laundry card, not wardrobe damp |
| u05 misspelt | | | | generic template, the dog is never mentioned |
| u06 unknown name | P | P | P | |

## Second agreeing word before a card (the fallback rule)

The meaning matcher and the area fallback now count the **words the user said**, not stems.
- "bleeding" gives the stems `ble` and `bleed`, but it is still one word.
- Fillers of long slot lists in a card pattern (for example "lost my (mum|…|teacher)") are not evidence.
- The area fallback (`_touches`) needs two distinct rare words before it uses a card.

Effects:
- "grated my knuckle on the cheese grater, it won't stop bleeding" no longer gets the gum-care card.
  The reply that replaces it is a bare "couldn't produce a reliable procedure", which is still a fail.
- "mortified … teacher/mum" no longer lands on grief.
- Gums bleeding, lost my mum, dad passed away, tooth aching and the mandoline cut still find their cards.

## Regressions and guards (Pass 21 code)

- Smoke: 15 / 15.
- Decision guards across 23 sets: 382 → 382, none lost.
- dev19: 0 of 30 replies changed.
- test20 (already seen): 8 of 20 replies changed, all better (f01, f02, f05, f08, f09, f10, g01, g09).
- Unseen-words sealed set: 2 replies changed (t03 above, and a t17 tone change of equal quality).

## What changed in code

- `deliverable.py`:
  - "rather than" corrections;
  - wish heads stripped from new values;
  - same-grain supersede (a weekday does not replace "this month");
  - place swap on "fell through / cancelled, it's at X now";
  - "Text Dan asking…";
  - "say no to my cousin's barbecue";
  - errand vs. greeting (a cake order is not a birthday wish);
  - no "which days off" question for a past illness.
- `chat_record.py`:
  - or/comma option splitting with lowercase nouns;
  - more fact verbs;
  - the user's activity span read as an hours need.
- `cards.py`: the second-word rule above.
