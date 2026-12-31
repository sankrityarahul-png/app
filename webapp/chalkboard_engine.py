"""Chalkboard Three.js/Canvas + KaTeX explainer engine for StudyVideo Studio (webapp).

Replaces the old text-only Class 8-10 explainer with the single-call gpt-6-luna
router + 6 reusable interactive Chalkboard templates:
  - generic                  (2D plots, 3D vectors/planes, derivations, MCQ highlight)
  - dc_motor_3d              (3D DC electric motor + commutator + Lorentz forces)
  - ac_generator_3d          (3D AC generator + live sine-wave oscilloscope)
  - ac_home_split_3d         (3D home split air conditioner refrigeration cycle)
  - darwin_natural_selection (Galapagos finch evolution simulation + live histogram)
  - bike_4stroke_engine_3d   (3D cutaway 4-stroke motorcycle engine + chain drive)

Works identically on Vercel serverless (interactive HTML iframe via /static/chalkboard/vendor/)
and locally (plus optional 4-worker GPU MP4 rendering via chalkboard-threejs/make_video.py).
"""

from __future__ import annotations

import base64
import json
import os
import re
import sys
import threading
from pathlib import Path
from typing import Any

try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

from openai import OpenAI

WEBAPP_DIR = Path(__file__).resolve().parent
ROOT_DIR = WEBAPP_DIR.parent
CHALKBOARD_DIR = WEBAPP_DIR / "static" / "chalkboard"
CLI_MAKER_DIR = ROOT_DIR / "chalkboard-threejs"

MODEL = "gpt-6-luna"
PRICES: dict[str, tuple[float, float, float]] = {
    "gpt-6-luna":   (0.10, 0.01,  0.50),
    "gpt-4o-mini":  (0.15, 0.075, 0.60),
    "gpt-5.4-nano": (0.20, 0.02,  1.25),
    "gpt-5.6-luna": (0.20, 0.02,  1.20),
}

# engine id -> (template filename inside static/chalkboard, is_continuously_animated)
TEMPLATES: dict[str, tuple[str, bool]] = {
    "generic": ("player.html", False),
    "dc_motor_3d": ("motor.html", True),
    "ac_generator_3d": ("ac_template.html", True),
    "ac_home_split_3d": ("ac_home_template.html", True),
    "darwin_natural_selection": ("evolution_template.html", True),
    "bike_4stroke_engine_3d": ("bike_engine_template.html", True),
}

ENGINE_LABELS: dict[str, str] = {
    "generic": "Math / 2D / 3D",
    "dc_motor_3d": "3D DC Motor",
    "ac_generator_3d": "3D AC Generator",
    "ac_home_split_3d": "3D Home Split AC",
    "darwin_natural_selection": "Evolution Sim",
    "bike_4stroke_engine_3d": "3D 4-Stroke Engine",
}

ALLOWED_EFFORTS = {"none", "low", "medium"}
_RENDER_SEM = threading.Semaphore(1)

