# AskIPU

Ask a question about the GGSIPU B.Tech AI & Data Science syllabus on your laptop. AskIPU prints the answer alongside the source passage and PDF viewer page. The [syllabus](data/syllabus.pdf) is included.

[Watch the three-minute demo and pitch](https://raw.githubusercontent.com/SuvirSarabhai/AskIPU/main/submission/demo-pitch.mp4) · [Scored answers](evaluation/qwen2.5-1.5b-v2/answers.csv) · [University scores](submission/universities.xlsx) · [One-page build note](submission/build-note.pdf)

The video uses synthetic narration over a walkthrough of local query results and the original syllabus table.

## Run your first question

Use Python 3.11, Git and [Ollama](https://ollama.com/download). Start the Ollama desktop app first. Allow time for the first download of about 1 GB of models plus Python dependencies. With dependencies and models installed, a fresh index took 41 seconds on the test laptop. First-time download speed determines whether setup fits in ten minutes.

Run in Windows PowerShell. Using the interpreter directly avoids PowerShell activation issues.

```powershell
git clone https://github.com/SuvirSarabhai/AskIPU.git
cd AskIPU
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull all-minilm:22m
ollama pull qwen2.5:1.5b
.\.venv\Scripts\python.exe rag.py index
.\.venv\Scripts\python.exe rag.py ask "How many credits does the Data Structures theory course carry?" --mode hybrid
```

On macOS or Linux, replace `py -3.11` with `python3.11` and `.\.venv\Scripts\python.exe` with `.venv/bin/python`.

Look for **3 credits**, course **AIDS201**, on **PDF page 18** (printed page 16). The exact wording can vary. Try a question the document cannot answer and inspect retrieval separately.

```powershell
.\.venv\Scripts\python.exe rag.py ask "What exact questions will appear on the next Data Structures end-term exam?" --mode hybrid
.\.venv\Scripts\python.exe rag.py search "Data Structures" --mode keyword
```

The first query should decline to predict the paper. If the local server is unreachable, run `ollama serve` in a separate terminal. Check `ollama list` for both model tags. The app uses 127.0.0.1 on port 11434. After setup, inference runs locally. Reuse the index in `.rag/` until the PDF or extraction rules change.

## What the comparison showed

Both methods used Qwen2.5 1.5B with the same prompt, five passages at most and the same [25 questions and answer key](mait_evaluation_questions.txt). Only the retrieval mode changed.

| Revised run | Hybrid | Graph |
|---|---:|---:|
| Correct answers | 14/25 (56%) | 13/25 (52%) |
| Answers with unsupported claims | 7/25 | 8/25 |
| Correct refusals | 4/5 | 4/5 |
| Mean response time | 26.19 s | 16.52 s |
| Peak sampled working set | 1,599.8 MiB | 1,617.8 MiB |

Hybrid got the Digital Logic Design Lab code right. Graph returned the theory code. Both methods scored 2/10 on hard questions. A source can mention the wrong course, so check the evidence before using an answer for academic decisions.

The questions informed tuning. These scores measure regression performance on that set. Hybrid ran first, so cache state may affect timing. Memory samples include Python, Ollama and its child processes and can double-count shared pages. See the [three failures and proposed fixes](evaluation/qwen2.5-1.5b-v2/report.md) and [original baseline](evaluation/qwen2.5-1.5b/report.md).

## How retrieval works

- **Keyword** uses SQLite FTS5 and BM25 over page-bounded passages and semester rows.
- **Hybrid** combines keyword and MiniLM vector results from Chroma using reciprocal rank fusion. It boosts matching course codes, scheme rows and clauses.
- **Graph** (CLI default) follows NetworkX links between passages sharing a course code. The quick start selects hybrid explicitly because it scored highest.

The parser targets this syllabus edition. Continuation pages inherit a course header. For some credit questions the app adds semester totals before generation. Qwen returns numbered references that the app maps to passages.

## Reproduce the evaluation

Download the scored CSV and enable text wrapping. Filter by mode to see 10 easy, 10 hard and 5 unanswerable questions. Each row includes the key, model response, retrieved evidence, timing and two binary scores.

```powershell
.\.venv\Scripts\python.exe evaluate.py run
.\.venv\Scripts\python.exe evaluate.py report
```

The full benchmark takes longer than the quick start. It warms each mode and resumes missing rows in `evaluation/runs/qwen2.5-1.5b/answers.csv`. Review that file before running the report. Set `correct` to 1 for a fully supported answer or appropriate refusal and 0 otherwise. Set `hallucination` to 1 for any unsupported claim, otherwise 0. Record the claim and rank the three worst failures with proposed fixes. Close the CSV before resuming. Use the same fresh `--output` directory for both commands when switching pipelines.

## Selecting a pilot campus

The workbook scores 25 private universities on academic strength, compute, adoption, partnerships and proximity to Delhi NCR. Open **Method** for the rubric and **Top 5** for the case and drawback for each finalist. Amity leads with 75/100. Removing the location points puts UPES ahead of Amity, 68 to 65. The scores reflect judgments about campus fit based on the sources linked in the workbook.
