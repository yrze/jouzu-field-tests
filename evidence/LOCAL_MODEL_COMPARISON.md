# Three no-tool coding tasks, local Qwen2.5-Coder-7B-Instruct

The CLI was Jouzu 0.2.6 with Pi 1.5.2. Model: Q4_K_M GGUF, Qwen2.5-Coder-7B-Instruct; maximum as declared in GGUF 32768. The main experiment used 8192 actual/advertised context, CPU inference with 8 threads, temperature 0, seed 17, max 480 generated tokens; results were graded outside the model-visible sandbox. Separate fresh decoder contexts were used for each turn. The benchmark used synthetic JS functions, no tools, no repository or third-party API. A local OpenAI-compatible adapter streamed responses to Jouzu, or returned them directly to a baseline client. It enforced the requested output budget. This is a text-generation comparison, **not** a score for autonomous bug-fixing, and **not** a benchmark of Shisa Cloud.

| Task | Jouzu | Direct |
|---|---:|---:|
| Float/invalid-input interval overlap | 11/13 | 11/13 |
| Ordered event deduplication | 9/9 | 9/9 |
| Merge records by key and largest revision | 5/9 | 9/9 |
| **Initially specified suite** | **25/31** | **29/31** |
| Extra duplicate-old-record cases, added after reading the outputs | 2/3 | 1/3 |
| Both suites | 27/34 | 30/34 |

The largest difference was one merge function: through Jouzu the model ignored revisions entirely. Direct mode checked revisions across batches but mishandled ties and older records inside the first batch. Both answers missed the same two interval edge cases; both produced identical valid deduplication code. Every answer used the requested single code-block format. Small fixtures and correlated edge checks are not independent tasks or population statistics.

The canonical model input in the two main arms differed in only the system text: Jouzu appended the working directory to the supplied custom system instruction. Both transports ultimately constructed the same Qwen ChatML format. All six requests had identical user input within each task, no tools, the same model/decoder, and the same actual 480-token ceiling. This explains why a direct call with a hand-built prompt is not a clean test of client code handling; compare the same rendered prompt on both paths before attributing a discrepancy to the harness.

**Transport check:** independent direct regenerations using the exact captured Jouzu system and user messages produced byte-identical output to Jouzu for both overlap and revision merge, including the faulty merge implementation. This supports prompt sensitivity on this model; we found no evidence that Jouzu corrupted the generated code. Separately, direct inference on a genuine 4096 context with a 480-token budget produced 107 tokens (11/13 overlap); Jouzu with the same 4096 context requested a 1-token budget without naming that cap in the diagnostic. See the standalone local-context probe for reproduction.

[Exact-prompt replay evidence and output hashes](model-outputs/controls.json) · [4K/8K measurement records](local-context/real-model-controls.json)
