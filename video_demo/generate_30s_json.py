"""Generate a crisp, student-friendly <=30s concept+question explainer JSON via GPT-6 Luna."""

import base64
import json
import os
import sys
from pathlib import Path
from openai import OpenAI

MODEL = "gpt-6-luna"
INPUT_RATE_PER_1M = 0.10
CACHED_INPUT_RATE_PER_1M = 0.01
OUTPUT_RATE_PER_1M = 0.50

SYSTEM_PROMPT = """You are an elite JEE/NEET physics teacher creating a 30-second short-form explainer video for students.
Your job is to explain BOTH the question AND the core concept so a student understands it immediately.

Given the question image, return ONLY valid JSON with this exact schema:
{
  "title": "Short catchy title (3-6 words)",
  "topic": "Subject • Chapter",
  "question": {
    "short_prompt": "Concise 1-sentence question text for students",
    "readings": [90, 91, 95, 92],
    "unit": "s",
    "least_count": 1,
    "mean": 92,
    "deviations_signed": [-2, -1, 3, 0],
    "deviations_abs": [2, 1, 3, 0],
    "mae": 1.5,
    "rounded_error": 2,
    "options": ["(1) 92 ± 1.8 s", "(2) 92 ± 3 s", "(3) 92 ± 2 s", "(4) 92 ± 5.0 s"],
    "correct_index": 2,
    "correct_answer": "92 ± 2 s",
    "concept_rule": "Short golden rule (max 10 words)"
  },
  "scenes": [
    {
      "id": 1,
      "kind": "question_intro",
      "badge": "QUESTION",
      "heading": "3-5 words",
      "narration": "Clear natural spoken sentence(s)..."
    },
    {
      "id": 2,
      "kind": "mean_step",
      "badge": "STEP 1 • MEAN",
      "heading": "3-5 words",
      "narration": "..."
    },
    {
      "id": 3,
      "kind": "error_step",
      "badge": "STEP 2 • ERROR",
      "heading": "3-5 words",
      "narration": "..."
    },
    {
      "id": 4,
      "kind": "concept_answer",
      "badge": "RULE & ANSWER",
      "heading": "3-5 words",
      "narration": "..."
    }
  ]
}

CRITICAL LENGTH LIMIT:
- When spoken aloud by TTS, total video must be STRICTLY under 30 seconds!
- Therefore, write natural spoken English (say "seconds", "divided by", "plus or minus" — never bare symbols like ÷, ±, +, = in narration) and keep total narration across ALL 4 scenes combined to ~58-66 spoken words (counting numbers as spoken words).
- Keep sentences super clear, punchy, warm, and student-friendly:
  * Scene 1 (~16-18 words): state the question simply (pendulum timed 4 times, clock least count 1 second).
  * Scene 2 (~11-14 words): Step 1 — find the mean (368 divided by 4 equals 92 seconds).
  * Scene 3 (~15-18 words): Step 2 — concept of mean absolute error (distances from 92 are 2, 1, 3, 0; average error 1.5 seconds).
  * Scene 4 (~16-18 words): Golden rule — clock reads whole seconds, so round 1.5 to 2; option 3, 92 plus or minus 2 seconds!
- Verify every arithmetic calculation is 100% correct.
- Use plain ASCII/standard symbols only (±, ÷, −, →, ×) in display fields."""


def generate_30s_spec(image_path: Path, out_dir: Path) -> Path:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY environment variable is not set.")

    out_dir.mkdir(parents=True, exist_ok=True)
    ext = image_path.suffix.lower().lstrip(".") or "png"
    mime = "jpeg" if ext in {"jpg", "jpeg"} else ext
    b64 = base64.b64encode(image_path.read_bytes()).decode("utf-8")

    client = OpenAI(api_key=api_key)
    resp = client.chat.completions.create(
        model=MODEL,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "Create the ultra-clear <=30-second student explainer JSON for this question image. Keep total narration strictly between 340 and 385 characters!",
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/{mime};base64,{b64}", "detail": "high"},
                    },
                ],
            },
        ],
    )

    data = json.loads(resp.choices[0].message.content)
    spec_path = out_dir / "video_spec_30s.json"
    spec_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    usage = resp.usage
    pt = getattr(usage, "prompt_tokens", 0) or 0
    ct = getattr(usage, "completion_tokens", 0) or 0
    cached = getattr(getattr(usage, "prompt_tokens_details", None), "cached_tokens", 0) or 0
    in_cost = ((pt - cached) * INPUT_RATE_PER_1M + cached * CACHED_INPUT_RATE_PER_1M) / 1_000_000
    out_cost = (ct * OUTPUT_RATE_PER_1M) / 1_000_000
    nar_chars = sum(len(s["narration"]) for s in data.get("scenes", []))
    nar_words = sum(len(s["narration"].split()) for s in data.get("scenes", []))

    print(
        json.dumps(
            {
                "luna_30s_usage": {
                    "model": resp.model,
                    "prompt_tokens": pt,
                    "cached_tokens": cached,
                    "completion_tokens": ct,
                    "total_tokens": pt + ct,
                    "total_cost_usd": round(in_cost + out_cost, 6),
                    "narration_chars": nar_chars,
                    "narration_words": nar_words,
                    "spec_path": str(spec_path),
                }
            },
            indent=2,
        )
    )
    return spec_path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python generate_30s_json.py <image-path> [out-dir]", file=sys.stderr)
        sys.exit(1)
    img = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parent
    generate_30s_spec(img, out)
