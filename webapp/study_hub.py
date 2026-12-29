"""Exam Prep Roadmap, Chapter Weightage, Repeated PYQ Finder & Cached Chapter Study Kits.

Implements the complete 3-exam preparation hub:
1. JEE MAINS - ENGINEERING (MPC): Syllabus & 1st/2nd-Year Weightage, Important Concepts,
   Chapter-wise Practice (Formulas, Practice Bits, PYQs), 10 Mock Tests, AI Doubt Solving, Examiner Perspective.
2. NEET - MEDICAL (Botany, Zoology, Physics, Chemistry): Syllabus & Weightage, Repeated PYQs,
   Chapter-wise Practice, Chapter-wise Revision (Synopsis, Notes, Flashcards), 20 Mock Tests, AI Learning, Examiner Perspective.
3. AP & TG EAMCET - ENGINEERING (MPC): 1st & 2nd-Year Chapter Weightage, Priority Concepts,
   Repeated PYQs, Chapter Practice, Full-Length & 30-Q Mock Tests, AI Doubt Solving, Examiner Perspective.
4. OVERALL COMPARISON MATRIX across all 3 tracks.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from typing import Any

from openai import OpenAI

from chapter_recaps import get_curated_recap
from formula_bank import get_chapter_formulas
from imp_library import get_chapter_imp_enrichment
from luna_engine import MODEL, compute_openai_cost
from mock_tests import PYQ_DB, USERS_DB, _pyq_conn, parse_mcq_row
from pyq_bank import TOPIC_RULES, pick_reference_questions
from supabase_store import is_supabase_enabled, sb_insert, sb_select, sb_select_one

_LOCK = threading.RLock()
_ROADMAP_CACHE: dict[str, Any] | None = None

# Exact 1st Year (Class 11) vs 2nd Year (Class 12) mapping for every chapter in TOPIC_RULES + NEET Biology.
CHAPTER_META: dict[tuple[str, str], dict[str, Any]] = {
    # Physics
    ("Physics", "Units & Measurements"): {"year": "1st Year", "ncert_weight": "Medium"},
    ("Physics", "Kinematics"): {"year": "1st Year", "ncert_weight": "High"},
    ("Physics", "Laws of Motion & Friction"): {"year": "1st Year", "ncert_weight": "High"},
    ("Physics", "Work, Energy & Power"): {"year": "1st Year", "ncert_weight": "High"},
    ("Physics", "Rotational Motion"): {"year": "1st Year", "ncert_weight": "High"},
    ("Physics", "Gravitation"): {"year": "1st Year", "ncert_weight": "Medium"},
    ("Physics", "Properties of Matter & Fluids"): {"year": "1st Year", "ncert_weight": "Medium"},
    ("Physics", "Thermodynamics & KTG"): {"year": "1st Year", "ncert_weight": "High"},
    ("Physics", "Oscillations & Waves"): {"year": "1st Year", "ncert_weight": "High"},
    ("Physics", "Electrostatics & Capacitance"): {"year": "2nd Year", "ncert_weight": "High"},
    ("Physics", "Current Electricity"): {"year": "2nd Year", "ncert_weight": "High"},
    ("Physics", "Magnetism & EMI"): {"year": "2nd Year", "ncert_weight": "High"},
    ("Physics", "Ray & Wave Optics"): {"year": "2nd Year", "ncert_weight": "High"},
    ("Physics", "Modern Physics & Semiconductors"): {"year": "2nd Year", "ncert_weight": "High"},
    ("Physics", "General Physics"): {"year": "1st & 2nd Year", "ncert_weight": "Core"},
    # Chemistry
    ("Chemistry", "Atomic Structure"): {"year": "1st Year", "ncert_weight": "High"},
    ("Chemistry", "Chemical Bonding & Periodic"): {"year": "1st Year", "ncert_weight": "High"},
    ("Chemistry", "Mole Concept & Solutions"): {"year": "1st & 2nd Year", "ncert_weight": "High"},
    ("Chemistry", "Thermodynamics & Equilibrium"): {"year": "1st Year", "ncert_weight": "High"},
    ("Chemistry", "General Organic & Isomerism"): {"year": "1st Year", "ncert_weight": "High"},
    ("Chemistry", "Hydrocarbons & Haloalkanes"): {"year": "1st & 2nd Year", "ncert_weight": "High"},
    ("Chemistry", "s/p-Block & Metallurgy"): {"year": "1st & 2nd Year", "ncert_weight": "Medium"},
    ("Chemistry", "Electrochemistry & Kinetics"): {"year": "2nd Year", "ncert_weight": "High"},
    ("Chemistry", "Coordination & d/f-Block"): {"year": "2nd Year", "ncert_weight": "High"},
    ("Chemistry", "Alcohols, Carbonyls & Acids"): {"year": "2nd Year", "ncert_weight": "High"},
    ("Chemistry", "Amines & Biomolecules"): {"year": "2nd Year", "ncert_weight": "Medium"},
    ("Chemistry", "General Chemistry"): {"year": "1st & 2nd Year", "ncert_weight": "Core"},
    # Mathematics
    ("Mathematics", "Algebra, Quadratics & Progressions"): {"year": "1st Year", "ncert_weight": "High"},
    ("Mathematics", "Straight Lines & Circles"): {"year": "1st Year", "ncert_weight": "High"},
    ("Mathematics", "Conic Sections"): {"year": "1st Year", "ncert_weight": "High"},
    ("Mathematics", "Sets, Relations & Functions"): {"year": "1st & 2nd Year", "ncert_weight": "High"},
    ("Mathematics", "Permutations, Combinations & Probability"): {"year": "1st & 2nd Year", "ncert_weight": "High"},
    ("Mathematics", "Trigonometry & Inverse Trig"): {"year": "1st & 2nd Year", "ncert_weight": "Medium"},
    ("Mathematics", "Matrices & Determinants"): {"year": "2nd Year", "ncert_weight": "High"},
    ("Mathematics", "Limits, Continuity & Differentiation"): {"year": "2nd Year", "ncert_weight": "High"},
    ("Mathematics", "Integration & Differential Equations"): {"year": "2nd Year", "ncert_weight": "High"},
    ("Mathematics", "Vectors & 3D Geometry"): {"year": "2nd Year", "ncert_weight": "High"},
    ("Mathematics", "General Mathematics"): {"year": "1st & 2nd Year", "ncert_weight": "Core"},
}

NEET_BIOLOGY_TOPICS: dict[str, list[tuple[str, str, str, float]]] = {
    "Botany": [
        ("Plant Kingdom & Biological Classification", "1st Year", "High", 12.0),
        ("Morphology & Anatomy of Flowering Plants", "1st Year", "High", 14.0),
        ("Cell: The Unit of Life & Cell Cycle", "1st Year", "High", 16.0),
        ("Photosynthesis & Respiration in Plants", "1st Year", "High", 14.0),
        ("Plant Growth & Regulators", "1st Year", "Medium", 9.0),
        ("Sexual Reproduction in Flowering Plants", "2nd Year", "High", 15.0),
        ("Molecular Basis of Inheritance (Botany)", "2nd Year", "High", 12.0),
        ("Ecosystem, Biodiversity & Organisms", "2nd Year", "Medium", 8.0),
    ],
    "Zoology": [
        ("Animal Kingdom & Structural Organisation", "1st Year", "High", 13.0),
        ("Biomolecules (Enzymes & Proteins)", "1st Year", "High", 12.0),
        ("Breathing, Body Fluids & Circulation", "1st Year", "High", 14.0),
        ("Excretion, Locomotion & Neural Control", "1st Year", "High", 14.0),
        ("Chemical Coordination & Integration", "1st Year", "Medium", 9.0),
        ("Human Reproduction & Reproductive Health", "2nd Year", "High", 13.0),
        ("Principles of Inheritance & Biotechnology", "2nd Year", "High", 16.0),
        ("Human Health, Disease & Evolution", "2nd Year", "Medium", 9.0),
    ],
}

ROADMAP_BLUEPRINT = {
    "tracks": [
        {
            "id": "JEE",
            "title": "1. JEE MAINS – ENGINEERING (MPC)",
            "accent": "navy",
            "mock_count": 10,
            "items": [
                {"sno": 1, "cat": "Syllabus & Weightage", "detail": "1st and 2nd-year syllabus with chapter-wise weightage, in order of priority.", "action": "syllabus"},
                {"sno": 2, "cat": "Subjects", "detail": "Mathematics, Physics and Chemistry.", "action": "syllabus"},
                {"sno": 3, "cat": "Important Concepts", "detail": "Chapter-wise frequently asked concepts.", "action": "concepts"},
                {"sno": 4, "cat": "Chapter-wise Practice", "detail": "1. Formulas • 2. Practice Bits • 3. Previous Year Questions (PYQs).", "action": "practice"},
                {"sno": 5, "cat": "Mock Tests", "detail": "10 Full-Length & 30-Q Mock Tests.", "action": "mocks"},
                {"sno": 6, "cat": "AI Doubt Solving", "detail": "Solve doubts and clarify concepts using AI visual videos.", "action": "video"},
                {"sno": 7, "cat": "Examiner's Perspective", "detail": "Prepare question papers from the examiner's point of view, based on PYQs.", "action": "examiner"},
            ],
        },
        {
            "id": "NEET",
            "title": "2. NEET – MEDICAL (BIOLOGY, PHYSICS & CHEMISTRY)",
            "accent": "green",
            "mock_count": 20,
            "items": [
                {"sno": 1, "cat": "Syllabus & Weightage", "detail": "1st and 2nd-year syllabus with weightage.", "action": "syllabus"},
                {"sno": 2, "cat": "Subjects", "detail": "Botany, Zoology, Physics and Chemistry.", "action": "syllabus"},
                {"sno": 3, "cat": "Important Concepts", "detail": "Repeated PYQs and chapter-wise frequently asked concepts, arranged by priority.", "action": "repeated"},
                {"sno": 4, "cat": "Chapter-wise Practice", "detail": "1. Formulas • 2. Practice Bits • 3. Previous Year Questions (PYQs).", "action": "practice"},
                {"sno": 5, "cat": "Chapter-wise Revision", "detail": "Chapter-wise synopsis, revision notes and flashcards.", "action": "revision"},
                {"sno": 6, "cat": "Mock Tests", "detail": "20 Full-Length & 30-Q Mock Tests.", "action": "mocks"},
                {"sno": 7, "cat": "AI Learning & Doubt Solving", "detail": "Learn concepts and clarify doubts using AI.", "action": "video"},
                {"sno": 8, "cat": "Examiner's Perspective", "detail": "Prepare question papers from the examiner's point of view, based on PYQs.", "action": "examiner"},
            ],
        },
        {
            "id": "EAMCET",
            "title": "3. AP & TG EAMCET – ENGINEERING (MPC)",
            "accent": "teal",
            "mock_count": 10,
            "items": [
                {"sno": 1, "cat": "Syllabus & Weightage", "detail": "Chapter-wise syllabus for 1st and 2nd year, including weightage for each chapter.", "action": "syllabus"},
                {"sno": 2, "cat": "Subjects", "detail": "Mathematics, Physics and Chemistry (MPC).", "action": "syllabus"},
                {"sno": 3, "cat": "Important Concepts", "detail": "Chapter-wise most frequently asked concepts, arranged according to priority.", "action": "concepts"},
                {"sno": 4, "cat": "Repeated Questions", "detail": "Chapter-wise repeated Previous Year Questions (PYQs).", "action": "repeated"},
                {"sno": 5, "cat": "Chapter-wise Practice", "detail": "1. Formulas • 2. Practice Bits • 3. PYQs.", "action": "practice"},
                {"sno": 6, "cat": "Mock Tests", "detail": "Full-Length & 30-Q Mock Tests.", "action": "mocks"},
                {"sno": 7, "cat": "AI Doubt Solving", "detail": "Solve doubts and clarify concepts using AI.", "action": "video"},
                {"sno": 8, "cat": "Examiner's Perspective", "detail": "Prepare question papers from the examiner's point of view, based on PYQs.", "action": "examiner"},
            ],
        },
    ],
    "comparison": [
        {"feature": "1st & 2nd-year syllabus", "jee": True, "neet": True, "eamcet": True, "tab": "syllabus"},
        {"feature": "Chapter-wise weightage", "jee": True, "neet": True, "eamcet": True, "tab": "syllabus"},
        {"feature": "Important concepts", "jee": True, "neet": True, "eamcet": True, "tab": "concepts"},
        {"feature": "Repeated PYQs", "jee": True, "neet": True, "eamcet": True, "tab": "repeated"},
        {"feature": "Formulas & Practice Bits", "jee": True, "neet": True, "eamcet": True, "tab": "practice"},
        {"feature": "Chapter-wise synopsis", "jee": False, "neet": True, "eamcet": False, "tab": "revision", "note": "Highlighted in NEET; available across chapters"},
        {"feature": "Revision flashcards", "jee": False, "neet": True, "eamcet": False, "tab": "revision", "note": "Highlighted in NEET; available across chapters"},
        {"feature": "Mock test series packs", "jee": "10 Packs", "neet": "20 Packs", "eamcet": "Full / 30-Q Custom", "tab": "mocks"},
        {"feature": "AI doubt solving (Visual Video)", "jee": True, "neet": True, "eamcet": True, "tab": "video"},
        {"feature": "Examiner-based question papers", "jee": True, "neet": True, "eamcet": True, "tab": "examiner"},
    ],
}

STOPWORDS = {
    "a", "an", "the", "of", "is", "are", "was", "were", "in", "on", "at", "to", "for", "from", "by", "with",
    "and", "or", "if", "then", "that", "this", "which", "following", "given", "below", "above", "two", "one",
    "statement", "statements", "assertion", "reason", "choose", "correct", "answer", "options", "find", "value",
    "when", "where", "what", "will", "be", "has", "have", "can", "into", "respect", "respectively", "body",
    "particle", "constant", "system", "let", "equal", "equals", "ratio", "calculate", "determine",
}

KIT_PROMPT = """You are a senior JEE / NEET / AP & TS EAMCET curriculum author.
Create a concise, ultra-practical student Chapter Study Kit in JSON for:
Exam: {exam}
Subject: {subject}
Chapter: {topic}

