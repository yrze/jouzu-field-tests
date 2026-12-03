# Review this report with an AI

Start with [REPORT.md](REPORT.md). Check [METHODOLOGY.md](METHODOLOGY.md), then open [RUN_INDEX.json](RUN_INDEX.json) and the linked observed results or reproduction scripts for the claims you want to use. The original two findings and local-model controls are in the parent README; report the Jouzu version for each claim.

Suggested prompt:

> Read REPORT.md and METHODOLOGY.md, then inspect the linked run records. I maintain the Jouzu CLI. Which three findings have the strongest evidence and matter most to a CLI user? For each, give the version, reproduce steps, expected and observed behavior, and a small regression test I'd add. Separate scripted-harness evidence, actual model behavior, external grading, and untested claims. Say when a finding needs a fresh run on a newer release. Don't infer product capability from a canned provider response. End with the single follow-up experiment you'd run first.

The benchmarks exercise public synthetic inputs. Any example credentials are intentionally dummy values. No private project data or production logs are needed to repeat the runs.
