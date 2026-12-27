"""Page-preserving ingestion for the MAIT-hosted GGSIPU syllabus."""

import re
from dataclasses import dataclass

from pypdf import PdfReader


@dataclass
class Passage:
    id: str
    page: int
    text: str
    code: str
    kind: str


CODE = r"[A-Z]{2,6}\s?\d{3}[A-Z]?"
SPACE = re.compile(r"\s+")
WORDS = ["FIRST", "SECOND", "THIRD", "FOURTH", "FIFTH", "SIXTH", "SEVENTH", "EIGHTH"]


def normalized(text):
    return SPACE.sub(" ", text).strip()


def extract(pdf):
    result = []
    course = title = ""
    for page, source in enumerate(PdfReader(pdf).pages, 1):
        raw = source.extract_text() or ""

        header = re.search(r"Paper\s*code\s*:\s*(" + CODE + ")", raw, re.IGNORECASE)
        subject = re.search(r"Subject\s*:\s*([^\n]+)", raw, re.IGNORECASE)
        if header:
            course = normalized(header[1]).replace(" ", "").upper()
            title = (
                re.split(r"\s+\d+\s+\d+", normalized(subject[1]))[0] if subject else ""
            )
        semester = re.search(
            r"(?:PROPOSED\s+)?(" + "|".join(WORDS) + r")\s+SEMESTER",
            raw[:180],
            re.IGNORECASE,
        )
        if semester and re.search(r"\bCredit\s*s\b", raw[:250], re.IGNORECASE):
            lines = (source.extract_text(extraction_mode="layout") or "").splitlines()
            for i, line in enumerate(lines):
                row = re.search(
                    r"\b("
                    + CODE
                    + r")\s{2,}(.+?)\s{2,}([-\d.]+)\s+([-\d.]+)\s+(\d+(?:\.\d+)?)\b",
                    line,
                )
                if row:
                    code, name, lecture, practical, credits = row.groups()
                    code = code.replace(" ", "")
                    # Wrapped course titles occupy the title column on the next line.
                    if i + 1 < len(lines):
                        following = lines[i + 1]
                        if following.strip() and len(following) - len(
                            following.lstrip()
                        ) == row.start(2):
                            name += " " + following.strip()
                    text = f"{semester[1].title()} semester. {code}: {normalized(name)}. Lecture hours: {lecture}; practical hours: {practical}; credits: {credits}."
                    result.append(Passage(f"p{page}-r{i}", page, text, code, "scheme"))
            total = re.search(r"\bTotal\s+(?:\d+\s+){2}(\d+)|\bTotal\s+(\d+)", raw)
            if total:
                value = total[1] or total[2]
                text = f"{semester[1].title()} semester scheme total: {value} credits."
                result.append(Passage(f"p{page}-total", page, text, "", "total"))
        # Keep each unit together where possible; do not cross a physical PDF page.
        sections = re.split(
            r"(?=^\s*UNIT\s+(?:IV|III|II|I)\b)", raw, flags=re.IGNORECASE | re.MULTILINE
        )
        number = 0
        for section in sections:
            words = normalized(section).split()
            for start in range(0, len(words), 115):
                block = " ".join(words[start : start + 145])
                if len(block) < 8:
                    continue
                prefix = f"{course} {title}. " if course else ""
                result.append(
                    Passage(
                        f"p{page}-s{number}", page, prefix + block, course, "passage"
                    )
                )
                number += 1
                if start + 145 >= len(words):
                    break
    return result
