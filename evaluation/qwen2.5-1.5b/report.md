# MAIT syllabus RAG evaluation

Both modes use local Ollama model `qwen2.5:1.5b`, the same prompt and the same 25 questions. Graph adds course-code expansion to Hybrid. Each mode retrieves up to five passages.
Each mode is warmed up with an unscored query. Latency covers retrieval and generation. Memory is the peak sampled combined working set of the app, Ollama server, and its child processes.
The runner evaluates Hybrid first and Graph second. These timings reflect one sequential run, so model and cache state may contribute to the measured difference.
A response scores 1 for accuracy when it answers every requested part with supporting citations, or correctly declines an unanswerable question. A response scores 1 for hallucination if it makes any claim the syllabus contradicts or fails to support. The CSV records the claims and review notes.
Some answers still cite extra passages. An answer can receive credit if the cited passages include sufficient support for every required claim.

| Metric | Before (Hybrid) | After (Graph) |
|---|---:|---:|
| Questions captured | 25/25 | 25/25 |
| Accuracy | 7/25 (28%) | 8/25 (32%) |
| Average response time | 38.64 s | 22.68 s |
| Peak sampled working set | 1605.6 MiB | 1565.9 MiB |
| Responses with hallucinations | 12/25 (48%) | 11/25 (44%) |
| Correct refusals | 2/5 (40%) | 2/5 (40%) |

## Three worst failures

1. **Hybrid Q1**. Hybrid missed the semester row and treated a unit's hours as credits. Proposed fix — Prioritize matching semester rows for credit questions and check that the cited value comes from the credits field.
2. **Graph Q13**. The answer missed the 182-credit fallback despite retrieving page 36. Proposed fix — Retrieve adjacent degree-award clauses together and evaluate the standard rule and fallback before answering.
3. **Hybrid Q22**. Attributed topics from other courses to an undetailed elective. Proposed fix — Distinguish semester-table entries from detailed unit headings, and require matching course and unit evidence before listing topics.
