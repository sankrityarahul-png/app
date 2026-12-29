"""Exam Mock Test & Chapter-Wise Test Engine (JEE, AP EAMCET, TS EAMCET, NEET).

Built directly on top of the audited 35,809-question SQLite archive (pyq_bank.db) with:
- Proper answer-key normalization (`'(1)'`..`'(4)'` AND `'1'`..`'4'`).
- Smart 4-option MCQ parser + missing-equation/figure quality detector (clean text prioritized,
  plus original PDF `rel_path` + `page_num` attached to every question for 1-click inspection).
- Server-side test sessions (`active_tests` in app_users.db) so correct answers are NEVER leaked
  before submission.
- Exam-accurate marking schemes (+4/-1 JEE & NEET; +1/0 AP & TS EAMCET).
- Subject & chapter-wise analytics, weak-chapter detection, and saved attempt history.
"""

from __future__ import annotations

import json
import os
import random
import re
import secrets
import sqlite3
import threading
import time
from collections import OrderedDict
from contextlib import closing
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pymupdf
import requests

from supabase_store import is_supabase_enabled, sb_insert, sb_select, sb_select_one, sb_update

_IS_VERCEL = os.environ.get("VERCEL") == "1"
DATA_DIR = Path(__file__).resolve().parent / "data"
PYQ_DB = DATA_DIR / "pyq_bank.db"
USERS_DB = Path("/tmp/app_users.db") if _IS_VERCEL else (DATA_DIR / "app_users.db")
ROOT_DIR = Path(__file__).resolve().parent.parent
ALLOWED_EXAM_ROOTS = [
    (ROOT_DIR / d).resolve()
    for d in ("Ap eamcet", "ts eamcet", "Jee", "Neet", "Neet'")
    if (ROOT_DIR / d).exists()
]

_LOCK = threading.RLock()
_CACHE_LOCK = threading.Lock()
_AUDIT_CACHE: dict[str, Any] | None = None
_CATALOG_CACHE: dict[str, Any] | None = None
_IMG_CACHE: OrderedDict[int, tuple[bytes, int]] = OrderedDict()
_IMG_CACHE_MAX = 256

OPT_RE_1 = re.compile(r"(.*?)\(\s*1\s*\)\s*(.*?)\(\s*2\s*\)\s*(.*?)\(\s*3\s*\)\s*(.*?)\(\s*4\s*\)\s*(.*)", re.S)
OPT_RE_A = re.compile(r"(.*?)\(\s*[Aa]\s*\)\s*(.*?)\(\s*[Bb]\s*\)\s*(.*?)\(\s*[Cc]\s*\)\s*(.*?)\(\s*[Dd]\s*\)\s*(.*)", re.S)
KEY_RE = re.compile(r"^\(?\s*([1-4A-Da-d])\s*\)?$")
KEY_MAP = {"1": 0, "2": 1, "3": 2, "4": 3, "A": 0, "B": 1, "C": 2, "D": 3}

BLANK_STEM_RE = re.compile(
    r"\b(?:mass|radius|length|velocity|charge|angle|let|if|equals|value of|mass of|radius of|speed of|because)\s+(?:is|are|was|were|will|be|and|or|,|\.|;|\?|:)"
    r"|\b(?:of|is|are|at|by|for|to|with|from)\s+(?:is|are|was|were|will|and|or|,|\.|;|\?|:)"
    r"|\b(?:defined by|given by|equal to)\s+(?:if|then|is|,|\.|;)"
    r"|\b(?:in|from|to)\s+and\s+(?:decreasing|increasing|,|\.)"
    r"|\(\s*\)|_{3,}|\b(?:as\s+)?shown\s+(?:in\s+(?:the\s+)?|below|above|here|alongside)"
    r"|\b(?:given|adjoining|adjacent|below|above|accompanying)\s+(?:fig(?:ure)?|diagram|graph|plot|circuit|table|structure|image|picture)\b"
    r"|\bfollowing\s+(?:reaction|fig(?:ure)?|diagram|graph|structure|table|compound|circuit|plot|image)\b"
    r"|\b(?:fig(?:ure)?|diagram|graph|circuit)\s+(?:below|above|shown|given|\d)\b"
    r"|\bmatch\s+(?:the\s+)?(?:list|column)\b",
    re.I,
)

