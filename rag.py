"""Search the GGSIPU syllabus and answer with local Qwen and PDF citations."""

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import textwrap
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from threading import Event, Thread

import chromadb
import networkx as nx
import psutil
from chromadb.config import Settings

from syllabus import WORDS, Passage, extract

ROOT = Path(__file__).resolve().parent
PDF = ROOT / "data/syllabus.pdf"
STORE = ROOT / ".rag"
MODEL = "qwen2.5:1.5b"
ENCODER = "all-minilm:22m"
REFUSAL = "The syllabus does not specify."
STOP = {
    "a",
    "an",
    "the",
    "what",
    "is",
    "are",
    "was",
    "were",
    "how",
    "many",
    "much",
    "for",
    "of",
    "to",
    "does",
    "do",
    "which",
    "in",
    "and",
    "on",
    "who",
    "me",
    "tell",
    "it",
    "cover",
    "covers",
}

QUERY_ALIASES = {
    r"without labels|unlabelled|unlabeled": "unsupervised learning clustering k-means",
    r"knowledge of (?:the )?code|internal (?:logic|structure)": "white box black box testing",
    r"attendance percentage": "attendance criteria ordinance",
    r"pass mark": "pass marks in every paper",
    r"mandatory (?:papers|credits)": "degree award mandatory credits clause",
    r"real (?:world )?problems?": "practicum integrated project interdisciplinary",
    r"must (?:every|all) students? take|compulsory": "mandatory elective choose semester",
}
REGULATION_TERMS = {
    r"\bpass (?:mark|marks|grade)\b": r"pass marks in every paper",
    r"\battendance\b": r"attendance criteria",
    r"\bcgpa\b.*\bhonou?rs\b": r"honours degree shall only be awarded",
}


def ollama(endpoint, payload):
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/" + endpoint,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=240) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"Ollama {endpoint}: {exc.read().decode(errors='replace')}"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            "Start Ollama and check that its local server is listening on port 11434."
        ) from exc


def embed(texts):
    return ollama("embed", {"model": ENCODER, "input": texts})["embeddings"]


def vectors(path):
    return chromadb.PersistentClient(
        path=str(path / "vectors"), settings=Settings(anonymized_telemetry=False)
    )


def signature():
    return hashlib.sha256(PDF.read_bytes()).hexdigest()


def build():
    digest = signature()
    name = uuid.uuid4().hex
    path = STORE / name
    path.mkdir(parents=True)
    passages = extract(PDF)
    if not passages:
        raise ValueError("No extractable text found in PDF.")
    collection = vectors(path).create_collection(
        "syllabus", metadata={"hnsw:space": "cosine"}, embedding_function=None
    )
    with sqlite3.connect(path / "search.db") as db:
        db.execute(
            "CREATE VIRTUAL TABLE chunks USING fts5(id UNINDEXED, text, tokenize='porter unicode61')"
        )
        db.executemany(
            "INSERT INTO chunks VALUES (?,?)", [(p.id, p.text) for p in passages]
        )
    for offset in range(0, len(passages), 32):
        batch = passages[offset : offset + 32]
        collection.add(
            ids=[p.id for p in batch], embeddings=embed([p.text for p in batch])
        )
    (path / "passages.json").write_text(
        json.dumps([asdict(p) for p in passages]), encoding="utf8"
    )
    temporary = path / "manifest.tmp"
    temporary.write_text(json.dumps({"version": name, "pdf": digest}), encoding="utf8")
    if signature() != digest:
        raise ValueError("PDF changed during indexing. Run index again.")
    os.replace(temporary, STORE / "current.json")
    print(
        f"Indexed {len(passages)} passages across {len({p.page for p in passages})} pages."
    )


