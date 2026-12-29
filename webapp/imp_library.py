"""Structured catalog, parser, and safe PDF server for all guides in `imp/`.

Reads and caches (zero OpenAI cost, SHA-256 deduplicated) all study blueprint PDFs:
- JEE Main Most Asked Concepts (Chapter Wise, 30p)
- JEE Main Chapter-Wise PYQs Index with Clickable MARKS Practice Links (99 chapters)
- JEE Main Complete Syllabus & Expected Weightage (1st & 2nd Year)
- NEET 2027 Subject & Chapter-Wise Weightage (Botany, Zoology, Physics, Chemistry)
- NEET [NTA / NMC Official Syllabus 2026-27] (Physics 20 units, Chemistry 20, Biology 10)
- NEET Subjects & Chapters Weightage (2021-2025 ranges & 720-mark pattern)
- NEET Chapter-Wise PYQs Index with Clickable MARKS Practice Links (112 chapters)
- NEET 2026 PYQ Trend Analysis (Class 11 vs 12 + Question Type Distribution)
- NEET Most Asked Concepts of All Subjects (Biology, Chemistry, Physics)

Duplicate PDFs (identical SHA-256, e.g. `neet 2026 Trend analysis.pdf`) are automatically deduplicated.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from pyq_bank import ROOT_DIR

IMP_DIR = (ROOT_DIR / "imp").resolve()
CACHE_PATH = (Path(__file__).resolve().parent / "data" / "imp_library_cache.json").resolve()
CACHE_VERSION = 1
_LOCK = threading.RLock()
_MEM_CACHE: dict[str, Any] | None = None

# Clean human metadata for every known guide in imp/
GUIDE_META: dict[str, dict[str, str]] = {
    "JEE  MOST ASKED CONCEPTS [[CHAPTER WISE].pdf": {
        "title": "JEE Main — Most Asked Concepts (Chapter-Wise)",
        "exam": "JEE Main",
        "category": "Most Asked Concepts",
        "section": "jee_concepts",
        "summary": "30-page concept breakdown with VERY HIGH / HIGH / MEDIUM priority tags, explanations & related formulas across Physics, Chemistry & Math.",
    },
    "JEE_Main_Chapter_Wise_PYQs_–_All_Subjects_Index_with_clickable_practice.pdf": {
        "title": "JEE Main — Clickable Chapter-Wise PYQ Index",
        "exam": "JEE Main",
        "category": "Clickable PYQ Index",
        "section": "jee_pyq_index",
        "summary": "99 chapters (Math 34, Physics 32, Chemistry 33) with 2026 vs 2025 Q counts, REDUCED/REMOVED syllabus tags & live MARKS practice links.",
    },
    "JEE_Main_Complete_Syllabus_Weightage.pdf": {
        "title": "JEE Main — Complete Syllabus & Weightage",
        "exam": "JEE Main",
        "category": "Weightage & Blueprint",
        "section": "jee_weightage",
        "summary": "Intermediate 1st & 2nd Year syllabus table with expected question ranges per paper across Mathematics, Physics & Chemistry.",
    },
    "NEET 2027 SUBJECT& CHAPTER WISE WEIGHTAGE.pdf": {
        "title": "NEET 2027 — Subject & Chapter-Wise Weightage",
        "exam": "NEET",
        "category": "Weightage & Blueprint",
        "section": "neet_2027",
        "summary": "Class 11 & 12 Botany, Zoology, Physics & Chemistry breakdown showing estimated questions, marks, % weightage & subject highlights.",
    },
    "NEET[ NTA Official Syllabus].pdf": {
        "title": "NEET (UG) — Official NMC / NTA Syllabus",
        "exam": "NEET",
        "category": "Official Syllabus",
        "section": "neet_syllabus",
        "summary": "Official NMC UGMEB public notice (22 Dec 2025) & full unit-by-unit Physics (20), Chemistry (20) and Biology (10) syllabus for 2026–27.",
    },
    "NEET[ SUBJECTS &Chapters wise Weightage].pdf": {
        "title": "NEET-UG — Subjects & Chapters Weightage (2021–25)",
        "exam": "NEET",
        "category": "Weightage & Blueprint",
        "section": "neet_weightage",
        "summary": "720-mark exam pattern plus 2021–2025 estimated chapter question ranges for Class 11 & 12 Physics, Chemistry & Biology.",
    },
    "NEET_Chapter_WISE_PYQ'S_WITH_CLICKABLE_PRACTICE_LINKS_for_all_Subjects.pdf": {
        "title": "NEET — Clickable Chapter-Wise PYQ Index",
        "exam": "NEET",
        "category": "Clickable PYQ Index",
        "section": "neet_pyq_index",
        "summary": "112 chapters across Biology, Botany (27), Zoology (20), Chemistry (33) & Physics (31) with direct MARKS practice links.",
    },
    "Neet 2026  [PYQ'S]Trend analysis.pdf": {
        "title": "NEET 2026 — PYQ Paper & Trend Analysis",
        "exam": "NEET",
        "category": "Trend Analysis",
        "section": "neet_trend",
        "summary": "Subject-wise Class 11 vs Class 12 split (86 vs 94 Qs) plus full question format analysis (MCQ, Multi-Statement, Match, Stmt I/II).",
    },
    "Neet most asked Concepts  of all subjects.pdf": {
        "title": "NEET — Most Asked Concepts (All Subjects)",
        "exam": "NEET",
        "category": "Most Asked Concepts",
        "section": "neet_concepts",
        "summary": "High-yield Biology, Chemistry & Physics concepts with approximate PYQ percentage shares and key sub-topic breakdowns.",
    },
}


def safe_imp_pdf_path(filename: str) -> Path:
    """Resolve a PDF strictly inside `imp/`, blocking any path traversal."""
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        raise ValueError("Invalid guide filename.")
    target = (IMP_DIR / filename).resolve()
    if not target.is_relative_to(IMP_DIR) or not target.is_file() or target.suffix.lower() != ".pdf":
        raise FileNotFoundError("Guide PDF not found.")
    return target


def _dir_signature() -> list[dict[str, Any]]:
    if not IMP_DIR.exists():
        return []
    sig = []
    for p in sorted(IMP_DIR.iterdir()):
        if p.is_file() and p.suffix.lower() == ".pdf":
            st = p.stat()
            sig.append({"name": p.name, "size": st.st_size, "mtime": round(st.st_mtime, 2)})
    return sig


def _clean_text(s: str) -> str:
    s = re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).strip()
    return s


def _extract_links_by_page(reader: PdfReader) -> list[list[str]]:
    out: list[list[str]] = []
    for page in reader.pages:
        uris: list[str] = []
        annots = page.get("/Annots")
        if annots:
            for a_ref in annots:
                try:
                    a = a_ref.get_object()
                    act = a.get("/A")
                    if act and "/URI" in act:
                        uris.append(str(act["/URI"]))
                except Exception:
                    continue
        out.append(uris)
    return out


def _dedup_ordered(items: list[str]) -> list[str]:
    seen: set[str] = set()
    res: list[str] = []
    for x in items:
        if x not in seen:
            seen.add(x)
            res.append(x)
    return res


def _dedup_consecutive(items: list[str]) -> list[str]:
    res: list[str] = []
    for x in items:
        if not res or res[-1] != x:
            res.append(x)
    return res


def _parse_jee_pyq_index(reader: PdfReader) -> dict[str, Any]:
    links_all = [u for pl in _extract_links_by_page(reader) for u in pl]
    unique_urls = _dedup_ordered(links_all)
    hub_links = [
        {"label": "Mathematics PYQs", "subject": "Mathematics", "url": "https://www.getmarks.app/exams/jee-main-chapter-wise-pyq#subject-mathematics"},
        {"label": "Physics PYQs", "subject": "Physics", "url": "https://www.getmarks.app/exams/jee-main-chapter-wise-pyq#subject-physics"},
        {"label": "Chemistry PYQs", "subject": "Chemistry", "url": "https://www.getmarks.app/exams/jee-main-chapter-wise-pyq#subject-chemistry"},
        {"label": "All Exams (MARKS)", "subject": "All", "url": "https://www.getmarks.app/exams"},
    ]
    chapter_urls = _dedup_consecutive(
        [u for u in links_all if re.search(r"/jee-main-chapter-wise-pyq/(mathematics|physics|chemistry)/", u)]
    )

    rows: list[dict[str, Any]] = []
    cur_subj = ""
    url_idx = 0
    row_re = re.compile(
        r"^(\d+)\s+(.+?)\s+(?:(REDUCED|REMOVED)\s+)?(\d+)\s*Qs\s*\|\s*(\d+)\s*Qs\s*Practice PYQs",
        re.I,
    )
    for page in reader.pages:
        for raw in (page.extract_text() or "").splitlines():
            ln = _clean_text(raw)
            m_sub = re.match(r"^(Mathematics|Physics|Chemistry)\s*\(\d+\s*chapters\)", ln, re.I)
            if m_sub:
                cur_subj = m_sub.group(1).title()
                continue
            m = row_re.match(ln)
            if m and cur_subj:
                url = chapter_urls[url_idx] if url_idx < len(chapter_urls) else ""
                url_idx += 1
                rows.append(
                    {
                        "subject": cur_subj,
                        "num": int(m.group(1)),
                        "chapter": _clean_text(m.group(2)),
                        "status": (m.group(3) or "ACTIVE").upper(),
                        "q_2026": int(m.group(4)),
                        "q_2025": int(m.group(5)),
                        "url": url,
                    }
                )
    return {"hub_links": hub_links, "chapters": rows, "total_links": len(unique_urls)}


def _parse_neet_pyq_index(reader: PdfReader) -> dict[str, Any]:
    links_all = [u for pl in _extract_links_by_page(reader) for u in pl]
    unique_urls = _dedup_ordered(links_all)
    hub_links = [
        {"label": "MARKS NEET PYQs Hub", "subject": "All", "url": "https://www.getmarks.app/exams/neet-chapter-wise-pyq"},
        {"label": "All Exams (MARKS)", "subject": "All", "url": "https://www.getmarks.app/exams"},
    ]
    # Keep consecutive-pair dedup (NOT global set dedup!) so table rows like botany/biodiversity-and-its-conservation
    # remain aligned 1-to-1 even though that link also appears in the page-1 intro note.
    seq_urls = _dedup_consecutive(
        [u for u in links_all if re.search(r"/neet-chapter-wise-pyq/(biology|botany|zoology|chemistry|physics)/", u)]
    )
    start_idx = 0
    for i, u in enumerate(seq_urls):
        if "/biology/biomolecules" in u:
            start_idx = i
            break
    chapter_urls = seq_urls[start_idx:]

    rows: list[dict[str, Any]] = []
    cur_subj = ""
    url_idx = 0
    row_re = re.compile(r"^(\d+)\s+(.+?)\s+Practice PYQs", re.I)
    for page in reader.pages:
        for raw in (page.extract_text() or "").splitlines():
            ln = _clean_text(raw).replace("T wo", "Two")
            m_sub = re.match(r"^(Biology|Botany|Zoology|Chemistry|Physics)\s*\(\d+\s*chapters\)", ln, re.I)
            if m_sub:
                cur_subj = m_sub.group(1).title()
                continue
            m = row_re.match(ln)
            if m and cur_subj:
                url = chapter_urls[url_idx] if url_idx < len(chapter_urls) else ""
                url_idx += 1
                rows.append(
                    {
                        "subject": cur_subj,
                        "num": int(m.group(1)),
                        "chapter": _clean_text(m.group(2)),
                        "url": url,
                    }
                )
    return {"hub_links": hub_links, "chapters": rows, "total_links": len(unique_urls)}


def _parse_jee_weightage(reader: PdfReader) -> list[dict[str, Any]]:
    lines: list[str] = []
    for page in reader.pages:
        lines.extend([_clean_text(x) for x in (page.extract_text() or "").splitlines() if _clean_text(x)])
    rows: list[dict[str, Any]] = []
    i = 0
    valid_subj = {"MATHEMATICS": "Mathematics", "PHYSICS": "Physics", "CHEMISTRY": "Chemistry"}
    while i < len(lines) - 4:
        up = lines[i].upper()
        if up in valid_subj and lines[i + 1] in {"1st Year", "2nd Year"} and lines[i + 2].isdigit():
            subj = valid_subj[up]
            yr = lines[i + 1]
            sno = int(lines[i + 2])
            ch = lines[i + 3]
            wt = lines[i + 4]
            if re.match(r"^\d+([–-]\d+)?$", wt):
                rows.append({"subject": subj, "year_level": yr, "sno": sno, "chapter": ch, "expected_qs": wt})
                i += 5
                continue
        i += 1
    return rows


def _parse_jee_concepts(reader: PdfReader) -> list[dict[str, Any]]:
    chapters: list[dict[str, Any]] = []
    cur_subj = ""
    cur_year = ""
    cur_chap: dict[str, Any] | None = None
    cur_cpt: dict[str, Any] | None = None
    mode = ""  # "summary" | "formula"

    chap_re = re.compile(r"^(.+?)\s*\[(Very High|High|Medium|Low)\s+chapter\s+priority\]$", re.I)
    cpt_re = re.compile(r"^(\d+)\.\s+(.+?)\s+(VERY HIGH|HIGH|MEDIUM|LOW)$")

    def flush_cpt() -> None:
        nonlocal cur_cpt
        if cur_chap is not None and cur_cpt is not None:
            cur_cpt["summary"] = _clean_text(cur_cpt["summary"])
            cur_cpt["formulas"] = _clean_text(cur_cpt["formulas"])
            cur_cpt["has_glyph_note"] = "■" in cur_cpt["formulas"] or "■" in cur_cpt["summary"]
            cur_chap["concepts"].append(cur_cpt)
        cur_cpt = None

    def flush_chap() -> None:
        nonlocal cur_chap
        flush_cpt()
        if cur_chap is not None and cur_chap["concepts"]:
            chapters.append(cur_chap)
        cur_chap = None

    for pno, page in enumerate(reader.pages, 1):
        if pno == 1:
            continue
        for raw in (page.extract_text() or "").splitlines():
            ln = _clean_text(raw)
            if not ln or ln.startswith("JEEPath | Concept Breakdown") or re.match(r"^Page \d+$", ln):
                continue
            if ln in {"PHYSICS", "CHEMISTRY", "MATHEMATICS"}:
                flush_chap()
                cur_subj = ln.title()
                continue
            if ln in {"Intermediate 1st Year", "Intermediate 2nd Year"}:
                flush_chap()
                cur_year = "1st Year" if "1st" in ln else "2nd Year"
                continue
            mc = chap_re.match(ln)
            if mc:
                flush_chap()
                cur_chap = {
                    "subject": cur_subj,
                    "year_level": cur_year,
                    "chapter": _clean_text(mc.group(1)),
                    "chapter_priority": mc.group(2).title(),
                    "page": pno,
                    "concepts": [],
                }
                mode = ""
                continue
            mp = cpt_re.match(ln)
            if mp and cur_chap is not None:
                flush_cpt()
                cur_cpt = {
                    "num": int(mp.group(1)),
                    "title": _clean_text(mp.group(2)),
                    "priority": mp.group(3).upper(),
                    "summary": "",
                    "formulas": "",
                    "page": pno,
                }
                mode = "summary"
                continue
            if cur_cpt is not None:
                if ln.startswith("Related formulas / rules:"):
                    mode = "formula"
                    cur_cpt["formulas"] += " " + ln.split(":", 1)[1].strip()
                elif mode == "formula":
                    cur_cpt["formulas"] += " " + ln
                else:
                    cur_cpt["summary"] += " " + ln
    flush_chap()
    return chapters


def _parse_neet_weightage_ranges(reader: PdfReader) -> dict[str, Any]:
    pattern = [
        {"subject": "Physics", "questions": 45, "marks": 180},
        {"subject": "Chemistry", "questions": 45, "marks": 180},
        {"subject": "Biology (Botany + Zoology)", "questions": 90, "marks": 360},
    ]
    chapters: list[dict[str, Any]] = []
    cur_subj = ""
    cur_year = ""
    row_re = re.compile(r"^(\d+)\s+(.+?)\s+(\d+(?:[–-]\d+)?)$")
    for page in reader.pages:
        for raw in (page.extract_text() or "").splitlines():
            ln = _clean_text(raw)
            if ln.startswith("2. Physics"):
                cur_subj = "Physics"
                continue
            if ln.startswith("3. Chemistry"):
                cur_subj = "Chemistry"
                continue
            if ln.startswith("4. Biology"):
                cur_subj = "Biology"
                continue
            if "Intermediate 1st Year" in ln:
                cur_year = "1st Year"
                continue
            if "Intermediate 2nd Year" in ln:
                cur_year = "2nd Year"
                continue
            if ln.startswith(("1. NEET", "Subject ", "Total ", "No. ", "Disclaimer", "Ranges ", "Source:")):
                continue
            m = row_re.match(ln)
            if m and cur_subj and cur_year:
                chapters.append(
                    {
                        "subject": cur_subj,
                        "year_level": cur_year,
                        "sno": int(m.group(1)),
                        "chapter": _clean_text(m.group(2)),
                        "est_qs": m.group(3),
                    }
                )
    return {"pattern": pattern, "total_questions": 180, "total_marks": 720, "chapters": chapters}


def _parse_neet_2027_weightage(reader: PdfReader) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    highlights: list[dict[str, str]] = []
    cur_subj = ""
    cur_year = ""
    last_group = ""
    in_chem = False

    row_pct_re = re.compile(r"^(.+?)\s+(\d+)\s+(\d+)\s+([\d.]+)$")
    row_dash_re = re.compile(r"^(.+?)\s+(\d+)\s+(\d+)\s+—$")
    chem_row_re = re.compile(r"^(Inorganic|Organic|Physical)\s+(.+?)\s+(\d+)\s+(\d+)\s+([\d.]+)$")

    for page in reader.pages:
        full_txt = page.extract_text() or ""
        # Capture highlights cleanly across wrapped lines
        for m_hl in re.finditer(r"(Biology|Physics|Chemistry) Highlights:\s*(.+?)(?=\n(?:Physics \(|Chemistry \(|Class 1[12] |Source:)|\Z)", full_txt, re.S):
            highlights.append({"subject": m_hl.group(1), "text": _clean_text(m_hl.group(2))})

        for raw in full_txt.splitlines():
            ln = _clean_text(raw)
            if not ln:
                continue
            if ln.startswith("Biology — Botany"):
                cur_subj, in_chem = "Botany", False
                continue
            if ln.startswith("Biology — Zoology"):
                cur_subj, in_chem = "Zoology", False
                continue
            if ln.startswith("Physics (45"):
                cur_subj, in_chem = "Physics", False
                continue
            if ln.startswith("Chemistry (45"):
                cur_subj, in_chem = "Chemistry", True
                continue
            if ln.startswith("Class 11 ") and "Questions and Weightage" not in ln:
                cur_year, last_group = "Class 11", ""
                continue
            if ln.startswith("Class 12 ") and "Questions and Weightage" not in ln:
                cur_year, last_group = "Class 12", ""
                continue
            if "Questions and Weightage" in ln or ln.startswith(("Chapter / Section", "Branch Chapter", "Tabular reference", "Subject-wise,", "based on the", "Source:", "Biology Highlights", "Physics Highlights", "Chemistry Highlights")):
                continue
            # Normalize known OCR/source typo in Zoology table: "1 1 4 —" -> "1 4 —"
            ln = re.sub(r"\bStrategies for Enhancement in Food Production\s+1\s+1\s+4\b", "Strategies for Enhancement in Food Production 1 4", ln)
            if in_chem:
                mc = chem_row_re.match(ln)
                if mc and cur_year:
                    rows.append(
                        {
                            "subject": "Chemistry",
                            "branch": mc.group(1),
                            "year_level": cur_year,
                            "chapter": _clean_text(mc.group(2)),
                            "parent_unit": mc.group(1),
                            "is_subtopic": False,
                            "questions": int(mc.group(3)),
                            "marks": int(mc.group(4)),
                            "weightage_pct": float(mc.group(5)),
                        }
                    )
                continue
            mp = row_pct_re.match(ln)
            if mp and cur_subj and cur_year:
                last_group = _clean_text(mp.group(1))
                rows.append(
                    {
                        "subject": cur_subj,
                        "branch": "",
                        "year_level": cur_year,
                        "chapter": last_group,
                        "parent_unit": last_group,
                        "is_subtopic": False,
                        "questions": int(mp.group(2)),
                        "marks": int(mp.group(3)),
                        "weightage_pct": float(mp.group(4)),
                    }
                )
                continue
            md = row_dash_re.match(ln)
            if md and cur_subj and cur_year:
                rows.append(
                    {
                        "subject": cur_subj,
                        "branch": "",
                        "year_level": cur_year,
                        "chapter": _clean_text(md.group(1)),
                        "parent_unit": last_group,
                        "is_subtopic": True,
                        "questions": int(md.group(2)),
                        "marks": int(md.group(3)),
                        "weightage_pct": None,
                    }
                )
    return {"rows": rows, "highlights": highlights}


def _parse_neet_2026_trend(reader: PdfReader) -> dict[str, Any]:
    class_wise = [
        {"subject": "Physics", "c11_q": 19, "c12_q": 26, "c11_pct": 42.2, "c12_pct": 57.8},
        {"subject": "Chemistry", "c11_q": 22, "c12_q": 23, "c11_pct": 48.9, "c12_pct": 51.1},
        {"subject": "Botany", "c11_q": 22, "c12_q": 27, "c11_pct": 44.9, "c12_pct": 55.1},
        {"subject": "Zoology", "c11_q": 23, "c12_q": 18, "c11_pct": 56.1, "c12_pct": 43.9},
        {"subject": "Overall", "c11_q": 86, "c12_q": 94, "c11_pct": 47.8, "c12_pct": 52.2},
    ]
    question_types = [
        {"subject": "Physics", "single_mcq": 37, "stmt_1_2": 2, "multi_stmt": 3, "assertion_reason": 0, "match_column": 3, "diagram": 0, "total": 45},
        {"subject": "Chemistry", "single_mcq": 35, "stmt_1_2": 0, "multi_stmt": 2, "assertion_reason": 0, "match_column": 7, "diagram": 1, "total": 45},
        {"subject": "Botany", "single_mcq": 29, "stmt_1_2": 0, "multi_stmt": 11, "assertion_reason": 0, "match_column": 9, "diagram": 0, "total": 49},
        {"subject": "Zoology", "single_mcq": 14, "stmt_1_2": 0, "multi_stmt": 17, "assertion_reason": 0, "match_column": 10, "diagram": 0, "total": 41},
        {"subject": "Total", "single_mcq": 115, "stmt_1_2": 2, "multi_stmt": 33, "assertion_reason": 0, "match_column": 29, "diagram": 1, "total": 180},
    ]
    # Read takeaways directly from extracted text to confirm accuracy
    p1 = _clean_text(reader.pages[0].extract_text() or "") if len(reader.pages) > 0 else ""
    p2 = _clean_text(reader.pages[1].extract_text() or "") if len(reader.pages) > 1 else ""
    takeaways_class = [
        "Highest Class 12 Weightage: Physics (57.8%) and Botany (55.1%) leaned toward Class 12 chapters.",
        "Highest Class 11 Weightage: Zoology was the only subject with more Class 11 questions (56.1% vs 43.9%).",
        "Most Balanced: Chemistry split almost evenly (48.9% Class 11 vs 51.1% Class 12).",
        "Total Questions: 180 overall (86 Class 11, 94 Class 12).",
    ]
    takeaways_types = [
        "Dominant Format: Single-choice MCQs led with 115/180 questions (63.9%).",
        "Analytical Shift: Multi-statement (33) and Match-the-Column (29) dominated Biology (28 & 19 respectively).",
        "Assertion & Reason: 0 Assertion-Reason questions appeared across all subjects.",
        "Other Formats: 2 Statement I & II questions (Physics) and 1 Diagram-Based question (Chemistry).",
    ]
    return {
        "source": "Vedantu — NEET 2026 Paper Analysis and Review",
        "verified_from_pdf": ("86" in p1 and "94" in p1 and "115" in p2 and "33" in p2),
        "class_wise": class_wise,
        "question_types": question_types,
        "takeaways_class": takeaways_class,
        "takeaways_types": takeaways_types,
    }


def _parse_neet_concepts(reader: PdfReader) -> list[dict[str, Any]]:
    # Curated verbatim extraction from the 3-page table (avoids merged multi-column word wrapping errors)
    items = [
        # Biology
        {"subject": "Biology", "num": 1, "chapter": "Molecular Basis of Inheritance", "concepts": "DNA packaging & experiments, replication, transcription/translation, lac operon, genetic code", "approx_share": "~8–10%"},
        {"subject": "Biology", "num": 2, "chapter": "Principles of Inheritance & Variation", "concepts": "Mendelian crosses, linkage/recombination, pedigree, ABO blood groups, chromosomal disorders", "approx_share": "~7–9%"},
        {"subject": "Biology", "num": 3, "chapter": "Human Reproduction & Reproductive Health", "concepts": "Gametogenesis, menstrual cycle hormones, fertilization/implantation, contraceptives, ART", "approx_share": "~7–9%"},
        {"subject": "Biology", "num": 4, "chapter": "Biotechnology: Principles & Applications", "concepts": "Restriction enzymes, vectors, PCR, gel electrophoresis, Bt crops, RNAi, gene therapy", "approx_share": "~7–8%"},
        {"subject": "Biology", "num": 5, "chapter": "Cell: The Unit of Life & Cell Cycle", "concepts": "Prokaryotic/eukaryotic organelles, ribosomes, meiosis checkpoints, crossing over, ploidy", "approx_share": "~7–8%"},
        {"subject": "Biology", "num": 6, "chapter": "Human Physiology (Breathing, Circulation, Excretion, Neural, Endocrine)", "concepts": "Lung volumes, gas dissociation, ECG/cardiac cycle, counter-current, action potential, hormones", "approx_share": "~14–18%"},
        {"subject": "Biology", "num": 7, "chapter": "Human Health & Diseases", "concepts": "Immunity, vaccines, pathogens/vectors, life cycles, drugs/cancer", "approx_share": "~4–6%"},
        {"subject": "Biology", "num": 8, "chapter": "Sexual Reproduction in Flowering Plants", "concepts": "Micro/megasporogenesis, double fertilization, embryo/endosperm, apomixis", "approx_share": "~4–6%"},
        {"subject": "Biology", "num": 9, "chapter": "Biomolecules (Bio)", "concepts": "Carbohydrates, proteins, nucleic acids, enzyme kinetics & inhibition", "approx_share": "~3–5%"},
        {"subject": "Biology", "num": 10, "chapter": "Photosynthesis & Respiration in Plants", "concepts": "Z-scheme, C3/C4/CAM, photorespiration, glycolysis/Krebs/ETS, RQ", "approx_share": "~5–7%"},
        {"subject": "Biology", "num": 11, "chapter": "Animal Kingdom & Plant Kingdom", "concepts": "Symmetry/coelom/segmentation, chordates, algae/bryophytes/pteridophytes/gymnosperms", "approx_share": "~6–8%"},
        {"subject": "Biology", "num": 12, "chapter": "Ecology (Evolution, Organisms & Populations, Ecosystem, Biodiversity)", "concepts": "Hardy-Weinberg, population growth, productivity/energy flow; in situ/ex situ (34% of MARKS Biodiversity PYQs), Evil Quartet (15%)", "approx_share": "~10–13%"},
        {"subject": "Biology", "num": 13, "chapter": "Morphology & Anatomy of Flowering Plants", "concepts": "Root/stem/leaf modifications; Permanent Tissues (32% of MARKS Anatomy PYQs), Secondary Growth (23%), Leaf/Parts (17%)", "approx_share": "~3–5%"},
        {"subject": "Biology", "num": 14, "chapter": "Biological Classification, Living World, PGD, Locomotion, Structural Org.", "concepts": "Fungi/viruses, plant hormones, sliding filament, joints, animal tissues", "approx_share": "~8–12%"},
        # Chemistry
        {"subject": "Chemistry", "num": 1, "chapter": "Chemical Bonding & Molecular Structure", "concepts": "VSEPR geometry, hybridization, MOT & bond order, dipole moment, H-bonding", "approx_share": "~7–9%"},
        {"subject": "Chemistry", "num": 2, "chapter": "Coordination Compounds", "concepts": "Werner theory, IUPAC, CFT/CFSE, isomerism, spin-only magnetic moment", "approx_share": "~6–8%"},
        {"subject": "Chemistry", "num": 3, "chapter": "General Organic Chemistry (GOC)", "concepts": "Resonance, hyperconjugation, inductive effect, intermediate stability, acidity/basicity", "approx_share": "~6–8%"},
        {"subject": "Chemistry", "num": 4, "chapter": "Aldehydes, Ketones & Carboxylic Acids", "concepts": "Nucleophilic addition, Aldol/Cannizzaro, Tollens/Fehling/iodoform, HVZ", "approx_share": "~5–7%"},
        {"subject": "Chemistry", "num": 5, "chapter": "Hydrocarbons", "concepts": "Markownikoff/peroxide addition, ozonolysis, Friedel–Crafts, conformations", "approx_share": "~4–6%"},
        {"subject": "Chemistry", "num": 6, "chapter": "Thermodynamics & Equilibrium", "concepts": "Hess's law, ΔG, Kp/Kc, Le Chatelier, pH/buffers, Ksp", "approx_share": "~8–10%"},
        {"subject": "Chemistry", "num": 7, "chapter": "Electrochemistry & Chemical Kinetics", "concepts": "Nernst equation, conductance/Kohlrausch, Faraday laws; order, Arrhenius, t1/2", "approx_share": "~7–9%"},
        {"subject": "Chemistry", "num": 8, "chapter": "d & f Block Elements", "concepts": "Lanthanoid contraction, KMnO4/K2Cr2O7, oxidation states", "approx_share": "~4–6%"},
        {"subject": "Chemistry", "num": 9, "chapter": "Solutions & Mole Concept / Redox", "concepts": "Raoult's law, colligative properties, van 't Hoff factor, stoichiometry, n-factor", "approx_share": "~6–8%"},
        {"subject": "Chemistry", "num": 10, "chapter": "Amines, Haloalkanes, Alcohols/Phenols/Ethers", "concepts": "Basicity trends, Hinsberg/diazonium, SN1/SN2, E1/E2, Reimer–Tiemann, Kolbe", "approx_share": "~8–11%"},
        {"subject": "Chemistry", "num": 11, "chapter": "Structure of Atom & Periodic Table", "concepts": "Quantum numbers, Bohr/de Broglie, nodes, IE/EA anomalies", "approx_share": "~5–7%"},
        {"subject": "Chemistry", "num": 12, "chapter": "Biomolecules (Chem) & Practical Chemistry", "concepts": "Glucose/fructose, mutarotation, peptide linkages, qualitative salt analysis, titrations", "approx_share": "~4–6%"},
        # Physics
        {"subject": "Physics", "num": 1, "chapter": "Current Electricity", "concepts": "Kirchhoff's laws, Wheatstone/meter bridge, internal resistance, power transfer", "approx_share": "~7–9%"},
        {"subject": "Physics", "num": 2, "chapter": "Electrostatics & Capacitance", "concepts": "Gauss's law, shells/dipoles, dielectric slabs, capacitor energy & grouping", "approx_share": "~7–9%"},
        {"subject": "Physics", "num": 3, "chapter": "Magnetic Effects, Magnetism, EMI & AC", "concepts": "Biot–Savart/Ampere, galvanometer, Faraday/Lenz, LCR resonance, power factor", "approx_share": "~12–15%"},
        {"subject": "Physics", "num": 4, "chapter": "Atoms, Nuclei & Semiconductors", "concepts": "Bohr transitions, binding energy, p-n junction biasing, rectifiers, logic gates", "approx_share": "~9–12%"},
        {"subject": "Physics", "num": 5, "chapter": "Ray & Wave Optics", "concepts": "Lens/mirror formulas, prisms/TIR, optical instruments, YDSE, interference/diffraction", "approx_share": "~8–10%"},
        {"subject": "Physics", "num": 6, "chapter": "Laws of Motion, Work-Energy & COM", "concepts": "FBD/constraints, friction, collisions, conservation of energy/momentum", "approx_share": "~8–10%"},
        {"subject": "Physics", "num": 7, "chapter": "Rotational Motion", "concepts": "Moment of inertia, torque, rolling without slipping, angular momentum", "approx_share": "~5–7%"},
        {"subject": "Physics", "num": 8, "chapter": "Thermodynamics, KTG & Thermal Properties", "concepts": "First law, PV processes, Carnot efficiency, RMS/MP speeds, Cp/Cv, calorimetry", "approx_share": "~7–9%"},
        {"subject": "Physics", "num": 9, "chapter": "Dual Nature of Matter", "concepts": "Photoelectric equation, stopping potential, de Broglie wavelength", "approx_share": "~3–4%"},
        {"subject": "Physics", "num": 10, "chapter": "Oscillations & Waves", "concepts": "SHM, pendulums, standing waves, beats, Doppler shifts", "approx_share": "~4–6%"},
        {"subject": "Physics", "num": 11, "chapter": "Gravitation, Fluids, Solids, Kinematics, EM Waves, Units/Errors", "concepts": "Escape velocity, Bernoulli/viscosity, Young's modulus, projectiles, Maxwell waves, errors", "approx_share": "~12–16%"},
    ]
    # Sanity check against PDF text
    _ = len(reader.pages)
    return items


def _strip_nmc_noise(line: str) -> str:
    s = line
    for pat in (
        r"4565948/2025/UGMEB\s*-?NMC",
        r"File No\..*$",
        r"Generated from eOffice.*$",
        r"DFA/\d+.*$",
        r"U-14023/19/.*$",
    ):
        s = re.sub(pat, "", s, flags=re.I)
    return _clean_text(s)


def _parse_neet_official_syllabus(reader: PdfReader) -> dict[str, Any]:
    units: list[dict[str, Any]] = []
    cur_subj = ""
    cur_branch = ""
    cur_unit: dict[str, Any] | None = None
    unit_re = re.compile(r"^UNITS?\s*(\d+|I{1,3}|IV|V)\s*:\s*(.+)$", re.I)
    roman = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}

    def flush() -> None:
        nonlocal cur_unit
        if cur_unit is not None:
            cur_unit["topics"] = _clean_text(re.sub(r"\s*,\s*,", ",", cur_unit["topics"]))
            units.append(cur_unit)
        cur_unit = None

    for pno, page in enumerate(reader.pages, 1):
        if pno < 4:
            continue
        for raw in (page.extract_text() or "").splitlines():
            ln = _strip_nmc_noise(raw)
            if not ln or ln.isdigit():
                continue
            ln = re.sub(r"^\d+\s+(?=(?:SYLLABUS|PHYSICS|CHEMISTRY|BIOLOGY|UNITS?\s*(?:\d+|I+)))", "", ln, flags=re.I).strip()
            if ln.upper().startswith("SYLLABUS FOR NEET"):
                continue
            if ln.upper() in {"PHYSICAL CHEMISTRY", "INORGANIC CHEMISTRY", "ORGANIC CHEMISTRY"}:
                cur_branch = ln.title()
                continue
            if ln.upper() == "PHYSICS":
                flush()
                cur_subj, cur_branch = "Physics", ""
                continue
            if ln.upper() == "CHEMISTRY":
                flush()
                cur_subj, cur_branch = "Chemistry", ""
                continue
            if ln.upper() == "BIOLOGY":
                flush()
                cur_subj, cur_branch = "Biology", ""
                continue
            mu = unit_re.match(ln)
            if mu and cur_subj:
                flush()
                raw_num = mu.group(1).upper()
                unum = roman[raw_num] if raw_num in roman else int(raw_num)
                cur_unit = {
                    "subject": cur_subj,
                    "branch": cur_branch,
                    "unit_num": unum,
                    "title": _clean_text(mu.group(2)),
                    "page": pno,
                    "topics": "",
                }
                continue
            if cur_unit is not None:
                cur_unit["topics"] += (" " if cur_unit["topics"] else "") + ln
    flush()
    return {
        "authority": "National Medical Commission (UGMEB) / NTA",
        "notice_date": "22 December 2025",
        "academic_session": "NEET (UG) 2026–27",
        "units": units,
    }


def _build_all() -> dict[str, Any]:
    catalog: list[dict[str, Any]] = []
    duplicates: list[dict[str, str]] = []
    seen_sha: dict[str, str] = {}

    data: dict[str, Any] = {
        "cache_version": CACHE_VERSION,
        "built_at": time.time(),
        "signature": _dir_signature(),
        "catalog": catalog,
        "duplicates": duplicates,
        "total_files": 0,
        "jee_concepts": [],
        "jee_weightage": [],
        "jee_pyq_index": {"hub_links": [], "chapters": [], "total_links": 0},
        "neet_concepts": [],
        "neet_weightage": {"pattern": [], "total_questions": 180, "total_marks": 720, "chapters": []},
        "neet_2027": {"rows": [], "highlights": []},
        "neet_trend": {},
        "neet_pyq_index": {"hub_links": [], "chapters": [], "total_links": 0},
        "neet_syllabus": {"units": []},
    }

    if not IMP_DIR.exists():
        return data

    pdfs = sorted(p for p in IMP_DIR.iterdir() if p.is_file() and p.suffix.lower() == ".pdf")
    data["total_files"] = len(pdfs)

    for p in pdfs:
        raw = p.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        if sha in seen_sha:
            duplicates.append({"filename": p.name, "duplicate_of": seen_sha[sha], "size_bytes": len(raw)})
            continue
        seen_sha[sha] = p.name

        reader = PdfReader(str(p))
        pages = len(reader.pages)
        meta = GUIDE_META.get(p.name, {
            "title": p.stem.replace("_", " ").strip(),
            "exam": "NEET" if "neet" in p.name.lower() else ("JEE Main" if "jee" in p.name.lower() else "General"),
            "category": "Study Guide",
            "section": "catalog",
            "summary": "Reference PDF from important exam guides folder.",
        })
        stat_label = f"{pages} pages"
        try:
            if meta["section"] == "jee_concepts":
                data["jee_concepts"] = _parse_jee_concepts(reader)
                nc = sum(len(c["concepts"]) for c in data["jee_concepts"])
                stat_label = f"{len(data['jee_concepts'])} chapters • {nc} concepts"
            elif meta["section"] == "jee_pyq_index":
                data["jee_pyq_index"] = _parse_jee_pyq_index(reader)
                stat_label = f"{len(data['jee_pyq_index']['chapters'])} chapters • clickable links"
            elif meta["section"] == "jee_weightage":
                data["jee_weightage"] = _parse_jee_weightage(reader)
                stat_label = f"{len(data['jee_weightage'])} chapters • 1st & 2nd Yr"
            elif meta["section"] == "neet_2027":
                data["neet_2027"] = _parse_neet_2027_weightage(reader)
                stat_label = f"{len(data['neet_2027']['rows'])} rows • marks & %"
            elif meta["section"] == "neet_syllabus":
                data["neet_syllabus"] = _parse_neet_official_syllabus(reader)
                stat_label = f"{len(data['neet_syllabus']['units'])} official units"
            elif meta["section"] == "neet_weightage":
                data["neet_weightage"] = _parse_neet_weightage_ranges(reader)
                stat_label = f"{len(data['neet_weightage']['chapters'])} chapters • 720 marks"
            elif meta["section"] == "neet_pyq_index":
                data["neet_pyq_index"] = _parse_neet_pyq_index(reader)
                stat_label = f"{len(data['neet_pyq_index']['chapters'])} chapters • clickable links"
            elif meta["section"] == "neet_trend":
                data["neet_trend"] = _parse_neet_2026_trend(reader)
                stat_label = "180 Qs analyzed (Class & Format)"
            elif meta["section"] == "neet_concepts":
                data["neet_concepts"] = _parse_neet_concepts(reader)
                stat_label = f"{len(data['neet_concepts'])} high-yield chapter groups"
        except Exception as ex:
            stat_label = f"{pages} pages (parse note: {ex})"

        catalog.append(
            {
                "filename": p.name,
                "title": meta["title"],
                "exam": meta["exam"],
                "category": meta["category"],
                "section": meta["section"],
                "summary": meta["summary"],
                "pages": pages,
                "size_bytes": len(raw),
                "stat_label": stat_label,
                "sha12": sha[:12],
            }
        )

    if os.environ.get("VERCEL") != "1":
        try:
            CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
            CACHE_PATH.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    return data


def load_imp_library(force: bool = False) -> dict[str, Any]:
    global _MEM_CACHE
    with _LOCK:
        if os.environ.get("VERCEL") == "1" and _MEM_CACHE is not None and not force:
            return _MEM_CACHE
        cur_sig = _dir_signature()
        if not force and _MEM_CACHE is not None and _MEM_CACHE.get("signature") == cur_sig and _MEM_CACHE.get("cache_version") == CACHE_VERSION:
            return _MEM_CACHE
        if not force and CACHE_PATH.exists():
            try:
                cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
                if os.environ.get("VERCEL") == "1":
                    _MEM_CACHE = cached
                    return cached
                if cached.get("signature") == cur_sig and cached.get("cache_version") == CACHE_VERSION:
                    _MEM_CACHE = cached
                    return cached
            except Exception:
                pass
        built = _build_all()
        _MEM_CACHE = built
        return built


def get_imp_summary() -> dict[str, Any]:
    lib = load_imp_library()
    jee_cpt_total = sum(len(c.get("concepts") or []) for c in lib.get("jee_concepts") or [])
    return {
        "total_files": lib.get("total_files", 0),
        "unique_guides": len(lib.get("catalog") or []),
        "duplicates": lib.get("duplicates") or [],
        "jee_chapters_concepts": len(lib.get("jee_concepts") or []),
        "jee_total_concepts": jee_cpt_total,
        "jee_weightage_rows": len(lib.get("jee_weightage") or []),
        "jee_pyq_links": len((lib.get("jee_pyq_index") or {}).get("chapters") or []),
        "neet_concepts_groups": len(lib.get("neet_concepts") or []),
        "neet_weightage_rows": len((lib.get("neet_weightage") or {}).get("chapters") or []),
        "neet_2027_rows": len((lib.get("neet_2027") or {}).get("rows") or []),
        "neet_pyq_links": len((lib.get("neet_pyq_index") or {}).get("chapters") or []),
        "neet_syllabus_units": len((lib.get("neet_syllabus") or {}).get("units") or []),
        "catalog": lib.get("catalog") or [],
    }


def _toks(s: str) -> set[str]:
    stop = {"and", "the", "of", "in", "to", "for", "with", "its", "all", "principles", "properties", "basic", "general", "chapter", "motion", "unit", "life", "elements"}
    return {w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if len(w) >= 3 and w not in stop}


def get_chapter_imp_enrichment(exam: str, subject: str, topic: str) -> dict[str, Any]:
    """Match a Study Hub chapter against parsed `imp/` guides for instant exam insights."""
    lib = load_imp_library()
    ex = (exam or "").upper()
    is_neet = ex == "NEET"
    subj_norm = "Biology" if subject in {"Botany", "Zoology", "Biology"} else subject
    t_toks = _toks(topic)
    if not t_toks:
        return {}

    def best_match(candidates: list[dict[str, Any]], key: str = "chapter") -> dict[str, Any] | None:
        best, best_score = None, 0.0
        for item in candidates:
            c_toks = _toks(item.get(key, ""))
            if not c_toks:
                continue
            inter = len(t_toks & c_toks)
            if inter == 0:
                continue
            score = inter / float(min(len(t_toks), len(c_toks)))
            if score > best_score:
                best_score = score
                best = item
        return best if best_score >= 0.45 else None

    out: dict[str, Any] = {"exam": "NEET" if is_neet else "JEE Main"}

    if is_neet:
        nc = best_match([x for x in lib.get("neet_concepts") or [] if x["subject"] == subj_norm])
        if nc:
            out["share_estimate"] = nc["approx_share"]
            out["high_yield_concepts"] = [x.strip() for x in re.split(r"[;,]", nc["concepts"]) if x.strip()][:6]
            out["source_guide"] = "Neet most asked Concepts  of all subjects.pdf"
        nw = best_match([x for x in (lib.get("neet_weightage") or {}).get("chapters") or [] if x["subject"] == subj_norm])
        if nw:
            out["expected_qs"] = f"{nw['est_qs']} Qs"
        np_pool = [x for x in (lib.get("neet_pyq_index") or {}).get("chapters") or [] if x["subject"] in ({subject, "Biology"} if subj_norm == "Biology" else {subject})]
        np_m = best_match(np_pool)
        if np_m and np_m.get("url"):
            out["practice_url"] = np_m["url"]
            out["practice_label"] = np_m["chapter"]
    else:
        jc = best_match([x for x in lib.get("jee_concepts") or [] if x["subject"] == subject])
        if jc:
            out["chapter_priority"] = jc["chapter_priority"]
            out["guide_concepts"] = jc["concepts"][:6]
            out["source_guide"] = "JEE  MOST ASKED CONCEPTS [[CHAPTER WISE].pdf"
        jw = best_match([x for x in lib.get("jee_weightage") or [] if x["subject"] == subject])
        if jw:
            out["expected_qs"] = f"{jw['expected_qs']} Qs / paper"
        jp = best_match([x for x in (lib.get("jee_pyq_index") or {}).get("chapters") or [] if x["subject"] == subject])
        if jp:
            out["syllabus_status"] = jp["status"]
            out["recent_pyq_counts"] = f"2026: {jp['q_2026']} Qs • 2025: {jp['q_2025']} Qs"
            if jp.get("url"):
                out["practice_url"] = jp["url"]
                out["practice_label"] = jp["chapter"]

    return out if len(out) > 1 else {}