ROUTER_SYSTEM_PROMPT = """You are the director and solver for StudyVideo Chalkboard Studio.
Given a user's question (text and/or image) or concept/topic, pick the SINGLE best engine AND output ONLY valid JSON (no markdown, no commentary).

Available engines:
1. "dc_motor_3d" — How a DC electric motor works (magnets, Lorentz force, split-ring commutator, torque).
2. "ac_generator_3d" — How an AC generator / alternating current / Faraday induction / sine-wave EMF works.
3. "ac_home_split_3d" — How a home split air conditioner / refrigeration cycle / evaporator-compressor-condenser-valve works.
4. "darwin_natural_selection" — Darwin's theory of evolution, natural selection, adaptation, finch beaks, trait shift.
5. "bike_4stroke_engine_3d" — How a 4-stroke motorcycle/petrol/internal-combustion engine works (intake, compression, power, exhaust, chain drive).
6. "generic" — Everything else: JEE/NEET/EAMCET math, physics, chemistry, biology, MCQ photos, 2D graphs/conics/calculus, 3D vectors/planes, derivations, or general concepts.

Pick one of the 5 specialized engines automatically whenever the user's question/photo/topic clearly matches it; otherwise ALWAYS choose "generic" and pick the best "mode" ("2d", "3d", or "none") for what the user asked.

--- SCHEMA FOR SPECIALIZED ENGINES (all 5 non-generic engines) ---
{
  "engine": "dc_motor_3d" | "ac_generator_3d" | "ac_home_split_3d" | "darwin_natural_selection" | "bike_4stroke_engine_3d",
  "title": "Short title (max 38 chars)",
  "subtitle": "Short subtitle (max 28 chars)",
  "params": {
    // ac_generator_3d: {"emf_peak_v": 12, "frequency_hz": 50}
    // ac_home_split_3d: {"room_start_c": 34, "room_end_c": 22, "outdoor_c": 38, "evap_c": 4, "comp_c": 75, "cond_c": 48, "valve_c": -2}
    // darwin_natural_selection: {"trait_label": "Beak Size", "env_shift_label": "Drought: Hard Seeds Only"}
    // bike_4stroke_engine_3d: {"compression_ratio": 10}
    // dc_motor_3d: {}
  },
  "steps": [
    {
      "badge": "Step 1 of 5",
      "heading": "Short step heading",
      "duration": 7.0,
      "items": [
        {"kind": "text", "tex": "Concise prose with **bold** terms and $inline math$."},
        {"kind": "eq", "tex": "E = NBA\\\\omega\\\\sin(\\\\theta)", "accent": true},
        {"kind": "note", "tex": "Short takeaway with $math$ in dollar signs."}
      ]
    }
  ]
}
Keep exactly 5 steps aligned with each template's stages:
- dc_motor_3d: (1) magnets + current loop, (2) opposite Lorentz forces/torque, (3) 90° vertical dead spot & inertia, (4) split-ring commutator flips current in orange & purple arms, (5) continuous rotation.
- ac_generator_3d: (1) coil spins in B-field, (2) Faraday's law & continuous slip rings, (3) zero crossings & reversing current, (4) oscilloscope sine wave & power, (5) grid transmission / transformers / 2 cycles.
- ac_home_split_3d: (1) evaporator absorbs room heat Q_C, (2) compressor squeezes vapor (+work W), (3) condenser dumps Q_H outside, (4) expansion valve drops pressure/temp, (5) repeating loop & COP.
- darwin_natural_selection: (1) variation in flock, (2) drought/environment shift, (3) differential survival, (4) inheritance to offspring, (5) population distribution shifts.
- bike_4stroke_engine_3d: (1) Intake 0°-180°, (2) Compression 180°-360°, (3) Power 360°-540°, (4) Exhaust 540°-720°, (5) Flywheel inertia + chain driving rear wheel.

--- SCHEMA FOR "generic" ENGINE ---
{
  "engine": "generic",
  "title": "Short title (max 38 chars)",
  "subtitle": "Subject | Topic (max 28 chars)",
  "mode": "2d" | "3d" | "none",
  "plot": {
    "x_range": [min, max],
    "y_range": [min, max],
    "x_label": "x",
    "y_label": "y",
    "curves": [
      {"type": "explicit", "expr_y": "x*x/3", "x_range": [-3,3.4], "role": "accent_meta", "label": "x^2=3y", "label_pos": [-1.8,2.6], "step": 0},
      {"type": "parametric", "expr_x": "t*t/3", "expr_y": "t", "t_range": [-3,3.4], "role": "focus_secondary", "label": "y^2=3x", "label_pos": [2.6,-1.6], "step": 0},
      {"type": "line", "p1": [-3,-3], "p2": [3,3], "role": "stroke_muted", "dashed": true, "step": 2}
    ],
    "points": [
      {"x": 0, "y": 0, "role": "focus_primary", "label": "(0,0)", "label_offset": [0.5,-0.5], "step": 0}
    ],
    "vectors": [{"from": [0,0,0], "to": [1,2,1], "role": "focus_primary", "label": "\\\\vec{a}", "step": 0}],
    "planes": [{"normal": [0,1,0], "offset": 0, "size": 5, "role": "focus_secondary", "step": 1}]
  },
  "steps": [
    {
      "heading": "Step 1: Short heading",
      "duration": 5.0,
      "items": [
        {"kind": "text", "tex": "Short prose with $inline math$", "role": "body"},
        {"kind": "eq", "tex": "4a = 3 \\\\implies a = \\\\frac{3}{4}", "role": "focus_primary"},
        {"kind": "box", "tex": "m = -1", "role": "focus_primary"},
        {"kind": "note", "tex": "Brief hint with $math$ inside dollar signs", "role": "context_muted"}
      ]
    }
  ],
  "options": ["opt1", "opt2", "opt3", "opt4"],
  "answer_index": 2,
  "answer_step": 4
}

Strict rules for ALL engines:
- ALWAYS wrap inline math inside "text" and "note" items in single dollar signs like $Q_C$ or $y^2 = 3x$. Never put bare LaTeX commands outside $...$ in text/note.
- Inside "eq" and "box" items, write pure LaTeX (NO surrounding $ signs).
- For generic "2d" plots: in expr_x / expr_y use explicit * and safe JS math (sin,cos,tan,sqrt,abs,exp,log,pow,pi,e). NO implicit multiplication like 2x.
- Put curve/point labels at clear coordinates off the curves (match label_pos to the actual curve!).
- Allowed roles: focus_primary, focus_secondary, accent_cool, accent_warm, accent_meta, body, context_muted, stroke_muted.
- For "generic" mode: use "2d" for functions/conics/calculus/waves/kinematics, "3d" for vectors/planes/3D geometry, "none" if pure conceptual/algebra derivation is clearer. Omit "plot" when mode is "none".
- If there are no MCQ options, omit "options", "answer_index", "answer_step".
- Verify every algebraic step and double-check that answer_index (0-based) matches the mathematically exact answer. Keep title <= 38 chars and subtitle <= 28 chars."""