class Index:
    def __init__(self):
        manifest = STORE / "current.json"
        if not manifest.exists():
            raise ValueError("Run rag.py index first.")
        current = json.loads(manifest.read_text())
        if current["pdf"] != signature():
            raise ValueError("PDF changed. Run rag.py index again.")
        self.path = STORE / current["version"]
        items = json.loads((self.path / "passages.json").read_text(encoding="utf8"))
        self.passages = {item["id"]: Passage(**item) for item in items}
        self.graph = nx.Graph()
        for p in self.passages.values():
            if p.code:
                self.graph.add_edge(p.code, p.id)

    def retrieve(self, question, mode, k=5):
        expanded_query = question.casefold()
        for pattern, aliases in QUERY_ALIASES.items():
            if re.search(pattern, expanded_query):
                expanded_query += " " + aliases
        terms = [t for t in re.findall(r"\w+", expanded_query) if t not in STOP]
        if not terms:
            return []
        # Use the topic to find a course before looking up its attributes.
        descriptors = {
            "theory",
            "course",
            "courses",
            "subject",
            "subjects",
            "credit",
            "credits",
            "carry",
            "worth",
            "paper",
            "papers",
            "include",
            "includes",
        }
        focus = [t for t in terms if t not in descriptors] or terms
        query = " OR ".join(f'"{t}"' for t in dict.fromkeys(focus))
        phrases = [" ".join(focus[i : i + 3]) for i in range(len(focus) - 2)]
        query += "".join(f' OR "{phrase}"' for phrase in dict.fromkeys(phrases))
        with sqlite3.connect(self.path / "search.db") as db:
            keywords = [
                r[0]
                for r in db.execute(
                    "SELECT id FROM chunks WHERE chunks MATCH ? ORDER BY bm25(chunks),id LIMIT 40",
                    (query,),
                )
            ]
        rankings = [keywords]
        if mode != "keyword":
            collection = vectors(self.path).get_collection(
                "syllabus", embedding_function=None
            )
            rankings.append(
                collection.query(
                    query_embeddings=embed([" ".join(focus)]),
                    n_results=min(25, len(self.passages)),
                    include=[],
                )["ids"][0]
            )
        scores = Counter()
        for ranking in rankings:
            for rank, pid in enumerate(ranking, 1):
                scores[pid] += 1 / (60 + rank)
        original = " ".join(re.findall(r"\w+", question.casefold()))
        regulation = next(
            (
                clause
                for pattern, clause in REGULATION_TERMS.items()
                if re.search(pattern, original)
            ),
            None,
        )
        wants_scheme = bool(re.search(r"\b(?:credits?|hours?|code)\b", original))
        semester_range = re.search(r"semesters (\d) (?:through |to )?(\d)", original)
        course_codes = set(re.findall(r"\b[a-z]{2,6}\d{3}[a-z]?\b", original))
        for pid, passage in self.passages.items():
            if regulation and re.search(regulation, passage.text, re.IGNORECASE):
                scores[pid] += 0.10
            if passage.kind == "total" and semester_range:
                number = WORDS.index(passage.text.split()[0].upper()) + 1
                if int(semester_range[1]) <= number <= int(semester_range[2]):
                    scores[pid] += 1
            if passage.kind == "scheme" and wants_scheme:
                title = passage.text.split(": ", 1)[-1].split(". Lecture hours:", 1)[0]
                title = " ".join(re.findall(r"\w+", title.casefold()))
                if passage.code.casefold() in course_codes or (
                    title and f" {title} " in f" {original} "
                ):
                    scores[pid] += 0.07
            if passage.code.casefold() in course_codes:
                scores[pid] += 0.02
            if "elective" in expanded_query and "choose 1" in passage.text.lower():
                titles = re.split(r"\d+\. |\s+\d+ - ", passage.text.lower())
                for title in titles:
                    if len(title.split()) >= 2 and title.strip() in original:
                        scores[pid] += 0.05
        ranked = sorted(scores, key=scores.get, reverse=True)
        selected = ranked[:k]
        if mode == "graph" and selected:
            # Expand through the course code to complementary document evidence.
            expanded = []
            for seed in selected[:3]:
                expanded.append(seed)
                p = self.passages[seed]
                if not p.code:
                    continue
                desired = "scheme" if wants_scheme and p.kind != "scheme" else "passage"
                neighbors = [
                    i
                    for i in self.graph[p.code]
                    if self.passages[i].kind == desired and i != seed
                ]
                neighbors.sort(
                    key=lambda i: (
                        not (
                            p.kind == "scheme"
                            and "paper code" in self.passages[i].text.lower()
                        ),
                        -scores[i],
                        self.passages[i].page,
                    )
                )
                if neighbors:
                    expanded.append(neighbors[0])
            selected = list(dict.fromkeys(ranked[:2] + expanded + ranked))[:k]
        return [self.passages[i] for i in selected]


