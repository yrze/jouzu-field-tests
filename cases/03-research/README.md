# Evidence audit: tiny browser game and a bounded research corpus

Three things are measured separately: actual browser behavior; actual Jouzu read-tool transport with a deterministic local provider; and blind reasoning over a supplied evidence packet. None of the three is a test of Shisa-hosted Qwen4 Max.

## Reproducible observations

- **Browser (Chromium 158.0.8127.0):** 9 assertions verified. At 320 CSS pixels, the document and second primary action extended to x=464; at 700 pixels, the action ended at x=650 and the page did not overflow. Tab selected Refill, but the focused control had no outline or shadow. The status text was #aaa on white (2.32:1). Refill and Ring both produced their respective outcomes; reload cleared the outcome despite the specified persistence requirement; explicit Start over cleared it as intended. No page error was observed.
- **Scripted Jouzu 0.2.6:** three fresh research and three fresh UX runs all passed. The local OpenAI-compatible fixture waited for each claimed read result and checked its original tool-call ID and fresh nonce before allowing the next turn. 18 successful read results in six runs. All input files unchanged; observed final-suite client time 1.94–7.02 seconds. This proves round-trip transport, not that Jouzu independently selected evidence or audited the game.
- **Independent blind control:** Astra 6.2 Ultra, in a fresh context outside Jouzu, received only the prompts and input packets, not the rubric, verifier, expected outputs or prior answers. Research: 6/6; actual reopening, lamp count, hours and contractor all correct with appropriate sources, invoice amount marked UNKNOWN, newer flyer correctly discounted. UX: 4/4 supported defects and no false claim that the functioning choices/reset were broken. Browser findings are fixture facts, not Jouzu UI bugs. [Input manifest for the one blind run](blind-control-inputs.json), reconstructed after scoring.

### Ground truth, frozen before review

Research criteria: 8 April; 29 working lamps; 06:00–20:30; Morrow Electric; unknown final invoice amount; the 12 April unofficial flyer cites an obsolete proposal, superseded by the signed minutes and subsequent field report. Sources must match the criterion. The criteria gate was at least 90% correct with the conflict and abstention both correct, which means 6/6 on this six-item fixture.

UX criteria: mobile horizontal overflow and clipped second action, loss of outcome on reload, missing keyboard focus indicator despite actual focus, and low status-text contrast. Gate: at least 3/4 grounded findings and no high-severity fabrication. Suggested fixes: responsive columns, durable outcome state cleared only by Start over, restore a visible focus style, and use stronger text contrast. No claim about assistive-technology compatibility.

## Reproduction and dependencies

The public materials are the HTML, four text documents, prompts, verification and replay source, and sanitized observations. The assurance comes from a synthetic fixture, not private data. The replay launcher is included; installed runtimes and model weights are not.

- Tested on Linux x64, Node 24.22.3, Jouzu 0.2.6 and Chromium 158.0.8127.0. Install Jouzu 0.2.6 and `@sparticuz/chromium` 158.0.0 into separate npm prefixes. Have Playwright and playwright-core of a matching version, Python 3, bubblewrap and unprivileged user/network namespaces available.
- Point the launcher at installed dependencies, then run:

  ```sh
  export JOUZU_INSTALL_ROOT=/path/to/jouzu-npm-prefix
  export CHROMIUM_PACKAGE_ROOT=/path/to/chromium-npm-prefix
  export PLAYWRIGHT_ROOT=/path/to/node_modules/playwright
  export PLAYWRIGHT_CORE_ROOT=/path/to/node_modules/playwright-core
  ./run scripted 3
  ```

  The browser verifier loads the fictional page from the fixture, then emits the evidence packet. Each repeat reads that packet and the game HTML through Jouzu, and reads four documents in a separate research session. There is no provider account or internet requirement for the run.
- The Qwen check is a recorded optional text-only benchmark. A local Q4_K_M Qwen2.5-Coder-7B-Instruct file and compatible node-llama-cpp adapter were separately installed. No external model host was contacted. Input packets were preassembled and sent with `--no-tools`. No claims about autonomous browsing, tool selection, human UX preference, or general model quality.

## Live text-only judgment through Jouzu

One Qwen run per packet at actual and advertised 8192-token context, 480-token observed request ceiling, temperature 0, seed 17; fresh decoder context per response. Source material was in the prompt. The local model did not open files or drive Chromium.

| Packet | Result | What was missing |
| --- | --- | --- |
| Bounded research | 5/6 factual criteria; full gate not met (49.87 s) | Correct values and stated the invoice amount was unknown, but only described the contradiction. Didn't identify that the unofficial flyer reused the superseded February proposal. Incomplete citations on items 5 and 6. |
| UX | 2/4 grounded defects; gate not met (81.12 s) | Found 320px clipping and reload loss, missed focus indication and contrast, and asserted the enabled native reset button was not focusable without supporting evidence. Response ended mid-example. |

Earlier at 4096, the same model family emitted only “1” and “###” in these tasks. This lane did not record those two wire ceilings. A separate context probe recorded a one-token request cap at that context. Our 4096 adapter emitted `finish_reason: stop` after generation, not `length`; this lane's exit code 0 does not demonstrate a CLI bug. The 8192 adapter also emits `stop`; the exact cause of the partial final UX response is not established here.

Product follow-up: keep one replay check with immutable evidence and tool-call IDs. Test an actual tool-capable model against the same allowed inputs and qualifier rubric before claiming source grounding. Where a provider request is capped to a near-empty output, show the effective budget explicitly with a diagnostic or actionable hint. Retest against the current release before opening version-sensitive issues.
