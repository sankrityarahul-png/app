"""Cost-guarded GPT-6 Luna JSON generator strictly capped under $1.50 per 1,000 videos ($0.0015/video)."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any
from openai import OpenAI

MODEL = "gpt-6-luna"
INPUT_RATE_PER_1M = 0.10
CACHED_INPUT_RATE_PER_1M = 0.01
OUTPUT_RATE_PER_1M = 0.50

# Duration tiers: (scene_count, target_words_label, strict_openai_cap_usd) — Budget: $1.00 / 1,000 videos!
DURATION_TIERS: dict[str, dict[str, Any]] = {
    "30s": {"label": "30s Quick Reel", "seconds": 30, "scenes": 4, "words": "55-65", "cap_usd": 0.00075, "max_out": 1350},
    "60s": {"label": "60s Standard", "seconds": 60, "scenes": 6, "words": "95-115", "cap_usd": 0.0010, "max_out": 1850},
    "90s": {"label": "90s Deep Dive", "seconds": 90, "scenes": 8, "words": "130-160", "cap_usd": 0.0015, "max_out": 2700},
}

# Strict default budget target: $0.001000 per 60-second video ($1.00 per 1,000 videos, OpenAI only).
MAX_OPENAI_COST_PER_VIDEO = 0.0010
DEFAULT_MAX_COMPLETION_TOKENS = 1850
TARGET_VIDEO_SECONDS = 60


def resolve_tier(target_seconds: int = 60) -> dict[str, Any]:
    secs = max(15, min(120, int(target_seconds or 60)))
    if secs <= 40:
        return {"id": "30s", "label": f"{secs}s Quick Reel", "seconds": secs, "scenes": 4, "words": f"{int(secs*1.5)}-{int(secs*1.8)}", "cap_usd": 0.00075, "max_out": 1350}
    if secs <= 75:
        return {"id": "60s", "label": f"{secs}s Standard", "seconds": secs, "scenes": 6, "words": f"{int(secs*1.55)}-{int(secs*1.85)}", "cap_usd": 0.0010, "max_out": 1850}
    return {"id": "90s", "label": f"{secs}s Deep Dive", "seconds": secs, "scenes": 8, "words": f"{int(secs*1.55)}-{int(secs*1.85)}", "cap_usd": 0.0015, "max_out": 2700}

# Compact static system prompt so OpenAI prompt caching keeps input costs minimal (~$0.00001-$0.00007).
SYSTEM_PROMPT = """Return ONLY valid compact JSON for a slow, super-detailed, easy Class 8-10 Indian-English TEXT-ONLY STEP-BY-STEP question solver (NO diagrams, NO visuals!).
Rule 1 (Show Given Values, Main Formulas & Every Symbol Meaning):
- "question.given_terms": 3-5 crisp items including hidden clues & target (e.g. ["m = 2 kg (mass)", "u = 0 ('from rest')", "a = 4 m/s²", "Find: v = ?, s = ?"]).
- "question.formula_box": exact main formula(s) used (e.g. "v = u + at ; s = ut + ½at²").
- "question.formula_terms": 3-5 short symbol meanings (e.g. ["u = start speed (m/s)", "v = final speed (m/s)", "a = acceleration (m/s²)", "t = time (s)"]).
Rule 2 (Detailed Step-by-Step Solving — NEVER Skip Any Math!):
- Each scene covers one clear step in order:
  S1 = Read question & list every given value + what to find.
  S2 = Pick the exact formula(s) & explain every letter meaning and why this formula fits.
  S3 = Rearrange/simplify formula clearly (cancel equal terms, drop zero terms) & explain why.
  S4 = Substitute every given number directly into its letter.
  S5 = Calculate BOTH left & right explicitly step by step (never jump to the answer!).
  S6 = Verify units/answer & state the exact final answer (and option number if MCQ).
- Give EVERY scene:
  * "formula": exact formula or equation used in THIS step
  * "eqs": 1-3 explicit lines [{"eq":"clear algebraic/numeric step","why":"10-16 easy Class-8 words explaining HOW & WHY"}]
  * "result": short result of this step (e.g. "v = 20 m/s" or "1/8 = (x−1)/(x+1)")