Return ONLY valid JSON:
{{
  "important_concepts": [
    {{"title": "Concept name", "priority": "High | Medium", "summary": "1-2 clear student sentences"}}
  ],
  "formulas": [
    {{"name": "Formula / Rule name", "formula": "clean Unicode math expression", "when_to_use": "1 short line"}}
  ],
  "synopsis": ["3-4 crisp key takeaway bullets covering 1st/2nd year essentials"],
  "revision_notes": ["4-5 high-yield points, exceptions, and common traps to avoid"],
  "flashcards": [
    {{"front": "Quick recall prompt or formula question", "back": "Crisp exact answer / rule"}}
  ],
  "examiner_perspective": [
    {{"pattern": "How examiners test this chapter", "trap": "Most common student mistake or trap option", "shortcut": "Fastest exam check / trick"}}
  ]
}}

Rules:
- Keep counts exact: 4 important_concepts, 5 formulas, 4 synopsis bullets, 4 revision_notes, 6 flashcards, 3 examiner_perspective items.
- Use clean Unicode math symbols (², ³, √, π, θ, Δ, λ, Ω, ±, →, °) — NO LaTeX backslashes.
- Keep text crisp, accurate, and student-friendly."""


def init_hub_db() -> None:
    if is_supabase_enabled():
        return
    with _LOCK, closing(sqlite3.connect(str(USERS_DB), timeout=20)) as c:
        if os.environ.get("VERCEL") != "1":
            c.execute("PRAGMA journal_mode=WAL")
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS chapter_kits (
                cache_key TEXT PRIMARY KEY,
                exam TEXT NOT NULL,
                subject TEXT NOT NULL,
                topic TEXT NOT NULL,
                kit_json TEXT NOT NULL,
                openai_cost_usd REAL NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            );
            """
        )
        c.commit()


