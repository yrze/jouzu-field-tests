# Jouzu field tests: round 2

Tested December 3, 2026 on Jouzu 0.2.6, Node 24.22.3 and Linux. The npm `latest` tag still pointed to 0.2.6 when we started. All fixtures are synthetic. No Shisa inference or private repository was used in these runs.

## Start here

A scripted loopback provider makes Jouzu execute a predetermined sequence with the CLI's own tools. The grader checks what actually happened, not what the assistant says happened. This tests tool execution, state, and failure reporting. Model and blind-review results are labeled separately.

Two findings from the first round apply to 0.2.6: [a 4K local context requested one output token](../local-context/), and the [headless SIGINT replay](../cli-replay/) could return code 0 while the requested continuation never ran. An unknown request should not be replayed automatically. A script does need to know that its work did not finish.

## Results by scenario

| Scenario | What the run established | What it did not establish |
|---|---|---|
| [01 Existing-game maintenance](01-maintenance/) | Three fresh runs took two target tests from red to green. All passed 12/12 hidden checks versus 6/12 on the starting code. The unrelated failure stayed visible; only the target source file changed. | The replay supplied the diagnosis. A successful conversational exit did not mean the full test suite passed. |
| [02 Greenfield browser game](02-last-train/) | Three empty Git workspaces produced the intended playable file through CLI tools. Chromium checked the emitted builds across 8 seeds and 4 widths per build, including 360×640, with no page errors. | The provider supplied the game. No independent model-led design or human playtest. |
| [03 Blind UX and bounded research](03-research/) | Six fresh replays returned 18 typed file reads. Chromium confirmed the four seeded UX issues. An outside-harness blind reviewer scored 4/4 UX and 6/6 research, including an unknown value and a stale unofficial source. | File transport is not audit quality. The blind result grades the fixture and reviewer; any model-through-Jouzu observations are reported separately in that lane. |
| [04 Interruption and handoff](04-handoff/) | Clean and SIGTERM reopens advanced 3/3 each. SIGINT reopens advanced 0/3 yet exited 0. Three mid-write SIGTERM runs recovered using an explicit disk re-read and did not duplicate a receipt. A fresh reader received all four handoff files in 12/12 runs. | The cold reviewer received the known failure in its packet. This tests handoff, not defect discovery or exactly-once recovery. |
| [05 Non-game data](05-data/) | Three fresh read/write/shell cycles matched the exact ledger, totals and quarantine files. Inputs were unchanged and reruns were byte-identical. | The fixture provided the solution. No live financial data was used. |
| [06 CLI diagnostics](06-cli-ux/) | In RPC, an acknowledged prompt could end in a provider error, be aborted, or complete normally. All three dispositions appeared in the final assistant record without changing the session. Four real PTYs at 80×24 and 120×40 (English and Japanese) displayed the 401; /status worked without retrying the provider. | The terminal checks tested emitted text, not visual layout. They also surfaced one English language-choice prompt after Japanese was selected. |

## What we observed in the model

Qwen2.5-Coder 7B, with the evidence supplied as text and tools off, scored 5/6 for research and 2/4 for UX in one run per packet. It missed why the later flyer was unreliable and overlooked the missing focus indicator and low contrast. A separate, blind Astra Ultra reviewer outside Jouzu scored 6/6 and 4/4. These are fixture-level observations with different models and surfaces, not a ranking or a measure of CLI quality. [Inputs, scoring and caveats](03-research/).

## What to change first

1. **Make operation disposition explicit.** A request can be accepted and later fail, stop, or wait for recovery. Keep acceptance separate from completion and publish machine-readable outcomes. RPC already records the terminal disposition; document that the `prompt` acknowledgement is only a receipt. In print mode, emit a structured hold and return nonzero when a requested continuation is withheld. Regression: cover completed, failed, cancelled and held outcomes against the loopback provider.
2. **Show the effective budget before the model runs.** Include model ID, provider, configured context, and outgoing output cap in a diagnostic event. For a local provider, use a reserve that leaves room at its real context size; warn if no workable output budget remains. Regression: run the same prompt at valid 4K and 8K configurations and assert what reaches the wire.
3. **Capture the evidence needed for a second opinion.** Keep tool IDs, exit status, saved checkpoint and file diff together in a small user-controlled export. Include a way to strip original paths, full prompts and data. This would let a maintainer distinguish a missing tool result from a model that ignored a valid one.

Related upstream work: the [0.2.7 changelog](https://github.com/shisa-ai/jouzu/blob/main/CHANGELOG.md#027---2026-12-03) describes changes to recovery visibility and structured status. These results do not say whether the same behavior remains in 0.2.7.

The [game design notes](DESIGN_REFERENCES.md) explain the Inkle and Godville references without treating them as playtest evidence.

For the fixture method and limits, see [Methodology](METHODOLOGY.md). For an AI review, use [the prompt and reading order](AI_REVIEW.md). The [run index](RUN_INDEX.json) lists the evidence files and their hashes.
