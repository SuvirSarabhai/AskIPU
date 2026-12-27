"""Capture Hybrid and Graph answers and summarize reviewed results."""

import argparse
import csv
import re
from pathlib import Path
from statistics import mean

from facts import extract_answer
from rag import MODEL, ROOT, Index, expand, measure_answer

MODES = ("hybrid", "graph")
FIELDS = (
    "mode",
    "id",
    "difficulty",
    "question",
    "answer_key",
    "response",
    "retrieved_pages",
    "retrieved_evidence",
    "seconds",
    "peak_mib",
    "correct",
    "hallucination",
    "unsupported_claim",
    "failure_rank",
    "failure",
    "proposed_fix",
    "route",
)


def question_set():
    source = (ROOT / "mait_evaluation_questions.txt").read_text(encoding="utf-8-sig")
    questions = re.findall(r"^Q(\d+)\. (.+)\nAns: (.+)$", source, flags=re.MULTILINE)
    if [number for number, _, _ in questions] != [str(i) for i in range(1, 26)]:
        raise ValueError("Expected Q1 through Q25, each followed by an Ans: line.")
    return {
        f"Q{number}": (
            "easy"
            if int(number) <= 10
            else "hard"
            if int(number) <= 20
            else "unanswerable",
            question,
            expected,
        )
        for number, question, expected in questions
    }


def load_rows(sheet, questions):
    if not sheet.exists():
        return {}
    with sheet.open(encoding="utf-8-sig", newline="") as file:
        rows = {}
        for row in csv.DictReader(file):
            key = row["mode"], row["id"]
            if (
                key in rows
                or key[0] not in MODES
                or questions.get(key[1])
                != (row["difficulty"], row["question"], row["answer_key"])
            ):
                raise ValueError(
                    "The CSV contains duplicates or differs from the current evaluation set. Use a new output directory."
                )
            rows[key] = row
        return rows


def run(sheet, rows, questions):
    if rows and any(not row.get("route") for row in rows.values()):
        raise ValueError("Use a new --output directory for the revised pipeline.")
    index = Index()
    for mode in MODES:
        pending = [qid for qid in questions if (mode, qid) not in rows]
        if not pending:
            continue
        print(f"Warming up {mode} mode", flush=True)
        measure_answer(index, "What is the title of AIDS209?", mode)
        new_sheet = not sheet.exists() or not sheet.stat().st_size
        encoding = "utf-8-sig" if new_sheet else "utf-8"
        with sheet.open("a", encoding=encoding, newline="") as file:
            writer = csv.DictWriter(file, fieldnames=FIELDS)
            if new_sheet:
                writer.writeheader()
            for qid in pending:
                difficulty, question, expected = questions[qid]
                response, evidence, elapsed, peak_mib = measure_answer(
                    index, question, mode
                )
                row = {
                    "mode": mode,
                    "id": qid,
                    "difficulty": difficulty,
                    "question": question,
                    "answer_key": expected,
                    "response": response,
                    "route": "extractive"
                    if extract_answer(question, evidence, expand(question)) is not None
                    else "qwen",
                    "retrieved_pages": ", ".join(
                        map(str, dict.fromkeys(p.page for p in evidence))
                    ),
                    "retrieved_evidence": "\n\n".join(
                        f"PDF p. {p.page} [{p.id}] {p.text}" for p in evidence
                    ),
                    "seconds": f"{elapsed:.4f}",
                    "peak_mib": f"{peak_mib:.2f}" if peak_mib is not None else "",
                }
                writer.writerow(row)
                file.flush()
                rows[mode, qid] = row
                print(f"{mode} {qid} ({elapsed:.2f} s)", flush=True)


def review_score(rows, field, total):
    graded = [row.get(field, "").strip() for row in rows]
    if any(value not in ("", "0", "1") for value in graded):
        raise ValueError(f"Enter only 0 or 1 in the {field} column.")
    if len(graded) != total or "" in graded:
        return f"Pending ({sum(bool(value) for value in graded)}/{total} graded)"
    count = graded.count("1")
    return f"{count}/{total} ({count / total:.0%})"


