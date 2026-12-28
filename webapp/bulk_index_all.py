"""One-time parallel local indexer for ALL 318 unique PYQ PDFs ($0 OpenAI cost)."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import warnings
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

warnings.filterwarnings("ignore")

from pyq_bank import DB_PATH, ROOT_DIR, classify_subject, classify_topic, init_db, sync_papers_inventory


def _parse_pdf_worker(item: dict) -> dict:
    """Parse one PDF in a worker process (no SQLite writes in workers)."""
    import warnings
    warnings.filterwarnings("ignore")
    from pypdf import PdfReader

    paper_id = item["id"]
    exam = item["exam"]
    year = item["year"]
    shift = item["shift"]
    rel_path = item["rel_path"]
    is_portal = item["is_portal_pdf"]
    pdf_path = ROOT_DIR / rel_path

    try:
        reader = PdfReader(str(pdf_path), strict=False)
        num_pages = len(reader.pages)
        if is_portal:
            return {"ok": True, "paper_id": paper_id, "num_pages": num_pages, "ak_count": 0, "q_rows": []}

        # Extract text from all pages once while recording page offsets
        page_texts = [(reader.pages[i].extract_text() or "") for i in range(num_pages)]
        tail_txt = "\n".join(page_texts[max(0, num_pages - 2) :])
        ak_map: dict[int, str] = {}
        m_ak = re.search(r"ANSW\s*ER\s*KEYS(.*)", tail_txt, re.S | re.I)
        if m_ak:
            for qn, ans in re.findall(r"(\d{1,3})\.\s*(\(\d\)|-?\d+(?:\.\d+)?)", m_ak.group(1)):
                ak_map[int(qn)] = ans

        offsets = []
        full_parts = []
        pos = 0
        for idx, pt in enumerate(page_texts):
            offsets.append((pos, idx + 1))
            full_parts.append(pt + "\n")
            pos += len(pt) + 1
        full_txt = "".join(full_parts)

        def page_for_offset(char_pos: int) -> int:
            lo, hi = 0, len(offsets) - 1
            best = 1
            while lo <= hi:
                mid = (lo + hi) // 2
                if offsets[mid][0] <= char_pos:
                    best = offsets[mid][1]
                    lo = mid + 1
                else:
                    hi = mid - 1
            return best

        ak_start = full_txt.lower().rfind("answ")
        search_txt = full_txt[:ak_start] if ak_start > len(full_txt) * 0.6 else full_txt

        raw_matches = list(re.finditer(r"(?:^|\n)\s*Q(\d{1,3})\.\s*", search_txt))
        seen_q: set[int] = set()
        matches = []
        for m in raw_matches:
            qn = int(m.group(1))
            if 1 <= qn <= 200 and qn not in seen_q:
                seen_q.add(qn)
                matches.append((qn, m))

        total_q = max((qn for qn, _ in matches), default=len(ak_map) or 90)
        q_rows = []
        for i, (qn, m) in enumerate(matches):
            end = matches[i + 1][1].start() if i + 1 < len(matches) else len(search_txt)
            body = re.sub(r"\s+", " ", search_txt[m.end() : end]).strip()
            body = re.sub(r"(?:JEE Main|AP EAMCET|TS EAMCET|NEET)\s+20\d{2}.*$", "", body).strip()
            if len(body) > 900:
                body = body[:900].rstrip() + "..."
            subject = classify_subject(exam, qn, total_q, body)
            topic = classify_topic(subject, body)
            pnum = page_for_offset(m.start())
            q_rows.append((paper_id, exam, year, shift, qn, subject, topic, pnum, body, ak_map.get(qn, "")))

        return {"ok": True, "paper_id": paper_id, "num_pages": num_pages, "ak_count": len(ak_map), "q_rows": q_rows}
    except Exception as ex:
        return {"ok": False, "paper_id": paper_id, "title": item.get("title", rel_path), "error": str(ex)}


def main() -> None:
    t0 = time.time()
    init_db()
    sync_papers_inventory(force=False)

    # Fix accuracy on the 1 sample generated question where low-reasoning rounded 62.4 -> 60
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    row = conn.execute("SELECT id, options_json FROM generated_questions WHERE correct_answer='(3) 60 μC'").fetchone()
    if row:
        opts = json.loads(row["options_json"])
        opts = [o.replace("60 μC", "62.4 μC") for o in opts]
        conn.execute(
            "UPDATE generated_questions SET options_json=?, correct_answer='(3) 62.4 μC' WHERE id=?",
            (json.dumps(opts, ensure_ascii=False), row["id"]),
        )
        conn.commit()
        print("Fixed generated Q#2 option text: 60 μC -> 62.4 μC", flush=True)

    # First re-classify any already-indexed questions using the upgraded TOPIC_RULES
    existing_qs = conn.execute("SELECT id, subject, text FROM questions").fetchall()
    if existing_qs:
        updates = [(classify_topic(r["subject"], r["text"]), r["id"]) for r in existing_qs]
        conn.executemany("UPDATE questions SET topic=? WHERE id=?", updates)
        conn.commit()
        print(f"Re-classified {len(updates)} existing questions with upgraded TOPIC_RULES.", flush=True)

    # Index ALL remaining unindexed unique papers (smallest first so progress streams fast!)
    todo = [
        dict(r)
        for r in conn.execute(
            "SELECT id, exam, year, shift, title, rel_path, is_portal_pdf, size_bytes FROM papers WHERE is_duplicate=0 AND indexed=0 ORDER BY is_portal_pdf ASC, size_bytes ASC"
        ).fetchall()
    ]
    print(f"Starting parallel local indexing of {len(todo)} remaining unique papers (workers={min(8, os.cpu_count() or 4)})...", flush=True)

    workers = min(8, os.cpu_count() or 4)
    done = 0
    total_new_q = 0
    errors = []

    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(_parse_pdf_worker, item): item for item in todo}
        for fut in as_completed(futs):
            item = futs[fut]
            done += 1
            res = fut.result()
            if not res["ok"]:
                errors.append((item["title"], res["error"]))
                print(f"  ERR [{done}/{len(todo)}] {item['title']}: {res['error']}", flush=True)
                continue
            q_rows = res["q_rows"]
            pid = res["paper_id"]
            if q_rows:
                conn.execute("DELETE FROM questions WHERE paper_id=?", (pid,))
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO questions (paper_id, exam, year, shift, q_num, subject, topic, page_num, text, answer_key)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    q_rows,
                )
            conn.execute(
                "UPDATE papers SET page_count=?, answer_key_count=?, question_count=?, indexed=1, indexed_at=? WHERE id=?",
                (res["num_pages"], res["ak_count"], len(q_rows), time.time(), pid),
            )
            conn.commit()
            total_new_q += len(q_rows)
            if done % 25 == 0 or done == len(todo):
                elapsed = time.time() - t0
                print(f"  Progress: {done}/{len(todo)} papers (+{total_new_q} Qs) in {elapsed:.1f}s", flush=True)

    total_p = conn.execute("SELECT COUNT(*) FROM papers WHERE is_duplicate=0 AND indexed=1").fetchone()[0]
    total_q = conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
    gen_cnt = conn.execute("SELECT COUNT(*) FROM questions WHERE topic LIKE 'General %'").fetchone()[0]
    conn.close()
    print(f"\nDONE in {time.time() - t0:.1f}s | Indexed papers: {total_p}/318 | Total PYQs: {total_q} | 'General' fallback: {gen_cnt} ({gen_cnt*100/max(1,total_q):.1f}%) | Errors: {len(errors)}", flush=True)


if __name__ == "__main__":
    main()