def invalidate_hub_cache() -> None:
    global _ROADMAP_CACHE
    with _LOCK:
        _ROADMAP_CACHE = None


def _norm_exam_filter(exam: str) -> list[str]:
    ex = (exam or "").strip().upper()
    if ex in {"EAMCET", "AP & TG EAMCET", "AP/TS EAMCET"}:
        return ["AP EAMCET", "TS EAMCET"]
    if ex in {"AP", "AP EAMCET"}:
        return ["AP EAMCET"]
    if ex in {"TS", "TG", "TS EAMCET", "TG EAMCET"}:
        return ["TS EAMCET"]
    if ex == "NEET":
        return ["NEET"]
    return ["JEE"]


def get_hub_roadmap(force: bool = False) -> dict[str, Any]:
    """Return all 3 exam tracks, overall comparison table, and live priority-ranked syllabus weightage."""
    global _ROADMAP_CACHE
    with _LOCK:
        if _ROADMAP_CACHE is not None and not force:
            return _ROADMAP_CACHE

    init_hub_db()
    cached_keys: set[str] = set()
    if is_supabase_enabled():
        for r in sb_select("sv_chapter_kits", columns="cache_key"):
            if r.get("cache_key"):
                cached_keys.add(r["cache_key"])
    else:
        with closing(sqlite3.connect(str(USERS_DB), timeout=20)) as uc:
            for (k,) in uc.execute("SELECT cache_key FROM chapter_kits"):
                cached_keys.add(k)

    # Aggregate PYQ & clean MCQ counts by (exam, subject, topic)
    counts: dict[tuple[str, str, str], dict[str, int]] = defaultdict(lambda: {"pyqs": 0, "clean_mcqs": 0, "all_mcqs": 0})
    with closing(_pyq_conn()) as c:
        rows = c.execute(
            "SELECT id, exam, year, shift, q_num, subject, topic, page_num, text, answer_key FROM questions"
        ).fetchall()
    for r in rows:
        k = (r["exam"], r["subject"], r["topic"])
        counts[k]["pyqs"] += 1
        p = parse_mcq_row(r)
        if p:
            counts[k]["all_mcqs"] += 1
            if p["quality"] == 2:
                counts[k]["clean_mcqs"] += 1

    # Build normalized syllabus weightage per track ("JEE", "NEET", "AP EAMCET", "TS EAMCET", "EAMCET")
    track_syllabus: dict[str, list[dict[str, Any]]] = {}
    for track_id, exam_list in [
        ("JEE", ["JEE"]),
        ("NEET", ["NEET"]),
        ("AP EAMCET", ["AP EAMCET"]),
        ("TS EAMCET", ["TS EAMCET"]),
        ("EAMCET", ["AP EAMCET", "TS EAMCET"]),
    ]:
        # Combine raw counts across exam_list
        merged: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: {"pyqs": 0, "clean_mcqs": 0, "all_mcqs": 0})
        subj_totals: dict[str, int] = defaultdict(int)
        for ex in exam_list:
            for (cex, subj, topic), vals in counts.items():
                if cex != ex:
                    continue
                merged[(subj, topic)]["pyqs"] += vals["pyqs"]
                merged[(subj, topic)]["clean_mcqs"] += vals["clean_mcqs"]
                merged[(subj, topic)]["all_mcqs"] += vals["all_mcqs"]
                subj_totals[subj] += vals["pyqs"]

        # Ensure curated syllabus chapters show up cleanly even if low count
        chapters_out: list[dict[str, Any]] = []
        seen_pairs: set[tuple[str, str]] = set()
        for subj, rules in TOPIC_RULES.items():
            for topic, _ in rules:
                seen_pairs.add((subj, topic))
        for (subj, topic) in list(merged.keys()):
            seen_pairs.add((subj, topic))

        for subj, topic in seen_pairs:
            if track_id == "NEET" and subj == "Mathematics":
                continue
            vals = merged.get((subj, topic), {"pyqs": 0, "clean_mcqs": 0, "all_mcqs": 0})
            st = subj_totals.get(subj, 0)
            wt = round((vals["pyqs"] / st) * 100.0, 1) if st > 0 else 0.0
            meta = CHAPTER_META.get((subj, topic), {"year": "1st & 2nd Year", "ncert_weight": "Medium"})
            is_gen = topic.lower().startswith("general")
            if vals["pyqs"] == 0 and track_id != "NEET":
                continue
            prio = "Core" if is_gen else ("High" if (wt >= 8.5 or meta["ncert_weight"] == "High") else ("Medium" if wt >= 4.0 else "Normal"))
            ckey = f"{track_id}::{subj}::{topic}"
            chapters_out.append(
                {
                    "exam": track_id,
                    "subject": subj,
                    "topic": topic,
                    "year_level": meta["year"],
                    "pyq_count": vals["pyqs"],
                    "all_mcq_count": vals["all_mcqs"],
                    "clean_mcq_count": vals["clean_mcqs"],
                    "weightage_pct": wt,
                    "priority": prio,
                    "is_general": is_gen,
                    "has_kit": ckey in cached_keys,
                    "data_ready": vals["pyqs"] > 0,
                }
            )

        # Merge Biology chapters carefully (only add estimated Biology rows when that exact topic has 0 PYQs)
        if track_id == "NEET":
            existing_bio = {(c["subject"], c["topic"]) for c in chapters_out if c["subject"] in {"Botany", "Zoology"}}
            for bio_subj, bio_list in NEET_BIOLOGY_TOPICS.items():
                for topic, yr_lvl, prio, wt in bio_list:
                    if (bio_subj, topic) in existing_bio:
                        continue
                    ckey = f"NEET::{bio_subj}::{topic}"
                    chapters_out.append(
                        {
                            "exam": "NEET",
                            "subject": bio_subj,
                            "topic": topic,
                            "year_level": yr_lvl,
                            "pyq_count": 0,
                            "all_mcq_count": 0,
                            "clean_mcq_count": 0,
                            "weightage_pct": wt,
                            "priority": prio,
                            "is_general": False,
                            "has_kit": ckey in cached_keys,
                            "data_ready": False,
                        }
                    )

        # Order by priority (non-general high weightage first)
        prio_rank = {"High": 0, "Medium": 1, "Normal": 2, "Core": 3}
        chapters_out.sort(key=lambda x: (x["subject"], x["is_general"], prio_rank.get(x["priority"], 9), -x["weightage_pct"], x["topic"]))
        track_syllabus[track_id] = chapters_out

    res = {
        **ROADMAP_BLUEPRINT,
        "syllabus": track_syllabus,
        "mock_packs": {
            "JEE": [{"num": i, "label": f"JEE Full/30-Q Mock #{i}"} for i in range(1, 11)],
            "NEET": [{"num": i, "label": f"NEET Full/30-Q Mock #{i}"} for i in range(1, 21)],
            "EAMCET": [{"num": i, "label": f"EAMCET Full/30-Q Mock #{i}"} for i in range(1, 11)],
            "AP EAMCET": [{"num": i, "label": f"AP EAMCET Mock #{i}"} for i in range(1, 11)],
            "TS EAMCET": [{"num": i, "label": f"TS EAMCET Mock #{i}"} for i in range(1, 11)],
        },
    }
    with _LOCK:
        _ROADMAP_CACHE = res
    return res


