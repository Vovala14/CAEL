# test41 — sealed, first run, graded by hand (2026-12-19)

Set: research/everyday_chat/test41_cases.json (sha256 bdc7ffc9…, checked before the run).
Builds: C4 = b917f7f (CAEL_046_dot_c4), P41 = 4118978 (CAEL_046_integ). Offline, CPU only.
A chat counts only if every turn is acceptable.

| id | C4 | P41 | note |
|---|---|---|---|
| s01 plumber day correction | full | **miss** | P41 regression: "come on morning morning" (correction value overlapped the next word) |
| s02 broadband with setup fee | miss | miss | both pick A (right) but reason "costs £27", no totals |
| s03 garage plan, aside, swap | miss | miss | P41 swap right; both abstain on old-paint disposal offline |
| s04 taxi, head count corrected | miss | **miss** | P41 used 4 sharing after "actually 5" (superseded fact) |
| s05 boiler email | miss | miss | "since Monday and asking when it will be fixed" pasted as a statement |
| s06 painter per m² vs flat | miss | full | P41 B £450 vs £480 ("per square" unit wording rough) |
| s07 don't say cancelled | miss | full | |
| s08 Bath trip, can't walk far | miss | full | |
| s09 Mr → Mrs | full | full | |
| s10 cleaner hourly vs monthly | miss | full | P41 Y £120 vs £130 a month ("a hour" wording) |
| s11 text, aside, time change | miss | miss | both abstain on the cat question offline |
| s12 hotel parking need | miss | full | |
| s13 allotment bio | miss | full | C4 wrote a retirement card |
| s14 revision 3 subjects | miss | full | |
| s15 lunch + service + payer | miss | miss | P41 £14.86 right; t1 reply empty-ish for both |
| s16 school, leave early | miss | full | C4 leaked "mention it's at 2pm" |
| s17 van limit raised, bigger | full | full | |
| s18 vegan, microwave only | miss | **miss** | MAJOR both: chicken/salmon/beef and oven dishes |
| s19 barbecue invite + chair | full | full | placeholder for place, fine |
| s20 suggest splitting present | miss | miss | both wrote a birthday wish |
| s21 gym with class extra | miss | miss | both pick Base (right) with "costs £25", extra ignored in the reason |
| s22 lock complaint 2→3 weeks | miss | full | |
| s23 text, then dinner question | miss | **miss** | MAJOR both: the side question rewrote the text to "15 minutes late" |
| s24 coach per person vs group | miss | miss | both ask capacity although 30 people was given |

**C4 4/24, P41 12/24.** Majors in P41: s18 (diet/kit exclusions ignored), s23 (side question edited the draft).
Classes for Pass 42 (general, not per row): corrections whose value overlaps the text after the old value;
bare head-count corrections; question vs statement parts of draft content ("and asking when…");
suggestion purpose; meal plans honouring diet and kit; side questions must not edit a draft;
"we're N people" as a count; comparisons justified by a partial price when the basis has extras or set-up.