def answer(question, evidence):
    if not evidence:
        return f"Answer:\n\n{REFUSAL}"
    # A single named course credit lookup needs only its verified table row.
    if re.fullmatch(
        r"how many credits (?:does|is) [\w -]+\??", question.strip(), re.IGNORECASE
    ):
        query_words = " " + " ".join(re.findall(r"\w+", question.casefold())) + " "
        matches = []
        for passage in evidence:
            if passage.kind != "scheme":
                continue
            row = re.search(r"semester\. (\w+): (.+?)\. Lecture hours:", passage.text)
            if row:
                title = " ".join(re.findall(r"\w+", row[2].casefold()))
                if (
                    f" {row[1].casefold()} " in query_words
                    or f" {title} " in query_words
                ):
                    matches.append(passage)
        if len(matches) == 1:
            evidence = matches
    if re.search(r"\b(?:credits?|hours?)\b", question, re.IGNORECASE):
        evidence = sorted(evidence, key=lambda passage: passage.kind != "scheme")
    # Keep the matching unit when the query names a specific concept.
    if re.search(
        r"\bwhich (?:\w+ ){0,3}unit\b", question, re.IGNORECASE
    ) and not re.search(
        r"\b(?:lab|experiment|credits?|hours?)\b", question, re.IGNORECASE
    ):
        query_terms = set(re.findall(r"\w+", question.casefold())) - STOP
        units = [
            p
            for p in evidence
            if re.search(r"\bUNIT [IV]+:", p.text)
            and len(query_terms.intersection(re.findall(r"\w+", p.text.lower()))) >= 3
        ]
        if units:
            evidence = units
    if evidence and all(p.kind == "total" for p in evidence[:4]):
        evidence = [p for p in evidence if p.kind == "total"]
        total = sum(int(re.search(r"total: (\d+)", p.text)[1]) for p in evidence)
        question += f" The sum of the retrieved semester totals is {total}. Verify that every requested semester is present."
    by_id = {str(i): p for i, p in enumerate(evidence, 1)}
    context = "\n\n".join(f"[{label}] {p.text}" for label, p in by_id.items())
    prompt = (
        "Answer exactly what is asked using the numbered excerpts. Return JSON like "
        '{"answer":"The requested fact.","sources":["1"]}. Include every requested detail. '
        "For unit questions give the unit number. For credits use the credits field, never unit hours. "
        "Check course codes when joining facts and report conflicts. Cite only the numbers of excerpts "
        "that establish your answer. If the exact fact is unavailable, return an empty answer and sources. "
        "A reference to an ordinance, a course listing, or an exam format does not supply missing details."
    )
    response = ollama(
        "chat",
        {
            "model": MODEL,
            "stream": False,
            "format": {
                "type": "object",
                "properties": {
                    "answer": {"type": "string"},
                    "sources": {
                        "type": "array",
                        "items": {"type": "string", "enum": list(by_id)},
                    },
                },
                "required": ["answer", "sources"],
            },
            "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 180},
            "messages": [
                {"role": "system", "content": prompt},
                {
                    "role": "user",
                    "content": f"Question: {question}\n\nExcerpts:\n{context}\n\nReturn answer and sources as JSON.",
                },
            ],
        },
    )
    try:
        output = json.loads(response["message"]["content"])
    except json.JSONDecodeError:
        # Truncated JSON is an inference failure, not an evidence-based refusal.
        return "Answer:\n\nGeneration failed: incomplete model output."
    ids = output.get("sources")
    message = output.get("answer")
    if (
        not isinstance(message, str)
        or not message.strip()
        or not isinstance(ids, list)
        or not ids
    ):
        return f"Answer:\n\n{REFUSAL}"
    if any(not isinstance(i, str) or i not in by_id for i in ids):
        return f"Answer:\n\n{REFUSAL}"
    sources = "\n\n".join(format_passage(by_id[i]) for i in dict.fromkeys(ids))
    return f"Answer:\n\n{wrap_for_terminal(message.strip())}\n\nSources:\n\n{sources}"