def _stem_tokens(text: str) -> set[str]:
    stem = re.split(r"\(\s*[1Aa]\s*\)", text or "", maxsplit=1)[0].lower()
    words = re.findall(r"[a-z]{3,}", stem)
    return {w for w in words if w not in STOPWORDS}


def _cluster_repeated(items: list[dict[str, Any]], max_groups: int = 8) -> list[dict[str, Any]]:
    used: set[int] = set()
    groups: list[dict[str, Any]] = []
    for i, a in enumerate(items):
        if i in used:
            continue
        cluster = [a]
        ta = a["tokens"]
        for j in range(i + 1, len(items)):
            if j in used:
                continue
            b = items[j]
            if b["paper_id"] == a["paper_id"]:
                continue
            tb = b["tokens"]
            inter = len(ta & tb)
            if inter < 4:
                continue
            union = len(ta | tb)
            if union and (inter / float(union)) >= 0.36:
                cluster.append(b)
                used.add(j)
        if len(cluster) >= 2:
            used.add(i)
            cluster.sort(key=lambda x: (-x["quality"], -int(x["year"]) if x["year"].isdigit() else 0))
            years = sorted({f"{x['exam']} {x['year']}" for x in cluster}, reverse=True)
            shared_kw = sorted(set.intersection(*(x["tokens"] for x in cluster[:3])), key=len, reverse=True)[:5]
            groups.append(
                {
                    "repeat_count": len(cluster),
                    "years_label": " • ".join(years[:5]),
                    "keywords": shared_kw,
                    "questions": [{k: v for k, v in x.items() if k != "tokens"} for x in cluster[:4]],
                }
            )
    groups.sort(key=lambda g: (-g["repeat_count"], -len(g["keywords"])))
    return groups[:max_groups]


