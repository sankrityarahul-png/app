"""Zero-cost Formula Book Indexer & Page Renderer for IIT-JEE-Formula-PCM.pdf."""

from __future__ import annotations

import re
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any

import pymupdf

ROOT_DIR = Path(__file__).resolve().parent.parent
FORMULA_PDF = ROOT_DIR / "IIT-JEE-Formula-PCM.pdf"

_LOCK = threading.RLock()
_INDEX_CACHE: dict[str, Any] | None = None
_PAGE_PNG_CACHE: OrderedDict[int, bytes] = OrderedDict()
_MAX_CACHE_PAGES = 96

# Curated mapping from page numbers (1-indexed) in IIT-JEE-Formula-PCM.pdf -> (Subject, Topic).
EXACT_PAGE_MAP: list[tuple[list[int], str, str]] = [
    # Mathematics (p.1-24)
    ([1, 2, 16], "Mathematics", "Straight Lines & Circles"),
    ([3, 4, 5, 6, 22, 23], "Mathematics", "Algebra, Quadratics & Progressions"),
    ([7, 8], "Mathematics", "Vectors & 3D Geometry"),
    ([9, 10, 11, 17, 18, 19], "Mathematics", "Integration & Differential Equations"),
    ([12, 24], "Mathematics", "Conic Sections"),
    ([13, 14, 15, 20], "Mathematics", "Limits, Continuity & Differentiation"),
    ([21], "Mathematics", "General Mathematics"),
    # Physics (p.25-63)
    ([25, 26, 34, 43], "Physics", "Laws of Motion & Friction"),
    ([27, 28, 29, 40, 41, 49, 50, 53, 54, 62, 63], "Physics", "Magnetism & EMI"),
    ([30, 31, 42], "Physics", "Electrostatics & Capacitance"),
    ([32, 33], "Physics", "Rotational Motion"),
    ([35], "Physics", "Modern Physics & Semiconductors"),
    ([36, 37, 38, 39], "Physics", "Current Electricity"),
    ([44, 59], "Physics", "Work, Energy & Power"),
    ([45, 58], "Physics", "Ray & Wave Optics"),
    ([46, 47, 59, 60, 61], "Physics", "Thermodynamics & KTG"),
    ([48, 51, 52], "Physics", "Properties of Matter & Fluids"),
    ([55, 56, 57], "Physics", "Oscillations & Waves"),
    # Chemistry (p.64-83)
    ([64, 65, 71, 74, 75, 76, 78], "Chemistry", "Thermodynamics & Equilibrium"),
    ([66, 67, 69, 70, 72, 73, 77, 81, 82], "Chemistry", "Mole Concept & Solutions"),
    ([68, 83], "Chemistry", "Atomic Structure"),
    ([79, 80], "Chemistry", "Electrochemistry & Kinetics"),
]

SUBJECT_PAGE_RANGES: dict[str, tuple[int, int]] = {
    "Mathematics": (1, 24),
    "Physics": (25, 63),
    "Chemistry": (64, 83),
}


def _extract_page_highlights(page_text: str) -> tuple[str, list[str]]:
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in (page_text or "").splitlines()]
    lines = [ln for ln in lines if ln and ln not in {"●", "•", "IIT JEE Formulas", "Maths Formulas", "Physics Formulas", "Chemistry Formulas"}]
    title = ""
    for ln in lines[:6]:
        if any(k in ln.lower() for k in ("formula", "part ", "theorem", "law", "equation", "circle", "integration", "vector", "entropy", "enthalpy", "equilibrium", "capacitor")):
            title = ln[:90]
            break
    if not title and lines:
        title = lines[0][:80]

    # Collect readable formula / rule bullets
    snippets: list[str] = []
    cur = ""
    for ln in lines:
        if len(ln) <= 2 and not ln.isalpha():
            cur = (cur + " " + ln).strip()
            continue
        if len(cur) > 0 and len(cur) < 160 and (len(ln) < 35 or "=" in ln or "→" in ln):
            cur = (cur + " " + ln).strip()
        else:
            if cur and len(cur) >= 10:
                snippets.append(cur[:180])
            cur = ln
        if len(snippets) >= 6:
            break
    if cur and len(cur) >= 10 and len(snippets) < 6:
        snippets.append(cur[:180])
    return title, snippets


def get_formula_index() -> dict[str, Any]:
    global _INDEX_CACHE
    with _LOCK:
        if _INDEX_CACHE is not None:
            return _INDEX_CACHE

    if not FORMULA_PDF.exists():
        return {"available": False, "total_pages": 0, "by_topic": {}, "subject_ranges": SUBJECT_PAGE_RANGES, "pages": {}}

    doc = pymupdf.open(str(FORMULA_PDF))
    try:
        total_pages = len(doc)
        pages_info: dict[int, dict[str, Any]] = {}
        for idx in range(total_pages):
            pno = idx + 1
            title, snips = _extract_page_highlights(doc[idx].get_text("text"))
            subj = "Mathematics" if pno <= 24 else ("Physics" if pno <= 63 else "Chemistry")
            pages_info[pno] = {"page": pno, "subject": subj, "title": title, "snippets": snips}
    finally:
        doc.close()

    by_topic: dict[str, list[int]] = {}
    for pnums, subj, topic in EXACT_PAGE_MAP:
        valid = [p for p in pnums if 1 <= p <= total_pages]
        by_topic[f"{subj}::{topic}"] = valid

    res = {
        "available": True,
        "total_pages": total_pages,
        "by_topic": by_topic,
        "subject_ranges": SUBJECT_PAGE_RANGES,
        "pages": pages_info,
    }
    with _LOCK:
        _INDEX_CACHE = res
    return res


def get_chapter_formulas(subject: str, topic: str) -> dict[str, Any]:
    idx = get_formula_index()
    if not idx.get("available"):
        return {"available": False, "exact_match": False, "pages": [], "subject_range": None, "highlights": []}

    pnums = list(idx["by_topic"].get(f"{subject}::{topic}", []))
    srange = idx["subject_ranges"].get(subject)
    exact_match = bool(pnums)

    highlights = []
    for p in pnums:
        info = idx["pages"].get(p)
        if info:
            highlights.append(info)
    return {
        "available": True,
        "exact_match": exact_match,
        "total_pdf_pages": idx["total_pages"],
        "pages": pnums,
        "subject_range": list(srange) if srange else None,
        "highlights": highlights,
    }


def render_formula_page_png(page_num: int) -> bytes:
    if not FORMULA_PDF.exists():
        raise FileNotFoundError("IIT-JEE-Formula-PCM.pdf not found.")
    with _LOCK:
        cached = _PAGE_PNG_CACHE.get(page_num)
        if cached is not None:
            _PAGE_PNG_CACHE.move_to_end(page_num)
            return cached

    doc = pymupdf.open(str(FORMULA_PDF))
    try:
        pidx = max(0, min(len(doc) - 1, int(page_num) - 1))
        page = doc[pidx]
        # Clean crisp crop excluding outer blank margins
        clip = pymupdf.Rect(20, 18, max(80, page.rect.width - 20), max(80, page.rect.height - 18))
        pix = page.get_pixmap(matrix=pymupdf.Matrix(2.0, 2.0), clip=clip, alpha=False)
        png = pix.tobytes("png")
    finally:
        doc.close()

    with _LOCK:
        _PAGE_PNG_CACHE[page_num] = png
        if len(_PAGE_PNG_CACHE) > _MAX_CACHE_PAGES:
            _PAGE_PNG_CACHE.popitem(last=False)
    return png
