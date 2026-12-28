"""Generate a 60-second concept-explainer video JSON and H.264 rendering code using GPT-6 Luna."""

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

SYSTEM_PROMPT = """You are an expert physics educator and motion-graphics developer.
Given an exam question image, produce a single valid JSON object for a neat, crystal-clear ~60-second concept-explainer video.

Return ONLY valid JSON with this exact top-level structure:
{
  "question_summary": {
    "question_text": "...",
    "options": ["(1) ...", "(2) ...", "(3) ...", "(4) ..."],
    "correct_option": "(3) ...",
    "final_answer": "...",
    "core_concept": "..."
  },
  "video_config": {
    "title": "...",
    "duration_seconds": 60,
    "fps": 30,
    "width": 1280,
    "height": 720
  },
  "scenes": [
    {
      "scene_id": 1,
      "title": "...",
      "start_sec": 0.0,
      "end_sec": 10.0,
      "narration": "...",
      "visual_type": "pendulum_intro | mean_bars | number_line_spread | deviation_bars | least_count_ruler | final_options",
      "key_lines": ["...", "..."],
      "highlight_formula": "..."
    }
  ],
  "generated_code": {
    "language": "python",
    "libraries": ["av", "numpy", "PIL"],
    "filename": "render_video.py",
    "code": "..."
  }
}

Strict requirements:
1. Solve the physics problem accurately and explain why every step happens. Keep total narration across 6 scenes to ~130-150 words so it fits naturally in ~55-62 seconds when spoken aloud.
2. `generated_code.code` must be complete, runnable Python 3 code (using only `json`, `math`, `pathlib`, `fractions`, `numpy`, `av`, `PIL`) that:
   - Reads `video_spec.json` in the same folder and checks if `audio/full_narration.wav` exists in the same folder.
   - Uses `video_spec["scenes"][-1]["end_sec"]` as total duration (`FPS = 30`).
   - Renders 1280x720 frames with smooth animations (`ease` progress within each scene) and STRICT non-overlapping layout boxes:
     * Header: y in [18, 108]
     * Left Worked-Example Card: x in [44, 740], y in [120, 540] (step boxes at y=165..385, key formula box at y=410..520)
     * Right Visual Diagram Panel: x in [764, 1236], y in [120, 540] — ALL drawings/bars/labels inside this panel MUST stay strictly within x in [784, 1216] and y in [140, 524] so nothing ever touches or overflows the bottom border!
     * Bottom Subtitle Bar: x in [44, 1236], y in [558, 676]
     * Progress Bar: y in [694, 706]
   - Draws a distinct, clean visual in the Right Panel depending on `scene["visual_type"]` (or `scene_id` 1..6):
     1) `pendulum_intro`: animated swinging pendulum + 4 reading badges (`90 s`, `91 s`, `95 s`, `92 s`) lighting up sequentially.
     2) `mean_bars`: 4 reading bars summing to 368 and dividing into 4 equal blocks of `92 s`.
     3) `number_line_spread`: horizontal number line centered at `92` with dots for `90, 91, 92, 95` and distance arrows showing `|-2|=2, |-1|=1, |+3|=3, |0|=0`.
     4) `deviation_bars`: 4 neat horizontal bars strictly within y=[290, 470] showing `90->2`, `91->1`, `95->3`, `92->0` plus a `Mean = 1.5 s` dashed line.
     5) `least_count_ruler`: magnified clock scale with `1 s` tick marks (`90, 91, 92, 93, 94`) illustrating `Least Count = 1 s` and `1.5 s -> 2 s` rounding.
     6) `final_options`: clean 4-option cards `(1)`..`(4)` with `(3) 92 ± 2 s` highlighted in emerald green + checkmark badge.
   - Encodes video directly to `explainer_final.mp4` using PyAV (`av.open(..., 'w')`, `libx264` with `pix_fmt='yuv420p'`). If `audio/full_narration.wav` exists, opens it with `av.open`, resamples/encodes as `aac` stream, and muxes audio+video cleanly into `explainer_final.mp4`!
   - Loads fonts safely from `C:/Windows/Fonts/segoeui.ttf`, `segoeuib.ttf`, `arial.ttf`, `arialbd.ttf` with `ImageFont.load_default()` fallback."""


def encode_image_b64(image_path: Path) -> str:
    return base64.b64encode(image_path.read_bytes()).decode("utf-8")


def generate_with_luna(image_path: Path, out_dir: Path) -> dict:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY environment variable is not set.")

    out_dir.mkdir(parents=True, exist_ok=True)
    ext = image_path.suffix.lower().lstrip(".") or "png"
    mime = "jpeg" if ext in {"jpg", "jpeg"} else ext
    b64 = encode_image_b64(image_path)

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
                        "text": "Create the ~60-second concept-explainer JSON and H.264 PyAV Python video rendering code for the question in this image.",
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/{mime};base64,{b64}", "detail": "high"},
                    },
                ],
            },
        ],
    )

    raw_json = resp.choices[0].message.content
    data = json.loads(raw_json)

    spec_path = out_dir / "video_spec.json"
    spec_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    code_info = data.get("generated_code", {})
    code_filename = code_info.get("filename", "render_video.py")
    code_text = code_info.get("code", "")
    if code_text:
        (out_dir / code_filename).write_text(code_text, encoding="utf-8")

    usage = resp.usage
    prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
    completion_tokens = getattr(usage, "completion_tokens", 0) or 0
    cached_tokens = 0
    details = getattr(usage, "prompt_tokens_details", None)
    if details is not None:
        cached_tokens = getattr(details, "cached_tokens", 0) or 0
    uncached_input = max(0, prompt_tokens - cached_tokens)

    input_cost = (uncached_input * INPUT_RATE_PER_1M + cached_tokens * CACHED_INPUT_RATE_PER_1M) / 1_000_000
    output_cost = (completion_tokens * OUTPUT_RATE_PER_1M) / 1_000_000
    total_cost = input_cost + output_cost

    stats = {
        "model": resp.model,
        "prompt_tokens": prompt_tokens,
        "cached_tokens": cached_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": getattr(usage, "total_tokens", prompt_tokens + completion_tokens),
        "input_cost_usd": input_cost,
        "output_cost_usd": output_cost,
        "total_cost_usd": total_cost,
        "spec_path": str(spec_path),
        "code_path": str(out_dir / code_filename) if code_text else None,
    }
    print(json.dumps({"luna_usage": stats}, indent=2))
    return data


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python generate_video_json.py <path-to-question-image> [output-dir]", file=sys.stderr)
        sys.exit(1)
    image_path = Path(sys.argv[1])
    out_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parent
    generate_with_luna(image_path, out_dir)


if __name__ == "__main__":
    main()
