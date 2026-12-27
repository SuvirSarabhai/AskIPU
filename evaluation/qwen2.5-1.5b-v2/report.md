# MAIT syllabus RAG evaluation

Both modes use local Ollama model `qwen2.5:1.5b`, the same prompt and the same 25 questions. Graph adds course-code expansion to Hybrid. Each mode retrieves up to five passages.
Each mode is warmed up with an unscored query. Latency covers retrieval and generation. Memory is the peak sampled combined working set of the app, Ollama server, and its child processes.
The runner evaluates Hybrid first and Graph second. These timings reflect one sequential run, so model and cache state may contribute to the measured difference.
A response scores 1 for accuracy when it answers every requested part with supporting citations, or correctly declines an unanswerable question. A response scores 1 for hallucination if it makes any claim the syllabus contradicts or fails to support. The CSV records the claims and review notes.
Some answers still cite extra passages. An answer can receive credit if the cited passages include sufficient support for every required claim.

| Metric | Before (Hybrid) | After (Graph) |
|---|---:|---:|
| Questions captured | 25/25 | 25/25 |
| Accuracy | 14/25 (56%) | 13/25 (52%) |
| Average response time | 26.19 s | 16.52 s |
| Peak sampled working set | 1599.8 MiB | 1617.8 MiB |
| Responses with hallucinations | 7/25 (28%) | 8/25 (32%) |
| Correct refusals | 4/5 (80%) | 4/5 (80%) |

## Change from the original pipeline

| Mode | Original accuracy | Revised accuracy | Change | Original hallucination rate | Revised rate |
|---|---:|---:|---:|---:|---:|
| Hybrid | 7/25 (28%) | 14/25 (56%) | +28 percentage points | 48% | 28% |
| Graph | 8/25 (32%) | 13/25 (52%) | +20 percentage points | 44% | 32% |

The revised pipeline adds query expansion, phrase matching, higher ranking for academic rules and course rows, semester total extraction, and a shorter numbered prompt. It also uses a smaller context and output budget. For Q17 the app supplied the sum of the extracted totals. Some search rules were tuned using these questions, so the gains describe this evaluation set only.

Hybrid scored 8/10 on easy questions, 2/10 on hard questions and 4/5 on unanswerable questions. Graph scored 7/10, 2/10 and 4/5. The only accuracy difference was Q2, where Graph returned the theory code for a lab. Hybrid supplied the correct code with stray column headings.

Three generations per mode produced incomplete JSON. Hybrid failed on Q8, Q13 and Q18. Graph failed on Q8, Q13 and Q20. These count as incorrect, with no invented claim. The runner resumed after the initial Q5 interruption. The CSV contains the completed retry.

The practicum is listed as AIDS258 with two practical hours on PDF page 19 and AIDS218 with one on page 92. Both list one credit. Q19 accepts the detailed header code. Q20 requires acknowledging the conflicting hours.

## Three worst failures

1. **Hybrid Q20**. The practicum appears under different codes on pages 19 and 92. Retrieval missed page 19 and the answer confused marks with hours. Proposed fix — Link matching project titles across tables and detailed headers, flag the different codes, and compare only fields with the same units.
2. **Graph Q13**. Qwen returned incomplete JSON despite retrieving pages 35 and 36. Proposed fix — Retry truncated JSON with a concise prompt, retrieve the complete fallback clause and verify that the response addresses eligibility.
3. **Graph Q22**. The answer attributed Machine Learning Unit IV topics to Deep Learning Unit I. Proposed fix — Require a matching course header and unit before generating unit contents. Decline if the syllabus lists only the elective title.
