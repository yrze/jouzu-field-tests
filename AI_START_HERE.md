# Review the Jouzu field tests with an AI

Read [REPORT.md](REPORT.md) first. Use [the evidence index](evidence/INDEX.json) to open the seven case write-ups and the cited run records. Paths in the index are relative to the repository root. See [methodology](evidence/METHODOLOGY.md) if you need to distinguish the test arms.

## Prompt to copy

> I maintain the Jouzu CLI. Read REPORT.md and evidence/INDEX.json, then inspect the run records for any claim you use. Which three findings matter most to someone using or integrating Jouzu? For each, give the tested version, reproduction steps, expected versus observed behavior, and one regression test or documentation change. Separate CLI behavior, model behavior, and environment limitations. A scripted provider can verify tool execution and state handling; it cannot show that a model would choose the same actions. Flag anything that still needs a retest on a newer release. Finish with the one check you would run first.

If your AI cannot fetch the repository, give it `REPORT.md` and `evidence/INDEX.json` with the cited JSON/JSONL files. The raw files contain synthetic records; no private logs or account access are needed.
