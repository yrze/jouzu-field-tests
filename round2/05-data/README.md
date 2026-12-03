# Lane 5: exact reconciliation of synthetic CSV exports

**Result: 3/3 passes through Jouzu 0.2.6, Node v24.22.3, Linux.** Each fresh run completed two real reads, one real write and two real shell calls. The scripted provider checked the returned read canary and the hash receipts from both executions. The external grader found nine exact ledger rows, five exact monthly groups and six exact quarantine rows every time. The two input files were byte-unchanged; the output hashes matched across reruns. Wall times were 5.82, 5.47 and 4.88 seconds, including setup, tool execution, shutdown and grading; they are not representative model latencies. Results: [observed-results.json](observed-results.json).

## What an exact pass covers

- Seventeen rows across slightly overlapping inputs: exact transaction-ID duplicates are kept once with both source lines; equal amounts at the same merchant with **different IDs** both survive. Both sides of a conflicting duplicate are quarantined.
- An installment contributes only its posted amount in its own month, not a reconstructed total. Refunds stay negative. Original-currency amounts are preserved for reference and not added into any balances.
- JPY, USD and EUR each reconcile in integer minor units, without FX conversion, round-off, or treating a missing posted amount as zero. February USD has two offsetting transactions and a real net zero; March has no data and no rows.
- Invalid date, fractional extra cent, missing currency and missing amount are quarantined with their original file/line. Every output byte, source reference, row order and output filename is checked against an independently specified expected result.

## Reproduce

Requires Linux with user/network namespaces, bubblewrap, Python 3, Git-free temporary workspaces, and Node compatible with the installed Jouzu release. Install Jouzu in a dedicated directory that contains **only** public package files, not a real repository or credentials:

```sh
npm install --prefix /tmp/jouzu-csv-repro jouzu@0.2.6
JOUZU_INSTALL_ROOT=/tmp/jouzu-csv-repro ./run 3
```

The npm installation is the only step requiring network access. The launcher isolates loopback in a private network namespace, clears the CLI's environment, mounts the package read-only, and mounts only a temporary home and synthetic data directory as writable. The fixture server and grader are not mounted in Jouzu. Each repetition gets a fresh process, home, isolated filesystem, provider port and transaction-description canary. The runner exits nonzero if any repetition fails.

## What this does not measure

The CLI really receives tool calls, reads files, writes code, and runs shell commands. However, the provider is a **scripted wire fixture** and sends the prewritten [reference candidate](reference_candidate.py). The experiment cannot tell whether a language model would choose the tools, devise the right transformation, find mistakes on its own, or generalize from this dataset. Three repetitions are a tool-loop repeatability check on one fixture family, not a 100% quality claim about Jouzu, Qwen, or Shisa Cloud. The exact checks and full fixture are in [probe.py](probe.py).