def find_repeated_pyqs(exam: str, subject: str, topic: str, max_groups: int = 8) -> list[dict[str, Any]]:
    """$0.00 OpenAI cross-year repeated question / recurring concept finder on real archive PYQs."""
    exam_list = _norm_exam_filter(exam)
    placeholders = ",".join("?" for _ in exam_list)
    with closing(_pyq_conn()) as c:
        rows = c.execute(
            f"""
            SELECT q.id, q.paper_id, q.exam, q.year, q.shift, q.q_num, q.subject, q.topic,
                   q.page_num, q.text, q.answer_key, p.rel_path
            FROM questions q
            JOIN papers p ON p.id = q.paper_id
            WHERE q.exam IN ({placeholders}) AND q.subject = ? AND q.topic = ?
            ORDER BY q.year DESC
            LIMIT 450
            """,
            [*exam_list, subject, topic],
        ).fetchall()

        def _to_items(rset):
            out = []
            for r in rset:
                parsed = parse_mcq_row(r)
                stem = parsed["stem"] if parsed else re.sub(r"\s+", " ", (r["text"] or "")).strip()[:300]
                toks = _stem_tokens(stem)
                if len(toks) < 4:
                    continue
                out.append(
                    {
                        "source_id": int(r["id"]),
                        "paper_id": int(r["paper_id"]),
                        "exam": r["exam"],
                        "year": str(r["year"]),
                        "shift": r["shift"] or "",
                        "q_num": int(r["q_num"]),
                        "page_num": int(r["page_num"] or 1),
                        "rel_path": r["rel_path"],
                        "stem": stem[:320],
                        "options": parsed["options"] if parsed else [],
                        "options_clean": parsed.get("options_clean", True) if parsed else False,
                        "answer_key": str(r["answer_key"] or ""),
                        "quality": parsed["quality"] if parsed else 0,
                        "tokens": toks,
                    }
                )
            return out

        groups = _cluster_repeated(_to_items(rows), max_groups=max_groups)
        # Fallback cleanly across sibling exams for the same chapter if single exam has < 2 clusters
        if len(groups) < 2 and subject in {"Physics", "Chemistry", "Mathematics"}:
            all_rows = c.execute(
                """
                SELECT q.id, q.paper_id, q.exam, q.year, q.shift, q.q_num, q.subject, q.topic,
                       q.page_num, q.text, q.answer_key, p.rel_path
                FROM questions q JOIN papers p ON p.id = q.paper_id
                WHERE q.subject = ? AND q.topic = ?
                ORDER BY q.year DESC LIMIT 450
                """,
                (subject, topic),
            ).fetchall()
            extra = _cluster_repeated(_to_items(all_rows), max_groups=max_groups)
            seen_labels = {g["years_label"] for g in groups}
            for g in extra:
                if g["years_label"] not in seen_labels:
                    g["cross_exam"] = True
                    groups.append(g)
                if len(groups) >= max_groups:
                    break
    return groups


