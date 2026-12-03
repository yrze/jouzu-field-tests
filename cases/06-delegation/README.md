# Native child agents: parallel versus queued

Two Jouzu 0.2.6 child agents read separate files. Each received a different assignment, a different role instruction, and a different fixture receipt. We used a local scripted provider to control who could finish first, then checked what the parent actually got back.

| Concurrency | What the scheduler did | What the parent received |
| --- | --- | --- |
| 2 | B started while A's first request was still open. B completed before A was released, in 3/3 runs. | Two complete output reads, one per correct run ID, in 3/3 runs. |
| 1 | B was queued while A was running. Its first request did not start until A had returned its result, in 3/3 runs. | The same two correctly attributed output reads in 3/3 runs. |

The two lanes had distinct child session IDs and distinct run IDs. Each child saw its own assignment and role instruction; the parent-only and sibling-only markers never appeared in the child's provider requests. Each child read its own relative `receipt.txt` from the selected workspace, and the parent returned both receipts exactly once in its final answer. Jouzu persisted two terminal observation receipts and marked both runs handled in every trial. There was no automatic completion message after the explicit reads.

## How the timing was proven

The stub held A's first HTTP request open while the real CLI launched B. In the parallel case, only a native `subagent list` result with B completed and A still running opened the gate. With the limit set to one, the gate opened after the CLI reported B queued. The provider traces record when each request arrived and when the stub started sending each tool call or final answer. Every run used new synthetic markers and sessions.

The parent used Jouzu's [documented delegation tool](https://github.com/shisa-ai/jouzu/blob/main/docs/subagents.md) for `roles`, `launch`, `list`, and `read`. It correlated each read with the actual ID returned by launch. The child file contents were not passed in either assignment; the stub had to see an actual file tool result before supplying the child's answer.

## Scope

This checks scheduling, context routing and explicit completion reads. It does not test how well independent language models reason, whether a long-running interactive session sends automatic completion notifications, or whether multiple writers can safely edit the same files.

The review roles had only the built-in `read` tool. Bundled extension tools were still advertised, as the docs describe. The roles and working directories are not OS isolation boundaries. We ran the entire fixture in one loopback-only namespace with synthetic files and no real account, repository or model.

## Reproduce

Linux with unprivileged user namespaces, Bubblewrap, Node, Python 3, and a Jouzu install at `${JOUZU_INSTALL_ROOT}/node_modules/jouzu`. We tested Jouzu 0.2.6 on Node 24.22.3 and Bubblewrap 0.12.0.

```sh
export JOUZU_INSTALL_ROOT=/absolute/path/to/installation
./run parallel              # one CLI trial, JSON to stdout
./run serial                # same trial, native concurrency cap of one
./repeat                    # three independent runs in each mode
python3 verify.py           # verifies IDs and event order in the JSON records
```

Start with [one parallel trace](artifacts/parallel-1.json) and [one sequential trace](artifacts/serial-1.json). The `states` field shows native scheduler transitions, `reads` ties the observed outputs to their run and session IDs, and `traces` gives the order on the provider side.