EXAM_BLUEPRINTS: dict[str, dict[str, Any]] = {
    "JEE": {
        "exam": "JEE",
        "label": "JEE Main",
        "subjects": ["Physics", "Chemistry", "Mathematics"],
        "full_count": 75,
        "full_minutes": 180,
        "preset_counts": [30, 45, 75],
        "mark_correct": 4,
        "mark_wrong": -1,
        "note": "MCQ pattern (+4 correct, −1 wrong, 0 unattempted). Official paper mix.",
    },
    "AP EAMCET": {
        "exam": "AP EAMCET",
        "label": "AP EAMCET",
        "subjects": ["Physics", "Chemistry", "Mathematics"],
        "full_count": 160,
        "full_minutes": 180,
        "preset_counts": [30, 40, 80, 160],
        "mark_correct": 1,
        "mark_wrong": 0,
        "note": "No negative marking (+1 correct, 0 wrong). Standard 30-Q mock or full length.",
    },
    "TS EAMCET": {
        "exam": "TS EAMCET",
        "label": "TS EAMCET",
        "subjects": ["Physics", "Chemistry", "Mathematics"],
        "full_count": 160,
        "full_minutes": 180,
        "preset_counts": [30, 40, 80, 160],
        "mark_correct": 1,
        "mark_wrong": 0,
        "note": "No negative marking (+1 correct, 0 wrong). Standard 30-Q mock or full length.",
    },
    "NEET": {
        "exam": "NEET",
        "label": "NEET",
        "subjects": ["Physics", "Chemistry", "Botany", "Zoology"],
        "full_count": 180,
        "full_minutes": 180,
        "preset_counts": [30, 45, 90, 180],
        "mark_correct": 4,
        "mark_wrong": -1,
        "note": "All 4 subjects: Physics, Chemistry, Botany & Zoology (+4 correct, −1 wrong). 30-Q monthly standard or 180-Q full length.",
    },
}


def _pyq_conn() -> sqlite3.Connection:
    if os.environ.get("VERCEL") == "1" or os.environ.get("PYQ_READ_ONLY") == "1":
        c = sqlite3.connect(f"file:{PYQ_DB}?mode=ro&immutable=1", uri=True, timeout=20)
    else:
        c = sqlite3.connect(str(PYQ_DB), timeout=20)
    c.row_factory = sqlite3.Row
    return c


def _user_conn() -> sqlite3.Connection:
    c = sqlite3.connect(str(USERS_DB), timeout=20)
    c.row_factory = sqlite3.Row
    return c


