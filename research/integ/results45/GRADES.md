# test45 — sealed, first run, graded by hand (2026-12-20)

Set: research/everyday_chat/test45_cases.json (sha256 1944d7b8…, checked before the run).
Builds: C5 = 67f0b09 (CAEL_046_dot_c5), P45 = c076de1 (CAEL_046_integ). Offline, CPU only.
A chat counts only if every turn is acceptable.

| id | C5 | P45 | note |
|---|---|---|---|
| w01 dog walker noon→1pm | full | full | |
| w02 ironing weekly vs monthly unlimited | miss | full | C5 picks by sticker price |
| w03 karaoke group of 7, one can't come | miss | full | |
| w04 photographer budget up, much prefer Snap | miss | full | |
| w05 street WhatsApp road closed | miss | miss | "Hi App," |
| w06 Edinburgh, walks with a stick, no steep hills | miss | miss | need not acknowledged ("walks with a stick") |
| w07 5-day revision, least confident chemistry | miss | full | |
| w08 text Leah, leftover rice, 6:15 | miss | miss | rice answer doesn't say what to cook; C5 also leaks "What options…" |
| w09 hall with security fee | **miss** | full | MAJOR C5: fee left out |
| w10 leave at 3 → finish early at 2 | full | full | |
| w11 flats, no parking, taking the car | **miss** | full | MAJOR C5: picks the flat with no parking |
| w12 running club bio | miss | miss | "I nurse." |
| w13 minibus party of 9 + tip + Jo pays £10 | miss | miss | P45 turns 1-2 right; last turn ("so she's paying £10") not read |
| w14 packed lunches, dairy-free, no fridge | miss | miss | generic card, no menu |
| w15 letting agent shower | full | full | |
| w16 tennis weekly vs termly | miss | full | |
| w17 Christmas lunch invite + partners welcome | miss | miss | "and say partners are welcome" pasted into the text |
| w18 Mrs Patel → Ms Okafor | full | full | |
| w19 suggest splitting present | full | full | |
| w20 York, can't manage steps | miss | full | C5 keeps a tower viewpoint |
| w21 overcharged 2→4 months | full | full | |
| w22 text, fruit flies | full | full | |
| w23 energy deals, exit fee, staying full year | miss | miss | both abstain |
| w24 gala Sunday → following Saturday | full | full | |

**C5 8/24, P45 16/24.** No major failures in P45 (two in C5).
Open classes: group names as greetings ("WhatsApp group"); "walks with a stick"; side answers that
don't answer the question asked; a role word read as a verb in bios ("Sam, nurse"); payers said as
"so she's paying £10"; packed lunches worded "for my husband's work week"; "and say X" after an invite;
an exit fee that won't apply ("if we leave", "staying the full year").
