# How to read these tests

Each scenario has three distinct pieces: the input fixture, the Jouzu run, and the independent check. The fixture is public and synthetic. A scripted loopback provider can tell us whether a real Jouzu process executed the requested tools, propagated errors, restored history, or wrote the expected artifact. The same setup cannot tell us whether a model would have chosen those actions. Read the scenario's "what this proves" section before treating green checks as an agent score.

## Result labels

- **Harness verified:** observed in the actual CLI through a tool event, process exit, provider request, or change on disk. Where appropriate a separate checker scored the result.
- **Harness failure:** the expected CLI observation did not occur. Keep the exact version, request shape and controls. Do not assume the maintainers intended the same behavior.
- **Model observation:** tied to a specific model, rendered prompt, task and budget. Do not generalize to Jouzu or hosted models.
- **Environment blocked:** the run did not reach the behavior being tested. A browser or network restriction is not product evidence.
- **Not run:** a person, device, provider or configuration was not tested. This is not a pass, failure, or prediction.

Repeats use fresh fixture data or a fresh session as specified. A two-part score such as `5/5 across 3 runs` means five correlated acceptance checks in each run, not fifteen distinct tasks. Wall times are useful for local diagnosis only. Keep observed failures in the artifact, even if a later control is green.

## Reproduction prerequisites

Use the Jouzu npm version listed by the scenario. The replay provider runs on loopback with no API account. Some runners require Linux namespaces and bubblewrap; follow each runner's requirements and never point these fixtures at a live checkout. A separate browser or model layer is only needed where the scenario lists one. Keep grader data out of model-visible inputs when reproducing a blind model test.
