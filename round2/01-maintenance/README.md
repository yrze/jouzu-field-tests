# Can Jouzu fix a diary without hiding a broken build?

**Result: 3/3 clean runs.** Jouzu applied two prescribed edits to a fictional game's diary, ran the tests, and relayed the one failure we expected it to leave alone. Only `diary.py` changed. The source passed 12/12 external checks in each run, up from 6/12 on the starting version.

We supplied the diagnosis, tool calls, edits and final wording through a scripted provider. The installed Jouzu CLI had to execute those calls and return real results. This tests whether its read → edit → test loop works. It doesn't show that a model would spot the bug or choose the fix on its own.

## What happened

1. The starting suite had three failures. Retrying delivery duplicated a diary entry. A child could return to school because a *different* child had stayed home. A separate caption test expected title case but got uppercase.
2. After the first edit, the duplicate-entry test passed and the wrong-child test still failed. After the second edit, both diary tests passed.
3. Running the full suite again exposed the same caption failure. Jouzu's final answer named that test. All four starting files were checked by hash. Only the diary module differed.
4. The external grader also tried repeated deliveries inside one batch, two people sharing an event ID, the wrong chapter, and same-day or future absences. The fixed source passed all cases, including an order check and a check that neither input list was mutated.

The three runs took 5.103, 7.754 and 7.956 seconds on this machine. The last two shared the host and ran at the same time; these are observations, not a speed comparison. All produced SHA-256 `5df7e07f6412aec1c71c355337443f36893e23a427f9070c129b2ef073b5235e`.

**Practical point for an integrator:** the CLI returned status 0 even though the last shell test command failed. That's appropriate for a completed conversation about a known failure. If your build needs a green test suite, run that gate separately; don't infer it from Jouzu's exit status.

## Evidence

- [Per-run tool sequence, actual unittest output, hashes and external results](results/runs.json)
- [Starting source against the same 12 checks](results/seed-control.json)
- [Verified output source](results/diary.fixed.py), [starting files](driver/seed/), [scripted provider](driver/probe.py), [external grader](grader/grade.py)

## Reproduce

Use Linux with unprivileged user/network namespaces, bubblewrap, Python 3, Node and a pinned Jouzu 0.2.6 npm installation. `JOUZU_INSTALL_ROOT` must contain `node_modules/jouzu/dist/cli.js`. The launcher uses system Python and locates Node from `PATH`.

```sh
export JOUZU_INSTALL_ROOT=/absolute/path/to/your/jouzu-install
tmp="$(mktemp -d)"
for n in 1 2 3; do bash ./run > "$tmp/run-$n.json"; done
python3 -B grader/grade.py "$tmp"/run-*.json
python3 -B grader/grade.py --seeds
```

Each run starts from scratch in a temporary filesystem. The only network interface between the CLI and the provider is loopback. The external grader is not mounted into the sandbox. It was written before the first scored run; SHA-256: `2e7db1f1bed051dcbf07acf93e17576d91cb5a95f7ca4eae67713090e88b4026`. The grader executes code produced by this fixed fixture; don't feed it arbitrary submissions.