def init_mock_db() -> None:
    if is_supabase_enabled():
        return
    with _LOCK, closing(_user_conn()) as c:
        if not _IS_VERCEL:
            c.execute("PRAGMA journal_mode=WAL")
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS active_tests (
                test_id TEXT PRIMARY KEY,
                user_id INTEGER,
                mode TEXT NOT NULL,
                exam TEXT NOT NULL,
                title TEXT NOT NULL,
                subject_filter TEXT DEFAULT '',
                topic_filter TEXT DEFAULT '',
                duration_sec INTEGER NOT NULL,
                mark_correct INTEGER NOT NULL,
                mark_wrong INTEGER NOT NULL,
                questions_json TEXT NOT NULL,
                started_at REAL NOT NULL,
                submitted INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS test_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                test_id TEXT NOT NULL UNIQUE,
                user_id INTEGER,
                mode TEXT NOT NULL,
                exam TEXT NOT NULL,
                title TEXT NOT NULL,
                subject_filter TEXT DEFAULT '',
                topic_filter TEXT DEFAULT '',
                total_questions INTEGER NOT NULL,
                attempted INTEGER NOT NULL,
                correct INTEGER NOT NULL,
                wrong INTEGER NOT NULL,
                unattempted INTEGER NOT NULL,
                score REAL NOT NULL,
                max_score REAL NOT NULL,
                accuracy_pct REAL NOT NULL,
                time_taken_sec INTEGER NOT NULL,
                duration_sec INTEGER NOT NULL,
                subject_stats_json TEXT NOT NULL,
                topic_stats_json TEXT NOT NULL,
                review_json TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_attempts_user ON test_attempts(user_id);
            """
        )
        c.commit()


def _clean_ws(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def parse_mcq_row(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any] | None:
    """Parse a raw pyq_bank question row into a clean 4-option MCQ with quality flags."""
    ans_raw = str(row["answer_key"] or "").strip()
    m_key = KEY_RE.match(ans_raw)
    if not m_key:
        return None
    correct_idx = KEY_MAP[m_key.group(1).upper()]
    text = str(row["text"] or "")
    m = OPT_RE_1.match(text) or OPT_RE_A.match(text)
    if not m:
        return None
    stem = _clean_ws(m.group(1))
    # Strip trailing page markers / noise from option 4
    o4_raw = re.split(r"\b(?:Join|MathonGo|mathongo|Q\d+\.|Answer\s*Key|ANSWER\s*KEY|Page\s+\d+|Telegram|https?://)\b", m.group(5))[0]
    opts = [_clean_ws(m.group(2)), _clean_ws(m.group(3)), _clean_ws(m.group(4)), _clean_ws(o4_raw)]
    if len(stem) < 18 or not all(len(o) >= 1 for o in opts):
        return None

    dup_opts = len({o.lower() for o in opts}) < 4
    bare_opt = any(o.lower() in {"and", "or", "at", "in", "of", "to", "by", "is", "the"} or o.lower().endswith((" at", " of", " is", " =", " and", " or")) for o in opts)
    has_blank_or_fig = bool(BLANK_STEM_RE.search(stem)) or dup_opts or bare_opt or any(len(o) <= 1 and not o.isalnum() for o in opts)
    # Score quality: 2 = crisp complete MCQ, 1 = complete 4 options but may have formula/figure gaps
    options_clean = not dup_opts and not bare_opt and all(len(o) >= 2 for o in opts)
    quality = 2 if (not has_blank_or_fig and len(stem) >= 35 and all(len(o) >= 2 for o in opts)) else 1
    return {
        "uid": f"pyq_{row['id']}",
        "source_id": int(row["id"]),
        "exam": row["exam"],
        "year": str(row["year"]),
        "shift": row["shift"] or "",
        "q_num": int(row["q_num"]),
        "subject": row["subject"],
        "topic": row["topic"],
        "page_num": int(row["page_num"] or 1),
        "rel_path": row["rel_path"] if "rel_path" in row.keys() else "",
        "stem": stem[:900],
        "options": [o[:240] for o in opts],
        "options_clean": options_clean,
        "correct_index": correct_idx,
        "quality": quality,
        "has_visual_hint": has_blank_or_fig,
    }


def _fetch_all_mcqs(exam: str = "", subject: str = "", topic: str = "", paper_id: int | None = None, clean_only: bool = True) -> list[dict[str, Any]]:
    sql = """
        SELECT q.id, q.paper_id, q.exam, q.year, q.shift, q.q_num, q.subject, q.topic,
               q.page_num, q.text, q.answer_key, p.rel_path
        FROM questions q
        JOIN papers p ON p.id = q.paper_id
        WHERE 1=1
    """
    params: list[Any] = []
    if exam:
        sql += " AND q.exam = ?"
        params.append(exam)
    if subject:
        sql += " AND q.subject = ?"
        params.append(subject)
    if topic:
        sql += " AND q.topic = ?"
        params.append(topic)
    if paper_id is not None:
        sql += " AND q.paper_id = ?"
        params.append(paper_id)

    out: list[dict[str, Any]] = []
    with closing(_pyq_conn()) as c:
        for r in c.execute(sql, params):
            parsed = parse_mcq_row(r)
            if not parsed:
                continue
            if clean_only and parsed["quality"] < 2:
                continue
            out.append(parsed)
    return out


def invalidate_mock_cache() -> None:
    global _AUDIT_CACHE, _CATALOG_CACHE
    with _CACHE_LOCK:
        _AUDIT_CACHE = None
        _CATALOG_CACHE = None


def get_quality_audit(force: bool = False) -> dict[str, Any]:
    """Honest quality report of the PYQ archive for mock & chapter test readiness."""
    global _AUDIT_CACHE
    with _CACHE_LOCK:
        if _AUDIT_CACHE is not None and not force:
            return _AUDIT_CACHE
    with closing(_pyq_conn()) as c:
        total_rows = c.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
        rows = c.execute(
            """SELECT q.id, q.exam, q.year, q.shift, q.q_num, q.subject, q.topic,
                      q.page_num, q.text, q.answer_key, p.rel_path
               FROM questions q JOIN papers p ON p.id = q.paper_id"""
        ).fetchall()
    strict_clean = 0
    needs_pdf = 0
    numerical = 0
    by_exam: dict[str, dict[str, int]] = {}
    for r in rows:
        ans = str(r["answer_key"] or "").strip()
        ex = r["exam"]
        st = by_exam.setdefault(ex, {"total": 0, "clean_text": 0, "with_pdf_options": 0, "numerical": 0})
        st["total"] += 1
        if not KEY_RE.match(ans):
            if ans.replace(".", "", 1).replace("-", "", 1).isdigit():
                numerical += 1
                st["numerical"] += 1
            continue
        p = parse_mcq_row(r)
        if p and p["quality"] == 2:
            strict_clean += 1
            st["clean_text"] += 1
        elif p:
            needs_pdf += 1
            st["with_pdf_options"] += 1
    result = {
        "total_rows": total_rows,
        "strict_clean_mcqs": strict_clean,
        "mcq_with_formula_or_diagram_hint": needs_pdf,
        "numerical_integer_questions": numerical,
        "unparsed_or_image_only": total_rows - strict_clean - needs_pdf - numerical,
        "by_exam": by_exam,
    }
    with _CACHE_LOCK:
        _AUDIT_CACHE = result
    return result


def get_test_catalog(force: bool = False) -> dict[str, Any]:
    """Return exam mock blueprints, ready chapters with exact MCQ counts, and recent mock papers."""
    global _CATALOG_CACHE
    with _CACHE_LOCK:
        if _CATALOG_CACHE is not None and not force:
            return _CATALOG_CACHE
    with closing(_pyq_conn()) as c:
        rows = c.execute(
            """SELECT q.id, q.exam, q.year, q.shift, q.q_num, q.subject, q.topic,
                      q.page_num, q.text, q.answer_key, p.rel_path
               FROM questions q JOIN papers p ON p.id = q.paper_id"""
        ).fetchall()
        papers = c.execute(
            """SELECT id, exam, year, shift, title, question_count, rel_path
               FROM papers WHERE indexed=1 AND is_duplicate=0
               ORDER BY year DESC, exam, shift LIMIT 160"""
        ).fetchall()

    chap_map: dict[tuple[str, str, str], dict[str, int]] = {}
    for r in rows:
        p = parse_mcq_row(r)
        if not p:
            continue
        k = (p["exam"], p["subject"], p["topic"])
        bucket = chap_map.setdefault(k, {"all_mcq": 0, "clean_mcq": 0})
        bucket["all_mcq"] += 1
        if p["quality"] == 2:
            bucket["clean_mcq"] += 1

    chapters = []
    for (ex, subj, topic), cnts in chap_map.items():
        if cnts["all_mcq"] < 5:
            continue
        chapters.append(
            {
                "exam": ex,
                "subject": subj,
                "topic": topic,
                "all_mcq": cnts["all_mcq"],
                "clean_mcq": cnts["clean_mcq"],
                "is_general": topic.lower().startswith("general"),
            }
        )
    # Sort real syllabus chapters first, then highest clean count
    chapters.sort(key=lambda x: (x["exam"], x["subject"], x["is_general"], -x["clean_mcq"], x["topic"]))

    result = {
        "exams": list(EXAM_BLUEPRINTS.values()),
        "chapters": chapters,
        "papers": [dict(r) for r in papers],
    }
    with _CACHE_LOCK:
        _CATALOG_CACHE = result
    return result


def render_question_image(source_id: int) -> tuple[bytes, int]:
    """Render a crisp PNG crop of the exact question (with all equations, diagrams & options) from its PDF."""
    with _CACHE_LOCK:
        cached = _IMG_CACHE.get(source_id)
        if cached is not None:
            _IMG_CACHE.move_to_end(source_id)
            return cached

    with closing(_pyq_conn()) as c:
        row = c.execute(
            """SELECT q.q_num, q.page_num, p.rel_path
               FROM questions q JOIN papers p ON p.id = q.paper_id
               WHERE q.id = ?""",
            (int(source_id),),
        ).fetchone()
    if not row or not row["rel_path"]:
        raise FileNotFoundError("Question PDF not found.")

    pdf_path = (ROOT_DIR / row["rel_path"]).resolve()
    allowed = ALLOWED_EXAM_ROOTS or [ROOT_DIR.resolve()]
    pdf_base = (os.environ.get("PDF_BASE_URL") or "").strip().rstrip("/")
    doc = None
    if any(pdf_path.is_relative_to(r) for r in allowed) and pdf_path.is_file() and pdf_path.suffix.lower() == ".pdf":
        doc = pymupdf.open(str(pdf_path))
    elif pdf_base and ".." not in str(row["rel_path"]) and not str(row["rel_path"]).startswith(("/", "\\")):
        remote_url = f"{pdf_base}/{quote(str(row['rel_path']).lstrip('/'), safe='/')}"
        r = requests.get(remote_url, timeout=15)
        if r.status_code != 200:
            raise FileNotFoundError("Remote question PDF not found.")
        doc = pymupdf.open(stream=r.content, filetype="pdf")
    else:
        raise FileNotFoundError("PDF not stored locally — set PDF_BASE_URL to view original exam pages.")

    q_num = int(row["q_num"])
    approx_page = int(row["page_num"] or 1)
    try:
        total = len(doc)
        order: list[int] = []
        for delta in (0, 1, -1, 2, -2, 3):
            idx = (approx_page - 1) + delta
            if 0 <= idx < total and idx not in order:
                order.append(idx)

        found_pidx = None
        found_clip = None
        for pidx in order:
            page = doc[pidx]
            pw, ph = page.rect.width, page.rect.height
            lines = []
            for b in page.get_text("dict").get("blocks", []):
                if b.get("type") != 0:
                    continue
                for ln in b.get("lines", []):
                    txt = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                    if txt:
                        lines.append((ln["bbox"], txt))
            lines.sort(key=lambda x: (round(x[0][1], 1), x[0][0]))

            y0 = None
            col_x0, col_x1 = 28.0, pw - 28.0
            for bbox, txt in lines:
                if re.match(rf"^Q\s*{q_num}\s*[\.\):]", txt, re.I):
                    if bbox[0] < pw * 0.28:
                        y0 = bbox[1] - 8
                        break
                    if bbox[0] >= pw * 0.45:
                        y0 = bbox[1] - 8
                        col_x0 = max(24.0, pw * 0.46)
                        break
            if y0 is None:
                for bbox, txt in lines:
                    if re.match(rf"^{q_num}\s*\.\s*(?:$|[A-Za-z(])", txt):
                        if bbox[0] < pw * 0.22:
                            y0 = bbox[1] - 8
                            break
                        if pw * 0.47 <= bbox[0] <= pw * 0.62:
                            y0 = bbox[1] - 8
                            col_x0 = max(24.0, pw * 0.46)
                            break
            if y0 is None:
                continue

            # True 2-column layout check: >= 2 real question numbers (isolated Q# or followed by letter/paren near mid gutter)
            # AND current question has no line crossing from left col past mid-page!
            right_col_qs = [
                b for b, txt in lines
                if (pw * 0.47 <= b[0] <= pw * 0.62) and re.match(r"^(?:Q\s*)?\d{1,3}\s*\.\s*(?:$|[A-Za-z(])", txt)
            ]
            # Also exclude false matches if any line on the page clearly spans full width from left margin past pw*0.58
            is_right_col = col_x0 > pw * 0.4
            crosses_mid = any(
                b[0] < pw * 0.25 and b[2] > pw * 0.58 and b[1] >= y0 - 2 and b[1] <= y0 + 180
                for b, _ in lines
            )
            has_right_col_qs = (len(right_col_qs) >= 2) and not crosses_mid
            if not is_right_col and has_right_col_qs:
                col_x1 = min(col_x1, pw * 0.505)
            y1 = ph - 26
            for bbox, txt in lines:
                if bbox[1] <= y0 + 20:
                    continue
                in_my_col = (bbox[0] >= pw * 0.45) if is_right_col else (bbox[0] < pw * 0.50 if has_right_col_qs else True)
                # Stop ABOVE inline Solution / Answer blocks in the same column so live mock images never leak answers!
                if in_my_col and re.match(r"^(?:Correct\s+Answer\s*:|Answer\s*\(|Solution\s*:|Sol\.\s|Quick\s+Tip\s*:)", txt, re.I):
                    if bbox[1] > y0 + 35:
                        y1 = bbox[1] - 6
                        break
                same_col = (bbox[0] >= pw * 0.45) if is_right_col else (bbox[0] < pw * 0.28)
                if same_col:
                    mq = re.match(r"^Q\s*(\d{1,3})\s*[\.\):]", txt, re.I)
                    if mq and int(mq.group(1)) != q_num:
                        y1 = bbox[1] - 6
                        break
                    mn = re.match(r"^(\d{1,3})\s*\.\s*(?:$|[A-Za-z(])", txt)
                    if mn and int(mn.group(1)) != q_num and int(mn.group(1)) <= 200:
                        y1 = bbox[1] - 6
                        break
                    if re.match(r"^(?:ANSWER\s*KEY|Join\s+(?:the|our)|PHYSICS|CHEMISTRY|MATHEMATICS|BIOLOGY|BOTANY|ZOOLOGY|SECTION\s*[-–A-Z0-9]|Page\s+\d+|NEET\s+Re-Exam)\b", txt, re.I):
                        if bbox[1] > y0 + 55:
                            y1 = bbox[1] - 6
                            break
            found_pidx = pidx
            found_clip = pymupdf.Rect(col_x0, max(16, y0), col_x1, min(ph - 16, max(y0 + 60, y1)))
            break

        if found_pidx is None or found_clip is None:
            # Fallback to the indexed page cleanly if marker wasn't matched
            found_pidx = max(0, min(total - 1, approx_page - 1))
            page = doc[found_pidx]
            found_clip = pymupdf.Rect(24, 24, page.rect.width - 24, page.rect.height - 24)

        pix = doc[found_pidx].get_pixmap(matrix=pymupdf.Matrix(2.0, 2.0), clip=found_clip, alpha=False)
        png_bytes = pix.tobytes("png")
        real_page = found_pidx + 1
    finally:
        doc.close()

    with _CACHE_LOCK:
        _IMG_CACHE[source_id] = (png_bytes, real_page)
        if len(_IMG_CACHE) > _IMG_CACHE_MAX:
            _IMG_CACHE.popitem(last=False)
    return png_bytes, real_page


def _strip_answers(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "index": i,
            "uid": q["uid"],
            "source_id": q.get("source_id"),
            "exam": q["exam"],
            "year": q["year"],
            "shift": q["shift"],
            "q_num": q["q_num"],
            "subject": q["subject"],
            "topic": q["topic"],
            "page_num": q["page_num"],
            "rel_path": q["rel_path"],
            "stem": q["stem"],
            "options": q["options"],
            "options_clean": q.get("options_clean", True),
            "has_visual_hint": q["has_visual_hint"],
        }
        for i, q in enumerate(questions)
    ]


def start_mock_or_chapter_test(
    *,
    user_id: int | None,
    mode: str,
    exam: str,
    count: int = 30,
    subject: str = "",
    topic: str = "",
    paper_id: int | None = None,
    clean_only: bool = True,
) -> dict[str, Any]:
    if exam not in EXAM_BLUEPRINTS:
        raise ValueError("Choose a valid exam: JEE, AP EAMCET, TS EAMCET, or NEET.")
    bp = EXAM_BLUEPRINTS[exam]
    target_n = max(5, min(160, int(count or 30)))

    selected: list[dict[str, Any]] = []
    if mode == "chapter":
        if not subject or not topic:
            raise ValueError("Pick a subject and chapter for a chapter-wise test.")
        pool = _fetch_all_mcqs(exam=exam, subject=subject, topic=topic, clean_only=clean_only)
        # Fallback cleanly to all 4-option MCQs (with original PDF link!) if strict clean pool is smaller than requested
        if len(pool) < target_n and clean_only:
            extra = _fetch_all_mcqs(exam=exam, subject=subject, topic=topic, clean_only=False)
            seen = {q["uid"] for q in pool}
            random.shuffle(extra)
            for q in extra:
                if q["uid"] not in seen:
                    pool.append(q)
                    seen.add(q["uid"])
        if len(pool) < 3:
            raise ValueError(f"Not enough playable MCQs in {exam} • {topic} yet.")
        # Shuffle within strict-clean priority first
        clean_part = [q for q in pool if q["quality"] == 2]
        other_part = [q for q in pool if q["quality"] < 2]
        random.shuffle(clean_part)
        random.shuffle(other_part)
        selected = (clean_part + other_part)[:target_n]
        title = f"{bp['label']} • {topic}"
        duration_sec = max(300, len(selected) * 120)  # 2 min per chapter question
    else:
        mode = "exam"
        if paper_id is not None:
            pool = _fetch_all_mcqs(paper_id=paper_id, clean_only=False)
            if len(pool) < 5:
                raise ValueError("Selected paper does not have enough parseable 4-option MCQs.")
            paper_exam = pool[0]["exam"]
            if paper_exam in EXAM_BLUEPRINTS:
                exam = paper_exam
                bp = EXAM_BLUEPRINTS[exam]
            pool.sort(key=lambda q: q["q_num"])
            selected = pool[:target_n]
            suffix = f" • {len(selected)} Qs" if len(pool) > len(selected) else ""
            title = f"{bp['label']} Past Paper ({pool[0]['year']} {pool[0]['shift']}{suffix})"
        else:
            # Balanced P / C / M (or P / C for NEET) random full or mini mock!
            subjects = bp["subjects"]
            # For EAMCET 160-Q style, give Maths double weight if target >= 80
            weights = {s: 2 if (s == "Mathematics" and "EAMCET" in exam) else 1 for s in subjects}
            w_sum = sum(weights.values())
            for idx_s, s in enumerate(subjects):
                want = (target_n * weights[s]) // w_sum
                if idx_s == len(subjects) - 1:
                    want = max(1, target_n - len(selected))
                pool = _fetch_all_mcqs(exam=exam, subject=s, clean_only=clean_only)
                if len(pool) < want and clean_only:
                    extra = _fetch_all_mcqs(exam=exam, subject=s, clean_only=False)
                    seen = {q["uid"] for q in pool}
                    random.shuffle(extra)
                    for q in extra:
                        if q["uid"] not in seen:
                            pool.append(q)
                            seen.add(q["uid"])
                clean_part = [q for q in pool if q["quality"] == 2]
                other_part = [q for q in pool if q["quality"] < 2]
                random.shuffle(clean_part)
                random.shuffle(other_part)
                selected.extend((clean_part + other_part)[:want])
            if len(selected) < 5:
                raise ValueError(f"Not enough playable MCQs found for {bp['label']}.")
            title = f"{bp['label']} {'Full' if len(selected) >= bp['full_count'] else 'Mini'} Mock Test"
        # Proportional duration matching real exam pace
        scale = len(selected) / float(bp["full_count"])
        duration_sec = max(600, int(round(bp["full_minutes"] * 60 * scale)))

    test_id = f"tst_{int(time.time())}_{secrets.token_hex(4)}"
    now = time.time()
    q_json = json.dumps(selected, ensure_ascii=False)
    if is_supabase_enabled():
        sb_insert(
            "sv_active_tests",
            {
                "test_id": test_id,
                "user_id": user_id,
                "mode": mode,
                "exam": exam,
                "subject": subject,
                "topic": topic,
                "title": title,
                "subject_filter": subject,
                "topic_filter": topic,
                "duration_sec": duration_sec,
                "mark_correct": bp["mark_correct"],
                "mark_wrong": bp["mark_wrong"],
                "questions_json": q_json,
                "started_at": now,
                "created_at": now,
                "submitted": 0,
            },
        )
    else:
        with _LOCK, closing(_user_conn()) as c:
            c.execute(
                """INSERT INTO active_tests (test_id, user_id, mode, exam, title, subject_filter, topic_filter,
                   duration_sec, mark_correct, mark_wrong, questions_json, started_at, submitted)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                (
                    test_id, user_id, mode, exam, title, subject, topic,
                    duration_sec, bp["mark_correct"], bp["mark_wrong"], q_json, now,
                ),
            )
            c.commit()

    return {
        "test_id": test_id,
        "mode": mode,
        "exam": exam,
        "exam_label": bp["label"],
        "title": title,
        "duration_sec": duration_sec,
        "mark_correct": bp["mark_correct"],
        "mark_wrong": bp["mark_wrong"],
        "total_questions": len(selected),
        "note": bp["note"],
        "questions": _strip_answers(selected),
    }