def report(path, rows):
    summaries = []
    for mode in MODES:
        samples = [row for (row_mode, _), row in rows.items() if row_mode == mode]
        complete = len(samples) == 25
        times = [float(row["seconds"]) for row in samples]
        memory = [float(row["peak_mib"]) for row in samples if row["peak_mib"]]
        summaries.append(
            [
                f"{len(samples)}/25",
                review_score(samples, "correct", 25),
                f"{mean(times):.2f} s" if complete else "Pending",
                f"{max(memory):.1f} MiB"
                if complete and len(memory) == 25
                else "Pending or unavailable",
                review_score(samples, "hallucination", 25),
                review_score(
                    [r for r in samples if r["difficulty"] == "unanswerable"],
                    "correct",
                    5,
                ),
            ]
        )
    metrics = (
        "Questions captured",
        "Accuracy",
        "Average response time",
        "Peak sampled working set",
        "Responses with hallucinations",
        "Correct refusals",
    )
    lines = [
        "# MAIT syllabus RAG evaluation",
        "",
        f"Both modes use direct source extraction for structured questions and otherwise use local Ollama model `{MODEL}`, the same prompt and the same 25 questions. Graph adds course-code expansion to Hybrid. Each mode retrieves up to five passages.",
        "Each mode is warmed up with an unscored query. Latency covers retrieval and answering, including generation when used. These questions guided development, so the results measure regression performance only. Memory is the peak sampled combined working set of the app, Ollama server, and its child processes.",
        "The runner evaluates Hybrid first and Graph second. These timings reflect one sequential run, so model and cache state may contribute to the measured difference.",
        "A response scores 1 for accuracy when it answers every requested part with supporting citations, or correctly declines an unanswerable question. A response scores 1 for hallucination if it makes any claim the syllabus contradicts or fails to support. The CSV records the claims and review notes.",
        "Some answers still cite extra passages. An answer can receive credit if the cited passages include sufficient support for every required claim.",
        "",
        "| Metric | Before (Hybrid) | After (Graph) |",
        "|---|---:|---:|",
    ]
    for label, before, after in zip(metrics, *summaries):
        lines.append(f"| {label} | {before} | {after} |")
    if rows and all(row.get("route") for row in rows.values()):
        lines.extend(
            [
                "",
                "## How the assistant answered",
                "",
                "Direct extraction includes checks for missing course content. Qwen handles the remaining questions. The two groups have different question types, so their scores cannot be compared as a model benchmark.",
                "",
                "| Mode | Method | Correct | Mean time |",
                "|---|---|---:|---:|",
            ]
        )
        for mode in MODES:
            for route, label in (("extractive", "Direct extraction"), ("qwen", "Qwen")):
                subset = [
                    r
                    for r in rows.values()
                    if r["mode"] == mode and r["route"] == route
                ]
                if subset:
                    accuracy = review_score(subset, "correct", len(subset))
                    seconds = mean(float(r["seconds"]) for r in subset)
                    lines.append(
                        f"| {mode.title()} | {label} | {accuracy} | {seconds:.2f} s |"
                    )
    lines.extend(["", "## Three worst failures", ""])
    for rank in ("1", "2", "3"):
        ranked = [r for r in rows.values() if r.get("failure_rank", "").strip() == rank]
        if len(ranked) > 1:
            raise ValueError(f"Use failure rank {rank} on only one CSV row.")
        if (
            ranked
            and ranked[0]["failure"].strip()
            and ranked[0]["proposed_fix"].strip()
        ):
            row = ranked[0]
            lines.append(
                f"{rank}. **{row['mode'].title()} {row['id']}**. {row['failure']} Proposed fix — {row['proposed_fix']}"
            )
        else:
            lines.append(f"{rank}. Pending review.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "report"))
    # Keep reruns separate from the reviewed reports shipped with the project.
    model_folder = MODEL.replace(":", "-")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "evaluation" / "runs" / model_folder
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    sheet = args.output / "answers.csv"
    questions = question_set()
    rows = load_rows(sheet, questions)
    if args.command == "run":
        run(sheet, rows, questions)
    destination = args.output / "report.md"
    report(destination, rows)
    print(f"Report saved to {destination}")


if __name__ == "__main__":
    main()
