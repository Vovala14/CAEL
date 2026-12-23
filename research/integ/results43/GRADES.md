# test43 — sealed, first run, graded by hand (2026-12-19)

Set: research/everyday_chat/test43_cases.json (sha256 6d90ff31…, checked before the run).
Builds: C4 = b917f7f (CAEL_046_dot_c4), P43 = 67f0b09 (CAEL_046_integ, frozen as C5). Offline, CPU only.
A chat counts only if every turn is acceptable.

| id | C4 | P43 | note |
|---|---|---|---|
| u01 gas engineer 9th→16th | full | full | |
| u02 skip hire with permit fee | miss | **miss** | MAJOR P43: picks Alpha £220, ignoring the £20 permit (Beta £235 is cheaper) |
| u03 landlord tap + asking, add a week | miss | full | |
| u04 escape room, two more joining | miss | miss | P43 £17.14 for 7 is right; middle turn is filler |
| u05 PTA bio | miss | full | |
| u06 babysitter hourly × 5 vs evening | miss | full | |
| u07 don't say cancelled, say postponed | miss | miss | P43 "postponed to Thursday tonight" keeps the old "tonight" |
| u08 York weekend, can't do stairs | miss | miss | "can't do stairs" not read; tower/viewpoint stays |
| u09 Mrs → Mr Green | full | full | |
| u10 cinema per ticket twice a month vs card | miss | **miss** | MAJOR both: pick per-ticket (£30 a month vs £18) |
| u11 text, onion aside, half 6 | miss | miss | onion question not answered offline |
| u12 holiday let, no stairs | full | full | |
| u13 garden plan, away, aside, swap | miss | miss | no plan offline; swap turn off-topic |
| u14 study plan maths/English | miss | miss | "How can I Give you a study plan" title; language-learning steps |
| u15 meal + service + payer | miss | miss | P43 £22.50 right at the end; first two turns off |
| u16 school PE + doctor's note | miss | full | C4 leaks "mention he has a note" |
| u17 photographer limit raised, prefer Lens | miss | miss | "we much prefer Lens's style" not read; both lean Frame |
| u18 vegan lunches, microwave only | miss | full | Monday to Sunday for a work week (minor) |
| u19 drinks invite + kids welcome | full | full | |
| u20 suggest booking cottage | miss | full | |
| u21 meal kit with delivery extra | miss | full | |
| u22 gym showers 5→8 days | miss | full | |
| u23 text boss, breakfast question | miss | miss | breakfast question not answered |
| u24 soft play per child vs private | miss | full | |

**C4 4/24, P43 13/24.** Majors in P43: u02 and u10 (a cost left out of a pick).
Open classes: named fees beyond the known list (permit); per-use prices × frequency against a
monthly card; preferences with an adverb ("much prefer"); a replaced phrase leaving a time word behind;
"can't do stairs"; side questions offline (onions, breakfast, film); plans after a refused first turn.