def _calc_cost(model: str, inp: int, cached: int, out: int) -> dict[str, Any]:
    key = next((k for k in PRICES if model.startswith(k)), "gpt-6-luna")
    p_in, p_cache, p_out = PRICES[key]
    uncached = max(0, inp - cached)
    std = (uncached * p_in + cached * p_cache + out * p_out) / 1e6
    return {
        "model": model,
        "rates_per_1m": {"input": p_in, "cached_input": p_cache, "output": p_out},
        "input_cost_usd": round((uncached * p_in + cached * p_cache) / 1e6, 7),
        "output_cost_usd": round((out * p_out) / 1e6, 7),
        "total_cost_usd": round(std, 7),
        "this_video_usd": round(std, 7),
        "projected_per_1000_usd": round(std * 1000, 3),
        "per_1000_std_usd": round(std * 1000, 4),
        "per_1000_batch_usd": round(std * 500, 4),
        "under_budget": std <= 0.0020,
        "under_1_50_per_1000": std <= 0.0015,
        "budget_cap_per_video_usd": 0.0010,
    }


def is_chalkboard_spec(spec: dict[str, Any] | None) -> bool:
    return isinstance(spec, dict) and isinstance(spec.get("steps"), list) and len(spec["steps"]) > 0


def normalize_spec(spec: dict[str, Any], requested_engine: str = "auto") -> dict[str, Any]:
    chosen = str(spec.get("engine") or "").strip()
    if requested_engine != "auto" and requested_engine in TEMPLATES:
        chosen = requested_engine
    elif chosen not in TEMPLATES:
        chosen = "generic"
    spec["engine"] = chosen
    spec["engine_label"] = ENGINE_LABELS.get(chosen, chosen)
    spec["renderer"] = "chalkboard"

    steps = spec.get("steps") or []
    if chosen == "generic":
        if not spec.get("mode"):
            spec["mode"] = "2d" if spec.get("plot") else "none"
        opts = spec.get("options") or []
        if opts and steps:
            ans_step = spec.get("answer_step")
            if not isinstance(ans_step, int) or ans_step < 0 or ans_step >= len(steps):
                steps.append({"heading": "Final Answer", "duration": 4.5, "items": []})
                spec["answer_step"] = len(steps) - 1
    else:
        spec["mode"] = "template"
        spec.pop("options", None)
        spec.pop("answer_index", None)
        spec.pop("answer_step", None)
    return spec


def spec_duration_seconds(spec: dict[str, Any]) -> float:
    steps = spec.get("steps") or []
    default_d = 7.0 if spec.get("engine", "generic") != "generic" else 5.0
    return round(sum(max(1.5, float(s.get("duration", default_d))) for s in steps), 1)


