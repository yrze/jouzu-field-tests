# Jouzu field tests

Independent feedback on **Jouzu 0.2.6** from isolated Linux/Node 24.22.3 runs, with synthetic repositories, public documentation and no cloud credentials. This repository contains test fixtures and results, not Jouzu's code or any private project.

> **Round 2 is available.** [Read the report](round2/REPORT.md), [browse the evidence index](round2/RUN_INDEX.json), or [review it with an AI](round2/AI_REVIEW.md).

## What worked

The actual CLI read a source file, edited it, ran a failing test, repaired the implementation and ran the test again. An independent grader passed five unseen cases and verified that the test file was unchanged. Clean reopen and reopen after a controlled SIGTERM both recovered the checkpoint without repeating the first edit. A one-off 503 recovered; persistent 503s and a structured invalid-key 401 returned nonzero and left the files alone.

## Two reproducible findings

| Finding | Observed on 0.2.6 | What would help |
|---|---|---|
| A local 4K context gets a one-token response cap | With a genuine 4096-token context and configured output limit of 480, Jouzu sent `max_completion_tokens: 1`. A budget-respecting local model stopped after one token in 3/3 runs. At a real 8192 context, Jouzu sent 480 and the same prompt completed. | Make the reserve appropriate to the provider and effective context. Expose the outgoing cap in diagnostics before a viable response becomes impossible. |
| A headless reopen can report success without continuing | Interrupt `--print --mode json` with SIGINT after the edit result reaches the mock provider and while its next response is pending. Reopen the exact same session with an explicit follow-up. In 4/4 trials, the new process returned 0 with a session header only, no provider request, and the unfinished test still red. | Preserve the recovery hold; make it visible as structured status and non-success when running a one-shot automation. Do not silently replay a request with an unknown outcome. |

The 4K behavior traces to Pi's fixed 4096-token safety reserve; it is also present in the upstream Pi 1.7.0 source. That is a source observation, not a Jouzu 0.2.7 runtime result. The [Jouzu 0.2.7 changelog](https://github.com/shisa-ai/jouzu/blob/main/CHANGELOG.md#027---2026-12-03) describes related recovery/status changes; 0.2.7 was not on npm at the time of testing. Interactive Esc, native macOS/Windows, Shisa inference, and unattended long-form coding have not been verified in this report. In particular, an environment egress restriction on the hosted path is not evidence of a Jouzu or Shisa outage.

## Reproduce

- [Short-context wire probe](local-context/) is the quickest check. It uses a loopback provider, with no real model or credentials.
- [CLI replay, recovery and provider-error fixtures](cli-replay/) include exact commands and observed outputs. This scripted provider tests the harness, not the model's ability to pick actions.
- [Local model comparison](LOCAL_MODEL_COMPARISON.md) separates prompt effects from transport. Matching the exact model-visible Jouzu prompt reproduced its outputs byte-for-byte on two direct controls.
- [Next test scenarios](TEST_PLAN.md) is the original specification. The round 2 report says which checks ran and which remain open.