def _build_instant_kit(
    exam: str,
    subject: str,
    topic: str,
    chap_meta: dict[str, Any],
    pyqs: list[dict[str, Any]],
    repeated: list[dict[str, Any]],
    formulas_info: dict[str, Any],
) -> dict[str, Any]:
    """Build a complete, zero-cost, always-accessible One-Shot Chapter Recap & Study Kit."""
    recap = get_curated_recap(subject, topic)
    ar_cnt = sum(1 for q in pyqs if re.search(r"assertion|statement\s+i|match\s+list", (q.get("stem") or ""), re.I))
    rep_cnt = len(repeated)

    examiner_perspective = [
        {
            "pattern": f"Exam Weightage: {chap_meta.get('weightage_pct', 0)}% of {subject} ({chap_meta.get('pyq_count', 0)} {exam} PYQs in archive).",
            "trap": "Units mismatch, boundary sign slips, or confusing NCERT statement exceptions.",
            "shortcut": "Check dimensions and extreme values (0, ∞, symmetric cases) before full algebra.",
        },
        {
            "pattern": f"{rep_cnt} repeated cross-year concept clusters found in {topic}." if rep_cnt else f"Core formula + conceptual application questions dominate {topic}.",
            "trap": f"{ar_cnt} Assertion-Reason / Statement / Match questions seen in sample — check BOTH statements independently." if ar_cnt else "Two-step traps mixing special conditions from this chapter.",
            "shortcut": "Review Repeated PYQs & Key Formulas below first — they cover most recurring exam marks.",
        },
    ]

    if recap:
        # Merge curated textbook-grade formulas + highlights from IIT-JEE-Formula-PCM.pdf if matched
        formulas = list(recap["formulas"])
        for hl in (formulas_info.get("highlights") or [])[:2]:
            snips = hl.get("snippets") or []
            if snips:
                formulas.append(
                    {
                        "name": f"Formula Sheet Reference — {hl.get('title', subject)} (p.{hl['page']})",
                        "formula": " • ".join(snips[:2]),
                        "when_to_use": f"View full equation sheet on IIT-JEE Formula PCM page {hl['page']}",
                    }
                )
        return {
            "source": "curated_recap",
            "tagline": recap["tagline"],
            "important_concepts": recap["important_concepts"],
            "formulas": formulas,
            "synopsis": recap["synopsis"],
            "revision_notes": recap["revision_notes"],
            "flashcards": recap["flashcards"],
            "examiner_perspective": examiner_perspective,
        }

    # Generic graceful fallback if a future topic isn't in chapter_recaps yet
    formulas = []
    for hl in formulas_info.get("highlights") or []:
        snips = hl.get("snippets") or []
        if snips:
            formulas.append({"name": f"{hl.get('title', subject)} (p.{hl['page']})", "formula": " • ".join(snips[:2]), "when_to_use": f"Formula PDF p.{hl['page']}"})
    if not formulas:
        formulas.append({"name": f"{topic} Core Key Concept", "formula": f"Key laws, definitions & exam relations in {topic}", "when_to_use": "Review Practice Bits & PYQs"})

    return {
        "source": "instant_archive",
        "tagline": f"{subject} • {topic} ({chap_meta.get('year_level', '1st & 2nd Year')})",
        "important_concepts": [{"title": topic, "priority": "High", "summary": f"Accounts for {chap_meta.get('weightage_pct', 5)}% weightage in {subject}."}],
        "formulas": formulas,
        "synopsis": [f"Core concepts, formula relations, and high-frequency PYQs in {topic}."],
        "revision_notes": ["Watch out for sign conventions, boundary cases, and unit mismatches."],
        "flashcards": [{"front": f"Key focus in {topic}?", "back": f"Master formulas and solve {exam} repeated PYQs carefully."}],
        "examiner_perspective": examiner_perspective,
    }