def generate_chalkboard_spec(
    *,
    api_key: str | None = None,
    prompt_text: str = "",
    answer_hint: str = "",
    image_bytes: bytes | None = None,
    image_mime: str = "image/png",
    requested_engine: str = "auto",
    reasoning_effort: str = "medium",
    target_seconds: int = 35,
    model: str = MODEL,
) -> tuple[dict[str, Any], dict[str, Any]]:
    key = api_key or os.environ.get("OPENAI_API_KEY")
    if not key:
        raise ValueError("OpenAI API key is required.")
    if not image_bytes and not (prompt_text and prompt_text.strip()):
        raise ValueError("Provide a question photo, question text, or topic.")

    parts: list[str] = []
    if requested_engine != "auto" and requested_engine in TEMPLATES:
        parts.append(f'IMPORTANT: You MUST set "engine": "{requested_engine}" and follow that engine\'s exact schema.')
    if target_seconds and target_seconds > 0:
        per_step = round(max(4.5, min(12.0, float(target_seconds) / 5.0)), 1)
        parts.append(f"Aim for roughly {target_seconds}s total (~{per_step}s per step across 5 steps).")
    if prompt_text and prompt_text.strip():
        parts.append(prompt_text.strip())
    elif image_bytes is not None:
        parts.append("Solve the problem in this image accurately and create the JSON video spec.")
    if answer_hint and answer_hint.strip():
        parts.append(f"Official answer key hint: {answer_hint.strip()}")

    user_content: str | list[dict[str, Any]]
    if image_bytes is not None:
        b64 = base64.b64encode(image_bytes).decode("ascii")
        mime = image_mime or "image/png"
        user_content = [
            {"type": "text", "text": "\n\n".join(parts)},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}", "detail": "high"}},
        ]
    else:
        user_content = "\n\n".join(parts)

    eff = reasoning_effort if reasoning_effort in ALLOWED_EFFORTS else "medium"
    kwargs: dict[str, Any] = {
        "model": model,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": ROUTER_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
    }
    if model.startswith(("gpt-5", "gpt-6")):
        kwargs["reasoning_effort"] = eff
    else:
        kwargs["temperature"] = 0.1
        kwargs["max_tokens"] = 2200

    client = OpenAI(api_key=key)
    resp = client.chat.completions.create(**kwargs)
    raw = (resp.choices[0].message.content or "{}").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE).strip()
    spec = json.loads(raw)
    if not isinstance(spec.get("steps"), list) or not spec["steps"]:
        raise ValueError("Model returned an invalid spec (missing 'steps').")

    spec = normalize_spec(spec, requested_engine=requested_engine)
    spec["target_duration_sec"] = spec_duration_seconds(spec)

    u = resp.usage
    inp = int(getattr(u, "prompt_tokens", 0) or 0)
    out = int(getattr(u, "completion_tokens", 0) or 0)
    cached = int(getattr(getattr(u, "prompt_tokens_details", None), "cached_tokens", 0) or 0)
    reasoning = int(getattr(getattr(u, "completion_tokens_details", None), "reasoning_tokens", 0) or 0)

    usage = {
        "prompt_tokens": inp,
        "cached_tokens": cached,
        "completion_tokens": out,
        "reasoning_tokens": reasoning,
        "total_tokens": inp + out,
        "reasoning_effort": eff if model.startswith(("gpt-5", "gpt-6")) else None,
        "finish_reason": resp.choices[0].finish_reason,
        **_calc_cost(model, inp, cached, out),
    }
    return spec, usage


def _resolve_chalkboard_dir() -> Path:
    candidates = [
        CHALKBOARD_DIR,
        Path.cwd() / "webapp" / "static" / "chalkboard",
        Path("/var/task/webapp/static/chalkboard"),
    ]
    for p in candidates:
        if p.is_dir() and (p / "motor.html").is_file():
            return p
    return CHALKBOARD_DIR