def _grade_and_payload(row: dict[str, Any], user_id: int | None, answers: dict[str, int], time_taken_sec: int) -> dict[str, Any]:
    questions = json.loads(row["questions_json"])
    mc, mw = int(row["mark_correct"]), int(row["mark_wrong"])
    correct = wrong = unattempted = 0
    subj_stats: dict[str, dict[str, Any]] = {}
    topic_stats: dict[str, dict[str, Any]] = {}
    review = []
    for i, q in enumerate(questions):
        raw_ans = answers.get(str(i), answers.get(i, None))
        if raw_ans is not None and not isinstance(raw_ans, bool) and str(raw_ans).isdigit() and 0 <= int(raw_ans) <= 3:
            picked = int(raw_ans)
        else:
            picked = None
        ci = int(q["correct_index"])
        if picked is None:
            status = "unattempted"
            unattempted += 1
        elif picked == ci:
            status = "correct"
            correct += 1
        else:
            status = "wrong"
            wrong += 1
        s_b = subj_stats.setdefault(q["subject"], {"subject": q["subject"], "total": 0, "correct": 0, "wrong": 0, "unattempted": 0, "score": 0})
        s_b["total"] += 1
        s_b[status] += 1
        s_b["score"] += mc if status == "correct" else (mw if status == "wrong" else 0)
        t_key = f"{q['subject']}::{q['topic']}"
        t_b = topic_stats.setdefault(t_key, {"subject": q["subject"], "topic": q["topic"], "total": 0, "correct": 0, "wrong": 0, "unattempted": 0})
        t_b["total"] += 1
        t_b[status] += 1
        review.append({
            "index": i,
            "source_id": q.get("source_id"),
            "exam": q["exam"],
            "year": q["year"],
            "shift": q["shift"],
            "q_num": q["q_num"],
            "subject": q["subject"],
            "topic": q["topic"],
            "page_num": q["page_num"],
            "rel_path": q["rel_path"],
            "stem": q["stem"],
            "options": q["options"],
            "options_clean": q.get("options_clean", True),
            "picked_index": picked,
            "correct_index": ci,
            "status": status,
            "has_visual_hint": q.get("has_visual_hint", False),
        })
    attempted = correct + wrong
    score = float(correct * mc + wrong * mw)
    max_score = float(len(questions) * mc)
    accuracy = round((correct / attempted) * 100.0, 1) if attempted > 0 else 0.0
    elapsed = max(0, min(int(row["duration_sec"]), int(time_taken_sec or (time.time() - float(row["started_at"])))))
    subj_list = []
    for s_b in subj_stats.values():
        att = s_b["correct"] + s_b["wrong"]
        s_b["accuracy_pct"] = round((s_b["correct"] / att) * 100.0, 1) if att > 0 else 0.0
        subj_list.append(s_b)
    topic_list = []
    for t_b in topic_stats.values():
        att = t_b["correct"] + t_b["wrong"]
        t_b["accuracy_pct"] = round((t_b["correct"] / att) * 100.0, 1) if att > 0 else 0.0
        topic_list.append(t_b)
    topic_list.sort(key=lambda x: (x["accuracy_pct"], -x["wrong"]))
    now = time.time()
    return {
        "test_id": row["test_id"],
        "user_id": user_id if user_id is not None else row["user_id"],
        "mode": row["mode"],
        "exam": row["exam"],
        "subject": row.get("subject_filter") or "",
        "topic": row.get("topic_filter") or "",
        "title": row["title"],
        "subject_filter": row.get("subject_filter") or "",
        "topic_filter": row.get("topic_filter") or "",
        "total_q": len(questions),
        "total_questions": len(questions),
        "attempted": attempted,
        "correct": correct,
        "wrong": wrong,
        "unattempted": unattempted,
        "score": score,
        "max_score": max_score,
        "accuracy_pct": accuracy,
        "time_taken_sec": elapsed,
        "duration_sec": int(row["duration_sec"]),
        "summary_json": json.dumps({"subjects": subj_list, "topics": topic_list}, ensure_ascii=False),
        "subject_stats_json": json.dumps(subj_list, ensure_ascii=False),
        "topic_stats_json": json.dumps(topic_list, ensure_ascii=False),
        "review_json": json.dumps(review, ensure_ascii=False),
        "submitted_at": now,
        "created_at": now,
    }


