# Can Jouzu recover an exact value after reducing the active context?

**Yes in 3/3 fresh sessions**, using Jouzu 0.2.6, Node 24.22.3 and bundled pi-vcc 0.10.2 on Linux. After manual compaction, `vcc_recall` returned a random value from an earlier real `read` tool result. The exact value was absent from the compact summary and from the active model messages before lookup. The source file had been overwritten with a marker and was never read again.

## What we checked

| Check | Observed |
| --- | --- |
| Did real VCC run? | Jouzu RPC returned a successful `compact` response and a `compaction_end` event. The saved session recorded `details.compactor: "pi-vcc"` and the final turn as the retained tail. The provider got **zero** requests during compaction, so it did not supply a summary. |
| Did the context actually shrink? | The normalized serialized message array went from **17,489 to 6,384 UTF-8 bytes** in every repetition, comparing the last pre-compaction request with the first request after it. Pi reported an estimated 4,898→2,190 tokens. These are not full HTTP request sizes, actual inference tokens, or billing figures. |
| Could the answer have remained in context? | The original read result stayed in the saved archive but was before the retained tail. Its tool-call receipt and exact nonce did not appear in the retained provider messages or the summary. |
| Was the value recovered from session history? | A first `vcc_recall` query for a fresh nonexistent key returned no match. A second query searched by the label `archive-id`, not the value. The actual tool reply contained the exact original random nonce. The final answer copied the value from that reply. Each run issued one `read` call total. |

The [run records](observed-results.json) include each UTC start, wall time, distinct synthetic nonce digest, final-answer digest, recall receipt digest, and provider request trace. The original and final digests match in each run; the original digest differs across runs. No raw session logs are published.

## Separate twice-compacted control

In [one additional fresh run](second-compaction.json), we added new filler after the first compaction and compacted again before doing either lookup. Two distinct saved `pi-vcc` entries and completion events were verified; the second cut retained a new final turn. No provider summary request occurred. The normalized message array went from 17,344 bytes before the second cut to 8,928 after it. The answer was still absent from the summaries and live context, and the original nonce was recovered exactly without a second file read. The missing-label control again returned no match. This is one repeat of the second-compaction path, not another row in the 3/3 primary result.

## Reproduce

Linux with user/network namespaces, Bubblewrap, Python 3 and Node compatible with Jouzu:

```sh
npm install --prefix /tmp/jouzu-vcc-repro jouzu@0.2.6
JOUZU_INSTALL_ROOT=/tmp/jouzu-vcc-repro ./run 3
JOUZU_INSTALL_ROOT=/tmp/jouzu-vcc-repro ./run 1 --twice
```

The fixture creates a fresh synthetic project, home and session for every repetition. All access to the provider stays in a private loopback network namespace. Mount a dedicated npm prefix, not one containing a private repository or credentials. The fixture deliberately disables automatic compaction and invokes the real RPC `compact` command with `customInstructions: "__pi_vcc__ keep:1"`. That exercises the same bundled compactor selected by the `/pi-vcc keep:1` marker; it does not run the interactive slash command or the agent's compact tool.

## Limits and follow-up

This proves one archive-to-tool recall path, not autonomous model memory. The scripted provider chose the tool and copied its verified output. This test did not measure when real models choose recall, automatic rollover, correctness across branch edits or longer compaction chains, large unrelated histories, or the default summary path without VCC. A practical next check is to add several conflicting near-match records and have a tool-capable model choose the lookup, while still failing if the correct value is present in the active context before the call.
