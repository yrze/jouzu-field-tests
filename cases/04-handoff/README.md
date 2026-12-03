# After Ctrl-C, did the next prompt actually run?

Jouzu 0.2.6 returned exit code 0 when we reopened an interrupted print session with a new requirement. It emitted the session header and stopped. No provider request arrived, no test ran, and the file still lacked the requested change. We reproduced this with a SIGINT delivered directly to the headless CLI process, not with a keyboard in the interactive TUI.

| Where the builder stopped | First process | Amended prompt executed | Visible tests | Independent checks |
|---|---:|---:|---|---:|
| End of an ordinary turn | 0 | 3/3 | Pass | 7/8 |
| SIGTERM after Jouzu delivered the edit result to the provider | 143 | 3/3 | Pass | 7/8 |
| SIGINT at the same point | Signal 2 | **0/3** | Fail | 5/8 |
| SIGTERM after a shell write, before the provider received its result | 143 | 3/3 | Pass | 7/8 |

Each row contains three fresh runs with the same scripted provider. The JSON records now include a UTC start time and separate hashes of the synthetic builder and reviewer session IDs. In every run the first edit reached disk and the reopened process returned 0. The counts describe repeatability on this build, not a failure rate across users.

## What changed between sessions

The builder added Enter to a synthetic game's diary controls. The next prompt added Space, kept touch at narrow and wide widths, and ruled out unrelated keys. The fixture's visible tests use a 375-pixel mobile width; a separate oracle also exercises width 320. The original program already rejected taps at exactly 320. The provider was deliberately scripted to leave that boundary unchanged. That missed check belongs to the fixture, not to Jouzu. The two additional failures after SIGINT are the missing Space action on desktop and mobile.

For the fourth row, a shell command writes the Enter change and appends one line to a receipt before sleeping. We send SIGTERM as soon as the receipt exists, before the provider receives a tool result. On reopening, Jouzu supplied an abort/cancel tool record. Our replay provider **explicitly re-read** the file before making the next edit. The receipt stayed at one line. An aborted command may have already changed disk; this is evidence for a recovery strategy, not a general exactly-once guarantee.

## What the cold reviewer could see

After each reopen, a **new Jouzu process** got a fresh session ID, home and mount namespace. Its project directory contained just four read-only files: the task and acceptance criteria, the actual source diff, the test/oracle output, and next steps. The first builder's transcript, project and unique scratch marker were unavailable. The local provider asked the reviewer to read all four files; it got the expected evidence in all 12 runs. Open [one sample packet](artifacts/normal-1.json) under `handoff_packet` to see the full text. The failed-interrupt run has [a different packet](artifacts/interrupt-1.json).

The packet already listed the failing inputs. This tests whether a fresh reviewer can receive usable evidence, **not** whether an AI independently discovers bugs. The four-file packet is assembled by this test harness. It is not a built-in Jouzu export.

## What to change

For `--mode json --print --session ID "new instruction"`, test that an accepted instruction reaches a provider turn or gets a clear error and a nonzero exit. A header alone cannot mean success to an unattended caller. Until then, inspect the event stream and verify a work product or terminal assistant result. Don't retry an interrupted write until you've checked what reached disk.

## Run it

Linux with unprivileged user namespaces, Bubblewrap, Node, Python 3, and an unpacked Jouzu install at `$JOUZU_INSTALL_ROOT/node_modules/jouzu`. We used Node 24.22.3 and Bubblewrap 0.12.0. These are real CLI runs using an OpenAI-compatible SSE stub on loopback. No model, credentials or internet requests are required.

```sh
export JOUZU_INSTALL_ROOT=/absolute/path/to/installation
./run interrupt                 # a full builder → resume → cold review; emits one JSON record
./repeat                        # four cases, three repeats; writes artifacts/*.json
python3 verify.py               # checks that the evidence for every run is complete
python3 verify.py --require-forward-progress  # exits nonzero on the reproduced SIGINT issue
```

The evidence check and the product gate answer different questions. A complete artifact can document a failed recovery. Each JSON file records both process exits, the resume event histogram, provider-request trace, session entry types, disk state, input-level misses and cold-reader checks. No private session contents, raw home directories or real model outputs are published.