def get_chalkboard_status() -> dict[str, Any]:
    cb_dir = _resolve_chalkboard_dir()
    tmpl_files = sorted(p.name for p in cb_dir.glob("*.html")) if cb_dir.is_dir() else []
    return {
        "dir_exists": cb_dir.is_dir(),
        "templates_count": len(tmpl_files),
        "templates": tmpl_files,
        "vendor_three_exists": (cb_dir / "vendor" / "three.min.js").is_file(),
        "vendor_katex_exists": (cb_dir / "vendor" / "katex" / "katex.min.js").is_file(),
    }


def build_chalkboard_html(spec: dict[str, Any], vendor_url: str = "/static/chalkboard/vendor") -> str:
    """Build self-contained interactive Chalkboard HTML from a spec."""
    engine = str(spec.get("engine") or "generic")
    tmpl_name, _ = TEMPLATES.get(engine, TEMPLATES["generic"])
    cb_dir = _resolve_chalkboard_dir()
    tmpl_path = cb_dir / tmpl_name
    if not tmpl_path.is_file():
        raise FileNotFoundError(f"Chalkboard template not found: {tmpl_name} (checked {cb_dir})")
    html = tmpl_path.read_text(encoding="utf-8")
    vurl = vendor_url.rstrip("/")
    html = html.replace('href="vendor/', f'href="{vurl}/')
    html = html.replace('src="vendor/', f'src="{vurl}/')
    safe_json = json.dumps(spec, ensure_ascii=False).replace("</", "<\\/")
    inject = f"<script>window.__SPEC = {safe_json};</script>\n"
    m_three = f'<script src="{vurl}/three.min.js">'
    m_katex = f'<script src="{vurl}/katex/katex.min.js">'
    if m_three in html:
        html = html.replace(m_three, inject + m_three, 1)
    elif m_katex in html:
        html = html.replace(m_katex, inject + m_katex, 1)
    else:
        html = html.replace("</head>", inject + "</head>", 1)
    return html


def render_chalkboard_mp4(job_dir: Path, spec: dict[str, Any], fps: int = 24) -> dict[str, Any]:
    """Render local 1280x720 H.264 MP4 via spawn-safe subprocess (safe from FastAPI/uvicorn on Windows)."""
    import importlib.util
    import subprocess
    import time as _time

    cli_script = CLI_MAKER_DIR / "render_spec_cli.py"
    if not cli_script.is_file():
        raise RuntimeError(f"Local MP4 renderer helper not found: {cli_script}")

    job_dir.mkdir(parents=True, exist_ok=True)
    fps_clean = max(20, min(30, int(fps)))
    engine = str(spec.get("engine") or "generic")
    _, is_anim = TEMPLATES.get(engine, TEMPLATES["generic"])
    mode_override = "3d" if is_anim else ""

    rel_vendor = os.path.relpath(CHALKBOARD_DIR / "vendor", job_dir).replace("\\", "/")
    render_html = job_dir / "_render_player.html"
    render_html.write_text(build_chalkboard_html(spec, vendor_url=rel_vendor), encoding="utf-8")
    (job_dir / "spec.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
    target_mp4 = job_dir / "video.mp4"

    venv_py = ROOT_DIR / "Chalkboard" / ".venv" / "Scripts" / "python.exe"
    py_exe = sys.executable if importlib.util.find_spec("playwright") is not None else (str(venv_py) if venv_py.is_file() else "")
    if not py_exe:
        raise RuntimeError("Playwright is not installed in Python or Chalkboard/.venv.")

    with _RENDER_SEM:
        t0 = _time.perf_counter()
        proc = subprocess.run(
            [py_exe, str(cli_script), str(render_html), str(job_dir), str(fps_clean), mode_override],
            capture_output=True, text=True, check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"MP4 render subprocess failed: {(proc.stderr or proc.stdout)[-800:]}")
        m = re.search(r"RENDER_SEC=([0-9.]+)", proc.stdout or "")
        render_sec = float(m.group(1)) if m else (_time.perf_counter() - t0)
        final_mp4 = job_dir / "final.mp4"
        if final_mp4.exists() and final_mp4 != target_mp4:
            final_mp4.replace(target_mp4)

    render_html.unlink(missing_ok=True)
    return {
        "mp4_path": str(target_mp4),
        "duration_seconds": spec_duration_seconds(spec),
        "size_bytes": target_mp4.stat().st_size,
        "render_sec": round(render_sec, 2),
        "fps": fps_clean,
        "renderer": "chalkboard",
    }