def format_passage(p):
    return f"PDF page {p.page} [{p.id}]\n{wrap_for_terminal(p.text, indent='  ')}"


def wrap_for_terminal(text, indent=""):
    width = min(shutil.get_terminal_size(fallback=(88, 24)).columns, 88)
    return "\n".join(
        textwrap.fill(
            line,
            width=max(width, 20),
            initial_indent=indent,
            subsequent_indent=indent,
            break_long_words=False,
            break_on_hyphens=False,
        )
        for line in text.splitlines()
    )


def measure_answer(index, question, mode):
    """Return the answer, retrieved evidence, elapsed seconds and peak working set."""
    try:
        server = next(
            (
                entry.pid
                for entry in psutil.net_connections(kind="tcp")
                if entry.status == psutil.CONN_LISTEN
                and entry.laddr.port == 11434
                and entry.pid
            ),
            None,
        )
    except psutil.AccessDenied:
        server = None

    peak = 0
    done = Event()

    def sample():
        nonlocal peak
        try:
            ollama_process = psutil.Process(server)
            processes = [
                psutil.Process(),
                ollama_process,
                *ollama_process.children(recursive=True),
            ]
        except (psutil.AccessDenied, psutil.NoSuchProcess):
            return
        working_set = 0
        for process in {p.pid: p for p in processes}.values():
            try:
                working_set += process.memory_info().rss
            except (psutil.AccessDenied, psutil.NoSuchProcess):
                continue
        peak = max(peak, working_set)

    def sample_until_done():
        while not done.wait(0.2):
            sample()

    if server is not None:
        sample()
    monitor = Thread(target=sample_until_done) if server is not None else None
    if monitor:
        monitor.start()
    try:
        started = time.perf_counter()
        evidence = index.retrieve(question, mode)
        result = answer(question, evidence)
        elapsed = time.perf_counter() - started
    finally:
        if monitor:
            done.set()
            monitor.join()
            sample()
    return result, evidence, elapsed, peak / (1024**2) if peak else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("index")
    for command in ("search", "ask"):
        cmd = sub.add_parser(command)
        cmd.add_argument("question")
        cmd.add_argument(
            "--mode", choices=["keyword", "hybrid", "graph"], default="graph"
        )
    args = parser.parse_args()
    if args.action == "index":
        build()
        return
    index = Index()
    if args.action == "ask":
        result, _, elapsed, memory = measure_answer(index, args.question, args.mode)
        memory_text = (
            f"{memory:.1f} MiB peak working set"
            if memory is not None
            else "unavailable"
        )
        result += f"\n\nResponse time : {elapsed:.2f} s\nMemory usage : {memory_text}"
    else:
        evidence = index.retrieve(args.question, args.mode)
        result = (
            "Retrieved passages\n\n" + "\n\n".join(map(format_passage, evidence))
            if evidence
            else "No passages found."
        )
    print(f"\n{result}\n")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError) as error:
        sys.exit(str(error))