def get_chapter_detail(exam: str, subject: str, topic: str) -> dict[str, Any]:
    """Return full live chapter details: weightage, Formula PDF pages, repeated PYQs, practice PYQs & flashcards ($0.00 instant!)."""
    init_hub_db()
    roadmap = get_hub_roadmap()
    track_key = exam.upper() if exam.upper() in roadmap["syllabus"] else "JEE"
    chap_meta = next(
        (c for c in roadmap["syllabus"].get(track_key, []) if c["subject"] == subject and c["topic"] == topic),
        {"exam": track_key, "subject": subject, "topic": topic, "year_level": "1st & 2nd Year", "pyq_count": 0, "clean_mcq_count": 0, "weightage_pct": 0.0, "priority": "Medium"},
    )

    exam_list = _norm_exam_filter(exam)
    placeholders = ",".join("?" for _ in exam_list)
    with closing(_pyq_conn()) as c:
        rows = c.execute(
            f"""
            SELECT q.id, q.exam, q.year, q.shift, q.q_num, q.subject, q.topic,
                   q.page_num, q.text, q.answer_key, p.rel_path
            FROM questions q JOIN papers p ON p.id = q.paper_id
            WHERE q.exam IN ({placeholders}) AND q.subject = ? AND q.topic = ?
            ORDER BY q.year DESC, q.q_num ASC
            LIMIT 60
            """,
            [*exam_list, subject, topic],
        ).fetchall()
    parsed_list = []
    for r in rows:
        p = parse_mcq_row(r)
        if p:
            p["answer_key"] = str(r["answer_key"] or "")
            parsed_list.append(p)
        else:
            parsed_list.append(
                {
                    "source_id": int(r["id"]),
                    "exam": r["exam"],
                    "year": str(r["year"]),
                    "shift": r["shift"] or "",
                    "q_num": int(r["q_num"]),
                    "subject": r["subject"],
                    "topic": r["topic"],
                    "page_num": int(r["page_num"] or 1),
                    "rel_path": r["rel_path"],
                    "stem": re.sub(r"\s+", " ", (r["text"] or "")).strip()[:500],
                    "options": [],
                    "options_clean": False,
                    "answer_key": str(r["answer_key"] or ""),
                    "quality": 0,
                }
            )
    parsed_list.sort(key=lambda x: (-x["quality"], -int(x["year"]) if x["year"].isdigit() else 0))
    pyq_samples = parsed_list[:20]

    repeated = find_repeated_pyqs(exam, subject, topic)
    formulas_info = get_chapter_formulas(subject, topic)

    ckey = f"{track_key}::{subject}::{topic}"
    ai_kit = None
    if is_supabase_enabled():
        krow = sb_select_one("sv_chapter_kits", {"cache_key": f"eq.{ckey}"}, columns="kit_json")
        if krow and krow.get("kit_json"):
            ai_kit = json.loads(krow["kit_json"])
            ai_kit["source"] = "ai_cached"
    else:
        with closing(sqlite3.connect(str(USERS_DB), timeout=20)) as uc:
            uc.row_factory = sqlite3.Row
            krow = uc.execute("SELECT kit_json FROM chapter_kits WHERE cache_key=?", (ckey,)).fetchone()
            if krow:
                ai_kit = json.loads(krow["kit_json"])
                ai_kit["source"] = "ai_cached"

    kit = ai_kit or _build_instant_kit(track_key, subject, topic, chap_meta, parsed_list, repeated, formulas_info)
    imp_insights = get_chapter_imp_enrichment(track_key, subject, topic)

    return {
        "chapter": chap_meta,
        "repeated_groups": repeated,
        "pyqs": pyq_samples,
        "formulas_pdf": formulas_info,
        "imp_insights": imp_insights,
        "has_ai_kit": bool(ai_kit),
        "kit": kit,
    }