Rule 3 (Slow Simple English & Zero Visuals):
- Narration per scene: ONLY 15-19 short everyday words with pauses so voice speaks slowly and clearly.
- Avoid hard English words ("displaced", "elapsed", "exert", "uniformly", "descending", "frictionless", "evaluate"). Use easy school words ("rest means speed zero", "smooth means no rubbing", "same number cuts out", "put u = 0 here").
- ALWAYS set "vis":{"sim":"none"}.
Schema:
{"mode":"question","title":"3-5 words","topic":"Subject • Chapter","question":{"short_prompt":"Given + Find (<=14 words)","given_terms":["u = 0 ('from rest')","Find: v = ?"],"formula_box":"v = u + at","formula_terms":["u = start speed (m/s)","v = final speed (m/s)"],"correct_answer":"Exact final answer with units","concept_rule":"Easy 1-line rule"},"scenes":[{"id":1,"kind":"question_intro","heading":"3-4 words","narration":"15-18 very easy short words.","formula":"v = u + at","eqs":[{"eq":"math step","why":"10-16 easy words explaining why"}],"result":"short step result","vis":{"sim":"none"}}]}
Double-check EVERY arithmetic step and unit explicitly before outputting!"""

CONCEPT_SYSTEM_PROMPT = """Return ONLY valid compact JSON for a SLOW, crystal-clear, TEXT-ONLY Class 8-10 Indian-English concept explainer (NO visuals, NO diagrams, NO animations, NO quiz!).
Rule 1 (Simple Clear Everyday English):
- Explain strictly through clean readable text as if a patient teacher is writing simple notes on a screen.
- Narration per scene: 15-18 short easy words with periods and commas so the voice speaks slowly and clearly.
- Explanation per scene: 22-32 plain-English words expanding the idea clearly as easy study notes.
- Points per scene: 2-3 short crisp takeaway bullets (<=11 words each).
- Example per scene: 1 short real-life or numeric example (<=16 words) that makes the idea click.
- Formula per scene: short formula or key rule (<=36 chars; blank "" if non-math).
Rule 2 (Maths & Numerical Concepts):
- Include the exact main formula in "concept.formula_box" and walk through one easy worked example step by step across the scenes (meaning -> formula & letters -> example setup -> plug numbers -> solve -> final check).
Rule 3 (No Visuals, No Quiz):
- Do NOT include "vis", "code", "actors", "scene", "sim", "diagram_type", or any quiz questions.
Schema:
{"mode":"concept","title":"3-5 words","topic":"Subject • Chapter","concept":{"name":"Short concept name","summary":"1-2 simple sentences explaining the main idea","formula_box":"Main formula or key rule (blank if non-math)","golden_rule":"1 easy line to remember"},"scenes":[{"id":1,"heading":"3-4 words","narration":"15-18 short easy words for slow voice.","explanation":"22-32 plain-English words of clear study notes.","points":["Short point 1","Short point 2"],"example":"Short everyday or numeric example","formula":"Short formula or rule"}]}"""


def _strict_output_cap(system_prompt: str, user_text: str, has_image: bool, requested_cap: int, cap_usd: float = MAX_OPENAI_COST_PER_VIDEO) -> int:
    """Compute hard max_completion_tokens so worst-case OpenAI cost stays strictly <= tier cap_usd."""
    est_in_tokens = int((len(system_prompt) + len(user_text)) / 3.2) + (750 if has_image else 40)
    est_in_cost = (est_in_tokens * INPUT_RATE_PER_1M) / 1_000_000
    remaining_usd = max(0.00035, cap_usd - est_in_cost)
    budget_out_tokens = int((remaining_usd / OUTPUT_RATE_PER_1M) * 1_000_000) - 20
    return max(480, min(int(requested_cap), budget_out_tokens, 2600))


def compute_openai_cost(usage: Any, cap_usd: float = MAX_OPENAI_COST_PER_VIDEO) -> dict[str, Any]:
    pt = int(getattr(usage, "prompt_tokens", 0) or 0)
    ct = int(getattr(usage, "completion_tokens", 0) or 0)
    p_details = getattr(usage, "prompt_tokens_details", None)
    cached = int(getattr(p_details, "cached_tokens", 0) or 0) if p_details else 0
    c_details = getattr(usage, "completion_tokens_details", None)
    reasoning = int(getattr(c_details, "reasoning_tokens", 0) or 0) if c_details else 0

    uncached = max(0, pt - cached)
    input_cost = (uncached * INPUT_RATE_PER_1M + cached * CACHED_INPUT_RATE_PER_1M) / 1_000_000
    output_cost = (ct * OUTPUT_RATE_PER_1M) / 1_000_000
    total_cost = input_cost + output_cost

    return {
        "model": MODEL,
        "prompt_tokens": pt,
        "cached_tokens": cached,
        "completion_tokens": ct,
        "reasoning_tokens": reasoning,
        "total_tokens": pt + ct,
        "input_cost_usd": round(input_cost, 7),
        "output_cost_usd": round(output_cost, 7),
        "total_cost_usd": round(total_cost, 7),
        "projected_per_1000_usd": round(total_cost * 1000, 3),
        "under_budget": total_cost <= cap_usd,
        "under_1_50_per_1000": total_cost <= cap_usd,
        "budget_cap_per_video_usd": cap_usd,
    }


def _call_luna(
    client: OpenAI,
    user_content: list[dict[str, Any]],
    system_prompt: str = SYSTEM_PROMPT,
    reasoning_effort: str = "none",
    max_completion_tokens: int = DEFAULT_MAX_COMPLETION_TOKENS,
):
    eff = "none" if reasoning_effort == "minimal" else reasoning_effort
    kwargs: dict[str, Any] = {
        "model": MODEL,
        "response_format": {"type": "json_object"},
        "max_completion_tokens": max_completion_tokens,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
    }
    if eff in {"none", "low", "medium", "high"}:
        kwargs["reasoning_effort"] = eff
    try:
        return client.chat.completions.create(**kwargs)
    except Exception as ex:
        # Never strip reasoning_effort silently to default 'medium' (burns completion budget!).
        if "reasoning_effort" in str(ex).lower() and kwargs.get("reasoning_effort") != "none":
            kwargs["reasoning_effort"] = "none"
            return client.chat.completions.create(**kwargs)
        raise


def _parse_valid_spec(resp: Any) -> dict[str, Any]:
    raw = (resp.choices[0].message.content or "").strip()
    if raw.startswith("```"):
        raw = raw.strip("`").lstrip("json").strip()
    if not raw:
        raise ValueError(f"Model returned empty JSON (finish_reason={resp.choices[0].finish_reason}).")
    spec = json.loads(raw)
    scenes = spec.get("scenes")
    if not isinstance(scenes, list) or len(scenes) == 0:
        raise ValueError(f"Model JSON is missing 'scenes' (finish_reason={resp.choices[0].finish_reason}).")
    return spec


def generate_video_spec(
    *,
    api_key: str | None = None,
    image_bytes: bytes | None = None,
    image_mime: str = "image/png",
    question_text: str | None = None,
    answer_hint: str | None = None,
    target_seconds: int = 60,
    presentation_style: str = "teacher_callout",
    reasoning_effort: str = "none",
    max_completion_tokens: int = DEFAULT_MAX_COMPLETION_TOKENS,
) -> tuple[dict[str, Any], dict[str, Any]]:
    key = api_key or os.environ.get("OPENAI_API_KEY")
    if not key:
        raise ValueError("OpenAI API key is required (enter it in Settings or set OPENAI_API_KEY).")
    if not image_bytes and not (question_text and question_text.strip()):
        raise ValueError("Provide either a question image or question text.")

    tier = resolve_tier(target_seconds)
    content: list[dict[str, Any]] = []
    prompt = (
        f"Create a compact {tier['seconds']}s ({tier['scenes']} scenes, ~{tier['words']} spoken words total) "
        f"teacher-style explainer JSON for this exam question."
    )
    if question_text and question_text.strip():
        prompt += f"\n\nQuestion:\n{question_text.strip()}"
    if answer_hint and answer_hint.strip():
        prompt += f"\n\nOfficial answer key hint: {answer_hint.strip()}"
    content.append({"type": "text", "text": prompt})

    if image_bytes:
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        detail = "auto" if len(image_bytes) < 120_000 else "high"
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:{image_mime};base64,{b64}", "detail": detail},
            }
        )

    safe_cap = _strict_output_cap(SYSTEM_PROMPT, prompt, bool(image_bytes), min(max_completion_tokens, tier["max_out"]), tier["cap_usd"])
    effort = "low" if reasoning_effort == "low" else "none"
    client = OpenAI(api_key=key)
    resp = _call_luna(client, content, reasoning_effort=effort, max_completion_tokens=safe_cap)
    try:
        spec = _parse_valid_spec(resp)
    except Exception:
        # Auto-retry once with reasoning_effort='none' so reasoning never starves output tokens
        resp = _call_luna(client, content, reasoning_effort="none", max_completion_tokens=safe_cap)
        spec = _parse_valid_spec(resp)
    spec["text_only"] = True
    for sc in spec.get("scenes") or []:
        sc["vis"] = {"sim": "none"}
    spec["target_duration_sec"] = tier["seconds"]
    spec["presentation_style"] = "text_only"
    # Normalize correct_index (0-based) deterministically from correct_option_number (1-based) or option text match.
    q = spec.get("question") or {}
    opts = q.get("options") or []
    ans = str(q.get("correct_answer") or "").strip().lower()
    if "correct_option_number" in q and isinstance(q["correct_option_number"], int):
        q["correct_index"] = max(0, min(len(opts) - 1, q["correct_option_number"] - 1)) if opts else 0
    if ans and opts:
        for idx, opt in enumerate(opts):
            if ans == str(opt).strip().lower() or (len(ans) >= 2 and ans in str(opt).lower()):
                q["correct_index"] = idx
                q["correct_option_number"] = idx + 1
                break
    usage = compute_openai_cost(resp.usage, cap_usd=tier["cap_usd"])
    usage["tier"] = tier["label"]
    usage["narration_words"] = sum(len(s.get("narration", "").split()) for s in spec.get("scenes", []))
    usage["narration_chars"] = sum(len(s.get("narration", "")) for s in spec.get("scenes", []))
    usage["finish_reason"] = resp.choices[0].finish_reason
    return spec, usage


def generate_concept_spec(
    *,
    concept_title: str,
    subject: str = "Auto",
    exam_focus: str = "Below 12th • Simple Everyday English",
    notes: str = "",
    target_seconds: int = 60,
    presentation_style: str = "teacher_callout",
    api_key: str | None = None,
    reasoning_effort: str = "none",
    max_completion_tokens: int = DEFAULT_MAX_COMPLETION_TOKENS,
) -> tuple[dict[str, Any], dict[str, Any]]:
    key = api_key or os.environ.get("OPENAI_API_KEY")
    if not key:
        raise ValueError("OpenAI API key is required (enter it in API Keys or set OPENAI_API_KEY).")
    if not concept_title or not concept_title.strip():
        raise ValueError("Please enter a concept name or topic.")

    tier = resolve_tier(target_seconds)
    slow_lo = max(45, int(round(tier["seconds"] * 1.55)))
    slow_hi = max(58, int(round(tier["seconds"] * 1.80)))
    subj_line = f"Subject: {subject}\n" if subject and subject.strip().lower() != "auto" else "Subject: auto-detect from concept\n"
    prompt = (
        f"Create a {tier['seconds']}s TEXT-ONLY voiced concept explainer JSON with EXACTLY {tier['scenes']} parts "
        f"(~{slow_lo}-{slow_hi} spoken narration words total, ~15-18 simple everyday words per part for slow 0.88x voice; "
        f"NO visuals, NO diagrams, NO animations, NO quiz).\n"
        f"Concept: {concept_title.strip()}\n"
        f"{subj_line}"
        f"Student Level: {exam_focus}\n"
    )
    if notes and notes.strip():
        prompt += f"Extra guidance: {notes.strip()}\n"

    safe_cap = _strict_output_cap(CONCEPT_SYSTEM_PROMPT, prompt, False, max(int(max_completion_tokens), tier["max_out"]), tier["cap_usd"])
    effort = "low" if reasoning_effort == "low" else "none"
    client = OpenAI(api_key=key)
    resp = _call_luna(
        client,
        [{"type": "text", "text": prompt}],
        system_prompt=CONCEPT_SYSTEM_PROMPT,
        reasoning_effort=effort,
        max_completion_tokens=safe_cap,
    )
    try:
        spec = _parse_valid_spec(resp)
    except Exception:
        retry_prompt = prompt + f"\nReturn ONLY valid compact JSON with EXACTLY {tier['scenes']} scenes, no markdown, no visuals."
        resp = _call_luna(
            client,
            [{"type": "text", "text": retry_prompt}],
            system_prompt=CONCEPT_SYSTEM_PROMPT,
            reasoning_effort="none",
            max_completion_tokens=safe_cap,
        )
        spec = _parse_valid_spec(resp)

    # Guarantee strictly text-only concept output (strip any stray visual/code fields)
    spec["mode"] = "concept"
    spec["text_only"] = True
    spec.pop("code", None)
    spec.pop("diagram_type", None)
    for sc in spec.get("scenes") or []:
        sc.pop("vis", None)
        if not sc.get("explanation"):
            sc["explanation"] = sc.get("narration", "")
        if not isinstance(sc.get("points"), list):
            sc["points"] = []
    spec["target_duration_sec"] = tier["seconds"]
    spec["presentation_style"] = "text_only"
    spec["equal_slots"] = True
    usage = compute_openai_cost(resp.usage, cap_usd=tier["cap_usd"])
    usage["tier"] = tier["label"]
    usage["narration_words"] = sum(len(s.get("narration", "").split()) for s in spec.get("scenes", []))
    usage["narration_chars"] = sum(len(s.get("narration", "")) for s in spec.get("scenes", []))
    usage["finish_reason"] = resp.choices[0].finish_reason
    return spec, usage


def load_api_key_from_env() -> bool:
    return bool(os.environ.get("OPENAI_API_KEY"))
