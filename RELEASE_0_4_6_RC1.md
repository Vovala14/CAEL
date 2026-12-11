# CAEL 0.4.6 RC1

- Choices use a shared request with named options, facts, hard bounds, and a rationale. The solver compares explicit prices, capacity, weekday arrival and access. Arithmetic retains its own entry point.
- Chess carries the published 0.4.5 opening book and evaluation parameters unchanged. Play and undo use the unified chat entry point.
- Astra includes acquisition, filtering, linking, orbit fitting, image vetting and reporting modules. The bundled synthetic test runs detection linking and orbit fitting without a survey download. It provides no independent validation of detection completeness, pixel-level detection, or an official discovery.
- The separate smoke gate covers an electrical source with an intervening location and current, negated, historical, quoted and resolved reports.

Install the requirements and pytest. Run tests/test_release_candidate_046.py with the non-smoke and smoke selectors in separate pytest invocations. Run the remaining packaged tests for the previously verified choice, arithmetic, listening, evidence, and schedule behaviors. The companion verification file records exact commands and results.

The bundle and notices accompany the standalone runtime. External survey data, private records, optional large retrieval databases, Python dependencies and picture weights are outside the archive.
