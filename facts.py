"""Extract verifiable facts from retrieved syllabus rows and sections."""

import itertools
import re

from syllabus import WORDS

ROW = re.compile(
    r"(\w+) semester\. (\w+): (.+?)\. Lecture hours: ([-\d]+); practical hours: ([-\d]+); credits: (\d+)"
)
HEADER = re.compile(
    r"Paper code:\s*(\w+) L T/P Credits Subject: (.+?) (\d+) (\d+) (\d+)\b",
    re.IGNORECASE,
)
UNIT = re.compile(r"^(.+?)\. UNIT ([IVX]+):")
NUMBERS = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5}


def normal(s):
    return " ".join(re.findall(r"\w+", s.casefold()))


def phrases(s):
    words = normal(s).split()
    return set(itertools.pairwise(words))


def boost(passages, scores, query, expanded, codes):
    # Complement a course header with its table row even across a code discrepancy.
    titles = set()
    for p in passages.values():
        if p.code.casefold() in codes and (h := HEADER.search(p.text)):
            scores[p.id] += 0.15
            titles.add(normal(h[2]))
    topics = phrases(expanded[len(query) :])
    for p in passages.values():
        if (row := ROW.match(p.text)) and normal(row[3]) in titles:
            scores[p.id] += 0.12
        if topics and UNIT.match(p.text):
            scores[p.id] += 0.024 * len(phrases(p.text) & topics)
        if (
            "internship" in query
            and "project" in query
            and "internship" in p.text.lower()
            and "viva" in p.text.lower()
            and "PROPOSED" in p.text
        ):
            scores[p.id] += 0.09
        if (
            "practical component" in query
            and "Practical Component:" in p.text
            and phrases(query) & phrases(p.text.split(".")[0])
        ):
            scores[p.id] += 0.09
    if "credit" in query and "unit" in query:
        for pid in scores.most_common(2):
            p = passages[pid[0]]
            if p.code and UNIT.match(p.text):
                for row in passages.values():
                    if row.kind == "scheme" and row.code == p.code:
                        scores[row.id] += 0.05


def course_status(q, evidence):
    answers = []
    sources = []
    for p in evidence:
        sem = re.search(r"PROPOSED (\w+) SEMESTER", p.text)
        if not sem:
            continue
        for code, title in re.findall(
            r"\bPC (\w+\d{3}) ([^\d]+?) \d+ - \d+ M\b", p.text
        ):
            if normal(title) in q:
                answers.append(
                    f"{title} ({code}, {sem[1].lower()} semester) is mandatory."
                )
                sources.append(p)
        for codes, group in re.findall(
            r"((?:[A-Z]+\d{3} ){2,})[^()]*?\(Choose 1\) (.+?) \d+ - \d+\b", p.text
        ):
            choices = re.split(r"(?:^| )\d+\. ", group)[1:]
            if len(choices) != len(codes.split()):
                continue
            for code, title in zip(codes.split(), choices):
                if normal(title) in q:
                    answers.append(
                        f"{title} ({code}, {sem[1].lower()} semester) is an elective."
                    )
                    if p not in sources:
                        sources.append(p)
    if answers:
        return " ".join(answers), sources


