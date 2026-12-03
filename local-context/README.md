# Jouzu 0.2.6: a short local request is capped at one token

Run `python3 local-context-probe.py` with Jouzu available on PATH (or `--jouzu /path/to/jouzu`). No login, previous config or GPU needed. It makes two **unmodified Jouzu CLI** runs with disposable homes, no session, skills or tools, and an OpenAI-compatible stub bound only to localhost. The placeholder API key is not a credential. The stub prints the cap chosen by the real CLI, and deliberately returns `finish_reason: length` for a 1-token budget. It does not simulate model quality.

The field under test is `providers.offline.models[0].contextWindow` in the session's `.config/jouzu/agent/models.json`. All else stays fixed, including `maxTokens: 480` and a short two-sentence request. See `observed.jsonl` for the measured result (tested 0.2.6, Pi 1.5.2).

Using an actual Qwen2.5-Coder-7B-Instruct GGUF model through the same API shape produced the corresponding result: with a real and declared 4096-token context, the CLI requested one token, the model stopped for the token limit and the CLI exited 1 with no output; with a real and declared 8192-token context the CLI requested a 480-token allowance, generated a 67-token response and exited 0. The GGUF advertises a maximum of 32,768. This is not a claim about Shisa's hosted models.

Cause in the tested installation: `@earendil-works/pi-ai/dist/api/simple-options.js:clampMaxTokensToContext` reserves at least 4096 tokens before it computes remaining output. The 1-token floor then wins at a declared 4096. Pi v1.7.0 [source](https://github.com/earendil-works/pi/blob/v1.7.0/packages/ai/src/api/simple-options.ts) still has this rule; the [0.2.7 changelog](https://github.com/shisa-ai/jouzu/blob/main/CHANGELOG.md) lists an upgrade to Pi 1.7.0, but this standalone experiment did not run Jouzu 0.2.7.

Suggested fix: size the safety margin for short local windows or make it provider-specific, and expose the effective output allowance and cause when it is unusably small. Avoid telling users to declare a larger window than their runtime actually allocates.
