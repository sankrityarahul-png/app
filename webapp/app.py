"""Luna Video Studio — FastAPI backend for PYQ Archive, Question Generator & <=$1.50/1K Video Studio."""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from urllib.parse import quote

from auth_billing import (
    SESSION_COOKIE,
    SESSION_TTL_SEC,
    check_and_consume_quota,
    create_payment_order,
    get_google_client_id,
    get_user_by_token,
    init_auth_db,
    list_public_plans,
    list_user_payments,
    login_or_register_google,
    login_user,
    logout_token,
    register_user,
    verify_and_activate_payment,
    verify_webhook_and_activate,
)

from mock_tests import (
    get_attempt_detail,
    get_quality_audit,
    get_test_catalog,
    init_mock_db,
    invalidate_mock_cache,
    list_user_attempts,
    render_question_image,
    start_mock_or_chapter_test,
    submit_test_attempt,
)
from luna_engine import (
    DEFAULT_MAX_COMPLETION_TOKENS,
    DURATION_TIERS,
    MAX_OPENAI_COST_PER_VIDEO,
    MODEL,
    generate_concept_spec,
    generate_video_spec,
    resolve_tier,
)
from pyq_bank import (
    EXAM_FOLDERS,
    ROOT_DIR,
    TOPIC_RULES,
    delete_generated_question,
    get_archive_summary,
    get_topics_catalog,
    index_paper,
    init_db,
    list_generated_questions,
    list_papers_db,
    pick_reference_questions,
    search_questions,
    sync_papers_inventory,
)
from formula_bank import FORMULA_PDF, render_formula_page_png
from imp_library import IMP_DIR, get_imp_summary, load_imp_library, safe_imp_pdf_path
from question_generator import generate_exam_questions
from study_hub import (
    generate_chapter_kit,
    get_chapter_detail,
    get_hub_roadmap,
    init_hub_db,
    invalidate_hub_cache,
)
from audio_tts import DG_RATES, synthesize_audio_only
from chalkboard_engine import (
    ENGINE_LABELS as CB_ENGINE_LABELS,
    build_chalkboard_html,
    generate_chalkboard_spec,
    get_chalkboard_status,
    is_chalkboard_spec,
    render_chalkboard_mp4,
    spec_duration_seconds,
)
from supabase_store import (
    DEFAULT_OUTPUTS_BUCKET,
    is_supabase_enabled,
    sb_delete,
    sb_insert,
    sb_select,
    sb_select_one,
    sb_storage_delete,
    sb_storage_download,
    sb_storage_upload,
)

IS_VERCEL = os.environ.get("VERCEL") == "1"
WEBAPP_DIR = Path(__file__).resolve().parent
STATIC_DIR = WEBAPP_DIR / "static"
OUTPUTS_DIR = Path("/tmp/sv_outputs") if IS_VERCEL else (WEBAPP_DIR / "outputs")
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

if not IS_VERCEL:
    _env_file = ROOT_DIR / ".env"
    if _env_file.is_file():
        for _line in _env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            _s = _line.strip()
            if not _s or _s.startswith("#") or "=" not in _s:
                continue
            _k, _v = _s.split("=", 1)
            _k = _k.strip()
            if _k and _k not in os.environ:
                os.environ[_k] = _v.strip().strip('"').strip("'")

SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{4,64}$")

app = FastAPI(title="Luna Video Studio & PYQ Bank", version="2.0.0")


@app.middleware("http")
async def _no_stale_static_cache(request: Request, call_next):
    response = await call_next(request)
    p = request.url.path
    if p == "/" or (p.startswith("/static/") and p.endswith((".css", ".js", ".html"))):
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
    return response

# Strictly in-memory API keys (never persisted to disk).
_RUNTIME_KEYS: dict[str, str] = {}
_JOBS: dict[str, dict[str, Any]] = {}
_JOBS_LOCK = threading.Lock()
_INDEX_STATE: dict[str, Any] = {"running": False, "done": 0, "total": 0, "current": "", "error": ""}
_INDEX_LOCK = threading.Lock()


def _get_openai_key() -> str | None:
    return _RUNTIME_KEYS.get("openai") or os.environ.get("OPENAI_API_KEY")


def _get_deepgram_key() -> str | None:
    return _RUNTIME_KEYS.get("deepgram") or os.environ.get("DEEPGRAM_API_KEY")


def _validate_job_id(job_id: str) -> Path:
    if not SAFE_ID_RE.match(job_id):
        raise HTTPException(status_code=400, detail="Invalid job ID.")
    return OUTPUTS_DIR / job_id


def _safe_pdf_path(rel_path: str) -> Path:
    if rel_path == "IIT-JEE-Formula-PCM.pdf" and FORMULA_PDF.is_file():
        return FORMULA_PDF.resolve()
    if rel_path.startswith("imp/"):
        fname = rel_path[4:]
        try:
            return safe_imp_pdf_path(fname)
        except (ValueError, FileNotFoundError) as ex:
            raise HTTPException(status_code=400, detail=str(ex))
    target = (ROOT_DIR / rel_path).resolve()
    allowed_roots = [f.resolve() for f in EXAM_FOLDERS.values() if f.exists()]
    if IMP_DIR.exists():
        allowed_roots.append(IMP_DIR.resolve())
    if not any(target.is_relative_to(r) for r in allowed_roots) or not target.is_file() or target.suffix.lower() != ".pdf":
        raise HTTPException(status_code=400, detail="Invalid PDF path.")
    return target


