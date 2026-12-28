"""Generate original exam-style PYQ questions grounded in real past papers via GPT-6 Luna."""

from __future__ import annotations

import json
import os
from typing import Any
from openai import OpenAI

from luna_engine import MODEL, compute_openai_cost
from pyq_bank import pick_reference_questions, save_generated_questions

QGEN_SYSTEM_PROMPT = """You are an expert Indian competitive exam paper setter (JEE Main, AP EAMCET, TS EAMCET, NEET).
Generate original, syllabus-accurate, completely self-contained MCQ practice questions in the exact style, phrasing, and difficulty of the target exam, inspired by the provided real previous-year question patterns.

Return ONLY valid JSON:
{
  "questions": [
    {
      "question_text": "Complete crisp MCQ question with all numbers and units (never omit math values!)",
      "options": ["(1) ...", "(2) ...", "(3) ...", "(4) ..."],
      "correct_option_number": 2,
      "correct_answer": "exact matching value from options",
      "explanation": "Clear concise 2-3 sentence step-by-step solution.",
      "golden_rule": "Short key concept rule (<=12 words)."
    }
  ]
}

Rules:
- Match the target exam's real pattern & difficulty (JEE Main: conceptual/multi-step; AP/TS EAMCET: crisp formula & speed-focused; NEET: direct NCERT/application focused).
- Every question MUST be original (different numbers/scenario from the reference PYQs, NOT copied verbatim).
- Double-check ALL arithmetic carefully so the marked option is 100% mathematically correct!
- Use clean Unicode math symbols (±, ×, ÷, −, ², ³, √, π, θ, Ω, °) — no raw LaTeX backslashes."""


def generate_exam_questions(
    *,
    exam: str,
    subject: str,
    topic: str,
    difficulty: str = "Exam Level",
    count: int = 3,
    api_key: str | None = None,
) -> dict[str, Any]:
    key = api_key or os.environ.get("OPENAI_API_KEY")
    if not key:
        raise ValueError("OpenAI API key is not set. Add it in API Keys & Settings.")

    count = max(1, min(5, int(count)))
    refs = pick_reference_questions(exam, subject, topic, count=3)

    ref_lines = []
    ref_sources = []
    for r in refs:
        snippet = r["text"][:280].replace("\n", " ")
        ref_lines.append(f"- [{r['exam']} {r['year']} ({r['shift']}) Q{r['q_num']}] {snippet}")
        ref_sources.append(
            {
                "exam": r["exam"],
                "year": r["year"],
                "shift": r["shift"],
                "q_num": r["q_num"],
                "rel_path": r["rel_path"],
                "page_num": r["page_num"],
            }
        )

    user_prompt = (
        f"Target Exam: {exam}\n"
        f"Subject: {subject}\n"
        f"Topic: {topic}\n"
        f"Difficulty: {difficulty}\n"
        f"Number of new MCQs to generate: {count}\n"
    )
    if ref_lines:
        user_prompt += "\nReal PYQ style references from our archive (do NOT copy verbatim; create fresh questions testing the same concepts):\n" + "\n".join(ref_lines)

    client = OpenAI(api_key=key)
    resp = client.chat.completions.create(
        model=MODEL,
        response_format={"type": "json_object"},
        reasoning_effort="low",
        max_completion_tokens=min(2500, 650 * count + 400),
        messages=[
            {"role": "system", "content": QGEN_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    )

    payload = json.loads(resp.choices[0].message.content or "{}")
    usage = compute_openai_cost(resp.usage)
    qs = payload.get("questions") or []
    per_q_cost = usage["total_cost_usd"] / max(1, len(qs))
    per_q_tok = usage["total_tokens"] // max(1, len(qs))

    to_save = []
    for item in qs:
        opts = item.get("options") or []
        ans = str(item.get("correct_answer") or "").strip().lower()
        cnum = int(item.get("correct_option_number") or 1)
        if ans and opts and (cnum < 1 or cnum > len(opts) or ans not in str(opts[cnum - 1]).lower()):
            for idx, opt in enumerate(opts):
                if ans in str(opt).lower():
                    cnum = idx + 1
                    break
        to_save.append(
            {
                "exam": exam,
                "subject": subject,
                "topic": topic,
                "difficulty": difficulty,
                "question_text": item.get("question_text", ""),
                "options": opts,
                "correct_option_number": cnum,
                "correct_answer": item.get("correct_answer", ""),
                "explanation": item.get("explanation", ""),
                "golden_rule": item.get("golden_rule", ""),
                "reference_sources": ref_sources,
                "openai_cost_usd": round(per_q_cost, 7),
                "total_tokens": per_q_tok,
            }
        )

    saved = save_generated_questions(to_save)
    return {"questions": saved, "references": ref_sources, "openai_usage": usage}
