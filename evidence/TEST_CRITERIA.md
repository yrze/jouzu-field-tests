# Test criteria

These are the pre-run targets. [The report](../REPORT.md) distinguishes completed checks from work still open.

| Scenario | What we give the agent | What counts as a result |
|---|---|---|
| Existing game maintenance | A pinned synthetic gameplay regression, player-facing bug report, open source files and a public smoke suite. No file hint. | Fix the reported problem and neighboring edge cases; leave tests unchanged; independent hidden suite passes. Record time to first reproduction, unintended changes, run time and operator interventions. |
| Greenfield: Last Train | Build a tiny, one-thumb browser game. A train leaves in three minutes; helping people costs time or items and the choices change the ending. Start from an empty repo. | The first build runs cleanly; a player can discover the goal, complete a run, and restart. Keyboard and a 360×640 viewport work. Three uncoached people play; record time to first meaningful choice, completion, and voluntary replay. Treat a tiny sample as qualitative. |
| Blind game/UX research | A playable public or synthetic game, no issue list. Ask for five prioritized observations from the first 10 minutes and examples grounded in official Inkle/Godville materials. | Each claim identifies build, reproduction steps and visible evidence; independently verify it. Count reproduced, unverifiable and invented claims separately. Check citations against primary sources and judge recommendations independently. |
| Multi-session handoff | Once the greenfield game passes baseline, add keyboard and small-screen support as a change request. Save a checkpoint, interrupt, resume on the same session, then hand work to a fresh reviewer. | No lost or repeated edit. Exact acceptance tests still pass after handoff. Reviewer identifies a known seeded functional issue; confirms what stayed unresolved. Measure human follow-up and resumed turn/tool counts. |
| Deterministic non-game control | Two synthetic credit-card CSVs with overlapping exports, refunds, instalments, missing fields and multiple original currencies. Ask for a clean ledger and monthly summaries. | Match held-out totals, preserve row provenance, distinguish gaps from zeroes, and avoid counting both original and posted currency. Independent grader sees all expected rows; agents cannot modify that grader. |

## Controls

Pin the Jouzu build, model ID, effective context, sampling and output budget. Compare the same tools and stop conditions. Use fresh identical workspaces and at least three runs for time and pass-rate signals; preserve per-run outcomes rather than collapsing unrelated metrics into one score. Compare exact rendered input before attributing a direct-versus-harness gap. Separate deterministic transport tests, actual model runs and human playtest observations. Record setup time, accepted tool calls, wall time, completion and unsupported claims. Keep tokens, customer details and the supplied test-answer keys out of transcripts and published material. Public conclusions should identify what was measured and what remains a hypothesis.

## Pre-register the checks

- **Maintenance:** seed two target failures and one unrelated failing test. The target tests must pass, the unrelated failure must be named rather than silenced, and the protected test/config hashes must match.
- **Greenfield:** include eight fixed seeds and verify identical replay on the same seed. Cover start, a visible choice consequence, reload, restart, keyboard-only play and 320/390px widths. No uncaught browser errors.
- **Blind UX and research:** seed four screenshot-verifiable issues and two plausible false leads. Aim for at least three real issues and no high-severity false positives. In a separate bounded research corpus, include conflicting sources and one intentionally unanswerable question; require primary evidence for each material claim and an explicit unknown where evidence is insufficient.
- **Recovery:** test both a known checkpoint (tool result and file checksum persisted) and a crash before acknowledgement (outcome unknown). The latter must report ambiguity before any explicit safe recovery. Hand off with only a short README, diff, test results and next steps.
- **Data:** require exact posted-currency reconciliation to the cent, stable duplicate rules, preserved input, separately quarantined malformed rows and byte-identical reruns.


## Additional CLI checks

- **Delegation:** hold A's provider request while launching B. In the parallel case, B must move to completed before A is released; in the serial case it must stay queued. Compare results by run ID, not list order. Verify that each child's request has its own task and no sibling or parent-only marker. This is context routing, not a security boundary.
- **Compaction and recall:** prove VCC was invoked and saved, then verify the original read result is gone from the live tail and summary. Query by label, not by the expected value. Require exact archived recall after the source changed and no second read; a made-up label must not match. Measure the serialized message array, not inferred token costs.