def _seed_demo_video() -> None:
    if IS_VERCEL:
        return
    demo_dir = OUTPUTS_DIR / "demo_pendulum_30s"
    src_mp4 = ROOT_DIR / "video_demo" / "explainer_30s.mp4"
    src_spec = ROOT_DIR / "video_demo" / "video_spec_30s.json"
    if demo_dir.exists() or not src_mp4.exists() or not src_spec.exists():
        return
    demo_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_mp4, demo_dir / "video.mp4")
    spec = json.loads(src_spec.read_text(encoding="utf-8"))
    spec.setdefault("diagram_type", "pendulum_error")
    meta = {
        "job_id": "demo_pendulum_30s",
        "title": spec.get("title", "Mean Time, Measured Right"),
        "topic": spec.get("topic", "Physics • Units and Measurements"),
        "created_at": time.time(),
        "status": "done",
        "source": "demo_seed",
        "openai_usage": {
            "model": MODEL,
            "prompt_tokens": 960,
            "cached_tokens": 0,
            "completion_tokens": 2499,
            "reasoning_tokens": 0,
            "total_tokens": 3459,
            "total_cost_usd": 0.001345,
            "projected_per_1000_usd": 1.345,
            "under_1_50_per_1000": True,
            "budget_cap_per_video_usd": MAX_OPENAI_COST_PER_VIDEO,
        },
        "render": {
            "mp4_path": str(demo_dir / "video.mp4"),
            "duration_seconds": spec.get("duration_seconds", 29.44),
            "within_30s": True,
            "size_bytes": (demo_dir / "video.mp4").stat().st_size,
            "deepgram": {"used": True, "model": "aura-2-thalia-en", "characters": 321, "cost_usd": 0.00963},
        },
    }
    (demo_dir / "spec.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
    (demo_dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


init_db()
init_auth_db()
init_mock_db()
init_hub_db()
_seed_demo_video()


def _cookie_secure() -> bool:
    if IS_VERCEL:
        return os.environ.get("COOKIE_SECURE", "1") == "1"
    return os.environ.get("COOKIE_SECURE", "0") == "1"


def _set_session_cookie(resp: Response, token: str) -> None:
    resp.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_TTL_SEC,
        httponly=True,
        samesite="lax",
        secure=_cookie_secure(),
        path="/",
    )


def _current_user(request: Request) -> dict[str, Any] | None:
    return get_user_by_token(request.cookies.get(SESSION_COOKIE))


def _require_user(request: Request) -> dict[str, Any]:
    u = _current_user(request)
    if not u:
        raise HTTPException(status_code=401, detail="Please sign in to continue.")
    return u


def _load_all_meta() -> list[dict[str, Any]]:
    if is_supabase_enabled():
        rows = sb_select("sv_videos", columns="meta_json,has_audio,has_video", order="created_at.desc", limit=60)
        items = []
        for r in rows:
            try:
                m = json.loads(r.get("meta_json") or "{}")
                m["has_audio"] = bool(r.get("has_audio"))
                m["has_video"] = bool(r.get("has_video"))
                items.append(m)
            except Exception:
                continue
        return items
    items = []
    if not OUTPUTS_DIR.exists():
        return items
    for d in sorted(OUTPUTS_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not d.is_dir():
            continue
        mp = d / "meta.json"
        if not mp.exists():
            continue
        try:
            meta = json.loads(mp.read_text(encoding="utf-8"))
            meta["has_video"] = (d / "video.mp4").exists()
            meta["has_audio"] = (d / "audio" / "full.wav").exists()
            items.append(meta)
        except Exception:
            continue
    return items


class KeysPayload(BaseModel):
    openai_api_key: str | None = None
    deepgram_api_key: str | None = None


class RenderPayload(BaseModel):
    job_id: str
    spec: dict[str, Any]
    use_tts: bool = True
    voice_model: str = "aura-2-thalia-en"


class GenerateQuestionsPayload(BaseModel):
    exam: str
    subject: str
    topic: str
    difficulty: str = "Exam Level"
    count: int = 3


class BatchIndexPayload(BaseModel):
    exam: str = ""
    limit: int = 20


class GenerateConceptPayload(BaseModel):
    concept_title: str
    subject: str = "Physics"
    exam_focus: str = "JEE Main"
    notes: str = ""
    target_seconds: int = 35
    engine: str = "auto"
    presentation_style: str = "chalkboard"
    reasoning_effort: str = "medium"
    max_completion_tokens: int = DEFAULT_MAX_COMPLETION_TOKENS


class RenderMp4Payload(BaseModel):
    fps: int = 24


class RegisterPayload(BaseModel):
    name: str
    email: str
    password: str
    phone: str = ""
    exam_target: str = "JEE"


class LoginPayload(BaseModel):
    email: str
    password: str


class GoogleAuthPayload(BaseModel):
    credential: str
    exam_target: str = "JEE"


class GoogleConfigPayload(BaseModel):
    google_client_id: str = ""


class CreateOrderPayload(BaseModel):
    plan: str
    billing_cycle: str = "monthly"


class VerifyPaymentPayload(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str = ""
    razorpay_signature: str = ""


class RazorpayKeysPayload(BaseModel):
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""


class StartTestPayload(BaseModel):
    mode: str = "exam"
    exam: str = "JEE"
    count: int = 30
    subject: str = ""
    topic: str = ""
    paper_id: int | None = None
    clean_only: bool = True


class SubmitTestPayload(BaseModel):
    test_id: str
    answers: dict[str, Any] = {}
    time_taken_sec: int = 0


class ChapterKitPayload(BaseModel):
    exam: str
    subject: str
    topic: str


# ---------- EXAM GUIDES, WEIGHTAGE, SYLLABUS & TREND ANALYSIS (imp/) ----------

@app.get("/api/imp/summary")
def api_imp_summary():
    return get_imp_summary()


@app.get("/api/imp/data")
def api_imp_data(
    section: str = Query("catalog"),
    subject: str = Query(""),
    priority: str = Query(""),
    q: str = Query(""),
):
    lib = load_imp_library()
    sec = (section or "catalog").strip().lower()
    sq = (q or "").strip().lower()
    subj_f = (subject or "").strip().lower()
    prio_f = (priority or "").strip().upper()

    if sec == "catalog":
        items = list(lib.get("catalog") or [])
        if sq:
            items = [x for x in items if sq in x["title"].lower() or sq in x["summary"].lower() or sq in x["category"].lower() or sq in x["exam"].lower()]
        return {"items": items, "duplicates": lib.get("duplicates") or [], "total_files": lib.get("total_files", 0)}

    if sec == "jee_concepts":
        chaps = []
        for ch in lib.get("jee_concepts") or []:
            if subj_f and ch["subject"].lower() != subj_f:
                continue
            cpts = []
            for c in ch["concepts"]:
                if prio_f and c["priority"].upper() != prio_f:
                    continue
                if sq and sq not in ch["chapter"].lower() and sq not in c["title"].lower() and sq not in c["summary"].lower() and sq not in c["formulas"].lower():
                    continue
                cpts.append(c)
            if cpts:
                chaps.append({**ch, "concepts": cpts})
        return {"chapters": chaps, "total_concepts": sum(len(x["concepts"]) for x in chaps)}

    if sec == "neet_concepts":
        items = []
        for x in lib.get("neet_concepts") or []:
            if subj_f and x["subject"].lower() != subj_f:
                continue
            if sq and sq not in x["chapter"].lower() and sq not in x["concepts"].lower():
                continue
            items.append(x)
        return {"items": items}

    if sec == "jee_weightage":
        rows = []
        for x in lib.get("jee_weightage") or []:
            if subj_f and x["subject"].lower() != subj_f:
                continue
            if sq and sq not in x["chapter"].lower() and sq not in x["year_level"].lower():
                continue
            rows.append(x)
        return {"rows": rows}

    if sec == "neet_weightage":
        nw = lib.get("neet_weightage") or {}
        rows = []
        for x in nw.get("chapters") or []:
            if subj_f and x["subject"].lower() != subj_f:
                continue
            if sq and sq not in x["chapter"].lower() and sq not in x["year_level"].lower():
                continue
            rows.append(x)
        return {"pattern": nw.get("pattern") or [], "total_questions": nw.get("total_questions", 180), "total_marks": nw.get("total_marks", 720), "chapters": rows}

    if sec == "neet_2027":
        n27 = lib.get("neet_2027") or {}
        rows = []
        for x in n27.get("rows") or []:
            if subj_f and x["subject"].lower() != subj_f:
                continue
            if sq and sq not in x["chapter"].lower() and sq not in x.get("branch", "").lower() and sq not in x.get("parent_unit", "").lower():
                continue
            rows.append(x)
        return {"rows": rows, "highlights": n27.get("highlights") or []}

    if sec == "neet_trend":
        return lib.get("neet_trend") or {}

    if sec == "jee_pyq_index":
        idx = lib.get("jee_pyq_index") or {}
        rows = []
        for x in idx.get("chapters") or []:
            if subj_f and x["subject"].lower() != subj_f:
                continue
            if sq and sq not in x["chapter"].lower() and sq not in x["status"].lower():
                continue
            rows.append(x)
        return {"hub_links": idx.get("hub_links") or [], "chapters": rows}

    if sec == "neet_pyq_index":
        idx = lib.get("neet_pyq_index") or {}
        rows = []
        for x in idx.get("chapters") or []:
            if subj_f and x["subject"].lower() != subj_f:
                continue
            if sq and sq not in x["chapter"].lower():
                continue
            rows.append(x)
        return {"hub_links": idx.get("hub_links") or [], "chapters": rows}

    if sec == "neet_syllabus":
        ns = lib.get("neet_syllabus") or {}
        units = []
        for u in ns.get("units") or []:
            if subj_f and u["subject"].lower() != subj_f:
                continue
            if sq and sq not in u["title"].lower() and sq not in u["topics"].lower():
                continue
            units.append(u)
        return {
            "authority": ns.get("authority", ""),
            "notice_date": ns.get("notice_date", ""),
            "academic_session": ns.get("academic_session", ""),
            "units": units,
        }

    raise HTTPException(status_code=400, detail=f"Unknown section: {section}")


@app.get("/api/imp/pdf")
def api_imp_pdf(name: str = Query(...), download: bool = Query(False)):
    try:
        target = safe_imp_pdf_path(name)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    except FileNotFoundError as ex:
        raise HTTPException(status_code=404, detail=str(ex))
    if download:
        return FileResponse(str(target), media_type="application/pdf", filename=target.name)
    return FileResponse(
        str(target),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{target.name}"'},
    )


# ---------- EXAM ROADMAP & CHAPTER STUDY HUB ----------

@app.get("/api/hub/roadmap")
def api_hub_roadmap(force: bool = Query(False)):
    return get_hub_roadmap(force=force)


@app.get("/api/hub/chapter-detail")
def api_hub_chapter_detail(exam: str = Query(...), subject: str = Query(...), topic: str = Query(...)):
    return get_chapter_detail(exam=exam, subject=subject, topic=topic)


@app.get("/api/hub/formula-page/{page_num}")
def api_hub_formula_page(page_num: int):
    if page_num < 1 or page_num > 100:
        raise HTTPException(status_code=400, detail="Invalid page number.")
    try:
        png = render_formula_page_png(page_num)
    except FileNotFoundError as ex:
        raise HTTPException(status_code=404, detail=str(ex))
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@app.post("/api/hub/generate-kit")
def api_hub_generate_kit(payload: ChapterKitPayload, request: Request):
    user = _require_user(request)
    # Check if an AI Study Kit already exists in chapter_kits (cost $0 & 0 quota)
    detail = get_chapter_detail(payload.exam, payload.subject, payload.topic)
    if detail.get("has_ai_kit") and detail.get("kit"):
        return {"kit": detail["kit"], "cached": True, "user": user}
    try:
        updated_user = check_and_consume_quota(user["id"], "question", 1)
    except LookupError as ex:
        raise HTTPException(status_code=402, detail=str(ex))
    key = _get_openai_key()
    if not key:
        raise HTTPException(status_code=400, detail="Service is temporarily unavailable — please try again shortly.")
    try:
        res = generate_chapter_kit(payload.exam, payload.subject, payload.topic, api_key=key)
        res["user"] = updated_user
        return res
    except Exception as ex:
        raise HTTPException(status_code=500, detail=f"Could not build study kit: {ex}")


# ---------- MOCK TESTS & CHAPTER-WISE TESTS ----------

@app.get("/api/tests/qimage/{source_id}")
def api_tests_qimage(source_id: int):
    if source_id <= 0:
        raise HTTPException(status_code=400, detail="Invalid question ID.")
    try:
        png_bytes, real_page = render_question_image(source_id)
    except FileNotFoundError as ex:
        raise HTTPException(status_code=404, detail=str(ex))
    except Exception as ex:
        raise HTTPException(status_code=500, detail=f"Could not render question: {ex}")
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Cache-Control": "private, max-age=3600",
            "X-Question-Page": str(real_page),
        },
    )


@app.get("/api/tests/catalog")
def api_tests_catalog(force: bool = Query(False)):
    return get_test_catalog(force=force)


@app.get("/api/tests/audit")
def api_tests_audit(force: bool = Query(False)):
    return get_quality_audit(force=force)


@app.post("/api/tests/start")
def api_tests_start(payload: StartTestPayload, request: Request):
    user = _current_user(request)
    updated_user = None
    if user:
        try:
            updated_user = check_and_consume_quota(user["id"], "mock_test", 1)
        except LookupError as ex:
            raise HTTPException(status_code=402, detail=str(ex))
    try:
        session = start_mock_or_chapter_test(
            user_id=user["id"] if user else None,
            mode=payload.mode,
            exam=payload.exam,
            count=payload.count,
            subject=payload.subject,
            topic=payload.topic,
            paper_id=payload.paper_id,
            clean_only=payload.clean_only,
        )
        if updated_user:
            session["user"] = updated_user
        return session
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@app.post("/api/tests/submit")
def api_tests_submit(payload: SubmitTestPayload, request: Request):
    user = _current_user(request)
    try:
        return submit_test_attempt(
            test_id=payload.test_id,
            user_id=user["id"] if user else None,
            answers=payload.answers,
            time_taken_sec=payload.time_taken_sec,
        )
    except PermissionError as ex:
        raise HTTPException(status_code=403, detail=str(ex))
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@app.get("/api/tests/history")
def api_tests_history(request: Request):
    user = _current_user(request)
    return {"attempts": list_user_attempts(user["id"] if user else None)}


@app.get("/api/tests/attempts/{test_id}")
def api_tests_attempt_detail(test_id: str, request: Request):
    if not SAFE_ID_RE.match(test_id):
        raise HTTPException(status_code=400, detail="Invalid test ID.")
    user = _current_user(request)
    try:
        return get_attempt_detail(test_id, user["id"] if user else None)
    except PermissionError as ex:
        raise HTTPException(status_code=403, detail=str(ex))
    except ValueError as ex:
        raise HTTPException(status_code=404, detail=str(ex))


# ---------- AUTHENTICATION, PLANS & RAZORPAY BILLING ----------

@app.post("/api/auth/register")
def api_auth_register(payload: RegisterPayload, response: Response):
    try:
        user, token = register_user(payload.name, payload.email, payload.password, payload.phone, payload.exam_target)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    _set_session_cookie(response, token)
    return {"user": user}


@app.post("/api/auth/login")
def api_auth_login(payload: LoginPayload, response: Response):
    try:
        user, token = login_user(payload.email, payload.password)
    except ValueError as ex:
        raise HTTPException(status_code=401, detail=str(ex))
    _set_session_cookie(response, token)
    return {"user": user}


@app.post("/api/auth/logout")
def api_auth_logout(request: Request, response: Response):
    logout_token(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@app.get("/api/auth/me")
def api_auth_me(request: Request):
    user = _current_user(request)
    return {"authenticated": bool(user), "user": user}


@app.get("/api/auth/config")
def api_auth_config():
    cid = get_google_client_id(_RUNTIME_KEYS)
    return {"google_enabled": bool(cid), "google_client_id": cid}


@app.post("/api/auth/google-config")
def api_auth_google_config(payload: GoogleConfigPayload, request: Request):
    _require_local_admin(request)
    cid = (payload.google_client_id or "").strip()
    if cid:
        _RUNTIME_KEYS["google_client_id"] = cid
    elif "google_client_id" in _RUNTIME_KEYS:
        del _RUNTIME_KEYS["google_client_id"]
    cur = get_google_client_id(_RUNTIME_KEYS)
    return {"google_enabled": bool(cur), "google_client_id": cur}


@app.post("/api/auth/google")
def api_auth_google(payload: GoogleAuthPayload, response: Response):
    try:
        user, token, is_new = login_or_register_google(payload.credential, payload.exam_target, _RUNTIME_KEYS)
    except RuntimeError as ex:
        raise HTTPException(status_code=503, detail=str(ex))
    except ValueError as ex:
        raise HTTPException(status_code=401, detail=str(ex))
    _set_session_cookie(response, token)
    return {"user": user, "is_new": is_new}


@app.get("/api/plans")
def api_plans():
    return list_public_plans(_RUNTIME_KEYS)


def _require_local_admin(request: Request) -> None:
    host = (request.client.host if request.client else "") or ""
    if host not in {"127.0.0.1", "::1", "localhost"}:
        raise HTTPException(status_code=403, detail="Runtime key configuration is restricted to localhost.")
    admin_tok = os.environ.get("ADMIN_CONFIG_TOKEN")
    if admin_tok and request.headers.get("X-Admin-Token") != admin_tok:
        raise HTTPException(status_code=403, detail="Missing or invalid admin token.")


@app.post("/api/payments/config")
def api_payments_config(payload: RazorpayKeysPayload, request: Request):
    _require_local_admin(request)
    if payload.razorpay_key_id.strip():
        _RUNTIME_KEYS["razorpay_key_id"] = payload.razorpay_key_id.strip()
    if payload.razorpay_key_secret.strip():
        _RUNTIME_KEYS["razorpay_key_secret"] = payload.razorpay_key_secret.strip()
    if payload.razorpay_webhook_secret.strip():
        _RUNTIME_KEYS["razorpay_webhook_secret"] = payload.razorpay_webhook_secret.strip()
    return list_public_plans(_RUNTIME_KEYS)


@app.post("/api/billing/create-order")
def api_billing_create_order(payload: CreateOrderPayload, request: Request):
    user = _require_user(request)
    try:
        return create_payment_order(user, payload.plan, payload.billing_cycle, _RUNTIME_KEYS)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    except Exception as ex:
        raise HTTPException(status_code=500, detail=str(ex))


@app.post("/api/billing/verify-payment")
def api_billing_verify_payment(payload: VerifyPaymentPayload, request: Request):
    user = _require_user(request)
    try:
        updated_user = verify_and_activate_payment(
            user["id"],
            payload.razorpay_order_id,
            payload.razorpay_payment_id,
            payload.razorpay_signature,
            _RUNTIME_KEYS,
        )
        return {"ok": True, "user": updated_user}
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    except Exception as ex:
        raise HTTPException(status_code=500, detail=str(ex))


@app.post("/api/billing/webhook")
async def api_billing_webhook(request: Request):
    raw = await request.body()
    sig = request.headers.get("X-Razorpay-Signature", "")
    ok = verify_webhook_and_activate(raw, sig, None, _RUNTIME_KEYS)
    if not ok:
        raise HTTPException(status_code=400, detail="Invalid webhook signature or payload.")
    return {"ok": True}


@app.get("/api/billing/history")
def api_billing_history(request: Request):
    user = _require_user(request)
    return {"payments": list_user_payments(user["id"])}


# ---------- CONFIG & STATS ----------

@app.get("/api/config")
def get_config():
    return {
        "model": MODEL,
        "budget_cap_per_video_usd": MAX_OPENAI_COST_PER_VIDEO,
        "budget_cap_per_1000_usd": round(MAX_OPENAI_COST_PER_VIDEO * 1000, 2),
        "default_max_completion_tokens": DEFAULT_MAX_COMPLETION_TOKENS,
        "duration_tiers": DURATION_TIERS,
        "openai_configured": bool(_get_openai_key()),
        "deepgram_configured": bool(_get_deepgram_key()),
        "voices": [
            {"id": k, "label": f"{k} (${v:.3f}/1K chars)", "rate_per_1k": v}
            for k, v in DG_RATES.items()
        ],
        "chalkboard_engines": [
            {"id": "auto", "label": "Auto-select best engine"},
            *[{"id": k, "label": v} for k, v in CB_ENGINE_LABELS.items()],
        ],
        "mp4_export_available": not IS_VERCEL,
        "syllabus_topics": {
            subj: [t for t, _ in rules] for subj, rules in TOPIC_RULES.items()
        },
    }


@app.post("/api/keys")
def set_keys(payload: KeysPayload, request: Request):
    _require_local_admin(request)
    if payload.openai_api_key is not None and payload.openai_api_key.strip():
        _RUNTIME_KEYS["openai"] = payload.openai_api_key.strip()
    if payload.deepgram_api_key is not None and payload.deepgram_api_key.strip():
        _RUNTIME_KEYS["deepgram"] = payload.deepgram_api_key.strip()
    return {
        "openai_configured": bool(_get_openai_key()),
        "deepgram_configured": bool(_get_deepgram_key()),
    }


@app.get("/api/stats")
def get_stats():
    items = _load_all_meta()
    rendered = [m for m in items if m.get("has_video") or m.get("has_audio") or m.get("status") == "done"]
    usages = [m.get("openai_usage", {}) for m in items if m.get("openai_usage", {}).get("total_cost_usd") is not None]
    total_openai = sum(float(u.get("total_cost_usd", 0)) for u in usages)
    total_tokens = sum(int(u.get("total_tokens", 0)) for u in usages)
    avg_openai = (total_openai / len(usages)) if usages else 0.0
    projected_1k = avg_openai * 1000
    durs = [float(m.get("render", {}).get("duration_seconds", 0)) for m in rendered if m.get("render", {}).get("duration_seconds")]
    archive = get_archive_summary()
    return {
        "total_videos": len(rendered),
        "total_specs": len(items),
        "total_tokens": total_tokens,
        "total_openai_cost_usd": round(total_openai, 6),
        "avg_openai_cost_usd": round(avg_openai, 6),
        "projected_per_1000_usd": round(projected_1k, 3),
        "under_budget": avg_openai <= MAX_OPENAI_COST_PER_VIDEO if usages else True,
        "avg_duration_sec": round(sum(durs) / len(durs), 2) if durs else 0.0,
        "archive": archive,
    }


# ---------- PREVIOUS YEAR QUESTION PAPERS (ARCHIVE + INDEXER + SEARCH) ----------

@app.get("/api/papers/summary")
def api_papers_summary():
    summary = get_archive_summary()
    if summary["total_unique_papers"] == 0 and not IS_VERCEL:
        summary = sync_papers_inventory(force=False)
    return summary


@app.post("/api/papers/sync")
def api_papers_sync():
    if IS_VERCEL:
        raise HTTPException(status_code=501, detail="Folder rescanning runs locally — Vercel serves the pre-indexed archive.")
    return sync_papers_inventory(force=True)


@app.get("/api/papers")
def api_list_papers(
    exam: str = Query(""),
    year: str = Query(""),
    search: str = Query(""),
    include_duplicates: bool = Query(False),
):
    if get_archive_summary()["total_unique_papers"] == 0 and not IS_VERCEL:
        sync_papers_inventory(force=False)
    return list_papers_db(exam=exam, year=year, search=search, include_duplicates=include_duplicates)


@app.get("/api/papers/pdf")
def api_view_pdf(rel_path: str = Query(...), download: bool = Query(False)):
    # Local formula book, imp/ guides, or local exam PDFs
    try:
        target = _safe_pdf_path(rel_path)
    except HTTPException:
        pdf_base = (os.environ.get("PDF_BASE_URL") or "").strip().rstrip("/")
        if pdf_base and rel_path and ".." not in rel_path and not rel_path.startswith(("/", "\\")) and rel_path.lower().endswith(".pdf"):
            return RedirectResponse(f"{pdf_base}/{quote(rel_path.lstrip('/'), safe='/')}", status_code=307)
        raise
    if download:
        return FileResponse(str(target), media_type="application/pdf", filename=target.name)
    return FileResponse(
        str(target),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{target.name}"'},
    )


@app.post("/api/papers/{paper_id}/index")
def api_index_single_paper(paper_id: int):
    if IS_VERCEL:
        raise HTTPException(status_code=501, detail="Indexing new PDFs runs locally — Vercel serves the pre-indexed archive.")
    try:
        res = index_paper(paper_id)
        invalidate_mock_cache()
        invalidate_hub_cache()
        return {"ok": True, **res, "summary": get_archive_summary()}
    except Exception as ex:
        raise HTTPException(status_code=400, detail=str(ex))


def _batch_index_worker(exam: str, limit: int) -> None:
    try:
        data = list_papers_db(exam=exam, include_duplicates=False)
        targets = [p for p in data["papers"] if not p["indexed"] and not p["is_portal_pdf"]][:limit]
        with _INDEX_LOCK:
            _INDEX_STATE.update({"running": True, "done": 0, "total": len(targets), "current": "", "error": ""})
        for idx, p in enumerate(targets, 1):
            with _INDEX_LOCK:
                _INDEX_STATE["current"] = f"{p['exam']} {p['year']} — {p['shift']}"
            try:
                index_paper(p["id"])
            except Exception as ex:
                with _INDEX_LOCK:
                    _INDEX_STATE["error"] = f"{p['title']}: {ex}"
            with _INDEX_LOCK:
                _INDEX_STATE["done"] = idx
    finally:
        invalidate_mock_cache()
        invalidate_hub_cache()
        with _INDEX_LOCK:
            _INDEX_STATE["running"] = False
            _INDEX_STATE["current"] = "Complete"


@app.post("/api/papers/index-batch")
def api_index_batch(payload: BatchIndexPayload):
    if IS_VERCEL:
        raise HTTPException(status_code=501, detail="Batch PDF indexing runs locally.")
    with _INDEX_LOCK:
        if _INDEX_STATE["running"]:
            return {"started": False, "state": dict(_INDEX_STATE)}
    t = threading.Thread(target=_batch_index_worker, args=(payload.exam, max(1, min(350, payload.limit))), daemon=True)
    t.start()
    return {"started": True}


@app.get("/api/papers/index-status")
def api_index_status():
    with _INDEX_LOCK:
        st = dict(_INDEX_STATE)
    return {**st, "summary": get_archive_summary()}


@app.get("/api/pyq/topics")
def api_pyq_topics(exam: str = Query(""), subject: str = Query("")):
    return {"topics": get_topics_catalog(exam=exam, subject=subject)}


@app.get("/api/pyq/questions")
def api_pyq_questions(
    exam: str = Query(""),
    subject: str = Query(""),
    topic: str = Query(""),
    year: str = Query(""),
    paper_id: int | None = Query(None),
    q: str = Query(""),
    limit: int = Query(40, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    return search_questions(exam=exam, subject=subject, topic=topic, year=year, paper_id=paper_id, q=q, limit=limit, offset=offset)


@app.get("/api/pyq/references")
def api_pyq_references(exam: str = Query(...), subject: str = Query(...), topic: str = Query(...)):
    return {"references": pick_reference_questions(exam, subject, topic, count=3)}


# ---------- AI QUESTION GENERATOR (GROUNDED IN REAL PYQs) ----------

@app.post("/api/questions/generate")
def api_generate_questions(payload: GenerateQuestionsPayload, request: Request):
    user = _require_user(request)
    try:
        updated_user = check_and_consume_quota(user["id"], "question", max(1, int(payload.count or 1)))
    except LookupError as ex:
        raise HTTPException(status_code=402, detail=str(ex))
    key = _get_openai_key()
    if not key:
        raise HTTPException(status_code=400, detail="Service is temporarily unavailable — please try again shortly.")
    try:
        res = generate_exam_questions(
            exam=payload.exam,
            subject=payload.subject,
            topic=payload.topic,
            difficulty=payload.difficulty,
            count=payload.count,
            api_key=key,
        )
        res["user"] = updated_user
        return res
    except Exception as ex:
        raise HTTPException(status_code=500, detail=f"Question generation error: {ex}")


@app.get("/api/questions/generated")
def api_list_generated(exam: str = Query(""), subject: str = Query(""), limit: int = Query(50, ge=1, le=200)):
    return {"questions": list_generated_questions(exam=exam, subject=subject, limit=limit)}


@app.delete("/api/questions/generated/{qid}")
def api_delete_generated(qid: int):
    delete_generated_question(qid)
    return {"deleted": True}


# ---------- VIDEO STUDIO (<= $1.50 / 1K VIDEOS) ----------

@app.post("/api/generate-spec")
async def api_generate_spec(
    request: Request,
    question_text: str = Form(""),
    answer_hint: str = Form(""),
    source_id: int | None = Form(None),
    target_seconds: int = Form(35),
    engine: str = Form("auto"),
    presentation_style: str = Form("chalkboard"),
    reasoning_effort: str = Form("medium"),
    max_completion_tokens: int = Form(DEFAULT_MAX_COMPLETION_TOKENS),
    image: UploadFile | None = File(None),
):
    user = _require_user(request)
    try:
        updated_user = check_and_consume_quota(user["id"], "video", 1)
    except LookupError as ex:
        raise HTTPException(status_code=402, detail=str(ex))
    openai_key = _get_openai_key()
    if not openai_key:
        raise HTTPException(status_code=400, detail="Service is temporarily unavailable — please try again shortly.")

    img_bytes = None
    img_mime = "image/png"
    if image is not None and image.filename:
        img_bytes = await image.read()
        img_mime = image.content_type or "image/png"
    elif source_id is not None and source_id > 0:
        try:
            img_bytes, _ = render_question_image(int(source_id))
            img_mime = "image/png"
        except Exception:
            img_bytes = None

    if not img_bytes and not question_text.strip():
        raise HTTPException(status_code=400, detail="Upload a question image or enter question text.")

    try:
        spec, usage = generate_chalkboard_spec(
            api_key=openai_key,
            image_bytes=img_bytes,
            image_mime=img_mime,
            prompt_text=question_text,
            answer_hint=answer_hint,
            requested_engine=engine,
            target_seconds=target_seconds,
            reasoning_effort=reasoning_effort,
        )
    except Exception as ex:
        raise HTTPException(status_code=500, detail=f"Chalkboard generation error: {ex}")

    job_id = f"vid_{int(time.time())}_{uuid.uuid4().hex[:6]}"
    job_dir = OUTPUTS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    dur_sec = spec_duration_seconds(spec)
    meta = {
        "job_id": job_id,
        "title": spec.get("title", "Untitled Explainer"),
        "topic": spec.get("subtitle") or spec.get("topic") or spec.get("engine_label", "Chalkboard Explainer"),
        "mode": "question",
        "renderer": "chalkboard",
        "engine": spec.get("engine", "generic"),
        "engine_label": spec.get("engine_label", "Math / 2D / 3D"),
        "plot_mode": spec.get("mode", "none"),
        "created_at": time.time(),
        "status": "done",
        "source": "image" if img_bytes else "text",
        "has_audio": False,
        "has_video": False,
        "openai_usage": usage,
        "render": {"duration_seconds": dur_sec, "renderer": "chalkboard"},
    }
    (job_dir / "spec.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
    (job_dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    if img_bytes:
        ext = ".jpg" if "jpeg" in img_mime else ".png"
        (job_dir / f"source{ext}").write_bytes(img_bytes)
    if is_supabase_enabled():
        sb_insert(
            "sv_videos",
            {
                "job_id": job_id,
                "user_id": user["id"],
                "title": meta["title"],
                "topic": meta["topic"],
                "mode": "question",
                "status": "done",
                "source": meta["source"],
                "has_audio": False,
                "has_video": False,
                "spec_json": json.dumps(spec, ensure_ascii=False),
                "meta_json": json.dumps(meta, ensure_ascii=False),
                "created_at": meta["created_at"],
            },
            upsert=True,
            on_conflict="job_id",
        )

    player_html: str | None = None
    player_error: str | None = None
    try:
        player_html = build_chalkboard_html(spec, vendor_url="/static/chalkboard/vendor")
    except Exception as ex:
        player_error = f"{type(ex).__name__}: {ex}"

    return {
        "job_id": job_id,
        "spec": spec,
        "meta": meta,
        "openai_usage": usage,
        "user": updated_user,
        "player_html": player_html,
        "player_error": player_error,
    }


@app.post("/api/generate-concept")
def api_generate_concept(payload: GenerateConceptPayload, request: Request):
    user = _require_user(request)
    try:
        updated_user = check_and_consume_quota(user["id"], "video", 1)
    except LookupError as ex:
        raise HTTPException(status_code=402, detail=str(ex))
    openai_key = _get_openai_key()
    if not openai_key:
        raise HTTPException(status_code=400, detail="Service is temporarily unavailable — please try again shortly.")
    prompt_parts = [payload.concept_title.strip()]
    if payload.notes and payload.notes.strip():
        prompt_parts.append(payload.notes.strip())
    try:
        spec, usage = generate_chalkboard_spec(
            api_key=openai_key,
            prompt_text="\n\n".join(prompt_parts),
            requested_engine=payload.engine,
            target_seconds=payload.target_seconds,
            reasoning_effort=payload.reasoning_effort,
        )
    except Exception as ex:
        raise HTTPException(status_code=500, detail=f"Could not generate Chalkboard explanation: {ex}")

    job_id = f"cpt_{int(time.time())}_{uuid.uuid4().hex[:6]}"
    job_dir = OUTPUTS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    dur_sec = spec_duration_seconds(spec)
    meta = {
        "job_id": job_id,
        "title": spec.get("title", payload.concept_title),
        "topic": spec.get("subtitle") or spec.get("topic") or spec.get("engine_label", "Concept Explainer"),
        "mode": "concept",
        "renderer": "chalkboard",
        "engine": spec.get("engine", "generic"),
        "engine_label": spec.get("engine_label", "Math / 2D / 3D"),
        "plot_mode": spec.get("mode", "template"),
        "created_at": time.time(),
        "status": "done",
        "source": "concept",
        "has_audio": False,
        "has_video": False,
        "openai_usage": usage,
        "render": {"duration_seconds": dur_sec, "renderer": "chalkboard"},
    }
    (job_dir / "spec.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
    (job_dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    if is_supabase_enabled():
        sb_insert(
            "sv_videos",
            {
                "job_id": job_id,
                "user_id": user["id"],
                "title": meta["title"],
                "topic": meta["topic"],
                "mode": "concept",
                "status": "done",
                "source": "concept",
                "has_audio": False,
                "has_video": False,
                "spec_json": json.dumps(spec, ensure_ascii=False),
                "meta_json": json.dumps(meta, ensure_ascii=False),
                "created_at": meta["created_at"],
            },
            upsert=True,
            on_conflict="job_id",
        )
    player_html: str | None = None
    player_error: str | None = None
    try:
        player_html = build_chalkboard_html(spec, vendor_url="/static/chalkboard/vendor")
    except Exception as ex:
        player_error = f"{type(ex).__name__}: {ex}"

    return {
        "job_id": job_id,
        "spec": spec,
        "meta": meta,
        "openai_usage": usage,
        "user": updated_user,
        "player_html": player_html,
        "player_error": player_error,
    }


def _render_worker(job_id: str, spec: dict[str, Any], use_tts: bool, voice_model: str) -> None:
    job_dir = OUTPUTS_DIR / job_id
    meta_path = job_dir / "meta.json"

    def progress(msg: str, frac: float) -> None:
        with _JOBS_LOCK:
            _JOBS[job_id] = {"status": "rendering", "message": msg, "progress": round(frac, 3)}

    try:
        from universal_renderer import synthesize_and_render
        progress("Starting video pipeline...", 0.1)
        result = synthesize_and_render(
            spec,
            job_dir,
            video_name="video.mp4",
            deepgram_api_key=_get_deepgram_key(),
            voice_model=voice_model,
            use_tts=use_tts and bool(_get_deepgram_key()),
            progress_cb=progress,
        )
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {"job_id": job_id}
        meta["title"] = spec.get("title", meta.get("title", "Explainer"))
        meta["topic"] = spec.get("topic", meta.get("topic", ""))
        meta["status"] = "done"
        meta["render"] = result
        meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        with _JOBS_LOCK:
            _JOBS[job_id] = {"status": "done", "message": "Video ready!", "progress": 1.0, "meta": meta}
    except Exception as ex:
        with _JOBS_LOCK:
            _JOBS[job_id] = {"status": "error", "message": str(ex), "progress": 0.0}


@app.post("/api/synthesize-audio")
def api_synthesize_audio(payload: RenderPayload):
    """Fast audio-only endpoint for instant 60fps HTML5 Canvas playback (zero MP4 server rendering!)."""
    job_dir = _validate_job_id(payload.job_id)
    prev_meta: dict[str, Any] | None = None
    if not job_dir.exists():
        if is_supabase_enabled():
            vrow = sb_select_one("sv_videos", {"job_id": f"eq.{payload.job_id}"})
            if not vrow:
                raise HTTPException(status_code=404, detail="Job not found.")
            prev_meta = json.loads(vrow.get("meta_json") or "{}")
            job_dir.mkdir(parents=True, exist_ok=True)
        else:
            raise HTTPException(status_code=404, detail="Job not found.")
    if is_chalkboard_spec(payload.spec):
        meta_path = job_dir / "meta.json"
        meta = prev_meta if prev_meta is not None else (json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {"job_id": payload.job_id})
        meta["status"] = "done"
        meta["renderer"] = "chalkboard"
        meta["engine"] = payload.spec.get("engine", "generic")
        meta["engine_label"] = payload.spec.get("engine_label", CB_ENGINE_LABELS.get(meta["engine"], meta["engine"]))
        meta["has_audio"] = False
        meta["has_video"] = (job_dir / "video.mp4").exists()
        meta["render"] = {**(meta.get("render") or {}), "duration_seconds": spec_duration_seconds(payload.spec), "renderer": "chalkboard"}
        meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        return {"job_id": payload.job_id, "spec": payload.spec, "meta": meta}
    scenes = payload.spec.get("scenes") if isinstance(payload.spec, dict) else None
    if not isinstance(scenes, list) or len(scenes) == 0:
        raise HTTPException(status_code=400, detail="This script has no scenes yet — please try again.")
    try:
        result = synthesize_audio_only(
            payload.spec,
            job_dir,
            deepgram_api_key=_get_deepgram_key(),
            voice_model=payload.voice_model,
            use_tts=payload.use_tts and bool(_get_deepgram_key()),
        )
    except Exception as ex:
        raise HTTPException(status_code=500, detail=f"Audio generation failed: {ex}")
    meta_path = job_dir / "meta.json"
    meta = prev_meta if prev_meta is not None else (json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {"job_id": payload.job_id})
    meta["title"] = payload.spec.get("title", meta.get("title", "Explainer"))
    meta["topic"] = payload.spec.get("topic", meta.get("topic", ""))
    meta["status"] = "done"
    meta["render"] = {**(meta.get("render") or {}), **result}
    meta["has_audio"] = result["has_audio"]
    meta["has_video"] = (job_dir / "video.mp4").exists()
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    audio_storage_path = ""
    if is_supabase_enabled():
        ap = job_dir / "audio" / "full.wav"
        if ap.exists():
            audio_storage_path = f"{payload.job_id}/full.wav"
            sb_storage_upload(DEFAULT_OUTPUTS_BUCKET, audio_storage_path, ap.read_bytes(), "audio/wav", upsert=True)
        sb_insert(
            "sv_videos",
            {
                "job_id": payload.job_id,
                "title": meta["title"],
                "topic": meta["topic"],
                "mode": meta.get("mode", "question"),
                "status": "done",
                "source": meta.get("source", "text"),
                "has_audio": bool(audio_storage_path or meta["has_audio"]),
                "has_video": False,
                "audio_path": audio_storage_path,
                "spec_json": json.dumps(payload.spec, ensure_ascii=False),
                "meta_json": json.dumps(meta, ensure_ascii=False),
                "created_at": float(meta.get("created_at") or time.time()),
            },
            upsert=True,
            on_conflict="job_id",
        )
    return {"job_id": payload.job_id, "spec": payload.spec, "meta": meta}


@app.get("/api/videos/{job_id}/audio")
def api_stream_audio(job_id: str):
    job_dir = _validate_job_id(job_id)
    ap = job_dir / "audio" / "full.wav"
    if ap.exists():
        return FileResponse(str(ap), media_type="audio/wav")
    if is_supabase_enabled():
        vrow = sb_select_one("sv_videos", {"job_id": f"eq.{job_id}"}, columns="audio_path")
        spath = (vrow or {}).get("audio_path") or f"{job_id}/full.wav"
        raw = sb_storage_download(DEFAULT_OUTPUTS_BUCKET, spath)
        if raw:
            return Response(content=raw, media_type="audio/wav", headers={"Cache-Control": "private, max-age=3600"})
    raise HTTPException(status_code=404, detail="Audio not found.")


@app.post("/api/render")
def api_render(payload: RenderPayload):
    if IS_VERCEL:
        raise HTTPException(status_code=501, detail="Server-side MP4 rendering is unavailable on Vercel serverless. Use the instant live player instead.")
    job_dir = _validate_job_id(payload.job_id)
    if not job_dir.exists():
        raise HTTPException(status_code=404, detail="Job not found.")
    scenes = payload.spec.get("scenes") if isinstance(payload.spec, dict) else None
    if not isinstance(scenes, list) or len(scenes) == 0:
        raise HTTPException(status_code=400, detail="This script has no scenes yet — please click Generate Script again.")
    with _JOBS_LOCK:
        _JOBS[payload.job_id] = {"status": "rendering", "message": "Queued...", "progress": 0.05}
    t = threading.Thread(
        target=_render_worker,
        args=(payload.job_id, payload.spec, payload.use_tts, payload.voice_model),
        daemon=True,
    )
    t.start()
    return {"job_id": payload.job_id, "status": "rendering"}


@app.get("/api/jobs/{job_id}")
def api_job_status(job_id: str):
    _validate_job_id(job_id)
    with _JOBS_LOCK:
        st = _JOBS.get(job_id)
    if st:
        return st
    meta_path = OUTPUTS_DIR / job_id / "meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return {"status": meta.get("status", "spec_ready"), "message": "Ready", "progress": 1.0 if meta.get("status") == "done" else 0.0, "meta": meta}
    raise HTTPException(status_code=404, detail="Job not found.")


@app.get("/api/videos")
def api_list_videos():
    return {"videos": _load_all_meta()}


def _load_job_spec(job_id: str) -> dict[str, Any] | None:
    """Load spec JSON from local disk first, falling back to Supabase sv_videos (safe for dict or str)."""
    job_dir = _validate_job_id(job_id)
    sp = job_dir / "spec.json"
    if sp.exists():
        raw = json.loads(sp.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else None
    if is_supabase_enabled():
        last_err: Exception | None = None
        for attempt in range(2):
            try:
                vrow = sb_select_one("sv_videos", {"job_id": f"eq.{job_id}"}, columns="spec_json")
                if vrow and vrow.get("spec_json") is not None:
                    raw = vrow["spec_json"]
                    if isinstance(raw, dict):
                        return raw
                    if isinstance(raw, (bytes, bytearray)):
                        raw = raw.decode("utf-8")
                    if isinstance(raw, str) and raw.strip():
                        parsed = json.loads(raw)
                        return parsed if isinstance(parsed, dict) else None
                return None
            except Exception as ex:
                last_err = ex
                if attempt == 0:
                    time.sleep(0.2)
        if last_err is not None:
            raise last_err
    return None


@app.get("/api/videos/{job_id}/spec")
def api_get_spec(job_id: str):
    spec = _load_job_spec(job_id)
    if spec is not None:
        return spec
    raise HTTPException(status_code=404, detail="Spec not found.")


@app.get("/api/videos/{job_id}/player")
def api_chalkboard_player(job_id: str):
    """Serve interactive Chalkboard Three.js/Canvas + KaTeX player for a saved job (local & Vercel)."""
    import html as _html
    import traceback as _tb

    try:
        spec = _load_job_spec(job_id)
        if not spec or not is_chalkboard_spec(spec):
            raise HTTPException(status_code=404, detail="Chalkboard scene not found for this job.")
        html = build_chalkboard_html(spec, vendor_url="/static/chalkboard/vendor")
        return HTMLResponse(content=html, headers={"Cache-Control": "no-cache, must-revalidate"})
    except HTTPException:
        raise
    except Exception as ex:
        _tb.print_exc()
        err_msg = _html.escape(f"{type(ex).__name__}: {ex}")
        err_html = (
            "<!DOCTYPE html><html><body style='margin:0;background:#1C1C1C;color:#F5F0E8;"
            "font-family:system-ui,sans-serif;display:flex;align-items:center;justify-content:center;"
            "height:100vh;padding:24px;box-sizing:border-box;text-align:center;'>"
            "<div><h3 style='color:#E07856;margin:0 0 8px;'>Could not load interactive scene</h3>"
            f"<p style='color:#9A9384;font-size:13px;max-width:560px;margin:0;'>{err_msg}</p>"
            "</div></body></html>"
        )
        return HTMLResponse(content=err_html, status_code=500, headers={"Cache-Control": "no-cache"})


@app.post("/api/videos/{job_id}/render-mp4")
def api_render_chalkboard_mp4(job_id: str, payload: RenderMp4Payload | None = None):
    """Render a local 1280x720 H.264 MP4 from a Chalkboard spec (parallel D3D11 Chrome + FFmpeg)."""
    if IS_VERCEL:
        raise HTTPException(status_code=501, detail="MP4 export runs locally — use the live interactive player on Vercel.")
    job_dir = _validate_job_id(job_id)
    sp = job_dir / "spec.json"
    if not sp.exists():
        raise HTTPException(status_code=404, detail="Job spec not found.")
    spec = json.loads(sp.read_text(encoding="utf-8"))
    if not is_chalkboard_spec(spec):
        raise HTTPException(status_code=400, detail="Only Chalkboard specs support MP4 export here.")
    fps = 30 if (payload and int(payload.fps) >= 30) else 24
    try:
        render_info = render_chalkboard_mp4(job_dir, spec, fps=fps)
    except Exception as ex:
        raise HTTPException(status_code=500, detail=f"MP4 export failed: {ex}")
    meta_path = job_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {"job_id": job_id}
    meta["status"] = "done"
    meta["has_video"] = True
    meta["renderer"] = "chalkboard"
    meta["render"] = {**(meta.get("render") or {}), **render_info}
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "job_id": job_id,
        "meta": meta,
        "stream_url": f"/api/videos/{job_id}/stream",
        "download_url": f"/api/videos/{job_id}/download",
    }


@app.get("/api/videos/{job_id}/stream")
def api_stream_video(job_id: str):
    job_dir = _validate_job_id(job_id)
    vp = job_dir / "video.mp4"
    if not vp.exists():
        raise HTTPException(status_code=404, detail="Video not found.")
    return FileResponse(str(vp), media_type="video/mp4")


@app.get("/api/videos/{job_id}/download")
def api_download_video(job_id: str):
    job_dir = _validate_job_id(job_id)
    vp = job_dir / "video.mp4"
    if not vp.exists():
        raise HTTPException(status_code=404, detail="Video not found.")
    return FileResponse(str(vp), media_type="video/mp4", filename=f"{job_id}.mp4")


@app.delete("/api/videos/{job_id}")
def api_delete_video(job_id: str):
    job_dir = _validate_job_id(job_id)
    if job_dir.exists():
        shutil.rmtree(job_dir)
    if is_supabase_enabled():
        vrow = sb_select_one("sv_videos", {"job_id": f"eq.{job_id}"}, columns="audio_path")
        spath = (vrow or {}).get("audio_path")
        if spath:
            try:
                sb_storage_delete(DEFAULT_OUTPUTS_BUCKET, [spath])
            except Exception:
                pass
        sb_delete("sv_videos", {"job_id": f"eq.{job_id}"})
    with _JOBS_LOCK:
        _JOBS.pop(job_id, None)
    return {"deleted": True}


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/api/health")
def api_health():
    return {
        "ok": True,
        "vercel": IS_VERCEL,
        "vercel_env": os.environ.get("VERCEL_ENV") or "",
        "git_sha": (os.environ.get("VERCEL_GIT_COMMIT_SHA") or "")[:7],
        "supabase_enabled": is_supabase_enabled(),
        "env_present": {
            k: bool((os.environ.get(k) or "").strip())
            for k in (
                "GOOGLE_CLIENT_ID",
                "OPENAI_API_KEY",
                "DEEPGRAM_API_KEY",
                "RAZORPAY_KEY_ID",
                "RAZORPAY_KEY_SECRET",
                "RAZORPAY_WEBHOOK_SECRET",
                "SUPABASE_URL",
                "SUPABASE_SECRET_KEY",
            )
        },
        "pyq_db_exists": (WEBAPP_DIR / "data" / "pyq_bank.db").is_file(),
        "imp_cache_exists": (WEBAPP_DIR / "data" / "imp_library_cache.json").is_file(),
        "static_exists": (STATIC_DIR / "index.html").is_file(),
        "chalkboard": get_chalkboard_status(),
    }


@app.get("/")
def serve_index():
    return FileResponse(str(STATIC_DIR / "index.html"))
