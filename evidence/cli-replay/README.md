# Jouzu 0.2.6: offline CLI regression fixture

Tested on Linux, using the published npm package as installed on Dec 3, 2026. The mock speaks OpenAI Chat Completions SSE on loopback and asks the **real CLI** to call `read`, `edit` and `bash`; it waits for the tool results and checks their IDs, a fresh random nonce, test output and the intermediate file before replying. A separate checker verifies five unseen cases, an exact final file and an unchanged test hash. This is a harness fixture, not a model-quality score.

## Run

Linux with user namespaces, bubblewrap, Git, Python 3 and Node (use the Node version supported by your Jouzu release). In a throwaway folder install Jouzu with npm, then point to that folder, which should contain `node_modules/jouzu`. Never point the fixture at a live checkout or at a folder containing credentials. The runner creates a fresh tmpfs Git repo, mounts the fixture and package read-only, clears the environment and uses a network namespace with loopback only. No model keys, outside network access, production data or external models are used by the fixture.

```sh
npm install --prefix /tmp/jouzu-cli-repro jouzu@0.2.6
export JOUZU_INSTALL_ROOT=/tmp/jouzu-cli-repro
./run happy
./run reopen
./run term
./run resume
./run transient
./run 401
./run 503
FIXTURE_CONTEXT=4096 ./run happy
FIXTURE_CONTEXT=8192 ./run happy
```

### Finding 1: short-context custom provider receives a one-token output cap

In the final two commands the mock captures `max_completion_tokens` from actual requests. A declared context of 4096 yields 1 on each turn; 8192 yields the configured 2048. The mock intentionally ignores the cap so it can finish the separate tool loop. The bundled Pi adapter reserves 4096 tokens before choosing output length. This can look like bad generation or a dead model when the real server obeys the request. Expected: reserve space based on the effective context and prompt, or explain the cap before sending the request. Don't advertise a larger context than a backend actually supports.

### Finding 2: interrupted headless session can return false success

`./run resume` reproduces under `--mode json --print`. The fixture receives the checkpoint edit's tool result, sees that edit on disk, and holds the next response. It then sends SIGINT and reopens the same session with an explicit continue prompt. In 0.2.6 the second process exits 0, emits only the session header, and never contacts the provider. The test remains red. Choosing not to replay an uncertain request is reasonable; the CLI should emit a machine-readable hold/recovery status and a suitable non-success signal rather than looking finished. Normal reopen and the equivalent controlled SIGTERM check both resume correctly without redoing the first edit. This report does not assert that interactive Esc has the same behavior. The repository changelog describes related 0.2.7 recovery/status changes; retest before treating this as a current defect.

### Controls

- `happy`: real read/edit/failed test/repair/passing test, with five independent checks.
- `reopen`: exit cleanly at a saved checkpoint, then reopen the exact session.
- `term`: same checkpoint as SIGINT but use SIGTERM; the first process exits 143 and the second completes.
- `transient`: one synthetic 503, then successful retry and the complete tool loop.
- `401`: a structured invalid_api_key response; one request, exit 1, no file edits.
- `503`: persistent upstream 503; four total requests including retries, exit 1, no file edits.
- The runner uses its own independent success criteria; it intentionally exits nonzero for the observed SIGINT false-success reproduction.

Sources: [Jouzu flow control](https://platform.shisa.ai/en/jouzu/docs/#flow-control) and [0.2.7 changelog](https://github.com/shisa-ai/jouzu/blob/main/CHANGELOG.md#027---2026-12-03).

In the raw result, `failures` lists problems in the replay provider or the test transport. Inspect `exact_final`, the hidden-check count and the CLI exit separately for the product outcome. An empty `failures` array does not mean that the fixture task finished.