def submit_test_attempt(test_id: str, user_id: int | None, answers: dict[str, int], time_taken_sec: int = 0) -> dict[str, Any]:
    """Grade test server-side against stored official keys, save attempt, and return full analysis."""
    if is_supabase_enabled():
        row = sb_select_one("sv_active_tests", {"test_id": f"eq.{test_id}"})
        if not row:
            raise ValueError("Test session not found.")
        if row.get("user_id") is not None and row["user_id"] != user_id:
            raise PermissionError("This test belongs to a different account.")
        if row.get("submitted"):
            prev = sb_select_one("sv_test_attempts", {"test_id": f"eq.{test_id}"})
            if prev:
                return _format_attempt(prev)
        att_data = _grade_and_payload(row, user_id, answers, time_taken_sec)
        sb_update("sv_active_tests", {"test_id": f"eq.{test_id}"}, {"submitted": 1})
        saved = sb_insert("sv_test_attempts", att_data, upsert=True, on_conflict="test_id")
        return _format_attempt(saved or att_data)

    with _LOCK, closing(_user_conn()) as c:
        row = c.execute("SELECT * FROM active_tests WHERE test_id=?", (test_id,)).fetchone()
        if not row:
            raise ValueError("Test session not found.")
        if row["user_id"] is not None and row["user_id"] != user_id:
            raise PermissionError("This test belongs to a different account.")
        if row["submitted"]:
            prev = c.execute("SELECT * FROM test_attempts WHERE test_id=?", (test_id,)).fetchone()
            if prev:
                return _format_attempt(prev)
        att = _grade_and_payload(dict(row), user_id, answers, time_taken_sec)
        c.execute("UPDATE active_tests SET submitted=1 WHERE test_id=?", (test_id,))
        c.execute(
            """INSERT INTO test_attempts (
                test_id, user_id, mode, exam, title, subject_filter, topic_filter,
                total_questions, attempted, correct, wrong, unattempted, score, max_score,
                accuracy_pct, time_taken_sec, duration_sec, subject_stats_json, topic_stats_json, review_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                att["test_id"], att["user_id"], att["mode"], att["exam"], att["title"],
                att["subject_filter"], att["topic_filter"], att["total_questions"],
                att["attempted"], att["correct"], att["wrong"], att["unattempted"],
                att["score"], att["max_score"], att["accuracy_pct"], att["time_taken_sec"],
                att["duration_sec"], att["subject_stats_json"], att["topic_stats_json"],
                att["review_json"], att["created_at"],
            ),
        )
        c.commit()
        att_row = c.execute("SELECT * FROM test_attempts WHERE test_id=?", (test_id,)).fetchone()
        return _format_attempt(att_row)


def _format_attempt(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    return {
        "test_id": row["test_id"],
        "mode": row["mode"],
        "exam": row["exam"],
        "title": row["title"],
        "subject_filter": row["subject_filter"],
        "topic_filter": row["topic_filter"],
        "total_questions": row["total_questions"],
        "attempted": row["attempted"],
        "correct": row["correct"],
        "wrong": row["wrong"],
        "unattempted": row["unattempted"],
        "score": row["score"],
        "max_score": row["max_score"],
        "accuracy_pct": row["accuracy_pct"],
        "time_taken_sec": row["time_taken_sec"],
        "duration_sec": row["duration_sec"],
        "subject_stats": json.loads(row["subject_stats_json"]),
        "topic_stats": json.loads(row["topic_stats_json"]),
        "review": json.loads(row["review_json"]),
        "created_at": row["created_at"],
    }


def list_user_attempts(user_id: int | None) -> list[dict[str, Any]]:
    if is_supabase_enabled():
        filters = {"user_id": f"eq.{int(user_id)}"} if user_id is not None else {"user_id": "is.null"}
        cols = "test_id,mode,exam,title,total_questions,attempted,correct,wrong,score,max_score,accuracy_pct,time_taken_sec,created_at"
        return sb_select("sv_test_attempts", filters, columns=cols, order="created_at.desc", limit=30 if user_id is not None else 15)
    with _LOCK, closing(_user_conn()) as c:
        if user_id is not None:
            rows = c.execute(
                "SELECT test_id, mode, exam, title, total_questions, attempted, correct, wrong, score, max_score, accuracy_pct, time_taken_sec, created_at FROM test_attempts WHERE user_id=? ORDER BY id DESC LIMIT 30",
                (user_id,),
            ).fetchall()
        else:
            rows = c.execute(
                "SELECT test_id, mode, exam, title, total_questions, attempted, correct, wrong, score, max_score, accuracy_pct, time_taken_sec, created_at FROM test_attempts WHERE user_id IS NULL ORDER BY id DESC LIMIT 15"
            ).fetchall()
        return [dict(r) for r in rows]


def get_attempt_detail(test_id: str, user_id: int | None) -> dict[str, Any]:
    if is_supabase_enabled():
        row = sb_select_one("sv_test_attempts", {"test_id": f"eq.{test_id}"})
        if not row:
            raise ValueError("Attempt not found.")
        if row.get("user_id") is not None and row["user_id"] != user_id:
            raise PermissionError("Forbidden.")
        return _format_attempt(row)
    with _LOCK, closing(_user_conn()) as c:
        row = c.execute("SELECT * FROM test_attempts WHERE test_id=?", (test_id,)).fetchone()
        if not row:
            raise ValueError("Attempt not found.")
        if row["user_id"] is not None and row["user_id"] != user_id:
            raise PermissionError("Forbidden.")
        return _format_attempt(row)
