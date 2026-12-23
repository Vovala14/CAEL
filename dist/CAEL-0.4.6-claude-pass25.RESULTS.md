# CAEL 0.4.6 claude pass 25 (local commit 59c7199, not pushed, not published)

- ZIP: CAEL-0.4.6-claude-pass25.zip, sha256 15849b80953f5793533c9678d8f266a04cbdd7d3a514ed16f31f7ecb71b3e539, 1232 files.
- Clean extraction checks:
  - testzip OK;
  - 1232/1232 hashes;
  - offline --download OK;
  - real CLI reply OK;
  - full suite 651 passed (chess and Astra included).
- Overnight goal: chat with unseen or unknown words. Each pass was measured on its own sealed set, written before freezing; only the first run counts. Graded by hand, counts of 32:

| set | 0.4.5 | previous pass | this pass |
|---|---|---|---|
| test22 | 2 | P21: 5 | P22: 12 |
| test23 | 3 | P22: 18 | P23: 18 |
| test24 | 4 | P23: 11 | P24: 11 (+2 partial) |
| test25 | 0 | P24: 10 | P25: 12 |

- Guards 382 → 382 and smoke 15/15 on every pass.
- Details are in research/unseen_words/RESULTS_PASS22.md to RESULTS_PASS25.md, including the disclosures (one sealed word checked after sealing in pass 22, one sealed sentence probed in pass 24 after test23 was scored).