def generate_chapter_kit(exam: str, subject: str, topic: str, api_key: str | None = None) -> dict[str, Any]:
    """Generate structured Formulas, Concepts, Synopsis, Flashcards & Examiner Mindset once per chapter & cache permanently."""
    init_hub_db()
    track_key = exam.upper() if exam.upper() in {"JEE", "NEET", "EAMCET", "AP EAMCET", "TS EAMCET"} else "JEE"
    if track_key in {"AP EAMCET", "TS EAMCET"}:
        ref_exam = track_key
    elif track_key == "EAMCET":
        ref_exam = "AP EAMCET"
    else:
        ref_exam = track_key

    ckey = f"{track_key}::{subject}::{topic}"
    if is_supabase_enabled():
        prev = sb_select_one("sv_chapter_kits", {"cache_key": f"eq.{ckey}"}, columns="kit_json")
        if prev and prev.get("kit_json"):
            return {"kit": json.loads(prev["kit_json"]), "cached": True, "openai_usage": None}
    else:
        with closing(sqlite3.connect(str(USERS_DB), timeout=20)) as uc:
            uc.row_factory = sqlite3.Row
            prev = uc.execute("SELECT kit_json FROM chapter_kits WHERE cache_key=?", (ckey,)).fetchone()
            if prev:
                return {"kit": json.loads(prev["kit_json"]), "cached": True, "openai_usage": None}

    key = api_key or os.environ.get("OPENAI_API_KEY")
    if not key:
        raise ValueError("Service is temporarily unavailable — OpenAI key is not loaded.")

    refs = pick_reference_questions(ref_exam, subject, topic, count=3)
    ref_txt = "\n".join(f"- [{r['exam']} {r['year']} Q{r['q_num']}] {r['text'][:180]}" for r in refs)
    prompt = KIT_PROMPT.format(exam=track_key, subject=subject, topic=topic)
    if ref_txt:
        prompt += f"\n\nReal PYQs from this chapter:\n{ref_txt}"

    client = OpenAI(api_key=key)
    resp = client.chat.completions.create(
        model=MODEL,
        response_format={"type": "json_object"},
        reasoning_effort="low",
        max_completion_tokens=1650,
        messages=[{"role": "user", "content": prompt}],
    )
    kit = json.loads(resp.choices[0].message.content or "{}")
    usage = compute_openai_cost(resp.usage)

    if is_supabase_enabled():
        sb_insert(
            "sv_chapter_kits",
            {
                "cache_key": ckey,
                "exam": track_key,
                "subject": subject,
                "topic": topic,
                "kit_json": json.dumps(kit, ensure_ascii=False),
                "openai_cost_usd": float(usage["total_cost_usd"]),
                "created_at": time.time(),
            },
            upsert=True,
            on_conflict="cache_key",
        )
    else:
        with _LOCK, closing(sqlite3.connect(str(USERS_DB), timeout=20)) as uc:
            uc.execute(
                "INSERT OR REPLACE INTO chapter_kits (cache_key, exam, subject, topic, kit_json, openai_cost_usd, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (ckey, track_key, subject, topic, json.dumps(kit, ensure_ascii=False), float(usage["total_cost_usd"]), time.time()),
            )
            uc.commit()
    invalidate_hub_cache()
    return {"kit": kit, "cached": False, "openai_usage": usage}
