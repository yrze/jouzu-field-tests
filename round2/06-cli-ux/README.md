# What an RPC client sees when a turn fails

**Question.** Can a client tell “accepted” from “finished” and keep the same session after an upstream error or a cancellation?

**Result.** Yes, on Jouzu 0.2.6. The same running process handled three turns against a local OpenAI-compatible fixture:

| Input | What happened | What the client could observe |
| --- | --- | --- |
| Request rejected with HTTP 401 | No assistant answer | The prompt receipt said `success: true`. The assistant message ended with `stopReason: error` and retained the 401 detail. |
| Request held open; RPC client sent `abort` | Turn cancelled | `get_state.isStreaming` was true while waiting; the assistant message ended with `stopReason: aborted`. |
| Japanese/English prompt; fixture returned a mixed-language answer | Turn completed | The original Japanese text and the exact response were present in message history; `stopReason: stop`. |

The session ID did not change. After every turn the client received an `agent_end` event and the session was idle. The fixture received exactly one request per turn. We repeated the run; both passed.

**For client authors:** treat a successful `prompt` response as a receipt. Wait for `agent_end`, then inspect the last assistant message. A thin wrapper that checks only the receipt will label the failed request as a success. The documented protocol promises acceptance, not completion. A three-outcome example (completed, cancelled, failed) in the RPC quickstart would save integrators a trip through the event trace.

**Reproduce.** On Linux with Node, Bubblewrap and user/network namespaces available, point `JOUZU_INSTALL_ROOT` at an npm prefix containing `node_modules/jouzu` 0.2.6: `JOUZU_INSTALL_ROOT=/path/to/prefix ./run`. The wrapper makes the filesystem ephemeral and activates only loopback in a new network namespace. The model catalogue, key, error and response are fixtures. [Recorded output](observed.json); [executable probe](probe.py).

**Limits.** This establishes RPC behavior in a live process. It does not establish recovery after killing the OS process, real account authentication, model quality, or Japanese localization.

## Four interactive terminals

We also drove a real pseudo-terminal four times: 80×24 and 120×40, each with a fresh English or Japanese interface selection. All four showed the 401. We typed `/status` after the error; the panel emitted its distinctive `TextGuard` field without hitting the provider again. The process stayed alive. The check reads terminal output; it does not establish that every row fits, that scrolling feels good, or that assistive technology can read the panel.

One small onboarding snag was visible at both widths. Choose **日本語** for the interface and the next question still reads “Response language (number, name, or Enter to accept the interface language)”. The later sign-in prompt does switch to Japanese. Switch languages as soon as the first selection is confirmed; otherwise a new Japanese-speaking user must still interpret another English prompt.

Reproduce with `JOUZU_INSTALL_ROOT=/path/to/prefix ./run terminal`. [Four recorded outcomes](terminal-observed.json) · [PTY driver](terminal_probe.py).
