# Jouzu field-test report

Tested December 3, 2026 on Jouzu 0.2.6, Node 24.22.3 and Linux. The npm `latest` tag still pointed to 0.2.6 when we started. All fixtures are synthetic. No Shisa inference or private repository was used in these runs.

## Start here

A scripted loopback provider makes Jouzu execute a predetermined sequence with the CLI's own tools. The grader checks what actually happened, not what the assistant says happened. This tests tool execution, state, and failure reporting. Model and blind-review results are labeled separately.

Two confirmed findings on 0.2.6: [a 4K local context requested one output token](evidence/local-context/), and the [headless SIGINT replay](evidence/cli-replay/) could return code 0 while the requested continuation never ran. An unknown request should not be replayed automatically. A script does need to know that its work did not finish.

## Results by scenario

| Scenario | What the run established | What it did not establish |
|---|---|---|
| [01 Existing-game maintenance](cases/01-maintenance/) | Three fresh runs took two target tests from red to green. All passed 12/12 hidden checks versus 6/12 on the starting code. The unrelated failure stayed visible; only the target source file changed. | The replay supplied the diagnosis. A successful conversational exit did not mean the full test suite passed. |
| [02 Greenfield browser game](cases/02-last-train/) | Three empty Git workspaces produced the intended playable file through CLI tools. Chromium checked the emitted builds across 8 seeds and 4 widths per build, including 360×640, with no page errors. | The provider supplied the game. No independent model-led design or human playtest. |
| [03 Blind UX and bounded research](cases/03-research/) | Six fresh replays returned 18 typed file reads. Chromium confirmed the four seeded UX issues. An outside-harness blind reviewer scored 4/4 UX and 6/6 research, including an unknown value and a stale unofficial source. | File transport is not audit quality. The blind result grades the fixture and reviewer; any model-through-Jouzu observations are reported separately in that lane. |
| [04 Interruption and handoff](cases/04-handoff/) | Clean and SIGTERM reopens advanced 3/3 each. SIGINT reopens advanced 0/3 yet exited 0. In three mid-write SIGTERM runs, Jouzu reported an abort or cancellation. The scripted provider then asked it to re-read the file; the receipt was not duplicated. A fresh reader received all four handoff files in 12/12 runs. | The cold reviewer received the known failure in its packet. This tests handoff, not defect discovery or exactly-once recovery. |
| [05 Non-game data](cases/05-data/) | Three fresh read/write/shell cycles matched the exact ledger, totals and quarantine files. Inputs were unchanged and reruns were byte-identical. | The fixture provided the solution. No live financial data was used. |
| [06 Parallel delegation](cases/06-delegation/) | With concurrency 2, B finished while A was held in 3/3 runs. With concurrency 1, B was queued until A returned, also 3/3. The parent read both results by the correct run IDs in all six. | This tested scheduling and result attribution, not the quality of independent model reviews or an OS isolation boundary. |
| [07 Context compaction and recall](cases/07-context/) | In 3/3 fresh sessions, manual VCC reduced the active message payload from 17,489 to 6,384 bytes without asking the provider to summarize. Recall recovered the exact archived value from a tool result once the source file had been changed; the missing-key control returned no match. One separate run recovered its original value after a second compaction. | The scripted provider asked for recall. The result does not establish when a model would choose it, or how automatic compaction behaves. |

## Supporting CLI controls

[RPC and terminal diagnostics](cases/04-handoff/cli-diagnostics/) support the recovery case. In two RPC runs, the same session exposed terminal outcomes for an upstream 401, cancellation and success. A successful prompt acknowledgement only meant that the request was accepted. Four interactive terminal runs at 80×24 and 120×40 (English and Japanese) displayed the 401; `/status` did not resend the request. The terminal probe measured emitted text, not visual layout, and found one language-choice prompt still in English after choosing Japanese.

[Local-context probe](evidence/local-context/) and [read/edit/test replay](evidence/cli-replay/) are small standalone reproductions. In the former, a configured output limit of 480 fell to 1 at a real 4096-token context. The [three local-model repeats](evidence/local-context/real-model-controls.json) are separate from the portable wire probe. At a real context of 8192, the cap was 480. [The upstream Pi 1.7.0 source](https://github.com/earendil-works/pi/blob/v1.7.0/packages/ai/src/api/simple-options.ts#L14-L32) still shows the fixed 4096-token reserve. That is a source observation, not a Jouzu 0.2.7 runtime result.

## What we observed in the model

Qwen2.5-Coder 7B, with the evidence supplied as text and tools off, scored 5/6 for research and 2/4 for UX in one run per packet. It missed why the later flyer was unreliable and overlooked the missing focus indicator and low contrast. A separate, blind Astra Ultra reviewer outside Jouzu scored 6/6 and 4/4. These are fixture-level observations with different models and surfaces, not a ranking or a measure of CLI quality. [Inputs, scoring and caveats](cases/03-research/).

The [matched-prompt transport control](evidence/model-outputs/controls.json) reproduced Jouzu’s emitted code byte for byte in two direct runs, including a faulty implementation. That supports prompt sensitivity in this fixture; it does not establish a wider model or CLI quality gap.

## What to change first

1. **Make operation disposition explicit.** A request can be accepted and later fail, stop, or wait for recovery. Keep acceptance separate from completion and publish machine-readable outcomes. RPC already records the terminal disposition; document that the `prompt` acknowledgement is only a receipt. In print mode, emit a structured hold and return nonzero when a requested continuation is withheld. Regression: cover completed, failed, cancelled and held outcomes against the loopback provider.
2. **Show the effective budget before the model runs.** Include model ID, provider, configured context, and outgoing output cap in a diagnostic event. For a local provider, use a reserve that leaves room at its real context size; warn if no workable output budget remains. Regression: run the same prompt at valid 4K and 8K configurations and assert what reaches the wire.
3. **Capture the evidence needed for a second opinion.** Keep tool IDs, exit status, saved checkpoint and file diff together in a small user-controlled export. Include a way to strip original paths, full prompts and data. This would let a maintainer distinguish a missing tool result from a model that ignored a valid one.

Related upstream work: the [0.2.7 changelog](https://github.com/shisa-ai/jouzu/blob/main/CHANGELOG.md#027---2026-12-03) describes changes to recovery visibility and structured status. These results do not say whether the same behavior remains in 0.2.7.

The [game design notes](cases/02-last-train/DESIGN_REFERENCES.md) explain the Inkle and Godville references without treating them as playtest evidence.

For the fixture method and limits, see [Methodology](evidence/METHODOLOGY.md). For an AI review, use [the prompt and reading order](AI_START_HERE.md). The [run index](evidence/INDEX.json) lists the evidence files and their hashes.

## Next checks

Re-run the headless recovery and budget probes on a newer published build. Use a tool-capable model for a blind maintenance run and an independently generated game, then test that game with uncoached people. These are open follow-ups, not results. The [pre-run test criteria](evidence/TEST_CRITERIA.md) distinguish them from the checks already reported.