def extract_answer(question, evidence, expanded):
    """Return (answer, citations), an explicit abstention, or None for generation."""
    q = normal(question)
    rows = [(p, m) for p in evidence if (m := ROW.match(p.text))]
    units = [(p, m) for p in evidence if (m := UNIT.match(p.text))]
    if re.search(r"\b(compulsory|mandatory|must .* take)\b", q) and "credit" not in q:
        return course_status(q, evidence)
    if (requested := re.search(r"\bunit ([ivx]+) (?:of|in) (.+)$", q)) and not any(
        m[2].lower() == requested[1] and requested[2] in normal(m[1]) for p, m in units
    ):
        return "", []
    if (span := re.search(r"semesters (\d) (?:through |to )?(\d)", q)) and "total" in q:
        totals = {
            WORDS.index(p.text.split()[0].upper()) + 1: p
            for p in evidence
            if p.kind == "total"
        }
        numbers = list(range(int(span[1]), int(span[2]) + 1))
        if numbers and all(i in totals for i in numbers):
            values = [
                int(re.search(r"total: (\d+)", totals[i].text)[1]) for i in numbers
            ]
            return f"{sum(values)} credits. " + ", ".join(
                f"Semester {i}: {v}" for i, v in zip(numbers, values)
            ) + ".", [totals[i] for i in numbers]
    if "practical hours" in q:
        for p in evidence:
            h = HEADER.search(p.text)
            if h and h[1].lower() in q:
                for table, r in rows:
                    if normal(r[3]) == normal(h[2]):
                        conflict = (r[2], r[5], r[6]) != (h[1], h[4], h[5])
                        msg = f"{r[3]} semester table ({r[2]}): {r[5]} practical hours, credits: {r[6]}. Detailed header ({h[1]}): T/P {h[4]}, credits: {h[5]}."
                        if conflict:
                            msg += " The entries disagree. Confirm with the academic office before scheduling."
                        return msg, [table, p]
    if re.search(r"\b(credits?|paper code|course code)\b", q) and not re.search(
        r"\b(unit|compare|and|both|or)\b", q
    ):
        matches = [
            (p, r)
            for p, r in rows
            if r[2].lower() in q.split() or f" {normal(r[3])} " in f" {q} "
        ]
        if matches:
            p, r = max(matches, key=lambda x: len(x[1][3]))
            if "lab" not in q.split() or "lab" in r[3].lower():
                return (
                    f"{r[2]} {r[3]} carries {r[6]} credit{'s' if r[6] != '1' else ''}.",
                    [p],
                )
    if "normal forms" in q:
        for p, m in units:
            forms = re.findall(r"\b(?:\dNF|BCNF)\b", p.text)
            if forms:
                return f"{m[1]}, Unit {m[2]}: " + ", ".join(
                    dict.fromkeys(forms)
                ) + ".", [p]
    span = re.search(r"\bunits (\w+) (?:to |through )?(\w+)\b", q)
    if span and "practical" in q:
        start, end = [
            NUMBERS.get(x, int(x) if x.isdigit() else 0) for x in span.groups()
        ]
        for p in evidence:
            if "Practical Component:" in p.text and phrases(q) & phrases(
                p.text.split(".")[0]
            ):
                items = {
                    int(n): s
                    for n, s in re.findall(
                        r"Unit (\d+): (.+?)(?= Unit \d+:| Text Books:|$)", p.text
                    )
                }
                if (
                    0 < start <= end <= len(items)
                    and set(range(start, end + 1)) <= items.keys()
                ):
                    return "\n".join(
                        f"Unit {i}: {items[i]}" for i in range(start, end + 1)
                    ), [p]
    if not re.search(r"\b(unit|experiment|exercise)\b", q):
        return None
    # Require phrase support in the actual topic text, excluding titles and reading lists.
    terms = phrases(expanded)
    best = 0
    result = None
    for p, m in units:
        body = p.text[m.end() :].split("Text Books:")[0]
        # Merge overlapping pairs but never join across punctuation.
        spans = []
        tokens = list(re.finditer(r"\w+", body))
        for left, right in itertools.pairwise(tokens):
            pair = (left[0].lower(), right[0].lower())
            if pair not in terms or not re.fullmatch(
                r"[ -]+", body[left.end() : right.start()]
            ):
                continue
            if spans and spans[-1][1] == left.end():
                spans[-1] = (spans[-1][0], right.end())
            else:
                spans.append((left.start(), right.end()))
        names = list(dict.fromkeys(body[a:b] for a, b in spans))
        if len(names) > best:
            best = len(names)
            # Keep the original spelling and omit repeated or nested topic labels.
            labels = {}
            for name in names:
                labels.setdefault(normal(name), name)
            topic = ", ".join(
                name
                for key, name in labels.items()
                if not any(
                    f" {key} " in f" {other} " for other in labels if other != key
                )
            )
            result = (f"{m[1]}, Unit {m[2]} ({topic}).", [p])
    if re.search(r"\b(experiment|exercise)\b", q):
        keywords = set(normal(expanded).split()) - {
            "a",
            "i",
            "to",
            "the",
            "and",
            "is",
            "what",
            "which",
            "do",
            "how",
            "in",
            "on",
            "it",
            "them",
            "of",
            "for",
            "lab",
            "data",
            "students",
            "study",
            "implement",
            "use",
            "can",
            "we",
            "experiment",
            "exercise",
        }
        options = []
        for p in evidence:
            if " lab." not in p.text.lower():
                continue
            for n, task in re.findall(r"\b(\d+)\. (.+?)(?= \d+\. |$)", p.text):
                task = task.split(" The students should")[0]
                score = len(keywords & set(normal(task).split())) + 3 * len(
                    terms & phrases(task)
                )
                if score:
                    options.append((score, p, f"{p.code} experiment {n}: {task}"))
        if options:
            _, p, task = max(options, key=lambda x: x[0])
            if "unit" in q:
                if not result or not phrases(result[0]) & phrases(task):
                    return None
                return result[0] + " " + task, result[1] + [p]
            return task, [p]
        return None
    if result and "credit" in q:
        for p, r in rows:
            if p.code == result[1][0].code:
                return result[0] + f" The course carries {r[6]} credits.", result[1] + [
                    p
                ]
        return None
    return result
