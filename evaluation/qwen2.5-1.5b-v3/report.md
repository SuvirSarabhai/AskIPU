# MAIT syllabus RAG evaluation

Both modes use direct source extraction for structured questions and otherwise use local Ollama model `qwen2.5:1.5b`, the same prompt and the same 25 questions. Graph adds course-code expansion to Hybrid. Each mode retrieves up to five passages.
Each mode is warmed up with an unscored query. Latency covers retrieval and answering, including generation when used. These questions guided development, so the results measure regression performance only. Memory is the peak sampled combined working set of the app, Ollama server, and its child processes.
The runner evaluates Hybrid first and Graph second. These timings reflect one sequential run, so model and cache state may contribute to the measured difference.
A response scores 1 for accuracy when it answers every requested part with supporting citations, or correctly declines an unanswerable question. A response scores 1 for hallucination if it makes any claim the syllabus contradicts or fails to support. The CSV records the claims and review notes.
Some answers still cite extra passages. An answer can receive credit if the cited passages include sufficient support for every required claim.

| Metric | Before (Hybrid) | After (Graph) |
|---|---:|---:|
| Questions captured | 25/25 | 25/25 |
| Accuracy | 21/25 (84%) | 21/25 (84%) |
| Average response time | 20.51 s | 4.86 s |
| Peak sampled working set | 1618.3 MiB | 1641.0 MiB |
| Responses with hallucinations | 2/25 (8%) | 2/25 (8%) |
| Correct refusals | 5/5 (100%) | 5/5 (100%) |

## How the assistant answered

Direct extraction includes checks for missing course content. Qwen handles the remaining questions. The two groups have different question types, so their scores cannot be compared as a model benchmark.

| Mode | Method | Correct | Mean time |
|---|---|---:|---:|
| Hybrid | Direct extraction | 13/13 (100%) | 0.28 s |
| Hybrid | Qwen | 8/12 (67%) | 42.43 s |
| Graph | Direct extraction | 13/13 (100%) | 0.10 s |
| Graph | Qwen | 8/12 (67%) | 10.02 s |

## Three worst failures

1. **Hybrid Q13**. Qwen confused the standard and fallback degree routes. It suggested a minor or Honours and missed the regular degree exception. Proposed fix — Compare total credits and mandatory credits separately, then evaluate the regular degree exception and its Honours exclusion together.
2. **Hybrid Q18**. The answer claims the credits differ and gives no breakdown of deliverables or approval requirements. Proposed fix — Parse and sum each route separately and require the deliverables, deadline and approving authority before returning a comparison.
3. **Hybrid Q11**. The answer omits the minimum MOOC credit count and July deadline. The cited excerpts also omit the CGPA rule. Proposed fix — Check the draft against the requirements in clauses 10 and 14, including the credit threshold, date and CGPA, and verify citations for each.
